"""Confirmatory analysis of the four pre-registered hypotheses (H1/H2 one family, H3a, H3b).

Rules (NOTES.md, fixed 9-11 Dec 2026):
- two-level weighting: video props -> channel mean -> mean over qualifying units
- a channel needs >= 5 analysis videos in the period, else its pair/unit drops out
- verdict needs: diff >= 5 points in the expected direction, 95% CI (stratified cluster
  bootstrap, videos within channel-period cell, >= 1000 reps) excluding 0, and the same
  direction in >= 2/3 of qualifying units (>= 4 units)
- "confirmed" only if the rule holds both in the original and the video-topic re-weighted run
- H1/H2: period A, units = institutions (en vs ar). H3a/H3b: Arabic, units = channels (A vs B)
Measures (codebook v3): topics are mentions among type S, tone among S + E.
H1 = any F (group A, F1-F7), H2 = any D, H3b = D4 or D5, H3a = tone T1.

Usage: python 20_hypotheses.py [--blind] [--variant NAME]
--blind shuffles language and period labels between videos so the code can be tested
without seeing any real result. Variants are robustness checks.
"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def comments_path(root):
    """Comment codes: the full file while it exists, else the text-free archive (after 8 Jan 2027 deletion)."""
    p = root / "00_DATA_البيانات" / "comments.csv"
    return p if p.exists() else root / "archive_codes" / "comments_codes.csv"
SEED = 20261216
REPS = 2000
MIN_VIDEOS = 5
VARIANTS = ["main", "first_topic", "no_shorts", "no_flagged", "cap2", "h3a_S_only", "min50"]

ap = argparse.ArgumentParser()
ap.add_argument("--blind", action="store_true")
ap.add_argument("--inject", type=float, default=0.0, help="blind test only: add this to the expected-higher cell")
ap.add_argument("--variant", default="main", choices=VARIANTS)
args = ap.parse_args()
rng = np.random.default_rng(SEED)
assert not args.inject or args.blind, "--inject only with --blind"

# ---------- load ----------
v = pd.read_csv(ROOT / "00_DATA_البيانات" / "videos.csv")
v = v[v["in_analysis"]][["video_id", "pair", "lang", "period", "duration_s", "n_48h"]].copy()
c = pd.read_csv(comments_path(ROOT),
                usecols=["comment_id", "video_id", "author_hash", "published_damascus", "in_analysis",
                         "llm_type", "llm_topics", "llm_tone"])
c = c[c["in_analysis"]].merge(pd.read_csv(ROOT / "data" / "processed" / "analysis_flags.csv"), on="comment_id")
c = c[c["in_lang"] & ~c["dup_drop"]]

vt_path = ROOT / "outputs" / "analysis" / "video_topics.csv"
if vt_path.exists():
    v = v.merge(pd.read_csv(vt_path)[["video_id", "vtopic"]], on="video_id", how="left")
    v["vtopic"] = v["vtopic"].fillna("NA")
    VT_NOTE = "video topics from video_topics.csv"
else:
    v["vtopic"] = rng.choice(list("ABCDEFG"), len(v))
    VT_NOTE = "PLACEHOLDER random video topics (video coding not done yet), re-weighted run is NOT valid"

# ---------- variants ----------
if args.variant == "no_shorts":
    v = v[v["duration_s"] > 60]
if args.variant == "min50":
    v = v[v["n_48h"] >= 50]
if args.variant == "no_flagged":
    c = c[~c["flagged"]]
if args.variant == "cap2":
    c = c.sort_values("published_damascus").groupby(["video_id", "author_hash"]).head(2)

# ---------- blinding ----------
if args.blind:
    v["period"] = v.groupby(["pair", "lang"])["period"].transform(lambda s: rng.permutation(s.values))
    v["lang"] = v.groupby(["pair", "period"])["lang"].transform(lambda s: rng.permutation(s.values))
v["channel"] = v["pair"] + "_" + v["lang"]

# ---------- comment measures ----------
top = c["llm_topics"].fillna("").astype(str)
if args.variant == "first_topic":
    top = top.str.split("|").str[0]
isS = c["llm_type"].eq("S")
tone_den = isS if args.variant == "h3a_S_only" else c["llm_type"].isin(["S", "E"])
M = {
    "H1": (top.str.contains(r"\bF[1-7]\b"), isS),
    "H2": (top.str.contains(r"\bD[1-7]\b"), isS),
    "H3b": (top.str.contains(r"\bD[45]\b"), isS),
    "H3a": (c["llm_tone"].eq("T1"), tone_den),
}
c = c[c["video_id"].isin(v["video_id"])]
vid = v.set_index("video_id")


def video_props(h):
    hit, den = M[h]
    d = pd.DataFrame({"video_id": c["video_id"], "hit": hit & den, "den": den})
    g = d.groupby("video_id")[["hit", "den"]].sum()
    g = g[g["den"] > 0]
    p = (g["hit"] / g["den"]).rename("p").to_frame().join(vid[["channel", "pair", "lang", "period", "vtopic"]])
    return p


def cell_value(p, idx, vt, std_mix):
    """channel-period cell value. std_mix=None -> plain mean of videos, else topic-standardised."""
    if std_mix is None:
        return p[idx].mean()
    out, wsum = 0.0, 0.0
    for t, w in std_mix.items():
        m = vt[idx] == t
        if m.any():
            out += w * p[idx][m].mean()
            wsum += w
    return out / wsum


def merged_types(vt_a, vt_b):
    ca, cb = pd.Series(vt_a).value_counts(), pd.Series(vt_b).value_counts()
    keep = [t for t in set(ca.index) | set(cb.index) if ca.get(t, 0) >= MIN_VIDEOS and cb.get(t, 0) >= MIN_VIDEOS]
    fa = np.where(np.isin(vt_a, keep), vt_a, "OTHER")
    fb = np.where(np.isin(vt_b, keep), vt_b, "OTHER")
    mix = (pd.Series(fa).value_counts(normalize=True).add(pd.Series(fb).value_counts(normalize=True), fill_value=0) / 2)
    return fa, fb, mix.to_dict()


def units_for(h, p):
    """list of (unit name, cell X, cell Y) where diff = X - Y in the expected direction."""
    n = v.groupby(["channel", "period"]).size()
    ok = lambda ch, per: n.get((ch, per), 0) >= MIN_VIDEOS
    units = []
    if h in ("H1", "H2"):
        for pair in sorted(v["pair"].unique()):
            en, ar = f"{pair}_en", f"{pair}_ar"
            if ok(en, "A") and ok(ar, "A"):
                units.append((pair, (en, "A"), (ar, "A")) if h == "H1" else (pair, (ar, "A"), (en, "A")))
    else:
        for pair in sorted(v["pair"].unique()):
            ar = f"{pair}_ar"
            if ok(ar, "A") and ok(ar, "B"):
                units.append((ar, (ar, "A"), (ar, "B")) if h == "H3a" else (ar, (ar, "B"), (ar, "A")))
    return units


def analyse(h, reweight):
    p = video_props(h)
    units = units_for(h, p)
    prep = []
    for name, X, Y in units:
        px = p[(p.channel == X[0]) & (p.period == X[1])]
        py = p[(p.channel == Y[0]) & (p.period == Y[1])]
        ax, ay = px["p"].to_numpy(), py["p"].to_numpy()
        if args.blind and args.inject:
            ax = ax + args.inject
        tx, ty = px["vtopic"].to_numpy(), py["vtopic"].to_numpy()
        mix = None
        if reweight:
            tx, ty, mix = merged_types(tx, ty)
        prep.append((name, ax, ay, tx, ty, mix))

    def stat(sample):
        diffs = []
        for name, ax, ay, tx, ty, mix in prep:
            ix = sample(len(ax)) if sample else np.arange(len(ax))
            iy = sample(len(ay)) if sample else np.arange(len(ay))
            diffs.append(cell_value(ax[ix], slice(None), tx[ix], mix) - cell_value(ay[iy], slice(None), ty[iy], mix)
                         if mix else ax[ix].mean() - ay[iy].mean())
        return np.array(diffs)

    per_unit = stat(None)
    est = per_unit.mean()
    boot = np.array([stat(lambda k: rng.integers(0, k, k)).mean() for _ in range(REPS)])
    lo, hi = np.percentile(boot, [2.5, 97.5])
    k = len(per_unit)
    pos, neg = (per_unit > 0).sum(), (per_unit < 0).sum()
    need = int(np.ceil(2 * k / 3))
    ok_n = k >= 4
    if ok_n and est >= 0.05 and lo > 0 and pos >= need:
        verdict = "holds"
    elif ok_n and est <= -0.05 and hi < 0 and neg >= need:
        verdict = "reversed"
    else:
        verdict = "not met"
    return dict(hyp=h, reweighted=reweight, units=k, diff=round(est, 4), ci_lo=round(lo, 4), ci_hi=round(hi, 4),
                same_dir=f"{pos}/{k}", needed=need,
                per_unit="; ".join(f"{u[0]} {d:+.3f}" for u, d in zip(units, per_unit)), rule=verdict)


rows = [analyse(h, rw) for h in ["H1", "H2", "H3a", "H3b"] for rw in (False, True)]
res = pd.DataFrame(rows)


def final(h):
    a = res[(res.hyp == h) & ~res.reweighted].rule.iloc[0]
    b = res[(res.hyp == h) & res.reweighted].rule.iloc[0]
    if a == "holds" and b == "holds":
        return "تأكدت"
    if a == "reversed" and b == "reversed":
        return "معكوسة"
    if a in ("holds", "reversed"):
        return "الفرق موجود، لكنه يأتي من اختلاف ما تنشره القنوات، لا من الجمهور"
    return "لم تتأكد"


res["verdict"] = res["hyp"].map(final)


# ---------- matched pairs (m2): supporting witness for H1/H2, never changes the verdict ----------
def matched(h):
    P = pd.read_csv(ROOT / "outputs" / "analysis" / "matched_pairs.csv")
    pv = video_props(h)["p"]
    P = P[P.ar_id.isin(pv.index) & P.en_id.isin(pv.index)].copy()
    sign = 1 if h == "H1" else -1  # H1 expects en > ar, H2 expects ar > en
    P["d"] = sign * (P.en_id.map(pv).to_numpy() - P.ar_id.map(pv).to_numpy())
    if args.blind:  # language labels are hidden: random sign per pair
        P["d"] = P["d"] * rng.choice([-1, 1], len(P)) + args.inject
    groups = [g["d"].to_numpy() for _, g in P.groupby("pair")]
    est = np.mean([g.mean() for g in groups])
    boot = [np.mean([g[rng.integers(0, len(g), len(g))].mean() for g in groups]) for _ in range(REPS)]
    lo, hi = np.percentile(boot, [2.5, 97.5])
    inst = P.groupby("pair")["d"].mean()
    return dict(hyp=h, pairs=len(P), institutions=len(groups), diff=round(est, 4), ci_lo=round(lo, 4),
                ci_hi=round(hi, 4), same_dir=f"{(inst > 0).sum()}/{len(inst)}",
                per_institution="; ".join(f"{k} {x:+.3f} (n={n})" for (k, x), n in zip(inst.items(), P.groupby("pair").size())),
                supports="yes" if est >= 0.05 and lo > 0 else ("opposite" if est <= -0.05 and hi < 0 else "no"))

mres = pd.DataFrame([matched(h) for h in ("H1", "H2")])
tag = ("BLIND_" if args.blind else "") + (f"inject{args.inject}_" if args.inject else "") + args.variant
out = ROOT / "outputs" / "analysis" / f"hypotheses_{tag}.csv"
out.parent.mkdir(parents=True, exist_ok=True)
res.to_csv(out, index=False, encoding="utf-8-sig")
print(f"{tag} | comments {len(c):,} | videos {len(v):,} | reps {REPS} | {VT_NOTE}")
print(res.drop(columns=["per_unit"]).to_string(index=False))
mres.to_csv(out.with_name(out.stem + "_matched.csv"), index=False, encoding="utf-8-sig")
print("\nmatched pairs (supporting witness only):")
print(mres.drop(columns=["per_institution"]).to_string(index=False))
print("written", out)
