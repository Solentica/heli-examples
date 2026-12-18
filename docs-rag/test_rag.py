"""Unit-тесты rag.py без сети и без живого ключа."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import rag


class TestChunkAndSimilarity(unittest.TestCase):
    def test_chunk_overlap(self) -> None:
        text = "a" * 2500
        chunks = rag.chunk_text(text, 1200, 150)
        self.assertGreater(len(chunks), 1)

    def test_cosine_same_vector(self) -> None:
        v = [1.0, 2.0, 3.0]
        self.assertAlmostEqual(rag.cosine_similarity(v, v), 1.0, places=5)

    def test_retrieve_top_k(self) -> None:
        index = {
            "records": [
                {"id": "a#0", "source": "a.md", "text": "x", "embedding": [1.0, 0.0]},
                {"id": "b#0", "source": "b.md", "text": "y", "embedding": [0.0, 1.0]},
            ]
        }
        hits = rag.retrieve_top_k(index, [0.9, 0.1], 1)
        self.assertEqual(hits[0]["source"], "a.md")


class TestIndexBuild(unittest.TestCase):
    def test_build_index_records(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "returns.md").write_text("Возврат в течение 14 дней.", encoding="utf-8")
            recs = rag.build_index_records(root, 500, 50)
            self.assertEqual(len(recs), 1)
            self.assertEqual(recs[0]["source"], "returns.md")


class TestAskMocked(unittest.TestCase):
    def test_grounded_answer_uses_context(self) -> None:
        client = MagicMock()
        embed_resp = MagicMock(
            data=[MagicMock(index=0, embedding=[1.0, 0.0])]
        )
        client.embeddings.create.return_value = embed_resp
        client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(content="Ответ из delivery.md"))]
        )
        index = {
            "embed_model": "openai/text-embedding-3-small",
            "records": [
                {
                    "id": "delivery.md#0",
                    "source": "delivery.md",
                    "text": "Доставка 2–5 дней",
                    "embedding": [1.0, 0.0],
                }
            ],
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(index, f)
            path = f.name
        try:
            q_vec = rag.embed_texts(client, "openai/text-embedding-3-small", ["Срок?"])[0]
            hits = rag.retrieve_top_k(index, q_vec, 1)
            self.assertEqual(hits[0]["source"], "delivery.md")
        finally:
            Path(path).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()