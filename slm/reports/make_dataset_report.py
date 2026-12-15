#!/usr/bin/env python3
"""Dataset report: make_dataset_report.py <gen_dir> <ds_dir> <out.html>"""
import collections, json, random, sys
from viz import *

gen, ds, out = sys.argv[1:4]
stats = json.load(open(f"{ds}/stats.json")); data = json.load(open(f"{ds}/dataset.json"))["intents"]
meta = json.load(open(f"{gen}/gen_meta.json")); T = stats["totals"]; cats = stats["categories"]
qw = [w for v in stats["intents"].values() for w in v["q_words"]]
aw = [w for v in stats["intents"].values() for w in v["a_words"]]
src = collections.Counter()
for v in stats["intents"].values():
    for s, c in v["sources"].items(): src[s] += c
b = [tiles([("categories", T["categories"]), ("intents", T["intents"]), ("train questions", f"{T['train_q']:,}"),
            ("held-out val questions", f"{T['val_q']:,}"), ("hand-written answers", T["answers"]),
            ("reserved for RL", f"{sum(v.get('n_rl_q', 0) for v in stats['intents'].values()):,}"),
            ("questions <= 5 words", f"{100*sum(w<=5 for w in qw)/len(qw):.0f}%")])]
b.append("<h2>How the dataset is built</h2><ul>"
 "<li><b>facts.yaml</b> is the verified knowledge base (site, public repos, press, founder input). "
 "<b>categories.yaml</b> maps 20 categories to 90 intents; each intent has seed questions and two hand-written answers.</li>"
 f"<li><b>Questions</b> are expanded by <code>{esc(meta['model'])}</code> sub-agents (6 ollama servers, 3 per GPU) in nine styles: "
 "terse, lazy chat-speak, typos, natural, persona, indirect, keyword, yes/no and spoken. Seeds are always kept.</li>"
 "<li><b>Answers</b> are hand-written only. The pilot showed the 4b model garbles facts when rewording answers "
 "(e.g. \"I raised $390K\", \"Everything we build is open source\"), so its rewordings are not used.</li>"
 "<li>A question that appears under two intents is ambiguous: the hand-written seed wins, otherwise it is dropped "
 f"({T['conflicts_dropped']} dropped).</li>"
 "<li>10% of the generated questions of every intent are held out as <b>val</b> (unseen phrasings). "
 "A separate hand-written <b>golden</b> set is never shown to the generator. 12% of generated questions are reserved for RL rollouts "
 "and never used in the supervised loss.</li>"
 "<li><b>v1 to v2:</b> the first dataset had 11.4K questions. Round-1 training showed question coverage was the limit, so a top-up "
 "run tripled it and added three styles (keyword + modifier, yes/no, spoken).</li>"
 "<li>Training samples intents by <b>category weight / intents in category</b>, so balance does not depend on raw question counts.</li></ul>")
names = list(cats)
b.append("<h2>Balance by category</h2>")
b.append(hbar("Share of training samples per category (%)", "Sampling share is set by category weight, not by question count. Range "
              f"{100*min(c['sample_share'] for c in cats.values()):.1f}% to {100*max(c['sample_share'] for c in cats.values()):.1f}%.",
              names, [100 * cats[n]["sample_share"] for n in names], fmt="{:.1f}%"))
b.append(hbar("Unique training questions per category", "More intents in a category means more questions; off_topic was topped up on purpose for breadth.",
              names, [cats[n]["train_q"] for n in names], slot=3))
b.append(table(["category", "intents", "train questions", "val questions", "answers", "sampling share"],
               [[n, c["intents"], c["train_q"], c["val_q"], c["answers"], f"{100*c['sample_share']:.1f}%"] for n, c in cats.items()],
               num_cols=(1, 2, 3, 4, 5)))
b.append("<h2>Question and answer length</h2>")
hist = collections.Counter(min(w, 12) for w in qw)
b.append(hbar("Question length (words)", f"Median {sorted(qw)[len(qw)//2]} words; built for a touchscreen keyboard.",
              [str(k) if k < 12 else "12+" for k in range(1, 13)], [hist.get(k, 0) for k in range(1, 13)]))
ah = collections.Counter((w // 5) * 5 for w in aw)
b.append(hbar("Answer length (words)", f"Median {sorted(aw)[len(aw)//2]} words, max {max(aw)}.",
              [f"{k}-{k+4}" for k in sorted(ah)], [ah[k] for k in sorted(ah)], slot=2))
b.append("<h2>Where questions come from</h2>")
b.append(table(["source", "questions", "share"], [[s, c, f"{100*c/sum(src.values()):.1f}%"] for s, c in src.most_common()], num_cols=(1, 2)))
b.append("<h2>Per-intent table</h2>")
b.append(table(["intent", "train q", "val q", "answers", "generator rejects"],
               [[k, v["n_train_q"], v["n_val_q"], v["n_answers"], v["q_rejects"]] for k, v in stats["intents"].items()], num_cols=(1, 2, 3, 4)))
b.append("<h2>Samples</h2>")
rng = random.Random(1)
for k in rng.sample(list(data), 12):
    v = data[k]
    b.append(f"<h3>{esc(k)}</h3><p>{esc(' | '.join(rng.sample(v['train_q'], min(14, len(v['train_q'])))))}</p>" +
             "".join(chat("(answer)", a) for a in v["answers"]))
b.append(f"<h2>Generation run</h2>" + table(["item", "value"], [["generator", meta["model"]], ["LLM calls", meta["stats"]["calls"]],
  ["output tokens", f"{meta['stats']['tokens']:,}"], ["errors", meta["stats"]["errors"]]]) +
  "<p>Numbers are for the v2 top-up run. The v1 run was 726 calls, 108,851 tokens in 12.7 minutes (143 tokens/s across 6 servers).</p>")
open(out, "w").write(page("CopperPilot SLM: dataset report", "Dataset v2: categories, balance and samples", "".join(b)))
print("wrote", out)
