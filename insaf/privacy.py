"""What the model and the first reviewer must not see: who the person is rather than what they can do."""
from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LINK = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin|facebook|instagram|github|behance|x|twitter)\.com/\S*", re.I)
PHONE = re.compile(r"(?<![\w/.-])(?!(?:19|20)\d\d\s*-\s*(?:19|20)\d\d)\+?\d(?:[ \-()]{0,2}\d){8,14}(?![\w/-])")
# «label: value» up to the next separator
LABEL = re.compile(
    r"(?:(?<=[|،,;؛•·\-–])\s*|^\s*|(?=[^|،,;؛•·:]{2,30}[:：]))(?:(?:تاريخ|سنة|مكان|محل)\s+(?:الميلاد|الولادة)(?:\s+و(?:تاريخ|مكان)\S*)?|الميلاد|مواليد|العمر|السن|الجنس(?!ي)|الجنسية|الحالة\s+(?:الاجتماعية|العائلية)|الديانة|الدين|عدد\s+(?:الأبناء|الأولاد|الأطفال)|"
    r"الرقم\s+الوطني|رقم\s+الهوية|(?:حالة\s+)?(?:الخدمة\s+العسكرية|التجنيد)|الطول|الوزن|"
    r"(?:date|place|year)\s+of\s+birth|\bborn\b|\bD\.?O\.?B\b|\bage\b|\bgender\b|\bsex\b|\bnationality\b|\bmarital\s+status\b|\breligion\b|\bchildren\b|\bmilitary\s+(?:service|status)\b|\bnational\s+(?:id|number)\b)"
    r"\s*[:：\-–]?\s*[^|،,;؛•·\n]*", re.I)
WORDS = re.compile(
    r"(?<!\w)(?:[أا]عزب|عزباء|متزوج[ة]?|مطلق[ة]?|[أا]رمل[ة]?|(?:أب|أم)\s+ل\S+(?:\s+(?:أطفال|أبناء|أولاد))?|عمر[يه]\s+\d+\s*(?:سنة|عاما?)?|[أا]بلغ\s+(?:من\s+العمر\s+)?\d+\s*(?:سنة|عاما?)|"
    r"ل?رعاية\s+(?:الأسرة|أسرتي|أطفالي|أولادي|والدت?ي)|إجازة\s+أمومة|و?(?:لدي|لديه|لديها)\s+(?:طفل|طفلان|طفلين|ولد|بنت|أطفال|أولاد)|maternity\s+leave|parental\s+leave|\d+\s+years?\s+old|\bmarried\b|\bunmarried\b|\bdivorced\b|\bwidowed\b|\b(?:fe)?male\b|\b(?:father|mother)\s+of\s+\w+)(?!\w)", re.I)
HEADINGS = re.compile(r"سيرة|ذاتية|السيرة|curriculum|vitae|resume|résumé|\bcv\b|الاسم|name|معلومات|بيانات|شخصية|personal|contact|التواصل|profile|الملف|العنوان|address|هاتف|phone|email|البريد", re.I)
TITLES = re.compile(r"محاسب|مطور|مهندس|مدير|موظف|مسؤول|مندوب|سائق|أخصائي|اخصائي|مساعد|معلم|ممرض|فني|مشرف|مصمم|محلل|منسق|خبر|developer|engineer|accountant|manager|officer|specialist|assistant|designer|analyst|teacher|nurse|driver|agent|representative|supervisor|experience|skills|summary|jordan|الأردن|عمان", re.I)
GONE = "[محذوف]"
# subjects no criterion, question or refusal may rest on
PERSONAL = re.compile(
    r"(?<!\w)(?:و?ال)?(?:(?:ذكور|ذكر(?=\s*(?:فقط|أو|$)))|إناث|انثى|أنثى|شاب[ةه]?|بنات|فتاة|رجال|نساء|سيدات|[أا]عزب|عزباء|متزوج(?:[ةه]|ون|ين|ات)?|زواج|زوج[ةهك]?|خطوب[ةه]|مخطوب[ةه]|حامل|حمل(?=\s*(?:و|أو|\?|؟|$))|إنجاب|(?:أطفال|أبناء|أولاد)(?:كم?|كن)|(?:لديكم?|عندكم?)\s+(?:أطفال|أبناء|أولاد)|"
    r"ديان[ةه]|مسلم[ةه]?|مسيحي[ةه]?|محجب[ةه]|حجاب|جنسي[ةه]|جنسيتك|عمركم?|العمر(?!\s+الافتراضي)|السن|حسن[ةه]? المظهر|المظهر|صور[ةه] شخصي[ةه]|عرق|قبيل[ةه]|عشير[ةه]|إعاق[ةه]|"
    r"males?|females?|gender|married|marital|pregnan\w+|religion|muslim|christian|nationality|age|years old|good looking|appearance|disabilit\w+|ethnicity)(?!\w)", re.I)
