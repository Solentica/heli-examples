#!/usr/bin/env python3
"""Локальный RAG по папке .md/.txt без внешней векторной БД (индекс JSON + cosine в Python)."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Sequence

DEFAULT_BASE_URL = "https://getheli.ru/v1"
DEFAULT_CHAT_MODEL = "thinkingmachines/inkling-2-mini"
DEFAULT_EMBED_MODEL = "openai/text-embedding-3-small"

SYSTEM_ASK = """Ты отвечаешь строго по приведённым фрагментам документации.
Указывай имена файлов-источников. Если ответа нет в фрагментах, напиши об этом явно.
Не выдумывай факты вне фрагментов."""


def load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def iter_doc_files(docs_dir: Path) -> list[Path]:
    files: list[Path] = []
    for ext in (".md", ".txt"):
        files.extend(sorted(docs_dir.rglob(f"*{ext}")))
    return files


def chunk_text(text: str, chunk_chars: int, overlap: int) -> list[str]:
    if len(text) <= chunk_chars:
        return [text]
    chunks: list[str] = []
    start = 0
    step = max(1, chunk_chars - overlap)
    while start < len(text):
        chunk = text[start : start + chunk_chars]
        if chunk.strip():
            chunks.append(chunk)
        start += step
    return chunks


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def embed_texts(client: Any, model: str, texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    resp = client.embeddings.create(model=model, input=texts)
    sorted_data = sorted(resp.data, key=lambda d: d.index)
    return [item.embedding for item in sorted_data]


def build_index_records(
    docs_dir: Path, chunk_chars: int, overlap: int
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in iter_doc_files(docs_dir):
        rel = str(path.relative_to(docs_dir))
        text = path.read_text(encoding="utf-8")
        for i, chunk in enumerate(chunk_text(text, chunk_chars, overlap)):
            records.append(
                {
                    "id": f"{rel}#{i}",
                    "source": rel,
                    "chunk_index": i,
                    "text": chunk,
                }
            )
    return records


def cmd_index(args: argparse.Namespace) -> int:
    load_dotenv(Path(__file__).resolve().parent / ".env")
    api_key = os.environ.get("HELI_API_KEY", "").strip()
    if not api_key:
        print("Задайте HELI_API_KEY", file=sys.stderr)
        return 1

    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("HELI_BASE_URL", DEFAULT_BASE_URL),
    )
    embed_model = os.getenv("HELI_EMBED_MODEL", DEFAULT_EMBED_MODEL)
    docs_dir = Path(args.docs_dir)
    records = build_index_records(docs_dir, args.chunk_chars, args.overlap)
    texts = [r["text"] for r in records]
    vectors = embed_texts(client, embed_model, texts)
    for rec, vec in zip(records, vectors):
        rec["embedding"] = vec

    index = {
        "embed_model": embed_model,
        "docs_dir": str(docs_dir.resolve()),
        "chunk_chars": args.chunk_chars,
        "overlap": args.overlap,
        "records": records,
    }
    Path(args.index).write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Indexed {len(records)} chunks -> {args.index}", file=sys.stderr)
    return 0


def retrieve_top_k(
    index: dict[str, Any], query_vec: list[float], top_k: int
) -> list[dict[str, Any]]:
    scored: list[tuple[float, dict[str, Any]]] = []
    for rec in index.get("records", []):
        sim = cosine_similarity(query_vec, rec["embedding"])
        scored.append((sim, rec))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {**rec, "score": score}
        for score, rec in scored[: max(1, top_k)]
    ]


def cmd_ask(args: argparse.Namespace) -> int:
    load_dotenv(Path(__file__).resolve().parent / ".env")
    api_key = os.environ.get("HELI_API_KEY", "").strip()
    if not api_key:
        print("Задайте HELI_API_KEY", file=sys.stderr)
        return 1

    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("HELI_BASE_URL", DEFAULT_BASE_URL),
    )
    chat_model = os.getenv("HELI_MODEL", DEFAULT_CHAT_MODEL)
    embed_model = os.getenv("HELI_EMBED_MODEL", DEFAULT_EMBED_MODEL)

    index_path = Path(args.index)
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if index.get("embed_model"):
        embed_model = index["embed_model"]

    q_vec = embed_texts(client, embed_model, [args.question])[0]
    hits = retrieve_top_k(index, q_vec, args.top_k)
    context = "\n\n".join(
        f"[{h['source']}]\n{h['text']}" for h in hits
    )
    user = f"Вопрос: {args.question}\n\nФрагменты:\n{context}"

    resp = client.chat.completions.create(
        model=chat_model,
        messages=[
            {"role": "system", "content": SYSTEM_ASK},
            {"role": "user", "content": user},
        ],
        temperature=0,
    )
    print(resp.choices[0].message.content or "")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Локальный RAG через API Heli")
    sub = parser.add_subparsers(dest="command", required=True)

    p_index = sub.add_parser("index", help="Построить JSON-индекс")
    p_index.add_argument("docs_dir")
    p_index.add_argument("--index", default="index.json")
    p_index.add_argument("--chunk-chars", type=int, default=1200)
    p_index.add_argument("--overlap", type=int, default=150)
    p_index.set_defaults(func=cmd_index)

    p_ask = sub.add_parser("ask", help="Вопрос по индексу")
    p_ask.add_argument("question")
    p_ask.add_argument("--index", default="index.json")
    p_ask.add_argument("--top-k", type=int, default=4)
    p_ask.set_defaults(func=cmd_ask)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())