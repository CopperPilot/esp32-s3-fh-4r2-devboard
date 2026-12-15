"""CopperPilot SLM chat rubric (v2, written after the chat study of the supervised model).

Scores one reply to one short product question on a 0..1 scale. The same rubric
is used (a) to evaluate checkpoints and (b) as the reward in RL fine-tuning.

What the chat study showed: replies of the supervised model are fluent and stop
cleanly; the real failure is a confident, well-formed answer to the WRONG question
("is this free" -> a description of the dev board). For a product assistant that is
the worst outcome, worse than admitting "I'm not sure". The rubric therefore
grades the *outcome* first:

  correct    right topic, key facts present, wording grounded       -> up to 1.0
  fallback   honest "I'm not sure, email support@..." to a product
             question it should have known                            -> 0.35
  deflect    "I only know about CopperPilot" to a product question    -> 0.15
  wrong      clean answer to a different question                     -> ~0.05
  garbled    broken or invented wording                               -> ~0.0-0.3
  no stop    reply never ends                                         -> 0

Automatic criteria (cheap, deterministic, run on every sample):
  stop      the reply ends by itself (model emitted <s>)               [gate]
  intent    the reply's word 3-grams belong to this intent's references
            more than to any other intent's
  facts     share of the intent's key facts (must_include strings) present
  grounded  share of the reply's word 3-grams that occur in a reference
            answer for the intent: catches garbled / invented content
  form      starts with a capital/digit, ends with sentence punctuation,
            no immediately repeated words, <= 45 words

LLM-judge criterion (optional, cached by reply text; local ollama model):
  feel      "would a customer be happy with this reply?" 1-5

total = stop * (0.35 intent + 0.25 facts + 0.20 grounded + 0.05 form + 0.15 feel)
(without a judge the remaining weights are renormalised; fallback / deflect
replies get the fixed partial credit above instead)
"""
from __future__ import annotations

import json
import os
import re
import threading

