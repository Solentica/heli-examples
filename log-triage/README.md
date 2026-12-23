# Разбор логов и git diff в JSON (API Heli)

CLI на Python: загружаете фрагмент лога сервера или `git diff`, получаете структурированный JSON по каждому фрагменту и оценку стоимости запроса в рублях. Один ключ `sk-heli-…` открывает [Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=log-triage) — более 1 500 моделей, а также модели для изображений, видео, аудио и 3D, без VPN, оплата в рублях.

Описание шаблона на сайте: [страница шаблона](https://getheli.ru/templates/log-triage?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=log-triage).

Ключ сразу после регистрации; первые запросы — после пополнения картой или СБП от 10 ₽ или тест-счёта по ИНН от 1 ₽. При нулевом балансе API возвращает `402`.

## Быстрый старт

```bash
cd log-triage
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # вписать HELI_API_KEY, .env не коммитить
python triage.py examples/app.sample.log
python triage.py examples/sample.diff --kind diff --output report.json
```

Модель задаётся переменной `HELI_MODEL` (по умолчанию `google/gemma-4-26b-a4b-it`). После появления моделей с суффиксом `:free` в каталоге можно переключиться без правки кода, например: `HELI_MODEL=google/gemma-4-26b-a4b-it:free python triage.py examples/app.sample.log`.

## Пример (Python)

```python
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["HELI_API_KEY"],
    base_url=os.getenv("HELI_BASE_URL", "https://getheli.ru/v1"),
)
# См. triage.py — response_format json_object, temperature=0
```

## Пример (curl)

Скрипт использует Chat Completions; для проверки ключа и модели:

```bash
export HELI_API_KEY=sk-heli-ВАШ_КЛЮЧ
export HELI_BASE_URL=https://getheli.ru/v1
curl "$HELI_BASE_URL/chat/completions" \
  -H "Authorization: Bearer $HELI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"google/gemma-4-26b-a4b-it","messages":[{"role":"user","content":"ping"}]}'
```

## Параметры CLI

| Флаг | Назначение |
|------|------------|
| `input` | Путь к файлу или `-` для stdin |
| `--kind log\|diff` | Тип анализа (если не указан — авто по `diff --git`) |
| `--chunk-chars` | Размер фрагмента по строкам (по умолчанию 6000) |
| `--concurrency` | Параллельные запросы (по умолчанию 2), порядок фрагментов сохраняется |
| `--output` | Файл отчёта (иначе stdout) |

Оценка стоимости в поле `usage.estimated_cost_rub` опирается на встроенные тарифы документированных моделей и при возможности на `getheli.ru/models.json`.

Тесты без сети: `python -m pytest test_triage.py` или `python -m unittest test_triage.py`.

Документация API: [getheli.ru/docs](https://getheli.ru/docs?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=log-triage).

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=log-triage)