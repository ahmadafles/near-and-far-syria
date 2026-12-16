"""Copy everything collected so far into one clear folder, in formats any program opens.

Folder: 00_DATA_البيانات/ at the project root (sorted first).
  videos.csv           every video fetched (no comment text)
  comments.csv         every top-level comment (contains comment TEXT: delete by 8 Jan 2027)
  summary.xlsx         sheets: README, counts by channel and period, videos
  README.txt           what each file and column means
  00_الحصيلة.xlsx      plain overview: totals, by period and language, by channel, top videos (no comment text)
CSV files are UTF-8 with BOM, so Excel shows Arabic correctly. Times are Damascus time (UTC+3).
Run alone:  python -I -X utf8 scripts/export.py   (also runs automatically after every 01_collect.py run)
"""
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "syria.duckdb"
OUT = ROOT / "00_DATA_البيانات"
DELETE_BY = "8 يناير 2027"
CODES = ROOT / "data" / "llm" / "codes_all.csv"   # written by scripts/17_merge.py (codes only)
LABELS = {
    "S": "يتحدث عن شيء محدد", "E": "رد فعل عاطفي فقط", "U": "لا علاقة له بالموضوع", "L": "لغة أخرى",
    "F1": "خ1 إسرائيل", "F2": "خ2 روسيا", "F3": "خ3 إيران وحلفاؤها", "F4": "خ4 تركيا", "F5": "خ5 الولايات المتحدة",
    "F6": "خ6 الغرب وأوروبا", "F7": "خ7 دول ومنظمات أخرى",
    "D1": "د1 الطوائف والمكونات", "D2": "د2 الحكومة الجديدة", "D3": "د3 جرائم النظام السابق", "D4": "د4 الأمن في الداخل",
    "D5": "د5 الاقتصاد والمعيشة", "D6": "د6 اللاجئون", "D7": "د7 الإسلاميون والجهاديون",
    "G1": "ع1 الأسد وسقوطه", "G2": "ع2 بلد المعلّق", "G3": "ع3 الإعلام والقناة", "G4": "ع4 أخرى",
    "T1": "ن1 فرح وارتياح", "T2": "ن2 أمل", "T3": "ن3 خوف وتشاؤم", "T4": "ن4 غضب ولوم", "T5": "ن5 سخرية",
    "T6": "ن6 محايد", "T7": "ن7 مختلط", "T8": "ن8 حزن وتعاطف", "T9": "ن9 تأييد ومدح",
}

# data change log shown in 00_الحصيلة.xlsx (add a line whenever the data itself changes)
LOG = [
    ("2026-12-09", "أول جمع: 2,972 فيديو من رفوف القنوات والبحث، و63 تعليقاً تجريبياً"),
    ("2026-12-10", "1,728 فيديو إضافياً (بحث الفترة أ واختبار الاكتمال)"),
    ("2026-12-11", "الجمع الرئيسي للتعليقات: 497,295 تعليقاً رئيسياً"),
    ("2026-12-12", "40 فيديو و1,482 تعليقاً إضافياً (فيديوهات وُجدت من الوصف)"),
    ("2026-12-13", "إعادة جلب 53 فيديو من الفترة ب كانت نافذة أيامها الأربعة مفتوحة: 226 تعليقاً جديداً (لاختبار المتانة بنافذة 4 أيام فقط)"),
    ("2026-12-14", "أُضيفت أعمدة relevance وn_comments وn_48h وin_analysis للفيديوهات، وin_analysis ورموز التصنيف الآلي للتعليقات (التشغيل 1: 55,367 تعليقاً)"),
    ("2026-12-15", "التشغيل 2: صار المصنَّف 198,854 من 342,642 تعليقاً فريداً"),
    ("2026-12-16", "اكتمل التصنيف الآلي: كل تعليقات التحليل الـ350,271 لها رموز (4 تشغيلات على Kaggle، والفاشل أُعيد حتى صار صفراً)"),
]


def judgments():
    j = ROOT / "outputs" / "relevance" / "judgments.csv"
    if not j.exists():
        return pd.Series(dtype=str)
    return pd.read_csv(j, encoding="utf-8-sig").drop_duplicates("video_id", keep="last").set_index("video_id")["verdict"]


