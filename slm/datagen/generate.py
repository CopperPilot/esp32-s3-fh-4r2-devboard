#!/usr/bin/env python3
"""CopperPilot SLM dataset generator.

Reads a categories YAML (categories -> intents, each intent grounded in facts
from a facts YAML) and uses LLM "sub-agents" (local ollama models, or the
Claude CLI) to expand every intent into:

  * many short user queries (the ESP32 touchscreen style: "cli?", "price",
    "who made u", typos, fragments, plus some full questions), and
  * several answer rewordings that must keep the canonical facts verbatim.

Generated answers are validated against the facts (required substrings,
no numbers that are not in the facts, no prices, no foreign URLs, length).
Rejected items are kept with a reason so the report can show what was cut.

One worker pool runs per backend host, so two ollama servers (one per GPU)
are used in parallel. The run is resumable: finished intents are skipped.

Example:
  python generate.py --categories categories.yaml --facts facts.yaml \
      --out /media/NG/copperpilot-slm/data/gen_v1 \
      --ollama-model qwen3.5:4b \
      --ollama-hosts http://127.0.0.1:11434,http://127.0.0.1:11435
  # or use Claude as the generator:
  python generate.py ... --backend claude --claude-path ~/.local/bin/claude \
      --claude-model haiku
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import itertools
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests
import yaml

# --------------------------------------------------------------------------
# backends
# --------------------------------------------------------------------------

LIST_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {"type": "string"}}},
    "required": ["items"],
}


class OllamaBackend:
    def __init__(self, model: str, hosts: list[str], timeout: int = 300):
        self.model = model
        self.hosts = hosts
        self.timeout = timeout
        self.stats = {"calls": 0, "tokens": 0, "seconds": 0.0, "errors": 0}
        self._lock = threading.Lock()

    def complete_list(self, prompt: str, host: str, temperature: float, seed: int) -> list[str]:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "think": False,
            "format": LIST_SCHEMA,
            "options": {"temperature": temperature, "seed": seed, "num_predict": 1500},
        }
        t0 = time.time()
        for attempt in range(3):
            try:
                r = requests.post(f"{host}/api/chat", json=body, timeout=self.timeout)
                r.raise_for_status()
                j = r.json()
                items = json.loads(j["message"]["content"]).get("items", [])
                with self._lock:
                    self.stats["calls"] += 1
                    self.stats["tokens"] += j.get("eval_count", 0)
                    self.stats["seconds"] += time.time() - t0
                return [s for s in items if isinstance(s, str)]
            except Exception as e:  # noqa: BLE001
                with self._lock:
                    self.stats["errors"] += 1
                last = e
                time.sleep(2 * (attempt + 1))
        print(f"  ! ollama call failed: {last}", file=sys.stderr)
        return []


class ClaudeBackend:
    """Uses the Claude Code CLI in print mode (`claude -p`)."""

    def __init__(self, claude_path: str, model: str, timeout: int = 300):
        self.claude_path = os.path.expanduser(claude_path)
        self.model = model
        self.timeout = timeout
        self.hosts = ["claude"] * 4  # 4 concurrent CLI processes
        self.stats = {"calls": 0, "tokens": 0, "seconds": 0.0, "errors": 0}
        self._lock = threading.Lock()

    def complete_list(self, prompt: str, host: str, temperature: float, seed: int) -> list[str]:
        prompt = prompt + '\n\nReply with ONLY a JSON object: {"items": [ ... ]}'
        t0 = time.time()
        for attempt in range(2):
            try:
                out = subprocess.run(
                    [self.claude_path, "-p", "--model", self.model, "--output-format", "text"],
                    input=prompt, capture_output=True, text=True, timeout=self.timeout,
                ).stdout
                m = re.search(r"\{.*\}", out, re.S)
                items = json.loads(m.group(0))["items"] if m else []
                with self._lock:
                    self.stats["calls"] += 1
                    self.stats["seconds"] += time.time() - t0
                return [s for s in items if isinstance(s, str)]
            except Exception as e:  # noqa: BLE001
                with self._lock:
                    self.stats["errors"] += 1
                last = e
        print(f"  ! claude call failed: {last}", file=sys.stderr)
        return []


# --------------------------------------------------------------------------
# prompts
# --------------------------------------------------------------------------

QUESTION_STYLES = [
    ("terse", "ultra short: 1-3 words, often a single keyword with or without '?', e.g. 'cli?', 'price', 'founders'"),
    ("lazy", "lazy chat-speak, all lowercase, no punctuation, abbreviations like u/ur/pls/wat, 2-6 words"),
    ("typo", "short queries (2-6 words) containing realistic typos or misspellings as if typed on a tiny touchscreen keyboard"),
    ("natural", "normal short questions a curious person would ask, 4-10 words, proper grammar"),
    ("persona", "questions phrased from a specific viewpoint (a student, an enterprise hardware lead, a startup founder, a software developer, an investor), 4-12 words"),
    ("indirect", "indirect or roundabout phrasings that do not reuse the obvious keywords, 3-10 words, still clearly asking the same thing"),
    ("keyword", "a keyword plus one or two modifier words, like a search query, 2-3 words, e.g. 'cli install', 'pricing info', 'founder names'"),
    ("yesno", "short yes/no or can/do/is questions, 3-7 words, e.g. 'do you have a cli', 'is there a free plan', 'can it route boards'"),
    ("spoken", "casual spoken-style requests, 4-9 words, e.g. 'hey can you tell me about pricing', 'i wanna know who made this'"),
]


def question_prompt(cat: dict, intent: dict, style: tuple[str, str], n: int, examples: list[str]) -> str:
    ex = "\n".join(f"- {e}" for e in examples[:8])
    sib = [i["description"] for i in cat["intents"] if i["id"] != intent["id"]]
    avoid = ("\nOther intents are handled separately, so do NOT write messages about:\n"
             + "\n".join(f"- {d}" for d in sib) + "\n") if sib else ""
    return f"""You are helping build training data for a tiny chatbot that answers questions about CopperPilot,
