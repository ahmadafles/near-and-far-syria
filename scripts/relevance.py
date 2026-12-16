"""Video relevance judging in batches (step 5 of the methodology).

python scripts/relevance.py next [N]        -> prints the next batch of unjudged net videos (priority: 20+ comments)
python scripts/relevance.py save <batch> "<codes>"  -> codes like "3:P 17:N 22:P? 40:N?"; every other item in the batch = R
python scripts/relevance.py status
Codes: R main (رئيسي), P partial (جزئي), N no (لا); a trailing ? marks "unsure".
Judge: Claude Opus 5.5, reading title + cleaned description, same definition as the 200-video test.
"""
import sys, re, json, csv, datetime as dt
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "relevance"
OUT.mkdir(parents=True, exist_ok=True)
JUDG = OUT / "judgments.csv"
BATCHES = OUT / "batches.json"
NET = """EXISTS (SELECT 1 FROM candidates c WHERE c.video_id = v.video_id AND
    ((v.period = 'A' AND c.found_via = 'search_A') OR (v.period = 'B' AND c.found_via IN ('playlist', 'playlist_desc'))))"""
CUT = re.compile(r"(={3,}|-{5,}|\* \* \*|تابعونا|لمعلومات أكثر|انضموا إلى|🔔|Subscribe|For more news|Follow (us|DW)|READ MORE|Like us on|هذه القناة الرسمية|#\w+)", re.I)
LABEL = {"R": "رئيسي", "P": "جزئي", "N": "لا"}


def clean(d, n):
    d = re.sub(r"https?://\S+|www\.\S+", "", d or "")
    m = CUT.search(d)
    if m:
        d = d[: m.start()]
    d = re.sub(r"\s+", " ", d).strip()
    return d[:n] + ("…" if len(d) > n else "")


def load_judged():
    if not JUDG.exists():
        return {}
    with open(JUDG, encoding="utf-8-sig") as f:
        return {r["video_id"]: r for r in csv.DictReader(f)}


def write_rows(rows):
    new = not JUDG.exists()
    with open(JUDG, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["video_id", "verdict", "verdict_ar", "unsure", "batch", "judge", "judged_at"])
        if new:
            w.writeheader()
        w.writerows(rows)


def seed_from_test():
    """The 200 test videos keep Claude's blind verdicts from the test."""
    if JUDG.exists():
        return
    p = ROOT / "outputs" / "coding" / "video_relevance_200_compare.csv"
    inv = {v: k for k, v in LABEL.items()}
    rows = []
    with open(p, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows.append(dict(video_id=r["video_id"], verdict=inv[r["claude"]], verdict_ar=r["claude"], unsure="",
                             batch="test200", judge="claude-opus-5-5", judged_at="2026-12-10"))
    write_rows(rows)


def cmd_next(n=100):
    seed_from_test()
    done = load_judged()
    con = duckdb.connect(str(ROOT / "data" / "syria.duckdb"), read_only=True)
    vids = con.execute(f"""SELECT video_id, title, description, qualifies,
        (comment_count >= 20 AND NOT comments_disabled) AS big FROM videos v WHERE {NET}
        ORDER BY big DESC, period, lang, channel, published_at""").fetchall()
    todo = [v for v in vids if v[0] not in done]
    batch = todo[:n]
    if not batch:
        print("nothing left")
        return
    b = json.loads(BATCHES.read_text(encoding="utf-8")) if BATCHES.exists() else {}
    bid = f"b{len(b) + 1:03d}"
    b[bid] = [v[0] for v in batch]
    BATCHES.write_text(json.dumps(b, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{bid}: {len(batch)} items, {len(todo) - len(batch)} left after this, 20+ comments in batch: {sum(v[4] for v in batch)}")
    for i, (vid, t, d, q, big) in enumerate(batch, 1):
        print(f"{i}|{t[:150]}|{clean(d, 50 if q else 220)}")


def cmd_save(bid, codes):
    b = json.loads(BATCHES.read_text(encoding="utf-8"))
    ids = b[bid]
    if any(r["batch"] == bid for r in load_judged().values()):
        sys.exit(f"{bid} already saved")
    ex = {}
    for tok in codes.split():
        i, c = tok.split(":")
        i = int(i)
        assert 1 <= i <= len(ids) and c.rstrip("?") in LABEL, tok
        ex[i] = c
    now = dt.datetime.now().isoformat(timespec="seconds")
    rows = []
    for i, vid in enumerate(ids, 1):
        c = ex.get(i, "R")
        v = c.rstrip("?")
        rows.append(dict(video_id=vid, verdict=v, verdict_ar=LABEL[v], unsure="yes" if c.endswith("?") else "",
                         batch=bid, judge="claude-opus-5-5", judged_at=now))
    write_rows(rows)
    print(bid, "saved:", {k: sum(r["verdict"] == k for r in rows) for k in LABEL}, "unsure", sum(bool(r["unsure"]) for r in rows))


def cmd_status():
    done = load_judged()
    from collections import Counter
    print(len(done), "judged", Counter(r["verdict"] for r in done.values()))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "next":
        cmd_next(int(a[1]) if len(a) > 1 else 100)
    elif a[0] == "save":
        cmd_save(a[1], a[2] if len(a) > 2 else "")
    else:
        cmd_status()
