"""H2 corrected for classification error (Rogan-Gladen), per language.
Truth = adjudicated human gold code (any D among the human topics). Classifier = the full-run codes
in comments.csv (the codes the analysis used), restricted to comments the model typed S, since the
H2 measure is "any D among model-S comments". Sensitivity and specificity per language from the held-out
gold TEST split (250), sensitivity check with all 400. Corrected p = (p_obs + spec - 1) / (sens + spec - 1),
linear, so it is applied to the channel cell values (plain and topic-reweighted) used by 20_hypotheses.
Uncertainty: joint bootstrap of videos within cells and gold comments within language (REPS).
Type misclassification (S vs E/U) is not corrected here, stated as a limit.
Usage: python 24_h2_correction.py [--blind] [--all400]"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def comments_path(root):
    """Comment codes: the full file while it exists, else the text-free archive (after 8 Jan 2027 deletion)."""
    p = root / "00_DATA_البيانات" / "comments.csv"
    return p if p.exists() else root / "archive_codes" / "comments_codes.csv"
SEED, REPS, MIN_VIDEOS = 20261216, 2000, 5
BLIND, ALL400 = "--blind" in sys.argv, "--all400" in sys.argv
rng = np.random.default_rng(SEED)

# ---------- gold: sens/spec per language ----------
g = pd.read_csv(ROOT / "outputs/coding/gold400_final.csv", encoding="utf-8-sig").merge(
    pd.read_csv(ROOT / "outputs/coding/gold400_split.csv"), on="n")
if not ALL400:
    g = g[g.split == "test"]
c_all = pd.read_csv(comments_path(ROOT),
                    usecols=["comment_id", "video_id", "in_analysis", "llm_type", "llm_topics"])
gd = g.merge(c_all[["comment_id", "llm_type", "llm_topics"]], on="comment_id")
gd = gd[gd.llm_type.eq("S")]
gd["truth"] = gd[["topic1", "topic2", "topic3"]].apply(lambda x: any(isinstance(t, str) and t.startswith("د") for t in x), axis=1).to_numpy()
gd["pred"] = gd.llm_topics.fillna("").str.contains(r"\bD[1-7]\b").to_numpy()
GOLD = {l: x[["truth", "pred"]].to_numpy() for l, x in gd.groupby("lang")}

def sens_spec(a):
    t, p = a[:, 0], a[:, 1]
    return p[t].mean(), (~p[~t]).mean()

for l, a in GOLD.items():
    se, sp = sens_spec(a)
    print(f"gold {l}: n(model S)={len(a)} positives={a[:,0].sum()} sens={se:.3f} spec={sp:.3f}")

# ---------- analysis data, same filters as 20_hypotheses main ----------
v = pd.read_csv(ROOT / "00_DATA_البيانات/videos.csv")
v = v[v.in_analysis & v.period.eq("A")][["video_id", "pair", "lang"]]
v = v.merge(pd.read_csv(ROOT / "outputs/analysis/video_topics.csv")[["video_id", "vtopic"]], on="video_id")
c = c_all[c_all.in_analysis].merge(pd.read_csv(ROOT / "data/processed/analysis_flags.csv"), on="comment_id")
c = c[c.in_lang & ~c.dup_drop & c.llm_type.eq("S") & c.video_id.isin(v.video_id)]
c["hit"] = c.llm_topics.fillna("").str.contains(r"\bD[1-7]\b")
p = c.groupby("video_id")["hit"].mean().rename("p").to_frame().join(v.set_index("video_id"))
if BLIND:
    p["lang"] = p.groupby("pair")["lang"].transform(lambda s: rng.permutation(s.values))
p["channel"] = p.pair + "_" + p.lang

def merged(ta, tb):
    ca, cb = pd.Series(ta).value_counts(), pd.Series(tb).value_counts()
    keep = [t for t in set(ca.index) | set(cb.index) if ca.get(t, 0) >= MIN_VIDEOS and cb.get(t, 0) >= MIN_VIDEOS]
    fa, fb = np.where(np.isin(ta, keep), ta, "OTHER"), np.where(np.isin(tb, keep), tb, "OTHER")
    mix = pd.Series(fa).value_counts(normalize=True).add(pd.Series(fb).value_counts(normalize=True), fill_value=0) / 2
    return fa, fb, mix.to_dict()

def cell(x, t, mix):
    if mix is None:
        return x.mean()
    num = sum(w * x[t == k].mean() for k, w in mix.items() if (t == k).any())
    return num / sum(w for k, w in mix.items() if (t == k).any())

units = []
n = p.groupby("channel").size()
for pair in sorted(p.pair.unique()):
    if n.get(f"{pair}_ar", 0) >= MIN_VIDEOS and n.get(f"{pair}_en", 0) >= MIN_VIDEOS:
        a, e = p[p.channel == f"{pair}_ar"], p[p.channel == f"{pair}_en"]
        units.append((pair, a.p.to_numpy(), e.p.to_numpy(), a.vtopic.to_numpy(), e.vtopic.to_numpy()))

def corr(x, se, sp):
    return (x + sp - 1) / (se + sp - 1)

def run(reweight, boot):
    gs = {l: (a[rng.integers(0, len(a), len(a))] if boot else a) for l, a in GOLD.items()}
    ss = {l: sens_spec(a) for l, a in gs.items()}
    raw, cor = [], []
    for pair, ar, en, ta, te in units:
        ia = rng.integers(0, len(ar), len(ar)) if boot else np.arange(len(ar))
        ie = rng.integers(0, len(en), len(en)) if boot else np.arange(len(en))
        xa, xe, tta, tte = ar[ia], en[ie], ta[ia], te[ie]
        mix = None
        if reweight:
            tta, tte, mix = merged(tta, tte)
        ca, ce = cell(xa, tta, mix), cell(xe, tte, mix)
        raw.append(ca - ce)
        cor.append(corr(ca, *ss["ar"]) - corr(ce, *ss["en"]))
    return np.array(raw), np.array(cor)

rows = []
for rw in (False, True):
    raw, cor = run(rw, False)
    bs = np.array([run(rw, True)[1].mean() for _ in range(REPS)])
    lo, hi = np.percentile(bs, [2.5, 97.5])
    k, pos = len(cor), (cor > 0).sum()
    rule = "holds" if k >= 4 and cor.mean() >= 0.05 and lo > 0 and pos >= np.ceil(2 * k / 3) else "not met"
    rows.append(dict(reweighted=rw, units=k, raw_diff=round(raw.mean(), 4), corrected_diff=round(cor.mean(), 4),
                     ci_lo=round(lo, 4), ci_hi=round(hi, 4), same_dir=f"{pos}/{k}", rule=rule,
                     per_unit="; ".join(f"{u[0]} {d:+.3f}" for u, d in zip(units, cor))))
res = pd.DataFrame(rows)
verdict = "تأكدت بعد التصحيح" if (res.rule == "holds").all() else (
    "الفرق موجود، لكنه يأتي من اختلاف ما تنشره القنوات، لا من الجمهور" if res.rule.iloc[0] == "holds" else "لم تتأكد بعد التصحيح")
res["verdict"] = verdict
tag = ("BLIND_" if BLIND else "") + ("all400" if ALL400 else "test250")
out = ROOT / f"outputs/analysis/h2_corrected_{tag}.csv"
res.to_csv(out, index=False, encoding="utf-8-sig")
print(tag)
print(res.drop(columns=["per_unit"]).to_string(index=False))
for r in res.itertuples():
    print("reweighted" if r.reweighted else "original", r.per_unit)
