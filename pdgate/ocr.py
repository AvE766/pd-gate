"""Распознавание сканов на этом компьютере. Строки находит PP-OCR, каждую читают две модели (русская и латиница), берём более уверенную.

Сеть не используется: все модели лежат в папке models/ и в пакете rapidocr.
"""
import math
import os
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

MODELS = Path(os.environ.get("PDGATE_MODELS") or Path(__file__).parent.parent / "models")
CYR = re.compile("[А-Яа-яЁё]")
LAT = re.compile("[A-Za-zÀ-ž]")
# буквы, одинаковые на вид: слово из одних двойников читаем по соседям
TWIN = str.maketrans("АВЕКМНОРСТУХаеорсухі", "ABEKMHOPCTYXaeopcyxi")
BACK = str.maketrans("ABEKMHOPCTYXaeopcyx", "АВЕКМНОРСТУХаеорсух")


def _session(path):
    import onnxruntime as ort
    o = ort.SessionOptions()
    # компьютером в это время пользуются: немного потоков, память после работы возвращаем
    o.intra_op_num_threads = int(os.environ.get("PDGATE_THREADS") or 2)
    o.enable_cpu_mem_arena = False
    o.add_session_config_entry("session.intra_op.allow_spinning", "0")
    o.log_severity_level = 3
    return ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])


@lru_cache(None)
def _rec(lang):
    s = _session(MODELS / f"{lang}_rec.onnx")
    chars = s.get_modelmeta().custom_metadata_map["character"].splitlines()
    return s, ["", *chars, " "], s.get_inputs()[0].name


@lru_cache(None)
def _det():
    from rapidocr import RapidOCR
    return RapidOCR(params={"Global.use_cls": False, "Global.log_level": "critical", "Global.max_side_len": 3200, "EngineConfig.onnxruntime.intra_op_num_threads": int(os.environ.get("PDGATE_THREADS") or 2),
                            "Det.limit_side_len": 1600, "Det.limit_type": "min", "Det.box_thresh": 0.4, "Det.thresh": 0.25, "Det.unclip_ratio": 1.7})


def gentle():
    """Приоритет ниже обычного: остальные программы не тормозят."""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)


def ready():
    return all((MODELS / f"{x}_rec.onnx").exists() for x in ("eslav", "latin"))


def boxes(img):
    """Четырёхугольники строк."""
    r = _det()(img, use_det=True, use_cls=False, use_rec=False)
    return [] if r.boxes is None else [np.array(b, np.float32) for b in r.boxes]


