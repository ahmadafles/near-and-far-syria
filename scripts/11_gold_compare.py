"""Human-human agreement on the gold sample (Ahmad vs coder 2, codebook v3). Codes only, no comment text written out.
Usage: python -I -X utf8 scripts/11_gold_compare.py
Writes outputs/coding/gold400_agreement.txt and gold400_compare.csv (codes, no text)."""
import csv, pathlib, warnings
from collections import Counter
import openpyxl

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
C = ROOT / "outputs" / "coding"
FILES = {"A": C / "gold400_ahmad_filled.xlsx", "B": C / "gold400_coder2_filled.xlsx"}
SPEC, EMO = "يتحدث عن شيء محدد", "رد فعل عاطفي فقط"


def code(x):
    return str(x).split()[0] if x else ""


def kappa(a, b):
    n = len(a)
    if n == 0:
        return float("nan"), float("nan"), 0
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n / n
    return po, ((po - pe) / (1 - pe) if pe < 1 else float("nan")), n


def load(f):
    out = {}
    for r in openpyxl.load_workbook(f, data_only=True)["التصنيف"].iter_rows(min_row=2, values_only=True):
        out[int(r[0])] = {"rel": r[3] or "", "top": [code(t) for t in r[4:7] if t], "tone": code(r[7]),
                          "unsure": bool(r[8]), "note": bool(r[9])}
    return out


A, B = load(FILES["A"]), load(FILES["B"])
key = {int(r["n"]): r for r in csv.DictReader(open(C / "_key_gold400.csv", encoding="utf-8-sig"))}
ns = sorted(A)
assert ns == sorted(B) == sorted(key)
L = []


def line(name, po, k, n):
    L.append(f"{name}: agreement {po:.0%}, kappa {k:.2f} (n {n})")


def block(sub, tag):
    L.append(f"\n== {tag} ==")
    line("type (3 values)", *kappa([A[n]["rel"] for n in sub], [B[n]["rel"] for n in sub]))
    line("specific vs not (H relevance)", *kappa([A[n]["rel"] == SPEC for n in sub], [B[n]["rel"] == SPEC for n in sub]))
    both = [n for n in sub if A[n]["rel"] == B[n]["rel"] == SPEC]
    line("first topic exact (both specific)", *kappa([A[n]["top"][0] for n in both], [B[n]["top"][0] for n in both]))
    for nm, test in [("foreign F1-F6 anywhere (H1)", lambda t: t[0] == "خ" and t != "خ7"),
                     ("foreign incl F7", lambda t: t[0] == "خ"),
                     ("domestic D anywhere (H2)", lambda t: t[0] == "د"),
                     ("security or economy D4/D5 (H3b)", lambda t: t in ("د4", "د5"))]:
        line(nm, *kappa([any(test(t) for t in A[n]["top"]) for n in both], [any(test(t) for t in B[n]["top"]) for n in both]))
    tn = [n for n in sub if A[n]["tone"] and B[n]["tone"]]
    line("tone (9 values, both coded)", *kappa([A[n]["tone"] for n in tn], [B[n]["tone"] for n in tn]))
    line("celebration T1 vs rest (H3a)", *kappa([A[n]["tone"] == "ن1" for n in tn], [B[n]["tone"] == "ن1" for n in tn]))
    return both, tn


both, tn = block(ns, "ALL 400")
for lang in ("ar", "en"):
    block([n for n in ns if key[n]["lang"] == lang], f"channel language {lang}")
for per in ("A", "B"):
    block([n for n in ns if key[n]["period"] == per], f"period {per}")
L.append("\n== per category, mentioned anywhere (both specific): agreement / kappa / A count / B count ==")
for c in sorted({t for n in both for t in A[n]["top"] + B[n]["top"]}):
    a = [c in A[n]["top"] for n in both]; b = [c in B[n]["top"] for n in both]
    po, k, _ = kappa(a, b)
    L.append(f"   {c}: {po:.0%} / {k:.2f} / {sum(a)} / {sum(b)}")
L.append("\n== per tone, one vs rest: kappa / A count / B count ==")
for c in sorted({A[n]["tone"] for n in tn} | {B[n]["tone"] for n in tn}):
    po, k, _ = kappa([A[n]["tone"] == c for n in tn], [B[n]["tone"] == c for n in tn])
    L.append(f"   {c}: {k:.2f} / {sum(A[n]['tone'] == c for n in tn)} / {sum(B[n]['tone'] == c for n in tn)}")
L.append(f"\nunsure marked: A {sum(A[n]['unsure'] for n in ns)}, B {sum(B[n]['unsure'] for n in ns)}")
L.append("type confusion (A -> B): " + str(Counter((A[n]["rel"], B[n]["rel"]) for n in ns if A[n]["rel"] != B[n]["rel"]).most_common()))
L.append("tone confusion (A -> B), top 12: " + str(Counter((A[n]["tone"], B[n]["tone"]) for n in tn if A[n]["tone"] != B[n]["tone"]).most_common(12)))
L.append("first-topic confusion (A -> B), top 12: " + str(Counter((A[n]["top"][0], B[n]["top"][0]) for n in both if A[n]["top"][0] != B[n]["top"][0]).most_common(12)))
dis = [n for n in ns if (A[n]["rel"], A[n]["top"], A[n]["tone"]) != (B[n]["rel"], B[n]["top"], B[n]["tone"])]
L.append(f"rows with any disagreement (type, topics or tone): {len(dis)} of {len(ns)}")
txt = "\n".join(L)
print(txt)
(C / "gold400_agreement.txt").write_text(txt, encoding="utf-8")
with open(C / "gold400_compare.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["n", "period", "lang", "channel", "type_A", "type_B", "topics_A", "topics_B", "tone_A", "tone_B", "unsure_A", "unsure_B", "any_disagreement"])
    for n in ns:
        w.writerow([n, key[n]["period"], key[n]["lang"], key[n]["channel"], A[n]["rel"], B[n]["rel"], " ".join(A[n]["top"]),
                    " ".join(B[n]["top"]), A[n]["tone"], B[n]["tone"], int(A[n]["unsure"]), int(B[n]["unsure"]), int(n in dis)])
