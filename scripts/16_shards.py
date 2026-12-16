"""Split the full LLM input into shards so a long run can stop at any point without losing finished work.

13 Dec 2026. Reads data/llm/analysis_all.jsonl and writes:
  data/llm/shards/shard_000.jsonl ... (unique comments, 10,000 per shard, shuffled with a fixed seed so every
                                       shard is a similar mix of channels, languages and lengths)
  data/llm/shards/dupmap.csv          (id, rep_id): every comment id and the id whose result it takes
  data/llm/shards/manifest.json       (counts, seed, shard sizes)
Exact duplicates are comments with the same video title and the same text. The model sees exactly the same
input for them, so one result serves all of them. Texts that repeat under different titles are NOT merged,
because the title is part of what the model reads.
No text goes into dupmap.csv or manifest.json. The shard files hold texts and fall under the deletion rule.
Usage: python -I -X utf8 scripts/16_shards.py [--size 10000] [--seed 20261213]
"""
import argparse, csv, json, random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "llm" / "analysis_all.jsonl"
OUT = ROOT / "data" / "llm" / "shards"

ap = argparse.ArgumentParser()
ap.add_argument("--size", type=int, default=10000)
ap.add_argument("--seed", type=int, default=20261213)
a = ap.parse_args()

reps, rows, dup = {}, [], []
for line in open(SRC, encoding="utf-8"):
    r = json.loads(line)
    key = (r["title"], r["text"].strip())
    if key in reps:
        dup.append((r["id"], reps[key]))
    else:
        reps[key] = r["id"]
        rows.append(r)
        dup.append((r["id"], r["id"]))

random.Random(a.seed).shuffle(rows)
OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob("shard_*.jsonl"):
    old.unlink()
sizes = []
for k in range(0, len(rows), a.size):
    part = rows[k:k + a.size]
    with open(OUT / f"shard_{k // a.size:03d}.jsonl", "w", encoding="utf-8") as f:
        for r in part:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    sizes.append(len(part))
with open(OUT / "dupmap.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["id", "rep_id"])
    w.writerows(dup)
man = {"source": SRC.name, "comments": len(dup), "unique": len(rows), "duplicates": len(dup) - len(rows),
       "seed": a.seed, "shard_size": a.size, "shards": len(sizes), "sizes": sizes}
(OUT / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
print({k: v for k, v in man.items() if k != "sizes"})
