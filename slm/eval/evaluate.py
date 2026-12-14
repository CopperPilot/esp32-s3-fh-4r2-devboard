#!/usr/bin/env python3
"""Score a checkpoint with the chat rubric on the golden / probe / val sets.

  python evaluate.py --ckpt runs/x/best.pt --dataset D/dataset.json --tok D/tok1024.bin --out runs/x/rubric.json
Reports greedy decoding and firmware-style sampling (temperature 1.0, top-p 0.9, 5 samples).
"""
import argparse, json, os, random, sys
import torch, yaml
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "train")); sys.path.insert(0, HERE)
from common import load_ckpt  # noqa: E402
from rl import rubric_eval  # noqa: E402
from rubric import Judge, Rubric  # noqa: E402
from tok import CTokenizer  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True); ap.add_argument("--dataset", required=True); ap.add_argument("--tok", required=True)
ap.add_argument("--out", default=""); ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
ap.add_argument("--judge", action="store_true"); ap.add_argument("--judge-hosts", default="http://127.0.0.1:11434")
ap.add_argument("--judge-cache", default=""); ap.add_argument("--categories", default=os.path.join(HERE, "..", "datagen", "categories.yaml"))
ap.add_argument("--samples", type=int, default=5)
a = ap.parse_args()
model, cfg = load_ckpt(a.ckpt, a.device); tk = CTokenizer(a.tok, cfg["vocab_size"])
intents = json.load(open(a.dataset))["intents"]
judge = None
if a.judge:
    cats = yaml.safe_load(open(a.categories))
    desc = {f"{c['id']}/{i['id']}": i["description"] for c in cats["categories"] for i in c["intents"]}
    judge = Judge(intents, desc, hosts=tuple(a.judge_hosts.split(",")), cache_path=a.judge_cache)
rub = Rubric(intents, judge)
sets = {n: [(k, q) for k, qs in yaml.safe_load(open(os.path.join(HERE, f))).items() for q in qs]
        for n, f in [("golden", "golden.yaml"), ("probes", "probes.yaml")]}
val = [(k, q) for k, v in intents.items() for q in v["val_q"]]; random.Random(0).shuffle(val); sets["val"] = val[:1500]
res = {}
for name, items in sets.items():
    g, grows = rubric_eval(model, tk, rub, items, a.device, 0.0, use_judge=a.judge)
    t, trows = rubric_eval(model, tk, rub, items, a.device, 1.0, seed=11, n_samples=a.samples, use_judge=a.judge)
    res[name] = {"n": len(items), "greedy": g, "t1": t, "rows_greedy": grows, "rows_t1": trows if name != "val" else []}
    print(f"{name:7s} n={len(items):4d} | greedy total {g['total']:.3f} correct {g['correct']:.3f} fallback {g['fallback']:.3f} "
          f"deflect {g['deflect']:.3f} wrong {g['wrong']:.3f} garbled {g['garbled']:.3f} | T1 total {t['total']:.3f} "
          f"correct {t['correct']:.3f} wrong {t['wrong']:.3f} always_correct {t.get('always_correct', 0):.3f}"
          + (f" | feel {g.get('feel', 0):.2f}" if a.judge else ""))
if judge: judge.save()
if a.out: json.dump(res, open(a.out, "w"))
