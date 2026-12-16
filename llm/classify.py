"""LLM classifier for the Syria comments project, made to run on Google Colab (free T4 GPU).
Usage in Colab, after mounting Google Drive:
  !python classify.py --dir /content/drive/MyDrive/syria_llm --inputs gold_dev.jsonl speed_sample.jsonl
Reads <dir>/in/<file>, writes <dir>/out/<model_tag>/<file> (one JSON line per comment) and timing.jsonl.
Resumes: ids already in the output file are skipped, so a cut session loses at most one chunk.
The prompt (prompt_v1.txt) is sent as the same prefix every time, so vLLM prefix caching reuses it."""
import argparse, json, os, re, time, pathlib

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--inputs", nargs="+", required=True)
ap.add_argument("--model", default="Qwen/Qwen3.5-9B")
ap.add_argument("--quant", default="bitsandbytes", help="bitsandbytes (4-bit on load) or none")
ap.add_argument("--prompt", default="prompt_v1.txt")
ap.add_argument("--chunk", type=int, default=1000)
ap.add_argument("--max-len", type=int, default=4096)
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--max-seqs", type=int, default=40, help="T4: only ~45 Mamba cache blocks fit next to the weights")
ap.add_argument("--tp", type=int, default=1, help="tensor parallel GPUs (Kaggle 2xT4: 2)")
ap.add_argument("--batch", type=int, default=1, help="comments per request (needs prompt_v1b.txt when >1)")
ap.add_argument("--batch-chars", type=int, default=6000, help="max comment characters in one batched request")
ap.add_argument("--tag", default="", help="suffix for the output folder")
ap.add_argument("--prev", nargs="*", default=[], help="result folders of earlier runs: ids found there are skipped")
ap.add_argument("--max-minutes", type=float, default=0, help="start no new chunk after this many minutes (Kaggle run limit)")

