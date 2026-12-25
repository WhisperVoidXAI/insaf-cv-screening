"""Turns a CV file into lines of text, and tells apart what a person can see from what is hidden."""
from __future__ import annotations

import ctypes
import io
import re
import unicodedata
import zipfile
from xml.etree import ElementTree

import pypdfium2 as pdfium
import pypdfium2.raw as raw

MAX_PAGES, MAX_LINES = 8, 400
AR = re.compile(r"[\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufeff]")
MARKS = re.compile(r"[\u064b-\u0652\u0640\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
FLIP = str.maketrans("()[]{}<>«»", ")(][}{><»«")
NUMBER = re.compile(r"[+%]?\d+(?:[./,:\-]\d+)*[+%]?")


class BadFile(ValueError):
    pass


def side(ch: str) -> str:
    """R for Arabic letters, L for Latin letters, D for digits, empty for the rest."""
    if ch.isdigit():
        return "D"
    b = unicodedata.bidirectional(ch)
    return "R" if b in ("R", "AL") else "L" if b == "L" else ""


def logical(visual: str, rtl: bool) -> str:
    """Characters as they stand on the page, left to right, back in reading order."""
    if not AR.search(visual):
        return visual
    s, out = visual[::-1] if rtl else visual, []
    inner = "LD" if rtl else "RD"
    i = 0
    while i < len(s):
        if side(s[i]) not in inner or not side(s[i]):
            out.append(s[i])
            i += 1
            continue
        j = i
        while j < len(s) and side(s[j]) in ("", *inner) and s[j] != "|":
            j += 1
        chunk = s[i:j]
        last = max((k for k, c in enumerate(chunk) if side(c) == inner[0]), default=-1) + 1
        if last:                                        # a phrase in the other direction
            piece = chunk[:last][::-1]
            out.append(piece if rtl else NUMBER.sub(lambda m: m.group()[::-1], piece))
        out.append(NUMBER.sub(lambda m: m.group()[::-1], chunk[last:]) if rtl else chunk[last:])
        i = j
    text = re.sub(r"%(\d+(?:[.,]\d+)*)(?![\d%])", r"\1%", "".join(out))
    for a, b in ("()", "[]", "«»"):                     # programs disagree on which way a mirrored bracket is stored
        if text.count(a) != text.count(b) or text.find(b) < text.find(a):
            turn = iter(range(len(text)))
            text = re.sub(f"[{re.escape(a + b)}]", lambda _: b if next(turn) % 2 else a, text)
    return text


def shape(ch: str) -> str:
    """Letters of one Arabic glyph, stored left to right as every glyph on the line is."""
    if len(ch) < 2 or not AR.match(ch):
        return ch
    last = "ىةاأإآ" if re.search("[ىةاأإآ]", ch) else "ي" if re.fullmatch("[فلي]+", ch) else ""
    return "".join(c for c in ch if c in last) + "".join(c for c in ch if c not in last) if last else ch


def pdf_lines(data: bytes) -> list[dict]:
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as e:
        raise BadFile("تعذّر فتح ملف PDF. قد يكون تالفاً أو محمياً بكلمة مرور.") from e
    try:
        if len(doc) > MAX_PAGES:
            raise BadFile(f"الملف أطول من {MAX_PAGES} صفحات. هل هو سيرة ذاتية؟")
        rows = [r for n, page in enumerate(doc) for r in page_rows(page, n + 1)]
    finally:
        doc.close()
    arabic = sum(len(AR.findall(r["text"])) for r in rows) > sum(len(re.findall(r"[A-Za-z]", r["text"])) for r in rows)
    for r in rows:
        ar, en = len(AR.findall(r["text"])), len(re.findall(r"[A-Za-z]", r["text"]))
        r["text"] = logical(r["text"], arabic or ar >= en)
    return rows


def rows_of(chars: list[dict]) -> list[list[dict]]:
    """Characters that stand on the same line, from the top of the page down."""
    lines: list[list[dict]] = []
    for c in sorted((c for c in chars if not c["marked"]), key=lambda c: -c["y"]):
        if lines and abs(lines[-1][0]["y"] - c["y"]) < .25 * max(c["size"], lines[-1][0]["size"]):
            lines[-1].append(c)
        else:
            lines.append([c])
    for c in chars:                                     # a letter with its mark is often stored a little off the line
        if c["marked"]:
            near = min(lines, key=lambda w: abs(w[0]["y"] - c["y"]), default=None)
            if near and abs(near[0]["y"] - c["y"]) < .9 * max(o["size"] for o in near):
                near.append(c)
            else:
                lines.append([c])
    return sorted(lines, key=lambda w: -w[0]["y"])


def in_order(chars: list[dict], W: float) -> list[list[dict]]:
    """Lines of the page. Two columns are read one after the other, not across."""
    lines, best = rows_of(chars), None
    for x in range(int(W * .22), int(W * .78), 3):
        def crosses(line, x=x):
            left, right = [c["r"] for c in line if c["x"] < x], [c["l"] for c in line if c["x"] >= x]
            return bool(left and right) and min(right) - max(left) < 10 or any(c["l"] < x - 3 and c["r"] > x + 3 for c in line)
        top = max((i + 1 for i, line in enumerate(lines[:8]) if crosses(line)), default=0)      # a heading over both columns
        body = lines[top:]
        if any(crosses(line) for line in body):
            continue
        rest = [c for line in body for c in line]
        sides = [rows_of([c for c in rest if c["x"] < x]), rows_of([c for c in rest if c["x"] >= x])]
        if min(map(len, sides)) < 4 or best and best[0] <= top:
            continue
        # dates set against the far edge are not a column: they stand beside a job title
        if any(sum(bool(re.search(r"\d{4}", "".join(c["ch"] for c in sorted(line, key=lambda c: c["x"])))) for line in side) > .5 * len(side) for side in sides):
            continue
        arabic = sum(bool(AR.match(c["ch"])) for c in chars) * 2 > len(chars)
        best = top, lines[:top] + (sides[1] + sides[0] if arabic else sides[0] + sides[1])
    return best[1] if best else lines


def page_rows(page, number: int) -> list[dict]:
    text, W, H = page.get_textpage(), *page.get_size()
    look = page.render(scale=2).to_pil().convert("L")
    glyphs: dict[tuple, dict] = {}
    for i in range(text.count_chars()):
        ch = chr(raw.FPDFText_GetUnicode(text.raw, i))
        if raw.FPDFText_IsGenerated(text.raw, i) == 1 or ch < " " or ch in "\ufffe\uffff":
            continue
        x, y = ctypes.c_double(), ctypes.c_double()
        raw.FPDFText_GetCharOrigin(text.raw, i, x, y)
        l, b, r, t = text.get_charbox(i, loose=True)
        # letters drawn as one shape (لا, or a letter with its mark) share one origin: they are one glyph
        g = glyphs.setdefault((round(x.value, 1), round(y.value, 1)) if AR.match(ch) or MARKS.match(ch) or r - l < .1 else (i,), {"ch": "", "y": y.value, "l": l, "r": r, "b": b, "t": t})
        g["ch"] = g["ch"] + ch if l >= g["l"] else ch + g["ch"]
        g.update(l=min(g["l"], l), r=max(g["r"], r), b=min(g["b"], b), t=max(g["t"], t))
    chars, spaces = [], []
    for g in glyphs.values():
        ch = MARKS.sub("", unicodedata.normalize("NFKC", g["ch"]))
        if ch and not ch.strip():
            spaces += [(g["r"] - g["l"]) / max(g["t"] - g["b"], 1)] if g["r"] - g["l"] > .3 else []
            continue
        ch = shape(ch.replace(" ", ""))
        if MARKS.search(g["ch"]) and any(o["marked"] and o["ch"] == ch and abs(o["l"] - g["l"]) < 2 and abs(o["y"] - g["y"]) < 12 for o in chars):
            continue                                    # a letter and the mark over it, each stored as both
        if ch:
            chars.append({**g, "ch": ch, "x": (g["l"] + g["r"]) / 2, "size": max(g["t"] - g["b"], 1), "marked": bool(MARKS.search(g["ch"])) or bool(AR.match(ch)) and g["t"] - g["b"] < 2.2})
    space = min(.25, max(.12, sorted(spaces)[len(spaces) // 2])) if spaces else .17
    out = []
    for line in in_order(chars, W):
        words, end, line_box, was, size = [[]], None, True, False, max(c["size"] for c in line)
        for c in sorted(line, key=lambda c: c["x"]):
            gap = c["l"] - end if end is not None else 0
            loose = line_box and c["size"] > .9 * size      # boxes drawn tight around the ink leave wider gaps
            if gap > (1.3 if c["marked"] or was else .55 if loose else .75) * space * size:
                if words[-1]:
                    words.append([])
                if gap > 2 * size:
                    words[-1:] = [[{**c, "ch": "|"}], []]
            words[-1].append(c)
            end, line_box, was = max(end or c["r"], c["r"]), c["size"] > .9 * size, c["marked"]
        for hidden in (False, True):
            keep = [w for w in words if w and unseen(w, size, look, W, H) == hidden or w and w[0]["ch"] == "|" and not hidden]
            t = re.sub(r"^[|\s]+|[|\s]+$", "", " ".join("".join(c["ch"] for c in w) for w in keep))
            if t:
                out.append({"text": t, "hidden": hidden, "page": number})
    return out


def unseen(word: list[dict], size: float, look, W: float, H: float) -> bool:
    """Nothing to see where the word should be: same colour as the paper, under a shape, off the page or tiny."""
    if word[0]["ch"] == "|":
        return False
    l, r, b, t = min(c["l"] for c in word), max(c["r"] for c in word), min(c["b"] for c in word), max(c["t"] for c in word)
    if t - b < .3 * size and AR.match(word[0]["ch"]):   # some fonts store no real box for a joined shape: look around it
        l, r, b, t = l - .4 * size, r + .4 * size, b - .3 * size, t + .3 * size
    if size < 4 or r < 0 or l > W or t < 0 or b > H:
        return True
    box = (max(0, int(l * 2)), max(0, int((H - t) * 2)), min(look.width, int(r * 2) + 1), min(look.height, int((H - b) * 2) + 1))
    if box[2] <= box[0] or box[3] <= box[1]:
        return True
    low, high = look.crop(box).getextrema()
    return high - low < 45


NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def docx_lines(data: bytes) -> list[dict]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 20_000_000:
                raise BadFile("ملف Word كبير جداً.")
            xml = z.read(info)
        if b"<!DOCTYPE" in xml[:2000]:
            raise BadFile("ملف Word غير صالح.")
        root = ElementTree.fromstring(xml)
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as e:
        raise BadFile("تعذّر فتح ملف Word. احفظه بصيغة docx أو PDF.") from e
    rows = []

    def paragraph(p) -> dict[bool, str]:
        got = {False: "", True: ""}
        for run in p.iter(f"{NS}r"):
            pr = run.find(f"{NS}rPr")
            def val(tag, pr=pr):
                e = pr.find(NS + tag) if pr is not None else None
                return None if e is None else e.get(f"{NS}val", "on")
            shade = pr.find(f"{NS}shd") if pr is not None else None
            hidden = val("vanish") not in (None, "0", "false") or (val("color") or "").upper() == "FFFFFF" and shade is None or (val("sz") or "20").isdigit() and int(val("sz") or 20) < 8
            for e in run:
                got[hidden] += (e.text or "") if e.tag == f"{NS}t" else " " if e.tag in (f"{NS}tab", f"{NS}br") else ""
        return got

    def walk(node):
        for e in node:
            if e.tag == f"{NS}p":
                for hidden, t in paragraph(e).items():
                    if t.strip():
                        rows.append({"text": t, "hidden": hidden, "page": 1})
            elif e.tag == f"{NS}tr":                    # one line per table row
                cells = [" ".join(t for p in c.iter(f"{NS}p") for h, t in paragraph(p).items() if not h and t.strip()) for c in e.findall(f"{NS}tc")]
                if any(cells):
                    rows.append({"text": " | ".join(c for c in cells if c), "hidden": False, "page": 1})
                bad = " ".join(paragraph(p)[True] for p in e.iter(f"{NS}p")).strip()
                if bad:
                    rows.append({"text": bad, "hidden": True, "page": 1})
            else:
                walk(e)
    walk(root)
    return rows


def read_file(name: str, data: bytes) -> list[dict]:
    """[{n, text, hidden, page}] for a PDF, Word or text file."""
    if data[:1024].lstrip().startswith(b"%PDF"):
        rows = pdf_lines(data)
    elif data[:2] == b"PK":
        rows = docx_lines(data)
    elif name.lower().endswith((".txt", ".md")):
        rows = [{"text": t, "hidden": False, "page": 1} for t in data.decode("utf-8-sig", "replace").splitlines()]
    else:
        raise BadFile("الأنواع المقبولة: PDF و Word (docx) ونص.")
    clean = []
    for r in rows:
        t = re.sub(r"\s+", " ", MARKS.sub("", unicodedata.normalize("NFKC", r["text"]))).strip()
        if t:
            clean.append({"n": len(clean) + 1, "text": t, "hidden": r["hidden"], "page": r["page"]})
    if sum(len(r["text"]) for r in clean if not r["hidden"]) < 80:
        raise BadFile("لا يوجد نص كافٍ في الملف. إذا كانت السيرة صورة ممسوحة ضوئياً فاطلب نسخة نصية.")
    return clean[:MAX_LINES]
