#!/usr/bin/env python3
"""
Убирает отражение фотографа/монитора с выключенного экрана телефона
на фото №2 (02_case_and_phone.jpg).

Экран выключен и должен быть однородно чёрным, поэтому область экрана
(прямоугольник со скруглёнными углами, измерен по сетке) заменяется
синтетическим чёрным стеклом: мягкий градиент + очень широкая слабая
диагональная «полоса блика» + мелкое зерно, как у исходного снимка.
Рамка телефона, фронтальная камера (точка справа) и фон не трогаются;
край маски растушёван примерно на 15 px.
"""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

BACKUP_SRC = Path("processed-photos/02_case_and_phone_before_reflection_removal.jpg")
SRC = BACKUP_SRC if BACKUP_SRC.exists() else Path("processed-photos/02_case_and_phone.jpg")
DST = Path("processed-photos/02_case_and_phone_noreflection.jpg")
BACKUP = Path("processed-photos/02_case_and_phone_before_reflection_removal.jpg")

# Границы области экрана в % от ширины/высоты обработанного фото (по сетке)
X0, Y0, X1, Y1 = 6.4, 57.4, 94.2, 92.5
RADIUS_PX = 65
CAMERA_DOT = (91.6, 74.0)  # x%, y% — фронтальная камера


def main():
    img = cv2.imread(str(SRC))
    h, w = img.shape[:2]
    x0, y0 = int(w * X0 / 100), int(h * Y0 / 100)
    x1, y1 = int(w * X1 / 100), int(h * Y1 / 100)

    # --- маска экрана: скруглённый прямоугольник + растушёвка края ---
    mask_img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask_img).rounded_rectangle(
        [x0, y0, x1, y1], radius=RADIUS_PX, fill=255)
    mask_img = mask_img.filter(ImageFilter.GaussianBlur(8))
    mask = (np.asarray(mask_img).astype(np.float32) / 255.0)[..., None]

    # --- синтетическое чёрное стекло ---
    u = np.linspace(0, 1, x1 - x0)[None, :]
    v = np.linspace(0, 1, y1 - y0)[:, None]
    u = np.broadcast_to(u, (y1 - y0, x1 - x0))
    v = np.broadcast_to(v, (y1 - y0, x1 - x0))
    band = np.exp(-(((u + v) / 2 - 0.35) ** 2) / (2 * 0.18 ** 2))
    val = 30 - 11 * v - 5 * u + 7 * band
    rng = np.random.default_rng(42)
    val = val + rng.normal(0, 1.8, val.shape)  # зерно против «бандинга» градиента
    glass = np.clip(val, 4, 60)
    synth = np.stack([glass, glass, glass * 1.04], axis=-1)  # BGR, лёгкий холодный оттенок

    out = img.astype(np.float32)
    roi = out[y0:y1, x0:x1]
    blended = roi * (1 - mask[y0:y1, x0:x1]) + synth * mask[y0:y1, x0:x1]
    out[y0:y1, x0:x1] = blended

    # --- вернуть фронтальную камеру мягкой серой точкой ---
    cx, cy = int(w * CAMERA_DOT[0] / 100), int(h * CAMERA_DOT[1] / 100)
    overlay = out.copy()
    cv2.circle(overlay, (cx, cy), 10, (95, 95, 100), -1)
    cv2.circle(overlay, (cx, cy), 6, (55, 55, 60), -1)
    soft = cv2.GaussianBlur(overlay, (0, 0), 3)
    alpha = np.zeros((h, w), np.float32)
    cv2.circle(alpha, (cx, cy), 14, 1.0, -1)
    alpha = cv2.GaussianBlur(alpha, (0, 0), 4)[..., None]
    out = out * (1 - alpha) + soft * alpha

    out = np.clip(out, 0, 255).astype(np.uint8)

    BACKUP.write_bytes(SRC.read_bytes())
    cv2.imwrite(str(DST), out, [cv2.IMWRITE_JPEG_QUALITY, 92])
    # канонический файл 02 в наборе тоже заменяем очищенной версией
    cv2.imwrite(str(SRC), out, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"{DST} (+ backup {BACKUP.name}, canonical {SRC.name} updated) {out.shape[1]}x{out.shape[0]}")


if __name__ == "__main__":
    main()
