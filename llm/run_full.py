"""One Kaggle cell for the full classification run (13 Dec 2026). Meant for "Save Version > Save & Run All",
so it keeps running on Kaggle's side when the browser or the computer is off.

Notebook cell:   !python /kaggle/input/<dataset path>/run_full.py
- installs vLLM, builds /kaggle/working/run/in from the dataset files (symlinks, no copies),
- skips every comment already classified in earlier runs: attach the earlier run's notebook output
  as an input to this notebook and its out/ folder is found automatically,
- classifies gold_dev, gold_test, then shard_000 ... shard_034, and stops starting new work after
  --max-minutes so the version is saved before Kaggle's 12-hour limit,
- results: /kaggle/working/run/out/<tag>/<file>.jsonl (codes only, no text), saved with the version.
"""
import glob, os, pathlib, subprocess, sys

MAX_MIN = sys.argv[1] if len(sys.argv) > 1 else "600"
src = pathlib.Path(glob.glob("/kaggle/input/**/run_full.py", recursive=True)[0]).parent
run = pathlib.Path("/kaggle/working/run")
(run / "in").mkdir(parents=True, exist_ok=True)
# the upload is 5 zip parts that Kaggle may unpack into separate folders, so search the whole input tree
ins = [p for p in pathlib.Path("/kaggle/input").glob("**/*.jsonl") if "/run/out/" not in str(p)]
for f in ins:
    dst = run / "in" / f.name
    if not dst.exists():
        dst.symlink_to(f)
for f in ("classify.py", "prompt_v2b.txt"):
    (run / f).write_bytes((src / f).read_bytes())

prev = sorted({str(pathlib.Path(p).parent.parent) for p in glob.glob("/kaggle/input/**/run/out/*/shard_*.jsonl", recursive=True)})
print("source:", src, "| inputs:", len(list((run / "in").glob("*.jsonl"))), "| earlier runs:", prev, flush=True)

subprocess.run("pip install -q -U vllm > /kaggle/working/pip.log 2>&1; tail -2 /kaggle/working/pip.log", shell=True)
cmd = [sys.executable, "-X", "utf8", "classify.py", "--dir", ".", "--quant", "none", "--tp", "2", "--max-len", "8192",
       "--max-seqs", "32", "--prompt", "prompt_v2b.txt", "--batch", "20", "--max-minutes", MAX_MIN,
       "--inputs", "gold_dev.jsonl", "gold_test.jsonl", "shard_*.jsonl"]
if prev:
    cmd += ["--prev"] + prev
r = subprocess.run(cmd, cwd=run)
os.system("du -sh /kaggle/working/run/out; wc -l /kaggle/working/run/out/*/*.jsonl | tail -3")
sys.exit(r.returncode)
