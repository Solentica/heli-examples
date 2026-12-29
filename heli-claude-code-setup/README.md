# Подключение Claude Code к Heli API

Минимальная настройка CLI `claude` для работы через [Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=claude-code-setup) — один ключ `sk-heli-…` открывает более 1 500 моделей, а также модели для изображений, видео, аудио и 3D, без VPN, оплата в рублях.

Описание шаблона на сайте: [страница шаблона](https://getheli.ru/templates/claude-code-setup?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=claude-code-setup).

Отдельный расширенный стартер для 5 coding-агентов (Claude Code, Cursor, Codex CLI, Cline, Roo Code) со скриптами для macOS/Linux/Windows и офлайн-валидатором конфигов: [Solentica/claude-code-ru-heli](https://github.com/Solentica/claude-code-ru-heli).

Это настройка локального CLI через переменные окружения, а не подписка и не кнопка в кабинете.

## Чеклист: три шага

1. **Получите ключ:** зарегистрируйтесь на [getheli.ru](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=claude-code-setup) и скопируйте ключ `sk-heli-…` в кабинете. Ключ выдаётся сразу после регистрации; первые запросы работают после пополнения картой или СБП от 10 ₽ либо по тест-счёту по ИНН от 1 ₽ (при нулевом балансе API возвращает `402`).
2. **Установите Claude Code CLI** (требуется Node.js 18+):

```bash
npm install -g @anthropic-ai/claude-code
```

3. **Настройте переменные окружения и проверьте соединение:**

```bash
cd heli-claude-code-setup
cp .env.example .env          # впишите ваш ANTHROPIC_AUTH_TOKEN, файл .env не коммитьте
source ./setup.sh             # экспортирует переменные в текущую сессию
bash ./check-messages.sh      # проверит POST https://getheli.ru/v1/messages
claude
```

Для проверки без сети и без ключа запустите:

```bash
bash ./check-messages.sh --dry-run
```

## Переменные окружения

В `.env.example` собраны 4 документированные переменные из [документации Heli по Claude Code](https://getheli.ru/docs/claude-code?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=claude-code-setup):

| Переменная | Значение по умолчанию | Пояснение |
|------------|-----------------------|-----------|
| `ANTHROPIC_AUTH_TOKEN` | `sk-heli-ВАШ_КЛЮЧ` | ваш API-ключ Heli (также поддерживается `ANTHROPIC_API_KEY` и заголовок `x-api-key`) |
| `ANTHROPIC_BASE_URL` | `https://getheli.ru` | **строго без `/v1` и без хвостового слэша** — CLI сам добавляет `/v1/messages` |
| `ANTHROPIC_MODEL` | `deepseek/deepseek-v4-flash` | основная модель из каталога Heli |
| `ANTHROPIC_DEFAULT_HAIKU_MODEL` | `deepseek/deepseek-v4-flash` | служебная быстрая модель |

Полный список — в [каталоге моделей Heli](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=claude-code-setup) (более 1 500 моделей, а также модели для изображений, видео, аудио и 3D).

## Проверка через curl

```bash
curl -sS https://getheli.ru/v1/messages \
  -H "x-api-key: $ANTHROPIC_AUTH_TOKEN" \
  -H "anthropic-version: 2023-06-01" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek/deepseek-v4-flash",
    "max_tokens": 32,
    "messages": [{"role": "user", "content": "Ответь одним словом: ок"}]
  }'
```

## Коды ошибок

- `401` — неверный или отозванный ключ Heli.
- `402` — нулевой баланс, пополните счёт в кабинете.
- `429` — превышен лимит запросов (RPM или бюджет ключа).
- `502` — временная ошибка на стороне модели, повторите запрос или смените модель.

## Дальше

- [Документация Claude Code в Heli](https://getheli.ru/docs/claude-code?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=claude-code-setup)
- [Для бизнеса (счёт по ИНН и акты)](https://getheli.ru/business?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=claude-code-setup)

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=claude-code-setup)
