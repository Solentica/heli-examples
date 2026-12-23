# Cursor + Heli: Override OpenAI Base URL

Heli подключается к Cursor вместо OpenAI: тот же протокол, более 1 500 моделей, а также модели для изображений, видео, аудио и 3D, оплата в рублях, без VPN.

1. Получите ключ на [getheli.ru](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=cursor): «Создать аккаунт», затем скопируйте `sk-heli-...` из кабинета.
2. В Cursor откройте **Settings → Models** (раздел API Keys).
3. В поле **OpenAI API Key** вставьте ключ `sk-heli-...`.
4. Включите **Override OpenAI Base URL** и укажите `https://getheli.ru/v1`.
5. Добавьте модель по слагу из каталога Heli. В примерах этого репозитория по умолчанию
   `deepseek/deepseek-v4-flash`. Другие слаги, например `openai/gpt-4.1-mini` или
   `anthropic/claude-sonnet-4.6`, сверьте на [getheli.ru/models](https://getheli.ru/models?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=cursor) и выберите модель в чате.

```
OpenAI API Key:           sk-heli-ВАШ_КЛЮЧ
Override OpenAI Base URL: https://getheli.ru/v1
Model:                    deepseek/deepseek-v4-flash
```

Если запросы возвращают `402`, на балансе Heli нет средств: пополните его в кабинете рублями (карта РФ, СБП).
`401` означает неверный или отозванный ключ.

Те же base URL и ключ подходят для других редакторов и агентов с OpenAI-совместимым API
(Continue, Cline, Roo Code, Zed и т.п.).

Подробнее: [getheli.ru/docs/cursor](https://getheli.ru/docs/cursor?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=cursor).

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=cursor)
