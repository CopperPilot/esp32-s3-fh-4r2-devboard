"""Shared pieces: data sampling, augmentation, batched generation that mirrors
the firmware sampler, scoring, legacy .bin export and the ESP32 memory budget."""
from __future__ import annotations

import json
import random
import re
import struct

import torch
import torch.nn.functional as F

from model import ModelArgs, Transformer
from tok import BOS, NL, CTokenizer

# Proven-on-hardware footprint of stories260K in 2 MB PSRAM:
# file 1,056,540 + KV cache 655,360 + attention buffer 16,384 bytes.
PSRAM_BUDGET = 1_728_284
SPIFFS_BUDGET = 1_900_000  # 2 MB partition, model + tokenizer


# ------------------------------------------------------------------ model io
def build_model(cfg: dict) -> Transformer:
    return Transformer(ModelArgs(dim=cfg["dim"], n_layers=cfg["n_layers"], n_heads=cfg["n_heads"],
                                 n_kv_heads=cfg["n_kv_heads"], vocab_size=cfg["vocab_size"],
                                 hidden_dim=cfg.get("hidden_dim"), multiple_of=4,
                                 max_seq_len=cfg["max_seq_len"], dropout=cfg.get("dropout", 0.0)))


def load_ckpt(path: str, device="cpu"):
    ck = torch.load(path, map_location=device)
    model = build_model(ck["cfg"])
    model.load_state_dict(ck["model"])
    return model.to(device), ck["cfg"]


def n_params(model) -> int:
    return sum(p.numel() for p in model.parameters())


def footprint(cfg: dict, model=None) -> dict:
    """Bytes the firmware needs: whole file is read into PSRAM + run state."""
    model = model or build_model(cfg)
    head = cfg["dim"] // cfg["n_heads"]
    kv_dim = cfg["dim"] * cfg["n_kv_heads"] // cfg["n_heads"]
    S, L = cfg["max_seq_len"], cfg["n_layers"]
    file_b = 28 + 4 * (n_params(model) + S * head)  # weights + freqs_cos/sin (S * head/2 each)
    kv_b = 2 * L * S * kv_dim * 4
    att_b = cfg["n_heads"] * S * 4
    total = file_b + kv_b + att_b
    return {"params": n_params(model), "file_bytes": file_b, "kv_bytes": kv_b, "runtime_bytes": total,
            "fits": total <= PSRAM_BUDGET and file_b <= SPIFFS_BUDGET, "headroom": PSRAM_BUDGET - total}


def export_bin(model: Transformer, path: str):
    """llama2.c legacy (v0) export, the format firmware/esp32s3-llm reads."""
    def w(f, t):
        d = t.detach().cpu().view(-1).to(torch.float32).numpy()
        f.write(struct.pack(f"{len(d)}f", *d))
    p = model.params
    hidden = model.layers[0].feed_forward.w1.weight.shape[0]
    with open(path, "wb") as f:
        f.write(struct.pack("iiiiiii", p.dim, hidden, p.n_layers, p.n_heads,
                            p.n_kv_heads or p.n_heads, p.vocab_size, p.max_seq_len))
        w(f, model.tok_embeddings.weight)
        for name in ["attention_norm.weight", "attention.wq.weight", "attention.wk.weight",
                     "attention.wv.weight", "attention.wo.weight", "ffn_norm.weight",
                     "feed_forward.w1.weight", "feed_forward.w2.weight", "feed_forward.w3.weight"]:
            for layer in model.layers:
                obj = layer
                for part in name.split("."):
                    obj = getattr(obj, part)
                w(f, obj)
        w(f, model.norm.weight)
        w(f, model.freqs_cos[:p.max_seq_len])
        w(f, model.freqs_sin[:p.max_seq_len])


# ------------------------------------------------------------------ data
KEY_NEIGHBORS = {"a": "sq", "e": "wr", "i": "uo", "o": "ip", "s": "ad", "t": "ry", "n": "bm", "r": "et",
                 "l": "k", "c": "xv", "p": "o", "m": "n", "u": "yi", "d": "sf", "h": "gj", "g": "fh"}


