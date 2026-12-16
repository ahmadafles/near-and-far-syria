"""Development sample for the codebook: 300 comments + the 20 most repeated texts.

Frame: comments on videos judged "main" (R), written within 48 h of publication, in the channel's script
(Arabic letters for Arabic channels, Latin for English ones). Four cells (period x language), 75 each,
spread as evenly as possible over channels (diversity matters more than proportions here).
No proportions or comparisons are computed from this sample. The gold sample is drawn later and excludes it.
The reading file hides channel and period, keeps only the video title and the comment, in random order.

Usage: python -I -X utf8 scripts/04_dev_sample.py
"""
import csv
import pathlib
import random

import duckdb

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "syria.duckdb"
JUDG = ROOT / "outputs" / "relevance" / "judgments.csv"
OUT = ROOT / "outputs" / "coding"
SEED, PER_CELL = 20261211, 75


def main():
    rnd = random.Random(SEED)
    r_vids = set()
    with open(JUDG, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["verdict"] == "R":
                r_vids.add(r["video_id"])
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("CREATE TEMP TABLE rv(video_id VARCHAR)")
    con.executemany("INSERT INTO rv VALUES (?)", [[v] for v in sorted(r_vids)])
    rows = con.execute(r"""
        SELECT m.comment_id, v.period, v.lang, v.channel, v.title, m.text,
               length(regexp_replace(m.text,'[^\x{0600}-\x{06FF}]','','g')) ar_n,
               length(regexp_replace(m.text,'[^A-Za-z]','','g')) la_n,
               regexp_replace(lower(m.text),'[^\p{L}\p{N}]+',' ','g') norm
        FROM comments m JOIN videos v USING (video_id) JOIN rv USING (video_id)
        WHERE epoch(m.published_at) - epoch(v.published_at) BETWEEN 0 AND 172800
        ORDER BY m.comment_id""").fetchall()
    con.close()

    pool = {}
    counts = {}
    for cid, per, lang, ch, title, text, ar_n, la_n, norm in rows:
        key = norm.strip()
        if len(key) >= 20:
            counts[key] = counts.get(key, (0, text, title))
            counts[key] = (counts[key][0] + 1, counts[key][1], counts[key][2])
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
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "_key_dev300.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["n", "comment_id", "period", "lang", "channel"])
        for n, p in enumerate(picked, 1):
            w.writerow([n, p[0], p[1], p[2], p[3]])
    with open(OUT / "dev300_read.txt", "w", encoding="utf-8") as f:
        for n, p in enumerate(picked, 1):
            f.write(f"#{n} | فيديو: {p[4]}\n{p[5].strip()}\n\n")
    top = sorted(counts.values(), key=lambda x: -x[0])[:20]
    with open(OUT / "dev_top_repeated.txt", "w", encoding="utf-8") as f:
        for k, (n, text, title) in enumerate(top, 1):
            f.write(f"#R{k} | تكرر {n} مرة | مثال فيديو: {title}\n{text.strip()}\n\n")
    print("picked", len(picked), "cells", {c: min(PER_CELL, sum(len(v) for v in pool[c].values())) for c in pool})


if __name__ == "__main__":
    main()
