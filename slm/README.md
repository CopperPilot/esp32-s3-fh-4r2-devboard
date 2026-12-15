# CopperPilotSLM

A 358K-parameter Llama-2-style model that answers short questions about CopperPilot (product, CLI, MCP, customers, founders, funding, and more). It is a drop-in replacement for the `stories260K` model in [`../firmware/esp32s3-llm`](../firmware/esp32s3-llm): same file format, same firmware, new weights and tokenizer.

```
> cli?
Yes! Run "pip install copper-pilot-cli" and then "copper-pilot" in your board folder.
> who uses CopperPilot
Engineers at Bosch, BD, Eight Sleep, Hubble Network, Dexory, Luxonis, Tractian, Wingtra and more use CopperPilot.
> how much for design services
Pricing for Turnkey Product Design is on copperpilot.ai/builder, and you can book a call there to scope your product.
> whats the weather
I only know about CopperPilot and designing hardware with it. Ask me what I do, how to install the CLI, or who uses CopperPilot!
```

| | |
|---|---|
| Parameters | 358,336 (dim 64, 5 layers, 8 heads, 4 KV heads, vocab 2,048, seq_len 128) |
| Model file | 1.44 MB (`weights/copperpilot-slm.bin`), tokenizer 26 KB |
| PSRAM needed | 1.61 MB of the 1.73 MB that stories260K uses on the ESP32-S3FH4R2 |
| Hand-written questions correct | 99.98% at the firmware's default sampling (temperature 1.0, top-p 0.9) |
| Golden test set (326 questions) | rubric 0.962 at temperature 1.0, 96.4% correct |

Status: the exported `.bin` gives identical output to PyTorch in llama2.c's reference `run.c` (the code the firmware is a port of) on all 326 golden questions. It has not been flashed to the board yet.

## Reports

Open in a browser:

- [`reports/00_summary.html`](reports/00_summary.html): model card, scores, decisions, timeline
- [`reports/01_dataset.html`](reports/01_dataset.html): categories, balance, samples
- [`reports/02_training.html`](reports/02_training.html): tokenizer and architecture sweeps, chat study
- [`reports/03_rubric_rl.html`](reports/03_rubric_rl.html): the chat rubric, the local LLM judge, RL experiments

## Chat with it

```bash
python3 -m venv venv && venv/bin/pip install torch sentencepiece pyyaml requests
cd slm/train
../../venv/bin/python chat.py --ckpt ../weights/copperpilot-slm.pt --tok ../weights/copperpilot-tok2048.bin
# one-off questions, greedy:
../../venv/bin/python chat.py --ckpt ../weights/copperpilot-slm.pt --tok ../weights/copperpilot-tok2048.bin -t 0 -q "cli?" -q "founders"
```

Or run the exact C path, with no Python:

```bash
git clone https://github.com/karpathy/llama2.c && gcc -O2 -o run llama2.c/run.c -lm
./run slm/weights/copperpilot-slm.bin -z slm/weights/copperpilot-tok2048.bin -t 1.0 -p 0.9 -n 128 -i "who uses CopperPilot"
```

## Put it on the board

The firmware hard-codes `/data/stories260K.bin` and `/data/tok512.bin`, so the files are copied under those names:

```bash
slm/install_to_firmware.sh            # originals are kept in firmware/esp32s3-llm/data-orig/
cd firmware/esp32s3-llm && idf.py build && idf.py -p <S3_PORT> flash monitor
slm/install_to_firmware.sh --restore  # back to the story model
```

On the touchscreen, tap **Prompt** and type a question. The model prints a newline, the answer, and then emits `<s>`, which the firmware already treats as the end of generation. With an empty prompt it prints the greeting.

## How it works

```
facts.yaml ──┐
             ├─> generate.py (qwen3.5:4b on ollama) ─> build_dataset.py ─> tok.py ─> train.py ─> rl.py ─> weights/
categories.yaml ┘        questions only                 balance + splits   BPE 2048   supervised   rubric RL
```

- **`datagen/facts.yaml`**: the verified knowledge base. **`datagen/categories.yaml`**: 20 categories, 90 intents, each with seed questions and two hand-written answers.
- **`datagen/generate.py`**: LLM sub-agents expand each intent into hundreds of short, touchscreen-style questions. Takes the categories YAML, the ollama model, and optionally a Claude CLI path (`--backend claude --claude-path ...`). Answers are not generated: a 4B model garbles facts when rewording them.
- **`datagen/build_dataset.py`**: resolves questions claimed by two intents, splits train / val / RL pool by question, writes balance statistics.
- **`train/tok.py`**: trains the tokenizer and contains a Python port of the firmware's `encode()`, so training sees exactly the token ids the device produces.
- **`train/train.py`**: supervised training. One row is `<s> question \n answer <s>`; the loss covers only the answer.
- **`eval/rubric.py`**: the chat rubric. Grades the outcome first (correct, honest fallback, deflection, wrong topic, garbled), with an optional cached LLM judge.
- **`train/rl.py`**: RL fine-tuning against the rubric at the firmware's sampling settings.
- **`eval/golden.yaml`, `eval/probes.yaml`**: hand-written test sets, never used in training.

## Rebuild from scratch

About one hour of GPU time on 2x RTX 3060 once ollama and the venv are in place.

```bash
export SLM_ROOT=/media/NG/copperpilot-slm; cd slm/datagen
./ollama_cluster.sh start 3 4096                       # 3 single-stream servers per GPU
python generate.py --categories categories.yaml --facts facts.yaml --out $SLM_ROOT/data/gen \
    --ollama-model qwen3.5:4b --ollama-hosts "$(./ollama_cluster.sh hosts)" --workers-per-host 1 --scale 3.3 --max-rounds 70
./ollama_cluster.sh stop
python build_dataset.py --categories categories.yaml --gen $SLM_ROOT/data/gen --out $SLM_ROOT/data/ds --val-frac 0.06 --rl-frac 0.12

cd ../train; D=$SLM_ROOT/data/ds
python tok.py --corpus $D/corpus.txt --prefix $D/tok2048 --vocab-size 2048
python train.py --dataset $D/dataset.json --tok $D/tok2048.bin --vocab-size 2048 --max-seq-len 128 \
    --iters 40000 --seed-p 0.15 --dropout 0.05 --wd 0.1 --golden ../eval/golden.yaml --out $SLM_ROOT/runs/sft
# the judge needs one ollama server on port 11434
python rl.py --init $SLM_ROOT/runs/sft/best.pt --dataset $D/dataset.json --tok $D/tok2048.bin \
    --golden ../eval/golden.yaml --categories ../datagen/categories.yaml --algo grpo --inject-fallback \
    --p-rl 0.5 --p-seed 0.35 --seed-p 0.3 --iters 1000 --eval-every 200 --judge --out $SLM_ROOT/runs/rl
python ../eval/evaluate.py --ckpt $SLM_ROOT/runs/rl/best.pt --dataset $D/dataset.json --tok $D/tok2048.bin
```

To change a fact: edit `facts.yaml` and the matching answers in `categories.yaml`, then rebuild. Generated questions can be reused (`generate.py` skips intents that already exist; `--top-up` adds more).

## Credits

Model code and file format: [karpathy/llama2.c](https://github.com/karpathy/llama2.c) (MIT, see `train/LICENSE.llama2c`).
