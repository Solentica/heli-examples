# Генерация видео по API (Video API Heli)

Шаблон на Python и примеры curl: оценка стоимости до запуска (`POST /videos/estimate`), жёсткий потолок в рублях (`max_cost_rub`), создание задачи (`POST /videos`), опрос статуса (`GET /videos/{id}`), отмена и скачивание MP4 по `content_url`. Один ключ `sk-heli-…` открывает [Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=video-api) — более 1 500 моделей, а также модели для изображений, видео, аудио и 3D, без VPN, оплата в рублях.

Описание шаблона на сайте: [страница шаблона](https://getheli.ru/templates/video-api?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=video-api).

**Без кода в браузере:** перед интеграцией удобно проверить промпты в [веб-студии видео без кода](https://getheli.ru/app/playground?tab=video&utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=video-api) (PixVerse V6, Veo 3.1, Kling, Grok, Wan, Seedance — выбор длительности и разрешения, расчёт цены до запуска и скачивание MP4 прямо в браузере).

Ключ сразу после регистрации; первые запросы — после пополнения картой или СБП от 10 ₽ или тест-счёта по ИНН от 1 ₽. При нулевом балансе API возвращает `402`.

## Быстрый старт

```bash
cd video-api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # вписать HELI_API_KEY, .env не коммитить
```

Base URL по умолчанию: `https://getheli.ru/v1` (переменная `HELI_BASE_URL`).

## Оценка стоимости (CLI)

```bash
python generate_video.py estimate --duration 5 --max-cost-rub 100
python generate_video.py estimate --json
```

## Генерация MP4 (CLI)

```bash
# Только оценка, без списания
python generate_video.py generate --prompt "Закат над морем, камера медленно наезжает" --dry-run

python generate_video.py generate \
  --prompt "Город в стиле киберпанк, дождь, неон" \
  --model pixverse/c1/text-to-video \
  --duration 5 \
  --max-cost-rub 100 \
  --out result.mp4
```

Отмена активной задачи:

```bash
python generate_video.py cancel video_xxxxxxxx
```

## Примеры (curl)

```bash
export HELI_API_KEY=sk-heli-ВАШ_КЛЮЧ
export HELI_BASE_URL=https://getheli.ru/v1

curl "$HELI_BASE_URL/videos/estimate" \
  -H "Authorization: Bearer $HELI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"pixverse/c1/text-to-video","duration":5,"max_cost_rub":100}'

curl "$HELI_BASE_URL/videos" \
  -H "Authorization: Bearer $HELI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model":"pixverse/c1/text-to-video",
    "prompt":"Тихий лес, туман, утренний свет",
    "duration":5,
    "max_cost_rub":100
  }'

curl "$HELI_BASE_URL/videos/video_ВАШ_ID" \
  -H "Authorization: Bearer $HELI_API_KEY"
```

MP4 по `content_url` скачивается тем же заголовком `Authorization: Bearer $HELI_API_KEY`.

## Видеомодели и ориентиры по цене (₽/сек)

Проверено 21.12.2026 по [каталогу видеомоделей Heli](https://getheli.ru/models/video?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=video-api). Точная сумма зависит от длительности, разрешения и опций в запросе и в ответе `estimate`.

| Модель | Ориентир, ₽/сек |
|--------|------------------|
| `pixverse/c1/text-to-video` | ≈3,5–5,5 |
| `x-ai/grok-imagine-video-1.5-lite` | 3–19,5 |
| `bytedance/seedance-2.0-mini` | 5–10,5 |
| `alibaba/wan-3.0` | 7–28 |
| `google/veo-3.1-lite` | 11,5 |
| `pixverse/v6/text-to-video` | ≈11,5–17 |

Перед запуском генерации вызывайте `POST /videos/estimate` и задавайте `max_cost_rub`: если резерв превышает лимит, API вернёт `within_max_cost: false` на оценке или `error.code: max_cost_exceeded` (HTTP 400) при создании.

Для текстовых задач и прототипов в каталоге есть [бесплатные модели Heli за 0 ₽](https://getheli.ru/free?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=video-api). Подробности по Video API: [документация Video API](https://getheli.ru/docs/video?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=video-api).

Тесты без сети: `python -m pytest test_generate_video.py` или `python -m unittest test_generate_video.py`.

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=video-api)