def main():
    global tok, system, a, TYPES, TOPICS, TONES
    a = ap.parse_args()

    D = pathlib.Path(a.dir)
    tag = a.model.split("/")[-1] + "_" + pathlib.Path(a.prompt).stem + (f"_b{a.batch}" if a.batch > 1 else "") + a.tag
    OUT = D / "out" / tag
    OUT.mkdir(parents=True, exist_ok=True)
    system = (D / a.prompt).read_text(encoding="utf-8")

    from vllm import LLM, SamplingParams
    t0 = time.time()
    kw = dict(model=a.model, dtype="half", max_model_len=a.max_len, enable_prefix_caching=True,
              gpu_memory_utilization=0.92, seed=0, max_num_seqs=a.max_seqs, tensor_parallel_size=a.tp)
    if a.quant != "none":
        kw["quantization"] = a.quant
    try:
        llm = LLM(**kw, limit_mm_per_prompt={"image": 0, "video": 0})  # text only: skip the vision encoder memory
    except TypeError:
        llm = LLM(**kw)
    tok = llm.get_tokenizer()
    load_s = time.time() - t0
    print(f"model loaded in {load_s:.0f} s", flush=True)
    sp = SamplingParams(temperature=0, max_tokens=120 if a.batch == 1 else 40 * a.batch + 60)

    TYPES, TOPICS, TONES = set("SEUL"), {f"{g}{i}" for g, n in (("F", 7), ("D", 7), ("G", 4)) for i in range(1, n + 1)}, {f"T{i}" for i in range(1, 10)}

    def prompt(r):
        user = f"Video title: {r['title']}\nComment: {r['text'][:2000]}"
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        try:
            return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError:
            return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)

    def bprompt(part):
        lines = [f"[{k}] Video title: {r['title']}\nComment: {r['text'][:1500]}" for k, r in enumerate(part, 1)]
        user = f"{len(part)} comments:\n\n" + "\n\n".join(lines)
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        try:
            return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError:
            return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)

    def groups(todo):
        g, n = [], 0
        for r in todo:
            c = min(len(r["text"]), 1500) + len(r["title"])
            if g and (len(g) >= a.batch or n + c > a.batch_chars):
                yield g
                g, n = [], 0
            g.append(r)
            n += c
        if g:
            yield g

    def bparse(s, k):
        out = {}
        for m in re.finditer(r"\{[^{}]*\}", s):
            try:
                o = json.loads(m.group(0))
                i = int(o.get("i"))
            except Exception:
                continue
            if 1 <= i <= k and i not in out:
                out[i] = parse(m.group(0))
        return [out.get(i, {"type": None, "topics": [], "tone": None, "why": None, "ok": False}) for i in range(1, k + 1)]

    def parse(s):
        m = re.search(r"\{.*\}", s, re.S)
        try:
            o = json.loads(m.group(0))
            t = str(o.get("type", "")).strip().upper()[:1]
            tops = [x for x in (str(x).strip().upper() for x in (o.get("topics") or [])) if x in TOPICS][:3]
            tone = str(o.get("tone") or "").strip().upper() or None
            ok = bool(t in TYPES and (tone in TONES or (t in "UL" and tone is None)) and (t != "S" or tops))
            return {"type": t, "topics": tops, "tone": tone if tone in TONES else None, "why": o.get("why"), "ok": ok}
        except Exception:
            return {"type": None, "topics": [], "tone": None, "why": None, "ok": False}

    names = []
    for x in a.inputs:  # glob patterns allowed, e.g. "shard_*.jsonl"
        names += sorted(p.name for p in (D / "in").glob(x)) if any(c in x for c in "*?[") else [x]
    prev = set()
    for d in a.prev:
        for p in pathlib.Path(d).glob("**/*.jsonl"):
            if p.name != "timing.jsonl":
                prev |= {json.loads(l)["id"] for l in open(p, encoding="utf-8") if l.strip() and json.loads(l).get("ok")}
    if a.prev:
        print(f"{len(prev)} ids already done in earlier runs", flush=True)
    for name in names:
        if a.max_minutes and time.time() - t0 > a.max_minutes * 60:
            print(f"time budget of {a.max_minutes} min reached, stopping before {name}", flush=True)
            break
        rows = [json.loads(l) for l in open(D / "in" / name, encoding="utf-8")]
        if a.limit:
            rows = rows[:a.limit]
        out = OUT / name
        done = set()
        if out.exists():
            done = {json.loads(l)["id"] for l in open(out, encoding="utf-8") if l.strip()}
        todo = [r for r in rows if r["id"] not in done and r["id"] not in prev]
        print(f"{name}: {len(rows)} rows, {len(done)} done, {len(todo)} to go", flush=True)
        for i in range(0, len(todo), a.chunk):
            if a.max_minutes and time.time() - t0 > a.max_minutes * 60:
                print(f"time budget of {a.max_minutes} min reached, stopping inside {name}", flush=True)
                break
            part = todo[i:i + a.chunk]
            t = time.time()
            if a.batch == 1:
                res = llm.generate([prompt(r) for r in part], sp, use_tqdm=False)
                recs = [{"id": r["id"], **parse(x.outputs[0].text), "raw": x.outputs[0].text} for r, x in zip(part, res)]
            else:
                gs = list(groups(part))
                res = llm.generate([bprompt(g) for g in gs], sp, use_tqdm=False)
                recs = [{"id": r["id"], **p, "raw": None, "batch_size": len(g)}
                        for g, x in zip(gs, res) for r, p in zip(g, bparse(x.outputs[0].text, len(g)))]
            sec = time.time() - t
            ntok = sum(len(x.outputs[0].token_ids) for x in res)
            with open(out, "a", encoding="utf-8") as f:
                for rec in recs:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            with open(OUT / "timing.jsonl", "a") as f:
                f.write(json.dumps({"file": name, "n": len(part), "sec": round(sec, 1), "out_tokens": ntok,
                                    "load_s": round(load_s), "time": time.strftime("%Y-%m-%d %H:%M:%S")}) + "\n")
            print(f"  {min(i + a.chunk, len(todo))}/{len(todo)}  {len(part) / sec:.1f} comments/s", flush=True)
    print("done")


if __name__ == "__main__":  # vLLM starts worker processes with spawn, which re-imports this file
    main()
