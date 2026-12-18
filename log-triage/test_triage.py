"""Unit-тесты triage.py без сети и без живого ключа."""

from __future__ import annotations

import json
import unittest
from unittest.mock import MagicMock, patch

import triage


class TestChunking(unittest.TestCase):
    def test_log_chunks_on_line_boundary(self) -> None:
        lines = ["a\n"] * 100
        text = "".join(lines)
        chunks = triage.chunk_by_lines(text, 50)
        self.assertGreater(len(chunks), 1)
        for ch in chunks:
            self.assertLessEqual(len(ch), 50)

    def test_diff_splits_on_diff_git(self) -> None:
        text = "diff --git a/x b/x\n+1\n\ndiff --git a/y b/y\n+2\n"
        chunks = triage.split_into_chunks(text, "diff", 10000)
        self.assertEqual(len(chunks), 2)

    def test_detect_kind(self) -> None:
        self.assertEqual(triage.detect_kind("diff --git a/foo"), "diff")
        self.assertEqual(triage.detect_kind("2024 ERROR"), "log")


class TestValidation(unittest.TestCase):
    def test_valid_log_json(self) -> None:
        obj = {
            "severity": "error",
            "category": "timeout",
            "summary": "s",
            "evidence": ["e"],
            "suggested_check": "c",
        }
        self.assertTrue(triage.validate_log_obj(obj))

    def test_valid_diff_json(self) -> None:
        obj = {
            "risk": "low",
            "summary": "s",
            "changes": ["c"],
            "possible_bugs": [],
            "tests_to_run": ["t"],
        }
        self.assertTrue(triage.validate_diff_obj(obj))


class TestCost(unittest.TestCase):
    def test_builtin_cost(self) -> None:
        cost = triage.estimate_cost_rub(
            "google/gemma-4-26b-a4b-it", 1_000_000, 1_000_000
        )
        self.assertAlmostEqual(cost, 22.0, places=3)

    @patch("urllib.request.urlopen")
    def test_fetch_fallback(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = OSError("offline")
        cost = triage.estimate_cost_rub("thinkingmachines/inkling-2-mini", 2_000_000, 0)
        self.assertAlmostEqual(cost, 7.0, places=3)


def _log_response() -> MagicMock:
    body = json.dumps(
        {
            "severity": "error",
            "category": "network",
            "summary": "ok",
            "evidence": ["x"],
            "suggested_check": "y",
        }
    )
    usage = MagicMock(prompt_tokens=10, completion_tokens=5)
    choice = MagicMock(message=MagicMock(content=body))
    return MagicMock(choices=[choice], usage=usage)


class TestApiFlow(unittest.TestCase):
    def test_json_retry_then_success(self) -> None:
        client = MagicMock()
        bad = MagicMock(
            choices=[MagicMock(message=MagicMock(content="{not json"))],
            usage=MagicMock(prompt_tokens=1, completion_tokens=1),
        )
        good = _log_response()
        client.chat.completions.create.side_effect = [bad, good]
        _, obj, _ = triage.call_chunk(client, "m", "log", "line", 0)
        self.assertEqual(obj["severity"], "error")
        self.assertEqual(client.chat.completions.create.call_count, 2)

    def test_concurrency_preserves_order(self) -> None:
        client = MagicMock()

        def fake_create(**kwargs: object) -> MagicMock:
            user = kwargs["messages"][1]["content"]
            idx = int(user.split("индекс ")[1].split(":")[0].strip())
            body = json.dumps(
                {
                    "severity": "info",
                    "category": "other",
                    "summary": f"chunk {idx}",
                    "evidence": [],
                    "suggested_check": "",
                }
            )
            return MagicMock(
                choices=[MagicMock(message=MagicMock(content=body))],
                usage=MagicMock(prompt_tokens=1, completion_tokens=1),
            )

        client.chat.completions.create.side_effect = fake_create
        text = "\n".join(f"line {i}" for i in range(5))
        chunks = triage.split_into_chunks(text, "log", 8)
        results, usage = triage.process_input(
            client, "google/gemma-4-26b-a4b-it", text, "log", 8, 3
        )
        self.assertEqual(len(results), len(chunks))
        for i, row in enumerate(results):
            self.assertIn(f"chunk {i}", row["summary"])
        self.assertGreater(usage["prompt_tokens"], 0)


if __name__ == "__main__":
    unittest.main()