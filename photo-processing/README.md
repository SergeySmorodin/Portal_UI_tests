# Обработка фото

Пакетный обработчик `process_photos.py` — для фото с телефона
(ориентация по EXIF, свет, контраст, цвет, резкость).

## Установка

```bash
pip install -r requirements.txt
# опционально, для --deskew и --document:
pip install opencv-python
```

## Использование

```bash
# обычные фото: автоориентация + автоконтраст + резкость
python process_photos.py IMG1.jpg IMG2.jpg -o processed

# папка целиком, уменьшить до 2560px, качество 92
python process_photos.py ./input -o ./processed --max-size 2560 --quality 92

# фото документов: сильнее резкость текста (+ CLAHE/шумодав, если есть OpenCV)
python process_photos.py ./input --document --trim

# выровнять наклон: вручную градусами или автоматически (нужен OpenCV)
python process_photos.py *.jpg --rotate 2.5
python process_photos.py *.jpg --deskew

# дополнительно PDF рядом с JPG
python process_photos.py *.jpg --pdf
```

Оригиналы не перезаписываются: результат всегда пишется в `-o` (по умолчанию `processed/`).
Битые/пустые файлы пропускаются с сообщением, остальные обрабатываются дальше.

## Что делает

1. Поворот по EXIF (телефонные фото не получаются боком).
2. Автоконтраст с отсечкой хвостов — убирает «серую вуаль».
3. Мягкое усиление цвета, яркости, контраста и резкости.
4. Опции: `--trim` (обрезать однотонные поля), `--deskew`/`--rotate` (наклон),
   `--document` (режим документа), `--max-size` (ресайз), `--pdf`.
