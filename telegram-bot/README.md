# Telegram-бот с диалогом через API Heli

Рабочий шаблон бота на [aiogram](https://docs.aiogram.dev/) 3 и официальном Python SDK OpenAI (`AsyncOpenAI`) с base URL Heli. Один ключ `sk-heli-…` даёт доступ к [Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=telegram-bot) — более 1 500 моделей, а также модели для изображений, видео, аудио и 3D, из России без VPN, оплата в рублях.

Описание шаблона на сайте: [страница шаблона](https://getheli.ru/templates/telegram-bot?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=telegram-bot).

По умолчанию используется модель `google/gemma-4-26b-a4b-it:free` (0 ₽ за вход и выход): она работает при балансе 0 ₽ после подтверждения email. Лимиты для `:free`: 10 запросов в минуту и 100 запросов в день. Альтернатива с суффиксом `:free` — `z-ai/glm-5.3:free` (задаётся через `HELI_MODEL`). Платные модели подключаются тем же ключом; для них нужно пополнение картой или СБП от 100 ₽ или по счёту для ИП и юрлиц от 1 000 ₽ — при нулевом балансе API вернёт `402`.

Ключ выдаётся сразу после регистрации на [getheli.ru](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=telegram-bot).

## Быстрый старт

1. Создайте бота в Telegram через [@BotFather](https://t.me/BotFather) и сохраните токен.
2. Получите `HELI_API_KEY` в кабинете Heli.
3. Установите зависимости и запустите бота:

```bash
cd telegram-bot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # вписать TELEGRAM_BOT_TOKEN и HELI_API_KEY, .env не коммитить
python bot.py
```

Base URL по умолчанию: `https://getheli.ru/v1` (переменная `HELI_BASE_URL`).

## Команды бота

| Команда | Действие |
|---------|----------|
| `/start` | Приветствие, список команд, «Powered by Heli» |
| `/reset` | Очистить историю диалога в текущем чате |
| `/model` | Показать активную модель (`HELI_MODEL`) |

Обычные текстовые сообщения уходят в `POST /v1/chat/completions`; длинные ответы режутся на части до 4096 символов (лимит Telegram).

## Переменные окружения

| Переменная | Назначение |
|------------|------------|
| `TELEGRAM_BOT_TOKEN` | Токен от BotFather (обязательно) |
| `HELI_API_KEY` | Ключ `sk-heli-…` (обязательно) |
| `HELI_BASE_URL` | Base URL API, по умолчанию `https://getheli.ru/v1` |
| `HELI_MODEL` | Слаг модели, по умолчанию `google/gemma-4-26b-a4b-it:free` |
| `HELI_MAX_HISTORY` | Число последних сообщений в памяти на чат (по умолчанию `20`) |
| `HELI_SYSTEM_PROMPT` | Необязательный системный промпт (кратко по-русски) |

Список моделей и цены: [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=telegram-bot). Машиночитаемый каталог: `getheli.ru/models.json`. Модели с суффиксом `:free` и их лимиты: [getheli.ru/free](https://getheli.ru/free?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=telegram-bot).

Пример смены модели без правки кода:

```bash
export HELI_MODEL=deepseek/deepseek-v4-flash
python bot.py
```

## Ошибки API

| Код | Что делать |
|-----|------------|
| `401` | Проверить `HELI_API_KEY` во вкладке «Ключи» кабинета |
| `402` | Для платной модели — пополнить баланс; для `:free` — проверить подтверждение email и выбранный слаг |
| `429` | Подождать; для `:free` — лимиты 10 запросов/мин и 100/день |

Таймауты и сетевые сбои обрабатываются отдельно; бот отвечает коротким текстом в чат.

## Тесты

Без сети и без реального токена Telegram:

```bash
cd telegram-bot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 -m unittest discover -s . -v
```

Документация API: [getheli.ru/docs](https://getheli.ru/docs?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=telegram-bot).

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=telegram-bot)