an AI hardware engineer (AI agent for PCB / electronics design). Users type on a small touchscreen.

Topic: {cat['id']} - {cat['description']}
Specific user intent: {intent['description']}

Example user messages for this intent:
{ex}
{avoid}
Write {n} NEW, DIFFERENT user messages with exactly this intent.
Style: {style[1]}.
Rules: every message must be answerable by the intent above (do not drift to other topics);
no numbering; vary wording a lot; maximum 80 characters each; do not include the answer.
Return JSON {{"items": [...]}}."""


def answer_prompt(intent: dict, facts_text: str, n: int) -> str:
    canon = "\n".join(f"- {a}" for a in intent["answers"])
    must = ", ".join(f'"{m}"' for m in intent.get("must_include", [])) or "(none)"
    return f"""You write replies for CopperPilot's tiny on-device assistant. It speaks in first person as
CopperPilot ("I'm CopperPilot, your AI hardware engineer"), friendly, confident, plain words, no emojis.

User intent: {intent['description']}

FACTS (the only facts you may use):
{facts_text}

Reference replies:
{canon}

Write {n} alternative replies to this intent. Each reply:
- 1 or 2 sentences, at most {intent.get('max_words', 40)} words;
- must contain these exact strings verbatim: {must};
- uses ONLY the facts above: no new numbers, names, prices, dates, URLs or claims;
- varies wording and sentence structure from the references.
Return JSON {{"items": [...]}}."""


# --------------------------------------------------------------------------
# validation
# --------------------------------------------------------------------------

NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
URL_RE = re.compile(r"(?:https?://|www\.)\S+|\b[a-z0-9-]+\.(?:com|ai|io|org|net|dev)\b", re.I)


def norm_q(q: str) -> str:
    return re.sub(r"\s+", " ", q.strip().strip('"').strip()).strip()


def q_key(q: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", q.lower()).strip()


def validate_question(q: str) -> str | None:
    if not q or len(q) > 80:
        return "length"
    if not q.isascii():
        return "non_ascii"
    if not re.search(r"[a-zA-Z]", q):
        return "no_letters"
    if "\n" in q:
        return "newline"
    return None


def validate_answer(a: str, intent: dict, facts_text: str, global_rules: dict) -> str | None:
    words = len(a.split())
    if words > intent.get("max_words", global_rules.get("max_words", 40)) + 5:
        return "too_long"
    if words < 3:
        return "too_short"
    low = a.lower()
    for m in intent.get("must_include", []):
        if m.lower() not in low:
            return f"missing:{m}"
    if global_rules.get("ascii_only") and not a.isascii():
        return "non_ascii"
    allow = set(intent.get("allow", []))
    for f in global_rules.get("forbidden", []) + intent.get("forbidden", []):
        if f in allow:
            continue
        if re.search(f, a, re.I):
            return f"forbidden:{f}"
    allowed_nums = set(NUM_RE.findall(facts_text + " " + " ".join(intent["answers"])))
    for num in NUM_RE.findall(a):
        if num not in allowed_nums:
            return f"new_number:{num}"
    allowed_urls = set(u.lower() for u in global_rules.get("allowed_urls", []))
    for u in URL_RE.findall(a):
        if u.lower().rstrip(".,)") not in allowed_urls:
            return f"url:{u}"
    if "\n" in a.strip():
        return "newline"
    return None


# --------------------------------------------------------------------------
# facts
# --------------------------------------------------------------------------

def lookup(facts: dict, dotted: str):
    cur = facts
    for part in dotted.split("."):
        cur = cur[part]
    return cur


def facts_for(intent: dict, facts: dict) -> str:
    lines = []
    for ref in intent.get("facts", []):
        val = lookup(facts, ref)
        if isinstance(val, (dict, list)):
            val = yaml.safe_dump(val, sort_keys=False, allow_unicode=True).strip()
        lines.append(f"[{ref}] {val}")
    return "\n".join(lines) or "(no extra facts; use the reference replies)"


# --------------------------------------------------------------------------
# main generation
# --------------------------------------------------------------------------

def gen_intent(backend, host_cycle, cat, intent, facts, rules, args, lock, existing=None):
    rng = random.Random(hash(intent["id"]) & 0xFFFFFFFF)
    facts_text = facts_for(intent, facts)
    n_q_target = int(intent.get("n_questions", cat.get("n_questions", args.questions_per_intent)) * args.scale)
    n_a_target = int(intent.get("n_answers", cat.get("n_answers", args.answers_per_intent)) * max(1.0, args.scale ** 0.5))
    seeds = intent["questions"]

    questions = {q_key(s): {"q": s, "src": "seed"} for s in seeds}
    for q in (existing or {}).get("questions", []):      # top-up mode: keep what a previous run produced
        if q["src"] != "seed":
            questions.setdefault(q_key(q["q"]), q)
    q_rejects = []
    rounds = 0
    while len(questions) < n_q_target and rounds < args.max_rounds:
        style = QUESTION_STYLES[(rounds + len(questions)) % len(QUESTION_STYLES)]
        with lock:
            host = next(host_cycle)
        examples = rng.sample(seeds, min(len(seeds), 6)) + rng.sample(
            [v["q"] for v in questions.values()], min(len(questions), 4))
        got = backend.complete_list(question_prompt(cat, intent, style, args.batch, examples),
                                    host, temperature=1.0, seed=rng.randint(0, 2**31))
        for q in got:
            q = norm_q(q)
            why = validate_question(q)
            if why:
                q_rejects.append({"q": q, "why": why})
                continue
            k = q_key(q)
            if k and k not in questions:
                questions[k] = {"q": q, "src": f"llm:{style[0]}"}
        rounds += 1

    answers = {a: {"a": a, "src": "canonical"} for a in intent["answers"]}
    a_rejects = []
    rounds = 0
    while len(answers) < n_a_target and rounds < args.max_rounds:
        with lock:
            host = next(host_cycle)
        got = backend.complete_list(answer_prompt(intent, facts_text, args.batch // 2), host,
                                    temperature=0.8, seed=rng.randint(0, 2**31))
        for a in got:
            a = " ".join(a.split())
            why = validate_answer(a, intent, facts_text, rules)
            if why:
                a_rejects.append({"a": a, "why": why})
            elif a not in answers:
                answers[a] = {"a": a, "src": "llm"}
        rounds += 1

    return {
        "category": cat["id"], "intent": intent["id"], "description": intent["description"],
        "questions": list(questions.values()), "answers": list(answers.values()),
        "question_rejects": q_rejects, "answer_rejects": a_rejects,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--categories", required=True)
    ap.add_argument("--facts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--backend", choices=["ollama", "claude"], default="ollama")
    ap.add_argument("--ollama-model", default="qwen3.5:4b")
    ap.add_argument("--ollama-hosts", default="http://127.0.0.1:11434,http://127.0.0.1:11435")
    ap.add_argument("--claude-path", default=os.path.expanduser("~/.local/bin/claude"))
    ap.add_argument("--claude-model", default="haiku")
    ap.add_argument("--workers-per-host", type=int, default=4)
    ap.add_argument("--questions-per-intent", type=int, default=120)
    ap.add_argument("--answers-per-intent", type=int, default=0,
                    help="LLM answer rewordings per intent; 0 = keep only the hand-written answers (recommended: "
                         "small generators garble facts when rewording)")
    ap.add_argument("--batch", type=int, default=20, help="items requested per LLM call")
    ap.add_argument("--max-rounds", type=int, default=20)
    ap.add_argument("--scale", type=float, default=1.0, help="multiply per-intent targets")
    ap.add_argument("--only", default="", help="comma-separated category ids to (re)generate")
    ap.add_argument("--force", action="store_true", help="regenerate finished intents")
    ap.add_argument("--top-up", action="store_true", help="keep existing questions and generate up to the new target")
    args = ap.parse_args()

    cats = yaml.safe_load(open(args.categories))
    facts = yaml.safe_load(open(args.facts))
    rules = cats.get("rules", {})
    out = Path(args.out)
    (out / "intents").mkdir(parents=True, exist_ok=True)

    if args.backend == "ollama":
        backend = OllamaBackend(args.ollama_model, args.ollama_hosts.split(","))
    else:
        backend = ClaudeBackend(args.claude_path, args.claude_model)
    host_cycle = itertools.cycle(backend.hosts)
    lock = threading.Lock()
    only = set(filter(None, args.only.split(",")))

    jobs = []
    for cat in cats["categories"]:
        if only and cat["id"] not in only:
            continue
        for intent in cat["intents"]:
            path = out / "intents" / f"{cat['id']}__{intent['id']}.json"
            existing = None
            if path.exists() and not args.force:
                if not args.top_up:
                    continue
                existing = json.loads(path.read_text())
            jobs.append((cat, intent, path, existing))
    print(f"{len(jobs)} intents to generate with {args.backend} "
          f"({args.ollama_model if args.backend == 'ollama' else args.claude_model})")

    t0 = time.time()
    n_workers = len(set(backend.hosts)) * args.workers_per_host if args.backend == "ollama" else len(backend.hosts)
    with cf.ThreadPoolExecutor(n_workers) as ex:
        futs = {ex.submit(gen_intent, backend, host_cycle, c, i, facts, rules, args, lock, e): (c, i, p)
                for c, i, p, e in jobs}
        for k, fut in enumerate(cf.as_completed(futs), 1):
            c, i, p = futs[fut]
            res = fut.result()
            p.write_text(json.dumps(res, indent=1, ensure_ascii=False))
            el = time.time() - t0
            print(f"[{k}/{len(jobs)}] {c['id']}/{i['id']}: {len(res['questions'])} q, "
                  f"{len(res['answers'])} a, rej {len(res['question_rejects'])}q/{len(res['answer_rejects'])}a "
                  f"| {el/60:.1f} min, {backend.stats['tokens']/max(el,1):.0f} tok/s", flush=True)

    meta = {"backend": args.backend,
            "model": args.ollama_model if args.backend == "ollama" else args.claude_model,
            "args": vars(args), "stats": backend.stats, "elapsed_s": time.time() - t0}
    (out / "gen_meta.json").write_text(json.dumps(meta, indent=1))
    print("done", json.dumps(backend.stats))


if __name__ == "__main__":
    main()
