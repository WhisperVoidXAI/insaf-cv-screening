"""Draws the made-up CVs as PDF and Word files. Needs Playwright and Microsoft Edge: python scripts/make_cvs.py [demo|test]"""
import html
import io
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parents[1]

CSS = """@page{size:A4;margin:0}*{box-sizing:border-box}body{margin:0;font:13px/1.75 "Segoe UI";color:#222}.p{padding:46px 54px}h1{font-size:25px;margin:0;line-height:1.4}h2{font-size:15px;margin:16px 0 4px;border-bottom:1px solid #999}
.c{color:#555}.j{display:flex;justify-content:space-between;font-weight:600;margin-top:7px;gap:20px}.j span{font-weight:400;white-space:nowrap}ul{margin:2px 0;padding-inline-start:20px}.h{color:#fff;font-size:7px}
.bar .top{background:#234;color:#fff;padding:30px 54px}.bar .top .c{color:#dde}.bar .p{padding-top:14px}
.side{display:grid;grid-template-columns:31% 69%;min-height:297mm}.side aside{background:#eef1f3;padding:46px 24px}.side .p{padding:46px 34px}"""


def parts(text):
    lines = [x.strip() for x in text.strip().splitlines()]
    n = next(i for i, x in enumerate(lines) if x.startswith("#"))
    blocks = []
    for x in lines[n:]:
        if x.startswith("#"):
            blocks.append([x[1:].strip(), []])
        else:
            blocks[-1][1].append(x)
    return lines[0], lines[1:n], blocks


def draw(cv):
    name, contact, blocks = parts(cv["text"])
    e = html.escape

    def block(title, rows):
        out = f"<h2>{e(title)}</h2>"
        for x in rows:
            if x[0] == ">":
                job, _, when = x[1:].partition("|")
                out += f"<div class=j>{e(job.strip())}<span>{e(when.strip())}</span></div>"
            elif x[0] == "-":
                out += f"<ul><li>{e(x[1:].strip())}</li></ul>"
            elif x[0] == "~":
                out += f"<div class=h dir=ltr>{e(x[1:].strip())}</div>"
            else:
                out += f"<div>{e(x)}</div>"
        return out
    rtl = len(re.findall("[؀-ۿ]", cv["text"])) > len(re.findall("[A-Za-z]", cv["text"]))
    head = f"<h1>{e(name)}</h1>" + "".join(f"<div class=c>{e(c)}</div>" for c in contact)
    if cv["look"] == "side":
        jobs = [b for b in blocks if any(r[0] in ">-" for r in b[1])]
        rest = [b for b in blocks if b not in jobs]
        side = f"<h1>{e(name)}</h1>" + "".join(f"<div class=c>{e(x.strip())}</div>" for c in contact for x in c.split("|"))
        body = f"<div class=side><aside>{side}{''.join(block(*b) for b in rest)}</aside><div class=p>{''.join(block(*b) for b in jobs)}</div></div>"
    elif cv["look"] == "bar":
        body = f"<div class=bar><div class=top>{head}</div><div class=p>{''.join(block(*b) for b in blocks)}</div></div>"
    else:
        body = f"<div class=p>{head}{''.join(block(*b) for b in blocks)}</div>"
    return f'<!doctype html><html lang="{"ar" if rtl else "en"}" dir="{"rtl" if rtl else "ltr"}"><style>{CSS}{cv.get("css", "")}</style><body>{body}</body></html>'


def word(text):
    name, contact, blocks = parts(text)
    rows = [name, *contact] + [r.lstrip("->~ ") for t, b in blocks for r in [t, *b]]
    body = "".join(f'<w:p><w:pPr><w:bidi/></w:pPr><w:r><w:rPr><w:rtl/></w:rPr><w:t xml:space="preserve">{html.escape(r)}</w:t></w:r></w:p>' for r in rows)
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
    return f.getvalue()


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    if "test" in sys.argv:
        from measure_cvs import TEST as sets
        folder = ROOT / "data/samples/test"
    else:
        from cvs import DEMO as sets
        folder = ROOT / "data/samples/cvs"
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        page = b.new_page()
        for cv in [c for j in sets for c in j["people"]]:
            if cv["look"] == "word":
                (folder / cv["file"]).write_bytes(word(cv["text"]))
                continue
            page.set_content(draw(cv))
            page.pdf(path=folder / cv["file"], format="A4", print_background=True)
        b.close()
