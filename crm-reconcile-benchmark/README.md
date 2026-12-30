# crm-reconcile-benchmark

Воспроизводимый бенчмарк моделей из каталога [Heli](https://getheli.ru/?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark) на реальной задаче исправления кода. Три модели чинят Python-модуль сверки заявок с сайта и сделок из CRM, в котором намеренно заложены 5 классов производственных багов:

1. Нормализация телефонов РФ и фолбэк на email.
2. Часовые пояса: `UTC` vs `Europe/Moscow`.
3. Переоткрытые и отменённые сделки, обработка дублей.
4. Идемпотентность при повторном импорте данных.
5. Денежные расчёты через `Decimal` и округление `ROUND_HALF_UP`.

---

## Результаты прогона (26.12.2026)

- **Исходный код с багами:** `public` — 0/5, `hidden` — 4/16.
- **Эталонное решение:** `public` — 5/5, `hidden` — 16/16.

| Модель | Hidden (в среднем) | Стоимость 1 прогона |
| --- | --- | --- |
| `qwen/qwen3-coder-next` | 79% | 1,0975 ₽ |
| `deepseek/deepseek-v4-flash` | 75% | 0,1832 ₽ |
| `deepseek/deepseek-v4.1-flash-1214` | 92% | 0,0722 ₽ |

Общая стоимость всего эксперимента — **4,06 ₽**.

> Цены указаны по снимку каталога на 26.12.2026. Актуальные тарифы — в каталоге: [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark).

Подробный разбор методики, ошибок моделей и логов — в статье: [Сравнение qwen3-coder-next и deepseek-v4-flash на задаче сверки CRM](https://getheli.ru/blog/qwen3-coder-next-vs-deepseek-v4-flash-crm-benchmark?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark).

---

## Как повторить

1. Получите единый API-ключ `sk-heli-...` в личном кабинете [getheli.ru](https://getheli.ru/?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark) (работает из России без VPN; ключ выпускается за 30 секунд; доступны 13 бесплатных моделей `:free` за 0 ₽ после подтверждения email, для платных моделей — пополнение картой/СБП от 100 ₽ или по счёту для ИП и юрлиц от 1 000 ₽).
2. Задайте ключ в переменных окружения и установите зависимости:

```bash
export HELI_API_KEY="sk-heli-..."
pip install -r requirements.txt

```

3. Проверьте окружение локально без сетевых запросов:

```bash
python run_benchmark.py --dry-run

```

4. Запустите бенчмарк с жёстким лимитом расходов в рублях:

```bash
python run_benchmark.py --budget-rub 10

```

---

## Как устроен прогон

* **Разделение тестов:** `public`-тесты (5 шт.) передаются модели вместе с кодом, `hidden`-тесты (16 шт.) скрыты и запускаются только для итоговой оценки.
* **Без утечек:** эталонная реализация модели не показывается.
* **Итерации:** у каждой модели есть до 3 попыток на исправление по итогам `public`-тестов.
* **Контроль бюджета:** скрипт останавливает выполнение при достижении лимита `--budget-rub`.

---

## Три пути внедрения

* **Соберу сам:** этот репозиторий ([github.com/Solentica/heli-examples](https://github.com/Solentica/heli-examples)) и готовые шаблоны интеграций на [getheli.ru/templates](https://getheli.ru/templates?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark).
* **Без кода:** десктопный помощник [Heli bot](https://getheli.ru/bot?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark) — работает без VPN, подключается, например, к 1С, amoCRM, Битрикс24, МойСклад, почте, Яндекс Директу, Метрике и любым другим программам.
* **Под ключ:** внедрение и интеграция с командой официального партнёра [Solentica](https://solentica.agency/).

Powered by Heli

---

## English Summary

**crm-reconcile-benchmark** is a reproducible benchmark evaluating three models from the [Heli](https://getheli.ru/?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark) catalog on repairing a broken Python module that reconciles website leads with CRM deals across 5 bug classes: Russian phone normalization with email fallback, `UTC` vs `Europe/Moscow` timezones, reopened/cancelled deals & duplicates, import idempotency, and `Decimal` (`ROUND_HALF_UP`) money math.

### Results (2026-12-26)

* **Baseline (buggy):** public `0/5`, hidden `4/16`
* **Reference solution:** public `5/5`, hidden `16/16`
* **`qwen/qwen3-coder-next`:** 79% avg on hidden (`1.0975 ₽` per run)
* **`deepseek/deepseek-v4-flash`:** 75% avg on hidden (`0.1832 ₽` per run)
* **`deepseek/deepseek-v4.1-flash-1214`:** 92% avg on hidden (`0.0722 ₽` per run)
* **Total experiment cost:** `4.06 ₽` (catalog snapshot as of 2026-12-26; current pricing at [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark)).

### Quick Start

Get an `sk-heli-...` key at [getheli.ru](https://getheli.ru/?utm_source=github&utm_medium=readme&utm_campaign=crm-reconcile-benchmark), then run:

```bash
export HELI_API_KEY="sk-heli-..."
pip install -r requirements.txt
python run_benchmark.py --dry-run
python run_benchmark.py --budget-rub 10

```

Models see only `public` tests (never `hidden` tests or the reference code), get up to 3 attempts, and stop automatically when `--budget-rub` is reached.

Powered by Heli
