"""Extra validation sample for the H2 measure (any D), requested by Ahmad 16 Dec 2026.
Why: the gold test split gives sensitivity/specificity of "any D" from ~100 model-S comments per language,
too few, so the corrected H2 interval includes 0. This sample estimates the classifier's error directly.
Design: period A analysis comments (same filters as 20_hypotheses main) that the model typed S,
stratified by language x model prediction (any D vs no D), 100 per stratum = 400, seed 20261217.
Excludes dev300, pilot100 and gold400. Stratum and model codes are hidden, rows shuffled.
Ahmad codes topics exactly as in the gold sample (up to 3 from the same list), so "truth" has the same
definition as before (any د among the human topics). The correction then uses PPV/NPV per language:
p_true = p_obs * PPV + (1 - p_obs) * (1 - NPV).
Outputs: outputs/coding/dcheck400_Ahmad.xlsx (comment text, never in git), _key_dcheck400.csv (ids and stratum)."""
import sys
from pathlib import Path
import duckdb, pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SEED, PER = 20261217, 100
OUT = ROOT / "outputs" / "coding"
import importlib.util
spec = importlib.util.spec_from_file_location("g7", ROOT / "scripts" / "07_gold_sheet.py")
g7 = importlib.util.module_from_spec(spec); spec.loader.exec_module(g7)
TOPICS, HINT = g7.TOPICS, g7.TOPIC_HINT

v = pd.read_csv(ROOT / "00_DATA_البيانات/videos.csv")
v = v[v.in_analysis & v.period.eq("A")][["video_id", "lang", "title"]]
c = pd.read_csv(ROOT / "00_DATA_البيانات/comments.csv", usecols=["comment_id", "video_id", "in_analysis", "llm_type", "llm_topics"])
c = c[c.in_analysis].merge(pd.read_csv(ROOT / "data/processed/analysis_flags.csv"), on="comment_id")
c = c[c.in_lang & ~c.dup_drop & c.llm_type.eq("S")].merge(v, on="video_id")
used = set()
for k in ("_key_dev300.csv", "_key_pilot100.csv", "_key_gold400.csv"):
    used |= set(pd.read_csv(OUT / k, encoding="utf-8-sig").comment_id)
c = c[~c.comment_id.isin(used)]
c["pred_D"] = c.llm_topics.fillna("").str.contains(r"\bD[1-7]\b")
pool = c.groupby(["lang", "pred_D"]).size()
s = pd.concat([g.sample(n=PER, random_state=SEED) for _, g in c.groupby(["lang", "pred_D"])])
s = s.sample(frac=1, random_state=SEED).reset_index(drop=True)
s.insert(0, "n", range(1, len(s) + 1))

con = duckdb.connect(str(ROOT / "data/syria.duckdb"), read_only=True)
con.register("ids", s[["comment_id"]])
txt = con.sql("select c.comment_id, c.text from comments c join ids using (comment_id)").df().set_index("comment_id")["text"]
s["text"] = s.comment_id.map(txt)
assert s.text.notna().all()

wb = Workbook()
g = wb.active
g.title = "التعليمات"
g.sheet_view.rightToLeft = True
g.column_dimensions["A"].width = 120
for line in [
    "عيّنة تحقق إضافية: 400 تعليق (200 عربي، 200 إنجليزي) من الفترة الأولى",
    "",
    "1. لكل تعليق اختر الموضوعات التي يذكرها، حتى 3، من القائمة نفسها التي استعملتها في العيّنة الذهبية. اكتفِ بموضوع واحد إن كان واحداً.",
    "2. اقرأ عنوان الفيديو لتفهم السياق، لكن رمّز ما يقوله التعليق نفسه.",
    "3. إن لم يذكر التعليق أي موضوع محدد، اترك الأعمدة فارغة واكتب (بلا موضوع) في الملاحظة.",
    "4. رمّز وحدك، بلا أداة ذكاء اصطناعي، ولا تعد إلى ترميزك السابق. إن ترددت اختر (محتار) واكتب ملاحظة.",
    "5. لا يُعرض عليك ما قاله النموذج عمداً، حتى لا يؤثر في حكمك.",
    "6. يمكنك العمل على دفعات. احفظ الملف وأرسله حين تنتهي، قبل 5 يناير 2027 (النصوص تُحذف قبل 8 يناير).",
    "7. الوقت المتوقع: 4 إلى 5 ساعات.",
    "",
    "دليل الموضوعات:",
] + [f"{t}: {h}" for t, h in zip(TOPICS, HINT)]:
    g.append([line])
g["A1"].font = Font(bold=True, size=13)

ws = wb.create_sheet("الترميز")
ws.sheet_view.rightToLeft = True
ws.append(["رقم", "عنوان الفيديو", "التعليق", "موضوع 1", "موضوع 2", "موضوع 3", "محتار", "ملاحظة"])
for r in s.itertuples():
    ws.append([r.n, r.title, r.text, None, None, None, None, None])
for col, w in zip("ABCDEFGH", [6, 40, 70, 22, 22, 22, 9, 24]):
    ws.column_dimensions[col].width = w
for row in ws.iter_rows(min_row=2):
    for cell in row:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
for cell in ws[1]:
    cell.font = Font(bold=True)
fill = PatternFill("solid", fgColor="FFF4CC")
for row in ws.iter_rows(min_row=2, min_col=4, max_col=7):
    for cell in row:
        cell.fill = fill
lst = wb.create_sheet("القائمة")
for t in TOPICS:
    lst.append([t])
lst["B1"] = "محتار"
dv = DataValidation(type="list", formula1=f"='القائمة'!$A$1:$A${len(TOPICS)}", allow_blank=True)
dv2 = DataValidation(type="list", formula1="='القائمة'!$B$1:$B$1", allow_blank=True)
ws.add_data_validation(dv); ws.add_data_validation(dv2)
dv.add(f"D2:F{len(s)+1}"); dv2.add(f"G2:G{len(s)+1}")
ws.freeze_panes = "A2"
wb.active = 1
wb.save(OUT / "dcheck400_Ahmad.xlsx")
s[["n", "comment_id", "lang", "pred_D"]].to_csv(OUT / "_key_dcheck400.csv", index=False, encoding="utf-8-sig")
print("pool (lang, model D):", pool.to_dict())
print("sample:", s.groupby(["lang", "pred_D"]).size().to_dict(), "| written", OUT / "dcheck400_Ahmad.xlsx")
