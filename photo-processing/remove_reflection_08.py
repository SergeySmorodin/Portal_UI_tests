#!/usr/bin/env python3
"""
Фото №8 (полный комплект): убрать отражение с выключенного экрана
телефона, обрезать плотнее по предметам и развернуть на 90°.

Координаты экрана и фронтальной камеры измерены по сетке и поиском
яркой точки на обработанном 08_full_kit_box_case.jpg:
экран x 10.6-84.6%, y 49.2-65.1% (от краёв телефона ~1% внутрь),
камера — (82.0%, 56.7%).

Выходы:
  08_full_kit_box_case_noreflection.jpg          — портрет, чисто, плотный кроп
  08_full_kit_rotated_noreflection.jpg           — развёрнут на 90° CCW (телефон вертикально,
                                                   надпись на коробке читается слева направо)
  08_full_kit_rotated_cw_noreflection.jpg        — развёрнут на 90° CW (альтернатива)
  08_phone_upright_noreflection.jpg              — кроп только телефона, вертикально
Канонический 08_full_kit_box_case.jpg заменяется повёрнутой (CCW) версией,
предыдущая версия сохраняется как *_before_reflection_removal.jpg.
"""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC = Path("processed-photos/08_full_kit_box_case.jpg")
OUT_DIR = Path("processed-photos")
BACKUP = OUT_DIR / "08_full_kit_box_case_before_reflection_removal.jpg"

# экран (в % ширины/высоты), камера, плотный кроп по всем предметам
X0, Y0, X1, Y1 = 10.6, 49.2, 84.6, 65.1
RADIUS_PX = 38
CAMERA_DOT = (82.0, 56.7)
TIGHT_CROP = (0.5, 0.0, 94.0, 100.0)
# кроп только телефона (с небольшим запасом стола), из полных координат
PHONE_CROP = (8.0, 46.8, 87.5, 67.3)


def clean_screen(img):
    h, w = img.shape[:2]
    x0, y0 = int(w * X0 / 100), int(h * Y0 / 100)
    x1, y1 = int(w * X1 / 100), int(h * Y1 / 100)

    mask_img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask_img).rounded_rectangle([x0, y0, x1, y1], radius=RADIUS_PX, fill=255)
    mask_img = mask_img.filter(ImageFilter.GaussianBlur(6))
    mask = (np.asarray(mask_img).astype(np.float32) / 255.0)[..., None]

    u = np.broadcast_to(np.linspace(0, 1, x1 - x0)[None, :], (y1 - y0, x1 - x0))
    v = np.broadcast_to(np.linspace(0, 1, y1 - y0)[:, None], (y1 - y0, x1 - x0))
    band = np.exp(-(((u + v) / 2 - 0.35) ** 2) / (2 * 0.18 ** 2))
    val = 30 - 11 * v - 5 * u + 7 * band
    val = val + np.random.default_rng(7).normal(0, 1.8, val.shape)
    glass = np.clip(val, 4, 60)
    synth = np.stack([glass, glass, glass * 1.04], axis=-1)

    out = img.astype(np.float32)
    out[y0:y1, x0:x1] = (out[y0:y1, x0:x1] * (1 - mask[y0:y1, x0:x1])
                        + synth * mask[y0:y1, x0:x1])

    cx, cy = int(w * CAMERA_DOT[0] / 100), int(h * CAMERA_DOT[1] / 100)
    overlay = out.copy()
    cv2.circle(overlay, (cx, cy), 9, (95, 95, 100), -1)
    cv2.circle(overlay, (cx, cy), 5, (55, 55, 60), -1)
    soft = cv2.GaussianBlur(overlay, (0, 0), 3)
    alpha = np.zeros((h, w), np.float32)
    cv2.circle(alpha, (cx, cy), 13, 1.0, -1)
    alpha = cv2.GaussianBlur(alpha, (0, 0), 4)[..., None]
    out = out * (1 - alpha) + soft * alpha
    return np.clip(out, 0, 255).astype(np.uint8)


def crop_pct(img, box):
    h, w = img.shape[:2]
    x0, y0, x1, y1 = (int(w * box[0] / 100), int(h * box[1] / 100),
                      int(w * box[2] / 100), int(h * box[3] / 100))
    return img[y0:y1, x0:x1]


def save(img, name):
    path = OUT_DIR / name
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"{name}  {img.shape[1]}x{img.shape[0]}")
    return path


def main():
    orig = cv2.imread(str(SRC))
    if orig is None:
        raise SystemExit(f"не читается {SRC}")
    cv2.imwrite(str(BACKUP), orig, [cv2.IMWRITE_JPEG_QUALITY, 92])

    cleaned = clean_screen(orig)

    # телефон вертикально: кроп телефона и поворот CCW (верх телефона был справа)
    phone = cv2.rotate(crop_pct(cleaned, PHONE_CROP), cv2.ROTATE_90_COUNTERCLOCKWISE)
    save(phone, "08_phone_upright_noreflection.jpg")

    # плотный кроп всего комплекта, затем повороты на 90°
    tight = crop_pct(cleaned, TIGHT_CROP)
    save(tight, "08_full_kit_box_case_noreflection.jpg")
    ccw = cv2.rotate(tight, cv2.ROTATE_90_COUNTERCLOCKWISE)
    save(ccw, "08_full_kit_rotated_noreflection.jpg")
    save(cv2.rotate(tight, cv2.ROTATE_90_CLOCKWISE),
         "08_full_kit_rotated_cw_noreflection.jpg")

    # канонический 08 в наборе — развёрнутая (CCW) версия: телефон вертикально,
    # надпись на коробке читается слева направо
    save(ccw, "08_full_kit_box_case.jpg")
    print("backup:", BACKUP.name)


if __name__ == "__main__":
    main()
