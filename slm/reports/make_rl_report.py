#!/usr/bin/env python3
"""Rubric + RL report: make_rl_report.py <runs_dir> <out.html> <base_run> <final_run> name=label ..."""
import json, os, sys
from viz import *

runs, out, base, final = sys.argv[1:5]
groups = {}                                  # "group title:run=label" arguments
for a in sys.argv[5:]:
    g, rest = a.rsplit(":", 1)
    groups.setdefault(g, []).append(rest.split("=", 1))
exps = [e for g in groups.values() for e in g]
OUT = ["correct", "fallback", "deflect", "wrong", "garbled", "nostop"]


def log(name):
    return [json.loads(l) for l in open(os.path.join(runs, name, "log.jsonl"))]


def rub(name):
    return json.load(open(os.path.join(runs, name, "rubric.json")))


b = []
b.append("<h2>The rubric</h2><p>Written after chatting with the supervised model. Its replies were already fluent and always "
         "stopped; the failure that matters for a product assistant is a confident answer to the <b>wrong question</b>. "
         "The rubric therefore grades the outcome first, then the details.</p>")
b.append(table(["outcome", "what it means", "score"], [
    ["correct", "right topic (or a hand-reviewed acceptable sibling answer), all key facts present, wording grounded", "up to 1.0"],
    ["fallback", "honest \"I'm not sure, email support@copperpilot.ai\" to a product question it should know", "0.35"],
    ["deflect", "\"I only know about CopperPilot\" to a product question", "0.15"],
    ["wrong", "clean answer to a different question", "about 0.05"],
    ["garbled", "broken or invented wording", "0.0 to 0.3"],
    ["no stop", "reply never ends (the device would print until the token limit)", "0"]]))
b.append(table(["criterion", "weight", "how it is measured"], [
    ["stop", "gate", "the model emitted the end token by itself"],
    ["intent", "0.35", "the reply's word 3-grams belong to this intent's reference answers more than to any other intent's"],
    ["facts", "0.25", "share of the intent's key facts present (exact strings such as \"pip install copper-pilot-cli\", \"Neon Fund\")"],
    ["grounded", "0.20", "share of the reply's 3-grams found in a reference answer: catches garbled or invented text"],
    ["form", "0.05", "capitalised start, sentence-final punctuation, no stutter, at most 45 words"],
    ["feel (LLM judge)", "0.15", "qwen3.5:4b rates 1 to 5: correct, helpful, natural. Cached by reply; only asked about replies the "
                                  "automatic checks did not already fail"]], ()))
b.append("<p>Every checkpoint is scored twice: greedy, and with the firmware's sampler (temperature 1.0, top-p 0.9, several "
         "samples per question). <b>always correct</b> is the share of questions whose sampled replies were all correct.</p>")

cal = json.load(open(os.path.join(runs, "judge_calibration.json")))
b.append("<h2>Is a 4B local model a usable judge?</h2><p>Before trusting it, the judge graded 1,004 replies whose outcome the "
         "automatic checks had already labelled, plus 120 deliberately broken replies (reference answers cut in half or with "
         "shuffled words).</p>")
order = [k for k in ["correct", "synthetic_broken", "fallback", "wrong", "deflect", "garbled"] if k in cal]
b.append(hbar("Mean judge score (1 to 5) by automatic outcome", "The judge separates correct from wrong replies well. It is lenient on broken "
              "wording (mostly 3s), so the grounded and form checks stay in the rubric.", [f"{k} (n={len(cal[k])})" for k in order],
              [sum(cal[k]) / len(cal[k]) for k in order], fmt="{:.2f}", vmax=5.4))
b.append(table(["outcome", "n", "mean", "share scored 4 or 5"],
               [[k, len(cal[k]), f"{sum(cal[k]) / len(cal[k]):.2f}", f"{100 * sum(v >= 3.5 for v in cal[k]) / len(cal[k]):.0f}%"] for k in order], (1, 2, 3)))

b.append("<h2>RL experiments</h2><p>All start from the final supervised model. Each step samples 96 questions (50 to 70% from a pool of "
         "4.6K generated questions that supervised training never saw) and 6 replies per question with the firmware sampler, scores "
         "every reply with the rubric, and updates the model. A supervised anchor loss (weight 0.5) keeps the reference answers "
         "in place.</p>")
def meta(n):
    m = json.load(open(os.path.join(runs, n, "run.json")))
    explore = "none"
    if m.get("inject_fallback"):
        explore = "fallback candidate, " + ("clipped advantage-weighted" if m.get("fallback_mode") == "awr" else "ordinary group member")
    return [{"grpo": "policy gradient, per-question baseline (GRPO-style)", "dpo": "DPO, best vs worst reply, frozen supervised reference"}[m["algo"]],
            "rubric + LLM judge" if m["judge"] else "automatic rubric", explore,
            f"{100 * m.get('p_seed', 0):.0f}%", m["lr"]]


