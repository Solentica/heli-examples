# n8n на одном ключе: несколько моделей и журнал расхода

Одна цепочка из трёх шагов и один ключ `sk-heli-…` к более 1 300 моделей, а также моделям для изображений, видео, аудио и 3D — без VPN, оплата в рублях. Скрипт и workflow вызывают `POST https://getheli.ru/v1/chat/completions`, а в конце собирают таблицу: какой шаг, какая модель, когда ушёл запрос и сколько токенов пришло в `usage`.

Это ваш сценарий в n8n или локальный скрипт, не кнопка в кабинете Heli.

## Чеклист

1. Возьмите ключ в кабинете [getheli.ru](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=n8n-multi-model-journal): регистрация по email с подтверждением или через Google / Яндекс ID, затем скопируйте `sk-heli-…`. При нулевом балансе API вернёт `402`.
2. Импортируйте workflow и вставьте ключ в Credentials. Меню workflow → **Import from File** → `multi-model-journal.workflow.json`. Создайте credential **Header Auth**: Name `Authorization`, Value `Bearer sk-heli-ВАШ_КЛЮЧ`. Выберите его в нодах **Классификация**, **Черновик ответа** и **Проверка**. В файле workflow ключа нет.
3. Запустите workflow (**Test workflow**) и скачайте журнал. Откройте ноду **Журнал CSV**: там файл `journal.csv`. Три строки — по одной на шаг.

Модели лежат в ноде **Настройки**: `MODEL_STEP1`, `MODEL_STEP2`, `MODEL_STEP3`. По умолчанию везде `deepseek/deepseek-v4-flash`. Другой слаг подставьте из [каталога Heli](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=n8n-multi-model-journal). В примерах этого репозитория уже есть `deepseek/deepseek-chat`, `openai/gpt-4.1-mini`, `openai/gpt-4.1`, `anthropic/claude-sonnet-4.6` и `google/gemma-4-26b-a4b-it`.

Текст обращения — в ноде **Обращение**. Его можно заменить на своё, без персональных данных в файле, который вы коммитите.

## Что делают три шага

| Шаг | Задача |
|-----|--------|
| Классификация | тема, срочность и тон обращения |
| Черновик ответа | короткий вежливый ответ без выдуманных скидок, сроков и компенсаций |
| Проверка | сжать черновик и убрать обещания, которых не было в тексте |

Все три запроса идут на `https://getheli.ru/v1/chat/completions`. Если в ответе нет `usage`, ячейки `prompt_tokens`, `completion_tokens` и `total_tokens` остаются пустыми, цепочка из-за этого не падает.

Колонки журнала: `шаг`, `model`, `время_запроса`, `prompt_tokens`, `completion_tokens`, `total_tokens`.

Если нода красная: `401` — ключ неверный или отозван, `402` — на балансе ноль, `429` — слишком много неуспешных попыток авторизации с одного IP, подождите и запустите снова.

## Где смотреть списания в рублях

Рубли за каждый запрос видны в кабинете Heli: история операций и экспорт CSV. Журнал workflow показывает модель и токены по шагам. Сверяйте его с кабинетом по колонке `время_запроса`.

Цены в рублях за токены — на странице [моделей](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=n8n-multi-model-journal). Журнал в этом примере их не вычисляет.

Лимиты по ключу задаются во вкладке «Лимиты» кабинета. Так написано в [документации n8n](https://getheli.ru/docs/n8n?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=n8n-multi-model-journal).

## Локальный скрипт

Тот же порядок шагов без n8n. Нужны Python 3 и пакет `requests`.

```bash
cd n8n/multi-model-journal
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # вписать HELI_API_KEY, не коммитить .env
python journal.py --text "Заказ пришёл без инструкции. Подскажите, как включить устройство." --output journal.csv
```

Строка `HELI_BASE_URL=https://getheli.ru/v1` в `.env.example` уже заполнена — не меняйте её. `python journal.py --help` только показывает справку и не вызывает API. Без ключа скрипт останавливается с понятным текстом и тоже не вызывает API.

## Файлы

| Файл | Зачем |
|------|--------|
| [multi-model-journal.workflow.json](multi-model-journal.workflow.json) | цепочка для импорта в n8n |
| [journal.py](journal.py) | те же три шага локально |
| [.env.example](.env.example) | образец переменных, без живого ключа |
| [examples/journal.sample.csv](examples/journal.sample.csv) | образец колонок |

Числа и время в `examples/journal.sample.csv` условные: это пример формата, не живой прогон.

## Дальше

[Соберу сам](https://getheli.ru/business?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=n8n-multi-model-journal) — если хотите собрать свою цепочку на API Heli.

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=n8n-multi-model-journal)
