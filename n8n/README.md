# n8n + Heli

Два способа подключить Heli к n8n: готовая нода OpenAI с другим Base URL или универсальная нода HTTP Request.

## Способ 1. Нода OpenAI / OpenAI Chat Model

1. **Credentials → Create credential → OpenAI API**.
2. **API Key**: ваш ключ `sk-heli-...`.
3. В поле **Base URL** укажите `https://getheli.ru/v1`. Organization ID оставьте пустым.
4. В ноде **OpenAI Chat Model** (AI Agent, Basic LLM Chain) или **OpenAI → Message a model** выберите этот credential.
5. Модель укажите по ID (режим *By ID*). В примерах этого репозитория по умолчанию `deepseek/deepseek-v4-flash`.
   Другие слаги, например `openai/gpt-4.1-mini` или `anthropic/claude-sonnet-4.6`, сверьте на [getheli.ru/models](https://getheli.ru/models?utm_source=github_examples&utm_medium=readme&utm_campaign=heli-examples&utm_content=n8n).

Поле Base URL есть в OpenAI credential в актуальных версиях n8n. Если в вашей версии его нет, используйте способ 2.

## Способ 2. HTTP Request (готовый workflow)

Импортируйте [heli-chat-workflow.json](heli-chat-workflow.json): меню workflow → **Import from File**.

1. Создайте credential **Header Auth**: Name `Authorization`, Value `Bearer sk-heli-ВАШ_КЛЮЧ`.
2. Выберите его в ноде **Heli Chat Completion**.
3. Нажмите **Test workflow**. Ответ модели окажется в поле `answer`.

Нода отправляет `POST https://getheli.ru/v1/chat/completions` в формате OpenAI:

```json
{
  "model": "deepseek/deepseek-v4-flash",
  "messages": [{ "role": "user", "content": "{{ $json.prompt }}" }]
}
```

Храните ключ в credentials n8n, а не в тексте workflow.
При нулевом балансе Heli вернёт `402` — нода покажет ошибку, пополните баланс в кабинете.

Черновики ответов на отзывы Wildberries и Ozon: [wb-ozon-reviews-bot/n8n](../wb-ozon-reviews-bot/n8n).

Квалификация входящих писем и черновик ответа: [kvalifikaciya-pisem/n8n](../kvalifikaciya-pisem/n8n).

Три шага на одном ключе и журнал токенов: [multi-model-journal](multi-model-journal).

[Powered by Heli](https://getheli.ru?utm_source=github_examples&utm_medium=readme&utm_campaign=heli-examples&utm_content=n8n)
