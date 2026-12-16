"""Pre-analysis flags (steps b3 and language filter). Output has ids and flags only, no text.
in_lang: comment written in the channel's language (model code L excluded, and Arabic-script
         comments on English channels excluded).
dup_drop: same author, same video, identical text -> keep the earliest only (m4a).
flagged: author with repeated or dense activity (m4b), for the robustness test only.
"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
c = pd.read_csv(ROOT / "00_DATA_البيانات" / "comments.csv",
                usecols=["comment_id", "video_id", "lang", "published_damascus", "author_hash", "in_analysis", "llm_type", "text"])
c = c[c["in_analysis"]].copy()
t = c["text"].fillna("").astype(str)
ar = t.str.count(r"[؀-ۿ]")
lat = t.str.count(r"[A-Za-z]")
arabic_script = ar > lat
c["in_lang"] = (c["llm_type"] != "L") & ~((c["lang"] == "en") & arabic_script)

norm = t.str.strip().str.lower().str.replace(r"\s+", " ", regex=True)
c["_n"] = norm
c["_ts"] = pd.to_datetime(c["published_damascus"])
c = c.sort_values("_ts")
c["dup_drop"] = c.duplicated(["author_hash", "video_id", "_n"], keep="first")

# m4b rule 1: same text (20+ chars) on 3+ videos by one author, and the text is not written by 10+ different people
long_ = c[c["_n"].str.len() >= 20]
writers = long_.groupby("_n")["author_hash"].nunique()
common = set(writers[writers >= 10].index)
vids = long_[~long_["_n"].isin(common)].groupby(["author_hash", "_n"])["video_id"].nunique()
rule1 = set(vids[vids >= 3].index.get_level_values(0))
# m4b rule 2: 5+ comments within 10 minutes
rule2 = set()
for a, g in c.groupby("author_hash"):
    if len(g) < 5:
        continue
    ts = g["_ts"].values
    if ((ts[4:] - ts[:-4]) <= pd.Timedelta(minutes=10).to_timedelta64()).any():
        rule2.add(a)
c["flagged"] = c["author_hash"].isin(rule1 | rule2)

out = ROOT / "data" / "processed" / "analysis_flags.csv"
c[["comment_id", "in_lang", "dup_drop", "flagged"]].to_csv(out, index=False)
print("rows", len(c))
print("not in channel language", (~c.in_lang).sum(), c[~c.in_lang].groupby("lang").size().to_dict())
print("dup_drop", c.dup_drop.sum())
print("flagged accounts rule1", len(rule1), "rule2", len(rule2), "comments", c.flagged.sum())
