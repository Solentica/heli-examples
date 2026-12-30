# ru-invoice-json

Воспроизводимый бенчмарк извлечения структурированного JSON из «грязных» российских первичных документов с помощью пяти моделей из каталога Heli.

## Что проверяет бенчмарк

В наборе — 10 документов, приближенных к реальному документообороту:

* УПД;
* ТОРГ-12;
* счёт от ИП без НДС;
* счёт со смешанными ставками НДС;
* счёт с возвратом и скидкой;
* счёт в USD с оплатой в рублях;
* грязный скан счёта с тремя разными ИНН;
* акт выполненных работ с искажёнными символами;
* коммерческое предложение из пересылки email;
* заказ из Telegram-переписки.

Тестовые документы синтетические и составлены со ставкой НДС 20%. С 1 января 2026 года основная ставка в России — 22%. Бенчмарк проверяет, как модель извлекает написанное в документе, а не правильность самой ставки.

Замер от 28.12.2026 сделан на предыдущей редакции датасета. После него реквизиты и имена заменены на заведомо вымышленные, а в doc05 и doc10 исправлены подпись письма и КПП грузополучателя. На текущей редакции замер не повторяли.

Каждый ответ проходит строгий валидатор:

1. Валидный JSON без лишней разметки.
2. Соответствие целевой JSON-схеме.
3. Корректность даты и реквизитов (ИНН/КПП).
4. Состав товарных позиций и количеств.
5. Арифметика строк, налогов и итогов с точностью до 0,01 ₽.

## Синтетические данные и 152-ФЗ

Датасет полностью синтетический: все документы, юридические лица, ФИО и реквизиты вымышлены.

**Важно по 152-ФЗ:** не отправляйте в API реальные счета, УПД, договоры и переписки с персональными данными без предварительного обезличивания.

## Цены

Актуальные тарифы моделей: [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json).

## Как повторить прогон

1. Получите API-ключ формата `sk-heli-...` в личном кабинете: [getheli.ru](https://getheli.ru/?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json).
2. Задайте ключ в переменной окружения (базовый URL в скрипте уже настроен на `https://getheli.ru/v1`):

```bash
export HELI_API_KEY="sk-heli-..."


```

3. Проверьте эталоны и валидатор локально — без сети и без API-ключа:

```bash
python3 run_benchmark.py --dry-run


```

4. Запустите прогон с предохранителем бюджета (например, 30 ₽):

```bash
python3 run_benchmark.py --budget-rub 30


```

5. Соберите итоговый отчёт:

```bash
python3 report.py


```

## Как устроен прогон

* **Единые условия:** один системный промпт для всех моделей, `temperature = 0`, без принудительного JSON-режима (`response_format` не используется).
* **Повторяемость:** каждый документ прогоняется два раза (2 прогона на модель), чтобы увидеть стабильность ответа — даже при `temperature=0` JSON между прогонами может отличаться.
* **Время и стоимость:** время считается как среднее время ответа модели на один документ в секундах; стоимость — по фактическому списанию из поля `usage.cost_rub` в ответе API Heli (а не по формуле прайса), затем пересчитывается на 1 000 документов.
* **Валидация:** шесть критериев проверки — от синтаксиса до сверки сумм с точностью до копейки.
* **Контроль расходов:** предохранитель бюджета (`--budget-rub`) останавливает выполнение до превышения лимита.
* **Локальные артефакты:** сырые ответы моделей сохраняются в локальную папку, исключённую из репозитория.

> **Внимание:** платный запуск (без `--dry-run`) отправляет реальные запросы через `https://getheli.ru/v1` и списывает деньги с баланса вашего ключа `HELI_API_KEY`. Перед запуском проверьте предохранитель бюджета (`--budget-rub`) и начните с `--dry-run` или с бесплатной модели `:free`.

## О Heli

Heli — единый API-ключ `sk-heli` к каталогу моделей для текста, изображений, видео, аудио и 3D. Работает из России без VPN.

* 13 бесплатных моделей `:free` за 0 ₽ после подтверждения email.
* Пополнение картой или через СБП от 100 ₽.
* Оплата по счёту для ИП и юрлиц от 1 000 ₽.

## Три пути внедрения

* **Соберу сам:** используйте этот репозиторий (`github.com/Solentica/heli-examples`) и готовые шаблоны [getheli.ru/templates](https://getheli.ru/templates?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json).
* **Без кода:** десктопный помощник [Heli bot](https://getheli.ru/bot?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json) (работает без VPN, подключается к 1С, amoCRM, Битрикс24, МойСклад, почте и любым другим программам).
* **Под ключ:** внедрение и настройка пайплайнов через официального партнёра [Solentica](https://solentica.agency/).

## Полезные ссылки

* [Документация API Heli](https://getheli.ru/docs?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json)
* [Бесплатные модели :free](https://getheli.ru/free?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json)

Powered by Heli

---

## English Summary

`ru-invoice-json` is a reproducible benchmark evaluating five models from the Heli catalog on extracting strict JSON from 10 messy Russian business documents (UPD, TORG-12, invoices with mixed VAT / discounts / USD-to-RUB conversion / noisy multi-TIN scans, acts with garbled characters, forwarded email quotes, and Telegram orders).

The test documents are synthetic and use a 20% VAT rate. Since 1 January 2026 the standard rate in Russia is 22%. The benchmark checks how a model extracts what the document says, not whether the rate itself is correct.

The benchmark run of 28 December 2026 used the previous version of the dataset. After it, company details and names were replaced with deliberately fictional ones, and the email signature in doc05 and the consignee's KPP in doc10 were corrected. The benchmark has not been rerun on the current version.

### Data & Privacy

All 10 documents are fully synthetic (fictional companies, names, and tax IDs). Under Russian Federal Law 152-FZ, do not send real invoices or messages containing personal data to the API without prior anonymization.

### How the Run Works

Conditions: `temperature=0`, no forced JSON mode, 6-point validator checking schema, dates, TIN/KPP, line items, and arithmetic to 0.01 RUB.

* **Stability:** each document is run twice (2 runs per model) to measure output stability — even at `temperature=0`, JSON can differ between runs.
* **Latency & cost:** time is the average model response time per document in seconds; cost is taken from the actual charge in the `usage.cost_rub` field of the Heli API response (not calculated from a pricing formula) and scaled to 1,000 documents.

> **Warning:** a paid run (without `--dry-run`) sends real requests via `https://getheli.ru/v1` and deducts funds from the balance of your `HELI_API_KEY`. Before running, check the budget guard (`--budget-rub`) and start with `--dry-run` or a free `:free` model.

Current pricing: [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json).

### Quick Start

Get a `sk-heli-...` key at [getheli.ru](https://getheli.ru/?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json) (base URL `https://getheli.ru/v1`, works without VPN, catalog of text, image, video, audio, and 3D models, 13 `:free` models for 0 RUB after email confirmation):

```bash
export HELI_API_KEY="sk-heli-..."
python3 run_benchmark.py --dry-run
python3 run_benchmark.py --budget-rub 30
python3 report.py


```

Links: [API Docs](https://getheli.ru/docs?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json) · [Templates](https://getheli.ru/templates?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json) · [Heli bot](https://getheli.ru/bot?utm_source=github&utm_medium=readme&utm_campaign=ru-invoice-json) · [Turnkey integration (Solentica)](https://solentica.agency/)

Powered by Heli