def crop(img, q):
    import cv2
    w = int(max(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[3] - q[2])))
    h = int(max(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2])))
    if w < 3 or h < 3:
        return None
    M = cv2.getPerspectiveTransform(q, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    return cv2.warpPerspective(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)


def read(crops, lang):
    """-> [(буквы, уверенность каждой, доля ширины каждой)]"""
    import cv2
    s, chars, inp = _rec(lang)
    out = [None] * len(crops)
    order = sorted(range(len(crops)), key=lambda i: crops[i].shape[1] / crops[i].shape[0])
    for k in range(0, len(order), 8):
        part = order[k:k + 8]
        width = max(math.ceil(48 * crops[i].shape[1] / crops[i].shape[0]) for i in part)
        width = max(48, min(width, 3200))
        batch = np.zeros((len(part), 3, 48, width), np.float32)
        ws = []
        for n, i in enumerate(part):
            c = crops[i]
            w = max(4, min(width, math.ceil(48 * c.shape[1] / c.shape[0])))
            batch[n, :, :, :w] = (cv2.resize(c, (w, 48)).astype(np.float32) / 127.5 - 1).transpose(2, 0, 1)
            ws.append(w)
        prob = s.run(None, {inp: batch})[0]
        steps = prob.shape[1]
        for n, i in enumerate(part):
            best, conf, last, txt, cs, xs = prob[n].argmax(1), prob[n].max(1), 0, [], [], []
            for t, b in enumerate(best):
                if b and b != last:
                    txt.append(chars[b] if b < len(chars) else " ")
                    cs.append(float(conf[t]))
                    xs.append(min(1.0, (t + 0.5) / steps * width / ws[n]))
                last = b
            out[i] = ("".join(txt), cs, xs) if all(len(c) == 1 for c in txt) else ("".join(c[:1] or " " for c in txt), cs, xs)
    return out


def score(r):
    return sum(r[1]) / len(r[1]) if r[1] else 0.0


def pick(a, b):
    """a — русская модель, b — латинская. Кириллицу умеет только первая, акценты только вторая."""
    sa, sb = score(a), score(b)
    cyr, lat = len(CYR.findall(a[0])), len(LAT.findall(a[0]))
    if cyr >= 3 and cyr >= lat * 0.5 and sa > 0.55:
        return a
    if cyr and any(len(CYR.findall(w)) > 2 for w in a[0].split()) and sa > 0.8:
        return a
    return b if sb >= sa - 0.06 else a


def unmix(s):
    """«Договоp», «ООО Bектор»: чужие буквы-двойники внутри слова приводим к алфавиту слова."""
    def fix(m):
        w = m[0]
        c, l = len(CYR.findall(w)), len(LAT.findall(w))
        if not c or not l:
            return w
        return w.translate(BACK) if c >= l else w.translate(TWIN)
    return re.sub(r"[^\W\d_]+", fix, s)


def turn(img):
    """Страница лежит на боку или вверх ногами: пробуем четыре поворота, выбираем самый читаемый."""
    qs = boxes(img)
    if not qs:
        return img, qs, 0
    tall = sum(np.linalg.norm(q[0] - q[3]) > 1.5 * np.linalg.norm(q[0] - q[1]) for q in qs)

    def value(im, bs):
        top = sorted(bs, key=lambda q: -np.linalg.norm(q[0] - q[1]))[:8]
        cs = [c for c in (crop(im, q) for q in top) if c is not None and c.shape[1] > c.shape[0]]
        if not cs:
            return 0
        a, b = read(cs, "eslav"), read(cs, "latin")
        return float(np.mean([max(score(x), score(y)) * (len(x[0]) > 2) for x, y in zip(a, b)]))
    side = tall > len(qs) / 2
    base = 0 if side else value(img, qs)
    if base > 0.8:
        return img, qs, 0
    best = (base, 0, img, qs)
    for k in ((1, 3) if side else (2,)):
        im = np.ascontiguousarray(np.rot90(img, k))
        bs = boxes(im)
        v = value(im, bs)
        if v > best[0] + 0.05:
            best = (v, k, im, bs)
    return best[2], best[3], best[1]


def straighten(img, qs):
    """Небольшой наклон листа выравниваем: от этого зависит порядок строк и колонок."""
    import cv2
    an = [math.degrees(math.atan2(q[1][1] - q[0][1], q[1][0] - q[0][0])) for q in qs if np.linalg.norm(q[1] - q[0]) > 150]
    a = float(np.median(an)) if an else 0
    if abs(a) < 0.15 or abs(a) > 15:
        return img, qs
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1)
    img = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
    return img, [cv2.transform(q[None], M)[0].astype(np.float32) for q in qs]


def lines(img):
    """img: BGR. -> (выпрямленная страница, [(буквы, [уверенность], [(x0, y0, x1, y1) буквы])])"""
    img, qs, _ = turn(img)
    img, qs = straighten(img, qs)
    keep, cs = [], []
    for q in qs:
        c = crop(img, q)
        if c is not None:
            keep.append(q)
            cs.append(c)
    if not cs:
        return img, []
    ru, la = read(cs, "eslav"), read(cs, "latin")
    out = []
    for q, a, b in zip(keep, ru, la):
        t, cf, xs = pick(a, b)
        if not t.strip():
            continue
        t = unmix(t)
        # буква занимает место между серединами промежутков с соседями
        mid = [0.0] + [(x + y) / 2 for x, y in zip(xs, xs[1:])] + [1.0]
        bs = []
        for i in range(len(t)):
            p = [q[0] + (q[1] - q[0]) * mid[i], q[0] + (q[1] - q[0]) * mid[i + 1], q[3] + (q[2] - q[3]) * mid[i], q[3] + (q[2] - q[3]) * mid[i + 1]]
            bs.append((float(min(v[0] for v in p)), float(min(v[1] for v in p)), float(max(v[0] for v in p)), float(max(v[1] for v in p))))
        out.append((t, cf, bs))
    return img, out
