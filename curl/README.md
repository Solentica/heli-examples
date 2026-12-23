# curl: Heli API без SDK

Примеры запросов к OpenAI-совместимому API Heli из России без VPN — без установки SDK, только `curl` и shell-скрипты.

```bash
export HELI_API_KEY=sk-heli-ВАШ_КЛЮЧ
./chat.sh
```

| Скрипт | Endpoint |
|--------|----------|
| [chat.sh](chat.sh) | `POST /v1/chat/completions` |
| [stream.sh](stream.sh) | `POST /v1/chat/completions` с `"stream": true` |
| [models.sh](models.sh) | `GET /v1/models` |
| [embeddings.sh](embeddings.sh) | `POST /v1/embeddings` |
| [transcribe.sh](transcribe.sh) | `POST /v1/audio/transcriptions` (Whisper) — [Транскрибация и озвучка аудио через API из России: цены в ₽](https://getheli.ru/blog/transkribaciya-i-ozvuchka-audio-api-rossiya?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=curl) |
| [ocr.sh](ocr.sh) | `POST /v1/ocr` (формат Mistral OCR, `document_url` или `image_url`) |

Ответы — в формате OpenAI: текст модели лежит в `choices[0].message.content`.
Коды ошибок: `401` — неверный или отозванный ключ, `402` — на балансе нет средств.
`chat.sh` по умолчанию вызывает `deepseek/deepseek-v4-flash`.

[Powered by Heli](https://getheli.ru?utm_source=github&utm_medium=readme&utm_campaign=heli-examples&utm_content=curl)
