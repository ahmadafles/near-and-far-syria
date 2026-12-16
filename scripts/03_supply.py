"""Angle Z1: the collapse of supply, with demand as context (no comment text is read).

Supply  = videos judged "main" (R) per channel and period, all of them, whatever their comment count.
Share   = R videos / all uploads in period B (the uploads playlist is complete only for B).
Demand  = top-level comments in the first 48 h per R video. Comments were collected only for videos
          with >= 20 comments (YouTube total), so demand is a range: low = uncollected videos count 0,
          high = they count their full YouTube comment total (an upper bound).
Daily   = R videos published per day, language and period (for the timeline with events).

Usage: python -I -X utf8 scripts/03_supply.py
"""
import csv
import json
import pathlib
from collections import defaultdict

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "syria.duckdb"
JUDG = ROOT / "outputs" / "relevance" / "judgments.csv"
PLAYLIST_RAW = ROOT / "data" / "raw" / "playlistItems"
OUT = ROOT / "outputs" / "supply"
WINDOW_S = 48 * 3600
B_START, B_END = "2026-11-08T00:00:00+03:00", "2026-12-09T00:00:00+03:00"


def main():
    import datetime as dt
    verdict = {}
    with open(JUDG, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            verdict[r["video_id"]] = r["verdict"]

    con = duckdb.connect(str(DB), read_only=True)
    vids = con.execute("""SELECT video_id, channel, lang, period, published_at, comment_count FROM videos""").fetchall()
    win = dict(con.execute(f"""SELECT v.video_id, count(*) FROM videos v JOIN comments c USING (video_id)
        WHERE epoch(c.published_at) - epoch(v.published_at) BETWEEN 0 AND {WINDOW_S} GROUP BY 1""").fetchall())
    collected = {r[0] for r in con.execute("SELECT DISTINCT video_id FROM comments").fetchall()}
    ch_id = {}
    for (name,) in con.execute("SELECT DISTINCT channel FROM videos").fetchall():
        ch_id[name] = None
    con.close()

    # all uploads in period B per channel, from the raw playlist pages (uploads playlist id -> channel via config)
    cfg = json.loads((ROOT / "config" / "channels.json").read_text(encoding="utf-8"))["pairs"]
    up2ch = {"UU" + c["id"][2:]: f"{pair}_{lang}" for pair, langs in cfg.items() for lang, c in langs.items()}
    b0, b1 = dt.datetime.fromisoformat(B_START), dt.datetime.fromisoformat(B_END)
    uploads = defaultdict(set)
    for p in PLAYLIST_RAW.glob("*.jsonl"):
        for line in p.open(encoding="utf-8"):
            rec = json.loads(line)
            ch = up2ch.get(rec["params"].get("playlistId"))
            for it in rec["response"].get("items", []):
                pub = it["contentDetails"].get("videoPublishedAt")
                if ch and pub and b0 <= dt.datetime.fromisoformat(pub.replace("Z", "+00:00")) < b1:
                    uploads[ch].add(it["contentDetails"]["videoId"])

    rows = defaultdict(lambda: {"R": 0, "R20": 0, "dem_lo": 0, "dem_hi": 0})
    daily = defaultdict(int)
    for vid, ch, lang, per, pub, cc in vids:
        if verdict.get(vid) != "R":
            continue
        r = rows[(per, ch)]
        r["R"] += 1
        w = win.get(vid, 0)
        if w >= 20:
            r["R20"] += 1
        if vid in collected:
            r["dem_lo"] += w
            r["dem_hi"] += w
        else:
            r["dem_hi"] += cc or 0
        day = (pub + dt.timedelta(hours=3)).date() if pub.tzinfo else pub.date()
        daily[(per, lang, day.isoformat())] += 1

    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "supply_by_channel.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["period", "channel", "main_videos", "main_videos_20in48h", "all_uploads_B",
                    "syria_share_B", "comments48h_low", "comments48h_high", "per_video_low", "per_video_high"])
        for (per, ch), r in sorted(rows.items()):
            up = len(uploads.get(ch, ())) if per == "B" else ""
            share = round(r["R"] / up, 3) if per == "B" and up else ""
            w.writerow([per, ch, r["R"], r["R20"], up, share, r["dem_lo"], r["dem_hi"],
                        round(r["dem_lo"] / r["R"], 1), round(r["dem_hi"] / r["R"], 1)])
    with open(OUT / "supply_daily.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["period", "lang", "date_damascus", "main_videos"])
        for k in sorted(daily):
            w.writerow([*k, daily[k]])

    print("period channel | main videos | B uploads, Syria share | 48h comments per video (low-high)")
    tot = defaultdict(lambda: [0, 0, 0, 0])
    for (per, ch), r in sorted(rows.items()):
        up = len(uploads.get(ch, ()))
        extra = f"{up}, {r['R'] / up:.1%}" if per == "B" and up else "-"
        print(f"{per} {ch:7} | {r['R']:4} | {extra:14} | {r['dem_lo'] / r['R']:.0f}-{r['dem_hi'] / r['R']:.0f}")
        t = tot[(per, ch[-2:])]
        t[0] += r["R"]; t[1] += r["dem_lo"]; t[2] += r["dem_hi"]; t[3] += up if per == "B" else 0
    for k, t in sorted(tot.items()):
        print(k, "main videos", t[0], "| comments48h", t[1], "-", t[2], "| B uploads", t[3])
    if not up2ch:
        print("NOTE: channel config not found, B uploads not computed")


if __name__ == "__main__":
    main()
