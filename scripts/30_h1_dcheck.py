"""H1 corrected with the same 400-comment validation sample (POST-HOC, added 16 Dec 2026 while writing the methods paper).
Why: the gold test split showed the model over-assigns external actors (any F) in English (specificity 0.77 vs 0.94 in
Arabic), which can inflate H1, and Rogan-Gladen on ~100 comments per language is unstable. The dcheck400 sheet asked
for ALL topics (up to 3), so "any F" truth is available for the same 400 comments at no extra coding.
The sample was stratified by language x model-D, not model-F, so PPV/NPV of any F are estimated with
inverse-probability weights: each comment weighs pop(lang, model-D) / 100.
p_true = p_obs * PPV + (1 - p_obs) * (1 - NPV), direction en - ar, same verdict rule. Single coder (Ahmad), stated as a limit.
Usage: python 30_h1_dcheck.py [--no-unsure] [--blind]"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def comments_path(root):
    """Comment codes: the full file while it exists, else the text-free archive (after 8 Jan 2027 deletion)."""
    p = root / "00_DATA_البيانات" / "comments.csv"
    return p if p.exists() else root / "archive_codes" / "comments_codes.csv"
SEED, REPS, MIN_VIDEOS = 20261216, 2000, 5
NO_UNSURE, BLIND = "--no-unsure" in sys.argv, "--blind" in sys.argv
rng = np.random.default_rng(SEED)

import importlib.util
spec = importlib.util.spec_from_file_location("g7", ROOT / "scripts" / "07_gold_sheet.py")
g7 = importlib.util.module_from_spec(spec); spec.loader.exec_module(g7)
xl = ROOT / "outputs/coding/dcheck400_Ahmad_DONE.xlsx"
if xl.exists():
    s = pd.read_excel(xl, sheet_name="الترميز")
    s.columns = ["n", "title", "text", "t1", "t2", "t3", "unsure", "note"]
    s = s.drop(columns=["title", "text"])
else:  # text-free archive after deletion (already joined with the key)
    s = pd.read_csv(ROOT / "archive_codes/dcheck400_codes.csv", encoding="utf-8-sig").drop(columns=["comment_id", "lang", "pred_D"])
bad = set(pd.concat([s.t1, s.t2, s.t3]).dropna()) - set(g7.TOPICS)
assert not bad, bad
s = s.merge(pd.read_csv(ROOT / "outputs/coding/_key_dcheck400.csv", encoding="utf-8-sig"), on="n")
s["human_F"] = s[["t1", "t2", "t3"]].apply(lambda x: any(isinstance(t, str) and t.startswith("خ") for t in x), axis=1)
_codes = pd.read_csv(comments_path(ROOT), usecols=["comment_id", "video_id", "in_analysis", "llm_type", "llm_topics"])
s = s.merge(_codes[["comment_id", "llm_topics"]], on="comment_id")
s["pred_F"] = s.llm_topics.fillna("").str.contains(r"\bF[1-7]\b")
if NO_UNSURE:
    s = s[s.unsure.isna()]
if BLIND:
    s["human_F"] = rng.permutation(s.human_F.values)
# population sizes of the sampling strata (period A analysis comments typed S, after flags)
_v = pd.read_csv(ROOT / "00_DATA_البيانات/videos.csv")
_ids = set(_v[_v.in_analysis & _v.period.eq("A")].video_id)
_pc = _codes[_codes.in_analysis & _codes.video_id.isin(_ids)].merge(pd.read_csv(ROOT / "data/processed/analysis_flags.csv"), on="comment_id")
_pc = _pc[_pc.in_lang & ~_pc.dup_drop & _pc.llm_type.eq("S")].merge(_v[["video_id", "lang"]], on="video_id")
POP = _pc.assign(pred_D=_pc.llm_topics.fillna("").str.contains(r"\bD[1-7]\b")).groupby(["lang", "pred_D"]).size().to_dict()
print("strata population:", POP)
S = {(l, d): g[["human_F", "pred_F"]].to_numpy() for (l, d), g in s.groupby(["lang", "pred_D"])}

def ppv_npv(S):
    out = {}
    for l in ("ar", "en"):
        num_p = den_p = num_n = den_n = 0.0
        for d in (True, False):
            a = S[(l, d)]
            w = POP[(l, d)] / len(a)
            h, pf = a[:, 0].astype(bool), a[:, 1].astype(bool)
            num_p += w * (h & pf).sum(); den_p += w * pf.sum()
            num_n += w * (~h & ~pf).sum(); den_n += w * (~pf).sum()
        out[l] = (num_p / den_p, num_n / den_n)
    return out

for l, (ppv, npv) in ppv_npv(S).items():
    npf = sum(S[(l, d)][:, 1].astype(bool).sum() for d in (True, False))
    print(f"{l}: weighted PPV(any F)={ppv:.3f} (model-F n={npf})  NPV={npv:.3f} (model-not-F n={200 - npf})")

v = pd.read_csv(ROOT / "00_DATA_البيانات/videos.csv")
v = v[v.in_analysis & v.period.eq("A")][["video_id", "pair", "lang"]]
v = v.merge(pd.read_csv(ROOT / "outputs/analysis/video_topics.csv")[["video_id", "vtopic"]], on="video_id")
c = pd.read_csv(comments_path(ROOT), usecols=["comment_id", "video_id", "in_analysis", "llm_type", "llm_topics"])
c = c[c.in_analysis].merge(pd.read_csv(ROOT / "data/processed/analysis_flags.csv"), on="comment_id")
c = c[c.in_lang & ~c.dup_drop & c.llm_type.eq("S") & c.video_id.isin(v.video_id)]
c["hit"] = c.llm_topics.fillna("").str.contains(r"\bF[1-7]\b")
p = c.groupby("video_id")["hit"].mean().rename("p").to_frame().join(v.set_index("video_id"))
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

n = p.groupby("channel").size()
units = []
for pair in sorted(p.pair.unique()):
    if n.get(f"{pair}_ar", 0) >= MIN_VIDEOS and n.get(f"{pair}_en", 0) >= MIN_VIDEOS:
        a, e = p[p.channel == f"{pair}_ar"], p[p.channel == f"{pair}_en"]
        units.append((pair, a.p.to_numpy(), e.p.to_numpy(), a.vtopic.to_numpy(), e.vtopic.to_numpy()))

fix = lambda x, ppv, npv: x * ppv + (1 - x) * (1 - npv)

def run(reweight, boot):
    SS = {k: (a[rng.integers(0, len(a), len(a))] if boot else a) for k, a in S.items()}
    pn = ppv_npv(SS)
    raw, cor, lv = [], [], []
    for pair, ar, en, ta, te in units:
        ia = rng.integers(0, len(ar), len(ar)) if boot else np.arange(len(ar))
        ie = rng.integers(0, len(en), len(en)) if boot else np.arange(len(en))
        tta, tte, mix = (merged(ta[ia], te[ie]) if reweight else (ta[ia], te[ie], None))
        ca, ce = cell(ar[ia], tta, mix), cell(en[ie], tte, mix)
        raw.append(ce - ca)
        cor.append(fix(ce, *pn["en"]) - fix(ca, *pn["ar"]))
        lv.append((fix(ca, *pn["ar"]), fix(ce, *pn["en"])))
    return np.array(raw), np.array(cor), lv

rows = []
for rw in (False, True):
    raw, cor, lv = run(rw, False)
    bs = np.array([run(rw, True)[1].mean() for _ in range(REPS)])
    lo, hi = np.percentile(bs, [2.5, 97.5])
    k, pos = len(cor), int((cor > 0).sum())
    rule = "holds" if k >= 4 and cor.mean() >= 0.05 and lo > 0 and pos >= np.ceil(2 * k / 3) else (
        "reversed" if k >= 4 and cor.mean() <= -0.05 and hi < 0 and (k - pos) >= np.ceil(2 * k / 3) else "not met")
    rows.append(dict(reweighted=rw, units=k, raw_diff=round(raw.mean(), 4), corrected_diff=round(cor.mean(), 4),
                     ci_lo=round(lo, 4), ci_hi=round(hi, 4), same_dir=f"{pos}/{k}", rule=rule,
                     ar_level=round(np.mean([x[0] for x in lv]), 4), en_level=round(np.mean([x[1] for x in lv]), 4),
                     per_unit="; ".join(f"{u[0]} {d:+.3f}" for u, d in zip(units, cor))))
res = pd.DataFrame(rows)
a, b = res.rule.tolist()
res["verdict"] = ("تأكدت بعد التصحيح" if a == b == "holds" else
                  "الفرق موجود، لكنه يأتي من اختلاف ما تنشره القنوات، لا من الجمهور" if a == "holds" else "لم تتأكد بعد التصحيح")
tag = ("BLIND_" if BLIND else "") + ("no_unsure" if NO_UNSURE else "main")
res.to_csv(ROOT / f"outputs/analysis/h1_dcheck_{tag}.csv", index=False, encoding="utf-8-sig")
print(tag)
print(res.drop(columns=["per_unit"]).to_string(index=False))
for r in res.itertuples():
    print("reweighted" if r.reweighted else "original", r.per_unit)
