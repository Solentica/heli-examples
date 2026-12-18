#!/usr/bin/env python3
"""Анализ логов приложения или git diff в строгий JSON с оценкой стоимости в рублях (API Heli)."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal

DEFAULT_BASE_URL = "https://getheli.ru/v1"
DEFAULT_MODEL = "google/gemma-4-26b-a4b-it"
MODELS_JSON_URL = "https://getheli.ru/models.json"

# Цены за 1 млн токенов (вход / выход), ₽ — проверено 18.12.2026
BUILTIN_PRICES: dict[str, tuple[float, float]] = {
    "thinkingmachines/inkling-2-mini": (3.5, 14.0),
    "google/gemma-4-26b-a4b-it": (5.0, 17.0),
    "qwen/qwen3.8-27b": (6.0, 187.0),
    "deepseek/deepseek-v4-flash": (12.5, 25.0),
}

LOG_REQUIRED_KEYS = ("severity", "category", "summary", "evidence", "suggested_check")
DIFF_REQUIRED_KEYS = ("risk", "summary", "changes", "possible_bugs", "tests_to_run")
LOG_SEVERITIES = {"error", "warning", "info"}
LOG_CATEGORIES = {
    "timeout",
    "auth",
    "database",
    "network",
    "config",
    "dependency",
    "other",
}
DIFF_RISKS = {"high", "medium", "low"}

LOG_SYSTEM = """Ты анализируешь фрагмент лога сервера. Верни строго один JSON-объект без markdown:
{"severity":"error|warning|info","category":"timeout|auth|database|network|config|dependency|other",
"summary":"краткое описание на русском","evidence":["цитаты из лога"],"suggested_check":"что проверить дальше"}
Поле evidence — массив коротких строк из лога."""

DIFF_SYSTEM = """Ты ревьюишь git diff. Верни строго один JSON-объект без markdown:
{"risk":"high|medium|low","summary":"краткое описание на русском","changes":["список изменений"],
"possible_bugs":["риски"],"tests_to_run":["тесты или проверки"]}"""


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


def detect_kind(text: str) -> Literal["log", "diff"]:
    if text.lstrip().startswith("diff --git"):
        return "diff"
    return "log"


def split_diff_files(text: str) -> list[str]:
    parts = re.split(r"(?=^diff --git )", text, flags=re.MULTILINE)
    return [p for p in parts if p.strip()]


def chunk_by_lines(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    lines = text.splitlines(keepends=True)
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for line in lines:
        line_len = len(line)
        if current and size + line_len > max_chars:
            chunks.append("".join(current))
            current = [line]
            size = line_len
        else:
            current.append(line)
            size += line_len
    if current:
        chunks.append("".join(current))
    return chunks


def split_into_chunks(text: str, kind: str, max_chars: int) -> list[str]:
    if kind == "diff":
        file_parts = split_diff_files(text)
        chunks: list[str] = []
        for part in file_parts:
            chunks.extend(chunk_by_lines(part, max_chars))
        return chunks if chunks else chunk_by_lines(text, max_chars)
    return chunk_by_lines(text, max_chars)


def validate_log_obj(obj: dict[str, Any]) -> bool:
    if not all(k in obj for k in LOG_REQUIRED_KEYS):
        return False
    if obj["severity"] not in LOG_SEVERITIES:
        return False
    if obj["category"] not in LOG_CATEGORIES:
        return False
    if not isinstance(obj["evidence"], list):
        return False
    return True


def validate_diff_obj(obj: dict[str, Any]) -> bool:
    if not all(k in obj for k in DIFF_REQUIRED_KEYS):
        return False
    if obj["risk"] not in DIFF_RISKS:
        return False
    for key in ("changes", "possible_bugs", "tests_to_run"):
        if not isinstance(obj[key], list):
            return False
    return True


def parse_model_json(content: str, kind: str) -> dict[str, Any]:
    obj = json.loads(content)
    if not isinstance(obj, dict):
        raise ValueError("expected JSON object")
    if kind == "log" and not validate_log_obj(obj):
        raise ValueError("invalid log schema")
    if kind == "diff" and not validate_diff_obj(obj):
        raise ValueError("invalid diff schema")
    return obj


def fetch_model_prices(model: str) -> tuple[float, float] | None:
    try:
        with urllib.request.urlopen(MODELS_JSON_URL, timeout=5) as resp:
            data = json.load(resp)
        for entry in data.get("data", data) if isinstance(data, dict) else data:
            if not isinstance(entry, dict):
                continue
            mid = entry.get("id") or entry.get("slug") or entry.get("model")
            if mid != model:
                continue
            pin = entry.get("pricing", {}).get("prompt") or entry.get("input_price")
            pout = entry.get("pricing", {}).get("completion") or entry.get("output_price")
            if pin is not None and pout is not None:
                return float(pin), float(pout)
    except Exception:
        pass
    return None


def estimate_cost_rub(
    model: str, prompt_tokens: int, completion_tokens: int
) -> float:
    prices = fetch_model_prices(model) or BUILTIN_PRICES.get(model)
    if not prices:
        return 0.0
    pin, pout = prices
    return (prompt_tokens * pin + completion_tokens * pout) / 1_000_000


def call_chunk(
    client: Any,
    model: str,
    kind: str,
    chunk: str,
    chunk_index: int,
) -> tuple[int, dict[str, Any], dict[str, int]]:
    system = LOG_SYSTEM if kind == "log" else DIFF_SYSTEM
    user = f"Фрагмент ({kind}), индекс {chunk_index}:\n\n{chunk}"
    usage = {"prompt_tokens": 0, "completion_tokens": 0}

    def one_call() -> dict[str, Any]:
        nonlocal usage
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
        if resp.usage:
            usage = {
                "prompt_tokens": resp.usage.prompt_tokens or 0,
                "completion_tokens": resp.usage.completion_tokens or 0,
            }
        return parse_model_json(resp.choices[0].message.content or "{}", kind)

    try:
        return chunk_index, one_call(), usage
    except Exception:
        try:
            return chunk_index, one_call(), usage
        except Exception as exc:
            warn = {
                "severity": "warning",
                "category": "other",
                "summary": f"Не удалось разобрать ответ модели для фрагмента {chunk_index}",
                "evidence": [str(exc)],
                "suggested_check": "Повторите запрос или уменьшите chunk-chars",
            }
            if kind == "diff":
                warn = {
                    "risk": "medium",
                    "summary": warn["summary"],
                    "changes": [],
                    "possible_bugs": warn["evidence"],
                    "tests_to_run": [warn["suggested_check"]],
                }
            return chunk_index, warn, usage


def process_input(
    client: Any,
    model: str,
    text: str,
    kind: str,
    chunk_chars: int,
    concurrency: int,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    chunks = split_into_chunks(text, kind, chunk_chars)
    results: list[dict[str, Any] | None] = [None] * len(chunks)
    total_prompt = 0
    total_completion = 0

    def task(idx: int, ch: str) -> tuple[int, dict[str, Any], dict[str, int]]:
        return call_chunk(client, model, kind, ch, idx)

    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = [pool.submit(task, i, c) for i, c in enumerate(chunks)]
        for fut in futures:
            idx, obj, usage = fut.result()
            results[idx] = obj
            total_prompt += usage["prompt_tokens"]
            total_completion += usage["completion_tokens"]

    return [r for r in results if r is not None], {
        "prompt_tokens": total_prompt,
        "completion_tokens": total_completion,
    }


def read_input(path: str) -> tuple[str, str]:
    if path == "-":
        text = sys.stdin.read()
        return text, "stdin"
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    return text, str(p)


def build_report(
    source: str,
    kind: str,
    model: str,
    chunk_results: list[dict[str, Any]],
    usage: dict[str, int],
) -> dict[str, Any]:
    cost = estimate_cost_rub(model, usage["prompt_tokens"], usage["completion_tokens"])
    return {
        "source": source,
        "kind": kind,
        "model": model,
        "chunks": chunk_results,
        "usage": {
            **usage,
            "estimated_cost_rub": round(cost, 6),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Разбор логов или git diff через API Heli")
    parser.add_argument("input", help="Путь к файлу или - для stdin")
    parser.add_argument("--kind", choices=("log", "diff"), help="Тип входа (иначе авто)")
    parser.add_argument("--chunk-chars", type=int, default=6000)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--output", help="Файл результата (иначе stdout)")
    args = parser.parse_args()

    load_dotenv(Path(__file__).resolve().parent / ".env")
    api_key = os.environ.get("HELI_API_KEY", "").strip()
    if not api_key:
        print("Задайте HELI_API_KEY (см. .env.example)", file=sys.stderr)
        return 1

    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("HELI_BASE_URL", DEFAULT_BASE_URL),
    )
    model = os.getenv("HELI_MODEL", DEFAULT_MODEL)

    text, source = read_input(args.input)
    kind = args.kind or detect_kind(text)
    chunk_results, usage = process_input(
        client, model, text, kind, args.chunk_chars, args.concurrency
    )
    report = build_report(source, kind, model, chunk_results, usage)
    out = json.dumps(report, ensure_ascii=False, indent=2)

    if args.output:
        Path(args.output).write_text(out + "\n", encoding="utf-8")
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())