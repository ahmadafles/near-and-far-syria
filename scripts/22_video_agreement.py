"""Agreement between Claude's blind video-topic codes and Ahmad's 100 hand codes.
Threshold fixed 16 Dec 2026 before measuring: Cohen's kappa >= 0.60 on the main topic."""
import sys
from pathlib import Path
import pandas as pd
from sklearn.metrics import cohen_kappa_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from export import LABELS

inv = {v: k for k, v in LABELS.items()}
sheet = pd.read_excel(ROOT / "outputs/coding/video_topic_100_Ahmad_DONE.xlsx", sheet_name="الترميز")
sheet.columns = ["n", "title", "desc", "main", "second", "note"]
key = pd.read_csv(ROOT / "outputs/coding/_key_video_topic_100.csv")
claude = pd.read_csv(ROOT / "outputs/analysis/video_topics.csv")
d = sheet[["n", "main", "second"]].merge(key, on="n").merge(claude, on="video_id", how="left")
d["a"] = d["main"].map(lambda x: inv.get(str(x).strip()))
d["a2"] = d["second"].map(lambda x: inv.get(str(x).strip()) if pd.notna(x) else None)
assert d.a.notna().all(), d[d.a.isna()]
assert d.vtopic.notna().all(), "missing Claude codes"

def block(x, name):
    k = cohen_kappa_score(x.a, x.vtopic)
    exact = (x.a == x.vtopic).mean()
    lenient = ((x.a == x.vtopic) | (x.a2 == x.vtopic)).mean()
    fam = cohen_kappa_score(x.a.str[0], x.vtopic.str[0])
    print(f"{name:10s} n={len(x):3d} kappa={k:.3f} exact={exact:.0%} main_or_second={lenient:.0%} family_kappa={fam:.3f}")
    return k

k = block(d, "ALL")
for lang, g in d.groupby("lang"):
    block(g, lang)
for p, g in d.groupby("period"):
    block(g, f"period {p}")
print("\nverdict:", "PASS (>= 0.60)" if k >= 0.60 else "FAIL (< 0.60)")
print("\nrows = Ahmad, cols = Claude")
ct = pd.crosstab(d.a, d.vtopic)
print(ct.to_string())
dis = d[d.a != d.vtopic].groupby(["a", "vtopic"]).size().sort_values(ascending=False)
print("\nmost frequent disagreements (Ahmad -> Claude):")
print(dis.head(12).to_string())
out = ROOT / "outputs/analysis/video_topic_agreement.csv"
d[["n", "video_id", "lang", "period", "a", "a2", "vtopic"]].to_csv(out, index=False, encoding="utf-8-sig")
