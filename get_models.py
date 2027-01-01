"""Модели для PDF, сканов и фото (около 1 ГБ). Скачиваются один раз: python get_models.py"""
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent / "models"
HF = "https://huggingface.co/openai/privacy-filter/resolve/main/"
OCR = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/"
FILES = {**{f.split("/")[-1]: HF + f for f in ("tokenizer.json", "config.json", "onnx/model_q4.onnx", "onnx/model_q4.onnx_data")},
         **{f"{x}_rec.onnx": f"{OCR}{x}_PP-OCRv5_rec_mobile.onnx" for x in ("eslav", "latin")}}


def get(name, url):
    dst, tmp = HERE / name, HERE / (name + ".part")
    if dst.exists():
        print(f"{name}: уже есть")
        return
    with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
        size, done = int(r.headers.get("Content-Length") or 0), 0
        while block := r.read(1 << 20):
            f.write(block)
            done += len(block)
            print(f"\r{name}: {done >> 20} из {size >> 20} МБ", end="", flush=True)
    print()
    if size and done != size:
        raise OSError(f"{name}: файл скачался не целиком")
    tmp.replace(dst)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    HERE.mkdir(exist_ok=True)
    try:
        for n, u in FILES.items():
            get(n, u)
    except OSError as e:
        raise SystemExit(f"\nНе скачалось: {e}. Проверьте сеть и запустите ещё раз, готовые файлы повторно не качаются.")
    print("Готово.")
