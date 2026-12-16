"""Merge agreed rows and adjudicated rows into the final gold labels (codes only, no comment text).
Usage: python -I -X utf8 scripts/13_gold_final.py
Output: outputs/coding/gold400_final.csv"""
import csv, pathlib, warnings
from collections import Counter
import openpyxl

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
C = ROOT / "outputs" / "coding"
code = lambda x: str(x).split()[0] if x else ""
A = {int(r[0]): r for r in openpyxl.load_workbook(C / "gold400_ahmad_filled.xlsx")["التصنيف"].iter_rows(min_row=2, values_only=True)}
J = {int(r[0]): r for r in openpyxl.load_workbook(C / "gold400_adjudicated.xlsx")["المراجعة"].iter_rows(min_row=3, values_only=True)}
key = {int(r["n"]): r for r in csv.DictReader(open(C / "_key_gold400.csv", encoding="utf-8-sig"))}
rows = []
for n in sorted(key):
    if n in J:
        r = J[n]; typ, tops, tone, src = r[14], [code(t) for t in r[15:18] if t], code(r[18]), "adjudicated"
        left = int("خلاف باق" in str(r[19] or ""))
    else:
        r = A[n]; typ, tops, tone, src, left = r[3], [code(t) for t in r[4:7] if t], code(r[7]), "agreed", 0
    k = key[n]
    rows.append({"n": n, "comment_id": k["comment_id"], "period": k["period"], "lang": k["lang"], "channel": k["channel"],
                 "type": typ, "topic1": tops[0] if tops else "", "topic2": tops[1] if len(tops) > 1 else "",
                 "topic3": tops[2] if len(tops) > 2 else "", "tone": tone, "source": src, "unresolved": left})
with open(C / "gold400_final.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), Counter(r["source"] for r in rows), "unresolved", sum(r["unresolved"] for r in rows))
print(Counter((r["period"], r["lang"], r["type"]) for r in rows))
