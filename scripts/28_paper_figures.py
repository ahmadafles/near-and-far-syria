"""Static figures for the methods paper (paper/fig/*.png). Aggregates only."""
from pathlib import Path
import pandas as pd, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "paper/fig"; F.mkdir(parents=True, exist_ok=True)
AR, EN, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True})
NAMES = {"AJ": "Al Jazeera", "ARB": "Al Arabiya", "BBC": "BBC", "DW": "DW", "EN": "Euronews", "F24": "France 24", "TRT": "TRT"}
def chname(c):
    p, l = c.split("_"); return f"{NAMES[p]} {'Arabic' if l == 'ar' else 'English'}"
def save(fig, name):
    fig.savefig(F / name, dpi=220, bbox_inches="tight"); plt.close(fig)

# Fig 2: share of all uploads about Syria, period A -> B (7 channels with complete upload lists)
cv = pd.read_csv(ROOT / "outputs/descriptive/A1_coverage.csv").dropna(subset=["uploads_A"]).sort_values("syria_share_A")
fig, ax = plt.subplots(figsize=(6.4, 3.0))
for i, r in enumerate(cv.itertuples()):
    col = AR if r.channel.endswith("_ar") else EN
    ax.plot([r.syria_share_B, r.syria_share_A], [i, i], color=GRID, lw=3, solid_capstyle="round", zorder=1)
    ax.scatter(r.syria_share_A, i, s=46, color=col, zorder=3, edgecolor="white", linewidth=1.5)
    ax.scatter(r.syria_share_B, i, s=46, facecolor="white", edgecolor=col, linewidth=1.8, zorder=3)
    ax.text(r.syria_share_A + 1.5, i, f"{r.syria_share_A:.1f}%", va="center", fontsize=8, color=INK)
    ax.text(max(r.syria_share_B - 1.5, -0.5), i, f"{r.syria_share_B:.1f}%", va="center", ha="right", fontsize=8, color=MUTED)
ax.set_yticks(range(len(cv)), [chname(c) for c in cv.channel])
ax.set_xlim(-9, 70); ax.set_xlabel("Syria-related videos as % of all uploads in the month")
ax.grid(axis="y", visible=False)
ax.scatter([], [], s=40, color=MUTED, label="Fall month, Dec 2024 to Jan 2025 (filled)")
ax.scatter([], [], s=40, facecolor="white", edgecolor=MUTED, label="Anniversary month, Nov to Dec 2026 (hollow)")
ax.legend(loc="lower right", frameon=False, fontsize=8)
save(fig, "fig4_coverage.png")

# Fig 2: confirmatory estimates with 95% CI, plus matched pairs and every correction variant
h = pd.read_csv(ROOT / "outputs/analysis/hypotheses_main.csv")
hm = pd.read_csv(ROOT / "outputs/analysis/hypotheses_main_matched.csv")
rows = []
lab = {"H1": "H1  English > Arabic: external actors", "H2": "H2  Arabic > English: domestic affairs",
       "H3a": "H3a  Arabic, joy: fall > anniversary", "H3b": "H3b  Arabic, security/economy: anniv. > fall"}
for hy in ["H1", "H2", "H3a", "H3b"]:
    for rw in (False, True):
        x = h[(h.hyp == hy) & (h.reweighted == rw)].iloc[0]
        rows.append((lab[hy], "re-weighted" if rw else "original", x["diff"], x.ci_lo, x.ci_hi))
    if hy in ("H1", "H2"):
        x = hm[hm.hyp == hy].iloc[0]
        rows.append((lab[hy], "matched pairs (308)", x["diff"], x.ci_lo, x.ci_hi))
        t1, t2 = ("after the planned one", "planned") if hy == "H2" else ("post hoc", "post hoc")
        x = pd.read_csv(ROOT / f"outputs/analysis/{hy.lower()}_dcheck_main.csv").query("reweighted == False").iloc[0]
        rows.append((lab[hy], f"corrected, validation sample ({t1})", x.corrected_diff, x.ci_lo, x.ci_hi))
        x = pd.read_csv(ROOT / f"outputs/analysis/{hy.lower()}_corrected_test250.csv").query("reweighted == False").iloc[0]
        rows.append((lab[hy], f"corrected, Rogan-Gladen gold test ({t2})", x.corrected_diff, x.ci_lo, x.ci_hi))
fig, ax = plt.subplots(figsize=(6.8, 5.0))
y = 0; ticks = []; prev = None
for lbl, kind, est, lo, hi in rows:
    if prev is not None and lbl != prev:
        y += 0.7
    col = INK if kind == "original" else (MUTED if kind in ("re-weighted", "matched pairs (308)") else AR)
    hollow = "Rogan" in kind
    ax.plot([100 * lo, 100 * hi], [y, y], color=col, lw=2, solid_capstyle="round", alpha=0.55 if hollow else 1)
    ax.scatter(100 * est, y, s=38, zorder=3, linewidth=1.4, marker="D" if "corrected" in kind else ("s" if "matched" in kind else "o"),
               facecolor="white" if hollow else col, edgecolor=col if hollow else "white")
    ticks.append((y, lbl if lbl != prev else "", kind)); prev = lbl; y += 1
