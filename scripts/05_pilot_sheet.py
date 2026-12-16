"""Pilot of codebook v2: 100 new comments, coded independently by Ahmad and Claude.

Same frame as the development sample (R videos, 48 h, channel script), 25 per period x language,
spread over channels, EXCLUDING the 300 development comments. Channel and period are hidden.
Outputs:
  outputs/coding/pilot100_Ahmad.xlsx    sheet for Ahmad (comment text, never in git)
  outputs/coding/pilot100_read.txt      same comments for Claude (never in git)
  outputs/coding/_key_pilot100.csv      n -> comment_id, period, lang, channel (ids only)

Usage: python -I -X utf8 scripts/05_pilot_sheet.py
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
SEED, PER_CELL = 20261212, 25

TOPICS = ["خ1 إسرائيل", "خ2 روسيا", "خ3 إيران وحلفاؤها", "خ4 تركيا", "خ5 الولايات المتحدة", "خ6 الغرب وأوروبا",
          "خ7 دول ومنظمات أخرى", "د1 الدين والطوائف", "د2 الحكم الجديد وشكل الدولة", "د3 العدالة والمحاسبة",
          "د4 الأمن الداخلي", "د5 الاقتصاد والمعيشة", "د6 اللاجئون والعودة", "د7 الإسلاميون والجهاديون",
          "ع1 سقوط النظام والأسد", "ع2 بلد المعلق", "ع3 الإعلام والقناة", "ع4 أخرى"]
TONES = ["ن1 احتفال وارتياح", "ن2 أمل وتمنٍّ", "ن3 خوف وقلق", "ن4 غضب واتهام", "ن5 سخرية",
         "ن6 محايد أو تحليلي", "ن7 مختلط", "ن8 حزن وتعاطف"]
REL = ["محتوى بموضوع", "تفاعل بلا موضوع", "ضجيج", "لغة أخرى"]
SURE = ["متأكد", "غير متأكد"]


def main():
    rnd = random.Random(SEED)
    r_vids = set()
    with open(JUDG, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["verdict"] == "R":
                r_vids.add(r["video_id"])
    used = set()
    with open(OUT / "_key_dev300.csv", encoding="utf-8-sig") as f:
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
        by_ch = pool[cell]
        for ch in by_ch:
            rnd.shuffle(by_ch[ch])
        chans = sorted(by_ch)
        take, i = [], 0
        while len(take) < PER_CELL and any(by_ch[c] for c in chans):
            c = chans[i % len(chans)]
            if by_ch[c]:
                take.append(by_ch[c].pop())
            i += 1
        picked += take
    rnd.shuffle(picked)

    with open(OUT / "_key_pilot100.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["n", "comment_id", "period", "lang", "channel"])
        for n, p in enumerate(picked, 1):
            w.writerow([n, p[0], p[1], p[2], p[3]])
    with open(OUT / "pilot100_read.txt", "w", encoding="utf-8") as f:
        for n, p in enumerate(picked, 1):
            f.write(f"#{n} | فيديو: {p[4]}\n{p[5].strip()}\n\n")

    wb = Workbook()
    ws = wb.active
    ws.title = "الترميز"
    ws.sheet_view.rightToLeft = True
    head = ["#", "عنوان الفيديو", "التعليق", "الصلة", "موضوع 1", "موضوع 2", "موضوع 3", "النبرة", "التأكد", "ملاحظة"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDEBF7")
    for n, p in enumerate(picked, 1):
        ws.append([n, p[4], p[5].strip()] + [""] * 7)
    widths = [5, 40, 70, 18, 26, 26, 26, 20, 12, 30]
    for i, wdt in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = wdt
    for row in ws.iter_rows(min_row=2):
        for c in row[:3]:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ref = wb.create_sheet("القوائم")
    for i, (name, vals) in enumerate([("الصلة", REL), ("المواضيع", TOPICS), ("النبرة", TONES), ("التأكد", SURE)]):
        col = chr(65 + i)
        ref[f"{col}1"] = name
        for j, v in enumerate(vals, 2):
            ref[f"{col}{j}"] = v
    last = len(picked) + 1
    for rng, col, n in [("D", "A", len(REL)), ("E", "B", len(TOPICS)), ("F", "B", len(TOPICS)),
                        ("G", "B", len(TOPICS)), ("H", "C", len(TONES)), ("I", "D", len(SURE))]:
        dv = DataValidation(type="list", formula1=f"='القوائم'!${col}$2:${col}${n + 1}", allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{rng}2:{rng}{last}")
    ws.freeze_panes = "D2"
    howto = wb.create_sheet("كيف ترمّز", 0)
    howto.sheet_view.rightToLeft = True
    lines = [
        "تجربة دليل الترميز v2: 100 تعليق. ترمّزها وحدك دون الرجوع إلى أحد، والدليل مفتوح أمامك (codebook/codebook_v2.md).",
        "القناة والفترة مخفيتان عمداً. اقرأ التعليق وعنوان الفيديو فقط، ولا تفتح الفيديو.",
        "1. الصلة: محتوى بموضوع، أو تفاعل بلا موضوع (دعاء أو تعجب مرتبط بالفيديو)، أو ضجيج، أو لغة أخرى.",
        "2. المواضيع: لـ 'محتوى بموضوع' فقط، من 1 إلى 3، الأهم أولاً. الذكر العابر لا يُحسب.",
        "3. النبرة: واحدة، لـ 'محتوى بموضوع' و'تفاعل بلا موضوع'. اتركها فارغة للضجيج.",
        "4. التأكد: 'غير متأكد' حين تتردد. والملاحظة إلزامية مع 'ع4 أخرى' ومع 'غير متأكد'.",
        "القوائم منسدلة في كل خانة. الوقت المتوقع: ساعة إلى ساعة ونصف.",
        "هدف التجربة إيجاد القواعد الغامضة في الدليل، لا اختبارك. كل تردد تكتبه في الملاحظة مفيد.",
    ]
    for i, t in enumerate(lines, 1):
        howto[f"A{i}"] = t
    howto.column_dimensions["A"].width = 140
    wb.save(OUT / "pilot100_Ahmad.xlsx")
    print("picked", len(picked))


if __name__ == "__main__":
    main()