for g, es in groups.items():
    b.append(f"<h3>{esc(g)}</h3>")
    b.append(table(["experiment", "update rule", "reward", "guided exploration", "rollouts on seed questions", "lr"],
                   [[l] + meta(n) for n, l in es], (4, 5)))
    b.append(line("Val rubric total at temperature 1.0", "Held-out phrasings, 3 samples each; automatic rubric so all runs compare. Fixed axis 0.70 to 0.82; differences under about 0.01 are noise.",
                  {l: [(r["iter"], r["val_t1"]["total"]) for r in log(n)] for n, l in es}, xlabel="RL iteration", fmt="{:.2f}",
                  ymin=0.70, ymax=0.82))
    b.append(line("Wrong-topic replies on val at temperature 1.0 (share)", "Lower is better.",
                  {l: [(r["iter"], r["val_t1"]["wrong"]) for r in log(n)] for n, l in es}, xlabel="RL iteration", fmt="{:.2f}",
                  ymin=0.14, ymax=0.28))
    if any(json.load(open(os.path.join(runs, n, "run.json"))).get("inject_fallback") for n, _ in es):
        b.append(line("Honest fallbacks on val at temperature 1.0 (share)", "The supervised model almost never says \"I'm not sure\".",
                      {l: [(r["iter"], r["val_t1"]["fallback"]) for r in log(n)] for n, l in es}, xlabel="RL iteration", fmt="{:.2f}",
                  ymin=0.0, ymax=0.08))
rows = []
for n, l in [(base, "supervised (start)")] + exps:
    L = log(n) if n != base else None
    if L:
        best = max(L, key=lambda r: r["val_t1"]["total"] + r["golden_t1"]["total"] + 10 * r.get("seed_t1", {}).get("correct", 0))
        rows.append([l, best["iter"], f"{best['val_t1']['total']:.3f}", f"{best['val_t1']['wrong']:.3f}", f"{best['val_t1']['fallback']:.3f}",
                     f"{best['val_t1']['always_correct']:.3f}", f"{best['golden_t1']['total']:.3f}", f"{best['golden_greedy']['total']:.3f}",
                     best["judge_calls"]])
    else:
        z = log(exps[0][0])[0]
        rows.append([l, 0, f"{z['val_t1']['total']:.3f}", f"{z['val_t1']['wrong']:.3f}", f"{z['val_t1']['fallback']:.3f}",
                     f"{z['val_t1']['always_correct']:.3f}", f"{z['golden_t1']['total']:.3f}", f"{z['golden_greedy']['total']:.3f}", 0])
b.append("<h3>Best checkpoint of each experiment</h3>" + table(
    ["experiment", "iter", "val T=1 total", "val wrong", "val fallback", "val always correct", "golden T=1", "golden greedy", "judge calls"],
    rows, tuple(range(1, 9))))

b.append("<h2>Supervised vs final model</h2>")
rub = lambda name: json.load(open(os.path.join(runs, name, "rubric_judge.json")))
rb, rf = rub(base), rub(final)
rows = []
for s in ("golden", "probes", "val"):
    for m, ml in (("greedy", "greedy"), ("t1", "T=1.0")):
        rows.append([f"{s} ({rb[s]['n']})", ml, f"{rb[s][m]['total']:.3f}", f"{rf[s][m]['total']:.3f}",
                     f"{rb[s][m]['correct']:.3f}", f"{rf[s][m]['correct']:.3f}", f"{rb[s][m]['wrong']:.3f}", f"{rf[s][m]['wrong']:.3f}",
                     f"{rb[s][m]['fallback']:.3f}", f"{rf[s][m]['fallback']:.3f}"])
b.append(table(["set", "decoding", "total: SFT", "total: final", "correct: SFT", "correct: final", "wrong: SFT", "wrong: final",
                "fallback: SFT", "fallback: final"], rows, tuple(range(2, 10))))
b.append(gbar("Rubric total at temperature 1.0", "Same test sets, same rubric (including the judge).", ["golden", "probes", "val"],
              {"supervised": [rb[s]["t1"]["total"] for s in ("golden", "probes", "val")],
               "after RL": [rf[s]["t1"]["total"] for s in ("golden", "probes", "val")]}, fmt="{:.3f}"))
b.append(gbar("Outcome mix on val at temperature 1.0", "Where the replies land.", OUT[:4],
              {"supervised": [rb["val"]["t1"][o] for o in OUT[:4]], "after RL": [rf["val"]["t1"][o] for o in OUT[:4]]}, fmt="{:.3f}"))
changed = []
gb = {(r["intent_key"], r["q"]): r for r in rb["probes"]["rows_greedy"] + rb["golden"]["rows_greedy"]}
for r in rf["probes"]["rows_greedy"] + rf["golden"]["rows_greedy"]:
    o = gb[(r["intent_key"], r["q"])]
    if o["outcome"] != r["outcome"]:
        changed.append((r["q"], o, r))
if changed:
    b.append(f"<h3>Replies that changed outcome (greedy, golden + probes): {len(changed)}</h3>")
    b.append(table(["question", "supervised", "after RL"], [[q, Raw(f"<span class='{'ok' if o['outcome'] == 'correct' else 'bad'}'>{o['outcome']}</span> "
                                                                      + esc(o["a"][:110])),
                                                              Raw(f"<span class='{'ok' if r['outcome'] == 'correct' else 'bad'}'>{r['outcome']}</span> "
                                                                  + esc(r["a"][:110]))] for q, o, r in changed[:40]]))
extra = os.path.join(runs, "rl_notes.html")
if os.path.exists(extra):
    b.append(open(extra).read())
open(out, "w").write(page("CopperPilot SLM: chat rubric and RL report",
                          "A rubric for short product Q&A, a local LLM judge, and RL fine-tuning against both", "".join(b)))
print("wrote", out)
