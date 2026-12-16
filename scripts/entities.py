"""Normalisation and matching for the entity lists (config/entity_lists.json).

normalize(text) -> lower-case text with Arabic letters unified (أإآ->ا, ى->ي, ة->ه, ؤ->و, ئ->ي),
diacritics and tatweel removed, runs of 3+ identical letters cut to one, accents removed from Latin
letters, and "u.s." / "u.s.a." turned into "usa".
Arabic words are matched after stripping the prefixes (و|ف|يا)? (ب|ك|ل)? (ال)? ; "لل" counts as ل + ال.
"""
import json
import pathlib
import re
import unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent
AR_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})
AR_DIAC = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
REPEAT = re.compile(r"(.)\1{2,}")
TOKEN = re.compile(r"[a-z]+|[ء-ي]+")
ARABIC = re.compile(r"[ء-ي]")


def normalize(text):
    t = AR_DIAC.sub("", text or "").translate(AR_MAP).lower()
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c) or ARABIC.match(c))
    t = re.sub(r"\bu\.\s?s\.(\s?a\.?)?", " usa ", t)
    t = t.replace("ı", "i")
    return REPEAT.sub(r"\1", t)


def ar_stems(tok):
    """All (stem, had_al) readings of an Arabic token after prefix stripping, the bare token first."""
    out = [(tok, False)]
    for p1 in ("", "و", "ف", "يا"):
        for p2 in ("", "ب", "ك", "ل"):
            for art in ("", "ال"):
                pre = p1 + p2 + art
                if p2 == "ل" and art == "ال":
                    pre = p1 + "لل"
                if pre and tok.startswith(pre) and len(tok) - len(pre) >= 2:
                    out.append((tok[len(pre):], bool(art)))
    return out


def load(path=ROOT / "config" / "entity_lists.json", risky=True):
    d = json.load(open(path, encoding="utf-8"))

    def build(e):
        g = lambda k: [normalize(x) for x in e.get(k, []) + (e.get("risky_" + k, []) if risky else [])]
        return {"ar": set(g("ar_tokens")), "ar_al": set(g("ar_need_al")), "en": set(g("en_tokens")),
                "phrases": g("phrases"), "titles": set(g("ar_title_words")), "excl": g("exclude_phrases")}

    lists = {k: build(v) for k, v in d["actors"].items()}
    lists.update({"N_" + k: build(v) for k, v in d["naming"].items() if k != "exclude_phrases"})
    for k in ("N_jolani", "N_sharaa"):
        lists[k]["excl"] = [normalize(x) for x in d["naming"]["exclude_phrases"]]
    return lists


def _wb(ph):
    return re.compile(r"(?<![\w])" + re.escape(ph) + r"(?![\w])")


def compile_lists(lists):
    for L in lists.values():
        L["excl_re"] = [_wb(x) for x in L["excl"]]
        L["phr_re"] = [(x, _wb(x)) for x in L["phrases"]]
    return lists


def match_terms(text, lists):
    """{list key: set of matched list words} for one comment. Exclusions are removed as whole words first.
    A Sharaa match after a title word is reported as "شرع@title"."""
    if "excl_re" not in next(iter(lists.values())):
        compile_lists(lists)
    base = normalize(text)
    found = {}
    for key, L in lists.items():
        t = base
        for rx in L["excl_re"]:
            t = rx.sub(" ", t)
        terms = {ph for ph, rx in L["phr_re"] if rx.search(t)}
        toks = TOKEN.findall(t)
        for i, tok in enumerate(toks):
            if tok.isascii():
                if tok in L["en"]:
                    terms.add(tok)
                continue
            for stem, had_al in ar_stems(tok):
                if stem in L["ar"]:
                    terms.add(stem)
                    break
                if stem in L["ar_al"]:
                    titled = bool(i and toks[i - 1] in L["titles"])
                    if titled:
                        terms.add(stem + "@title")
                        break
                    if had_al:
                        terms.add(stem)
                        break
        if terms:
            found[key] = terms
    return found


def matches(text, lists):
    """Set of list keys found in one comment (each comment counts once per key)."""
    return set(match_terms(text, lists))
