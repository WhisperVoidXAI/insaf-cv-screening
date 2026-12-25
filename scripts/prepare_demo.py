"""Reads the demo CVs with the model and saves the answers, so that the demo opens without a key."""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).parent)]
sys.stdout.reconfigure(encoding="utf-8")
from cvs import DEMO  # noqa: E402

from insaf.config import Settings  # noqa: E402
from insaf.llm import Gemini  # noqa: E402
from insaf.service import SAMPLES, Service  # noqa: E402

MOVES = {"cv-02.pdf": [{"stage": "interview", "by": "رنا"}]}


async def main():
    s = Settings(data_dir=Path(tempfile.mkdtemp()), seed_demo=False)
    svc, out = Service(s, Gemini(s, patience=70, tries=6)), []
    for j in DEMO:
        job, people = svc.save_job(j["title"], j["place"], j["criteria"]), []
        ids = [svc.add(job["id"], p["file"], (SAMPLES / "cvs" / p["file"]).read_bytes())["id"] for p in j["people"]]
        gate = asyncio.Semaphore(3)

        async def one(pid):
            async with gate:
                await svc.analyse(pid)
        await asyncio.gather(*map(one, ids))
        for p, pid in zip(j["people"], ids):
            r = svc.person(pid)
            if r["error"]:
                sys.exit(r["error"])
            text = {x["n"]: x["text"] for x in r["lines"]}
            print("==", p["file"], r["must"], "+", r["must_part"], "/", r["nice"], [a["code"] for a in r["alerts"]])
            for c, x in zip(job["criteria"], r["result"]["rows"]):
                print("  ", x["status"], c["text"], "|", x["note"], "|", " // ".join(text[n] for n in x["lines"]), "| ask:", x["ask"])
            print("   jobs", [(x["title"], x["start"], x["end"]) for x in r["result"]["jobs"]])
            people.append({"file": p["file"], "result": r["result"], "moves": MOVES.get(p["file"], [])})
        out.append({"title": j["title"], "place": j["place"], "criteria": j["criteria"], "people": people})
    (SAMPLES / "demo.json").write_text(json.dumps({"jobs": out}, ensure_ascii=False, indent=1), "utf-8")


asyncio.run(main())
