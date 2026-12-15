#!/usr/bin/env python3
"""Tokenizer tools for the CopperPilot SLM.

  train : train a SentencePiece BPE vocab on the dataset corpus and export the
          llama2.c `tokenizer.bin` the ESP32 firmware loads.
  CTokenizer : a line-by-line Python port of the firmware's encode()/decode()
          (firmware/esp32s3-llm/main/llm.c). Training data is tokenized with this
          port, NOT with sentencepiece, so the model sees exactly the token ids
          the firmware will feed it.

Layout assumptions the firmware makes (all checked in `check()`):
  id 0 <unk>, id 1 <s> (BOS, also the stop token), id 2 </s>,
  ids 3..258 raw bytes (byte fallback = byte + 3), a " " piece for the dummy prefix.
"""
from __future__ import annotations

import argparse
import struct
from functools import lru_cache

BOS, EOS, BYTE0 = 1, 2, 3
NL = BYTE0 + 0x0A  # "\n": separator between the user's question and the answer


class CTokenizer:
    def __init__(self, bin_path: str, vocab_size: int):
        self.vocab, self.scores = [], []
        with open(bin_path, "rb") as f:
            self.max_token_length = struct.unpack("I", f.read(4))[0]
            for _ in range(vocab_size):
                score, n = struct.unpack("fI", f.read(8))
                self.vocab.append(f.read(n).decode("utf-8", errors="replace"))
                self.scores.append(score)
        self.vocab_size = vocab_size
        self.lookup = {}
        for i, s in enumerate(self.vocab):  # C uses bsearch over sorted vocab; first hit is fine
            self.lookup.setdefault(s, i)
        self.encode = lru_cache(maxsize=200_000)(self._encode)

    def check(self):
        assert self.vocab[BOS].strip() == "<s>" and self.vocab[EOS].strip() == "</s>"
        assert self.vocab[NL] == "<0x0A>", self.vocab[NL]
        assert " " in self.lookup, "no dummy-prefix piece"

    def _encode(self, text: str, bos: bool = True, dummy_prefix: bool = True) -> tuple:
        """Port of llm.c encode(). dummy_prefix=False is used for the answer part,
        which the model generates itself (the firmware never encodes it)."""
        toks = []
        if bos:
            toks.append(BOS)
        if text and dummy_prefix:
            toks.append(self.lookup[" "])
        for ch in text:
            i = self.lookup.get(ch, -1)
            if i != -1:
                toks.append(i)
            else:
                toks.extend(b + BYTE0 for b in ch.encode("utf-8"))
        while True:
            best_score, best_id, best_idx = -1e10, -1, -1
            for i in range(len(toks) - 1):
                j = self.lookup.get(self.vocab[toks[i]] + self.vocab[toks[i + 1]], -1)
                if j != -1 and self.scores[j] > best_score:
                    best_score, best_id, best_idx = self.scores[j], j, i
            if best_idx == -1:
                break
            toks[best_idx:best_idx + 2] = [best_id]
        return tuple(toks)

    def decode(self, toks) -> str:
        """Port of llm.c decode() + safe_printf() as used in generate()."""
        out, prev = [], None
        for t in toks:
            if prev is None:
                prev = t
                continue
            piece = self.vocab[t]
            if prev == BOS and piece.startswith(" "):
                piece = piece[1:]
            if piece.startswith("<0x") and piece.endswith(">") and len(piece) == 6:
                b = int(piece[3:5], 16)
                piece = chr(b) if (32 <= b < 127 or b in (9, 10, 13)) else ""
            out.append(piece)
            prev = t
        return "".join(out)


def train(corpus: str, prefix: str, vocab_size: int):
    import sentencepiece as spm
    spm.SentencePieceTrainer.train(
        input=corpus, model_prefix=prefix, model_type="bpe", vocab_size=vocab_size,
        self_test_sample_size=0, input_format="text", character_coverage=1.0,
        split_digits=True, allow_whitespace_only_pieces=True, byte_fallback=True,
        unk_surface=r" \342\201\207 ", normalization_rule_name="identity")
    sp = spm.SentencePieceProcessor(model_file=prefix + ".model")
    tokens, scores = [], []
    for i in range(sp.vocab_size()):
        t = sp.id_to_piece(i)
        if i == sp.bos_id():
            t = "\n<s>\n"
        elif i == sp.eos_id():
            t = "\n</s>\n"
        tokens.append(t.replace("▁", " ").encode("utf-8"))
        scores.append(sp.get_score(i))
    with open(prefix + ".bin", "wb") as f:
        f.write(struct.pack("I", max(len(t) for t in tokens)))
        for b, s in zip(tokens, scores):
            f.write(struct.pack("fI", s, len(b)))
            f.write(b)
    tk = CTokenizer(prefix + ".bin", vocab_size)
    tk.check()
    return tk


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--vocab-size", type=int, default=512)
    a = ap.parse_args()
    tk = train(a.corpus, a.prefix, a.vocab_size)
    lines = [l.rstrip("\n") for l in open(a.corpus)][::37][:3000]
    n_tok = sum(len(tk.encode(l)) for l in lines)
    n_chr = sum(len(l) for l in lines)
    bad = sum(tk.decode(tk.encode(l)) != l for l in lines)
    print(f"vocab {a.vocab_size}: {n_chr / n_tok:.2f} chars/token, roundtrip failures {bad}/{len(lines)}")
    for s in ["cli?", "pip install copper-pilot-cli", "who uses copperpilot"]:
        print(" ", s, "->", [tk.vocab[t] for t in tk.encode(s)])
