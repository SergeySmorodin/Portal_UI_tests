#!/usr/bin/env python3
"""
Обработка фото объявления Samsung Galaxy S23+ (image-1..8.jpeg):
лёгкое выравнивание (углы измерены по линиям Hough), подъём теней для
чёрного корпуса, CLAHE, резкость, плотная обрезка вокруг телефона,
ресайз до 2560px. Отдельно — версии с заблюренными IMEI/серийником/MAC
для публичной публикации.

Запуск:  .venv/bin/python photo-processing/process_s23_listing.py <вход_папка> <выход_папка>
"""
import sys
from pathlib import Path

import cv2
import numpy as np

# файл: (имя_выхода, угол_доворота_cv2_град, crop_% (x0,y0,x1,y1), gamma, clahe_clip, sat)
JOBS = {
    "image-1.jpeg": ("01_status_screen.jpg",        0.9, (16, 0, 87, 100), 0.95, 1.5, 1.05),
    "image-2.jpeg": ("02_case_and_phone.jpg",      -1.8, ( 1, 4, 97,  88), 0.84, 2.0, 1.04),
    "image-3.jpeg": ("03_back_samsung.jpg",         0.0, (15, 2, 81,  97), 0.82, 2.0, 1.03),
    "image-4.jpeg": ("04_lock_screen.jpg",         -1.0, (19, 0, 90,  98), 0.96, 1.5, 1.08),
    "image-5.jpeg": ("05_home_screen.jpg",          0.0, (18, 0, 90,  99), 0.96, 1.5, 1.08),
    "image-6.jpeg": ("06_about_phone.jpg",          0.0, (18, 0, 86, 100), 0.95, 1.5, 1.05),
    "image-7.jpeg": ("07_device_maintenance.jpg",   0.0, (16, 0, 87, 100), 0.95, 1.5, 1.05),
    "image-8.jpeg": ("08_full_kit_box_case.jpg",   -0.9, ( 3, 1, 72, 100), 0.88, 1.8, 1.04),
}

# Прямоугольники (в % координат ИСХОДНИКА) с идентификаторами для блюра
REDACTIONS = {
    "image-1.jpeg": [  # EID, MAC Wi-Fi, MAC Bluetooth, серийный номер
        (18, 23.6, 66, 26.2), (18, 38.0, 45, 41.0),
        (18, 46.0, 45, 49.0), (18, 63.2, 42, 65.2)],
    "image-3.jpeg": [  # мелкий принт IMEI внизу задней панели
        (40, 83.5, 60, 85.8)],
    "image-6.jpeg": [  # серийный номер, IMEI 1, IMEI 2
        (58, 20.0, 77, 24.0), (54, 27.0, 74, 30.0), (54, 34.5, 74, 37.5)],
}


def enhance(img, gamma, clip, sat):
    # gamma: подъём теней (чёрный корпус не превращается в серый)
    lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)], dtype=np.uint8)
    img = cv2.LUT(img, lut)
    # CLAHE по каналу L — локальный контраст без выбивания экранов
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8)).apply(l)
    img = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
    # насыщенность
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * sat, 0, 255)
    img = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
    # мягкая резкость (unsharp)
    blur = cv2.GaussianBlur(img, (0, 0), 3)
    img = cv2.addWeighted(img, 1.6, blur, -0.6, 0)
    return img


def redact(img, boxes):
    h, w = img.shape[:2]
    out = img.copy()
    for x0, y0, x1, y1 in boxes:
        X0, Y0 = int(w * x0 / 100), int(h * y0 / 100)
        X1, Y1 = int(w * x1 / 100), int(h * y1 / 100)
        roi = out[Y0:Y1, X0:X1]
        if roi.size == 0:
            continue
        small = cv2.resize(roi, (max(4, roi.shape[1] // 14), max(4, roi.shape[0] // 14)),
                             interpolation=cv2.INTER_AREA)
        out[Y0:Y1, X0:X1] = cv2.resize(small, (roi.shape[1], roi.shape[0]),
                                       interpolation=cv2.INTER_NEAREST)
        cv2.rectangle(out, (X0, Y0), (X1, Y1), (235, 235, 235), -1) if False else None
    return out


def process(src_dir: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    red_dir = out_dir / "redacted"
    for name, (out_name, angle, crop, gamma, clip, sat) in JOBS.items():
        img = cv2.imread(str(src_dir / name))
        if img is None:
            print(f"  ! не читается {name}")
            continue
        h, w = img.shape[:2]

        # версии с блюром идентификаторов делаем ДО обрезки/ресайза
        red_src = redact(img, REDACTIONS[name]) if name in REDACTIONS else None

        if angle:
            M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
            img = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR,
                                 borderMode=cv2.BORDER_REPLICATE)
            if red_src is not None:
                red_src = cv2.warpAffine(red_src, M, (w, h), flags=cv2.INTER_LINEAR,
                                         borderMode=cv2.BORDER_REPLICATE)
        img = enhance(img, gamma, clip, sat)
        if red_src is not None:
            red_src = enhance(red_src, gamma, clip, sat)

        x0, y0, x1, y1 = (int(w * crop[0] / 100), int(h * crop[1] / 100),
                          int(w * crop[2] / 100), int(h * crop[3] / 100))
        img = img[y0:y1, x0:x1]
        # ресайз: макс. сторона 2560
        scale = 2560 / max(img.shape[:2])
        if scale < 1:
            img = cv2.resize(img, (int(img.shape[1] * scale), int(img.shape[0] * scale)),
                             interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(out_dir / out_name), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        print(f"{name} -> {out_name}  {img.shape[1]}x{img.shape[0]}")

        if red_src is not None:
            red_src = red_src[y0:y1, x0:x1]
            scale = 2560 / max(red_src.shape[:2])
            if scale < 1:
                red_src = cv2.resize(red_src, (int(red_src.shape[1] * scale),
                                               int(red_src.shape[0] * scale)),
                                     interpolation=cv2.INTER_AREA)
            red_dir.mkdir(exist_ok=True)
            cv2.imwrite(str(red_dir / out_name), red_src, [cv2.IMWRITE_JPEG_QUALITY, 92])
            print(f"   redacted -> redacted/{out_name}")


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/arena-coding-uploads")
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("processed-photos")
    process(src, out)