AGE = re.compile(r"(?:تحت|دون|فوق|لا يتجاوز|لا تتجاوز|أقل من|أصغر من|أكبر من|بين)\s+(?:سن\s+)?(?:ال)?\d{2}\s*(?:سنة|عام|و\s*\d{2}\s*(?:سنة|عام))", re.I)


def personal(text: str) -> str:
    """The word that ties a criterion, question or reason to who somebody is. Empty when there is none."""
    m = PERSONAL.search(text) or AGE.search(text)
    return m.group().strip() if m else ""


def guess_name(lines: list[dict], filename: str = "") -> str:
    """The name is nearly always at the top. The employee can correct it."""
    seen = [r["text"] for r in lines if not r["hidden"]][:8]
    for t in seen:
        m = re.search(r"(?:الاسم(?:\s+الكامل)?|\bname)\s*[:：\-|]\s*([^|،,\d]{4,60})", t, re.I)
        if m:
            return m.group(1).strip()
    for t in seen:
        t = re.split(r"\s*[|،,–—/(]\s*|\s-\s", t)[0].strip()
        words = t.split()
        if 2 <= len(words) <= 5 and not re.search(r"[\d@:.]{2}|\d|@|:", t) and not HEADINGS.search(t) and not TITLES.search(t):
            return t
    return re.sub(r"\.\w+$", "", filename).replace("_", " ").strip()


def loose(word: str) -> str:
    return re.sub("[أإآا]", "[أإآا]", re.sub("[ىي]", "[ىي]", re.sub("[ةه]", "[ةه]", re.escape(word))))


def mask(text: str, name: str) -> str:
    t = EMAIL.sub(GONE, text)
    t = LINK.sub(GONE, t)
    t = LABEL.sub(GONE, t)
    t = PHONE.sub(GONE, t)
    t = WORDS.sub(GONE, t)
    parts = [w for w in name.split() if len(w) > 2 and w not in ("عبد", "أبو", "ابو", "ابن", "bin", "Abu")]
    if len(name) > 4:
        t = re.sub(rf"(?<!\w){r'\s+'.join(loose(w) for w in name.split())}(?!\w)", GONE, t, flags=re.I)
        t = re.sub(rf"(?<!\w)(?:{'|'.join(loose(w) for w in parts)})(?:\s+(?:{'|'.join(loose(w) for w in parts)}))+(?!\w)", GONE, t, flags=re.I) if len(parts) > 1 else t
    return re.sub(rf"(?:{re.escape(GONE)}[\s|،,.\-–]*)+(?={re.escape(GONE)})", "", t).strip()


def contacts(lines: list[dict]) -> dict:
    t = "\n".join(r["text"] for r in lines if not r["hidden"])
    e, p = EMAIL.search(t), PHONE.search(t)
    return {"email": e.group().lower() if e else "", "phone": re.sub(r"[^\d+]", "", p.group()) if p else ""}