def add_analysis_flags(videos, comments):
    """Same rule as 14_llm_input.py: verdict R, not live, >= 20 comments within the first 48 hours."""
    videos["relevance"] = videos["video_id"].map(judgments()).fillna("?")
    videos["n_comments"] = videos["video_id"].map(comments.groupby("video_id").size()).fillna(0).astype(int)
    c48 = comments[comments["_h"].between(0, 48)]  # exact hours, not the rounded column
    videos["n_48h"] = videos["video_id"].map(c48.groupby("video_id").size()).fillna(0).astype(int)
    videos["in_analysis"] = ((videos["relevance"] == "R") & ~videos["has_live_details"].astype(bool) & (videos["n_48h"] >= 20))
    ok_v = set(videos.loc[videos["in_analysis"], "video_id"])
    comments["in_analysis"] = comments["video_id"].isin(ok_v) & comments.pop("_h").between(0, 48)


def add_llm_codes(comments):
    """Model codes per comment (empty until classified). Duplicates inherit the code of their representative."""
    cols = ["llm_type", "llm_topics", "llm_tone"]
    if not CODES.exists():
        for c in cols: comments[c] = ""
        return
    k = pd.read_csv(CODES, dtype=str).fillna("")
    k = k[k["ok"] == "True"].set_index("id")
    comments["llm_type"] = comments["comment_id"].map(k["type"]).fillna("")
    comments["llm_topics"] = comments["comment_id"].map(k["topics"]).fillna("")
    comments["llm_tone"] = comments["comment_id"].map(k["tone"]).fillna("")

README = f"""ملف البيانات المجمّعة: مشروع سوريا بعد عامين
================================================
يُحدَّث تلقائياً بعد كل تشغيل لسكربت الجمع. المصدر الأصلي هو قاعدة البيانات data/syria.duckdb، وهذا المجلد نسخة للقراءة والاستعراض.
لا تعدّل الملفات هنا، فالتعديل لا يرجع إلى المصدر، ويُكتب فوقه في التحديث التالي.
إن حُذف هذا المجلد يُعاد بناؤه بالأمر: python -I -X utf8 scripts/export.py
الاختصار "الأصل - مجلد قاعدة البيانات" يفتح مجلد data الذي فيه syria.duckdb. لا تحذف ذلك الملف ولا تنقله، فهو الأصل الوحيد.

تحذير: comments.csv يحوي نص التعليقات. سياسة يوتيوب تلزمنا بحذف النص في موعد أقصاه {DELETE_BY}، من هذا المجلد ومن data معاً.
لا يحوي أي اسم معلق. عمود author_hash بصمة مشفرة لا تكشف الهوية، تفيد فقط في معرفة إن كتب الشخص نفسه أكثر من تعليق.

الأوقات كلها بتوقيت دمشق (UTC+3).

videos.csv: كل فيديو جُلبت تفاصيله
- video_id ورابطه url
- channel: رمز القناة (AJ = الجزيرة، BBC، DW، F24 = فرانس 24، TRT، EN = يورونيوز، ARB = العربية) مع اللغة (_ar أو _en)
- pair, lang, period (A = 8 ديسمبر 2024 إلى 7 يناير 2025، B = 8 نوفمبر إلى 8 ديسمبر 2026)
- published_damascus: وقت النشر
- title, duration_s (المدة بالثواني)، has_live_details (بث مباشر أو عرض أول)
- view_count, like_count, comment_count (يشمل الردود، كما يعرضه يوتيوب)
- comments_disabled: التعليقات مغلقة
- qualifies: هل يحقق قاعدة العنوان. match_reason: الكلمة أو الكلمات التي طابقت
- found_via: كيف وُجد (playlist = رف القناة، search_A = البحث، search_audit = اختبار الاكتمال)
- relevance: حكم الصلة (R = سوريا موضوعه الرئيسي، غير ذلك = لا، ? = لم يُحكم)
- n_comments: التعليقات المجموعة، n_48h: منها خلال أول 48 ساعة، in_analysis: هل يدخل التحليل الرئيسي

comments.csv: كل تعليق رئيسي (دون الردود)
- comment_id, video_id, channel, lang, period
- published_damascus: وقت كتابة التعليق
- hours_after_video: كم ساعة بعد نشر الفيديو كُتب (لتطبيق نافذة الأيام N لاحقاً)
- like_count, reply_count, author_hash
- in_analysis: هل يدخل التحليل الرئيسي (فيديو "رئيسي"، ليس بثاً مباشراً، فيه 20 تعليقاً على الأقل خلال 48 ساعة، والتعليق نفسه خلال أول 48 ساعة)
- llm_type, llm_topics, llm_tone: رموز التصنيف الآلي (فارغة لما لم يُصنّف بعد). معنى كل رمز في ورقة "دليل الرموز" في 00_الحصيلة.xlsx
- text: نص التعليق (آخر عمود)

ابدأ من 00_الحصيلة.xlsx: ملخص واضح بالعربية لكل ما جُمع (المجموع، حسب الفترة واللغة، حسب القناة، أكثر الفيديوهات تعليقاً، قائمة فيديوهات سوريا بروابطها، تقدم التصنيف، دليل الرموز، وسجل التحديثات بتواريخه). لا يحوي نص أي تعليق.
يُحدَّث أيضاً بعد كل دمج لنتائج التصنيف (scripts/17_merge.py ثم scripts/export.py).
summary.xlsx: ملخص الأعداد لكل قناة وفترة، وجدول الفيديوهات نفسه.
"""


