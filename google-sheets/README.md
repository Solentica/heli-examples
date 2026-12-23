# Google Таблицы + Heli: функция `=ASK()`

Пользовательская функция для ячейки Google Таблиц. Один ключ `sk-heli-…` открывает более 1 500 моделей, а также модели для изображений, видео, аудио и 3D — без VPN, оплата в рублях. Формула отправляет `https://getheli.ru/v1` (метод `POST /chat/completions`) и возвращает только текст из `choices[0].message.content`.

Описание шаблона на сайте: [страница шаблона](https://getheli.ru/templates/google-sheets?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=google-sheets-ask).

Ключ в код и в ячейки не кладётся: его читают из свойства скрипта `HELI_API_KEY`.

## Чеклист

1. Возьмите ключ в кабинете [getheli.ru](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=google-sheets-ask): регистрация по email с подтверждением или через Google / Яндекс ID, затем скопируйте `sk-heli-…`. После подтверждения email модели с суффиксом `:free` работают при балансе 0 ₽; при нулевом балансе платные модели вернут `402`.
2. Откройте таблицу → **Расширения** → **Apps Script**. Замените содержимое `Code.gs` кодом из [файла репозитория](Code.gs) и сохраните проект.
3. **Настройки проекта** → **Свойства скрипта** → добавьте свойство `HELI_API_KEY`. В значение вставьте свой ключ. В `Code.gs` ключа нет.
4. Вернитесь в таблицу и введите формулу. При первом запуске Apps Script спросит доступ к внешним запросам — подтвердите его для своего аккаунта.

```text
=ASK("Переведи на английский: Доброе утро")
```

Текст из ячейки `A2`:

```text
=ASK(A2)
```

## Модель

Без второго аргумента запрос идёт на `deepseek/deepseek-v4-flash`. Другой слаг берите из [каталога Heli](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=google-sheets-ask). В примерах этого репозитория уже есть `deepseek/deepseek-chat`, `openai/gpt-4.1-mini`, `openai/gpt-4.1`, `anthropic/claude-sonnet-4.6` и `google/gemma-4-26b-a4b-it`.

После подтверждения email можно проверить формулу за 0 ₽ без пополнения баланса: укажите любую из 14 моделей с суффиксом `:free` из [бесплатных моделей Heli](https://getheli.ru/free?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=google-sheets-ask), например `=ASK(A2; "google/gemma-4-26b-a4b-it:free")`.

| Формула | Поведение |
|---------|-----------|
| `=ASK("Кратко объясни VLOOKUP")` | модель по умолчанию `deepseek/deepseek-v4-flash` |
| `=ASK(A1; "deepseek/deepseek-chat")` | тот же запрос, другая модель из каталога |
| `=ASK(A2; "google/gemma-4-26b-a4b-it:free")` | тест за 0 ₽, одна из 14 моделей `:free` |

В русской локали Google Таблиц аргументы часто разделяют точкой с запятой:

```text
=ASK("Суммируй в три пункта"; "deepseek/deepseek-v4-flash")
```

После правки кода обновите ячейку (F2 → Enter) или пересчитайте лист.

## Ключ

- Не вставляйте `sk-heli-…` в ячейки, комментарии к ячейкам и в `Code.gs`.
- Храните ключ только в свойствах скрипта (`HELI_API_KEY`).
- Не открывайте таблицу на редактирование посторонним: кто меняет скрипт или свойства, видит ключ.
- Если ключ утёк, отзовите его в кабинете Heli и создайте новый.

## Ответ и ошибки

- Успех: в ячейке текст ответа модели.
- `401`: неверный или отозванный ключ. Проверьте `HELI_API_KEY` в свойствах скрипта.
- `402`: баланс Heli равен нулю, пополните его в кабинете.
- `429`: слишком много неуспешных попыток авторизации с одного IP. Подождите и запустите снова.
- Другой код: ячейка покажет `Heli HTTP` и номер. Текст тела ответа в ячейку не копируется.
- Пустой запрос и пустое свойство ключа в API не уходят.

Лимиты Google на время пользовательской функции и квоты `UrlFetchApp` остаются как есть: длинный ответ может не успеть вернуться в ячейку.

Документация API: [getheli.ru/docs](https://getheli.ru/docs?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=google-sheets-ask).

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=google-sheets-ask)
