#!/usr/bin/env python3
"""Second-pass verification of generated data with a (stronger) ollama model.

The small generator is fast and diverse but sometimes (a) drifts a question
into a neighbouring intent and (b) garbles a fact while rewording an answer.
This pass fixes both:

  * questions: each batch is labelled with the best-matching intent id among
    the category's intents, or "other". Questions are moved to the intent the
    verifier chooses; "other" questions are dropped.
  * answers: each answer is checked against the intent's facts; answers with
    unsupported or wrong claims, or broken grammar, are dropped.

Results are written back into each intent file under "verified_*" keys, so
generation and verification can be re-run independently.

  python verify.py --categories categories.yaml --facts facts.yaml \
      --gen /media/NG/copperpilot-slm/data/gen_v1 --model qwen3.5:9b --hosts ...
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import itertools
import json
import threading
import time
from pathlib import Path

import requests
import yaml

from generate import facts_for

LABELS_SCHEMA = {"type": "object", "properties": {"labels": {"type": "array", "items": {"type": "string"}}},
                 "required": ["labels"]}
VERDICT_SCHEMA = {"type": "object", "properties": {"ok": {"type": "array", "items": {"type": "boolean"}}},
                  "required": ["ok"]}


def chat(host, model, prompt, schema, timeout=300):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "think": False, "format": schema, "options": {"temperature": 0, "num_predict": 1200}}
    for attempt in range(3):
        try:
            r = requests.post(f"{host}/api/chat", json=body, timeout=timeout)
            r.raise_for_status()
            return json.loads(r.json()["message"]["content"])
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2)
    print("  ! verify call failed:", last)
    return None


def q_prompt(cat, intents, questions):
    menu = "\n".join(f"- {i['id']}: {i['description']}" for i in intents)
    qs = "\n".join(f"{k + 1}. {q}" for k, q in enumerate(questions))
    return f"""A tiny chatbot answers questions about CopperPilot (an AI hardware engineer / PCB design agent).
Topic: {cat['id']} - {cat['description']}.
Possible intents:
{menu}
- other: does not clearly fit any intent above (or belongs to a different topic)

Label each user message with the single best intent id. Messages are short and may contain typos.
Messages:
{qs}

Return JSON {{"labels": [...]}} with exactly {len(questions)} labels, in order."""


def a_prompt(intent, facts_text, answers):
    ans = "\n".join(f"{k + 1}. {a}" for k, a in enumerate(answers))
    return f"""Check replies written for CopperPilot's assistant (it speaks as CopperPilot, "I").
User intent: {intent['description']}
FACTS (ground truth):
{facts_text}

Replies:
{ans}

For each reply answer true only if ALL of these hold: every claim is supported by the FACTS (no wrong
or invented details, nothing distorted), it actually answers the intent, and it is fluent English.
Return JSON {{"ok": [...]}} with exactly {len(answers)} booleans, in order."""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--categories", required=True)
    ap.add_argument("--facts", required=True)
    ap.add_argument("--gen", required=True)
    ap.add_argument("--model", default="qwen3.5:9b")
    ap.add_argument("--hosts", default="http://127.0.0.1:11434")
    ap.add_argument("--batch", type=int, default=25)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    cats = yaml.safe_load(open(args.categories))
    facts = yaml.safe_load(open(args.facts))
    gen = Path(args.gen) / "intents"
    hosts = itertools.cycle(args.hosts.split(","))
    lock = threading.Lock()

    def host():
        with lock:
            return next(hosts)

    jobs = []  # (kind, cat, intent, path, items)
    for cat in cats["categories"]:
        for intent in cat["intents"]:
            p = gen / f"{cat['id']}__{intent['id']}.json"
            if not p.exists():
                continue
            d = json.loads(p.read_text())
            if "verified_questions" in d and not args.force:
                continue
            jobs.append((cat, intent, p, d))
    print(f"verifying {len(jobs)} intents with {args.model}")

    def run(job):
        cat, intent, p, d = job
        qs = [q["q"] for q in d["questions"]]
        labels = []
        for k in range(0, len(qs), args.batch):
            chunk = qs[k:k + args.batch]
            res = chat(host(), args.model, q_prompt(cat, cat["intents"], chunk), LABELS_SCHEMA)
            lab = (res or {}).get("labels", [])
            if len(lab) != len(chunk):  # misaligned -> keep as original intent only if seed
                lab = [intent["id"] if d["questions"][k + j]["src"] == "seed" else "other"
                       for j in range(len(chunk))]
            labels += lab
        for q, lab in zip(d["questions"], labels):
            if q["src"] == "seed":
                lab = intent["id"]  # seeds are hand-written: trust them
            q["label"] = lab
        ft = facts_for(intent, facts)
        ans = [a["a"] for a in d["answers"]]
        oks = []
        for k in range(0, len(ans), 12):
            chunk = ans[k:k + 12]
            res = chat(host(), args.model, a_prompt(intent, ft, chunk), VERDICT_SCHEMA)
            ok = (res or {}).get("ok", [])
            if len(ok) != len(chunk):
                ok = [False] * len(chunk)
            oks += ok
        for a, ok in zip(d["answers"], oks):
            a["ok"] = bool(ok) or a["src"] == "canonical"
        d["verified_questions"] = True
        d["verifier"] = args.model
        p.write_text(json.dumps(d, indent=1, ensure_ascii=False))
        n_keep = sum(q["label"] == intent["id"] for q in d["questions"])
        n_move = sum(q["label"] not in (intent["id"], "other") for q in d["questions"])
        n_ok = sum(a["ok"] for a in d["answers"])
        return f"{cat['id']}/{intent['id']}: q keep {n_keep} move {n_move} drop " \
               f"{len(qs) - n_keep - n_move} | a ok {n_ok}/{len(ans)}"

    t0 = time.time()
    with cf.ThreadPoolExecutor(len(set(args.hosts.split(",")))) as ex:
        for k, msg in enumerate(ex.map(run, jobs), 1):
            print(f"[{k}/{len(jobs)}] {msg} | {(time.time() - t0) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
