#!/usr/bin/env python3
"""
Пакетная обработка фото: ориентация по EXIF, автоконтраст, выравнивание
света/цвета, резкость, опционально — выравнивание наклона (deskew),
обрезка однотонных полей и ресайз. Работает без OpenCV (Pillow-only),
deskew/улучшение документа включаются автоматически, если есть cv2.

Примеры:
  python process_photos.py IMG1.jpg IMG2.jpg
  python process_photos.py ./input -o ./output --document
  python process_photos.py *.jpg --max-size 2560 --quality 92 --pdf
  python process_photos.py *.jpg --rotate 2.5        # ручной доворот, градусы
  python process_photos.py *.jpg --deskew            # авто-выравнивание (нужен opencv)

Требуется: Pillow (pip install pillow). Опционально: opencv-python для --deskew/--document+.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

SUPPORTED = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def deskew_cv2(img: Image.Image) -> Image.Image:
    """Выравнивает наклон по доминирующему углу краёв (нужен OpenCV)."""
    arr = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
    gray = cv2.bitwise_not(gray)
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    if not coords:
        return img
    points = cv2.boxPoints(cv2.minAreaRect(max(coords, key=cv2.contourArea)))
    angle = cv2.minAreaRect(max(coords, key=cv2.contourArea))[-1]
    if angle < -45:
        angle = 90 + angle
    if abs(angle) < 0.5 or abs(angle) > 20:  # явно не наклон документа
        return img
    h, w = gray.shape
    M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    rotated = cv2.warpAffine(arr, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(cv2.cvtColor(rotated, cv2.COLOR_BGR2RGB))


def document_enhance_cv2(img: Image.Image) -> Image.Image:
    """CLAHE + легкая денойз-обработка для фото документов (нужен OpenCV)."""
    arr = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(arr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=2.0).apply(l)
    arr = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
    arr = cv2.fastNlMeansDenoisingColored(arr, None, 6, 6, 7, 21)
    return Image.fromarray(cv2.cvtColor(arr, cv2.COLOR_BGR2RGB))


def trim_border(img: Image.Image, tolerance: int = 12) -> Image.Image:
    """Обрезает однотонные поля по краям (фон вокруг документа/объекта)."""
    bg = ImageOps.invert(img.convert("RGB")).convert("L")
    # точки, заметно отличающиеся от чёрного на инверсии = не фон
    mask = bg.point(lambda p: 255 if p > tolerance else 0)
    bbox = mask.getbbox()
    if bbox and bbox != (0, 0, img.width, img.height):
        # оставить небольшой запас 1%
        pad_x, pad_y = img.width // 100, img.height // 100
        x0 = max(0, bbox[0] - pad_x); y0 = max(0, bbox[1] - pad_y)
        x1 = min(img.width, bbox[2] + pad_x); y1 = min(img.height, bbox[3] + pad_y)
        if (x1 - x0) > img.width * 0.3 and (y1 - y0) > img.height * 0.3:
            return img.crop((x0, y0, x1, y1))
    return img


def process_one(src: Path, out_dir: Path, args) -> Path | None:
    try:
        img = Image.open(src)
    except Exception as e:  # пустые/битые файлы — частая причина «фото не открылось»
        print(f"  ! пропуск {src.name}: не читается ({e})")
        return None

    img = ImageOps.exif_transpose(img)  # поворот по EXIF (телефонные фото!)
    img = img.convert("RGB")

    if args.rotate:
        img = img.rotate(args.rotate, resample=Image.BICUBIC, expand=True, fillcolor="white")
    if args.deskew and HAS_CV2:
        img = deskew_cv2(img)
    elif args.deskew:
        print("  ! --deskew пропущен: установите opencv-python")

    if not args.no_enhance:
        # Автоконтраст с отсечкой хвостов — убирает «серую вуаль» снимка
        img = ImageOps.autocontrast(img, cutoff=args.autocontrast_cutoff)
        if args.document and HAS_CV2:
            img = document_enhance_cv2(img)
        # Мягкое усиление: цвет, свет, резкость (порядок важен)
        img = ImageEnhance.Color(img).enhance(1.08 if not args.document else 1.02)
        img = ImageEnhance.Brightness(img).enhance(1.02)
        img = ImageEnhance.Contrast(img).enhance(1.06)
        img = ImageEnhance.Sharpness(img).enhance(1.5 if args.document else 1.25)

    if args.trim:
        img = trim_border(img)

    if args.max_size:
        img.thumbnail((args.max_size, args.max_size), Image.LANCZOS)

    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / (src.stem + ".jpg")
    img.save(dst, "JPEG", quality=args.quality, optimize=True, progressive=True)

    if args.pdf:
        img.save(out_dir / (src.stem + ".pdf"), "PDF", resolution=200.0)
    return dst


def collect(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            files += sorted(f for f in path.iterdir() if f.suffix.lower() in SUPPORTED)
        elif path.suffix.lower() in SUPPORTED:
            files.append(path)
        else:
            print(f"  ! пропуск {p}: не папка и не изображение")
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description="Пакетная обработка фотографий")
    ap.add_argument("inputs", nargs="+", help="Файлы или папки с фото")
    ap.add_argument("-o", "--output", default="processed", help="Папка результата (по умолчанию: processed)")
    ap.add_argument("--max-size", type=int, default=0, help="Макс. сторона, px (0 = без ресайза)")
    ap.add_argument("--quality", type=int, default=90, help="Качество JPEG 1-100 (по умолчанию: 90)")
    ap.add_argument("--rotate", type=float, default=0.0, help="Доворот, градусы (против часовой — минус)")
    ap.add_argument("--deskew", action="store_true", help="Авто-выравнивание наклона (нужен opencv)")
    ap.add_argument("--document", action="store_true", help="Режим документа: CLAHE+шумодав (нужен opencv), резче текст")
    ap.add_argument("--trim", action="store_true", help="Обрезать однотонные поля по краям")
    ap.add_argument("--no-enhance", action="store_true", help="Без автоконтраста/улучшения")
    ap.add_argument("--autocontrast-cutoff", type=int, default=1, help="Отсечка автоконтраста, %% (по умолчанию: 1)")
    ap.add_argument("--pdf", action="store_true", help="Дополнительно сохранять PDF рядом с JPG")
    args = ap.parse_args()

    files = collect(args.inputs)
    if not files:
        print("Нет изображений для обработки.")
        return 1
    if (args.deskew or args.document) and not HAS_CV2:
        print("Подсказка: pip install opencv-python — включит --deskew и --document")

    out_dir = Path(args.output)
    ok = 0
    for f in files:
        print(f"→ {f.name}")
        if process_one(f, out_dir, args):
            ok += 1
    print(f"\nГотово: {ok}/{len(files)} → {out_dir.resolve()}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
