#!/usr/bin/env python3
"""Turn generated intents into a balanced train/val dataset + distribution stats.

Input : <gen>/intents/*.json (from generate.py), categories.yaml
Output: <out>/dataset.json   {"intents": {key: {category, weight, answers, train_q, val_q}}}
        <out>/stats.json     per-category / per-intent counts, length histograms, sources
        <out>/corpus.txt     plain text for tokenizer training

Design notes
  * A question that shows up under two intents is ambiguous. Hand-written seeds win;
    otherwise the duplicate is dropped from every intent (conflict resolution).
  * Split is by *question*: 10% of the LLM-written questions of each intent are held
    out as val, so val measures generalisation to unseen phrasings. Seeds stay in train.
  * Answers: canonical answers + up to --max-answers LLM rewordings. Few answer
    variants per intent keeps the target distribution sharp for a ~300K param model.
  * Balancing is done at sampling time by the trainer: intent probability is
    category weight / number of intents in the category, not raw question counts.
"""
from __future__ import annotations

import argparse
import collections
import json
import random
import re
from pathlib import Path

import yaml

FLUFF = re.compile(r"^(hello|hi|hey)\b|as your ai hardware engineer, i know|i'm copperpilot here", re.I)


def q_key(q: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", q.lower()).strip()


def pick_answers(d: dict, intent: dict, max_answers: int) -> list[str]:
    canon = [a["a"] for a in d["answers"] if a["src"] == "canonical"]
    # prefer the intent's current canonical answers (yaml may have been edited since generation)
    canon = list(dict.fromkeys(intent["answers"] + [a for a in canon if a in intent["answers"]]))
    llm = [a["a"] for a in d["answers"] if a["src"] == "llm" and not FLUFF.search(a["a"])]
    # normalise quotes so commands always look the same
    llm = [a.replace("'pip", '"pip').replace("cli'", 'cli"') for a in llm]
    ref_len = sum(len(a.split()) for a in canon) / len(canon)
    llm = [a for a in llm if 0.5 * ref_len <= len(a.split()) <= 1.4 * ref_len + 4]
    llm.sort(key=lambda a: abs(len(a.split()) - ref_len))
    return canon + (llm[:max(0, max_answers - len(canon))] if max_answers else [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--categories", required=True)
    ap.add_argument("--gen", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-answers", type=int, default=0,
                    help="max answers per intent incl. LLM rewordings; 0 = hand-written canonical answers only")
    ap.add_argument("--val-frac", type=float, default=0.1)
    ap.add_argument("--rl-frac", type=float, default=0.0, help="share of generated questions reserved for RL")
    ap.add_argument("--answers-override", default="", help="json {intent_key: [answers]} from manual review")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    cats = yaml.safe_load(open(args.categories))
    override = json.load(open(args.answers_override)) if args.answers_override else {}
    gen = Path(args.gen) / "intents"
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    raw = {}
    for cat in cats["categories"]:
        for intent in cat["intents"]:
            key = f"{cat['id']}/{intent['id']}"
            d = json.loads((gen / f"{cat['id']}__{intent['id']}.json").read_text())
            raw[key] = (cat, intent, d)

    # ---- conflict resolution across intents
    owners = collections.defaultdict(list)
    for key, (cat, intent, d) in raw.items():
        for q in d["questions"]:
            owners[q_key(q["q"])].append((key, q["src"] == "seed"))
    n_conflict = 0
    dataset, stats = {}, {"intents": {}, "categories": {}}
    for key, (cat, intent, d) in raw.items():
        qs, seen = [], set()
        for q in d["questions"]:
            k = q_key(q["q"])
            if not k or k in seen:
                continue
            seen.add(k)
            own = owners[k]
            if len({o[0] for o in own}) > 1:
                seed_owners = [o[0] for o in own if o[1]]
                if not (q["src"] == "seed" and seed_owners and seed_owners[0] == key):
                    n_conflict += 1
                    continue
            qs.append(q)
        seeds = [q["q"] for q in qs if q["src"] == "seed"]
        llm = [q for q in qs if q["src"] != "seed"]
        rng.shuffle(llm)
        n_val = max(3, int(len(llm) * args.val_frac))
        val_q = [q["q"] for q in llm[:n_val]]
        n_rl = int(len(llm) * args.rl_frac)
        rl_q = [q["q"] for q in llm[n_val:n_val + n_rl]]   # never used for supervised training
        train_q = seeds + [q["q"] for q in llm[n_val + n_rl:]]
        answers = override.get(key) or pick_answers(d, intent, args.max_answers)
        n_int = len(cat["intents"])
        dataset[key] = {"category": cat["id"], "intent": intent["id"],
                        "weight": cat.get("weight", 1.0) / n_int,
                        "must_include": intent.get("must_include", []),
                        "answers": answers, "seeds": seeds, "train_q": train_q, "val_q": val_q, "rl_q": rl_q}
        src = collections.Counter(q["src"] for q in qs)
        stats["intents"][key] = {
            "category": cat["id"], "n_train_q": len(train_q), "n_val_q": len(val_q), "n_rl_q": len(rl_q),
            "n_answers": len(answers), "sources": dict(src),
            "q_rejects": len(d["question_rejects"]), "a_rejects": len(d["answer_rejects"]),
            "a_reject_reasons": dict(collections.Counter(r["why"].split(":")[0] for r in d["answer_rejects"])),
            "q_words": [len(q["q"].split()) for q in qs],
            "a_words": [len(a.split()) for a in answers],
        }

    tot_w = sum(v["weight"] for v in dataset.values())
    for key, v in dataset.items():
        c = stats["categories"].setdefault(v["category"], {"intents": 0, "train_q": 0, "val_q": 0,
                                                             "answers": 0, "sample_share": 0.0})
        c["intents"] += 1
        c["train_q"] += len(v["train_q"])
        c["val_q"] += len(v["val_q"])
        c["answers"] += len(v["answers"])
        c["sample_share"] += v["weight"] / tot_w
    stats["totals"] = {
        "intents": len(dataset), "categories": len(stats["categories"]),
        "train_q": sum(len(v["train_q"]) for v in dataset.values()),
        "val_q": sum(len(v["val_q"]) for v in dataset.values()),
        "answers": sum(len(v["answers"]) for v in dataset.values()),
        "conflicts_dropped": n_conflict,
    }
    (out / "dataset.json").write_text(json.dumps({"intents": dataset}, indent=1, ensure_ascii=False))
    (out / "stats.json").write_text(json.dumps(stats))
    with open(out / "corpus.txt", "w") as f:
        for v in dataset.values():
            for q in v["train_q"]:
                f.write(q + "\n")
            for a in v["answers"]:
                for _ in range(max(1, len(v["train_q"]) // max(1, len(v["answers"])))):
                    f.write(a + "\n")
    print(json.dumps(stats["totals"], indent=1))
    for c, s in stats["categories"].items():
        print(f"{c:22s} intents {s['intents']:2d}  train_q {s['train_q']:5d}  val_q {s['val_q']:4d}  "
              f"answers {s['answers']:3d}  share {100 * s['sample_share']:.1f}%")


if __name__ == "__main__":
    main()