CARRIERS = ["{}", "{}?", "{} pls", "{} please", "tell me about {}", "what about {}", "{} info", "info on {}",
            "hey {}", "hi {}", "ok {}", "so {}", "and {}", "copperpilot {}", "{} copperpilot", "i want to know {}",
            "quick question {}", "can you tell me {}", "tell me {}", "um {}"]


def augment(q: str, rng: random.Random) -> str:
    """Cheap touchscreen-style noise so the model is robust to casing, punctuation, typos,
    filler words and word order. Intent recognition on short queries is mostly keyword
    spotting, so we also drop / swap words and wrap queries in carrier phrases."""
    words = q.split()
    r = rng.random()
    if len(words) >= 4 and r < 0.10:                       # drop one word
        del words[rng.randrange(len(words))]
        q = " ".join(words)
    elif len(words) >= 3 and r < 0.16:                     # swap two neighbouring words
        i = rng.randrange(len(words) - 1)
        words[i], words[i + 1] = words[i + 1], words[i]
        q = " ".join(words)
    if rng.random() < 0.15 and len(q) < 50:                # carrier phrase
        q = rng.choice(CARRIERS).format(q.rstrip("?.! ") if rng.random() < 0.7 else q)
    r = rng.random()
    if r < 0.45:
        q = q.lower()
    elif r < 0.48:
        q = q.upper()
    elif r < 0.56:
        q = q[:1].upper() + q[1:]
    if rng.random() < 0.3:
        q = q.rstrip("?.! ")
    elif rng.random() < 0.08 and q[-1:].isalnum():
        q += "?"
    if rng.random() < 0.12 and len(q) > 4:
        i = rng.randrange(1, len(q) - 1)
        kind = rng.random()
        if kind < 0.3:
            q = q[:i] + q[i + 1:]                      # dropped key
        elif kind < 0.55 and q[i] != " " and q[i + 1] != " ":
            q = q[:i] + q[i + 1] + q[i] + q[i + 2:]    # swapped keys
        elif kind < 0.8 and q[i].lower() in KEY_NEIGHBORS:
            q = q[:i] + rng.choice(KEY_NEIGHBORS[q[i].lower()]) + q[i + 1:]  # neighbour key
        else:
            q = q[:i] + q[i] + q[i:]                    # doubled key
    return q[:80] or "?"


def _encode_pool(args):
    """Worker: pre-tokenize augmented variants of a chunk of questions."""
    tok_path, vocab_size, seed, n_aug, chunk = args
    tk = CTokenizer(tok_path, vocab_size)
    rng = random.Random(seed)
    out = []
    for q in chunk:
        vs = {q} | {augment(q, rng) for _ in range(n_aug)}
        out.append([list(tk.encode(v)) for v in vs])
    return out


