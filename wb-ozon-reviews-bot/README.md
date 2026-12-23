# Черновики ответов на отзывы Wildberries и Ozon

Локальный скрипт и workflow n8n: вы кладёте выгрузку отзывов в CSV, скрипт готовит короткие черновики ответов через API [Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=wb-ozon-reviews-bot). Один ключ `sk-heli-…` открывает более 1 500 моделей, а также модели для изображений, видео, аудио и 3D, без VPN, оплата в рублях.

Описание шаблона на сайте: [страница шаблона](https://getheli.ru/templates/wb-ozon-otzyvy?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=wb-ozon-reviews-bot).

Это ваш скрипт, не кнопка в кабинете Heli и не Heli bot. Heli не читает отзывы из кабинета Wildberries или Ozon, не подключает магазин и не публикует ответы. На витрину текст попадает только после вашей проверки.

ИИ ошибается и додумывает. Скидку, возврат, срок или факт, которых не было в отзыве и в ваших проверенных данных, в ответ покупателю переносить нельзя.

## Чеклист

1. Зарегистрируйтесь на [getheli.ru](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=wb-ozon-reviews-bot): email с подтверждением или Google / Яндекс ID. Скопируйте ключ `sk-heli-…` из кабинета. Ключ сразу после регистрации; первые запросы — после пополнения картой или СБП от 10 ₽ или тест-счёта по ИНН от 1 ₽. При нулевом балансе API возвращает `402`.
2. Скопируйте `.env.example` в `.env` и вставьте ключ. Строка `HELI_BASE_URL=https://getheli.ru/v1` уже заполнена — не меняйте её. Файл `.env` не коммитьте.
3. Положите свою выгрузку отзывов в CSV по образцу `examples/reviews.sample.csv`, выполните команды ниже, откройте файл с черновиками, проверьте каждый текст и только потом отвечайте покупателю в кабинете WB или Ozon.

```bash
cd wb-ozon-reviews-bot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # вписать HELI_API_KEY, не коммитить .env
# после пополнения баланса:
python reviews.py --input examples/reviews.sample.csv --output replies.csv
```

Команды вводятся в терминале из папки шаблона. Виртуальное окружение `.venv` ставит библиотеку рядом со скриптом и в репозиторий не входит. Повторный запуск пишет в `--output` и не изменяет входной CSV. Свою выгрузку и `replies.csv` не коммитьте, если в отзывах есть данные покупателей.

`python reviews.py --help` только показывает справку и не вызывает API. Без ключа скрипт останавливается с понятным текстом и тоже не вызывает API.

## Что делает скрипт и чего нет у Heli

| Ваш скрипт | Чего в этом шаблоне нет |
|------------|-------------------------|
| Читает локальный CSV и пишет локальный CSV | Входа в кабинет Wildberries или Ozon |
| Для каждого отзыва вызывает `POST https://getheli.ru/v1/chat/completions` | Публикации ответа на маркетплейсе |
| Просит модель не обещать скидку, возврат и срок без ваших фактов | Автоответа из кабинета Heli |
| Ставит `warning`, если черновик всё же содержит такое обещание | Подключения магазина, вебхуков и OAuth маркетплейса |
| Не меняет входной файл | Гарантии, что текст можно отправить покупателю без проверки |

## Черновик проверяет человек

Модель не видит кабинет магазина. В поле `order_facts` вы сами кладёте проверенные факты: комплектация, срок, что уже сделали. Если в черновике есть скидка, возврат, компенсация, гарантия или срок, которых не было в `order_facts`, колонка `warning` это пометит. Это подсказка, не полная проверка: даже пустое `warning` не заменяет чтение. Отправьте ответ покупателю только после своей правки.

## Файлы и колонки

Обязательные колонки входного CSV (UTF-8, запятая): `platform` (`wb` или `ozon`), `review_id`, `rating` (1–5), `review_text`. Необязательные: `product_name`, `order_facts`.

Выходной CSV повторяет исходные поля и добавляет `draft_reply`, `tone`, `model`, `warning`.

| Файл | Зачем |
|------|--------|
| [reviews.py](reviews.py) | локальный скрипт |
| [.env.example](.env.example) | образец переменных, без живого ключа |
| [examples/reviews.sample.csv](examples/reviews.sample.csv) | 4 вымышленных отзыва, без персональных данных |
| [examples/replies.sample.csv](examples/replies.sample.csv) | образец колонок результата |
| [n8n/wb-ozon-reviews.workflow.json](n8n/wb-ozon-reviews.workflow.json) | тот же запрос из n8n |

Тексты в `examples/replies.sample.csv` — иллюстрация формата, не живой прогон API.

Ключ скрипт берёт только из `HELI_API_KEY`. По умолчанию модель `deepseek/deepseek-v4-flash` (переменная `HELI_MODEL`), base URL — `https://getheli.ru/v1`. Коды: `401` — неверный или отозванный ключ; `402` — нулевой баланс, пополните кабинет; остальные ошибки попадают в строку результата, обработка других отзывов продолжается. Сам ключ скрипт в сообщения об ошибках не печатает.

## Модель и стоимость

Один ключ открывает более 1 500 моделей, а также модели для изображений, видео, аудио и 3D. Актуальный список — в [каталоге Heli](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=wb-ozon-reviews-bot). В этом шаблоне по умолчанию [`deepseek/deepseek-v4-flash`](https://getheli.ru/models/deepseek-deepseek-v4-flash?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=wb-ozon-reviews-bot).

DeepSeek V4 Flash 0423 — **11,5 / 22,5 ₽** за 1 млн токенов вход/выход. Проверено: 23.12.2026. Точный расчёт объёма — в [калькуляторе](https://getheli.ru/calculator?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=wb-ozon-reviews-bot). Сравнение затрат на большую выгрузку: [Сколько стоит обработать 1000 карточек WB и Ozon нейросетью: цены в ₽](https://getheli.ru/blog/stoimost-ii-1000-kartochek-wb-ozon-2026?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=wb-ozon-reviews-bot).

## Запуск за 0 ₽ на моделях `:free`

После подтверждения email в кабинете Heli можно гонять черновики **без пополнения баланса**, если выбрать одну из **14 бесплатных моделей** с суффиксом `:free` (лимиты: **10 запросов в минуту** и **100 запросов в день**). В `.env` или окружении задайте, например:

```bash
export HELI_MODEL=google/gemma-4-26b-a4b-it:free
python reviews.py --input examples/reviews.sample.csv --output replies.csv
```

Полный список `:free` и условия — на [getheli.ru/free](https://getheli.ru/free?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=wb-ozon-reviews-bot). Base URL API: `https://getheli.ru/v1`.

Документация API: [getheli.ru/docs](https://getheli.ru/docs?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-reviews-bot&utm_content=docs).

## Workflow n8n

Тот же черновик можно собрать в n8n. Это по-прежнему ваш сценарий: Heli сам отзывы не забирает и ответы не размещает.

1. В n8n: меню workflow → **Import from File** → `n8n/wb-ozon-reviews.workflow.json`.
2. Создайте credential **Header Auth**: Name `Authorization`, Value `Bearer sk-heli-ВАШ_КЛЮЧ`. Ключ храните в credentials, не в JSON workflow.
3. Выберите этот credential в ноде **Heli Chat Completion**.
4. Нода **Пример отзыва** подставляет одну вымышленную строку, чтобы нажать **Test workflow**. Для своей выгрузки замените её на чтение CSV с теми же колонками, что в `examples/reviews.sample.csv`.
5. Ответ модели попадает в поле `draft_reply` из `choices[0].message.content`. Проверьте текст и только потом отвечайте покупателю.

Запрос уходит на `POST https://getheli.ru/v1/chat/completions`, модель по умолчанию `deepseek/deepseek-v4-flash`. При нулевом балансе Heli вернёт `402`. Подробнее про ноду: [getheli.ru/docs/n8n](https://getheli.ru/docs/n8n?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-reviews-bot&utm_content=docs_n8n).

## Дальше

- [Соберу сам](https://getheli.ru/business?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-reviews-bot&utm_content=cta_self) — сценарий на базе API Heli, как этот шаблон.
- [Без кода](https://getheli.ru/bot?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-reviews-bot&utm_content=cta_bot) — отдельная страница Heli. Это не данный скрипт.
- [Под ключ](https://solentica.agency/?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-reviews-bot&utm_content=cta_solentica) — если нужен свой процесс, а не пример из репозитория.

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=wb-ozon-reviews-bot)
