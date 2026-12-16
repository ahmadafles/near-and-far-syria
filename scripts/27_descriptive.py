"""Descriptive layer and exploratory angles 1-6 (after the confirmatory run, 16 Dec 2026).
Exploratory: no verdicts, no "confirmed". Aggregates only, any cell under 10 comments/videos/people is masked.
Weighting as in the hypotheses: video share -> channel mean -> mean over channels with >= 5 videos in the cell.
95% CI: videos resampled within channel (REPS). Same analysis set and filters as 20_hypotheses main.
Outputs: outputs/descriptive/*.csv and a printed summary."""
import json, glob
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def comments_path(root):
    """Comment codes: the full file while it exists, else the text-free archive (after 8 Jan 2027 deletion)."""
    p = root / "00_DATA_البيانات" / "comments.csv"
    return p if p.exists() else root / "archive_codes" / "comments_codes.csv"
OUT = ROOT / "outputs/descriptive"
SEED, REPS, MINV, MINCELL = 20261216, 500, 5, 10
rng = np.random.default_rng(SEED)
TOP = [f"F{i}" for i in range(1, 8)] + [f"D{i}" for i in range(1, 8)] + [f"G{i}" for i in range(1, 5)]
TONES = [f"T{i}" for i in range(1, 10)]

vall = pd.read_csv(ROOT / "00_DATA_البيانات/videos.csv")
v = vall[vall.in_analysis].merge(pd.read_csv(ROOT / "outputs/analysis/video_topics.csv")[["video_id", "vtopic"]], on="video_id")
v["channel"] = v.pair + "_" + v.lang
c = pd.read_csv(comments_path(ROOT),
                usecols=["comment_id", "video_id", "published_damascus", "hours_after_video", "like_count",
                         "author_hash", "in_analysis", "llm_type", "llm_topics", "llm_tone"])
c = c[c.in_analysis].merge(pd.read_csv(ROOT / "data/processed/analysis_flags.csv"), on="comment_id")
c = c[c.in_lang & ~c.dup_drop & c.video_id.isin(v.video_id)]
c = c.merge(v[["video_id", "channel", "pair", "lang", "period", "vtopic", "published_damascus"]].rename(
    columns={"published_damascus": "vpub"}), on="video_id")
tops = c.llm_topics.fillna("").astype(str)
for t in TOP:
    c[t] = tops.str.contains(rf"\b{t}\b")
c["anyF"] = tops.str.contains(r"\bF[1-7]\b")
c["anyD"] = tops.str.contains(r"\bD[1-7]\b")
c["isS"] = c.llm_type.eq("S")
c["isSE"] = c.llm_type.isin(["S", "E"])
for t in TONES:
    c[t] = c.llm_tone.eq(t)
print(f"analysis comments {len(c):,} | videos {c.video_id.nunique():,}")

def weighted(df, cols, den):
    """df: comments of one cell. returns {col: (est, lo, hi)} with channel-mean weighting."""
    d = df[df[den]]
    if d.empty:
        return {}
    g = d.groupby(["channel", "video_id"])[cols].mean()
    chans = [ch for ch, x in g.groupby(level=0) if len(x) >= MINV]
    if not chans:
        return {}
    arrs = {ch: g.loc[ch].to_numpy(dtype=float) for ch in chans}
    est = np.mean([a.mean(0) for a in arrs.values()], axis=0)
    boots = np.array([np.mean([a[rng.integers(0, len(a), len(a))].mean(0) for a in arrs.values()], axis=0) for _ in range(REPS)])
    lo, hi = np.percentile(boots, [2.5, 97.5], axis=0)
    return {col: (est[i], lo[i], hi[i], len(chans), len(d)) for i, col in enumerate(cols)}

def table(groups, cols, den, name):
    rows = []
    for key, df in groups:
        key = key if isinstance(key, tuple) else (key,)
        for col, (e, lo, hi, nch, n) in weighted(df, cols, den).items():
            rows.append(dict(zip(["g1", "g2", "g3"][:len(key)], key), var=col, pct=round(100 * e, 1),
                             lo=round(100 * lo, 1), hi=round(100 * hi, 1), channels=nch, n_comments=n))
    t = pd.DataFrame(rows)
    t = t[t.n_comments >= MINCELL]
    t.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig")
    return t

