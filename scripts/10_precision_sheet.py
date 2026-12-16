"""Precision check of the entity lists: does a matched word really mean what the list says?

Two kinds of test, all from the analysis frame (R videos, 48 h), excluding the dev, pilot and gold comments:
  A. Doubtful words: comments that match a list ONLY because of that word (up to 40 each).
     A word stays if at least 90% of its sample is judged correct.
  B. Whole lists without the doubtful words: 15 random matches per list and channel language.
     Two or more wrong answers in 15 send the list back for a look.
Outputs: Downloads/Name_Precision_Check.xlsx (text, never in git) and outputs/entities/_key_precision.csv (ids only).
Usage: python -I -X utf8 scripts/10_precision_sheet.py
"""
import csv
import json
import pathlib
import random
import sys

import duckdb
from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from entities import ROOT, load, match_terms, normalize  # noqa: E402

SEED, N_WORD, N_LIST = 20261214, 40, 15
OUT_XLSX = pathlib.Path.home() / "Downloads" / "Name_Precision_Check.xlsx"
NAMES = {"F1": "إسرائيل", "F2": "روسيا", "F3": "إيران أو حلفاءها", "F4": "تركيا", "F5": "أمريكا",
         "F6": "الغرب أو أوروبا أو دولة أوروبية", "N_jolani": "أحمد الشرع (الجولاني)", "N_sharaa": "أحمد الشرع"}


