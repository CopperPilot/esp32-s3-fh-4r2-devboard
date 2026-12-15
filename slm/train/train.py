#!/usr/bin/env python3
"""Supervised training of the CopperPilot SLM (llama2.c architecture).

Each training row is one conversation:  <s> question \\n answer <s>
The loss covers only the answer part (newline separator, answer, closing <s>), so the
model is never trained to *predict questions*, only to answer them and then stop. The
closing <s> is what makes the unmodified firmware end generation.

Sequences start at position 0 exactly like on the device, rows are sampled
intent-balanced (category weight / intents per category) and questions get
touchscreen-style noise on the fly.

  python train.py --dataset D/dataset.json --tok D/tok512.bin --vocab-size 512 \
      --dim 64 --n-layers 5 --n-heads 8 --n-kv-heads 4 --out runs/base
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import time

import torch

from common import Data, build_model, evaluate, export_bin, footprint, weighted_loss
from tok import CTokenizer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--tok", required=True)
    ap.add_argument("--golden", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--vocab-size", type=int, default=512)
    ap.add_argument("--dim", type=int, default=64)
    ap.add_argument("--n-layers", type=int, default=5)
    ap.add_argument("--n-heads", type=int, default=8)
    ap.add_argument("--n-kv-heads", type=int, default=4)
    ap.add_argument("--hidden-dim", type=int, default=None)
    ap.add_argument("--max-seq-len", type=int, default=192)
    ap.add_argument("--dropout", type=float, default=0.0)
    ap.add_argument("--iters", type=int, default=20000)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--wd", type=float, default=0.05)
    ap.add_argument("--warmup", type=int, default=500)
    ap.add_argument("--q-loss", type=float, default=0.0, help="weight of LM loss on question tokens")
    ap.add_argument("--no-aug", action="store_true")
    ap.add_argument("--seed-p", type=float, default=0.0, help="probability of sampling a hand-written seed question")
    ap.add_argument("--no-compile", action="store_true")
    ap.add_argument("--eval-every", type=int, default=2000)
    ap.add_argument("--eval-n", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--init", default="", help="checkpoint to start from")
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    random.seed(args.seed)
    os.makedirs(args.out, exist_ok=True)
    cfg = {k: getattr(args, k) for k in ["dim", "n_layers", "n_heads", "n_kv_heads", "hidden_dim",
                                         "vocab_size", "max_seq_len", "dropout"]}
    tk = CTokenizer(args.tok, args.vocab_size)
    data = Data(args.dataset, tk, args.max_seq_len, seed=args.seed, tok_path=args.tok, aug=not args.no_aug,
                seed_p=args.seed_p)
    model = build_model(cfg).to(args.device)
    if args.init:
        model.load_state_dict(torch.load(args.init, map_location=args.device)["model"])
    fp = footprint(cfg, model)
    print("config", cfg)
    print("footprint", fp)
    assert fp["fits"], "model does not fit the ESP32-S3FH4R2 PSRAM/flash budget"

    rng = random.Random(1234)
    val_items = [(k, q) for k, v in data.intents.items() for q in v["val_q"]]
    rng.shuffle(val_items)
    val_items = val_items[: args.eval_n]
    seed_items = [(k, q) for k, v in data.intents.items() for q in v["seeds"]]
    golden_items = []
    if args.golden:
        import yaml
        golden_items = [(k, q) for k, qs in yaml.safe_load(open(args.golden)).items() for q in qs]

    fast = torch.compile(model) if "cuda" in args.device and not args.no_compile else model
    torch.backends.cuda.matmul.allow_tf32 = True
    opt = model.configure_optimizers(args.wd, args.lr, (0.9, 0.99), "cuda" if "cuda" in args.device else "cpu")
    log = open(os.path.join(args.out, "log.jsonl"), "a")
    json.dump({"args": vars(args), "footprint": fp}, open(os.path.join(args.out, "run.json"), "w"), indent=1)
    best, t0, run_loss = -1.0, time.time(), None

    def lr_at(it):
        if it < args.warmup:
            return args.lr * (it + 1) / args.warmup
        p = (it - args.warmup) / max(1, args.iters - args.warmup)
        return args.lr * (0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * p)))

    for it in range(args.iters + 1):
        if it % args.eval_every == 0 or it == args.iters:
            rec = {"iter": it, "train_loss": run_loss, "time_s": time.time() - t0}
            for name, items in [("val", val_items), ("seed", seed_items), ("golden", golden_items)]:
                if items:
                    rec[name] = evaluate(model, tk, items, data.intents, args.device)["agg"]
            if val_items:
                rec["val_t1"] = evaluate(model, tk, val_items[:600], data.intents, args.device,
                                         temperature=1.0, seed=it)["agg"]
            print(json.dumps(rec), flush=True)
            log.write(json.dumps(rec) + "\n")
            log.flush()
            score = rec.get("val", {}).get("good", 0) + (rec.get("golden", {}).get("good", 0) if golden_items else 0)
            ck = {"model": model.state_dict(), "cfg": cfg, "iter": it, "metrics": rec}
            torch.save(ck, os.path.join(args.out, "last.pt"))
            if score > best:
                best = score
                torch.save(ck, os.path.join(args.out, "best.pt"))
            model.train()
        if it == args.iters:
            break
        for g in opt.param_groups:
            g["lr"] = lr_at(it)
        X, Y, W = data.batch(args.batch, args.device, q_loss=args.q_loss)
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled="cuda" in args.device):
            loss = weighted_loss(fast, X, Y, W)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        run_loss = loss.item() if run_loss is None else 0.98 * run_loss + 0.02 * loss.item()

    model.load_state_dict(torch.load(os.path.join(args.out, "best.pt"))["model"])
    export_bin(model, os.path.join(args.out, "model.bin"))
    print("done; best score", best, "->", os.path.join(args.out, "model.bin"))


if __name__ == "__main__":
    main()