ax.axvline(0, color=MUTED, lw=1); ax.axvline(5, color=MUTED, lw=1, ls=(0, (3, 3)))
ax.text(5.4, -0.75, "pre-registered minimum (5 pts)", fontsize=7.5, color=MUTED, va="bottom")
ax.set_yticks([t[0] for t in ticks], [f"{t[1]}\n{t[2]}" if t[1] else t[2] for t in ticks], fontsize=8)
ax.invert_yaxis(); ax.set_xlabel("Difference in the expected direction (percentage points), 95% CI")
ax.grid(axis="y", visible=False)
save(fig, "fig2_hypotheses.png")

# Fig 3: per-institution differences H1, H2 (original)
fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.6), sharey=True)
for ax, hy, ttl in zip(axes, ["H1", "H2"], ["H1: external actors (English - Arabic)", "H2: domestic affairs (Arabic - English)"]):
    pu = h[(h.hyp == hy) & ~h.reweighted].per_unit.iloc[0]
    items = sorted([(NAMES[s.split()[0]], 100 * float(s.split()[1])) for s in pu.split("; ")], key=lambda t: t[1])
    ax.barh([n for n, _ in items], [v for _, v in items], color="#6b6b6b", height=0.55)
    for n, v in items:
        ax.text(v + 0.4, n, f"{v:.1f}", va="center", fontsize=8.5, color=INK)
    ax.axvline(0, color=MUTED, lw=1); ax.set_title(ttl, fontsize=9, color=INK, loc="left"); ax.set_xlabel("percentage points"); ax.tick_params(labelsize=8.5)
    ax.grid(axis="y", visible=False); ax.set_xlim(0, 31)
    if hy == "H2": ax.tick_params(axis="y", length=0)
save(fig, "fig3_institutions.png")

# Fig 5: topic map, fall month, Arabic vs English
tm = pd.read_csv(ROOT / "outputs/descriptive/D1_topic_map.csv")
tm = tm[(tm.g2 == "A") & tm["var"].str.match(r"^[FDG]\d$")]
TL = {"F1": "Israel", "F2": "Russia", "F3": "Iran & allies", "F4": "Turkey", "F5": "United States", "F6": "West & Europe",
      "F7": "Other states & UN", "D1": "Sects & communities", "D2": "New government", "D3": "Crimes of the former regime",
      "D4": "Domestic security", "D5": "Economy & living", "D6": "Refugees", "D7": "Islamists & jihadists",
      "G1": "Assad & the fall", "G2": "Commenter's own country", "G3": "Media & the channel", "G4": "Other"}
p = tm.pivot_table(index="var", columns="g1", values="pct")
p = p.loc[(p["en"] - p["ar"]).sort_values().index]  # sorted by English minus Arabic
fig, ax = plt.subplots(figsize=(6.4, 4.6))
yy = np.arange(len(p))
ax.barh(yy + 0.2, p["ar"], height=0.38, color=AR, label="Arabic channels")
ax.barh(yy - 0.2, p["en"], height=0.38, color=EN, label="English channels")
ax.set_yticks(yy, [f"{TL[v]}  ({v})" for v in p.index], fontsize=7.5)
ax.set_xlabel("% of specific comments mentioning the topic (fall month, channel-weighted)")
ax.legend(frameon=False, loc="lower right"); ax.grid(axis="y", visible=False)
save(fig, "fig5_topics.png")

# Fig 6: agenda -> audience, share staying on the video's own topic
a3 = pd.read_csv(ROOT / "outputs/descriptive/A3_agenda_flow.csv")
a3 = a3[a3.vtopic != "G4"].pivot_table(index="vtopic", columns="lang", values="stay_pct").dropna()
a3 = a3.loc[a3.mean(axis=1).sort_values().index]
fig, ax = plt.subplots(figsize=(6.4, 3.8))
for i, (vt, r) in enumerate(a3.iterrows()):
    ax.plot([r.en, r.ar], [i, i], color=GRID, lw=3, zorder=1)
    ax.scatter(r.ar, i, s=40, color=AR, zorder=3, edgecolor="white", linewidth=1.2)
    ax.scatter(r.en, i, s=40, color=EN, zorder=3, edgecolor="white", linewidth=1.2)
ax.set_yticks(range(len(a3)), [f"{TL[v]}  ({v})" for v in a3.index], fontsize=7.5)
ax.scatter([], [], color=AR, label="Arabic"); ax.scatter([], [], color=EN, label="English")
ax.legend(frameon=False, loc="lower right"); ax.grid(axis="y", visible=False)
ax.set_xlabel("% of specific comments that mention the video's own topic (period A, videos weighted equally)")
save(fig, "fig6_agenda.png")
print("figures:", sorted(x.name for x in F.iterdir()))