# ---------- D1 topic map, D2 tone, alert ----------
cells = c.groupby(["lang", "period"])
tm = table(cells, TOP + ["anyF", "anyD"], "isS", "D1_topic_map")
tn = table(cells, TONES, "isSE", "D2_tone")
print("\n[D1] topic map, % of specific comments (channel-weighted):")
print(tm.pivot_table(index="var", columns=["g1", "g2"], values="pct").reindex(TOP + ["anyF", "anyD"]).to_string())
print("\n[D2] tone, % of specific + emotional comments:")
print(tn.pivot_table(index="var", columns=["g1", "g2"], values="pct").to_string())
g4 = tm[tm["var"] == "G4"]
print("\n[alert] G4 'other' share by cell:", g4[["g1", "g2", "pct"]].values.tolist(), "-> alert if > 10%")
print("\ncells: channels counted / comments:", tm.drop_duplicates(["g1", "g2"])[["g1", "g2", "channels", "n_comments"]].values.tolist())

# ---------- D3 agenda: video topics per lang x period ----------
ag = v.groupby(["lang", "period", "vtopic"]).size().unstack(["lang", "period"]).fillna(0).astype(int)
ag.to_csv(OUT / "D3_video_agenda.csv", encoding="utf-8-sig")
print("\n[D3] video topics (counts):\n", ag.to_string())

# ---------- angle 1: coverage collapse ----------
def dam(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None) + timedelta(hours=3)
A = (datetime(2024, 12, 8), datetime(2025, 1, 8)); B = (datetime(2026, 11, 8), datetime(2026, 12, 9))
ch_cfg = json.load(open(ROOT / "config/channels.json", encoding="utf-8"))["pairs"]
pl2ch = {"UU" + x["id"][2:]: f"{p}_{l}" for p, d in ch_cfg.items() for l, x in d.items()}
up = {ch: {"A": set(), "B": set(), "oldest": None} for ch in pl2ch.values()}
for f in glob.glob(str(ROOT / "data/raw/playlistItems*/*.jsonl")):
    for line in open(f, encoding="utf-8"):
        o = json.loads(line); ch = pl2ch.get(o["params"].get("playlistId"))
        if not ch:
            continue
        for it in o["response"].get("items", []):
            d = it.get("contentDetails", {}).get("videoPublishedAt")
            if not d:
                continue
            t = dam(d); r = up[ch]
            r["oldest"] = t if r["oldest"] is None or t < r["oldest"] else r["oldest"]
            for k, (a, b) in (("A", A), ("B", B)):
                if a <= t < b:
                    r[k].add(it["contentDetails"]["videoId"])
vall["channel"] = vall.pair + "_" + vall.lang
rows = []
for ch in sorted(up):
    q = vall[(vall.channel == ch) & vall.qualifies]
    an = v[v.channel == ch]
    fullA = up[ch]["oldest"] is not None and up[ch]["oldest"] <= A[0]
    rows.append(dict(channel=ch, syria_A=(q.period == "A").sum(), syria_B=(q.period == "B").sum(),
                     analysis_A=(an.period == "A").sum(), analysis_B=(an.period == "B").sum(),
                     uploads_A=len(up[ch]["A"]) if fullA else None, uploads_B=len(up[ch]["B"])))
cv = pd.DataFrame(rows)
cv["syria_share_A"] = (100 * cv.syria_A / cv.uploads_A).round(1)
cv["syria_share_B"] = (100 * cv.syria_B / cv.uploads_B).round(1)
cv.to_csv(OUT / "A1_coverage.csv", index=False, encoding="utf-8-sig")
print("\n[A1] coverage (Syria-qualifying videos, analysis videos, all uploads where the playlist reached period A):\n", cv.to_string(index=False))
for l in ("ar", "en"):
    x = cv[cv.channel.str.endswith(l)]
    print(f"  {l}: Syria videos A {x.syria_A.sum()} -> B {x.syria_B.sum()} ({100*(1-x.syria_B.sum()/x.syria_A.sum()):.0f}% drop); analysis {x.analysis_A.sum()} -> {x.analysis_B.sum()}")

# ---------- angle 2: fall week vs anniversary week (Arabic) ----------
vp = pd.to_datetime(c.vpub.str[:19])
c["week"] = np.where((vp >= "2024-12-08") & (vp < "2024-12-15"), "fall_week",
                     np.where((vp >= "2026-12-02") & (vp < "2026-12-09"), "anniv_week", ""))
