"""Gold sample (codebook v3, frozen): 400 comments, coded independently by Ahmad and a second coder.

Frame: R videos, 48 h, channel script. 100 per period x language, SIMPLE RANDOM within each cell
(unlike the development and pilot samples, which were spread over channels): the gold sample must look
like what the classifier will face, so channels keep their natural weight inside each cell.
Excludes the 300 development and 100 pilot comments. Channel and period are hidden.
Outputs:
  outputs/coding/gold400_Ahmad.xlsx, gold400_Coder2.xlsx   identical sheets (comment text, never in git)
  outputs/coding/_key_gold400.csv                          n -> comment_id, period, lang, channel (ids only)

Usage: python -I -X utf8 scripts/07_gold_sheet.py
"""
import csv
import pathlib
import random

import duckdb
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "syria.duckdb"
JUDG = ROOT / "outputs" / "relevance" / "judgments.csv"
OUT = ROOT / "outputs" / "coding"
SEED, PER_CELL = 20261213, 100

# Labels shown to coders (11 Dec 2026, plain-language rewrite). The code prefix (خ1, ن4...) is what analysis uses.
# Relevance label -> codebook value: يتحدث عن شيء محدد = محتوى بموضوع, رد فعل عاطفي فقط = تفاعل بلا موضوع,
# لا علاقة له بالموضوع = ضجيج, بلغة أخرى = لغة أخرى. Sure: empty = متأكد, محتار = غير متأكد.
TOPICS = ["خ1 إسرائيل", "خ2 روسيا", "خ3 إيران وحلفاؤها", "خ4 تركيا", "خ5 أمريكا", "خ6 الغرب وأوروبا",
          "خ7 دول أخرى", "د1 الطوائف", "د2 الحكم الجديد", "د3 جرائم النظام السابق",
          "د4 الأمن داخل سوريا", "د5 الاقتصاد والمعيشة", "د6 اللاجئون", "د7 الإسلاميون والجهاديون",
          "ع1 الأسد وسقوطه", "ع2 بلد المعلّق", "ع3 الإعلام والقناة", "ع4 أخرى"]
TOPIC_HINT = ["القصف والتوغل، إسرائيل وراء ما يحدث", "القواعد، دعم النظام، لجوء الأسد", "إيران وحزب الله ودورهما",
              "الفصائل والحدود والنفوذ", "العقوبات والقواعد والتواصل", "الغرب عموماً أو دولة أوروبية",
              "الخليج، مصر، الجزائر، اليمن، الأمم المتحدة", "العلويون، الدروز، الأكراد، المسيحيون، الطائفية",
              "الشرع والحكومة والدستور والانتخابات والتقسيم", "السجون، المفقودون، التعذيب، الكيماوي، المحاكمات",
              "السرقة، السلاح، الاغتيالات، الاشتباكات في سوريا الآن", "الأسعار والرواتب والكهرباء والليرة",
              "العودة والمخيمات والترحيل", "حكم على الطابع الجهادي: إرهابيون، قاعدة، شريعة",
              "السقوط، هروب الأسد، الحكم على عهده", "المعلّق يتحدث عن بلده: متى دورنا؟",
              "حكم على التقرير أو القناة أو الضيف", "لا يناسب شيئاً أعلاه (اكتب ملاحظة)"]
TONES = ["ن1 فرح وارتياح", "ن2 أمل", "ن3 خوف وتشاؤم", "ن4 غضب واتهام", "ن5 سخرية",
         "ن6 محايد", "ن7 مختلط", "ن8 حزن وتعاطف", "ن9 تأييد ومديح"]
TONE_HINT = ["فرح بحدث: الحمد لله على الخلاص", "أمنية طيبة: نتمنى الاستقرار", "توقع سيئ: القادم أسوأ",
             "حكم سلبي أو اتهام أو شتيمة", "تهكم، يقصد عكس ما يقول", "خبر أو سؤال أو تحليل بلا اتهام",
             "نادر: شعوران متساويان تماماً", "ترحّم وتعاطف: رحمه الله", "مدح شخص أو جهة: أحسنتم"]
REL = ["يتحدث عن شيء محدد", "رد فعل عاطفي فقط", "لا علاقة له بالموضوع", "بلغة أخرى"]
SURE = ["محتار"]


