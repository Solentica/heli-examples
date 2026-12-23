# Квалификация входящих писем и черновик ответа

Локальный скрипт на Python и workflow n8n: вы кладёте выгрузку входящих писем в CSV, скрипт делает два последовательных запроса через API [Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem) — сначала разбирает письмо в JSON (категория, приоритет, качество лида, следующий шаг, выжимка), затем готовит черновик ответа. Один ключ `sk-heli-…` открывает более 1 500 моделей, а также модели для изображений, видео, аудио и 3D, без VPN, оплата в рублях.

Описание шаблона на сайте: [страница шаблона](https://getheli.ru/templates/kvalifikaciya-pisem?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem).

Это ваш локальный скрипт, не кнопка в кабинете Heli и не Heli bot. Heli почтовый ящик не читает и не подключает, источник — локальный файл, автоотправки нет. Результат попадает в CRM или к клиенту только после проверки человеком.

ИИ ошибается и додумывает. В CRM и клиенту черновик уходит только после проверки человеком; цены, скидки, сроки и гарантии, которых не было во входящем письме, дописывать нельзя.

## Чеклист

1. Зарегистрируйтесь на [getheli.ru](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem) (email с подтверждением или Google / Яндекс ID) и скопируйте ключ `sk-heli-…` из кабинета. Ключ сразу после регистрации; первые запросы — после пополнения картой или СБП от 10 ₽ или тест-счёта по ИНН от 1 ₽. Приветственного бонуса нет, без пополнения API вернёт `402`.
2. Скопируйте `.env.example` в `.env` и вставьте ключ. Строка `HELI_BASE_URL=https://getheli.ru/v1` уже заполнена — не меняйте её. Файл `.env` не коммитьте.
3. Положите выгрузку писем в CSV по образцу `examples/emails.sample.csv`, выполните команды ниже, откройте файл с квалификацией и черновиками, проверьте каждый текст и только потом перенесите данные в CRM или отправьте ответ клиенту сами.

```bash
cd kvalifikaciya-pisem
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # вписать HELI_API_KEY, не коммитить .env
# после пополнения баланса (карта/СБП от 10 ₽ или тест-счёт по ИНН от 1 ₽):
python qualify.py --input examples/emails.sample.csv --output qualified.csv
```

Команды вводятся в терминале из папки шаблона. Повторный запуск пишет в `--output` и не изменяет входной CSV. Свои выгрузки с данными клиентов не коммитьте.

`python qualify.py --help` только показывает справку и не вызывает API. Без ключа (или с плейсхолдером из `.env.example`) скрипт останавливается с понятным текстом и тоже не вызывает API. Для офлайн-проверки формата без сети и без ключа есть флаг `--dry-run`.

## Что делает скрипт и чего нет у Heli

| Ваш скрипт | Чего в этом шаблоне нет |
|------------|-------------------------|
| Читает локальный CSV с текстами писем | Подключения к почтовому ящику |
| Делает два `POST https://getheli.ru/v1/chat/completions` на письмо | Автоотправки ответов клиентам |
| Пишет квалификацию и черновик в локальный CSV | Готового коннектора к CRM |
| Ставит `warning`, если модель вернула невалидный JSON, и пропускает шаг 2 | Кнопки «разбор почты» в кабинете Heli |
| Не меняет входной файл | Гарантии, что текст можно отправлять без проверки человеком |

## Файлы и соответствие полей

Обязательные колонки входного CSV (UTF-8, запятая): `email_id`, `from_email`, `subject`, `body`. Необязательные: `from_name`, `received_at`.

Выходной CSV повторяет исходные поля и добавляет колонки результата:

| Колонка выхода | Соответствие и смысл |
|----------------|----------------------|
| `intent` | категория / намерение клиента |
| `urgency` | приоритет / срочность (`высокий`, `средний`, `низкий`) |
| `lead_quality` | качество лида (`высокий`, `средний`, `низкий`) |
| `next_step` | рекомендуемый следующий шаг менеджера |
| `summary` | краткая выжимка письма (1–2 предложения) |
| `draft_reply` | черновик ответа клиенту |
| `model` | слаг модели, которой шли оба запроса |
| `warning` | пометка о невалидном JSON, пустом ответе или значении вне списка; иначе пусто |

Соответствие терминов: категория = `intent`, приоритет = `urgency`, выжимка = `summary`, черновик = `draft_reply`.

| Файл | Зачем |
|------|-------|
| [qualify.py](qualify.py) | локальный скрипт (stdlib + `requests`) |
| [.env.example](.env.example) | образец переменных окружения, без живого ключа |
| [requirements.txt](requirements.txt) | зависимость `requests>=2.31` |
| [examples/emails.sample.csv](examples/emails.sample.csv) | 4 вымышленных письма на `@example.com` |
| [examples/qualified.sample.csv](examples/qualified.sample.csv) | иллюстрация формата выхода (не живой прогон API) |
| [examples/dry-run.fixture.json](examples/dry-run.fixture.json) | офлайн-заглушка для `--dry-run` |
| [n8n/kvalifikaciya-pisem.workflow.json](n8n/kvalifikaciya-pisem.workflow.json) | тот же двухшаговый сценарий в n8n |

Ошибки `401` (неверный или отозванный ключ), `402` (нулевой баланс) и `429` (слишком много неуспешных попыток авторизации с одного IP) останавливают прогон, сохраняя уже обработанные строки в `--output`. Ключ в сообщения об ошибках не попадает.

## Модель и стоимость

Один ключ открывает более 1 500 моделей, а также модели для изображений, видео, аудио и 3D. По умолчанию в шаблоне — [`deepseek/deepseek-v4-flash`](https://getheli.ru/models/deepseek-deepseek-v4-flash?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem), другие слаги — в [каталоге Heli](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem).

DeepSeek V4 Flash 0423 — 12,5 / 25 ₽ за 1 млн токенов (вход/выход). Проверено: 01.12.2026. Точный расчёт объёма — в [калькуляторе](https://getheli.ru/calculator?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem). Ориентировочная оценка около 0,006 ₽ за два коротких шага не является замером кабинета.

Документация API: [getheli.ru/docs](https://getheli.ru/docs?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem).

## Workflow n8n

Тот же двухшаговый разбор можно импортировать в n8n. Heli по-прежнему не подключает ящик и ничего не отправляет сам.

1. В n8n: меню workflow → **Import from File** → `n8n/kvalifikaciya-pisem.workflow.json`.
2. Создайте credential **Header Auth**: Name `Authorization`, Value `Bearer sk-heli-ВАШ_КЛЮЧ`. Ключ храните только в credentials, не в JSON workflow.
3. Выберите этот credential в обеих нодах HTTP Request (**Шаг 1 — Квалификация (Heli)** и **Шаг 2 — Черновик ответа (Heli)**).
4. Нода **Пример письма** подставляет вымышленное письмо для быстрого теста. Для своей выгрузки замените её на чтение локального CSV с теми же колонками.
5. Обе ноды вызывают `POST https://getheli.ru/v1/chat/completions`, результат собирается в CSV. Проверьте файл перед переносом в CRM или ответом клиенту.

Подробнее про настройку n8n: [getheli.ru/docs/n8n](https://getheli.ru/docs/n8n?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem).

## Дальше

- [Соберу сам](https://getheli.ru/business?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem) — сценарий на базе API Heli, как этот шаблон.
- [Без кода](https://getheli.ru/bot?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem) — отдельная страница Heli (это не данный почтовый скрипт).
- [Под ключ](https://solentica.agency/?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem) — если нужен свой процесс под ваши задачи.

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=kvalifikaciya-pisem)