class Data:
    """Intent-balanced sampler. Questions are augmented and tokenized once up front
    (in parallel, with the firmware-equivalent encoder), so batches are cheap."""

    def __init__(self, dataset_path: str, tk: CTokenizer, max_seq_len: int, seed=0, n_aug=10,
                 tok_path: str = "", aug: bool = True, seed_p: float = 0.0):
        self.seed_p = seed_p
        import multiprocessing as mp
        self.intents = json.load(open(dataset_path))["intents"]
        self.keys = list(self.intents)
        self.weights = [self.intents[k]["weight"] for k in self.keys]
        self.tk, self.S, self.rng = tk, max_seq_len, random.Random(seed)
        self.ans = {k: [list(tk.encode(a, False, False)) for a in v["answers"]] for k, v in self.intents.items()}
        flat = [(k, q) for k, v in self.intents.items() for q in v["train_q"]]
        n_aug = n_aug if aug else 0
        if tok_path and n_aug:
            chunks = [[q for _, q in flat[i::32]] for i in range(32)]
            with mp.Pool(16) as pool:
                res = pool.map(_encode_pool, [(tok_path, tk.vocab_size, seed + i, n_aug, c) for i, c in enumerate(chunks)])
            enc = [None] * len(flat)
            for i, r in enumerate(res):
                enc[i::32] = r
        else:
            enc = [[list(tk.encode(q))] for _, q in flat]
        self.q = {k: [] for k in self.keys}
        for (k, _), e in zip(flat, enc):
            self.q[k].append(e)
        # questions reserved for RL (never in the supervised loss)
        self.rl = {k: [list(tk.encode(q)) for q in v.get("rl_q", [])] for k, v in self.intents.items()}

    def sample_rl(self, p_rl: float = 0.7, p_seed: float = 0.0):
        """Question for an RL rollout -> (intent key, prompt tokens, is_seed).
        p_seed: hand-written seed question (any augmented variant); p_rl: reserved RL pool;
        otherwise a training question."""
        key = self.rng.choices(self.keys, self.weights)[0]
        r = self.rng.random()
        n_seed = len(self.intents[key]["seeds"])
        if n_seed and r < p_seed:
            return key, self.rng.choice(self.q[key][self.rng.randrange(n_seed)]), True
        if self.rl.get(key) and r < p_seed + p_rl:
            return key, self.rng.choice(self.rl[key]), False
        return key, self.rng.choice(self.rng.choice(self.q[key])), False

    def encode_pair(self, q: str, a: str):
        qt = list(self.tk.encode(q))                       # [BOS, dummy-prefix-merged question...]
        at = list(self.tk.encode(a, False, False))         # answer, generated by the model
        seq = qt + [NL] + at + [BOS]                       # BOS after the answer = firmware stop
        return seq[: self.S + 1], len(qt)

    EMPTY_KEY, EMPTY_P = "greeting/hello", 0.01

    def sample(self):
        if self.rng.random() < self.EMPTY_P:
            # empty prompt (firmware "auto" mode / New with no text): just greet and stop
            seq = [BOS, NL] + self.rng.choice(self.ans[self.EMPTY_KEY]) + [BOS]
            return self.EMPTY_KEY, seq, 1
        key = self.rng.choices(self.keys, self.weights)[0]
        n_seed = len(self.intents[key]["seeds"])            # seeds come first in train_q
        if n_seed and self.rng.random() < self.seed_p:      # hand-written questions must be rock solid
            qt = self.rng.choice(self.q[key][self.rng.randrange(n_seed)])
        else:
            qt = self.rng.choice(self.rng.choice(self.q[key]))
        seq = qt + [NL] + self.rng.choice(self.ans[key]) + [BOS]
        return key, seq[: self.S + 1], len(qt)

    def batch(self, bs: int, device, q_loss: float = 0.0):
        rows = [self.sample() for _ in range(bs)]
        T = max(len(s) for _, s, _ in rows) - 1
        T = min(self.S, -(-T // 16) * 16)                  # few distinct shapes -> torch.compile friendly
        X = torch.zeros(bs, T, dtype=torch.long)
        Y = torch.full((bs, T), -1, dtype=torch.long)
        W = torch.zeros(bs, T)
        for i, (_, s, n) in enumerate(rows):
            X[i, : len(s) - 1] = torch.tensor(s[:-1])
            Y[i, : len(s) - 1] = torch.tensor(s[1:])
            W[i, n - 1: len(s) - 1] = 1.0                  # answer part (incl. NL and final BOS)
            if q_loss:
                W[i, : n - 1] = q_loss
        return X.to(device), Y.to(device), W.to(device)


def weighted_loss(model, X, Y, W):
    logits = model(X, Y).float()
    ce = F.cross_entropy(logits.view(-1, logits.size(-1)), Y.view(-1), ignore_index=-1, reduction="none")
    W = W.view(-1)
    return (ce * W).sum() / W.sum()


# ------------------------------------------------------------------ generation
def last_logits(model, x, idx):
    """Logits at one position per row (row i -> position idx[i]) without materialising
    the full [B, T, vocab] tensor."""
    h = model.dropout(model.tok_embeddings(x))
    fc, fs = model.freqs_cos[: x.shape[1]], model.freqs_sin[: x.shape[1]]
    for layer in model.layers:
        h = layer(h, fc, fs)
    h = model.norm(h)[torch.arange(x.shape[0], device=x.device), idx]
    return model.output(h)


@torch.no_grad()
def generate(model, tk: CTokenizer, questions: list[str], temperature=0.0, top_p=0.9,
             max_new=120, device="cpu", seed=None, prompts=None):
    """Batched port of firmware generate(): prompt tokens are forced, then tokens are
    sampled (argmax at temperature 0, else temperature + nucleus top-p) until BOS."""
    model.eval()
    g = None
    if seed is not None:
        g = torch.Generator(device=device).manual_seed(seed)
    S = model.params.max_seq_len
    if prompts is None:
        prompts = [list(tk.encode(q))[:S - 8] for q in questions]
    B = len(prompts)
    lens = torch.tensor([len(p) for p in prompts], device=device)
    buf = torch.zeros(B, min(S, int(lens.max()) + max_new), dtype=torch.long, device=device)
    for i, p in enumerate(prompts):
        buf[i, : len(p)] = torch.tensor(p)
    done = torch.zeros(B, dtype=torch.bool, device=device)
    cur = lens.clone()
    for _ in range(max_new):
        T = int(cur.max())
        if T >= buf.shape[1]:
            break
        logits = last_logits(model, buf[:, :T], cur - 1)
        if temperature == 0:
            nxt = logits.argmax(-1)
        else:
            probs = F.softmax(logits / temperature, -1)
            sp, si = probs.sort(-1, descending=True)
            keep = (sp.cumsum(-1) - sp) < top_p
            sp = sp * keep
            sp = sp / sp.sum(-1, keepdim=True)
            nxt = si.gather(-1, torch.multinomial(sp, 1, generator=g)).squeeze(-1)
        nxt = torch.where(done, torch.zeros_like(nxt), nxt)
        active = ~done & (cur < buf.shape[1])
        buf[active, cur[active]] = nxt[active]
        cur = cur + active.long()
        done = done | (nxt == BOS) | ~active
        if done.all():
            break
    outs = []
    for i in range(B):
        toks = buf[i, lens[i]: cur[i]].tolist()
        stopped = bool(toks) and toks[-1] == BOS
        if stopped:
            toks = toks[:-1]
        text = tk.decode([0] + toks)
        outs.append({"q": questions[i], "text": text.lstrip("\n").strip(), "raw": text,
                     "stopped": stopped, "tokens": toks, "prompt": prompts[i]})
    return outs


# ------------------------------------------------------------------ scoring
def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def score_answer(text: str, intent: dict) -> dict:
    """Automatic checks against the intent's reference answers.
    fact  : every must_include string is present
    exact : output equals one of the reference answers
    ground: share of output word 3-grams that occur in some reference answer (garble detector)"""
    t = _norm(text)
    fact = all(m.lower() in t for m in intent["must_include"]) and len(t) > 0
    refs = [_norm(a) for a in intent["answers"]]
    exact = t in refs
    w = t.split()
    grams = [" ".join(w[i:i + 3]) for i in range(max(0, len(w) - 2))]
    ref_grams = set()
    for r in refs:
        rw = r.split()
        ref_grams.update(" ".join(rw[i:i + 3]) for i in range(max(0, len(rw) - 2)))
    ground = sum(gm in ref_grams for gm in grams) / len(grams) if grams else float(exact)
    return {"fact": fact, "exact": exact, "ground": ground}


def evaluate(model, tk, items: list[tuple[str, str]], intents: dict, device, temperature=0.0,
             seed=0, bs=512) -> dict:
    """items: (intent_key, question). Returns aggregate metrics + per-item rows."""
    rows = []
    for k in range(0, len(items), bs):
        chunk = items[k:k + bs]
        outs = generate(model, tk, [q for _, q in chunk], temperature=temperature, device=device, seed=seed)
        for (key, q), o in zip(chunk, outs):
            sc = score_answer(o["text"], intents[key])
            rows.append({"intent": key, "q": q, "a": o["text"], "stopped": o["stopped"], **sc})
    n = max(1, len(rows))
    agg = {m: sum(r[m] for r in rows) / n for m in ["fact", "exact", "ground", "stopped"]}
    agg["good"] = sum(r["fact"] and r["stopped"] and r["ground"] >= 0.8 for r in rows) / n
    return {"agg": agg, "rows": rows}
