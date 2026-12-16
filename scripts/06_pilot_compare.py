"""Compare Ahmad's and Claude's pilot codes (codebook v2). Codes only, no comment text is written out.
Usage: python -I -X utf8 scripts/06_pilot_compare.py"""
import csv, pathlib
from collections import Counter
import openpyxl

ROOT = pathlib.Path(__file__).resolve().parent.parent
C = ROOT / "outputs" / "coding"

def code(x):
    return str(x).split()[0] if x else ""

def kappa(a, b):
    n = len(a)
    if n == 0:
        return float("nan"), float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n / n
    return po, (po - pe) / (1 - pe) if pe < 1 else float("nan")

wb = openpyxl.load_workbook(C / "pilot100_Ahmad_coded.xlsx", data_only=True)
A = {}
for r in list(wb["الترميز"].iter_rows(values_only=True))[1:]:
    A[int(r[0])] = {"rel": r[3] or "", "top": [code(t) for t in r[4:7] if t], "tone": code(r[7]), "sure": r[8] or "", "note": r[9] or ""}
B = {}
with open(C / "pilot100_claude.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        B[int(r["n"])] = {"rel": r["relevance"], "top": [t for t in (r["topic1"], r["topic2"], r["topic3"]) if t],
                          "tone": r["tone"], "sure": r["sure"], "note": r["note"]}
key = {}
with open(C / "_key_pilot100.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        key[int(r["n"])] = r["lang"]
ns = sorted(A)
out = []
po, k = kappa([A[n]["rel"] for n in ns], [B[n]["rel"] for n in ns])
out.append(f"relevance (4 values), 100 comments: agreement {po:.0%}, kappa {k:.2f}")
both = [n for n in ns if A[n]["rel"] == B[n]["rel"] == "محتوى بموضوع"]
out.append(f"both 'content with topic': {len(both)}")
po, k = kappa([A[n]["top"][0] for n in both], [B[n]["top"][0] for n in both])
out.append(f"first topic, exact: agreement {po:.0%}, kappa {k:.2f}")
cats = sorted({t for n in both for t in A[n]["top"] + B[n]["top"]})
out.append("per category, mentioned anywhere (n both content): agreement / kappa / Ahmad count / Claude count")
for c in cats:
    a = [c in A[n]["top"] for n in both]; b = [c in B[n]["top"] for n in both]
    po, k = kappa(a, b)
    out.append(f"   {c}: {po:.0%} / {k:.2f} / {sum(a)} / {sum(b)}")
groups = {"group A foreign (H1)": "خ", "group B internal (H2)": "د"}
for name, p in groups.items():
    a = [any(t.startswith(p) for t in A[n]["top"]) for n in both]; b = [any(t.startswith(p) for t in B[n]["top"]) for n in both]
    po, k = kappa(a, b); out.append(f"{name}: {po:.0%}, kappa {k:.2f}")
a = [any(t in ("د4", "د5") for t in A[n]["top"]) for n in both]; b = [any(t in ("د4", "د5") for t in B[n]["top"]) for n in both]
po, k = kappa(a, b); out.append(f"security or economy (H3b): {po:.0%}, kappa {k:.2f}")
tn = [n for n in ns if A[n]["tone"] and B[n]["tone"]]
po, k = kappa([A[n]["tone"] for n in tn], [B[n]["tone"] for n in tn])
out.append(f"tone, both coded ({len(tn)}): agreement {po:.0%}, kappa {k:.2f}")
a = [A[n]["tone"] == "ن1" for n in tn]; b = [B[n]["tone"] == "ن1" for n in tn]
po, k = kappa(a, b); out.append(f"celebration ن1 vs rest (H3a): {po:.0%}, kappa {k:.2f}")
for lang in ("ar", "en"):
    sub = [n for n in both if key[n] == lang]
    a = [any(t.startswith("خ") for t in A[n]["top"]) for n in sub]; b = [any(t.startswith("خ") for t in B[n]["top"]) for n in sub]
    po, k = kappa(a, b)
    tl = [n for n in tn if key[n] == lang]
    po2, k2 = kappa([A[n]["tone"] for n in tl], [B[n]["tone"] for n in tl])
    out.append(f"{lang}: foreign group {po:.0%} kappa {k:.2f} (n {len(sub)}) | tone {po2:.0%} kappa {k2:.2f} (n {len(tl)})")
out.append(f"unsure: Ahmad {sum(A[n]['sure'] == 'غير متأكد' for n in ns)}, Claude {sum(B[n]['sure'] == 'غير متأكد' for n in ns)}")
out.append("tone confusion (Ahmad -> Claude): " + str(Counter((A[n]["tone"], B[n]["tone"]) for n in tn if A[n]["tone"] != B[n]["tone"]).most_common()))
out.append("relevance confusion: " + str(Counter((A[n]["rel"], B[n]["rel"]) for n in ns if A[n]["rel"] != B[n]["rel"]).most_common()))
print("\n".join(out))
with open(C / "pilot100_compare.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["n", "lang", "rel_A", "rel_C", "topics_A", "topics_C", "tone_A", "tone_C", "sure_A", "sure_C"])
    for n in ns:
        w.writerow([n, key[n], A[n]["rel"], B[n]["rel"], " ".join(A[n]["top"]), " ".join(B[n]["top"]),
                    A[n]["tone"], B[n]["tone"], A[n]["sure"], B[n]["sure"]])
