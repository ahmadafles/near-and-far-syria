"""Build the disagreement review sheet (adjudication) for the gold sample.
Only rows where the two coders differ in type, topics (incl. order) or tone. Fields they agree on are pre-filled.
Usage: python -I -X utf8 scripts/12_adjudication_sheet.py
Output: Downloads/مراجعة_الخلافات.xlsx (contains comment text, never commit)."""
import pathlib, warnings
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parent.parent
C = ROOT / "outputs" / "coding"
OUT = pathlib.Path("C:/Users/Administrator/Downloads/مراجعة_الخلافات.xlsx")


def rows(f):
    wb = openpyxl.load_workbook(f, data_only=True)
    return {int(r[0]): r for r in wb["التصنيف"].iter_rows(min_row=2, values_only=True)}, wb["القوائم"]


A, lists = rows(C / "gold400_ahmad_filled.xlsx")
B, _ = rows(C / "gold400_coder2_filled.xlsx")
LST = [[c for c in col if c][1:] for col in lists.iter_cols(values_only=True)]
dis = [n for n in sorted(A) if (A[n][3], [t for t in A[n][4:7] if t], A[n][7]) != (B[n][3], [t for t in B[n][4:7] if t], B[n][7])]

wb = openpyxl.Workbook()
st = wb.active; st.title = "ابدأ هنا"; st.sheet_view.rightToLeft = True
guide = [
    "مراجعة الخلافات: الخطوة الأخيرة لبناء العيّنة الذهبية",
    "",
    f"في هذه الورقة {len(dis)} تعليقاً فقط من 400، وهي التي اختلف فيها جوابكما في النوع أو المواضيع أو الشعور.",
    "التعليقات الباقية اتفقتما عليها تماماً، فجوابكما فيها هو الجواب النهائي ولا تحتاج مراجعة.",
    "",
    "كيف تعملان:",
    "1. اجلسا معاً في مكالمة (فيديو أو صوت)، وافتحا الورقة نفسها.",
    "2. في كل صف: اقرآ التعليق، ثم جواب أحمد وجواب طارق. الخانة الصفراء هي موضع الخلاف.",
    "3. ارجعا إلى التعليمات نفسها، وقررا معاً الجواب الأصح حسب الدليل، لا حسب من هو أكثر ثقة.",
    "4. اكتبا الجواب في الخانات الخضراء (النهائي). ما اتفقتما عليه مكتوب مسبقاً، فلا تغيّراه إلا لسبب واضح.",
    "5. إن بقي الخلاف بعد النقاش، اختارا الأقرب للدليل، واكتبا في خانة السبب: \"خلاف باقٍ\" مع كلمتين عن السبب.",
    "6. خانة السبب اختيارية، لكنها مفيدة جداً حين يكون القرار صعباً أو يكشف قاعدة غير واضحة في الدليل.",
    "",
    "قواعد مهمة:",
    "- لا تستعملا أي أداة ذكاء اصطناعي في المراجعة.",
    "- لا تغيّرا أجوبتكما الأصلية في الأعمدة الرمادية. هي محفوظة لحساب الاتفاق، والقرار يُكتب في الأعمدة الخضراء فقط.",
    "- لا تفتحا الفيديو، اكتفيا بالعنوان والتعليق كما في المرة الأولى.",
    "",
    "الوقت المتوقع: نحو ساعة ونصف إلى ساعتين.",
]
for i, t in enumerate(guide, 1):
    st.cell(i, 1, t).alignment = Alignment(wrap_text=True)
st["A1"].font = Font(bold=True, size=14); st.column_dimensions["A"].width = 110
st.cell(len(guide) + 2, 1, "التقدم:").font = Font(bold=True)
st.cell(len(guide) + 3, 1, f'=COUNTA(\'المراجعة\'!O3:O{len(dis)+2})&" من {len(dis)} صفاً لها نوع نهائي، و"&COUNTA(\'المراجعة\'!S3:S{len(dis)+2})&" لها شعور نهائي"')

