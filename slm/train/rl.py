#!/usr/bin/env python3
"""RL fine-tuning of the supervised CopperPilot SLM against the chat rubric
("RLHF" with a rubric + local LLM judge instead of human feedback).

The supervised model is good at greedy decoding, but the firmware samples at
temperature 1.0 / top-p 0.9. There, a tiny model sometimes drifts between answers,
garbles a fact or answers a neighbouring intent. RL optimises exactly that: the
expected rubric score of *sampled* replies.

Each step:
  1. sample B questions (intent-balanced, with touchscreen noise) and K replies each
     with the firmware sampler;
  2. score every reply with the rubric (automatic checks; optional cached LLM judge);
  3. update:
       --algo grpo : policy gradient with a per-question baseline
                     (advantage = reward - mean reward of the K replies), or
       --algo dpo  : DPO on (best, worst) reply pairs of each question against the
                     frozen supervised model;
     plus an anchor: the supervised loss on a fresh batch (weight --sft), which keeps
     the reference answers in place.

  python rl.py --init runs/sft/best.pt --dataset D/dataset.json --tok D/tok768.bin \
      --out runs/rl_grpo --algo grpo [--judge]
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import random
import sys
import time

import torch
import torch.nn.functional as F

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "eval"))
from common import Data, export_bin, generate, load_ckpt, weighted_loss  # noqa: E402
from rubric import OUTCOMES, Judge, Rubric  # noqa: E402
from tok import BOS, NL, CTokenizer  # noqa: E402

FALLBACK_KEY = "unknown/unknown_product"


def seq_logp(model, outs, device):
    """Sum of log-probs the model assigns to each sampled reply (teacher forced)."""
    seqs, starts = [], []
    for o in outs:
        toks = o["tokens"] + ([BOS] if o["stopped"] else [])
        seqs.append(o["prompt"] + toks)
        starts.append(len(o["prompt"]))
    T = max(len(s) for s in seqs) - 1
    X = torch.zeros(len(seqs), T, dtype=torch.long)
    Y = torch.full((len(seqs), T), -1, dtype=torch.long)
    for i, (s, n) in enumerate(zip(seqs, starts)):
        X[i, : len(s) - 1] = torch.tensor(s[:-1])
        Y[i, n - 1: len(s) - 1] = torch.tensor(s[n:])
    X, Y = X.to(device), Y.to(device)
    logits = model(X, Y).float()
    lp = -F.cross_entropy(logits.view(-1, logits.size(-1)), Y.view(-1), ignore_index=-1, reduction="none")
    lp = lp.view(len(seqs), T)
    n_tok = (Y != -1).sum(1).clamp(min=1)
    return lp.sum(1), n_tok


def rubric_eval(model, tk, rubric, items, device, temperature, seed=0, n_samples=1, use_judge=False):
    rows = []
    for s in range(n_samples):
        for k in range(0, len(items), 512):
            chunk = items[k:k + 512]
            outs = generate(model, tk, [q for _, q in chunk], temperature=temperature, device=device, seed=seed + s)
            scs = rubric.score_many([(key, q, o["text"], o["stopped"]) for (key, q), o in zip(chunk, outs)],
                                    use_judge=use_judge)
            for (key, q), o, sc in zip(chunk, outs, scs):
                rows.append({"intent_key": key, "q": q, "a": o["text"], **sc})
    n = len(rows)
    agg = {c: sum(r[c] for r in rows) / n for c in rows[0] if c not in ("intent_key", "q", "a", "outcome")}
    for o in OUTCOMES:
        agg[o] = sum(r["outcome"] == o for r in rows) / n
    # consistency: share of questions whose sampled replies all land on the same outcome+text family
    if n_samples > 1:
        per_q = {}
        for r in rows:
            per_q.setdefault((r["intent_key"], r["q"]), []).append(r["outcome"] == "correct")
        agg["always_correct"] = sum(all(v) for v in per_q.values()) / len(per_q)
    return agg, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", required=True)
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--tok", required=True)
    ap.add_argument("--golden", default="")
    ap.add_argument("--categories", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--algo", choices=["grpo", "dpo"], default="grpo")
    ap.add_argument("--iters", type=int, default=1500)
    ap.add_argument("--questions", type=int, default=96, help="questions per step")
    ap.add_argument("--k", type=int, default=6, help="sampled replies per question")
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--p-rl", type=float, default=0.7, help="share of rollouts on the reserved RL question pool")
    ap.add_argument("--p-seed", type=float, default=0.0, help="share of rollouts on hand-written seed questions")
    ap.add_argument("--seed-p", type=float, default=0.15, help="seed oversampling in the supervised anchor batch")
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--sft", type=float, default=0.5, help="weight of the supervised anchor loss")
    ap.add_argument("--beta", type=float, default=0.5, help="DPO beta")
    ap.add_argument("--margin", type=float, default=0.05, help="min reward gap for a DPO pair")
    ap.add_argument("--inject-fallback", action="store_true",
                    help="add the honest fallback reply as an extra candidate in every group")
    ap.add_argument("--fallback-mode", choices=["group", "awr"], default="awr",
                    help="group: fallback is a normal group member (unstable); awr: clipped advantage-weighted term")
    ap.add_argument("--fallback-weight", type=float, default=2.0)
    ap.add_argument("--judge", action="store_true", help="add the cached LLM judge (feel) to the reward")
    ap.add_argument("--judge-model", default="qwen3.5:4b")
    ap.add_argument("--judge-hosts", default="http://127.0.0.1:11434")
    ap.add_argument("--eval-every", type=int, default=250)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    os.makedirs(args.out, exist_ok=True)
    model, cfg = load_ckpt(args.init, args.device)
    ref = copy.deepcopy(model).eval()
    for p in ref.parameters():
        p.requires_grad_(False)
    tk = CTokenizer(args.tok, cfg["vocab_size"])
    data = Data(args.dataset, tk, cfg["max_seq_len"], seed=args.seed, tok_path=args.tok, seed_p=args.seed_p)
    judge = None
    if args.judge:
        import yaml
        cats = yaml.safe_load(open(args.categories))
        desc = {f"{c['id']}/{i['id']}": i["description"] for c in cats["categories"] for i in c["intents"]}
        judge = Judge(data.intents, desc, args.judge_model, tuple(args.judge_hosts.split(",")),
                      cache_path=os.path.join(os.path.dirname(args.out.rstrip("/")), "judge_cache.json"))
    rubric = Rubric(data.intents, judge)

    rng = random.Random(4321)
    val_items = [(k, q) for k, v in data.intents.items() for q in v["val_q"]]
    rng.shuffle(val_items)
    val_items = val_items[:800]
    seed_items = [(k, q) for k, v in data.intents.items() for q in v["seeds"]]
    golden_items = []
    if args.golden:
        import yaml
        golden_items = [(k, q) for k, qs in yaml.safe_load(open(args.golden)).items() for q in qs]

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, betas=(0.9, 0.99), weight_decay=0.0)
    log = open(os.path.join(args.out, "log.jsonl"), "a")
    json.dump(vars(args), open(os.path.join(args.out, "run.json"), "w"), indent=1)
    best, t0, stats = -1.0, time.time(), {}

    for it in range(args.iters + 1):
        if it % args.eval_every == 0 or it == args.iters:
            rec = {"iter": it, "time_s": time.time() - t0, **stats,
                   "judge_calls": judge.calls if judge else 0}
            for name, items in [("val", val_items), ("golden", golden_items)]:
                if items:
                    # evaluation always uses the automatic rubric, so runs with and without a judge compare
                    rec[name + "_greedy"] = rubric_eval(model, tk, rubric, items, args.device, 0.0)[0]
                    rec[name + "_t1"] = rubric_eval(model, tk, rubric, items, args.device, 1.0, seed=7,
                                                    n_samples=3)[0]
            rec["seed_t1"] = rubric_eval(model, tk, rubric, seed_items, args.device, 1.0, seed=3, n_samples=4)[0]
            print(json.dumps(rec), flush=True)
            log.write(json.dumps(rec) + "\n")
            log.flush()
            # hand-written questions must be rock solid: seed reliability dominates checkpoint selection
            score = rec["val_t1"]["total"] + rec.get("golden_t1", {}).get("total", 0) + 10 * rec["seed_t1"]["correct"]
            ck = {"model": model.state_dict(), "cfg": cfg, "iter": it, "metrics": rec}
            torch.save(ck, os.path.join(args.out, "last.pt"))
            if score > best:
                best = score
                torch.save(ck, os.path.join(args.out, "best.pt"))
            if judge:
                judge.save()
        if it == args.iters:
            break

        # ---- 1. sample
        rows = [data.sample_rl(args.p_rl, args.p_seed) for _ in range(args.questions)]
        prompts = [p[: cfg["max_seq_len"] - 8] for _, p, _ in rows]
        is_seed = torch.tensor([sd for _, _, sd in rows], device=args.device)
        questions = [tk.decode(p) for p in prompts]
        rep_q = [q for q in questions for _ in range(args.k)]
        rep_key = [k for k, _, _ in rows for _ in range(args.k)]
        rep_p = [p for p in prompts for _ in range(args.k)]
        outs = generate(model, tk, rep_q, temperature=args.temperature, device=args.device, seed=it,
                        prompts=rep_p)
        K = args.k
        if args.inject_fallback:
            # guided exploration: the honest "I'm not sure" reply is almost never sampled by the
            # supervised model, so add it to every group as one more candidate reply
            fb_ans = data.ans[FALLBACK_KEY]
            merged, mq, mk = [], [], []
            for qi in range(args.questions):
                merged += outs[qi * K:(qi + 1) * K]
                j = rng.randrange(len(fb_ans))
                merged.append({"q": questions[qi], "text": data.intents[FALLBACK_KEY]["answers"][j], "stopped": True,
                               "tokens": [NL] + fb_ans[j], "prompt": prompts[qi]})
                mq += [questions[qi]] * (K + 1)
                mk += [rows[qi][0]] * (K + 1)
            outs, rep_q, rep_key, K = merged, mq, mk, K + 1
        # ---- 2. score
        scs = rubric.score_many([(k, q, o["text"], o["stopped"]) for k, q, o in zip(rep_key, rep_q, outs)])
        R = torch.tensor([sc["total"] for sc in scs], device=args.device)
        Rg = R.view(args.questions, K)
        # ---- 3. update
        model.train()
        if args.algo == "grpo":
            lp, n_tok = seq_logp(model, outs, args.device)
            lpn = (lp / n_tok).view(args.questions, K)
            if args.inject_fallback and args.fallback_mode == "awr":
                # on-policy policy gradient over the sampled replies only ...
                Rs = Rg[:, :-1]
                adv = Rs - Rs.mean(1, keepdim=True)
                adv = adv / (adv.std() + 1e-6)
                loss_rl = -(adv * lpn[:, :-1]).mean()
                # ... plus the injected fallback as a clipped advantage-weighted term: it is only
                # reinforced where it beats what the model actually said, never pushed down
                # (a negative advantage on a reply the model never samples is unbounded)
                w = (Rg[:, -1] - Rs.mean(1)).clamp(min=0)
                w = w * (~is_seed)                         # never teach "not sure" on hand-written questions
                loss_rl = loss_rl - args.fallback_weight * (w * lpn[:, -1]).mean()
                n_pairs = int((w > 0).sum())
            else:
                adv = (Rg - Rg.mean(1, keepdim=True)).view(-1)
                adv = adv / (adv.std() + 1e-6)
                loss_rl = -(adv * lpn.view(-1)).mean()
                n_pairs = int((adv.abs() > 1e-6).sum())
        else:
            wi, li = Rg.argmax(1), Rg.argmin(1)
            ar = torch.arange(args.questions, device=args.device)
            keep = (Rg[ar, wi] - Rg[ar, li]) > args.margin
            idx_w = (ar * K + wi)[keep].tolist()
            idx_l = (ar * K + li)[keep].tolist()
            n_pairs = len(idx_w)
            if n_pairs:
                sel = [outs[i] for i in idx_w] + [outs[i] for i in idx_l]
                lp, _ = seq_logp(model, sel, args.device)
                with torch.no_grad():
                    lp_ref, _ = seq_logp(ref, sel, args.device)
                d = (lp[:n_pairs] - lp_ref[:n_pairs]) - (lp[n_pairs:] - lp_ref[n_pairs:])
                loss_rl = -F.logsigmoid(args.beta * d).mean()
            else:
                loss_rl = torch.zeros((), device=args.device)
        X, Y, Wt = data.batch(256, args.device)
        loss_sft = weighted_loss(model, X, Y, Wt)
        loss = loss_rl + args.sft * loss_sft
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        m = 0.95 if stats else 0.0
        cur = {"reward": R.mean().item(), "loss_rl": float(loss_rl.detach()), "loss_sft": loss_sft.item(),
               "pairs": n_pairs, "reward_min_q": Rg.min(1).values.mean().item()}
        stats = {k: m * stats.get(k, v) + (1 - m) * v for k, v in cur.items()}

    model.load_state_dict(torch.load(os.path.join(args.out, "best.pt"))["model"])
    export_bin(model, os.path.join(args.out, "model.bin"))
    print("done; best", best)


if __name__ == "__main__":
    main()
