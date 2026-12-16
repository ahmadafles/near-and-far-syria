"""Matched video pairs (m2, supporting witness for H1/H2, period A only).
Pair = same institution, one Arabic and one English analysis video, published on the same
Damascus calendar day or the next one, same main video topic (video_topics.csv).
Topic G4 ("other") is not used for matching: a shared catch-all label does not mean a shared topic.
One-to-one matching per institution and topic: the largest number of pairs, then the smallest
total time gap (Hungarian algorithm). No comment data is read here.
Pre-set rules: needs >= 50 pairs in >= 4 institutions. Ahmad reviews 30 random pairs,
if he rejects more than 20% (more than 6) the matching rule is revised before any measurement."""
import sys
from pathlib import Path
import duckdb, numpy as np, pandas as pd
from scipy.optimize import linear_sum_assignment
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261216
BIG = 1e6

v = pd.read_csv(ROOT / "00_DATA_البيانات" / "videos.csv")
v = v[v["in_analysis"] & v["period"].eq("A")].copy()
v = v.merge(pd.read_csv(ROOT / "outputs/analysis/video_topics.csv")[["video_id", "vtopic"]], on="video_id")
v["t"] = pd.to_datetime(v["published_damascus"].str[:19])
v["day"] = v["t"].dt.normalize()

rows = []
for (pair, topic), g in v[v.vtopic != "G4"].groupby(["pair", "vtopic"]):
    ar, en = g[g.lang == "ar"].reset_index(drop=True), g[g.lang == "en"].reset_index(drop=True)
    if ar.empty or en.empty:
        continue
    dd = np.abs((ar["day"].values[:, None] - en["day"].values[None, :]) / np.timedelta64(1, "D"))
    gap = np.abs((ar["t"].values[:, None] - en["t"].values[None, :]) / np.timedelta64(1, "h"))
    cost = np.where(dd <= 1, gap, BIG)
    ri, ci = linear_sum_assignment(cost)
    for i, j in zip(ri, ci):
        if cost[i, j] < BIG:
            rows.append(dict(pair=pair, vtopic=topic, ar_id=ar.video_id[i], en_id=en.video_id[j],
                             ar_time=ar.t[i], en_time=en.t[j], gap_h=round(gap[i, j], 1)))
P = pd.DataFrame(rows).sort_values(["pair", "ar_time"]).reset_index(drop=True)
P.insert(0, "pair_n", range(1, len(P) + 1))
P.to_csv(ROOT / "outputs/analysis/matched_pairs.csv", index=False, encoding="utf-8-sig")

per = P.groupby("pair").size()
print("pairs:", len(P), "| per institution:", per.to_dict())
print("institutions with pairs:", len(per), "| rule (>=50 pairs, >=4 institutions):",
      "MET" if len(P) >= 50 and len(per) >= 4 else "NOT MET")
print("per topic:", P.vtopic.value_counts().to_dict())
print("gap hours: median", P.gap_h.median(), "| max", P.gap_h.max())
print("videos used: ar", P.ar_id.nunique(), "of", (v.lang == "ar").sum(), "| en", P.en_id.nunique(), "of", (v.lang == "en").sum())

# ---------- review sheet: 30 random pairs ----------
con = duckdb.connect(str(ROOT / "data" / "syria.duckdb"), read_only=True)
meta = con.sql("select video_id, title, description from videos").df().set_index("video_id")
s = P.sample(n=min(30, len(P)), random_state=SEED).reset_index(drop=True)
s.insert(0, "n", range(1, len(s) + 1))
clean = lambda x: str(x if isinstance(x, str) else "").replace("\n", " ")[:400]
NAMES = {"AJ": "الجزيرة", "ARB": "العربية", "BBC": "BBC", "DW": "DW", "EN": "يورونيوز", "F24": "فرانس 24", "TRT": "TRT"}

wb = Workbook()
g = wb.active
g.title = "التعليمات"
g.sheet_view.rightToLeft = True
g.column_dimensions["A"].width = 110
for line in [
    "مراجعة 30 زوجاً من الفيديوهات المتطابقة (عربي وإنجليزي من المؤسسة نفسها)",
    "",
    "1. في كل صف فيديو عربي وفيديو إنجليزي نُشرا في اليوم نفسه أو اليوم التالي، من المؤسسة نفسها.",
    "2. اقرأ العنوانين والوصفين فقط. السؤال: هل يتناول الفيديوهان الموضوع نفسه بما يكفي لمقارنة تعليقات جمهورَيهما؟",
    "3. اختر من القائمة: (نعم، الحدث نفسه) أو (نعم، الموضوع نفسه بحدث مختلف) أو (لا، موضوعان مختلفان).",
    "4. (لا) وحدها تُحسب رفضاً. إن رفضت أكثر من 6 أزواج من 30 نعدّل قاعدة المطابقة قبل أي حساب (حد ثُبّت مسبقاً).",
    "5. رمّز وحدك، بلا أداة ذكاء اصطناعي. إن ترددت اكتب في الملاحظة.",
    "6. الوقت المتوقع: 20 إلى 30 دقيقة.",
]:
    g.append([line])
g["A1"].font = Font(bold=True, size=13)

ws = wb.create_sheet("المراجعة")
ws.sheet_view.rightToLeft = True
ws.append(["رقم", "المؤسسة", "تاريخ العربي", "عنوان العربي", "وصف العربي (مختصر)",
           "تاريخ الإنجليزي", "عنوان الإنجليزي", "وصف الإنجليزي (مختصر)", "حكمك", "ملاحظة"])
for r in s.itertuples():
    ws.append([r.n, NAMES.get(r.pair, r.pair), r.ar_time.strftime("%Y-%m-%d %H:%M"), meta.title.get(r.ar_id, ""),
               clean(meta.description.get(r.ar_id)), r.en_time.strftime("%Y-%m-%d %H:%M"),
               meta.title.get(r.en_id, ""), clean(meta.description.get(r.en_id)), None, None])
for c, w in zip("ABCDEFGHIJ", [5, 10, 15, 40, 50, 15, 40, 50, 26, 22]):
    ws.column_dimensions[c].width = w
for row in ws.iter_rows(min_row=2):
    for cell in row:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
for c in ws[1]:
    c.font = Font(bold=True)
fill = PatternFill("solid", fgColor="FFF4CC")
for row in ws.iter_rows(min_row=2, min_col=9, max_col=9):
    row[0].fill = fill
lst = wb.create_sheet("القائمة")
for ch in ["نعم، الحدث نفسه", "نعم، الموضوع نفسه بحدث مختلف", "لا، موضوعان مختلفان"]:
    lst.append([ch])
dv = DataValidation(type="list", formula1="='القائمة'!$A$1:$A$3", allow_blank=True)
ws.add_data_validation(dv)
dv.add(f"I2:I{len(s)+1}")
wb.active = 1
out = ROOT / "outputs/coding/matched_pairs_30_Ahmad.xlsx"
wb.save(out)
s[["n", "pair_n", "ar_id", "en_id"]].to_csv(ROOT / "outputs/coding/_key_matched_pairs_30.csv", index=False, encoding="utf-8-sig")
print(out, "| sample per institution:", s.pair.value_counts().to_dict())
