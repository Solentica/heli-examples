#!/usr/bin/env python3
# Powered by Heli
"""Пересчёт метрик из runs/<дата-время>/index.jsonl -> results/<дата>/results.json и SUMMARY.md.

Ответы перепроверяются валидатором заново. Все файлы создаются только локально.
Запуск:
    python3 report.py
    python3 report.py --run-dir runs/20261230-120000
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from validator import validate

ROOT = Path(__file__).resolve().parent
MSK = ZoneInfo("Europe/Moscow")
CRIT = ["valid_json", "schema_ok", "ids_ok", "items_ok", "math_ok", "full_pass"]


def pct(a, b):
    return round(100.0 * a / b, 1) if b else None


def fmt(x, n=2):
    if x is None:
        return "—"
    s = f"{x:,.{n}f}".replace(",", " ")
    return s.replace(".", ",")


def resolve_run_dir(raw: str | None) -> Path:
    if raw:
        p = Path(raw)
        if not p.is_absolute():
            p = (ROOT / p).resolve()
        if not (p / "index.jsonl").is_file():
            raise SystemExit(f"Не найден index.jsonl в папке прогона: {p}")
        return p
    runs_root = ROOT / "runs"
    if not runs_root.is_dir():
        raise SystemExit("Папка runs/ не найдена. Сначала выполните запуск бенчмарка или укажите --run-dir.")
    candidates = sorted(
        (p for p in runs_root.iterdir() if p.is_dir() and (p / "index.jsonl").is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if candidates:
        return candidates[0]
    if (runs_root / "index.jsonl").is_file():
        return runs_root
    raise SystemExit("В runs/ нет ни одного завершённого прогона с index.jsonl.")


def build_report(run_dir: Path, out_dir: Path | None = None) -> Path:
    snap_path = run_dir / "prices_snapshot.json"
    if not snap_path.is_file():
        raise SystemExit(f"Не найден prices_snapshot.json в папке прогона: {run_dir}")
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    meta_path = run_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    recs = [json.loads(l) for l in (run_dir / "index.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    golds = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "expected").glob("*.json")}

    def read_response(rel: str) -> str:
        p = run_dir / rel
        if p.is_file():
            return p.read_text(encoding="utf-8")
        return (ROOT / rel).read_text(encoding="utf-8")

    for r in recs:
        text = read_response(r["response_file"])
        v = validate(text, golds[r["doc"]])
        r["parsed"] = v.pop("parsed", None)
        r["validation"] = v

    models = list(snap["models"].keys())
    summary = []
    for m in models:
        rs = [r for r in recs if r["model"] == m and r["http_status"] == 200]
        attempted = [r for r in recs if r["model"] == m]
        n = len(attempted)
        runs_done = sorted({r["run"] for r in attempted})
        api = sum((Decimal(str(r["usage_cost_rub"])) for r in attempted), Decimal(0))
        cat = sum((Decimal(str(r["catalog_cost_rub"])) for r in attempted), Decimal(0))
        lat = [r["latency_sec"] for r in rs]
        det_same_text = det_same_json = det_pairs = 0
        for d in golds:
            a = [r for r in attempted if r["doc"] == d and r["run"] == 1]
            b = [r for r in attempted if r["doc"] == d and r["run"] == 2]
            if a and b:
                det_pairs += 1
                ta = read_response(a[0]["response_file"]).strip()
                tb = read_response(b[0]["response_file"]).strip()
                det_same_text += ta == tb
                det_same_json += a[0]["parsed"] == b[0]["parsed"] and a[0]["parsed"] is not None
        per_run = defaultdict(lambda: Decimal(0))
        for r in attempted:
            per_run[r["run"]] += Decimal(str(r["usage_cost_rub"]))
        fp_count = sum(1 for r in attempted if r["validation"]["full_pass"])
        row = {
            "model": m,
            "price_input_per_1m": snap["models"][m]["input_per_1m"],
            "price_output_per_1m": snap["models"][m]["output_per_1m"],
            "price_cache_read_per_1m": snap["models"][m]["cache_read_per_1m"],
            "calls": n,
            "runs_done": runs_done,
            **{f"{c}_count": sum(1 for r in attempted if r["validation"][c]) for c in CRIT},
            **{f"{c}_pct": pct(sum(1 for r in attempted if r["validation"][c]), n) for c in CRIT},
            "markdown_wrapped_count": sum(1 for r in attempted if r["validation"]["markdown_wrapped"]),
            "latency_avg_sec": round(statistics.mean(lat), 2) if lat else None,
            "latency_median_sec": round(statistics.median(lat), 2) if lat else None,
            "latency_max_sec": round(max(lat), 2) if lat else None,
            "prompt_tokens_total": sum(r["prompt_tokens"] or 0 for r in attempted),
            "completion_tokens_total": sum(r["completion_tokens"] or 0 for r in attempted),
            "reasoning_tokens_total": sum(r["reasoning_tokens"] or 0 for r in attempted),
            "usage_cost_rub_total": float(round(api, 6)),
            "catalog_cost_rub_total": float(round(cat, 6)),
            "usage_cost_rub_by_run": {str(k): float(round(v, 6)) for k, v in sorted(per_run.items())},
            "catalog_cost_rub_by_run": {
                str(k): float(round(sum((Decimal(str(r["catalog_cost_rub"])) for r in attempted if r["run"] == k), Decimal(0)), 6))
                for k in runs_done
            },
            "usage_to_catalog_ratio": float(round(api / cat, 2)) if cat else None,
            "subtotal_mismatch_calls": [
                f"{r['doc']} run{r['run']}" for r in attempted if not r["validation"].get("subtotal_matches_gold", True)
            ],
            "usage_cost_rub_per_1000_docs": float(round(api / n * 1000, 2)) if n else None,
            "catalog_cost_rub_per_1000_docs": float(round(cat / n * 1000, 2)) if n else None,
            "usage_cost_rub_per_full_pass_doc": float(round(api / fp_count, 4)) if fp_count else None,
            "determinism_pairs": det_pairs,
            "determinism_identical_text": det_same_text,
            "determinism_identical_json": det_same_json,
            "per_doc": {},
        }
        for d in sorted(golds):
            ds = [r for r in attempted if r["doc"] == d]
            row["per_doc"][d] = {
                "full_pass": [r["validation"]["full_pass"] for r in ds],
                "problems": sorted({p for r in ds for p in r["validation"]["problems"]}),
            }
        summary.append(row)

    total_api = sum((Decimal(str(r["usage_cost_rub"])) for r in recs), Decimal(0))
    total_cat = sum((Decimal(str(r["catalog_cost_rub"])) for r in recs), Decimal(0))
    results = {
        "title": "Извлечение строгого JSON из синтетических российских документов",
        "endpoint": "https://getheli.ru/v1/chat/completions",
        "temperature": 0.0,
        "max_tokens": 8000,
        "response_format": None,
        "catalog_snapshot": {k: snap[k] for k in ("snapshot_at_msk", "catalog_models_total", "catalog_free_models")},
        "prices": snap["models"],
        "meta": meta,
        "total_usage_cost_rub": float(round(total_api, 6)),
        "total_catalog_cost_rub": float(round(total_cat, 6)),
        "criteria": {
            "valid_json": "json.loads без ошибки (markdown-обёртка допускается, но отмечается)",
            "schema_ok": "все поля и типы схемы, doc_type из enum, currency == RUB",
            "ids_ok": "doc_date, seller_inn, buyer_inn (+ seller_kpp, если есть в эталоне) совпадают с эталоном",
            "items_ok": "число позиций, line_total (±0,01 ₽) и qty каждой позиции по порядку",
            "math_ok": "Σ line_total = total_with_vat (±0,01 ₽), total_with_vat и vat_total = эталон",
            "full_pass": "все пять критериев",
        },
        "summary": summary,
        "records": [{k: v for k, v in r.items() if k != "parsed"} for r in recs],
    }

    if out_dir is None:
        date_str = datetime.now(MSK).strftime("%Y-%m-%d")
        out_dir = ROOT / "results" / date_str
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_summary(results, recs, golds, out_dir)
    return out_dir


def write_summary(results: dict, recs: list[dict], golds: dict, out_dir: Path) -> None:
    snap_c = results["catalog_snapshot"]
    L = []
    L.append("# Отчёт по прогону ru-invoice-json")
    L.append("")
    L.append(
        f"Прогон: {results['meta'].get('started_at_msk', '—')} — {results['meta'].get('finished_at_msk', '—')}. "
        f"Каталог `https://getheli.ru/v1/models` снят {snap_c['snapshot_at_msk']}: "
        f"{snap_c['catalog_models_total']} моделей, из них {snap_c['catalog_free_models']} `:free`."
    )
    L.append("")
    L.append(
        "Параметры: `temperature=0.0`, `max_tokens=8000`, без `response_format`, один системный промпт (`prompt.txt`)."
    )
    L.append("")
    for n in results["meta"].get("notes", []):
        L.append(f"> {n}")
    if results["meta"].get("stopped"):
        L.append(f"> Остановка: {results['meta']['stopped']}")
    L.append("")
    L.append("## Цены каталога, ₽ за 1 млн токенов")
    L.append("")
    L.append("| Модель | Вход | Выход | Cache read |")
    L.append("|---|---:|---:|---:|")
    for s in results["summary"]:
        L.append(f"| `{s['model']}` | {fmt(s['price_input_per_1m'])} | {fmt(s['price_output_per_1m'])} | {fmt(s['price_cache_read_per_1m'])} |")
    L.append("")
    L.append("## Сводная таблица")
    L.append("")
    L.append("| Модель | Вызовов | full_pass | valid_json | schema_ok | ids_ok | items_ok | math_ok | Ср. время, с | Списано usage.cost_rub, ₽ | По каталогу, ₽ | 1 000 док., ₽ (usage) | 1 000 док., ₽ (каталог) |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for s in results["summary"]:
        n = s["calls"]
        L.append(
            f"| `{s['model']}` | {n} | {fmt(s['full_pass_pct'], 1)}% ({s['full_pass_count']}/{n}) | "
            f"{fmt(s['valid_json_pct'], 1)}% | {fmt(s['schema_ok_pct'], 1)}% | {fmt(s['ids_ok_pct'], 1)}% | "
            f"{fmt(s['items_ok_pct'], 1)}% | {fmt(s['math_ok_pct'], 1)}% | {fmt(s['latency_avg_sec'])} | "
            f"{fmt(s['usage_cost_rub_total'], 4)} | {fmt(s['catalog_cost_rub_total'], 4)} | "
            f"{fmt(s['usage_cost_rub_per_1000_docs'])} | {fmt(s['catalog_cost_rub_per_1000_docs'])} |"
        )
    L.append("")
    L.append(
        f"**Итого списано за прогон: {fmt(results['total_usage_cost_rub'], 4)} ₽** "
        f"(по формуле каталога {fmt(results['total_catalog_cost_rub'], 4)} ₽)."
    )
    L.append("")
    L.append("### Списано по прогонам и отношение usage / каталог")
    L.append("")
    L.append("| Модель | usage run1, ₽ | каталог run1, ₽ | usage run2, ₽ | каталог run2, ₽ | usage / каталог |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for s in results["summary"]:
        u, c = s["usage_cost_rub_by_run"], s["catalog_cost_rub_by_run"]
        L.append(f"| `{s['model']}` | {fmt(u.get('1'), 4)} | {fmt(c.get('1'), 4)} | {fmt(u.get('2'), 4)} | {fmt(c.get('2'), 4)} | {fmt(s['usage_to_catalog_ratio'])} |")
    L.append("")
    L.append("## Результаты по документам")
    L.append("")
    header = "| Документ | " + " | ".join(f"`{s['model']}`" for s in results["summary"]) + " |"
    L.append(header)
    L.append("|---|" + "---|" * len(results["summary"]))
    for d in sorted(golds):
        cells = []
        for s in results["summary"]:
            fp = s["per_doc"][d]["full_pass"]
            cells.append(" ".join("OK" if x else "FAIL" for x in fp) if fp else "—")
        L.append(f"| {d} | " + " | ".join(cells) + " |")
    L.append("")
    L.append("## Разбор ошибок")
    L.append("")
    for s in results["summary"]:
        L.append(f"### `{s['model']}`")
        L.append("")
        any_p = False
        for d in sorted(golds):
            probs = [p for p in s["per_doc"][d]["problems"] if not p.startswith("info:")]
            fp = s["per_doc"][d]["full_pass"]
            if fp and all(fp) and not probs:
                continue
            any_p = True
            L.append(f"- **{d}** ({' '.join('OK' if x else 'FAIL' for x in fp)}): " + ("; ".join(probs) if probs else "—"))
        if not any_p:
            L.append("- Ошибок нет: все прогоны full_pass.")
        L.append("")
    L.append("Powered by Heli")
    (out_dir / "SUMMARY.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Сборка локального отчёта по папке прогона ru-invoice-json")
    parser.add_argument("--run-dir", help="Путь к папке прогона (например, runs/20261230-120000)")
    args = parser.parse_args()
    run_dir = resolve_run_dir(args.run_dir)
    out_dir = build_report(run_dir)
    print(f"Отчёт сохранён в: {out_dir}")


if __name__ == "__main__":
    main()
