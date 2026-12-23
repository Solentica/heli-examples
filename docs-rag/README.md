# Локальный RAG по папке документов (API Heli)

Минимальный RAG без внешней векторной БД: индекс в JSON, поиск фрагментов по косинусной близости в чистом Python, ответ модели строго по найденным `.md` и `.txt`. [Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=docs-rag) — более 1 500 моделей, а также модели для изображений, видео, аудио и 3D, OpenAI-совместимый API, без VPN, оплата в рублях.

Описание шаблона на сайте: [страница шаблона](https://getheli.ru/templates/docs-rag?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=docs-rag).

Ключ сразу после регистрации; первые запросы — после пополнения картой или СБП от 10 ₽ или тест-счёта по ИНН от 1 ₽. При нулевом балансе API возвращает `402`.

## Быстрый старт

```bash
cd docs-rag
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
export HELI_API_KEY=sk-heli-ВАШ_КЛЮЧ
python rag.py index examples/docs --index examples/index.json
python rag.py ask "Сколько дней на возврат?" --index examples/index.json
```

По умолчанию чат — `thinkingmachines/inkling-2-mini`, эмбеддинги — `openai/text-embedding-3-small`. Переопределение:

```bash
export HELI_MODEL=google/gemma-4-26b-a4b-it:free
export HELI_EMBED_MODEL=nvidia/nemotron-3.5-embed-1b:free
python rag.py ask "Срок доставки?" --index examples/index.json
```

(Суффикс `:free` — когда соответствующие слаги есть в каталоге.)

## Фрагмент интеграции

```python
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["HELI_API_KEY"],
    base_url=os.getenv("HELI_BASE_URL", "https://getheli.ru/v1"),
)
emb = client.embeddings.create(
    model=os.getenv("HELI_EMBED_MODEL", "openai/text-embedding-3-small"),
    input=["текст фрагмента"],
)
```

Актуальные слаги и цены — [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=docs-rag) и список `getheli.ru/models.json`.

Тесты: `python -m pytest test_rag.py`.

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=docs-rag)