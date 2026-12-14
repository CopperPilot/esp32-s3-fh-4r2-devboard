#!/usr/bin/env python3
"""Chat with a CopperPilot SLM checkpoint on the host.

  python chat.py --ckpt runs/x/best.pt --tok tok512.bin            # interactive
  python chat.py --ckpt ... --tok ... -q "cli?" -q "who uses copperpilot"
  python chat.py --bin model.bin --tok tok512.bin --c-ref ./run -q "cli?"   # exact C path

Defaults mirror the firmware: temperature 1.0, top-p 0.9 (use -t 0 for greedy).
With --c-ref the exported .bin is run through llama2.c's reference run.c, the code
the ESP32 firmware is a port of.
"""
import argparse
import subprocess

import torch

from common import generate, load_ckpt
from tok import CTokenizer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt")
    ap.add_argument("--bin")
    ap.add_argument("--tok", required=True)
    ap.add_argument("--c-ref", default="")
    ap.add_argument("-q", action="append", default=[])
    ap.add_argument("-t", type=float, default=1.0)
    ap.add_argument("-n", type=int, default=1, help="samples per question")
    a = ap.parse_args()

    if a.c_ref:
        def ask(q, k):
            out = subprocess.run([a.c_ref, a.bin, "-z", a.tok, "-t", str(a.t), "-p", "0.9", "-n", "192",
                                  "-s", str(k + 1), "-i", q], capture_output=True, text=True).stdout
            return out.split("\n", 1)[1].strip() if "\n" in out else out
    else:
        model, cfg = load_ckpt(a.ckpt, "cuda" if torch.cuda.is_available() else "cpu")
        dev = next(model.parameters()).device
        tk = CTokenizer(a.tok, cfg["vocab_size"])

        def ask(q, k):
            return generate(model, tk, [q], temperature=a.t, device=dev, seed=k)[0]["text"]

    def show(q):
        for k in range(a.n):
            print(f"  > {ask(q, k)}")

    if a.q:
        for q in a.q:
            print(f"Q: {q}")
            show(q)
    else:
        print("CopperPilot SLM. Type a question (ctrl-c to quit).")
        while True:
            show(input("you: ").strip()[:80])


if __name__ == "__main__":
    main()
