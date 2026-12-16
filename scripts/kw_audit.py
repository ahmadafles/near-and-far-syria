"""Keyword coverage audit on the complete period B playlists (costs no API units).

For each channel: all videos in period B, title matches with v1, title matches with v1+round 2,
and an upper bound: videos whose title OR description has any strong term (v1+round 2).
Writes the new matches and description-only matches to outputs/kw_audit_round2.csv for review.
"""
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kw  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
D3 = dt.timezone(dt.timedelta(hours=3))
START, END = dt.datetime(2026, 11, 8, tzinfo=D3), dt.datetime(2026, 12, 9, tzinfo=D3)

chs = {}
for pair, langs in json.loads((ROOT / "config/channels.json").read_text(encoding="utf-8"))["pairs"].items():
    for lang, c in langs.items():
        chs[c["id"]] = (f"{pair}_{lang}", lang)

v1 = kw.CFG
r2 = json.loads((ROOT / "config/keywords_round2_candidate.json").read_text(encoding="utf-8"))


def build(extra):
    out = {}
    for lang in ("ar", "en"):
        b, e = v1[lang], (extra or {}).get(lang, {})
        out[lang] = {
            "sw": [re.compile(p) for p in b["strong_word"] + e.get("strong_word", [])],
            "sp": [re.compile(p) for p in b["strong_phrase"] + e.get("strong_phrase", [])],
            "aw": [re.compile(p) for p in b["ambiguous_word"] + e.get("ambiguous_word", [])],
            "ap": [re.compile(p) for p in e.get("ambiguous_phrase", [])],
        }
    return out


def hits(C, text, lang):
    t = kw.normalise(text)
    c = C[lang]
    s, a = set(), set()
    for w in re.findall(r"\w+", t):
        for f in (kw._forms(w) if lang == "ar" else {w}):
            s |= {f for p in c["sw"] if p.search(f)}
            a |= {f for p in c["aw"] if p.search(f)}
    s |= {m.group(0) for p in c["sp"] for m in [p.search(t)] if m}
    a |= {m.group(0) for p in c["ap"] for m in [p.search(t)] if m}
    return s, a


def qual(C, title, desc, lang):
    s, a = hits(C, title, lang)
    if s:
        return True, "strong:" + "|".join(sorted(s))
    if a:
        if len(a) >= 2:
            return True, "two_amb:" + "|".join(sorted(a))
        ds, _ = hits(C, desc, lang)
        if ds:
            return True, "amb+desc:" + "|".join(sorted(a | ds))
    return False, ""


C1, C2 = build(None), build(r2)
videos = {}
for line in open(ROOT / "data/raw/playlistItems/2026-12-09.jsonl", encoding="utf-8"):
    for it in json.loads(line)["response"].get("items", []):
        pub = it["contentDetails"].get("videoPublishedAt")
        if not pub:
            continue
        pub = dt.datetime.fromisoformat(pub.replace("Z", "+00:00"))
        if START <= pub < END:
            sn = it["snippet"]
            videos[it["contentDetails"]["videoId"]] = (chs[sn["channelId"]], sn["title"], sn.get("description", ""))

rows, stats = [], {}
for vid, ((name, lang), t, d) in videos.items():
    q1, _ = qual(C1, t, d, lang)
    q2, why2 = qual(C2, t, d, lang)
    ds, _ = hits(C2, d, lang)
    ub = q2 or bool(ds)
    st = stats.setdefault(name, [0, 0, 0, 0])
    st[0] += 1
    st[1] += q1
    st[2] += q2
    st[3] += ub
    if q2 and not q1:
        rows.append([name, "new_title_match_round2", why2, t, vid])
    elif ub and not q2:
        rows.append([name, "description_only", "|".join(sorted(ds)), t, vid])

print(f"{'channel':8} {'all B':>6} {'v1 title':>9} {'+round2':>8} {'title or desc':>14}")
for name in sorted(stats):
    a, b, c, d = stats[name]
    print(f"{name:8} {a:6} {b:9} {c:8} {d:14}")
out = ROOT / "outputs" / "kw_audit_round2.csv"
out.parent.mkdir(parents=True, exist_ok=True)
with open(out, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["channel", "kind", "terms", "title", "video_id"])
    w.writerows(sorted(rows))
print("review file:", out, len(rows), "rows")