lw = wb.create_sheet("القوائم")
for j, col in enumerate(LST, 1):
    for i, v in enumerate(col, 1):
        lw.cell(i, j, v)
lw.sheet_state = "hidden"

ws = wb.create_sheet("المراجعة"); ws.sheet_view.rightToLeft = True
grey, yellow, green, head = (PatternFill("solid", fgColor=c) for c in ("EFEFEF", "FFE699", "E2F0D9", "1F3A5F"))
groups = [("التعليق", 1, 3), ("جواب أحمد", 4, 8), ("جواب طارق", 9, 13), ("النهائي (تكتبانه معاً)", 14, 20)]
hdr = ["#", "عنوان الفيديو", "التعليق",
       "النوع", "المواضيع", "الشعور", "محتار؟", "ملاحظة",
       "النوع", "المواضيع", "الشعور", "محتار؟", "ملاحظة",
       "", "النوع", "الموضوع 1", "الموضوع 2", "الموضوع 3", "الشعور", "السبب (اختياري)"]
for name, a, b in groups:
    ws.merge_cells(start_row=1, start_column=a, end_row=1, end_column=b)
    c = ws.cell(1, a, name); c.font = Font(bold=True, color="FFFFFF"); c.fill = head; c.alignment = Alignment(horizontal="center")
for j, h in enumerate(hdr, 1):
    c = ws.cell(2, j, h); c.font = Font(bold=True); c.fill = green if j >= 15 else grey
thin = Side(style="thin", color="BBBBBB")
for i, n in enumerate(dis, 3):
    a, b = A[n], B[n]
    ta, tb = " | ".join(t for t in a[4:7] if t), " | ".join(t for t in b[4:7] if t)
    vals = [n, a[1], a[2], a[3], ta, a[7], a[8], a[9], b[3], tb, b[7], b[8], b[9], ""]
    for j, v in enumerate(vals, 1):
        c = ws.cell(i, j, v); c.alignment = Alignment(wrap_text=True, vertical="top")
        if 4 <= j <= 13: c.fill = grey
    for ja, jb, diff in ((4, 9, a[3] != b[3]), (5, 10, ta != tb), (6, 11, a[7] != b[7])):
        if diff:
            ws.cell(i, ja).fill = yellow; ws.cell(i, jb).fill = yellow
    if a[3] == b[3]: ws.cell(i, 15, a[3])
    if ta == tb:
        for k, t in enumerate([t for t in a[4:7] if t]): ws.cell(i, 16 + k, t)
    if a[7] == b[7]: ws.cell(i, 19, a[7])
    for j in range(15, 21):
        ws.cell(i, j).fill = green; ws.cell(i, j).border = Border(top=thin, bottom=thin, left=thin, right=thin)
last = len(dis) + 2
for rng, ref in ((f"O3:O{last}", "$A$1:$A$4"), (f"P3:R{last}", "$B$1:$B$18"), (f"S3:S{last}", "$C$1:$C$9")):
    dv = DataValidation(type="list", formula1=f"='القوائم'!{ref}", allow_blank=True); ws.add_data_validation(dv); dv.add(rng)
red = PatternFill("solid", fgColor="F8CBAD")
ws.conditional_formatting.add(f"O3:O{last}", FormulaRule(formula=["O3=\"\""], fill=red))
ws.conditional_formatting.add(f"P3:P{last}", FormulaRule(formula=['AND($O3="يتحدث عن شيء محدد",P3="")'], fill=red))
ws.conditional_formatting.add(f"S3:S{last}", FormulaRule(formula=['AND(OR($O3="يتحدث عن شيء محدد",$O3="رد فعل عاطفي فقط"),S3="")'], fill=red))
for j, w in enumerate([5, 28, 55, 16, 22, 14, 8, 18, 16, 22, 14, 8, 18, 2, 18, 18, 16, 16, 15, 24], 1):
    ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = w
ws.freeze_panes = "D3"
wb.active = 0
wb.save(OUT)
print(f"{len(dis)} rows -> {OUT}")
