"""Слой 3: вторая нейросеть, OpenAI Privacy Filter (Apache 2.0), работает на процессоре этого компьютера. Понимает десятки языков."""
import json
from functools import lru_cache

import numpy as np

from .ocr import MODELS

FILES = ("model_q4.onnx", "model_q4.onnx_data", "tokenizer.json", "config.json")
KIND = {"private_person": "ФИО", "private_address": "АДРЕС", "private_email": "EMAIL", "private_phone": "ТЕЛЕФОН",
        "private_url": "АККАУНТ", "account_number": "НОМЕР", "private_date": "ДАТА", "secret": "НОМЕР"}
SIZE, EDGE = 700, 130   # модель смотрит на 128 слов в каждую сторону, поэтому на стыках нужен запас


def ready():
    return all((MODELS / f).exists() for f in FILES)


@lru_cache(None)
def _load():
    from tokenizers import Tokenizer
    from .ocr import _session
    lab = json.loads((MODELS / "config.json").read_text("utf-8"))["id2label"]
    names = ["O" if lab[str(i)] == "O" else lab[str(i)][2:] for i in range(len(lab))]
    kinds = sorted(set(names) - {"O"})
    fold = np.zeros((len(names), len(kinds) + 1), np.float32)   # B-, I-, E-, S- одного вида складываем
    for i, n in enumerate(names):
        fold[i, 0 if n == "O" else kinds.index(n) + 1] = 1
    return _session(MODELS / "model_q4.onnx"), Tokenizer.from_file(str(MODELS / "tokenizer.json")), kinds, fold


@lru_cache(4)
def _prob(text):
    """Вероятности по словам. Запоминаем: порогов два, а считать хватит один раз."""
    s, tk, kinds, fold = _load()
    e = tk.encode(text, add_special_tokens=False)
    ids = e.ids
    prob = np.zeros((len(ids), fold.shape[1]), np.float32)
    a = 0
    while ids:
        b = min(len(ids), a + SIZE)
        x = np.array([ids[a:b]], np.int64)
        r = s.run(None, {"input_ids": x, "attention_mask": np.ones_like(x)})[0][0]
        p = np.exp(r - r.max(1, keepdims=True))
        p = p / p.sum(1, keepdims=True) @ fold
        lo = 0 if a == 0 else EDGE
        prob[a + lo:b] = p[lo:]
        if b == len(ids):
            break
        a = b - 2 * EDGE
    return prob, e.offsets, kinds


def find(text, least=0.35):
    """-> [(начало, конец, вид, уверенность)]. Порог ниже половины: лишняя метка дешевле пропуска."""
    prob, off, kinds = _prob(text)
    out = []
    for i, p in enumerate(prob):
        if p[0] > 1 - least:
            continue
        k, (x, y) = int(p[1:].argmax()), off[i]
        q = float(1 - p[0])
        if out and out[-1][2] == k and out[-1][4] == i - 1:
            out[-1][1], out[-1][4] = max(y, out[-1][1]), i
            out[-1][3] = max(out[-1][3], q)
        else:
            out.append([x, y, k, q, i])
    res = []
    for x, y, k, q, _ in out:
        while x < y and not (text[x].isalnum() or text[x] in "+(@"):
            x += 1
        while y > x and not (text[y - 1].isalnum() or text[y - 1] == ")"):
            y -= 1
        if y > x:
            # слово режем только целиком
            while x and text[x - 1].isalnum() and text[x].isalnum():
                x -= 1
            while y < len(text) and text[y].isalnum() and text[y - 1].isalnum():
                y += 1
            res.append((x, y, KIND[kinds[k]], q))
    return res
