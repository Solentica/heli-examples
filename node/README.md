# Node.js: пакет openai + Heli

```bash
npm install
export HELI_API_KEY=sk-heli-ВАШ_КЛЮЧ
node chat.mjs "Привет"
node stream.mjs
node embeddings.mjs
```

В `new OpenAI({ ... })` меняются только `apiKey` и `baseURL: "https://getheli.ru/v1"`.
Остальной код — как с OpenAI. Работает в Node.js 18+ (ES modules, top-level await).

По умолчанию `chat.mjs` вызывает `deepseek/deepseek-v4-flash` (переменная `HELI_MODEL`).

Тот же подход подходит для Vercel AI SDK и других библиотек с OpenAI-совместимым клиентом:
укажите base URL `https://getheli.ru/v1` и ключ `sk-heli-...`.

[Powered by Heli](https://getheli.ru?utm_source=github_examples&utm_medium=readme&utm_campaign=heli-examples&utm_content=node)