def main():
    d = json.load(open(ROOT / "config" / "entity_lists.json", encoding="utf-8"))
    full, core = load(risky=True), load(risky=False)
    n = lambda ws: {normalize(w) for w in ws}
    tests = [("الشرع وحدها", "N_sharaa", {"شرع"}, "هل المقصود أحمد الشرع، لا الشريعة؟")]
    tests.append(("shara", "N_sharaa", n(d["naming"]["sharaa"].get("risky_en_tokens", [])), "هل المقصود أحمد الشرع؟"))
    for w in d["naming"]["jolani"].get("risky_en_tokens", []) + d["naming"]["jolani"].get("risky_ar_tokens", []):
        tests.append((w, "N_jolani", n([w]), "هل المقصود الجولاني (الشرع)، لا لواء غولاني الإسرائيلي؟"))
    for w in d["actors"]["F1"].get("risky_ar_tokens", []) + d["actors"]["F1"].get("risky_ar_need_al", []):
        tests.append((w, "F1", n([w]), "هل المقصود إسرائيل أو نتنياهو أو الصهيونية؟"))
    for w in d["actors"]["F3"].get("risky_ar_tokens", []):
        tests.append((w, "F3", n([w]), "هل المقصود خامنئي أو إيران؟"))
    for w in d["actors"]["F4"].get("risky_ar_need_al", []):
        tests.append(("ال" + w, "F4", n([w]), "هل المقصود الأتراك أو تركيا؟"))
    tests.append(("صفات أوروبية بالعربية", "F6", n(d["actors"]["F6"]["risky_ar_tokens"]),
                  "هل تقصد الكلمة البلد نفسه، لا القناة أو الإعلام؟"))
    tests.append(("صفات أوروبية بالإنجليزية", "F6", n(d["actors"]["F6"]["risky_en_tokens"]),
                  "هل تقصد الكلمة البلد نفسه، لا القناة أو الإعلام؟"))

    skip = set()
    for f in ("_key_dev300.csv", "_key_pilot100.csv", "_key_gold400.csv"):
        skip |= {r["comment_id"] for r in csv.DictReader(open(ROOT / "outputs" / "coding" / f, encoding="utf-8-sig"))}
    r_vids = {r["video_id"] for r in csv.DictReader(open(ROOT / "outputs" / "relevance" / "judgments.csv", encoding="utf-8-sig"))
              if r["verdict"] == "R"}
    con = duckdb.connect(str(ROOT / "data" / "syria.duckdb"), read_only=True)
    con.execute("CREATE TEMP TABLE rv(video_id VARCHAR)")
    con.executemany("INSERT INTO rv VALUES (?)", [[v] for v in sorted(r_vids)])
    rows = con.execute("""SELECT m.comment_id, v.lang, v.title, m.text FROM comments m JOIN videos v USING (video_id)
        JOIN rv USING (video_id) WHERE epoch(m.published_at) - epoch(v.published_at) BETWEEN 0 AND 172800
        ORDER BY m.comment_id""").fetchall()
    con.close()

    pools = {t[0]: [] for t in tests}
    lists_pool = {}
    for cid, lang, title, text in rows:
        if cid in skip:
            continue
        fm = match_terms(text, full)
        for name, key, words, _ in tests:
            got = fm.get(key, set())
            if got and got <= words:
                pools[name].append((cid, lang, title, text, " ".join(sorted(got))))
        for key, terms in match_terms(text, core).items():
            lists_pool.setdefault((key, lang), []).append((cid, lang, title, text, " ".join(sorted(terms))))

    rnd = random.Random(SEED)
    picked = []
    for name, key, words, q in tests:
        pool = pools[name]
        for p in rnd.sample(pool, min(N_WORD, len(pool))):
            picked.append(("كلمة مشكوك فيها: " + name, q) + p)
    for key in NAMES:
        for lang in ("ar", "en"):
            pool = lists_pool.get((key, lang), [])
            q = f"هل الكلمة تقصد {NAMES[key]}؟"
            for p in rnd.sample(pool, min(N_LIST, len(pool))):
                picked.append((f"القائمة: {NAMES[key]} ({'قنوات عربية' if lang == 'ar' else 'قنوات إنجليزية'})", q) + p)

    out = ROOT / "outputs" / "entities"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "_key_precision.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["n", "test", "comment_id", "lang", "matched"])
        for i, p in enumerate(picked, 1):
            w.writerow([i, p[0], p[2], p[3], p[6]])

    navy = "12355B"
    wb = Workbook()
    st = wb.active
    st.title = "ابدأ هنا"
    st.sheet_view.rightToLeft = True
    st.column_dimensions["A"].width = 110
    for i, (t, big) in enumerate([
        ("فحص دقة قائمتي الأسماء", 1), ("", 0),
        ("في كل صف تعليق وجد فيه البرنامج كلمة من القائمة. الكلمة مكتوبة في عمود \"الكلمة\" بالشكل الموحّد (بلا همزات).", 0),
        ("اقرأ السؤال في الصف، ثم التعليق، وأجب: نعم، أو لا، أو غير واضح.", 0),
        ("السؤال فقط: هل الكلمة هنا تعني ما تقوله القائمة؟ لا يهم موقف المعلّق ولا موضوع التعليق.", 0),
        ("الصفوف مجمّعة حسب الاختبار، فالسؤال يتكرر في كل مجموعة.", 0),
        ("يكفي جواب سريع. المجموع نحو ساعة، ويمكن تقسيمه.", 0), ("", 0), ("تقدّمك", 2)], 1):
        c = st.cell(row=i, column=1, value=t)
        c.font = Font(bold=True, size=18, color=navy) if big == 1 else Font(bold=True, size=13, color=navy) if big == 2 else Font(size=12)
        c.alignment = Alignment(wrap_text=True)
    last = len(picked) + 1
    st.cell(row=10, column=1, value=f'="أنجزت "&COUNTA(\'الفحص\'!F2:F{last})&" من {len(picked)}"').font = Font(bold=True, size=14, color="1B7F3B")

    ws = wb.create_sheet("الفحص")
    ws.sheet_view.rightToLeft = True
    ws.append(["#", "الاختبار", "السؤال", "الكلمة", "التعليق", "جوابك", "ملاحظة (اختيارية)", "عنوان الفيديو"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=navy)
        c.alignment = Alignment(wrap_text=True, horizontal="center")
    for i, p in enumerate(picked, 1):
        ws.append([i, p[0], p[1], p[6], p[5].strip(), None, None, p[4]])
    for col, wd in zip("ABCDEFGH", [5, 26, 30, 14, 70, 12, 22, 34]):
        ws.column_dimensions[col].width = wd
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
        row[3].font = Font(bold=True, color="9A3412")
        row[7].font = Font(color="5A6578", size=9)
    dv = DataValidation(type="list", formula1='"نعم,لا,غير واضح"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"F2:F{last}")
    ws.conditional_formatting.add(f"F2:F{last}", FormulaRule(formula=['$F2="لا"'], fill=PatternFill("solid", fgColor="F8C9C4", bgColor="F8C9C4")))
    ws.conditional_formatting.add(f"F2:F{last}", FormulaRule(formula=['$F2="نعم"'], fill=PatternFill("solid", fgColor="D5EFD9", bgColor="D5EFD9")))
    ws.freeze_panes = "E2"
    wb.properties.creator = "Ahmad Afles"
    wb.save(OUT_XLSX)
    print("rows", len(picked), "->", OUT_XLSX)


if __name__ == "__main__":
    main()
