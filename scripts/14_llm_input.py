"""Build the input files for the LLM classifier (12 Dec 2026).
Usage: python -I -X utf8 scripts/14_llm_input.py [--all]
Writes data/llm/ (ignored by git, it holds comment text, delete before 8 Jan 2027):
  gold_dev.jsonl     150 gold comments of the dev split (accuracy while tuning)
  gold_test.jsonl    250 gold comments of the test split (closed, run once on the winner only)
  speed_sample.jsonl 2,000 random comments of the analysis set, not in the gold sample (speed only, no labels)
  analysis_all.jsonl with --all: every comment of the analysis set
Each line: {"id", "lang", "title", "text"}. lang is the channel language, not detected yet."""
import json, pathlib, sys
import duckdb, pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "llm"
OUT.mkdir(parents=True, exist_ok=True)
con = duckdb.connect(str(ROOT / "data" / "syria.duckdb"), read_only=True)
j = pd.read_csv(ROOT / "outputs/relevance/judgments.csv", encoding="utf-8-sig")
j = j.drop_duplicates("video_id", keep="last")
con.register("j", j[["video_id", "verdict"]])

# analysis set, same rule as export.py: verdict R, not live, >= 20 comments within the first 48 hours
an = con.execute("""
  WITH c AS (SELECT c.comment_id, c.video_id, c.text, v.lang, v.title,
               epoch(c.published_at - v.published_at) / 3600.0 AS h
             FROM comments c JOIN videos v USING (video_id) JOIN j USING (video_id)
             WHERE j.verdict = 'R' AND NOT v.has_live_details),
       c48 AS (SELECT * FROM c WHERE h BETWEEN 0 AND 48),
       ok AS (SELECT video_id FROM c48 GROUP BY 1 HAVING count(*) >= 20)
  SELECT comment_id AS id, lang, title, text FROM c48 WHERE video_id IN (SELECT video_id FROM ok)""").df()
print("analysis set comments:", len(an))

def dump(df, name):
    with open(OUT / name, "w", encoding="utf-8") as f:
        for r in df[["id", "lang", "title", "text"]].itertuples(index=False):
            f.write(json.dumps(r._asdict(), ensure_ascii=False) + "\n")
    print(f"  {name}: {len(df)} lines")

gold = pd.read_csv(ROOT / "outputs/coding/gold400_final.csv", encoding="utf-8-sig")
split = pd.read_csv(ROOT / "outputs/coding/gold400_split.csv", encoding="utf-8-sig")
gold = gold.merge(split, on="n")
ids = tuple(gold["comment_id"])
g = con.execute(f"""SELECT c.comment_id AS id, v.lang, v.title, c.text FROM comments c JOIN videos v USING (video_id)
                    WHERE c.comment_id IN {ids}""").df()
assert len(g) == 400, len(g)
g = g.merge(gold[["comment_id", "split", "n"]], left_on="id", right_on="comment_id").sort_values("n")
dump(g[g.split == "dev"], "gold_dev.jsonl")
dump(g[g.split == "test"], "gold_test.jsonl")
dump(an[~an.id.isin(ids)].sample(2000, random_state=20261212), "speed_sample.jsonl")
if "--all" in sys.argv:
    dump(an, "analysis_all.jsonl")
