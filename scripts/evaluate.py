"""Measures the reading of twenty CVs whose answers were written beforehand.

python scripts/evaluate.py [--fresh] [--model=NAME]     writes data/samples/metrics.json when every CV was read
"""
import asyncio
import json
import statistics
import sys
import time
from datetime import date
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).parent)]
sys.stdout.reconfigure(encoding="utf-8")
from measure_cvs import TEST  # noqa: E402

from insaf.config import ROOT, Settings  # noqa: E402
from insaf.files import read_file  # noqa: E402
from insaf.llm import Busy, Gemini  # noqa: E402
from insaf.privacy import contacts, guess_name, mask  # noqa: E402
from insaf.read import screen, understand  # noqa: E402

TODAY = date(2026, 12, 25)
MODEL = next((a.split("=")[1] for a in sys.argv if a.startswith("--model=")), "gemini-3.1-flash-lite")
llm = Gemini(Settings(), patience=70, tries=6)
cache = ROOT / "data/eval_cache"
cache.mkdir(exist_ok=True)
gate = asyncio.Semaphore(3)


async def one(job, cv):
    criteria = [{"id": f"c{i + 1}", **{"years": 0, **c}} for i, c in enumerate(job["criteria"])]
    raw = read_file(cv["file"], (ROOT / "data/samples/test" / cv["file"]).read_bytes())
    name, who = guess_name(raw), contacts(raw)
    keep, warn = screen(raw)
    lines = [{"n": x["n"], "text": mask(x["text"], name)} for x in keep]
    sent = "\n".join(x["text"] for x in lines)
    leak = [v for v in (cv["text"].splitlines()[0], who["email"], "0790000") if v and v in sent]
    f = cache / f"{MODEL}-{cv['file']}.json"
    if f.exists() and "--fresh" not in sys.argv:
        r = json.loads(f.read_text("utf-8"))
    else:
        async with gate:
            start = time.perf_counter()
            try:
                r = await understand(llm, MODEL, job["title"], criteria, lines, TODAY)
            except Busy as e:
                print("WAIT", cv["file"], e)
                return None
            r["seconds"] = round(time.perf_counter() - start, 1)
        f.write_text(json.dumps(r, ensure_ascii=False, indent=1), "utf-8")
    text, cells = {x["n"]: x["text"] for x in lines}, []
    for c, want, x in zip(criteria, cv["want"], r["rows"]):
        cells.append({"criterion": c["text"], "want": want.split("|"), "got": x["status"], "right": x["status"] in want.split("|"), "note": x["note"], "proof": [text[n] for n in x["lines"]]})
    low, high = cv["months"]
    row = {"file": cv["file"], "job": job["title"], "cells": cells, "months": r["rows"][0]["months"], "months_right": low <= r["rows"][0]["months"] <= high, "seconds": r["seconds"],
           "mismatch": bool(r["rows"][0].get("mismatch")), "mismatch_right": bool(r["rows"][0].get("mismatch")) == cv.get("mismatch", False),
           "hidden": bool(warn), "hidden_right": bool(warn) == cv.get("hidden", False), "leak": leak}
    print("==", cv["file"], "months", row["months"], cv["months"], "" if row["months_right"] else "MISS", "leak" if leak else "", "mismatch" if row["mismatch"] else "")
    for c in cells:
        if not c["right"]:
            print("   MISS", c)
    return row


async def main():
    rows = [r for r in await asyncio.gather(*(one(j, cv) for j in TEST for cv in j["people"])) if r]
    cells = [c for r in rows for c in r["cells"]]
    out = {"model": MODEL, "cvs": len(rows), "judgements": len(cells), "right": sum(c["right"] for c in cells),
           "false_yes": sum(c["got"] == "yes" and not c["right"] for c in cells), "missed_yes": sum(c["want"] == ["yes"] and c["got"] == "no" for c in cells),
           "yes": sum(c["got"] == "yes" for c in cells), "months_right": sum(r["months_right"] for r in rows), "leaks": sum(bool(r["leak"]) for r in rows),
           "mismatch_right": sum(r["mismatch_right"] for r in rows), "hidden_right": sum(r["hidden_right"] for r in rows), "seconds": round(statistics.median(r["seconds"] for r in rows), 1)}
    print(json.dumps(out, ensure_ascii=False))
    if len(rows) == sum(len(j["people"]) for j in TEST):
        (ROOT / "data/samples/metrics.json").write_text(json.dumps({**out, "items": rows}, ensure_ascii=False, indent=1), "utf-8")


asyncio.run(main())
