"""Choose the comment window N from period A comment DATES only (no text is read).

Rule fixed in NOTES.md on 9 Dec 2026, before any comment was collected:
  for each video, the number of days after publication needed to reach 90% of its
  first-month (30 days) top-level comments; N = the median over videos, rounded up, capped at 3.

Videos used: period A, judged "main" (R), 20+ comments (the analysis set).
Also printed for every period A video with comments, as a check.

Usage: python -I -X utf8 scripts/02_window_n.py
"""
import csv
import math
import pathlib
import statistics

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "syria.duckdb"
JUDG = ROOT / "outputs" / "relevance" / "judgments.csv"
OUT = ROOT / "outputs" / "window_n.csv"
SHARE, MONTH_H, CAP = 0.90, 30 * 24, 3


def main():
    verdict = {}
    with open(JUDG, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            verdict[r["video_id"]] = r["verdict"]

    con = duckdb.connect(str(DB), read_only=True)
    rows = con.execute("""
        SELECT v.video_id, v.channel, v.lang, v.comment_count,
               (epoch(c.published_at) - epoch(v.published_at)) / 3600.0 AS h
        FROM videos v JOIN comments c USING (video_id)
        WHERE v.period = 'A'""").fetchall()
    con.close()

    per = {}
    for vid, ch, lang, cc, h in rows:
        d = per.setdefault(vid, {"ch": ch, "lang": lang, "cc": cc, "h": []})
        d["h"].append(h)

    out, sets = [], {"main20": [], "all": []}
    for vid, d in per.items():
        month = sorted(x for x in d["h"] if 0 <= x <= MONTH_H)
        if not month:
            continue
        k = math.ceil(SHARE * len(month)) - 1
        h90 = month[k]
        within = {n: sum(1 for x in month if x <= n * 24) / len(month) for n in (1, 2, 3)}
        main20 = verdict.get(vid) == "R" and (d["cc"] or 0) >= 20
        out.append([vid, d["ch"], d["lang"], d["cc"], len(month), round(h90, 1),
                    round(within[1], 3), round(within[2], 3), round(within[3], 3), int(main20)])
        sets["all"].append(h90)
        if main20:
            sets["main20"].append(h90)

    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["video_id", "channel", "lang", "comment_count", "month_comments", "hours_to_90pct",
                    "share_day1", "share_day2", "share_day3", "main_20plus"])
        w.writerows(out)

    for name, hs in sets.items():
        if not hs:
            print(name, "no videos")
            continue
        med = statistics.median(hs)
        q1, q3 = statistics.quantiles(hs, n=4)[0], statistics.quantiles(hs, n=4)[2]
        n_raw = math.ceil(med / 24)
        print(f"{name}: videos {len(hs)}, median hours to 90% = {med:.1f} (IQR {q1:.1f} to {q3:.1f}), "
              f"N = {min(max(n_raw, 1), CAP)} (uncapped {n_raw})")

    main = [r for r in out if r[-1]]
    for lang in ("ar", "en"):
        sub = [r for r in main if r[2] == lang]
        if sub:
            print(f"  main20 {lang}: videos {len(sub)}, median hours to 90% = "
                  f"{statistics.median(r[5] for r in sub):.1f}, mean share within 1/2/3 days = "
                  + "/".join(f"{statistics.mean(r[6 + i] for r in sub):.2f}" for i in range(3)))
    print("written", OUT)


if __name__ == "__main__":
    main()
