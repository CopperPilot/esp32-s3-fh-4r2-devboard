#!/usr/bin/env python3
"""Print a table of training runs: summarize.py <runs_dir> [prefix]"""
import glob, json, os, sys
root, prefix = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
print(f"{'run':28s} {'iter':>6s} {'params':>7s} {'kB':>5s} {'loss':>6s} | {'seed':>5s} {'gold':>5s} {'val':>5s} {'val@T1':>6s} | best gold/val")
for d in sorted(glob.glob(os.path.join(root, prefix + "*"))):
    lp = os.path.join(d, "log.jsonl")
    if not os.path.exists(lp): continue
    recs = [json.loads(l) for l in open(lp)]
    if not recs or "val" not in recs[-1]: continue
    r = recs[-1]; fp = json.load(open(os.path.join(d, "run.json")))["footprint"]
    b = max(recs, key=lambda x: x["val"]["good"] + x.get("golden", {}).get("good", 0))
    g = lambda x, k: x.get(k, {}).get("good", float("nan"))
    print(f"{os.path.basename(d):28s} {r['iter']:6d} {fp['params']:7d} {fp['runtime_bytes']//1024:5d} {(r['train_loss'] or 0):6.3f} | "
          f"{g(r,'seed'):5.3f} {g(r,'golden'):5.3f} {g(r,'val'):5.3f} {g(r,'val_t1'):6.3f} | {g(b,'golden'):.3f}/{g(b,'val'):.3f} @{b['iter']}")
