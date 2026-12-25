"""Jobs, applicants and decisions. Every move needs a named person; a refusal also needs a reason."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timezone

from .config import ROOT, Settings
from .files import read_file
from .llm import Gemini, LLMError
from .privacy import contacts, guess_name, mask, personal
from .read import STATUS, screen, understand

SAMPLES = ROOT / "data" / "samples"
STAGES = {"new": "جديد", "interview": "مقابلة", "offer": "عرض عمل", "hired": "تم التعيين", "refused": "اعتذار"}
MOVES = {"new": ("interview", "refused"), "interview": ("offer", "refused"), "offer": ("hired", "refused"), "hired": (), "refused": ("new",)}
MAX_FILE = 5_000_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, title TEXT, place TEXT DEFAULT '', criteria TEXT, version INTEGER DEFAULT 1, created TEXT);
CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY, job INTEGER, no INTEGER, name TEXT, email TEXT, phone TEXT, file TEXT, data BLOB, hash TEXT, lines TEXT, warnings TEXT DEFAULT '[]',
  result TEXT, version INTEGER DEFAULT 0, error TEXT DEFAULT '', stage TEXT DEFAULT 'new', shown INTEGER DEFAULT 0, created TEXT);
CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY, ts TEXT, person INTEGER, by TEXT, action TEXT, detail TEXT DEFAULT '');
"""


