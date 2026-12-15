#!/usr/bin/env python3
"""Summary report / model card: make_summary.py <runs_dir> <ds_dir> <base_run> <final_run> <out.html>"""
import collections, json, os, sys
from viz import *

runs, ds, base, final, out = sys.argv[1:6]
rb = json.load(open(os.path.join(runs, base, "rubric_judge.json")))
rf = json.load(open(os.path.join(runs, final, "rubric_judge.json")))
seed = json.load(open(os.path.join(runs, "seed_reliability.json")))
st = json.load(open(os.path.join(ds, "stats.json")))["totals"]
fp = json.load(open(os.path.join(runs, "final_footprint.json")))

b = []
b.append(tiles([("parameters", f"{fp['params']:,}"), ("model file", f"{fp['file_bytes'] / 1e6:.2f} MB"),
                ("PSRAM needed", f"{fp['runtime_bytes'] / 1e6:.2f} of 1.73 MB"), ("vocabulary", "2,048 tokens"),
                ("golden set, rubric (T=1.0)", f"{rf['golden']['t1']['total']:.3f}"),
                ("hand-written questions correct (T=1.0)", f"{100 * seed[final]['t1_correct']:.2f}%")]))
b.append("<p><b>CopperPilotSLM</b> is a 358K-parameter Llama-2-style model that answers short questions about CopperPilot: "
         "the product, CLI and MCP, customers, founders, funding and more. It is a drop-in replacement for "
         "<code>stories260K.bin</code> + <code>tok512.bin</code> in <code>firmware/esp32s3-llm/data/</code>; the firmware is unchanged. "
         "Output of the exported file was checked in llama2.c's reference <code>run.c</code> (the code the firmware is a port of) and "
         "matches PyTorch exactly. It has <b>not</b> been flashed to the board in this work.</p>")

b.append("<h2>Chat samples (C reference runner, firmware defaults: temperature 1.0, top-p 0.9)</h2>")
for q, a in json.load(open(os.path.join(runs, "final_samples.json"))):
    b.append(chat(q if q else "(empty prompt)", a))

b.append("<h2>Scores</h2><p>Rubric total (0 to 1) including the local LLM judge; see the rubric report for the definition. "
         "\"golden\" = 326 hand-written test questions, \"probes\" = 58 chat-study questions, \"val\" = 1,500 held-out generated "
         "phrasings (noisier labels, so the ceiling is below 1).</p>")
rows = []
for s in ("golden", "probes", "val"):
    rows.append([f"{s} ({rf[s]['n']})", f"{rb[s]['greedy']['total']:.3f}", f"{rf[s]['greedy']['total']:.3f}",
                 f"{rb[s]['t1']['total']:.3f}", f"{rf[s]['t1']['total']:.3f}", f"{100 * rb[s]['t1']['wrong']:.1f}%",
                 f"{100 * rf[s]['t1']['wrong']:.1f}%", f"{100 * rf[s]['t1']['fallback']:.1f}%"])
b.append(table(["test set", "greedy: supervised", "greedy: final", "T=1.0: supervised", "T=1.0: final",
                "wrong-topic: supervised", "wrong-topic: final", "fallback: final"], rows, tuple(range(1, 8))))
b.append(gbar("Rubric total at temperature 1.0", "Supervised model vs the final model after RL.", ["golden", "probes", "val"],
              {"supervised": [rb[s]["t1"]["total"] for s in ("golden", "probes", "val")],
               "final (after RL)": [rf[s]["t1"]["total"] for s in ("golden", "probes", "val")]}, fmt="{:.3f}"))
b.append("<h3>Reliability on the hand-written questions</h3><p>536 seed questions, 10 samples each at temperature 1.0.</p>")
b.append(table(["model", "greedy correct", "T=1.0 correct", "T=1.0 wrong", "T=1.0 fallback"],
               [[l, f"{100 * seed[n]['greedy_correct']:.2f}%", f"{100 * seed[n]['t1_correct']:.2f}%", f"{100 * seed[n]['t1_wrong']:.2f}%",
                 f"{100 * seed[n]['t1_fallback']:.2f}%"] for n, l in [(base, "supervised"), (final, "final")]], (1, 2, 3, 4)))

# per-category
cat = collections.defaultdict(lambda: [0, 0])
for r in rf["golden"]["rows_t1"] + rf["val"]["rows_greedy"]:
    c = r["intent_key"].split("/")[0]
    cat[c][0] += r["outcome"] == "correct"
    cat[c][1] += 1
names = sorted(cat, key=lambda c: cat[c][0] / cat[c][1])
b.append("<h2>Accuracy by category (final model)</h2>")
b.append(hbar("Share of correct replies per category (%)", "Golden samples at T=1.0 plus val greedy. off_topic and unknown are open-ended, "
              "and features / capabilities have many near-neighbour intents.", names, [100 * cat[c][0] / cat[c][1] for c in names],
              fmt="{:.0f}%", vmax=112))
b.append(table(["category", "replies scored", "correct"], [[c, cat[c][1], f"{100 * cat[c][0] / cat[c][1]:.1f}%"] for c in names], (1, 2)))

