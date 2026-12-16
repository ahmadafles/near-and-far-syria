"""Build Ahmad's 100-video topic reference sheet (step b1).
Stratified random sample of analysis videos, seed fixed. Titles and descriptions only, no comments.
Key (video ids) saved separately so the sheet stays clean."""
import sys
from pathlib import Path
import duckdb, pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from export import LABELS

SEED = 20261216
QUOTA = {("ar", "A"): 40, ("en", "A"): 30, ("ar", "B"): 20, ("en", "B"): 10}

v = pd.read_csv(ROOT / "00_DATA_البيانات" / "videos.csv")
v = v[v["in_analysis"]]
con = duckdb.connect(str(ROOT / "data" / "syria.duckdb"), read_only=True)
desc = con.sql("select video_id, description from videos").df().set_index("video_id")["description"]
parts = [v[(v.lang == l) & (v.period == p)].sample(n=min(n, ((v.lang == l) & (v.period == p)).sum()), random_state=SEED)
         for (l, p), n in QUOTA.items()]
s = pd.concat(parts).sample(frac=1, random_state=SEED).reset_index(drop=True)
s["description"] = s["video_id"].map(desc).fillna("").str.replace(r"\s+", " ", regex=True).str[:500]
s.insert(0, "n", range(1, len(s) + 1))

codes = [k for k in LABELS if k[0] in "FDG"]
choices = [LABELS[k] for k in codes]

wb = Workbook()
ws = wb.active
ws.title = "الترميز"
ws.sheet_view.rightToLeft = True
head = ["رقم", "العنوان", "الوصف (مختصر)", "الموضوع الرئيسي", "موضوع ثانٍ (اختياري)", "ملاحظة"]
ws.append(head)
for r in s.itertuples():
    ws.append([r.n, r.title, r.description, None, None, None])
for c, w in zip("ABCDEF", [6, 55, 70, 26, 26, 25]):
    ws.column_dimensions[c].width = w
for row in ws.iter_rows(min_row=2):
    for cell in row:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
fill = PatternFill("solid", fgColor="FFF4CC")
for c in ws[1]:
    c.font = Font(bold=True)
for row in ws.iter_rows(min_row=2, min_col=4, max_col=5):
    for cell in row:
        cell.fill = fill

lst = wb.create_sheet("القائمة")
for ch in choices:
    lst.append([ch])
dv = DataValidation(type="list", formula1=f"='القائمة'!$A$1:$A${len(choices)}", allow_blank=True)
ws.add_data_validation(dv)
dv.add(f"D2:E{len(s)+1}")

g = wb.create_sheet("التعليمات", 0)
g.sheet_view.rightToLeft = True
g.column_dimensions["A"].width = 110
for line in [
    "ترميز موضوع الفيديو (100 فيديو، مرجع لقياس المصنّف الآلي)",
    "",
    "1. اقرأ العنوان والوصف فقط. لا تفتح الفيديو ولا التعليقات.",
    "2. اختر من القائمة الموضوع الرئيسي للفيديو: ما الذي يدور عنه الخبر أساساً. موضوع واحد فقط.",
    "3. الفئات هي نفسها فئات دليل الترميز للتعليقات (خ الأطراف الخارجية، د الشأن الداخلي، ع عام).",
    "4. إن كان الفيديو عن سقوط الأسد أو مصيره أو عهده عموماً، فهو ع1. إن لم يناسب أي فئة، فهو ع4 أخرى.",
    "5. الموضوع الثاني اختياري، فقط إن كان للفيديو موضوعان واضحان بالقدر نفسه تقريباً.",
    "6. رمّز وحدك، بلا أداة ذكاء اصطناعي، ولا ترجع إلى أي تصنيف سابق. إن ترددت اكتب في الملاحظة.",
    "7. الوقت المتوقع: ساعة إلى ساعة ونصف.",
]:
    g.append([line])
g["A1"].font = Font(bold=True, size=13)
wb.active = 1

out = ROOT / "outputs" / "coding" / "video_topic_100_Ahmad.xlsx"
wb.save(out)
s[["n", "video_id", "channel", "lang", "period"]].to_csv(ROOT / "outputs" / "coding" / "_key_video_topic_100.csv", index=False, encoding="utf-8-sig")
print(out, len(s), s.groupby(["lang", "period"]).size().to_dict(), s.channel.value_counts().to_dict())
