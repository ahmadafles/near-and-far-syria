"""Title keyword matching with Arabic normalisation and the co-occurrence rule.

Rule (NOTES.md, 9 Dec 2026): a video qualifies if its title has a strong term,
or an ambiguous term plus another term in the title, or an ambiguous term in the
title plus a strong term in the description.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "config" / "keywords.json").read_text(encoding="utf-8"))

_DIAC = re.compile(r"[ً-ْٰـ]")  # harakat, dagger alef, tatweel


def normalise(text: str) -> str:
    t = _DIAC.sub("", text or "")
    t = re.sub("[أإآٱ]", "ا", t)
    t = t.replace("ة", "ه").replace("ى", "ي")
    return t.lower()


def _forms(word: str):
    """The word plus versions with one clitic and/or the article stripped."""
    out = {word}
    stems = {word}
    if len(word) > 3 and word[0] in "وفبلك":
        stems.add(word[1:])
    for s in list(stems):
        out.add(s)
        for art in ("ال", "لل"):
            if s.startswith(art) and len(s) > len(art) + 1:
                out.add(s[len(art):])
    return out


_C = {}
for lang, d in CFG.items():
    if lang.startswith("_"):
        continue
    _C[lang] = {
        "sw": [re.compile(p) for p in d["strong_word"]],
        "sp": [re.compile(p) for p in d["strong_phrase"]],
        "aw": [re.compile(p) for p in d["ambiguous_word"]],
        "ap": [re.compile(p) for p in d.get("ambiguous_phrase", [])],
    }


def hits(text: str, lang: str):
    """Return (strong_terms, ambiguous_terms) found in text."""
    t = normalise(text)
    c = _C[lang]
    # \w covers Arabic letters but not Arabic punctuation (؟ ، ؛), which the old range wrongly glued to words.
    words = re.findall(r"\w+", t)
    strong, amb = set(), set()
    for w in words:
        fs = _forms(w) if lang == "ar" else {w}
        for f in fs:
            for p in c["sw"]:
                if p.search(f):
                    strong.add(f)
            for p in c["aw"]:
                if p.search(f):
                    amb.add(f)
    for p in c["sp"]:
        m = p.search(t)
        if m:
            strong.add(m.group(0))
    for p in c["ap"]:
        m = p.search(t)
        if m:
            amb.add(m.group(0))
    return strong, amb


def candidate(title: str, lang: str) -> bool:
    """Cheap pre-filter: any strong or ambiguous term in the title."""
    s, a = hits(title, lang)
    return bool(s or a)


def qualifies(title: str, description: str, lang: str):
    """Apply the full rule. Returns (bool, reason)."""
    s, a = hits(title, lang)
    if s:
        return True, "strong:" + "|".join(sorted(s))
    if a:
        if len(a) >= 2:
            return True, "two_ambiguous:" + "|".join(sorted(a))
        ds, _ = hits(description or "", lang)
        if ds:
            return True, "ambiguous+desc:" + "|".join(sorted(a | ds))
        return False, "ambiguous_only:" + "|".join(sorted(a))
    return False, "none"


if __name__ == "__main__":
    tests = [
        ("ar", "انفجار في منطقة المزة جنوب غرب دمشق", "", True),
        ("ar", "والسوريون يحتفلون بسقوط النظام", "", True),
        ("ar", "الشرع يلتقي وفداً أمريكياً", "الرئيس السوري أحمد الشرع", True),
        ("ar", "أحكام الشرع في الزكاة", "برنامج ديني", False),
        ("ar", "الأسد يفوز على النمور في الدوري", "كرة قدم", False),
        ("ar", "حلبة الملاكمة تشتعل", "", False),
        ("ar", "بشار الأسد يغادر إلى موسكو", "", True),
        ("ar", "ماذا يحدث في ديرالزور؟", "", True),
        ("ar", "عمل سوريالي جديد", "", False),
        ("ar", "ماذا جرى ليهود سوريا؟ | الأخبار", "", True),
        ("ar", "هل ستفقد السوريات المزيد من الحقوق؟", "", True),
        ("ar", "من المغرب إلى سوريا، كيف ستتعامل ألمانيا", "", True),
        ("en", "International flights resume at Damascus airport | AJ #shorts", "", True),
        ("en", "Golani brigade moves north", "Israeli army", False),
        ("en", "Israel expands into Golan buffer zone", "Syria's new rulers", True),
        ("en", "Fighting near Deir ez-Zor", "", True),
        ("en", "Who is Ahmed al-Sharaa?", "", True),
        ("ar", "الدفاعات السعودية تدمر صاروخين باليستيين", "", False),
        ("ar", "زيارة مفاجئة للنجم المغربي لمدينة القنيطرة", "", False),
        ("ar", "تفجير إسرائيلي بريف القنيطرة الجنوبي", "", True),
        ("ar", "مسير التحرير بالذكرى الثانية لـ\"ردع العدوان\"", "", True),
        ("ar", "ماذا يعني بقاء القوات الإسرائيلية في جبل الشيخ؟", "التوغل في سوريا", True),
    ]
    ok = 0
    for lang, t, d, exp in tests:
        got, why = qualifies(t, d, lang)
        ok += got == exp
        print("OK " if got == exp else "BAD", lang, got, why, "|", t)
    print(f"{ok}/{len(tests)} passed")
