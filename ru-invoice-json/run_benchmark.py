#!/usr/bin/env python3
# Powered by Heli
"""Бенчмарк: извлечение строгого JSON из «грязных» российских счетов, УПД, КП и переписок.

По умолчанию: 5 моделей × 10 текстовых документов × 2 прогона, temperature=0.0.
Ключ читается только из переменной окружения HELI_API_KEY и нигде не печатается и не сохраняется.
Бюджет: жёсткий предохранитель — после каждого вызова считаются накопленные usage.cost_rub и
оценка по каталогу; если любая из сумм (или прогноз следующего вызова) достигает лимита --budget-rub,
прогон останавливается.
Правило qwen: если 1-й прогон qwen/qwen3.8-27b по 10 документам стоит > 8 ₽, второй прогон не делается.

Запуск:
    python3 run_benchmark.py --dry-run
    HELI_API_KEY=sk-heli-... python3 run_benchmark.py --budget-rub 30
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

from validator import check_expected, validate

ROOT = Path(__file__).resolve().parent
RUNS_DIR = ROOT / "runs"
MSK = ZoneInfo("Europe/Moscow")
BASE_URL = "https://getheli.ru/v1"
API = BASE_URL + "/chat/completions"
MODELS_URL = BASE_URL + "/models"
DEFAULT_BUDGET_RUB = Decimal("30")
QWEN = "qwen/qwen3.8-27b"
QWEN_ONE_RUN_IF_OVER = Decimal("8")
DEFAULT_RUNS = 2
TEMPERATURE = 0.0
MAX_TOKENS = 8000

DEFAULT_MODELS = [
    "deepseek/deepseek-v4.1-flash",
    "openai/gpt-5.6-luna",
    "google/gemma-4-31b-it",
    QWEN,
    "deepseek/deepseek-v4.1-flash-1214",
]


def load_system_prompt() -> str:
    return (ROOT / "prompt.txt").read_text(encoding="utf-8").strip()


def load_key() -> str:
    key = os.environ.get("HELI_API_KEY", "").strip()
    if not key:
        print("Задайте переменную окружения HELI_API_KEY", file=sys.stderr)
        sys.exit(2)
    return key


def parse_models(raw: str | list[str] | None) -> list[str]:
    if not raw:
        return list(DEFAULT_MODELS)
    items = raw if isinstance(raw, list) else [raw]
    models: list[str] = []
    for item in items:
        for part in item.split(","):
            mid = part.strip()
            if mid and mid not in models:
                models.append(mid)
    return models or list(DEFAULT_MODELS)


def parse_budget(raw: str) -> Decimal:
    try:
        val = Decimal(raw)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"некорректный бюджет: {raw}") from exc
    if val <= 0:
        raise argparse.ArgumentTypeError("бюджет должен быть > 0")
    return val


def now_msk() -> str:
    return datetime.now(MSK).strftime("%Y-%m-%d %H:%M:%S МСК")


def fetch_models(key: str) -> dict:
    req = urllib.request.Request(MODELS_URL, headers={"Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def snapshot(catalog: dict, models: list[str], run_dir: Path) -> dict:
    data = catalog["data"]
    by = {m["id"]: m for m in data}
    free = sorted(m["id"] for m in data if str(m.get("id", "")).endswith(":free"))
    snap = {
        "source": MODELS_URL,
        "snapshot_at_msk": now_msk(),
        "catalog_models_total": len(data),
        "catalog_free_models": len(free),
        "free_model_ids": free,
        "models": {},
    }
    for mid in models:
        if mid not in by:
            raise SystemExit(f"Модель {mid} отсутствует в каталоге")
        p = by[mid].get("pricing") or {}
        snap["models"][mid] = {
            "currency": p.get("currency"),
            "input_per_1m": p.get("input_per_1m"),
            "output_per_1m": p.get("output_per_1m"),
            "cache_read_per_1m": p.get("cache_read_per_1m"),
            "context_length": by[mid].get("context_length"),
        }
    (run_dir / "prices_snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return snap


def catalog_cost(usage: dict, price: dict) -> Decimal:
    pin = Decimal(str(price["input_per_1m"] or 0))
    pout = Decimal(str(price["output_per_1m"] or 0))
    pcache = Decimal(str(price["cache_read_per_1m"])) if price.get("cache_read_per_1m") is not None else pin
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    cached = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
    cached = min(max(cached, 0), prompt)
    written = int((usage.get("prompt_tokens_details") or {}).get("cache_write_tokens") or 0)
    pwrite = Decimal(str(price["cache_write_per_1m"])) if price.get("cache_write_per_1m") is not None else pin
    written = min(max(written, 0), prompt - cached)
    return (
        Decimal(prompt - cached - written) * pin
        + Decimal(cached) * pcache
        + Decimal(written) * pwrite
        + Decimal(completion) * pout
    ) / Decimal(1_000_000)


def worst_case_call_cost(price: dict) -> Decimal:
    pin = Decimal(str(price["input_per_1m"] or 0))
    pout = Decimal(str(price["output_per_1m"] or 0))
    return (Decimal(6000) * pin + Decimal(MAX_TOKENS) * pout) / Decimal(1_000_000) * Decimal("1.5")


def chat_once(key: str, model: str, messages: list):
    body = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
    }).encode("utf-8")
    req = urllib.request.Request(
        API,
        data=body,
        method="POST",
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    net_err = None
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            raw = resp.read().decode("utf-8")
            status = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        status = e.code
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
        raw = "{}"
        status = 0
        net_err = type(e).__name__
    latency = time.perf_counter() - t0
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {"error": {"message": raw[:500]}}
    return data, latency, status, net_err


def content_of(data: dict) -> str:
    try:
        msg = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return ""
    c = msg.get("content")
    if isinstance(c, list):
        return "".join((p.get("text") or "") if isinstance(p, dict) else str(p) for p in c)
    return c or ""


def slug(model: str) -> str:
    return model.replace("/", "__")


def run_dry(models: list[str], n_runs: int, budget_rub: Decimal) -> None:
    ds_dir = ROOT / "dataset"
    exp_dir = ROOT / "expected"
    if not ds_dir.is_dir() or not exp_dir.is_dir():
        print("ОШИБКА: отсутствуют папки dataset/ и/или expected/", file=sys.stderr)
        sys.exit(1)
    docs = sorted(p.stem for p in ds_dir.glob("doc*.txt"))
    exps = sorted(p.stem for p in exp_dir.glob("doc*.json"))
    if not docs or docs != exps:
        print(f"ОШИБКА: несовпадение dataset ({len(docs)}) и expected ({len(exps)})", file=sys.stderr)
        sys.exit(1)

    print("DRY RUN (без ключа и без сети)")
    bad = check_expected()
    if bad:
        sys.exit(1)

    # Избегаем рекурсии, если dry-run вызывается из самого теста
    if not os.environ.get("RU_INVOICE_DRY_RUN_NESTED"):
        tests_dir = ROOT / "tests"
        if tests_dir.is_dir():
            old_flag = os.environ.get("RU_INVOICE_DRY_RUN_NESTED")
            os.environ["RU_INVOICE_DRY_RUN_NESTED"] = "1"
            try:
                suite = unittest.defaultTestLoader.discover(str(tests_dir))
                result = unittest.TextTestRunner(verbosity=1).run(suite)
            finally:
                if old_flag is None:
                    os.environ.pop("RU_INVOICE_DRY_RUN_NESTED", None)
                else:
                    os.environ["RU_INVOICE_DRY_RUN_NESTED"] = old_flag
            if not result.wasSuccessful():
                sys.exit(1)

    planned_calls = len(models) * len(docs) * n_runs
    print(f"План прогона: {len(models)} моделей × {len(docs)} документов × {n_runs} прогона = {planned_calls} вызовов")
    print(f"Модели: {', '.join(models)}")
    print(f"Лимит бюджета: {budget_rub} ₽ (temperature={TEMPERATURE}, max_tokens={MAX_TOKENS}, без response_format)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Бенчмарк извлечения строгого JSON из RU-документов (Heli API)")
    parser.add_argument(
        "--models",
        nargs="+",
        help="Модели (через пробел или запятую). По умолчанию: " + ", ".join(DEFAULT_MODELS),
    )
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS, help=f"Число прогонов на модель (по умолчанию {DEFAULT_RUNS})")
    parser.add_argument(
        "--budget-rub",
        type=parse_budget,
        default=DEFAULT_BUDGET_RUB,
        help=f"Лимит расходов в рублях (по умолчанию {DEFAULT_BUDGET_RUB})",
    )
    parser.add_argument("--dry-run", action="store_true", help="Офлайн-проверка эталонов и тестов без ключа и сети")
    return parser


def run() -> None:
    args = build_parser().parse_args()
    models = parse_models(args.models)
    n_runs = args.runs
    budget_rub = args.budget_rub
    if n_runs < 1:
        raise SystemExit("--runs должен быть >= 1")
    if args.dry_run:
        run_dry(models, n_runs, budget_rub)
        return

    stop_rub = budget_rub - Decimal("1") if budget_rub > Decimal("1") else budget_rub
    key = load_key()
    system_prompt = load_system_prompt()
    started_dt = datetime.now(MSK)
    started = started_dt.strftime("%Y-%m-%d %H:%M:%S МСК")
    run_stamp = started_dt.strftime("%Y%m%d-%H%M%S")
    run_dir = RUNS_DIR / run_stamp
    run_dir.mkdir(parents=True, exist_ok=True)
    index_path = run_dir / "index.jsonl"

    snap = snapshot(fetch_models(key), models, run_dir)
    print(f"catalog {snap['snapshot_at_msk']}: total {snap['catalog_models_total']}, free {snap['catalog_free_models']}", flush=True)
    docs = sorted(p.stem for p in (ROOT / "dataset").glob("doc*.txt"))
    golds = {d: json.loads((ROOT / "expected" / f"{d}.json").read_text(encoding="utf-8")) for d in docs}

    spent_api = Decimal(0)
    spent_cat = Decimal(0)
    log = [f"start {started}", f"catalog {snap['snapshot_at_msk']} total {snap['catalog_models_total']} free {snap['catalog_free_models']}"]
    stopped = None
    notes = []
    qwen_runs_done_cost = None

    with index_path.open("w", encoding="utf-8") as idx:
        for model in models:
            price = snap["models"][model]
            for run_no in range(1, n_runs + 1):
                if stopped:
                    break
                if model == QWEN and run_no == 2 and qwen_runs_done_cost is not None and qwen_runs_done_cost > QWEN_ONE_RUN_IF_OVER:
                    notes.append(f"{QWEN}: 1-й прогон стоил {float(qwen_runs_done_cost):.4f} ₽ > 8 ₽ — второй прогон не выполнялся")
                    break
                run_cost = Decimal(0)
                for d in docs:
                    guard = max(spent_api, spent_cat)
                    if guard >= stop_rub or guard + worst_case_call_cost(price) >= budget_rub:
                        stopped = f"budget stop before {model} run{run_no} {d}: spent api {spent_api} catalog {spent_cat}"
                        log.append(stopped)
                        break
                    text = (ROOT / "dataset" / f"{d}.txt").read_text(encoding="utf-8")
                    messages = [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": "Текст документа:\n<<<\n" + text + "\n>>>"},
                    ]
                    attempts = []
                    for attempt in range(1, 3):
                        data, latency, status, net_err = chat_once(key, model, messages)
                        attempts.append({"attempt": attempt, "http_status": status, "latency_sec": round(latency, 3), "network_error": net_err})
                        if status == 200 or not (status in (0, 429) or status >= 500):
                            break
                        time.sleep(3)
                    usage = data.get("usage") or {}
                    content = content_of(data)
                    base = f"{slug(model)}__run{run_no}__{d}"
                    (run_dir / f"{base}.response.txt").write_text(content, encoding="utf-8")
                    safe_raw = json.dumps(data, ensure_ascii=False, indent=2)
                    (run_dir / f"{base}.raw.json").write_text(safe_raw, encoding="utf-8")
                    api_cost = Decimal(str(usage.get("cost_rub") or 0))
                    cat_cost = catalog_cost(usage, price) if usage else Decimal(0)
                    spent_api += api_cost
                    spent_cat += cat_cost
                    run_cost += api_cost
                    rec = {
                        "model": model, "run": run_no, "doc": d, "http_status": status, "attempts": attempts,
                        "latency_sec": round(latency, 3),
                        "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
                        "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                        "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                        "usage_cost_rub": float(api_cost), "catalog_cost_rub": float(round(cat_cost, 6)),
                        "finish_reason": (data.get("choices") or [{}])[0].get("finish_reason") if data.get("choices") else None,
                        "error": None if status == 200 else json.dumps(data.get("error"), ensure_ascii=False)[:300],
                        "response_file": f"{base}.response.txt",
                        "spent_api_after": float(round(spent_api, 6)), "spent_catalog_after": float(round(spent_cat, 6)),
                        "called_at_msk": now_msk(),
                    }
                    v = validate(content, golds[d])
                    v.pop("parsed", None)
                    rec["validation"] = v
                    idx.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    idx.flush()
                    line = (
                        f"{model} run{run_no} {d}: http {status} {latency:.2f}s cost {float(api_cost):.4f} "
                        f"full_pass={v['full_pass']} | spent api {float(spent_api):.4f} cat {float(spent_cat):.4f}"
                    )
                    print(line, flush=True)
                    log.append(line)
                    if max(spent_api, spent_cat) >= stop_rub:
                        stopped = f"budget stop after {model} run{run_no} {d}"
                        log.append(stopped)
                        break
                if model == QWEN and run_no == 1:
                    qwen_runs_done_cost = run_cost
            if stopped:
                break
    finished = now_msk()
    meta = {
        "started_at_msk": started,
        "finished_at_msk": finished,
        "budget_rub": float(budget_rub),
        "stopped": stopped,
        "notes": notes,
        "total_usage_cost_rub": float(round(spent_api, 6)),
        "total_catalog_cost_rub": float(round(spent_cat, 6)),
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (run_dir / "run.log").write_text("\n".join(log) + f"\nfinish {finished} api {float(spent_api):.6f} catalog {float(spent_cat):.6f}\n", encoding="utf-8")
    print(f"RUN DIR: {run_dir}", flush=True)
    print(f"TOTAL api {float(spent_api):.6f} RUB, catalog {float(spent_cat):.6f} RUB; stopped={stopped}; notes={notes}", flush=True)


if __name__ == "__main__":
    run()
