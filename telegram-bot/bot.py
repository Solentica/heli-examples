#!/usr/bin/env python3
"""Telegram-бот с диалогом через API Heli (OpenAI-совместимый chat completions)."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from dotenv import load_dotenv
from openai import APIConnectionError, APITimeoutError, AsyncOpenAI, AuthenticationError
from openai import APIStatusError

DEFAULT_BASE_URL = "https://getheli.ru/v1"
DEFAULT_MODEL = "google/gemma-4-26b-a4b-it:free"
DEFAULT_MAX_HISTORY = 20
TELEGRAM_MAX_MESSAGE_LEN = 4096

logger = logging.getLogger(__name__)

WELCOME_TEXT = """Привет! Я текстовый бот: отправьте сообщение — отвечу с помощью модели Heli.

Команды:
/reset — очистить историю диалога в этом чате
/model — показать активную модель

Powered by Heli"""


def load_env_file(path: Path) -> None:
    """Подхватывает .env рядом со скриптом, не затирая уже заданное окружение."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def split_message(text: str, max_len: int = TELEGRAM_MAX_MESSAGE_LEN) -> list[str]:
    """Делит длинный ответ на части для лимита Telegram."""
    if not text:
        return [""]
    if len(text) <= max_len:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_len, len(text))
        chunks.append(text[start:end])
        start = end
    return chunks


def format_api_error(exc: BaseException, *, model: str) -> str:
    """Человекочитаемые сообщения об ошибках API без раскрытия внутренних деталей."""
    if isinstance(exc, AuthenticationError):
        return (
            "Ошибка 401: неверный или отозванный HELI_API_KEY. "
            "Проверьте ключ во вкладке «Ключи» кабинета getheli.ru."
        )
    if isinstance(exc, APIStatusError):
        code = exc.status_code
        if code == 402:
            return (
                "Ошибка 402: недостаточно средств на балансе для выбранной модели. "
                "Для моделей с суффиксом :free (например google/gemma-4-26b-a4b-it:free) "
                "запросы возможны при нулевом балансе после подтверждения email; "
                "для платных моделей пополните баланс на getheli.ru."
            )
        if code == 429:
            hint = ""
            if model.endswith(":free"):
                hint = (
                    " Для моделей :free действуют лимиты 10 запросов в минуту "
                    "и 100 запросов в день."
                )
            return f"Ошибка 429: превышен лимит запросов.{hint} Подождите и попробуйте снова."
        return f"Ошибка API ({code}): временно не удалось получить ответ."
    if isinstance(exc, (APITimeoutError, asyncio.TimeoutError)):
        return "Превышено время ожидания ответа от API. Попробуйте позже."
    if isinstance(exc, APIConnectionError):
        return "Сетевая ошибка при обращении к API. Проверьте соединение и повторите."
    return "Не удалось получить ответ. Попробуйте позже."


class HistoryStore:
    """История сообщений по chat_id (кольцевой буфер по числу сообщений)."""

    def __init__(self, max_messages: int) -> None:
        self._max = max(1, max_messages)
        self._data: dict[int, deque[dict[str, str]]] = {}

    def get(self, chat_id: int) -> list[dict[str, str]]:
        if chat_id not in self._data:
            return []
        return list(self._data[chat_id])

    def append(self, chat_id: int, role: str, content: str) -> None:
        if chat_id not in self._data:
            self._data[chat_id] = deque(maxlen=self._max)
        self._data[chat_id].append({"role": role, "content": content})

    def reset(self, chat_id: int) -> None:
        self._data.pop(chat_id, None)

    def build_messages(
        self, chat_id: int, system_prompt: str | None
    ) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.extend(self.get(chat_id))
        return messages


class HeliChatService:
    """Вызов chat completions и обновление истории."""

    def __init__(
        self,
        client: AsyncOpenAI,
        *,
        model: str,
        history: HistoryStore,
        system_prompt: str | None = None,
        completion_fn: Callable[..., Any] | None = None,
    ) -> None:
        self._client = client
        self._model = model
        self._history = history
        self._system_prompt = system_prompt
        self._completion_fn = completion_fn or client.chat.completions.create

    @property
    def model(self) -> str:
        return self._model

    async def generate_reply(self, chat_id: int, user_text: str) -> str:
        self._history.append(chat_id, "user", user_text)
        messages = self._history.build_messages(chat_id, self._system_prompt)
        response = await self._completion_fn(
            model=self._model,
            messages=messages,
        )
        reply = (response.choices[0].message.content or "").strip()
        self._history.append(chat_id, "assistant", reply)
        return reply


def env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def build_service_from_env(
    client: AsyncOpenAI | None = None,
) -> tuple[HeliChatService, HistoryStore]:
    api_key = os.environ.get("HELI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Задайте HELI_API_KEY в окружении или в файле .env")

    base_url = os.getenv("HELI_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL
    model = os.getenv("HELI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    system_prompt = os.getenv("HELI_SYSTEM_PROMPT", "").strip() or None
    max_history = env_int("HELI_MAX_HISTORY", DEFAULT_MAX_HISTORY)

    if client is None:
        client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    history = HistoryStore(max_history)
    service = HeliChatService(
        client,
        model=model,
        history=history,
        system_prompt=system_prompt,
    )
    return service, history


def create_router(service: HeliChatService, history: HistoryStore) -> Router:
    router = Router()

    @router.message(CommandStart())
    async def cmd_start(message: Message) -> None:
        await message.answer(WELCOME_TEXT)

    @router.message(Command("reset"))
    async def cmd_reset(message: Message) -> None:
        if message.chat:
            history.reset(message.chat.id)
        await message.answer("История диалога в этом чате очищена.")

    @router.message(Command("model"))
    async def cmd_model(message: Message) -> None:
        await message.answer(f"Активная модель: `{service.model}`", parse_mode="Markdown")

    @router.message()
    async def on_text(message: Message) -> None:
        if not message.text or not message.chat:
            return
        chat_id = message.chat.id
        try:
            reply = await service.generate_reply(chat_id, message.text)
        except Exception as exc:
            logger.exception("Heli API error for chat %s", chat_id)
            err = format_api_error(exc, model=service.model)
            await message.answer(err)
            return
        for chunk in split_message(reply):
            await message.answer(chunk)

    return router


async def run_bot(token: str, service: HeliChatService, history: HistoryStore) -> None:
    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(create_router(service, history))
    await dp.start_polling(bot)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    load_env_file(Path(__file__).resolve().parent / ".env")
    load_dotenv()

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("Задайте TELEGRAM_BOT_TOKEN в окружении или в файле .env", file=sys.stderr)
        sys.exit(1)

    try:
        service, history = build_service_from_env()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    asyncio.run(run_bot(token, service, history))


if __name__ == "__main__":
    main()