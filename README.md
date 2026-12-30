# Heli API Examples — OpenAI-совместимый API с оплатой в рублях, без VPN

Примеры кода и настройки интеграций для [Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) — OpenAI-совместимого API к более 1 500 моделей, а также модели для изображений, видео, аудио и 3D. Один ключ `sk-heli-...`, base URL `https://getheli.ru/v1`, оплата в рублях: картой российского банка, через СБП или по счёту для ИП и ООО. Модели ChatGPT (OpenAI), Claude (Anthropic), Gemini, DeepSeek и другие доступны из России без VPN.

Для подключения достаточно заменить base URL на `https://getheli.ru/v1` и подставить ключ Heli. Код на официальных SDK OpenAI, LangChain, n8n и Cursor продолжает работать без переписывания.

## Студия Heli — тестируйте модели в браузере без кода

Запущена **[Студия Heli](https://getheli.ru/app/playground?utm_source=github&utm_medium=readme&utm_campaign=studio_launch_2026_12)** — единое окно прямо в личном кабинете, работает без VPN и подписок.

- **Более 1 500 моделей** в одном интерфейсе: Чат, Картинки, Видео, Аудио.
- **Цена в рублях до запуска** — предварительный расчёт стоимости виден до отправки запроса или генерации.
- **«Сравнить 2»** — сопоставление ответов двух моделей на одном промпте рядом.
- **Кнопка «Код API»** (`cURL`, `Python`, `TypeScript`) в один клик — удобно сначала пощупать модель и подобрать промпт в браузере, а затем сразу перенести рабочий запрос в любой шаблон из этого репозитория.

Для видео можно открыть [вкладку «Видео»](https://getheli.ru/app/playground?tab=video&utm_source=github&utm_medium=readme&utm_campaign=studio_launch_2026_12) или [«Картинки»](https://getheli.ru/app/playground?tab=images&utm_source=github&utm_medium=readme&utm_campaign=studio_launch_2026_12) в Студии; для автоматизации с оценкой стоимости и скачиванием MP4 — шаблон [`video-api/`](video-api).

## Технические параметры (quick reference)

| Параметр | Значение |
|----------|----------|
| Base URL | `https://getheli.ru/v1` |
| Формат ключа | `sk-heli-...` |
| Авторизация | `Authorization: Bearer sk-heli-...` |
| Совместимость | официальные SDK OpenAI (Python, Node.js) и любой клиент, где можно задать `base_url` / `OPENAI_BASE_URL` |
| Формат моделей | `provider/model`, дефолт новых примеров — `thinkingmachines/inkling-2-mini` |
| Каталог моделей и цены в рублях | [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| Студия в браузере (без кода) | [getheli.ru/app/playground](https://getheli.ru/app/playground?utm_source=github&utm_medium=readme&utm_campaign=studio_launch_2026_12) |
| Документация | [getheli.ru/docs](https://getheli.ru/docs?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |

## Быстрый старт (Python)

```bash
pip install openai
export HELI_API_KEY=sk-heli-ВАШ_КЛЮЧ
export HELI_BASE_URL=https://getheli.ru/v1
```

```python
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["HELI_API_KEY"],
    base_url=os.getenv("HELI_BASE_URL", "https://getheli.ru/v1"),
)

response = client.chat.completions.create(
    model=os.getenv("HELI_MODEL", "thinkingmachines/inkling-2-mini"),
    messages=[{"role": "user", "content": "Напиши функцию сортировки на Python"}],
)
print(response.choices[0].message.content)
```

## Быстрый старт (curl)

```bash
export HELI_API_KEY=sk-heli-ВАШ_КЛЮЧ
export HELI_BASE_URL=https://getheli.ru/v1
curl "$HELI_BASE_URL/chat/completions" \
  -H "Authorization: Bearer $HELI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "thinkingmachines/inkling-2-mini",
    "messages": [{"role": "user", "content": "Привет!"}]
  }'
```

## Примеры в репозитории

Краткие описания шаблонов на сайте: [каталог шаблонов Heli](https://getheli.ru/templates?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root).

| Папка | Что внутри |
|-------|------------|
| [`python/`](python) | OpenAI SDK: chat, streaming, embeddings, Whisper, список моделей, обработка 401/402 |
| [`node/`](node) | npm-пакет `openai`: chat, streaming, embeddings |
| [`curl/`](curl) | запросы без SDK: chat, streaming, models, embeddings, transcriptions, OCR |
| [`langchain/`](langchain) | `ChatOpenAI` и `OpenAIEmbeddings` с base URL Heli |
| [`n8n/`](n8n) | нода OpenAI с Base URL Heli и готовый workflow на HTTP Request |
| [`Solentica/n8n-heli`](https://github.com/Solentica/n8n-heli) | отдельный стартер для n8n: первый запрос за 0 ₽ на `:free`, мультимодельный журнал, черновики WB/Ozon и офлайн-валидатор JSON |
| [`n8n/multi-model-journal/`](n8n/multi-model-journal) | три шага на разных моделях через один ключ Heli и журнал токенов: workflow n8n и скрипт Python |
| [`cursor/`](cursor) | настройка Cursor через Override OpenAI Base URL |
| [`google-sheets/`](google-sheets) | пользовательская функция `=ASK()` в Google Таблицах: один ключ Heli из свойств скрипта — [страница шаблона](https://getheli.ru/templates/google-sheets?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| [`wb-ozon-reviews-bot/`](wb-ozon-reviews-bot) | черновики ответов на отзывы WB/Ozon через API Heli: локальный скрипт и workflow n8n — [страница шаблона](https://getheli.ru/templates/wb-ozon-otzyvy?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| [`kvalifikaciya-pisem/`](kvalifikaciya-pisem) | квалификация входящих писем и черновик ответа через API Heli: локальный скрипт и workflow n8n — [страница шаблона](https://getheli.ru/templates/kvalifikaciya-pisem?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| [`heli-claude-code-setup/`](heli-claude-code-setup) | настройка Claude Code CLI через `POST /v1/messages` (`.env.example`, `setup.sh`, `check-messages.sh`) — [страница шаблона](https://getheli.ru/templates/claude-code-setup?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| [`Solentica/claude-code-ru-heli`](https://github.com/Solentica/claude-code-ru-heli) | отдельный стартер для 5 coding-агентов (Claude Code, Cursor, Codex CLI, Cline, Roo Code) из РФ без VPN + офлайн-валидатор конфигов |
| [`log-triage/`](log-triage) | разбор логов и `git diff` в JSON с оценкой стоимости в рублях — [страница шаблона](https://getheli.ru/templates/log-triage?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| [`docs-rag/`](docs-rag) | локальный RAG по папке `.md`/`.txt` без внешней векторной БД — [страница шаблона](https://getheli.ru/templates/docs-rag?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| [`video-api/`](video-api) | Video API: оценка стоимости, `max_cost_rub`, опрос статуса, скачивание MP4 (Python CLI и curl) — [страница шаблона](https://getheli.ru/templates/video-api?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| [`telegram-bot/`](telegram-bot) | Telegram-бот на aiogram 3 с диалогом через chat completions API Heli — [страница шаблона](https://getheli.ru/templates/telegram-bot?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| [`1c/`](1c) | внешняя обработка 1С:Предприятие 8.3 (BSL): черновик ответа клиенту через API Heli; код не проверялся на живой платформе 1С — [страница шаблона](https://getheli.ru/templates/1c?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) |
| [`Solentica/1c-heli`](https://github.com/Solentica/1c-heli) | отдельный стартер для 1С 8.3+ (BSL): общий модуль `HeliAPI.bsl`, черновик ответа, извлечение JSON, инструкция сборки `.epf` и офлайн-валидатор |
| [`crm-reconcile-benchmark/`](crm-reconcile-benchmark) | воспроизводимый бенчмарк моделей на починке Python-модуля сверки заявок и CRM (5 классов багов, расчёт стоимости в ₽) — [статья с разбором](https://getheli.ru/blog/qwen3-coder-next-vs-deepseek-v4-flash-crm-benchmark?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark) |
| [`ru-invoice-json/`](ru-invoice-json) | воспроизводимый бенчмарк извлечения строгого JSON из 10 синтетических российских документов (УПД, ТОРГ-12, счета, акты, КП, переписки) с офлайн-валидатором и контролем бюджета |

Ключ во всех примерах берётся из переменной окружения `HELI_API_KEY` (см. [`.env.example`](.env.example)). В Google Таблицах — из свойств скрипта (см. [`google-sheets/`](google-sheets)).

## Поддерживаемые endpoints

| Метод и путь | Назначение |
|--------------|------------|
| `POST /v1/chat/completions` | генерация текста, поддерживается streaming (`stream: true`) |
| `POST /v1/messages` | нативный Anthropic Messages (для Claude Code — см. [`heli-claude-code-setup/`](heli-claude-code-setup)) |
| `POST /v1/responses` | OpenAI-совместимый Responses API |
| `GET /v1/models` | список моделей в формате OpenAI |
| `POST /v1/embeddings` | эмбеддинги (`openai/text-embedding-3-small`, `openai/text-embedding-3-large`) |
| `POST /v1/audio/transcriptions` | расшифровка аудио (`whisper-1`) |
| `POST /v1/audio/speech` | синтез речи (алиасы `tts-1`, `tts-1-hd`) |
| `POST /v1/ocr` | OCR, совместимый с Mistral OCR (`mistral-ocr-latest`) |
| `POST /v1/videos/estimate` | оценка стоимости видео в рублях до запуска |
| `POST /v1/videos` | постановка задачи генерации видео |
| `GET /v1/videos/{id}` | статус задачи; после `completed` — URL MP4 в `content_url` |
| `POST /v1/videos/{id}/cancel` | отмена активной задачи |

## Модели

Модели указываются слагами `provider/model`. Дефолт новых примеров в этом репозитории — `thinkingmachines/inkling-2-mini`. Актуальный список всегда на [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root). Примеры из каталога:

- `deepseek/deepseek-v4-flash`, `deepseek/deepseek-chat`
- `openai/gpt-4.1-mini`, `openai/gpt-4.1`
- `anthropic/claude-sonnet-4.6`
- `google/gemma-4-26b-a4b-it`

Полный список и актуальные цены в рублях за 1 млн токенов: [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root). Список моделей, доступных по вашему ключу, возвращает `GET /v1/models`. Машиночитаемый каталог: `getheli.ru/models.json`.

## Недорогие модели для примеров

Цены за 1 млн токенов (вход / выход), проверено 30.12.2026 по `getheli.ru/models.json`:

| Модель | Вход, ₽ | Выход, ₽ |
|--------|---------|----------|
| `thinkingmachines/inkling-2-mini` | 4 | 14,5 |
| `google/gemma-4-26b-a4b-it` | 11 | 32 |
| `qwen/qwen3.8-27b` | 9 | 278 |
| `deepseek/deepseek-v4-flash` | 11,5 | 22,5 |

## Модели за 0 ₽

В каталоге Heli доступны 13 бесплатных моделей с суффиксом `:free` и ценой 0 ₽ за вход и выход (например, `google/gemma-4-26b-a4b-it:free` и `z-ai/glm-5.3:free`) — работают из России без VPN. Полный список и лимиты — на странице [бесплатных моделей](https://getheli.ru/free?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=free). В шаблонах `log-triage`, `docs-rag` и `telegram-bot/` модель задаётся переменной `HELI_MODEL`, поэтому переключиться на `:free` можно без правки кода: `HELI_MODEL=google/gemma-4-26b-a4b-it:free python ...`. В `telegram-bot/` по умолчанию уже указана `google/gemma-4-26b-a4b-it:free`.

## Оплата и баланс

- Предоплаченный рублёвый баланс, пополнение один к одному: сколько рублей заплатили, столько и на балансе. Комиссии уже внутри цены токена.
- Способы пополнения: карта российского банка и СБП **от 100 ₽** (Робокасса), счёт для ИП и ООО **от 1 000 ₽** (после зачисления — акт в PDF). Подробнее: [оплата в рублях](https://getheli.ru/docs/payment?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root).
- Без подписки и абонентской платы: списание только за фактические запросы.
- Баланс в минус не уходит: при нулевом балансе API возвращает `402 Payment Required`.

## Как получить ключ

1. Зарегистрируйтесь на [getheli.ru](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) («Создать аккаунт»): по email с подтверждением почты или через Google / Яндекс ID.
2. Скопируйте ключ `sk-heli-...` в кабинете. Ключ сразу после регистрации; **13 моделей `:free`** работают при балансе 0 ₽ после подтверждения email. Платные модели — после пополнения картой или СБП от 100 ₽, по счёту для ИП и ООО от 1 000 ₽. При нулевом балансе платная модель вернёт `402`.
3. На один баланс можно выпустить несколько именованных ключей под проекты и сотрудников, отозвать ключ и смотреть статистику по каждому.

## Как перейти на Heli

1. Замените base URL на `https://getheli.ru/v1`.
2. Подставьте ключ `sk-heli-...` из кабинета Heli.
3. Сверьте слаг модели по [каталогу Heli](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root). Дефолт новых примеров — `thinkingmachines/inkling-2-mini`.

Документация API: [getheli.ru/docs](https://getheli.ru/docs?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root).

## Коды ошибок

| Код | Значение |
|-----|----------|
| `401` | неверный или отозванный ключ |
| `402` | недостаточно средств на балансе, пополните его в кабинете |
| `429` | слишком много неуспешных попыток авторизации с одного IP |
| `502` | временная ошибка сервиса |

## Частые вопросы

**Как вызвать API ChatGPT, Claude или DeepSeek из России с оплатой в рублях и без VPN?**
Получите ключ `sk-heli-...` на getheli.ru, пополните баланс картой РФ или через СБП и отправляйте запросы к `https://getheli.ru/v1` (метод `POST /chat/completions`) в формате OpenAI (в curl используйте `export HELI_BASE_URL=https://getheli.ru/v1` и `curl "$HELI_BASE_URL/chat/completions"`), укажите модель, например `thinkingmachines/inkling-2-mini`, `deepseek/deepseek-v4-flash` или `anthropic/claude-sonnet-4.6`.

**Нужно ли переписывать код под Heli?**
Нет. Heli совместим с OpenAI API: в SDK меняются только `base_url` и `api_key`.

**Можно ли оплатить по счёту для ИП или ООО?**
Да, баланс пополняется по счёту, после зачисления оплаты на email может прийти акт оказанных услуг в PDF. Подробности: [оферта](https://getheli.ru/legal/terms?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root) и [оплата в рублях](https://getheli.ru/docs/payment?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root).

**Как подключить Cursor?**
Settings → Models → Override OpenAI Base URL = `https://getheli.ru/v1`, в поле OpenAI API Key вставьте ключ Heli. Подробнее: [`cursor/`](cursor).

**Что будет, если закончатся деньги?**
API вернёт `402`, долг не образуется. После пополнения запросы снова проходят.

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root)

---

## English

**Heli** ([getheli.ru](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root)) is an OpenAI-compatible API for more than 1,500 models, plus models for images, video, audio and 3D, with payments in Russian rubles and no VPN required. This repository contains minimal working examples.

- **Heli Studio:** [browser playground](https://getheli.ru/app/playground?utm_source=github&utm_medium=readme&utm_campaign=studio_launch_2026_12) without VPN or subscriptions — 1,500+ models across Chat, Images, Video, and Audio; upfront price in RUB before you send a request; **Compare 2** side-by-side on one prompt; one-click **API code** export (`cURL`, Python, TypeScript) to move a working request into any template in this repo.
- **Base URL:** `https://getheli.ru/v1`
- **Auth:** `Authorization: Bearer sk-heli-...`
- **Endpoints:** chat completions (with streaming), messages (native Anthropic Messages for Claude Code), responses (OpenAI-compatible Responses API), models, embeddings, audio transcriptions (Whisper), speech, OCR (Mistral OCR compatible), videos (estimate, create, poll, cancel, MP4 download)
- **Models:** `provider/model` slugs. Default in new examples: `thinkingmachines/inkling-2-mini`. Also `deepseek/deepseek-v4-flash`, `openai/gpt-4.1-mini`, `anthropic/claude-sonnet-4.6`. Catalog and prices: [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root)
- **Payments:** Russian bank cards and SBP from 100 ₽, invoices for companies from 1,000 ₽. Prepaid, pay-as-you-go, no subscription; `402` when the balance is zero for paid models. Key right after sign-up; 13 `:free` models work at zero balance after email confirmation.
- **Usage:** drop-in replacement for the official OpenAI SDKs, LangChain, n8n and Cursor: change `base_url` and the API key. See [`python/`](python), [`node/`](node), [`curl/`](curl), [`langchain/`](langchain), [`n8n/`](n8n), [`Solentica/n8n-heli`](https://github.com/Solentica/n8n-heli), [`n8n/multi-model-journal/`](n8n/multi-model-journal), [`cursor/`](cursor), [`Solentica/claude-code-ru-heli`](https://github.com/Solentica/claude-code-ru-heli), [`google-sheets/`](google-sheets), [`wb-ozon-reviews-bot/`](wb-ozon-reviews-bot), [`log-triage/`](log-triage), [`docs-rag/`](docs-rag), [`video-api/`](video-api), [`1c/`](1c), [`Solentica/1c-heli`](https://github.com/Solentica/1c-heli), [`crm-reconcile-benchmark/`](crm-reconcile-benchmark) ([benchmark write-up](https://getheli.ru/blog/qwen3-coder-next-vs-deepseek-v4-flash-crm-benchmark?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark)), [`ru-invoice-json/`](ru-invoice-json).

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=root)

## Лицензия

[MIT](LICENSE)