def main():
    rnd = random.Random(SEED)
    r_vids = set()
    with open(JUDG, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["verdict"] == "R":
                r_vids.add(r["video_id"])
    used = set()
    for k in ("_key_dev300.csv", "_key_pilot100.csv"):
        with open(OUT / k, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                used.add(r["comment_id"])

    con = duckdb.connect(str(DB), read_only=True)
    con.execute("CREATE TEMP TABLE rv(video_id VARCHAR)")
    con.executemany("INSERT INTO rv VALUES (?)", [[v] for v in sorted(r_vids)])
    rows = con.execute(r"""
        SELECT m.comment_id, v.period, v.lang, v.channel, v.title, m.text,
               length(regexp_replace(m.text,'[^\x{0600}-\x{06FF}]','','g')) ar_n,
               length(regexp_replace(m.text,'[^A-Za-z]','','g')) la_n
        FROM comments m JOIN videos v USING (video_id) JOIN rv USING (video_id)
        WHERE epoch(m.published_at) - epoch(v.published_at) BETWEEN 0 AND 172800
        ORDER BY m.comment_id""").fetchall()
    con.close()

    pool = {}
    for cid, per, lang, ch, title, text, ar_n, la_n in rows:
        if cid in used:
            continue
        ok = (ar_n > la_n and ar_n >= 3) if lang == "ar" else (la_n > ar_n and la_n >= 3)
        if ok:
            pool.setdefault((per, lang), {}).setdefault(ch, []).append((cid, per, lang, ch, title, text))
    picked = []
    for cell in sorted(pool):
        allc = [x for ch in sorted(pool[cell]) for x in pool[cell][ch]]
        picked += rnd.sample(allc, PER_CELL)
    rnd.shuffle(picked)

    with open(OUT / "_key_gold400.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["n", "comment_id", "period", "lang", "channel"])
        for n, p in enumerate(picked, 1):
            w.writerow([n, p[0], p[1], p[2], p[3]])

    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Border, Side
    navy, thin = "12355B", Side(style="thin", color="C9D3E0")
    wb = Workbook()
    start = wb.active
    start.title = "ابدأ هنا"
    start.sheet_view.rightToLeft = True
    start.column_dimensions["A"].width = 110
    lines = [
        ("تصنيف تعليقات يوتيوب عن سوريا", "title"),
        ("", None),
        ("ما المطلوب؟ اقرأ كل تعليق في تبويب \"التصنيف\"، واختر من القوائم: نوعه، وموضوعه، والشعور فيه.", None),
        ("الشرح الكامل والأمثلة في ملف PDF المرفق (دليل التصنيف). اقرأ صفحته الأولى قبل أن تبدأ.", None),
        ("", None),
        ("كيف تملأ كل صف", "head"),
        ("1. نوع التعليق: اختر من القائمة. الخانات التي لا تحتاجها ستصير رمادية، فاتركها فارغة.", None),
        ("2. الموضوع 1: إجباري إن كان التعليق يتحدث عن شيء محدد. الموضوع 2 و3 اختياريان.", None),
        ("3. الشعور: شعور واحد، الأقوى.", None),
        ("4. محتار: اتركها فارغة إن كنت مطمئناً. اخترها فقط إن ترددت فعلاً، واكتب السبب في الملاحظة.", None),
        ("5. الملاحظة: فقط مع \"محتار\" أو مع الموضوع \"ع4 أخرى\".", None),
        ("الخانة الحمراء تعني أن شيئاً ناقصاً في هذا الصف.", None),
        ("", None),
        ("مهم", "head"),
        ("اعمل وحدك: لا تناقش التعليقات مع أحد، ولا تستعمل أي أداة ذكاء اصطناعي، ولا تفتح الفيديو.", None),
        ("خذ الموضوع من كلام التعليق، لا من عنوان الفيديو.", None),
        ("لا تقف طويلاً عند تعليق واحد. احفظ الملف بعد كل جلسة. المجموع نحو 4 إلى 5 ساعات.", None),
        ("", None),
        ("تقدّمك", "head"),
    ]
    for i, (t, kind) in enumerate(lines, 1):
        c = start.cell(row=i, column=1, value=t)
        c.alignment = Alignment(wrap_text=True, horizontal="right")
        if kind == "title":
            c.font = Font(bold=True, size=18, color=navy)
        elif kind == "head":
            c.font = Font(bold=True, size=13, color=navy)
        else:
            c.font = Font(size=12)
    last = len(picked) + 1
    prog = start.cell(row=len(lines) + 1, column=1,
                      value=f'="أنجزت "&COUNTA(\'التصنيف\'!D2:D{last})&" من {len(picked)} تعليق"')
    prog.font = Font(bold=True, size=14, color="1B7F3B")
    prog.alignment = Alignment(horizontal="right")

    ws = wb.create_sheet("التصنيف")
    ws.sheet_view.rightToLeft = True
    head = ["#", "عنوان الفيديو", "التعليق", "1. نوع التعليق", "2. الموضوع 1", "الموضوع 2 (اختياري)",
            "الموضوع 3 (اختياري)", "3. الشعور", "محتار؟", "ملاحظة"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=navy)
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[1].height = 32
    for n, p in enumerate(picked, 1):
        ws.append([n, p[4], p[5].strip()] + [None] * 7)
    widths = [5, 34, 64, 22, 26, 22, 22, 18, 10, 28]
    for i, wdt in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = wdt
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.border = Border(bottom=thin)
        row[1].font = Font(color="5A6578", size=9)
        row[2].font = Font(size=11)
    ref = wb.create_sheet("القوائم")
    for i, (name, vals) in enumerate([("النوع", REL), ("المواضيع", TOPICS), ("الشعور", TONES), ("محتار", SURE)]):
        col = chr(65 + i)
        ref[f"{col}1"] = name
        for j, v in enumerate(vals, 2):
            ref[f"{col}{j}"] = v
    ref.sheet_state = "hidden"
    for rng, col, n in [("D", "A", len(REL)), ("E", "B", len(TOPICS)), ("F", "B", len(TOPICS)),
                        ("G", "B", len(TOPICS)), ("H", "C", len(TONES)), ("I", "D", len(SURE))]:
        dv = DataValidation(type="list", formula1=f"='القوائم'!${col}$2:${col}${n + 1}", allow_blank=True,
                            showErrorMessage=True, errorTitle="اختر من القائمة",
                            error="اضغط على السهم بجانب الخانة واختر من القائمة.")
        ws.add_data_validation(dv)
        dv.add(f"{rng}2:{rng}{last}")
    grey = PatternFill("solid", fgColor="D9D9D9", bgColor="D9D9D9")
    red = PatternFill("solid", fgColor="F8C9C4", bgColor="F8C9C4")
    no_topic = f'OR($D2="{REL[1]}",$D2="{REL[2]}",$D2="{REL[3]}")'
    no_tone = f'OR($D2="{REL[2]}",$D2="{REL[3]}")'
    ws.conditional_formatting.add(f"E2:G{last}", FormulaRule(formula=[no_topic], fill=grey, stopIfTrue=True))
    ws.conditional_formatting.add(f"H2:H{last}", FormulaRule(formula=[no_tone], fill=grey, stopIfTrue=True))
    ws.conditional_formatting.add(f"E2:E{last}", FormulaRule(formula=[f'AND($D2="{REL[0]}",$E2="")'], fill=red))
    ws.conditional_formatting.add(f"H2:H{last}", FormulaRule(
        formula=[f'AND(OR($D2="{REL[0]}",$D2="{REL[1]}"),$H2="")'], fill=red))
    ws.conditional_formatting.add(f"J2:J{last}", FormulaRule(
        formula=['AND($J2="",OR($I2="محتار",LEFT($E2,2)="ع4",LEFT($F2,2)="ع4",LEFT($G2,2)="ع4"))'], fill=red))
    ws.freeze_panes = "D2"

    quick = wb.create_sheet("دليل سريع")
    quick.sheet_view.rightToLeft = True
    quick.column_dimensions["A"].width = 30
    quick.column_dimensions["B"].width = 60
    quick.append(["الموضوع", "متى تختاره"])
    for t, h in zip(TOPICS, TOPIC_HINT):
        quick.append([t, h])
    quick.append([])
    quick.append(["الشعور", "متى تختاره"])
    tone_head = quick.max_row
    for t, h in zip(TONES, TONE_HINT):
        quick.append([t, h])
    for r in (1, tone_head):
        for c in quick[r]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=navy)
    for row in quick.iter_rows(min_row=2):
        row[0].font = Font(bold=True)
    wb.active = 0
    wb.save(OUT / "gold400_Ahmad.xlsx")
    wb.save(OUT / "gold400_Coder2.xlsx")
    send = OUT / "send_coder2"
    send.mkdir(exist_ok=True)
    wb.save(send / "تصنيف_التعليقات.xlsx")
    print("picked", len(picked))


if __name__ == "__main__":
    main()