class Refused(ValueError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Service:
    def __init__(self, s: Settings, llm: Gemini | None = None, today=date.today):
        self.s, self.llm, self.today = s, llm or Gemini(s), today
        s.data_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.con = sqlite3.connect(s.data_dir / "insaf.db", check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA secure_delete=ON")     # deleting an applicant also wipes the bytes from the file
        self.con.executescript(SCHEMA)
        self.busy: set[int] = set()
        if s.seed_demo and not self.con.execute("SELECT 1 FROM jobs").fetchone():
            self.seed()

    @contextmanager
    def db(self):
        with self.lock, self.con:
            yield self.con

    def log(self, d, person: int, by: str, action: str, detail: str = ""):
        d.execute("INSERT INTO log(ts,person,by,action,detail) VALUES(?,?,?,?,?)", (now(), person, by, action, detail))

    # jobs

    def job(self, jid: int) -> dict:
        with self.db() as d:
            r = d.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        if not r:
            raise KeyError(jid)
        return {**dict(r), "criteria": json.loads(r["criteria"])}

    def jobs(self) -> list[dict]:
        with self.db() as d:
            ids = [r["id"] for r in d.execute("SELECT id FROM jobs ORDER BY id")]
            n = {r["job"]: r["n"] for r in d.execute("SELECT job,COUNT(*) n FROM people GROUP BY job")}
        return [{**self.job(i), "people": n.get(i, 0)} for i in ids]

    def save_job(self, title: str, place: str, criteria: list[dict], jid: int | None = None) -> dict:
        title = title.strip()
        if not title:
            raise Refused("اكتب اسم الوظيفة.")
        out, old = [], {c["id"]: c for c in self.job(jid)["criteria"]} if jid else {}
        top = max((int(i[1:]) for i in old), default=0)
        for c in criteria:
            text = re.sub(r"\s+", " ", c["text"]).strip()
            if not text:
                continue
            word = personal(text)
            if word:
                raise Refused(f"الشرط «{text}» عن صفة شخصية («{word}») لا عن القدرة على العمل. اكتب ما تحتاجه الوظيفة نفسها.")
            cid = c.get("id") if c.get("id") in old and c.get("id") not in [o["id"] for o in out] else None
            if not cid:
                top += 1
                cid = f"c{top}"
            out.append({"id": cid, "text": text, "must": bool(c.get("must")), "years": float(c.get("years") or 0)})
        if not any(c["must"] for c in out):
            raise Refused("أضف شرطاً أساسياً واحداً على الأقل.")
        if len(out) > 12:
            raise Refused("اثنا عشر شرطاً كحد أقصى. اترك ما يحسم القرار فعلاً.")
        out.sort(key=lambda c: not c["must"])
        with self.db() as d:
            if jid:
                same = sorted(json.dumps(c, sort_keys=True) for c in old.values()) == sorted(json.dumps(c, sort_keys=True) for c in out) and self.job(jid)["title"] == title
                d.execute("UPDATE jobs SET title=?,place=?,criteria=?,version=version+? WHERE id=?", (title, place.strip(), json.dumps(out, ensure_ascii=False), 0 if same else 1, jid))
            else:
                jid = d.execute("INSERT INTO jobs(title,place,criteria,created) VALUES(?,?,?,?)", (title, place.strip(), json.dumps(out, ensure_ascii=False), now())).lastrowid
        return self.job(jid)

    # applicants

    def row(self, pid: int) -> sqlite3.Row:
        with self.db() as d:
            r = d.execute("SELECT * FROM people WHERE id=?", (pid,)).fetchone()
        if not r:
            raise KeyError(pid)
        return r

    def add(self, jid: int, filename: str, data: bytes) -> dict:
        self.job(jid)
        if len(data) > MAX_FILE:
            raise Refused("حجم الملف أكبر من 5 ميغابايت.")
        lines, h = read_file(filename, data), hashlib.sha256(data).hexdigest()
        who, name = contacts(lines), guess_name(lines, filename)
        with self.db() as d:
            twin = d.execute("SELECT no FROM people WHERE job=? AND (hash=? OR (email<>'' AND email=?) OR (phone<>'' AND phone=?))", (jid, h, who["email"], who["phone"])).fetchone()
            if twin:
                raise Refused(f"هذا المتقدم موجود من قبل: متقدم {twin['no']}.")
            no = d.execute("SELECT COALESCE(MAX(no),0)+1 FROM people WHERE job=?", (jid,)).fetchone()[0]
            pid = d.execute("INSERT INTO people(job,no,name,email,phone,file,data,hash,lines,created) VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (jid, no, name, who["email"], who["phone"], filename, data, h, json.dumps(lines, ensure_ascii=False), now())).lastrowid
            self.log(d, pid, "النظام", "وصول السيرة")
        return {"id": pid, "no": no}

    def visible(self, r) -> tuple[list[dict], list[dict]]:
        """The CV as the model and the first reviewer get it."""
        keep, warn = screen(json.loads(r["lines"]))
        return [{"n": x["n"], "text": mask(x["text"], r["name"])} for x in keep], [{**w, "text": mask(w["text"], r["name"])} for w in warn]

    async def analyse(self, pid: int):
        r = self.row(pid)
        job = self.job(r["job"])
        if pid in self.busy:
            return
        self.busy.add(pid)
        try:
            lines, warn = self.visible(r)
            result, error = await understand(self.llm, self.s.model, job["title"], job["criteria"], lines, self.today()), ""
        except LLMError as e:
            result, warn, error = None, None, str(e)
        finally:
            self.busy.discard(pid)
        with self.db() as d:
            if result:
                d.execute("UPDATE people SET result=?,warnings=?,version=?,error='' WHERE id=?", (json.dumps(result, ensure_ascii=False), json.dumps(warn, ensure_ascii=False), job["version"], pid))
            else:
                d.execute("UPDATE people SET error=? WHERE id=?", (error, pid))

    def waiting(self) -> list[int]:
        with self.db() as d:
            return [r[0] for r in d.execute("SELECT p.id FROM people p JOIN jobs j ON j.id=p.job WHERE p.version<>j.version AND p.stage IN ('new','interview') ORDER BY p.id")]

    def brief(self, r, job: dict) -> dict:
        res = json.loads(r["result"]) if r["result"] else None
        cells = {x["id"]: {"status": x["status"], "note": x["note"]} for x in res["rows"]} if res else {}
        def n(must, status):
            return sum(cells.get(c["id"], {}).get("status") == status for c in job["criteria"] if c["must"] == must)
        return {"id": r["id"], "no": r["no"], "name": r["name"] if r["shown"] else "", "stage": r["stage"], "read": bool(res), "old": bool(res) and r["version"] != job["version"], "error": r["error"],
                "cells": cells, "must": n(True, "yes"), "must_part": n(True, "part"), "nice": n(False, "yes"), "warnings": len(json.loads(r["warnings"])), "created": r["created"]}

    def board(self, jid: int) -> dict:
        job = self.job(jid)
        with self.db() as d:
            rows = d.execute("SELECT id,no,name,stage,shown,result,version,error,warnings,created FROM people WHERE job=?", (jid,)).fetchall()
        people = sorted((self.brief(r, job) for r in rows), key=lambda p: (-p["must"], -p["must_part"], -p["nice"], p["no"]))
        return {"job": job, "people": people, "stages": {k: sum(p["stage"] == k for p in people) for k in STAGES}, "musts": sum(c["must"] for c in job["criteria"])}

    def person(self, pid: int) -> dict:
        r = self.row(pid)
        job, (lines, warn) = self.job(r["job"]), self.visible(r)
        res = json.loads(r["result"]) if r["result"] else None
        with self.db() as d:
            log = [dict(x) for x in d.execute("SELECT ts,by,action,detail FROM log WHERE person=? ORDER BY id", (pid,))]
        out = {**self.brief(r, job), "job": job, "lines": lines, "alerts": warn, "result": res, "log": log, "moves": MOVES[r["stage"]]}
        if r["shown"]:
            out.update(email=r["email"], phone=r["phone"], file=r["file"])
        return out

    def move(self, pid: int, stage: str, by: str, reason: str = "") -> dict:
        r, by, reason = self.row(pid), by.strip(), reason.strip()
        if not by:
            raise Refused("اختر اسم الموظف صاحب القرار.")
        if stage not in MOVES[r["stage"]]:
            raise Refused(f"لا يمكن النقل من «{STAGES[r['stage']]}» إلى «{STAGES.get(stage, stage)}».")
        if stage == "refused":
            if len(reason) < 5:
                raise Refused("اكتب سبب الاعتذار، مرتبطاً بشروط الوظيفة.")
            if personal(reason):
                raise Refused(f"السبب يذكر صفة شخصية («{personal(reason)}»). اربطه بشرط من شروط الوظيفة.")
        with self.db() as d:
            d.execute("UPDATE people SET stage=?,shown=MAX(shown,?) WHERE id=?", (stage, stage == "interview", pid))
            self.log(d, pid, by, {"interview": "دعوة إلى مقابلة", "offer": "تقديم عرض عمل", "hired": "تعيين", "refused": "اعتذار", "new": "إعادة إلى الجدد"}[stage], reason)
        return self.person(pid)

    def rename(self, pid: int, name: str, by: str) -> dict:
        if not self.row(pid)["shown"]:
            raise Refused("الاسم مخفي حتى قرار المقابلة.")
        with self.db() as d:
            d.execute("UPDATE people SET name=? WHERE id=?", (name.strip(), pid))
            self.log(d, pid, by or "موظف", "تصحيح الاسم")
        return self.person(pid)

    def original(self, pid: int) -> tuple[str, bytes]:
        r = self.row(pid)
        if not r["shown"]:
            raise Refused("الملف الأصلي مخفي حتى قرار المقابلة، لأن فيه الاسم والصورة.")
        return r["file"], r["data"]

    def delete(self, pid: int):
        self.row(pid)
        with self.db() as d:
            d.execute("DELETE FROM people WHERE id=?", (pid,))
            d.execute("DELETE FROM log WHERE person=?", (pid,))

    def table(self, jid: int) -> str:
        b, out = self.board(jid), io.StringIO()
        safe = lambda t: "'" + t if t[:1] in tuple("=+-@\t\r") else t      # a cell must not run as a formula in Excel  # noqa: E731
        w = csv.writer(out)
        w.writerow(["المتقدم", "المرحلة", "شروط أساسية متحققة"] + [safe(c["text"]) for c in b["job"]["criteria"]])
        for p in b["people"]:
            w.writerow([safe(p["name"] or f"متقدم {p['no']}"), STAGES[p["stage"]], f"{p['must']} من {b['musts']}"] +
                       [("أقل من المطلوب" if p["cells"][c["id"]]["status"] == "no" and "من أصل" in p["cells"][c["id"]]["note"] else STATUS[p["cells"][c["id"]]["status"]]) + (f" ({p['cells'][c['id']]['note']})" if p["cells"][c["id"]]["note"] else "") if c["id"] in p["cells"] else "" for c in b["job"]["criteria"]])
        return "\ufeff" + out.getvalue()

    # demo

    def seed(self):
        f = SAMPLES / "demo.json"
        if not f.exists():
            return
        demo = json.loads(f.read_text("utf-8"))
        for j in demo["jobs"]:
            job = self.save_job(j["title"], j["place"], j["criteria"])
            for p in j["people"]:
                data = (SAMPLES / "cvs" / p["file"]).read_bytes()
                pid = self.add(job["id"], p["file"], data)["id"]
                if p.get("result"):
                    with self.db() as d:
                        d.execute("UPDATE people SET result=?,warnings=?,version=? WHERE id=?",
                                  (json.dumps(p["result"], ensure_ascii=False), json.dumps(self.visible(self.row(pid))[1], ensure_ascii=False), job["version"], pid))
                for m in p.get("moves", []):
                    self.move(pid, m["stage"], m["by"], m.get("reason", ""))