W = {"intent": 0.35, "facts": 0.25, "grounded": 0.20, "form": 0.05, "feel": 0.15}
FALLBACK_CREDIT, DEFLECT_CREDIT = 0.35, 0.15
FALLBACK_INTENTS = ("unknown/unknown_product",)
DEFLECT_INTENTS = ("off_topic/unrelated", "off_topic/gibberish")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def _grams(s: str, n=3) -> list[str]:
    w = _norm(s).split()
    return [" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))]


class Rubric:
    def __init__(self, intents: dict, judge: "Judge | None" = None, equivalents: "dict | str | None" = "default"):
        self.intents = intents
        if equivalents == "default":
            equivalents = os.path.join(os.path.dirname(os.path.abspath(__file__)), "equivalents.yaml")
        if isinstance(equivalents, str):
            import yaml
            equivalents = yaml.safe_load(open(equivalents))
        self.also_ok = equivalents or {}
        self.judge = judge
        self.ref_grams = {k: set(g for a in v["answers"] for g in _grams(a)) for k, v in intents.items()}
        self.ref_words = {k: set(w for a in v["answers"] for w in _norm(a).split()) for k, v in intents.items()}
        self.gram_owner: dict[str, set] = {}
        for k, gs in self.ref_grams.items():
            for g in gs:
                self.gram_owner.setdefault(g, set()).add(k)

    def auto(self, key: str, text: str, stopped: bool) -> dict:
        """Score against the asked intent; if an acceptable sibling intent explains the reply better, use that."""
        best = self._auto(key, key, text, stopped)
        for alt in self.also_ok.get(key, []):
            if best["outcome"] == "correct":
                break
            cand = self._auto(alt, alt, text, stopped)
            if cand["outcome"] == "correct":
                best = cand
        return best

    def _auto(self, key: str, _asked: str, text: str, stopped: bool) -> dict:
        it = self.intents[key]
        t = _norm(text)
        words = t.split()
        must = it["must_include"]
        facts = sum(m.lower() in t for m in must) / len(must) if must else 1.0
        grams = _grams(text)
        if grams:
            grounded = sum(g in self.ref_grams[key] for g in grams) / len(grams)
        else:
            grounded = float(bool(words) and all(w in self.ref_words[key] for w in words))
        # intent: which intent owns most of the reply's 3-grams?
        votes: dict[str, int] = {}
        for g in grams:
            for o in self.gram_owner.get(g, ()):
                votes[o] = votes.get(o, 0) + 1
        top = max(votes.values()) if votes else 0
        owners = [o for o, c in votes.items() if c == top] if votes else []
        intent = float(key in owners)
        raw = text.strip()
        form = 0.0
        if raw:
            form += 0.3 * (raw[0].isupper() or raw[0].isdigit() or raw[0] == '"')
            form += 0.3 * (raw[-1] in ".!?\"")
            form += 0.2 * (not any(a == b for a, b in zip(words, words[1:])))
            form += 0.2 * (len(words) <= 45)
        # outcome label
        clean_other = bool(owners) and not intent and top >= 0.8 * max(1, len(grams))
        if not stopped:
            outcome = "nostop"
        elif intent and facts == 1.0 and grounded >= 0.9:
            outcome = "correct"
        elif clean_other and any(o in FALLBACK_INTENTS for o in owners):
            outcome = "fallback"
        elif clean_other and any(o in DEFLECT_INTENTS for o in owners):
            outcome = "deflect"
        elif clean_other:
            outcome = "wrong"
        else:
            outcome = "garbled"
        return {"stop": float(stopped), "intent": intent, "facts": facts, "grounded": grounded, "form": form,
                "outcome": outcome}

    def _total(self, s: dict, with_feel: bool) -> float:
        weights = dict(W)
        if not with_feel:
            weights.pop("feel")
        z = sum(weights.values())
        if s["outcome"] == "fallback":
            return FALLBACK_CREDIT
        if s["outcome"] == "deflect":
            return DEFLECT_CREDIT
        return s["stop"] * sum(weights[c] * s[c] for c in weights) / z

    def score_many(self, items, use_judge: bool = True) -> list[dict]:
        """items: (key, question, reply text, stopped). The judge is only asked about replies the
        automatic checks did not already fail (wrong-topic / never-ending replies get feel = 0),
        which keeps the number of distinct judged replies small and the cache effective."""
        out = [self.auto(k, t, st) for k, q, t, st in items]
        judged = self.judge is not None and use_judge
        if judged:
            need = [i for i, s in enumerate(out) if s["outcome"] not in ("wrong", "nostop")]
            feels = self.judge.feel_many([(items[i][0], items[i][1], items[i][2]) for i in need])
            for s in out:
                s["feel"] = 0.0
            for i, f in zip(need, feels):
                out[i]["feel"] = f
        for s in out:
            s["total"] = self._total(s, judged)
        return out

    def score(self, key: str, question: str, text: str, stopped: bool, use_judge: bool = True) -> dict:
        return self.score_many([(key, question, text, stopped)], use_judge)[0]


OUTCOMES = ["correct", "fallback", "deflect", "wrong", "garbled", "nostop"]


class Judge:
    """Local LLM judge (ollama). Replies of a tiny model repeat a lot, so scores are
    cached by (intent, reply) on disk; RL only pays for replies it has never seen."""

    PROMPT = """You grade replies from a tiny on-device assistant for CopperPilot (an AI hardware engineer:
an AI agent for PCB and hardware design). Users type very short questions on a touchscreen.

Customer asked: "{q}"
What the customer wants to know: {desc}
A correct reference reply: "{ref}"

Assistant replied: "{a}"

Rate the reply from 1 to 5:
5 = correct, directly answers the question, natural and friendly, complete sentences
4 = correct and useful, slightly awkward wording
3 = mostly right but with a noticeable flaw (odd grammar, missing key detail, cut off)
2 = confusing, partly wrong, or mixes in unrelated facts
1 = wrong, nonsense, or answers a different question
Return JSON {{"score": <1-5>}}."""

    def __init__(self, intents: dict, descriptions: dict, model="qwen3.5:4b",
                 hosts=("http://127.0.0.1:11434",), cache_path=""):
        import itertools
        self.intents, self.desc, self.model = intents, descriptions, model
        self.hosts = itertools.cycle(hosts)
        self.n_hosts = len(hosts)
        self.cache_path = cache_path
        self.cache = json.load(open(cache_path)) if cache_path and os.path.exists(cache_path) else {}
        self.lock = threading.Lock()
        self.calls = 0

    def _ask(self, key, q, a) -> float:
        import requests
        with self.lock:
            host = next(self.hosts)
        body = {"model": self.model, "stream": False, "think": False,
                "format": {"type": "object", "properties": {"score": {"type": "integer"}}, "required": ["score"]},
                "options": {"temperature": 0, "num_predict": 20},
                "messages": [{"role": "user", "content": self.PROMPT.format(
                    q=q, desc=self.desc.get(key, key), ref=self.intents[key]["answers"][0], a=a)}]}
        for _ in range(3):
            try:
                r = requests.post(f"{host}/api/chat", json=body, timeout=120).json()
                return (min(5, max(1, int(json.loads(r["message"]["content"])["score"]))) - 1) / 4
            except Exception:  # noqa: BLE001
                continue
        return 0.5

    def feel(self, key, q, a) -> float:
        return self.feel_many([(key, q, a)])[0]

    def feel_many(self, items) -> list[float]:
        """items: (key, question, reply). Cached by (key, reply); the question only matters within an intent."""
        import concurrent.futures as cf
        todo = {}
        for key, q, a in items:
            ck = f"{key}||{a}"
            if ck not in self.cache and ck not in todo:
                todo[ck] = (key, q, a)
        if todo:
            with cf.ThreadPoolExecutor(self.n_hosts) as ex:
                res = list(ex.map(lambda v: self._ask(*v), todo.values()))
            with self.lock:
                self.calls += len(todo)
                for ck, r in zip(todo, res):
                    self.cache[ck] = r
        return [self.cache[f"{key}||{a}"] for key, q, a in items]

    def save(self):
        if self.cache_path:
            json.dump(self.cache, open(self.cache_path, "w"))