def export(quiet=False):
    if not DB.exists():
        return
    OUT.mkdir(exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("SET TimeZone='Asia/Damascus'")
    videos = con.execute("""
        SELECT v.video_id, 'https://www.youtube.com/watch?v=' || v.video_id AS url, v.channel, v.pair, v.lang, v.period,
               strftime(v.published_at AT TIME ZONE 'Asia/Damascus', '%Y-%m-%d %H:%M') AS published_damascus,
               v.title, v.duration_s, v.has_live_details, v.view_count, v.like_count, v.comment_count,
               v.comments_disabled, v.qualifies, v.match_reason,
               (SELECT string_agg(DISTINCT found_via, ',') FROM candidates c WHERE c.video_id = v.video_id) AS found_via,
               strftime(v.fetched_at AT TIME ZONE 'Asia/Damascus', '%Y-%m-%d %H:%M') AS fetched_damascus
        FROM videos v ORDER BY v.period, v.channel, v.published_at""").df()
    comments = con.execute("""
        SELECT c.comment_id, c.video_id, v.channel, v.lang, v.period,
               strftime(c.published_at AT TIME ZONE 'Asia/Damascus', '%Y-%m-%d %H:%M') AS published_damascus,
               round(epoch(c.published_at - v.published_at) / 3600.0, 1) AS hours_after_video,
               epoch(c.published_at - v.published_at) / 3600.0 AS _h,
               c.like_count, c.reply_count, c.author_hash, c.text,
               strftime(c.fetched_at AT TIME ZONE 'Asia/Damascus', '%Y-%m-%d %H:%M') AS fetched_damascus
        FROM comments c JOIN videos v USING (video_id) ORDER BY v.period, v.channel, c.video_id, c.published_at""").df()
    counts = con.execute("""
        SELECT v.period, v.lang, v.channel, count(*) AS videos_fetched, sum(v.qualifies::INT) AS videos_qualify,
               sum((v.qualifies AND v.comment_count >= 20 AND NOT v.comments_disabled)::INT) AS qualify_20plus_comments,
               (SELECT count(*) FROM comments c JOIN videos w USING (video_id)
                 WHERE w.channel = v.channel AND w.period = v.period) AS comments_collected
        FROM videos v GROUP BY ALL ORDER BY 1, 2, 3""").df()
    con.close()
    add_analysis_flags(videos, comments)
    add_llm_codes(comments)
    txt = comments.pop("text"); comments["text"] = txt  # keep the long text column last

    videos.to_csv(OUT / "videos.csv", index=False, encoding="utf-8-sig")
    comments.to_csv(OUT / "comments.csv", index=False, encoding="utf-8-sig")
    (OUT / "README.txt").write_text(README, encoding="utf-8-sig")
    with pd.ExcelWriter(OUT / "summary.xlsx", engine="openpyxl") as xw:
        pd.DataFrame({"README": README.splitlines()}).to_excel(xw, sheet_name="README", index=False)
        counts.to_excel(xw, sheet_name="counts", index=False)
        videos.to_excel(xw, sheet_name="videos", index=False)
        for ws in xw.book.worksheets:
            ws.sheet_view.rightToLeft = ws.title == "README"
            ws.freeze_panes = "A2"
    overview(videos, comments)
    if not quiet:
        print(f"[export] {OUT.name}: {len(videos)} videos, {len(comments)} comments")


CH = {"AJ": "الجزيرة", "ARB": "العربية", "BBC": "بي بي سي", "DW": "دويتشه فيله", "EN": "يورونيوز", "F24": "فرانس 24", "TRT": "تي آر تي"}
PER = {"A": "الفترة أ: 8 ديسمبر 2024 إلى 7 يناير 2025 (سقوط الأسد)", "B": "الفترة ب: 8 نوفمبر إلى 8 ديسمبر 2026 (بعد عامين)"}
LANG = {"ar": "القنوات العربية", "en": "القنوات الإنجليزية"}


def overview(videos, comments):
    """00_الحصيلة.xlsx: a plain overview of everything collected (counts only, no comment text)."""
    from openpyxl.styles import Alignment, Font, PatternFill
    v = videos.copy()
    v["verdict"] = v["relevance"]
    q = v[v["verdict"] == "R"]
    an = v[v["in_analysis"]]
    ca = comments[comments["in_analysis"]]
    done = int((ca["llm_type"] != "").sum())
    vids_with = v[v["n_comments"] > 0]
    tot = [
        ("القنوات", "7 مؤسسات، لكل منها قناة عربية وقناة إنجليزية على يوتيوب (14 قناة)"),
        ("1. فيديوهات فُحصت (كل ما وجدناه بالبحث وعلى رفوف القنوات)", f"{len(v):,}"),
        ("2. منها موضوعها الرئيسي سوريا (حكم \"رئيسي\" على العنوان والوصف)", f"{len(q):,}"),
        ("3. فيديوهات جُمعت تعليقاتها (كل فيديو في الشبكة فيه 20 تعليقاً فأكثر)", f"{len(vids_with):,}"),
        ("4. التعليقات الرئيسية المجموعة (دون الردود)", f"{len(comments):,}"),
        ("5. ما يدخل التحليل الرئيسي: فيديوهات \"رئيسي\"، ليست بثاً مباشراً، وفيها 20 تعليقاً على الأقل خلال أول 48 ساعة",
         f"{len(an):,} فيديو، و{int(an['n_48h'].sum()):,} تعليقاً (قبل فلتر لغة التعليق وتنظيف التكرار، فالرقم النهائي أقل قليلاً)"),
        ("معلّقون مختلفون في كل ما جُمع (تقديراً من البصمة المشفرة)", f"{comments['author_hash'].nunique():,}"),
        ("تاريخ آخر جمع", str(comments["fetched_damascus"].max()) if len(comments) else ""),
        ("", ""),
        ("6. التصنيف الآلي (Qwen3.5-9B، تعليمات v2b): تعليقات التحليل التي صُنّفت حتى الآن",
         f"{done:,} من {len(ca):,} ({100 * done / max(len(ca), 1):.0f}%). الرموز في أعمدة llm_type وllm_topics وllm_tone في comments.csv"),
        ("تاريخ هذا التحديث", pd.Timestamp.now(tz="Asia/Damascus").strftime("%Y-%m-%d %H:%M")),
        ("مهم", "هذه أعداد ما جُمع وتقدّم التصنيف، وليست نتائج. لا تُقرأ نسب الموضوعات قبل اكتمال التصنيف."),
        ("مهم", "نص التعليقات في comments.csv يُحذف قبل 8 يناير 2027 (سياسة يوتيوب). لا أسماء معلقين في أي ملف."),
    ]
    rows = []
    for (per, lang), g in q.groupby(["period", "lang"]):
        a = an[(an["period"] == per) & (an["lang"] == lang)]
        rows.append({"الفترة": PER[per], "اللغة": LANG[lang], "فيديوهات رئيسي": len(g),
                     "تدخل التحليل (فيديو)": len(a), "تعليقات 48 ساعة فيها": int(a["n_48h"].sum()),
                     "كل التعليقات المجموعة": int(g["n_comments"].sum()), "المشاهدات": int(g["view_count"].fillna(0).sum())})
    by_pl = pd.DataFrame(rows)
    rows = []
    for (per, pair, lang), g in q.groupby(["period", "pair", "lang"]):
        a = an[(an["period"] == per) & (an["pair"] == pair) & (an["lang"] == lang)]
        rows.append({"الفترة": per, "القناة": CH.get(pair, pair), "اللغة": "عربي" if lang == "ar" else "إنجليزي",
                     "فيديوهات رئيسي": len(g), "تدخل التحليل (فيديو)": len(a), "تعليقات 48 ساعة فيها": int(a["n_48h"].sum()),
                     "كل التعليقات المجموعة": int(g["n_comments"].sum()), "المشاهدات": int(g["view_count"].fillna(0).sum())})
    by_ch = pd.DataFrame(rows)
    top = q.sort_values("n_comments", ascending=False).head(50)[
        ["period", "channel", "published_damascus", "title", "n_comments", "view_count", "url"]].rename(columns={
        "period": "الفترة", "channel": "القناة", "published_damascus": "تاريخ النشر", "title": "العنوان",
        "n_comments": "التعليقات المجموعة", "view_count": "المشاهدات", "url": "الرابط"})
    vid = q[["period", "channel", "published_damascus", "title", "duration_s", "view_count", "n_comments", "url"]].rename(columns={
        "period": "الفترة", "channel": "القناة", "published_damascus": "تاريخ النشر", "title": "العنوان",
        "duration_s": "المدة (ثانية)", "view_count": "المشاهدات", "n_comments": "التعليقات المجموعة", "url": "الرابط"})
    with pd.ExcelWriter(OUT / "00_الحصيلة.xlsx", engine="openpyxl") as xw:
        pd.DataFrame(tot, columns=["البند", "العدد"]).to_excel(xw, sheet_name="الحصيلة", index=False)
        ws0 = xw.book["الحصيلة"]; ws0.column_dimensions["A"].width = 80
        by_pl.to_excel(xw, sheet_name="حسب الفترة واللغة", index=False)
        by_ch.to_excel(xw, sheet_name="حسب القناة", index=False)
        top.to_excel(xw, sheet_name="أكثر 50 فيديو تعليقاً", index=False)
        vid.to_excel(xw, sheet_name="كل فيديوهات رئيسي", index=False)
        prog = ca.assign(done=ca["llm_type"] != "").groupby(["period", "lang"]).agg(
            تعليقات_التحليل=("comment_id", "size"), صُنّف=("done", "sum")).reset_index()
        prog["النسبة %"] = (100 * prog["صُنّف"] / prog["تعليقات_التحليل"]).round(1)
        prog["period"] = prog["period"].map(PER); prog["lang"] = prog["lang"].map(LANG)
        prog.rename(columns={"period": "الفترة", "lang": "اللغة"}).to_excel(xw, sheet_name="تقدم التصنيف", index=False)
        pd.DataFrame([{"الرمز": k, "المعنى": v} for k, v in LABELS.items()]).to_excel(xw, sheet_name="دليل الرموز", index=False)
        pd.DataFrame(LOG, columns=["التاريخ", "ما تغيّر في البيانات"]).to_excel(xw, sheet_name="سجل التحديثات", index=False)
        head = PatternFill("solid", fgColor="1F3A5F")
        for ws in xw.book.worksheets:
            ws.sheet_view.rightToLeft = True
            ws.freeze_panes = "A2"
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF"); c.fill = head
            for col in ws.columns:
                w = max(len(str(c.value or "")) for c in col[:200])
                ws.column_dimensions[col[0].column_letter].width = min(max(w + 2, 10), 70)
            for r in ws.iter_rows(min_row=2):
                for c in r:
                    if isinstance(c.value, int): c.number_format = "#,##0"
                    if isinstance(c.value, str) and c.value.startswith("https://"): c.hyperlink = c.value
        ws = xw.book["الحصيلة"]
        ws.column_dimensions["B"].width = 90
        for r in ws.iter_rows(min_row=2):
            r[1].alignment = Alignment(wrap_text=True, vertical="top")


if __name__ == "__main__":
    export()