wk = c[(c.week != "") & c.lang.eq("ar")]
print("\n[A2] Arabic videos per week:", wk.groupby("week").video_id.nunique().to_dict(), "comments:", wk.groupby("week").size().to_dict())
a2t = table(wk.groupby("week"), TOP + ["anyF", "anyD"], "isS", "A2_week_topics")
a2n = table(wk.groupby("week"), TONES, "isSE", "A2_week_tone")
print(pd.concat([a2t, a2n]).pivot_table(index="var", columns="g1", values="pct").to_string())
print("  channels counted:", a2t.drop_duplicates("g1")[["g1", "channels", "n_comments"]].values.tolist())
print("  video topics per week:", wk.drop_duplicates("video_id").groupby(["week", "vtopic"]).size().unstack(0).fillna(0).astype(int).to_dict())

# ---------- angle 3: agenda -> audience (period A) ----------
s = c[c.isS & c.period.eq("A")]
rows = []
for (l, vt), g in s.groupby(["lang", "vtopic"]):
    if g.video_id.nunique() < MINV or len(g) < MINCELL:
        continue
    vm = g.groupby("video_id")[TOP].mean().mean()  # video-equal within topic
    rows.append(dict(lang=l, vtopic=vt, videos=g.video_id.nunique(), comments=len(g),
                     stay_pct=round(100 * vm[vt], 1), **{t: round(100 * vm[t], 1) for t in TOP}))
a3 = pd.DataFrame(rows)
a3.to_csv(OUT / "A3_agenda_flow.csv", index=False, encoding="utf-8-sig")
print("\n[A3] period A: % of specific comments that mention the video's own topic (stay), and top other topics")
for r in a3.itertuples():
    others = sorted(((t, getattr(r, t)) for t in TOP if t != r.vtopic), key=lambda x: -x[1])[:3]
    print(f"  {r.lang} {r.vtopic} videos={r.videos} stay={r.stay_pct}% | then {others}")

# ---------- angle 4: likes vs volume ----------
c["vlikes"] = c.groupby("video_id").like_count.transform("sum")
c["rank_pct"] = c.groupby("video_id").published_damascus.rank(pct=True)
rows = []
for (l, p), g in c[c.isSE].groupby(["lang", "period"]):
    tot_l, tot_n = g.like_count.sum(), len(g)
    for var in TOP + TONES:
        m = g[var]
        if m.sum() < MINCELL:
            continue
        late = g[g.rank_pct > 0.1]
        idx = (g.like_count[m].sum() / tot_l) / (m.sum() / tot_n)
        idx_late = (late.like_count[late[var]].sum() / late.like_count.sum()) / (late[var].sum() / len(late)) if late[var].sum() >= MINCELL else np.nan
        rows.append(dict(lang=l, period=p, var=var, share_comments=round(100 * m.mean(), 1),
                         share_likes=round(100 * g.like_count[m].sum() / tot_l, 1), like_index=round(idx, 2),
                         like_index_excl_first10pct=round(idx_late, 2), n=int(m.sum())))
a4 = pd.DataFrame(rows)
a4.to_csv(OUT / "A4_likes.csv", index=False, encoding="utf-8-sig")
print("\n[A4] like index (share of likes / share of comments, >1 = rewarded), specific+emotional comments:")
print(a4.pivot_table(index="var", columns=["lang", "period"], values="like_index").to_string())
print("  zero-like comments %:", c.groupby(["lang", "period"]).like_count.apply(lambda x: round(100 * (x == 0).mean(), 1)).to_dict())

# ---------- angle 5: returners (Arabic) ----------
ar = c[c.lang.eq("ar")]
per_auth = ar.groupby("author_hash").period.agg(set)
ret = per_auth[per_auth.apply(lambda s: s == {"A", "B"})].index
print(f"\n[A5] Arabic returners: {len(ret):,} people, {ar.author_hash.isin(ret).sum():,} comments")
def person(df, var, den):
    d = df[df[den]]
    return d.groupby(["author_hash", "period"])[var].mean().unstack()