b.append("<h2>How it was built</h2>")
b.append(table(["stage", "what was done", "result"], [
    ["Research", "4 research agents (site, blog/docs, public GitHub + PyPI, press) and 5 customer personas writing 349 queries", "facts.yaml, 20 categories, 90 intents"],
    ["Dataset", f"qwen3.5:4b on 6 ollama servers writes short touchscreen-style questions; answers are hand-written (2 per intent)",
     f"{st['train_q']:,} train questions, {st['val_q']:,} val, 180 answers"],
    ["Tokenizer", "retrained SentencePiece BPE; training data tokenized with a Python port of the firmware's encoder", "2,048 tokens, 3.8 chars/token"],
    ["Supervised training", "3 sweep rounds; loss only on the answer; seed oversampling; dropout 0.05", "golden 0.97, seeds 100%"],
    ["Chat study", "63 probes; failure mode = confident answer to the wrong question", "rubric v2 grades the outcome first"],
    ["Rubric + judge", "automatic criteria + cached qwen3.5:4b judge, calibrated on 1,124 labelled replies", "correct 4.66 vs wrong 1.85 of 5"],
    ["RL", "GRPO-style and DPO against the rubric; fallback as a clipped advantage-weighted candidate; seed rollouts", "see rubric report"]]))

b.append("<h2>Decisions worth knowing</h2><ul>"
         "<li><b>Answers are hand-written.</b> The 4B generator garbled facts when rewording answers, so it only writes questions.</li>"
         "<li><b>Prices are never quoted.</b> Pricing questions point to copperpilot.ai/pricing and /builder.</li>"
         "<li><b>The model stops by emitting <code>&lt;s&gt;</code>,</b> which the firmware already treats as end of generation. A newline separates "
         "the echoed question from the answer. An empty prompt (the firmware's auto mode) produces the greeting.</li>"
         "<li><b>A larger vocabulary beat a deeper model.</b> 2,048 tokens costs 131K embedding parameters but makes short queries "
         "keyword patterns. seq_len 128 pays for it by shrinking the KV cache.</li>"
         "<li><b>RL changed the error mix more than the total.</b> Plain GRPO and DPO were flat. Adding the honest fallback as a "
         "candidate cut wrong-topic replies on unseen phrasings; it has to be clipped and kept away from the hand-written questions.</li></ul>")

b.append("<h2>Time taken vs the estimates</h2>")
b.append(table(["phase", "estimate", "actual", "note"], [
    ["Dataset generation v1", "up to 40 min", "12.7 min", "726 calls, 109K tokens, 143 tok/s on 6 servers"],
    ["Balance report + fix-up", "about 40 min", "about 35 min", "answer review found the generator's rewordings unusable; answers hand-written"],
    ["Dataset v2 top-up (unplanned)", "-", "about 25 min", "round 1 showed question coverage, not capacity, was the limit"],
    ["Tokenizer + supervised training", "up to 4 h", "about 1 h 50 min", "three sweep rounds of 30 to 40 min; one run alone is about 15 min"],
    ["Chat study + notes", "1 h", "about 20 min", ""],
    ["Rubric, judge calibration, RL", "up to 6 h", "about 2 h 40 min", "four RL rounds of 20 to 30 min each, 10 experiments"]]))
b.append("<p><b>On the 6 h RL estimate:</b> it was padding for an open-ended stage. Before the chat study there was no rubric, no reward "
         "and no evidence of what RL could fix, so the estimate covered several design-and-rerun cycles. That is what happened: "
         "the first two RL designs were flat or harmful and only the third and fourth were useful. Each cycle was short because "
         "judge scores are cached by reply text, so the judge was called only a few hundred times in total.</p>"
         "<p><b>On training time:</b> llama2.c documents stories260K as about 10 minutes on an A100. Our sequences are 4 times shorter "
         "and an RTX 3060 is several times slower; measured cost is 28 ms per step, about 15 minutes for 30K iterations.</p>")

b.append("<h2>Known limits and next steps</h2><ul>"
         "<li>About 1 in 6 unseen phrasings in the noisy val set still gets a wrong-topic answer; on hand-written test questions it is about 1 in 30. "
         "More and cleaner question data is the main lever (a verifier pass was skipped by choice).</li>"
         "<li>Open-ended off-topic questions are the weakest category: a 358K model cannot recognise everything it does not know.</li>"
         "<li>Single turn only; no memory of earlier questions.</li>"
         "<li>Facts are frozen at 2026-12-15. To update: edit <code>facts.yaml</code> / <code>categories.yaml</code>, rebuild, retrain (about 1 hour end to end).</li>"
         "<li>Not yet flashed: expected speed is roughly 13 to 14 tok/s (stories260K measured 18.8 tok/s; the larger output layer adds about 38% work per token), "
         "so a typical 30-token answer takes 2 to 3 seconds. The tokenizer's 2,048 small strings use about 60 KB of internal RAM.</li></ul>")
b.append("<h2>Files</h2>" + table(["file", "what"], [
    ["slm/weights/copperpilot-slm.bin", "model, llama2.c legacy format (copy to firmware/esp32s3-llm/data/stories260K.bin)"],
    ["slm/weights/copperpilot-tok2048.bin", "tokenizer (copy to firmware/esp32s3-llm/data/tok512.bin)"],
    ["slm/weights/copperpilot-slm.pt", "PyTorch checkpoint for chat.py / further training"],
    ["slm/reports/01_dataset.html", "dataset report"], ["slm/reports/02_training.html", "supervised training report"],
    ["slm/reports/03_rubric_rl.html", "rubric, judge and RL report"]]))
open(out, "w").write(page("CopperPilotSLM: summary and model card", "A 358K-parameter product assistant for the ESP32-S3FH4R2 tiny-LLM board", "".join(b)))
print("wrote", out)
