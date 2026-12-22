"""Unit-тесты bot.py без сети и без Telegram."""

from __future__ import annotations

import asyncio
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import bot


class TestDefaults(unittest.TestCase):
    def test_default_base_url_constant(self) -> None:
        self.assertEqual(bot.DEFAULT_BASE_URL, "https://getheli.ru/v1")

    def test_default_model_constant(self) -> None:
        self.assertEqual(bot.DEFAULT_MODEL, "google/gemma-4-26b-a4b-it:free")


class TestHistoryStore(unittest.TestCase):
    def test_append_and_get(self) -> None:
        store = bot.HistoryStore(20)
        store.append(1, "user", "привет")
        store.append(1, "assistant", "ответ")
        self.assertEqual(
            store.get(1),
            [
                {"role": "user", "content": "привет"},
                {"role": "assistant", "content": "ответ"},
            ],
        )

    def test_trim_to_max_history(self) -> None:
        store = bot.HistoryStore(2)
        store.append(1, "user", "1")
        store.append(1, "assistant", "2")
        store.append(1, "user", "3")
        self.assertEqual(len(store.get(1)), 2)
        self.assertEqual(store.get(1)[0]["content"], "2")

    def test_reset(self) -> None:
        store = bot.HistoryStore(20)
        store.append(1, "user", "x")
        store.reset(1)
        self.assertEqual(store.get(1), [])

    def test_system_prompt_in_build_messages(self) -> None:
        store = bot.HistoryStore(20)
        store.append(1, "user", "q")
        msgs = store.build_messages(1, "Система")
        self.assertEqual(msgs[0], {"role": "system", "content": "Система"})
        self.assertEqual(msgs[1]["role"], "user")


class TestSplitMessage(unittest.TestCase):
    def test_short_unchanged(self) -> None:
        self.assertEqual(bot.split_message("abc"), ["abc"])

    def test_splits_at_limit(self) -> None:
        text = "a" * 5000
        parts = bot.split_message(text, max_len=4096)
        self.assertEqual(len(parts), 2)
        self.assertEqual(len(parts[0]), 4096)
        self.assertEqual(len(parts[1]), 904)


class TestFormatApiError(unittest.TestCase):
    def test_401(self) -> None:
        from openai import AuthenticationError

        exc = AuthenticationError("bad", response=MagicMock(), body=None)
        msg = bot.format_api_error(exc, model="x:free")
        self.assertIn("401", msg)
        self.assertIn("HELI_API_KEY", msg)

    def test_402(self) -> None:
        from openai import APIStatusError

        exc = APIStatusError("pay", response=MagicMock(status_code=402), body=None)
        msg = bot.format_api_error(exc, model="paid/model")
        self.assertIn("402", msg)
        self.assertIn(":free", msg)
        self.assertIn("getheli.ru", msg)

    def test_429_free_model(self) -> None:
        from openai import APIStatusError

        exc = APIStatusError("lim", response=MagicMock(status_code=429), body=None)
        msg = bot.format_api_error(exc, model="google/gemma-4-26b-a4b-it:free")
        self.assertIn("429", msg)
        self.assertIn("10", msg)
        self.assertIn("100", msg)

    def test_timeout(self) -> None:
        msg = bot.format_api_error(asyncio.TimeoutError(), model="m")
        self.assertIn("время ожидания", msg.lower())


class TestHeliChatService(unittest.IsolatedAsyncioTestCase):
    async def test_generate_reply_updates_history(self) -> None:
        history = bot.HistoryStore(20)
        mock_create = AsyncMock(
            return_value=MagicMock(
                choices=[MagicMock(message=MagicMock(content="Ответ модели"))]
            )
        )
        client = MagicMock()
        service = bot.HeliChatService(
            client,
            model="google/gemma-4-26b-a4b-it:free",
            history=history,
            system_prompt="Ты бот",
            completion_fn=mock_create,
        )
        reply = await service.generate_reply(42, "Вопрос")
        self.assertEqual(reply, "Ответ модели")
        mock_create.assert_awaited_once()
        call_kwargs = mock_create.await_args.kwargs
        self.assertEqual(call_kwargs["model"], "google/gemma-4-26b-a4b-it:free")
        msgs = call_kwargs["messages"]
        self.assertEqual(msgs[0], {"role": "system", "content": "Ты бот"})
        self.assertEqual(msgs[-1], {"role": "user", "content": "Вопрос"})
        stored = history.get(42)
        self.assertEqual(stored[-1], {"role": "assistant", "content": "Ответ модели"})


class TestBuildServiceFromEnv(unittest.TestCase):
    @patch.dict(
        os.environ,
        {
            "HELI_API_KEY": "sk-heli-test",
            "HELI_BASE_URL": "",
            "HELI_MODEL": "",
        },
        clear=False,
    )
    def test_env_defaults(self) -> None:
        client = MagicMock()
        service, _ = bot.build_service_from_env(client)
        self.assertEqual(service.model, bot.DEFAULT_MODEL)


if __name__ == "__main__":
    unittest.main()