"""English version of the gold-sample coding sheet for the second coder (same 400 comments, same order).

Reads the comments from outputs/coding/gold400_Coder2.xlsx (built by 07_gold_sheet.py), so the sample is identical.
Labels are English. Mapping back to the codebook (analysis uses the codes):
  Type: Talks about something specific = محتوى بموضوع, Emotional reaction only = تفاعل بلا موضوع,
        Not related = ضجيج, Another language = لغة أخرى. Unsure: empty = متأكد, Unsure = غير متأكد.
  Topics F1-F7 = خ1-خ7, D1-D7 = د1-د7, G1-G4 = ع1-ع4. Feelings T1-T9 = ن1-ن9.
Output: a path given on the command line (default outputs/coding/send_coder2/Comment_Coding.xlsx). Never in git.

Usage: python -I -X utf8 scripts/08_gold_sheet_en.py [output.xlsx]
"""
import pathlib
import sys

import openpyxl
from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "outputs" / "coding" / "gold400_Coder2.xlsx"

TYPES = ["Talks about something specific", "Emotional reaction only", "Not related", "Another language"]
TOPICS = [("F1 Israel", "Strikes, incursions in the south, \"Israel is behind it\""),
          ("F2 Russia", "Bases, support for the old regime, Assad fleeing to Moscow"),
          ("F3 Iran and allies", "Iran and Hezbollah and their role in Syria"),
          ("F4 Turkey", "Support for factions, the border, influence on the new rulers"),
          ("F5 USA", "Sanctions, US bases, contacts with the new rulers"),
          ("F6 The West and Europe", "\"The West\" in general, or a European country"),
          ("F7 Other countries", "Gulf, Egypt, Algeria, Yemen and the Houthis, the UN"),
          ("D1 Sects and communities", "Alawites, Druze, Kurds, Christians, Sunnis, sectarianism"),
          ("D2 New government", "Al-Sharaa, the government, constitution, elections, partition"),
          ("D3 Crimes of the old regime", "Prisons, the missing, torture, chemical weapons, trials"),
          ("D4 Security inside Syria", "Theft, loose weapons, killings, clashes in Syria now"),
          ("D5 Economy and living", "Prices, salaries, electricity, the currency"),
          ("D6 Refugees", "Return, camps, deportation, displaced people"),
          ("D7 Islamists and jihadists", "Judging the rulers as jihadist: terrorists, al-Qaeda, sharia"),
          ("G1 Assad and his fall", "The fall, Assad fleeing, judging his rule"),
          ("G2 Commenter's own country", "\"When is our turn?\""),
          ("G3 Media and the channel", "Judging the report, the channel or a guest"),
          ("G4 Other", "Fits nothing above (write a note)")]
FEELINGS = [("T1 Joy and relief", "Joy at an event: \"Thank God we are free\""),
            ("T2 Hope", "A good wish: \"I hope it becomes stable\""),
            ("T3 Fear and pessimism", "A bad expectation: \"Worse is coming\""),
            ("T4 Anger and blame", "A negative judgement, accusation or insult"),
            ("T5 Sarcasm", "Mocking, means the opposite"),
            ("T6 Neutral", "News, question or analysis with no blame"),
            ("T7 Mixed", "Rare: two feelings exactly equal"),
            ("T8 Sadness and sympathy", "Mercy and sympathy: \"May he rest in peace\""),
            ("T9 Support and praise", "Praising a person or side: \"Well done\"")]
UNSURE = ["Unsure"]


