"""Main topic of every analysis video (step b1), judged by Claude Opus 5.5 from title + cleaned description,
with the codebook v3 groups (F1-F7, D1-D7, G1-G4). Blind: Ahmad's 100 reference codes are not opened
until all videos are judged.
python scripts/21_video_topics.py next [N]
python scripts/21_video_topics.py save <batch> "1:G1 2:F1 ..."   (every item must have a code)
python scripts/21_video_topics.py status
"""
import sys, json, re
from pathlib import Path
import duckdb, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from relevance import clean

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "analysis"
OUT.mkdir(parents=True, exist_ok=True)
VT = OUT / "video_topics.csv"
BATCH = OUT / "video_topic_batches.json"
CODES = {f"F{i}" for i in range(1, 8)} | {f"D{i}" for i in range(1, 8)} | {f"G{i}" for i in range(1, 5)}

v = pd.read_csv(ROOT / "00_DATA_البيانات" / "videos.csv")
v = v[v["in_analysis"]].sample(frac=1, random_state=20261216)
done = pd.read_csv(VT) if VT.exists() else pd.DataFrame(columns=["video_id", "vtopic"])
batches = json.loads(BATCH.read_text(encoding="utf-8")) if BATCH.exists() else {}
cmd = sys.argv[1]
if cmd == "next":
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 150
    taken = set(done.video_id) | {x for b in batches.values() for x in b}
    todo = v[~v.video_id.isin(taken)].head(n)
    con = duckdb.connect(str(ROOT / "data" / "syria.duckdb"), read_only=True)
    desc = con.sql("select video_id, description from videos").df().set_index("video_id")["description"]
    b = str(len(batches) + 1)
    batches[b] = list(todo.video_id)
    BATCH.write_text(json.dumps(batches), encoding="utf-8")
    print(f"batch {b}: {len(todo)} videos")
    for i, r in enumerate(todo.itertuples(), 1):
        print(f"{i}. {r.title} || {clean(desc.get(r.video_id, ""), 70)}")
elif cmd == "save":
    b, txt = sys.argv[2], sys.argv[3]
    ids = batches[b]
    got = dict(re.findall(r"(\d+):([FDG]\d)", txt))
    bad = [k for k, c in got.items() if c not in CODES]
    miss = [str(i) for i in range(1, len(ids) + 1) if str(i) not in got]
    assert not bad and not miss, f"bad {bad} missing {miss}"
    new = pd.DataFrame({"video_id": ids, "vtopic": [got[str(i)] for i in range(1, len(ids) + 1)]})
    pd.concat([done[~done.video_id.isin(ids)], new]).to_csv(VT, index=False)
    print("saved", len(new), "total", len(done[~done.video_id.isin(ids)]) + len(new))
else:
    print(len(done), "of", len(v), "judged |", done.vtopic.value_counts().to_dict())
