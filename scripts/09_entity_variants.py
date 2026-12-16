"""Find spelling variants of the entity-list words in the analysis frame, TOTALS ONLY.

Frame: comments on R videos within 48 h (same as the main analysis). Counts are summed over both
languages and both periods on purpose, so the list can be completed without seeing any comparison.
Output: outputs/entities/variant_candidates.csv (word forms and total counts, git-ignored).
Usage: python -I -X utf8 scripts/09_entity_variants.py
"""
import csv
import json
import pathlib
import sys
from collections import Counter

import duckdb

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from entities import ROOT, TOKEN, ar_stems, normalize  # noqa: E402

MIN_COUNT = 3


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def deletes(w, d):
    out, frontier = {w}, {w}
    for _ in range(d):
        frontier = {x[:i] + x[i + 1:] for x in frontier for i in range(len(x))}
        out |= frontier
    return out


def main():
    d = json.load(open(ROOT / "config" / "entity_lists.json", encoding="utf-8"))
    seeds = {}
    for key, e in list(d["actors"].items()) + [(k, v) for k, v in d["naming"].items() if k != "exclude_phrases"]:
        for k, words in e.items():
            if k.endswith("tokens") or k.endswith("need_al"):
                for w in words:
                    seeds.setdefault(normalize(w), key)
    r_vids = {r["video_id"] for r in csv.DictReader(open(ROOT / "outputs" / "relevance" / "judgments.csv", encoding="utf-8-sig"))
              if r["verdict"] == "R"}
    con = duckdb.connect(str(ROOT / "data" / "syria.duckdb"), read_only=True)
    con.execute("CREATE TEMP TABLE rv(video_id VARCHAR)")
    con.executemany("INSERT INTO rv VALUES (?)", [[v] for v in sorted(r_vids)])
    texts = con.execute("""SELECT m.text FROM comments m JOIN videos v USING (video_id) JOIN rv USING (video_id)
        WHERE epoch(m.published_at) - epoch(v.published_at) BETWEEN 0 AND 172800""").fetchall()
    con.close()
    vocab = Counter()
    for (t,) in texts:
        vocab.update(TOKEN.findall(normalize(t)))
    print("comments", len(texts), "word types", len(vocab))

    index = {}
    for s in seeds:
        dist = 1 if len(s) <= 5 else 2
        for k in deletes(s, dist):
            index.setdefault(k, set()).add(s)
    found = Counter()
    where = {}
    for tok, n in vocab.items():
        if n < MIN_COUNT or len(tok) < 3:
            continue
        forms = [tok] if tok.isascii() else [st for st, _ in ar_stems(tok)]
        for f in forms:
            if f in seeds:
                break
        else:
            for f in forms:
                cands = set()
                for k in deletes(f, 2 if len(f) > 5 else 1):
                    cands |= index.get(k, set())
                for s in cands:
                    dist = lev(f, s)
                    if 0 < dist <= (1 if len(s) <= 5 else 2):
                        found[(seeds[s], s, f)] += n
                        where.setdefault((seeds[s], s, f), set()).add(tok)
    out = ROOT / "outputs" / "entities"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "variant_candidates.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["list", "listed_word", "candidate", "total_count", "example_forms"])
        for (key, s, f), n in sorted(found.items(), key=lambda x: (x[0][0], -x[1])):
            w.writerow([key, s, f, n, " ".join(sorted(where[(key, s, f)])[:4])])
    print("candidates", len(found))


if __name__ == "__main__":
    main()