def main():
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "outputs" / "coding" / "send_coder2" / "Comment_Coding.xlsx"
    src = openpyxl.load_workbook(SRC)["التصنيف"]
    rows = [(r[0], r[1], r[2]) for r in src.iter_rows(min_row=2, values_only=True)]
    assert len(rows) == 400 and [r[0] for r in rows] == list(range(1, 401))

    navy, thin = "12355B", Side(style="thin", color="C9D3E0")
    wb = Workbook()
    start = wb.active
    start.title = "Start here"
    start.column_dimensions["A"].width = 110
    lines = [
        ("Coding YouTube comments about Syria", "title"),
        ("", None),
        ("What to do: read each comment in the \"Coding\" tab and pick from the lists its type, its topic and the feeling in it.", None),
        ("Full explanation and examples are in the attached PDF guide. Read its first page before you start.", None),
        ("", None),
        ("How to fill each row", "head"),
        ("1. Type: pick from the list. Cells you do not need turn grey, so leave them empty.", None),
        ("2. Topic 1: required when the comment talks about something specific. Topics 2 and 3 are optional.", None),
        ("3. Feeling: one feeling, the strongest.", None),
        ("4. Unsure: leave it empty if you are confident. Pick it only when you really hesitate, and write why in the note.", None),
        ("5. Note: only with \"Unsure\" or with the topic \"G4 Other\".", None),
        ("A red cell means something is missing in that row.", None),
        ("", None),
        ("Important", "head"),
        ("Work alone: do not discuss the comments with anyone, do not use any AI tool, and do not open the video.", None),
        ("Take the topic from what the comment says, not from the video title.", None),
        ("Do not spend long on one comment. Save the file after each session. About 4 to 5 hours in total.", None),
        ("", None),
        ("Your progress", "head"),
    ]
    for i, (t, kind) in enumerate(lines, 1):
        c = start.cell(row=i, column=1, value=t)
        c.alignment = Alignment(wrap_text=True)
        c.font = (Font(bold=True, size=18, color=navy) if kind == "title" else
                  Font(bold=True, size=13, color=navy) if kind == "head" else Font(size=12))
    last = len(rows) + 1
    prog = start.cell(row=len(lines) + 1, column=1,
                      value=f'="Done "&COUNTA(Coding!D2:D{last})&" of {len(rows)} comments"')
    prog.font = Font(bold=True, size=14, color="1B7F3B")

    ws = wb.create_sheet("Coding")
    head = ["#", "Video title", "Comment", "1. Type", "2. Topic 1", "Topic 2 (optional)",
            "Topic 3 (optional)", "3. Feeling", "Unsure?", "Note"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=navy)
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[1].height = 32
    for n, title, text in rows:
        ws.append([n, title, text] + [None] * 7)
    for i, wdt in enumerate([5, 34, 64, 26, 28, 24, 24, 24, 10, 28]):
        ws.column_dimensions[chr(65 + i)].width = wdt
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.border = Border(bottom=thin)
        row[1].font = Font(color="5A6578", size=9)
        row[2].font = Font(size=11)

    lists = wb.create_sheet("Lists")
    cols = [("Type", TYPES), ("Topics", [t for t, _ in TOPICS]), ("Feelings", [t for t, _ in FEELINGS]), ("Unsure", UNSURE)]
    for i, (name, vals) in enumerate(cols):
        col = chr(65 + i)
        lists[f"{col}1"] = name
        for j, v in enumerate(vals, 2):
            lists[f"{col}{j}"] = v
    lists.sheet_state = "hidden"
    for rng, col, n in [("D", "A", len(TYPES)), ("E", "B", len(TOPICS)), ("F", "B", len(TOPICS)),
                        ("G", "B", len(TOPICS)), ("H", "C", len(FEELINGS)), ("I", "D", len(UNSURE))]:
        dv = DataValidation(type="list", formula1=f"=Lists!${col}$2:${col}${n + 1}", allow_blank=True,
                            showErrorMessage=True, errorTitle="Pick from the list",
                            error="Click the arrow next to the cell and pick from the list.")
        ws.add_data_validation(dv)
        dv.add(f"{rng}2:{rng}{last}")
    grey = PatternFill("solid", fgColor="D9D9D9", bgColor="D9D9D9")
    red = PatternFill("solid", fgColor="F8C9C4", bgColor="F8C9C4")
    no_topic = f'OR($D2="{TYPES[1]}",$D2="{TYPES[2]}",$D2="{TYPES[3]}")'
    no_feel = f'OR($D2="{TYPES[2]}",$D2="{TYPES[3]}")'
    ws.conditional_formatting.add(f"E2:G{last}", FormulaRule(formula=[no_topic], fill=grey, stopIfTrue=True))
    ws.conditional_formatting.add(f"H2:H{last}", FormulaRule(formula=[no_feel], fill=grey, stopIfTrue=True))
    ws.conditional_formatting.add(f"E2:E{last}", FormulaRule(formula=[f'AND($D2="{TYPES[0]}",$E2="")'], fill=red))
    ws.conditional_formatting.add(f"H2:H{last}", FormulaRule(
        formula=[f'AND(OR($D2="{TYPES[0]}",$D2="{TYPES[1]}"),$H2="")'], fill=red))
    ws.conditional_formatting.add(f"J2:J{last}", FormulaRule(
        formula=['AND($J2="",OR($I2="Unsure",LEFT($E2,2)="G4",LEFT($F2,2)="G4",LEFT($G2,2)="G4"))'], fill=red))
    ws.freeze_panes = "D2"

    quick = wb.create_sheet("Quick guide")
    quick.column_dimensions["A"].width = 32
    quick.column_dimensions["B"].width = 64
    quick.append(["Topic", "When to pick it"])
    for t, h in TOPICS:
        quick.append([t, h])
    quick.append([])
    quick.append(["Feeling", "When to pick it"])
    fh = quick.max_row
    for t, h in FEELINGS:
        quick.append([t, h])
    for r in (1, fh):
        for c in quick[r]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=navy)
    for row in quick.iter_rows(min_row=2):
        row[0].font = Font(bold=True)
    wb.active = 0
    wb.properties.title = "Comment coding"
    wb.properties.creator = "Ahmad Afles"
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print("saved", out, len(rows))


if __name__ == "__main__":
    main()