rows = []
for var, den in [("T1", "isSE"), ("T3", "isSE"), ("T4", "isSE"), ("T2", "isSE"), ("anyD", "isS"), ("D4", "isS"), ("D5", "isS"), ("anyF", "isS"), ("G1", "isS")]:
    pp = person(ar[ar.author_hash.isin(ret)], var, den).dropna()
    if len(pp) < MINCELL:
        continue
    diff = pp.B - pp.A
    bs = [diff.to_numpy()[rng.integers(0, len(diff), len(diff))].mean() for _ in range(REPS)]
    # everyone else: channel-weighted A vs B of non-returners
    nr = ar[~ar.author_hash.isin(ret)]
    ea = weighted(nr[nr.period.eq("A")], [var], den).get(var, (np.nan,))[0]
    eb = weighted(nr[nr.period.eq("B")], [var], den).get(var, (np.nan,))[0]
    rows.append(dict(var=var, people=len(pp), returners_A=round(100 * pp.A.mean(), 1), returners_B=round(100 * pp.B.mean(), 1),
                     change=round(100 * diff.mean(), 1), lo=round(100 * np.percentile(bs, 2.5), 1), hi=round(100 * np.percentile(bs, 97.5), 1),
                     others_A=round(100 * ea, 1), others_B=round(100 * eb, 1)))
a5 = pd.DataFrame(rows)
a5.to_csv(OUT / "A5_returners.csv", index=False, encoding="utf-8-sig")
print(a5.to_string(index=False))

# ---------- angle 6: ranking of foreign actors ----------
f = tm[tm["var"].isin([f"F{i}" for i in range(1, 8)])].copy()
f["rank"] = f.groupby(["g1", "g2"]).pct.rank(ascending=False).astype(int)
f.to_csv(OUT / "A6_foreign_ranking.csv", index=False, encoding="utf-8-sig")
print("\n[A6] foreign actors, % of specific comments (rank):")
print(f.assign(cell=lambda x: x.pct.astype(str) + " (" + x["rank"].astype(str) + ")").pivot_table(
    index="var", columns=["g1", "g2"], values="cell", aggfunc="first").to_string())

# ---------- angle 2b: weeks re-weighted by video topic (plan: read only after re-weighting) ----------
VARS = [("T1", "isSE"), ("T2", "isSE"), ("T3", "isSE"), ("T4", "isSE"), ("T8", "isSE"), ("anyF", "isS"), ("anyD", "isS"),
        ("F3", "isS"), ("F7", "isS"), ("D3", "isS"), ("D4", "isS"), ("D5", "isS"), ("G1", "isS")]
def vprops(df, var, den):
    d = df[df[den]]
    return d.groupby("video_id").agg(p=(var, "mean"), vtopic=("vtopic", "first"))
rows = []
fw, aw = wk[wk.week == "fall_week"], wk[wk.week == "anniv_week"]
for var, den in VARS:
    pf, pa = vprops(fw, var, den), vprops(aw, var, den)
    cf, ca = pf.vtopic.value_counts(), pa.vtopic.value_counts()
    keep = [t for t in set(cf.index) | set(ca.index) if cf.get(t, 0) >= MINV and ca.get(t, 0) >= MINV]
    pf["t"] = np.where(pf.vtopic.isin(keep), pf.vtopic, "OTHER"); pa["t"] = np.where(pa.vtopic.isin(keep), pa.vtopic, "OTHER")
    mix = (pf.t.value_counts(normalize=True).add(pa.t.value_counts(normalize=True), fill_value=0) / 2)
    std = lambda x: sum(w * x[x.t == k].p.mean() for k, w in mix.items() if (x.t == k).any()) / sum(w for k, w in mix.items() if (x.t == k).any())
    def boot():
        bf = pf.iloc[rng.integers(0, len(pf), len(pf))]; ba = pa.iloc[rng.integers(0, len(pa), len(pa))]
        return std(ba) - std(bf)
    bs = [boot() for _ in range(REPS)]
    rows.append(dict(var=var, fall_raw=round(100 * pf.p.mean(), 1), anniv_raw=round(100 * pa.p.mean(), 1),
                     fall_std=round(100 * std(pf), 1), anniv_std=round(100 * std(pa), 1),
                     diff_std=round(100 * (std(pa) - std(pf)), 1), lo=round(100 * np.percentile(bs, 2.5), 1),
                     hi=round(100 * np.percentile(bs, 97.5), 1), kept_types="+".join(sorted(keep))))
a2b = pd.DataFrame(rows)
a2b.to_csv(OUT / "A2b_week_reweighted.csv", index=False, encoding="utf-8-sig")
print("\n[A2b] Arabic weeks, video-equal, raw and re-weighted to a common video-topic mix (anniv - fall):")
print(a2b.to_string(index=False))
