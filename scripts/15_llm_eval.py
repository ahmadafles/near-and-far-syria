"""Compare LLM labels with the gold sample (dev split only unless --test). Codes only, no text.
Usage: python -I -X utf8 scripts/15_llm_eval.py <results.csv> [--test]
results.csv columns: id,type,topics,tone,ok  (topics joined by |, codes F/D/G/T as in prompt_v1)
Measures, per language and overall, the pre-registered hypothesis variables:
  F1..F6 (H1), any D (H2), D4 or D5 (H3b), T1 (H3a), and type specific vs not, plus type and first topic."""
import sys, pathlib
import pandas as pd
from sklearn.metrics import cohen_kappa_score

ROOT = pathlib.Path(__file__).resolve().parent.parent
split = "test" if "--test" in sys.argv else "dev"
if "--gold" in sys.argv:  # a codes-only file already merged with the split (used on Kaggle)
    g = pd.read_csv(sys.argv[sys.argv.index("--gold") + 1], encoding="utf-8-sig")
else:
    g = pd.read_csv(ROOT / "outputs/coding/gold400_final.csv", encoding="utf-8-sig").merge(
        pd.read_csv(ROOT / "outputs/coding/gold400_split.csv", encoding="utf-8-sig"), on="n")
g = g[g.split == split]
src = sys.argv[1]
if src.endswith(".jsonl"):  # classify.py output: keep codes only
    import json
    r = pd.DataFrame([{"id": o["id"], "type": o["type"] or "", "topics": "|".join(o["topics"]), "tone": o["tone"] or "", "ok": str(bool(o["ok"]))} for o in map(json.loads, open(src, encoding="utf-8"))])
else:
    r = pd.read_csv(src, dtype=str)
r = r.fillna("").rename(columns={"type": "r_type", "tone": "r_tone"})
AR = {"F": "خ", "D": "د", "G": "ع", "T": "ن"}
TYPE = {"S": "يتحدث عن شيء محدد", "E": "رد فعل عاطفي فقط", "U": "لا علاقة له بالموضوع", "L": "لغة أخرى"}
conv = lambda c: AR[c[0]] + c[1:] if c and c[0] in AR else ""
r["m_type"] = r["r_type"].map(TYPE).fillna("")
r["m_tops"] = r["topics"].apply(lambda s: [conv(x) for x in s.split("|") if x])
r["m_tone"] = r["r_tone"].apply(conv)
d = g.merge(r, left_on="comment_id", right_on="id", how="left")
missing = d["id"].isna().sum()
d["g_tops"] = d[["topic1", "topic2", "topic3"]].apply(lambda x: [t for t in x if isinstance(t, str) and t], axis=1)
d["m_tops"] = d["m_tops"].apply(lambda x: x if isinstance(x, list) else [])

def has(col, codes):
    return d[col].apply(lambda ts: int(any(t in codes for t in ts)))

V = {}
for i in range(1, 7):
    V[f"خ{i}"] = (has("g_tops", {f"خ{i}"}), has("m_tops", {f"خ{i}"}))
V["د (أي)"] = (d["g_tops"].apply(lambda ts: int(any(t.startswith("د") for t in ts))),
               d["m_tops"].apply(lambda ts: int(any(t.startswith("د") for t in ts))))
V["د4/د5"] = (has("g_tops", {"د4", "د5"}), has("m_tops", {"د4", "د5"}))
V["ن1"] = ((d["tone"] == "ن1").astype(int), (d["m_tone"] == "ن1").astype(int))
V["محدد أم لا"] = ((d["type"] == TYPE["S"]).astype(int), (d["m_type"] == TYPE["S"]).astype(int))
HYP = list(V)
V["النوع (3 فئات)"] = (d["type"], d["m_type"])
V["الموضوع الأول"] = (d["topic1"].fillna(""), d["m_tops"].apply(lambda t: t[0] if t else ""))
V["النبرة"] = (d["tone"].fillna(""), d["m_tone"])

def k(a, b):
    if len(set(a)) < 2 and len(set(b)) < 2:
        return float("nan")
    return cohen_kappa_score(a, b)

rows = []
for name, (a, b) in V.items():
    row = {"المتغير": name, "إيجابي عند البشر": int(a.sum()) if pd.api.types.is_numeric_dtype(a) else "",
           "اتفاق %": round(100 * (a == b).mean(), 1), "كابا": round(k(a, b), 2)}
    for lang in ("ar", "en"):
        m = d["lang"] == lang
        row[f"كابا {lang}"] = round(k(a[m], b[m]), 2)
        if pd.api.types.is_numeric_dtype(a):
            row[f"إيجابي {lang}"] = int(a[m].sum())
    rows.append(row)
t = pd.DataFrame(rows)
print(f"split={split}  n={len(d)}  missing={missing}  parse_ok={int(d['ok'].astype(str).str.lower().eq('true').sum())}")
print(t.to_string(index=False))
h = t[t["المتغير"].isin(HYP)]
print("\nمتوسط الكابا على متغيرات الفرضيات:", round(h["كابا"].mean(), 3),
      "| أكبر فرق عربي/إنجليزي:", round((h["كابا ar"] - h["كابا en"]).abs().max(), 2))
big = h[(h["إيجابي ar"] >= 10) & (h["إيجابي en"] >= 10)]
print("قاعدة الفجوة (>=10 إيجابيات في كل لغة):", ", ".join(f"{r['المتغير']} فرق {abs(r['كابا ar'] - r['كابا en']):.2f}" for _, r in big.iterrows()) or "لا متغير")
emo = d[d["type"] == TYPE["E"]]
print("فرض الموضوع: من", len(emo), "تعليقاً 'عاطفي فقط' عند البشر، وضع لها النموذج موضوعاً:",
      int((emo["m_tops"].apply(len) > 0).sum()))
TS = {v: k for k, v in TYPE.items()}
print("\nالنوع: صفوف = البشر، أعمدة = النموذج (S محدد، E عاطفي، U لا علاقة، L لغة أخرى)")
print(pd.crosstab(d["type"].map(TS), d["m_type"].map(TS).fillna("-").replace("", "-")))
