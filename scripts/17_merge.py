"""Join the results of all shard runs into one table of codes and check that nothing is missing.

13 Dec 2026. Reads every shard_*.jsonl under the given result folders (one folder per Kaggle or Colab run,
in any order; a later folder wins if the same id appears twice), then:
  - checks that every unique comment has exactly one result and lists what is missing or failed to parse,
  - writes data/llm/shards/retry.jsonl with the missing and failed comments (texts, for one more run),
  - expands the results to every comment id through dupmap.csv,
  - writes data/llm/codes_all.csv: id, rep_id, type, topics, tone, ok (codes only, no text).
Usage: python -I -X utf8 scripts/17_merge.py <result_dir> [<result_dir> ...]
"""
import csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SH = ROOT / "data" / "llm" / "shards"

res, seen_twice = {}, 0
for d in sys.argv[1:]:
    # gold_*.jsonl too: the 400 gold comments are part of the analysis set and were classified there
    # (same model, prompt and settings), so the shard pass skipped them
    for p in sorted(Path(d).glob("**/gold_*.jsonl")) + sorted(Path(d).glob("**/shard_*.jsonl")):
        for line in open(p, encoding="utf-8"):
            if not line.strip():
                continue
            r = json.loads(line)
            if r["id"] in res:
                seen_twice += 1
                if res[r["id"]].get("ok") and not r.get("ok"):
                    continue  # never replace a good result with a failed one
            res[r["id"]] = r

need, retry = 0, []
for p in sorted(SH.glob("shard_*.jsonl")):
    for line in open(p, encoding="utf-8"):
        r = json.loads(line)
        need += 1
        if r["id"] not in res or not res[r["id"]].get("ok"):
            retry.append(r)
with open(SH / "retry.jsonl", "w", encoding="utf-8") as f:
    for r in retry:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

missing = sum(1 for r in retry if r["id"] not in res)
print(f"unique comments {need}, results {len(res)}, missing {missing}, failed parse {len(retry) - missing}, "
      f"ids seen in more than one run {seen_twice}")
print(f"retry file: {SH / 'retry.jsonl'} ({len(retry)} comments)")

n = 0
with open(SH / "dupmap.csv", encoding="utf-8") as f, \
        open(ROOT / "data" / "llm" / "codes_all.csv", "w", newline="", encoding="utf-8") as g:
    w = csv.writer(g)
    w.writerow(["id", "rep_id", "type", "topics", "tone", "ok"])
    for row in csv.DictReader(f):
        r = res.get(row["rep_id"], {})
        w.writerow([row["id"], row["rep_id"], r.get("type"), "|".join(r.get("topics") or []), r.get("tone"),
                    bool(r.get("ok"))])
        n += 1
print(f"codes_all.csv: {n} comment ids")

# refresh the readable data folder (00_DATA_البيانات) so the new codes show there too
sys.path.insert(0, str(ROOT / "scripts"))
import export
export.export()
