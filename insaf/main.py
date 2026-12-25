from __future__ import annotations

import asyncio
import hmac
import json
import logging
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import ROOT, Settings
from .files import BadFile
from .llm import Gemini
from .read import STATUS
from .service import MAX_FILE, SAMPLES, STAGES, Refused, Service

log = logging.getLogger("insaf")


class Criterion(BaseModel):
    id: str = ""
    text: str = Field(max_length=200)
    must: bool = True
    years: float = Field(default=0, ge=0, le=40)


class Job(BaseModel):
    title: str = Field(max_length=100)
    place: str = Field(default="", max_length=100)
    criteria: list[Criterion] = Field(max_length=30)


class Move(BaseModel):
    stage: str
    by: str = Field(default="", max_length=60)
    reason: str = Field(default="", max_length=500)


class Name(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    by: str = Field(default="", max_length=60)


def create_app(settings: Settings | None = None, llm: Gemini | None = None, **k) -> FastAPI:
    s = settings or Settings()
    svc = Service(s, llm, **k)
    users = dict(reversed(u.strip().split(":", 1)) for u in s.users.split(",") if ":" in u)      # key -> name
    wake = asyncio.Event()

    async def reader():
        """Reads new CVs one after another, so that a pile of files does not use up the model's quota at once."""
        while True:
            wake.clear()
            try:
                for pid in svc.waiting() if svc.llm.enabled else []:
                    try:
                        await svc.analyse(pid)
                    except KeyError:                    # deleted in the meantime
                        continue
            except Exception:
                log.exception("could not read a CV")
            try:
                await asyncio.wait_for(wake.wait(), 60)
            except TimeoutError:
                pass

    @asynccontextmanager
    async def life(app):
        task = asyncio.create_task(reader())
        yield
        task.cancel()

    app = FastAPI(title="Insaf", docs_url="/api/docs", redoc_url=None, lifespan=life)
    app.state.svc = svc
    static = ROOT / "static"

    def user(x_access_key: str = Header(default="")) -> str:
        """Empty when no keys are set: then the name chosen on screen is used."""
        if not users:
            return ""
        for key, name in users.items():
            if hmac.compare_digest(x_access_key.encode(), key.encode()):
                return name
        raise HTTPException(401, "أدخل مفتاح الدخول الخاص بك.")

    @app.exception_handler(Refused)
    async def refused(_: Request, e: Refused):
        return JSONResponse({"detail": str(e)}, 409)

    @app.exception_handler(BadFile)
    async def bad(_: Request, e: BadFile):
        return JSONResponse({"detail": str(e)}, 422)

    @app.exception_handler(KeyError)
    async def missing(_: Request, e: KeyError):
        return JSONResponse({"detail": "غير موجود. ربما حُذف."}, 404)

    @app.middleware("http")
    async def headers(req: Request, call):
        r = await call(req)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        if not req.url.path.startswith("/api/docs"):
            r.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"
        if req.url.path.startswith("/api/"):
            r.headers["Cache-Control"] = "no-store"
        else:
            r.headers["Cache-Control"] = "no-cache"
        return r

    @app.get("/api/setup")
    def setup(me: str = Depends(user)):
        return {"me": me, "people": [] if users else ["رنا", "سالم", "هدى"], "model": svc.llm.enabled, "stages": STAGES, "status": STATUS,
                "jobs": [{"id": j["id"], "title": j["title"], "people": j["people"]} for j in svc.jobs()]}

    @app.get("/api/jobs/{jid}", dependencies=[Depends(user)])
    def board(jid: int):
        return svc.board(jid)

    @app.post("/api/jobs", dependencies=[Depends(user)])
    def new_job(b: Job):
        return svc.save_job(b.title, b.place, [c.model_dump() for c in b.criteria])

    @app.put("/api/jobs/{jid}", dependencies=[Depends(user)])
    def edit_job(jid: int, b: Job):
        out = svc.save_job(b.title, b.place, [c.model_dump() for c in b.criteria], jid)
        wake.set()
        return out

    @app.get("/api/jobs/{jid}/table.csv", dependencies=[Depends(user)])
    def table(jid: int):
        return Response(svc.table(jid), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=applicants.csv"})

    @app.post("/api/jobs/{jid}/people", dependencies=[Depends(user)])
    async def upload(jid: int, file: UploadFile = File()):
        data = await file.read(MAX_FILE + 1)
        out = await asyncio.to_thread(svc.add, jid, (file.filename or "cv")[:120], data)
        wake.set()
        return out

    @app.get("/api/people/{pid}", dependencies=[Depends(user)])
    def person(pid: int):
        return svc.person(pid)

    @app.post("/api/people/{pid}/move")
    def move(pid: int, b: Move, me: str = Depends(user)):
        return svc.move(pid, b.stage, me or b.by, b.reason)

    @app.post("/api/people/{pid}/name")
    def rename(pid: int, b: Name, me: str = Depends(user)):
        return svc.rename(pid, b.name, me or b.by)

    @app.post("/api/people/{pid}/read", dependencies=[Depends(user)])
    async def read_again(pid: int):
        await svc.analyse(pid)
        return svc.person(pid)

    @app.get("/api/people/{pid}/file", dependencies=[Depends(user)])
    def original(pid: int):
        name, data = svc.original(pid)
        return Response(data, media_type="application/octet-stream", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})

    @app.delete("/api/people/{pid}", dependencies=[Depends(user)])
    def delete(pid: int):
        svc.delete(pid)
        return {"ok": True}

    @app.get("/api/metrics", dependencies=[Depends(user)])
    def metrics():
        f = SAMPLES / "metrics.json"
        if not f.exists():
            raise HTTPException(404, "لم تُقس الدقة بعد.")
        return json.loads(f.read_text("utf-8"))

    @app.get("/")
    def home():
        return FileResponse(static / "index.html")

    app.mount("/static", StaticFiles(directory=static), name="static")
    return app
