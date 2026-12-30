#!/usr/bin/env python3
# Powered by Heli
"""Воспроизводимый бенчмарк: починка бага сверки заявок сайта и CRM.

Запуск:
    python3 run_benchmark.py --dry-run
    HELI_API_KEY=sk-heli-... python3 run_benchmark.py --budget-rub 10

Ключ читается только из переменной окружения HELI_API_KEY и никогда
не печатается и не сохраняется в результаты.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE_URL = "https://getheli.ru/v1"
DEFAULT_MODELS = [
    "qwen/qwen3-coder-next",
    "deepseek/deepseek-v4-flash",
    "deepseek/deepseek-v4.1-flash-1214",
]
DEFAULT_RUNS = 3
MAX_ATTEMPTS = 3
TEMPERATURE = 0.2
MAX_TOKENS = 32000
DEFAULT_BUDGET_RUB = Decimal("10")
MSK = timezone(timedelta(hours=3))
FENCE = chr(96) * 3
PYTEST = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]


def now_msk() -> str:
    return datetime.now(MSK).strftime("%Y-%m-%d %H:%M:%S МСК")


def load_key() -> str:
    key = os.environ.get("HELI_API_KEY", "").strip()
    if not key:
        print("Задайте HELI_API_KEY", file=sys.stderr)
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


def http_json(url: str, key: str, payload: dict | None = None, timeout: int = 600):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def snapshot_prices(key: str, models: list[str], results_dir: Path) -> dict:
    catalog = http_json(BASE_URL + "/models", key, timeout=60)
    by_id = {m["id"]: m for m in catalog["data"]}
    snap = {
        "source": BASE_URL + "/models",
        "snapshot_at_msk": now_msk(),
        "catalog_models_total": len(catalog["data"]),
        "catalog_free_models": sum(1 for m in catalog["data"] if m["id"].endswith(":free")),
        "models": {},
    }
    for mid in models:
        if mid not in by_id:
            raise SystemExit(f"Модель {mid} отсутствует в каталоге")
        p = by_id[mid].get("pricing", {})
        snap["models"][mid] = {
            "currency": p.get("currency"),
            "input_per_1m": p.get("input_per_1m"),
            "output_per_1m": p.get("output_per_1m"),
            "cache_read_per_1m": p.get("cache_read_per_1m"),
            "context_length": by_id[mid].get("context_length"),
        }
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "prices_snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    return snap


def attempt_cost(model: str, usage: dict, snap: dict) -> Decimal:
    p = snap["models"][model]
    pin = Decimal(str(p["input_per_1m"] or 0))
    pout = Decimal(str(p["output_per_1m"] or 0))
    pcache = Decimal(str(p["cache_read_per_1m"])) if p.get("cache_read_per_1m") is not None else pin
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    details = usage.get("prompt_tokens_details") or {}
    cached = int(details.get("cached_tokens") or usage.get("cached_tokens") or 0)
    cached = min(cached, prompt)
    return (Decimal(prompt - cached) * pin + Decimal(cached) * pcache + Decimal(completion) * pout) / Decimal(1_000_000)


def worst_case_cost(model: str, messages: list, snap: dict) -> Decimal:
    p = snap["models"][model]
    chars = sum(len(m["content"]) for m in messages)
    est_prompt = Decimal(chars) / Decimal(2)  # грубая верхняя оценка числа токенов
    return (est_prompt * Decimal(str(p["input_per_1m"])) + Decimal(MAX_TOKENS) * Decimal(str(p["output_per_1m"]))) / Decimal(1_000_000)


def run_pytest(code, test_file: str, source_path=None) -> dict:
    """Запускает один файл тестов в изолированной временной папке."""
    with tempfile.TemporaryDirectory(prefix="heli-bench-") as tmp:
        t = Path(tmp)
        (t / "tests").mkdir()
        if code is not None:
            (t / "reconciler.py").write_text(code, encoding="utf-8")
        else:
            shutil.copy(source_path, t / "reconciler.py")
        shutil.copy(ROOT / "tests" / test_file, t / "tests" / test_file)
        try:
            proc = subprocess.run(PYTEST + [f"tests/{test_file}"], cwd=t, capture_output=True, text=True, timeout=120)
            out = proc.stdout + proc.stderr
        except subprocess.TimeoutExpired:
            return {"passed": 0, "total": None, "ok": False, "output": "TIMEOUT: тесты выполнялись дольше 120 с"}

    def num(pattern):
        m = re.search(pattern, out)
        return int(m.group(1)) if m else 0

    passed = num(r"(\d+) passed")
    failed = num(r"(\d+) failed")
    errors = num(r"(\d+) errors?")
    total = passed + failed + errors
    if total == 0:
        total = num(r"collected (\d+) items")
    return {"passed": passed, "total": total, "ok": total > 0 and passed == total, "output": out}


def extract_code(text: str):
    if not text:
        return None
    pattern = FENCE + r"[ \t]*(?:python|py|python3)?[ \t]*\r?\n(.*?)(?:" + FENCE + r"|\Z)"
    blocks = [b for b in re.findall(pattern, text, flags=re.DOTALL | re.IGNORECASE) if b.strip()]
    if blocks:
        with_def = [b for b in blocks if "def reconcile" in b]
        return (with_def[-1] if with_def else max(blocks, key=len)).strip() + "\n"
    if "def reconcile" in text:
        return text.strip() + "\n"
    return None


TASK = """Ты — senior Python-разработчик. Нужно починить продакшн-модуль reconciler.py, который сверяет заявки с сайта со сделками в CRM. В проде отчёты расходятся с реальностью.

Формат данных.
Заявка сайта (dict): lead_id (str), phone (str | None), email (str | None), created_at (ISO 8601, время в UTC: суффикс 'Z' или явное смещение, например '+00:00', '+03:00'; если пояса нет — считать UTC), amount (сумма).
Сделка CRM (dict): deal_id (str), phone, email, created_at (локальное время Europe/Moscow, UTC+3, обычно без пояса, например '2026-03-10 12:05:00'; если пояс указан явно — учитывать его), status (str: 'open', 'won', 'cancelled', 'closed', 'lost'; отсутствует — считать 'open').
Суммы могут приходить как int, float или строка с запятой как десятичным разделителем, пробелами/неразрывными пробелами как разделителями тысяч, например "12 500,50", "12500.50", "12.500,50".

Функция: reconcile(site_leads, crm_deals, previous_matches=None) -> dict

Требования:
1. Контакт клиента. Российский телефон нормализуется к виду 7XXXXXXXXXX: '+7 (999) 123-45-67', '8-999-1234567', '9991234567', пробелы, скобки, дефисы; добавочный номер ('доб. 123', 'ext. 5', '#12') отбрасывается. Если телефона нет (None, пустая строка) или он невалиден — ключ контакта строится по email: email.strip().lower(), ключ 'email:<email>'. Если есть валидный телефон — ключ 'tel:<номер>'. Если нет ни телефона, ни email — заявка не может быть сопоставлена.
2. Время. Все сравнения делаются в абсолютном времени с учётом часовых поясов. Сделка сопоставляется с заявкой, если контакт совпадает и разница времени не больше 24 часов (включительно). Дневной отчёт группируется строго по календарной дате заявки сайта по Москве (Europe/Moscow).
3. Сопоставление. Каждая сделка используется не более одного раза, каждая заявка сопоставляется не более чем с одной сделкой. Заявки обрабатываются в хронологическом порядке (при равенстве времени — по lead_id). Для заявки выбирается свободная сделка того же контакта в окне ±24 часа с минимальной разницей по времени; при равной разнице — сделка с лексикографически меньшим deal_id.
4. Дубликаты и переоткрытия. Если один и тот же контакт оставил несколько заявок в пределах 24 часов, более поздние считаются дублями и не участвуют в сверке — КРОМЕ случая, когда между предыдущей оставленной заявкой и повторной есть отменённая/закрытая сделка этого контакта (status 'cancelled', 'closed', 'lost'; время сделки строго позже предыдущей заявки и не позже повторной): тогда повторная заявка — это новое обращение (новая сверка), а не дубль. Отменённая/закрытая сделка не может быть сопоставлена с повторной заявкой, если раньше этой повторной заявки есть другая заявка того же контакта в пределах ±24 часов от сделки (она принадлежит более раннему обращению). Дубли определяются по нормализованному контакту, а не по lead_id.
5. Идемпотентность. Повторный запуск сверки или повторный импорт не должен дублировать строки и завышать суммы. Одинаковые lead_id во входном списке заявок (и одинаковые deal_id во входном списке сделок) — это одна и та же запись, берётся первое вхождение; это не дубль в смысле пункта 4. previous_matches — список ранее полученных совпадений (элементы в том же формате, что и элементы matches). Ранее сверенная пара сохраняется в результате, если её нельзя пересчитать по текущему входу (частичный батч: заявки или сделки нет в текущем входе); если и заявка, и сделка присутствуют в текущем входе — используется результат пересчёта. Одна и та же заявка (lead_id) и одна и та же сделка (deal_id) не могут встречаться в matches дважды.
6. Деньги. Все расчёты сумм — только через decimal.Decimal (никакого накопления ошибок float). Каждая сумма округляется до 2 знаков по правилу ROUND_HALF_UP. Сумма совпадения — сумма заявки сайта. В результате все денежные значения — строки с двумя знаками после точки, например "12500.50".

Результат (dict):
- matches: список dict {lead_id, deal_id, contact_key, amount, msk_date}, отсортированный по (msk_date, lead_id, deal_id); msk_date — дата заявки сайта по Москве 'YYYY-MM-DD'.
- unmatched_lead_ids: отсортированный список lead_id заявок, которые не дубли и не сопоставлены (включая заявки без контакта).
- duplicate_lead_ids: отсортированный список lead_id заявок, отброшенных как дубли по пункту 4.
- daily: dict {msk_date: {count, amount}}, по возрастанию даты, только по совпадениям.
- total_amount: сумма всех совпадений.
- matched_count: число совпадений.
Идентификаторы в результате — строки. Функция не должна изменять входные данные.

Разрешена только стандартная библиотека Python 3.10+. Верни полный исправленный файл reconciler.py целиком в одном блоке кода FENCE_PY, без сокращений."""


def build_first_messages(buggy: str, public_tests: str, public_output: str) -> list:
    task = TASK.replace("FENCE_PY", FENCE + "python")
    user = (
        task
        + "\n\n=== Исходный reconciler.py ===\n" + FENCE + "python\n" + buggy + "\n" + FENCE
        + "\n\n=== Открытые тесты tests/test_public.py ===\n" + FENCE + "python\n" + public_tests + "\n" + FENCE
        + "\n\n=== Результат pytest tests/test_public.py на исходном файле ===\n" + FENCE + "\n" + public_output[-6000:] + "\n" + FENCE
    )
    return [{"role": "user", "content": user}]


def call_model(key: str, model: str, messages: list):
    payload = {"model": model, "messages": messages, "temperature": TEMPERATURE, "max_tokens": MAX_TOKENS}
    last_err = None
    for i in range(3):
        t0 = time.monotonic()
        try:
            resp = http_json(BASE_URL + "/chat/completions", key, payload)
            return resp, time.monotonic() - t0
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:500]
            last_err = f"HTTP {e.code}: {body}"
            if e.code in (400, 401, 402, 403, 404):
                break
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
        time.sleep(5 * (i + 1))
    raise RuntimeError(last_err)


def message_text(resp: dict) -> str:
    try:
        msg = resp["choices"][0]["message"]
    except Exception:
        return ""
    content = msg.get("content")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    return content or ""


def run_baseline() -> tuple[dict, dict, dict, dict, dict]:
    base_pub = run_pytest(None, "test_public.py", ROOT / "reconciler.py")
    base_hid = run_pytest(None, "test_hidden.py", ROOT / "reconciler.py")
    ref_pub = run_pytest(None, "test_public.py", ROOT / "reference_solution.py")
    ref_hid = run_pytest(None, "test_hidden.py", ROOT / "reference_solution.py")
    baseline = {
        "buggy": {"public": f"{base_pub['passed']}/{base_pub['total']}", "hidden": f"{base_hid['passed']}/{base_hid['total']}"},
        "reference": {"public": f"{ref_pub['passed']}/{ref_pub['total']}", "hidden": f"{ref_hid['passed']}/{ref_hid['total']}"},
    }
    return base_pub, base_hid, ref_pub, ref_hid, baseline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Бенчмарк починки сверки заявок сайта и CRM (Heli API)")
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
    parser.add_argument("--dry-run", action="store_true", help="Офлайн-проверка тестов без ключа и без сетевых запросов")
    return parser


def main():
    args = build_parser().parse_args()
    models = parse_models(args.models)
    runs = args.runs
    budget_stop_rub = args.budget_rub
    if runs < 1:
        raise SystemExit("--runs должен быть >= 1")

    if args.dry_run:
        base_pub, base_hid, ref_pub, ref_hid, baseline = run_baseline()
        print("DRY RUN (без ключа и без сети)")
        print(f"Исходный reconciler.py: public {baseline['buggy']['public']}, hidden {baseline['buggy']['hidden']}")
        print(f"Эталон reference_solution.py: public {baseline['reference']['public']}, hidden {baseline['reference']['hidden']}")
        print(f"План: {len(models)} моделей ({', '.join(models)}) × {runs} прогона, до {MAX_ATTEMPTS} попыток, лимит {budget_stop_rub} ₽")
        ok = (
            baseline["buggy"]["public"] == "0/5"
            and baseline["buggy"]["hidden"] == "4/16"
            and baseline["reference"]["public"] == "5/5"
            and baseline["reference"]["hidden"] == "16/16"
            and ref_pub["ok"]
            and ref_hid["ok"]
        )
        if not ok:
            print("ОШИБКА: базовая линия не совпала с ожидаемой (0/5, 4/16 и 5/5, 16/16)", file=sys.stderr)
            sys.exit(1)
        print("ALL OK")
        return

    key = load_key()
    started_dt = datetime.now(MSK)
    run_stamp = started_dt.strftime("%Y%m%d-%H%M%S")
    date_str = started_dt.strftime("%Y-%m-%d")
    out_dir = ROOT / "runs" / run_stamp
    results_dir = ROOT / "results" / date_str
    out_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    snap = snapshot_prices(key, models, results_dir)
    print("Цены сохранены:", snap["snapshot_at_msk"], flush=True)
    for mid, p in snap["models"].items():
        print(f"  {mid}: вход {p['input_per_1m']} ₽/1M, выход {p['output_per_1m']} ₽/1M, кэш {p['cache_read_per_1m']}", flush=True)

    buggy = (ROOT / "reconciler.py").read_text(encoding="utf-8")
    public_tests = (ROOT / "tests" / "test_public.py").read_text(encoding="utf-8")
    base_pub, base_hid, ref_pub, ref_hid, baseline = run_baseline()
    print("Базовая линия:", baseline, flush=True)
    if not (ref_pub["ok"] and ref_hid["ok"]):
        raise SystemExit("Эталон не проходит тесты — остановка")

    first_msgs = build_first_messages(buggy, public_tests, base_pub["output"])
    est = Decimal(0)
    for mid in models:
        est += runs * MAX_ATTEMPTS * worst_case_cost(mid, first_msgs, snap) * 2
    print(f"Оценка верхней границы стоимости всего прогона: {est:.2f} ₽ (лимит: {budget_stop_rub} ₽)", flush=True)

    results = {
        "started_at_msk": now_msk(),
        "baseline": baseline,
        "prices": snap,
        "temperature": TEMPERATURE,
        "budget_rub": float(budget_stop_rub),
        "estimated_worst_case_rub": float(round(est, 4)),
        "attempts": [],
        "runs": [],
    }
    spent = Decimal(0)
    stopped = False

    for model in models:
        for run_idx in range(1, runs + 1):
            if stopped:
                break
            messages = list(first_msgs)
            run_rec = {"model": model, "run": run_idx, "attempts": [], "final": None}
            for attempt in range(1, MAX_ATTEMPTS + 1):
                projected = spent + worst_case_cost(model, messages, snap)
                if spent >= budget_stop_rub or projected > budget_stop_rub:
                    print(f"СТОП по бюджету: потрачено {spent:.4f} ₽, прогноз следующей попытки до {projected:.4f} ₽ (лимит {budget_stop_rub} ₽)", flush=True)
                    stopped = True
                    break
                rec = {"model": model, "run": run_idx, "attempt": attempt}
                try:
                    resp, latency = call_model(key, model, messages)
                except Exception as e:
                    rec.update({"error": str(e)[:500]})
                    run_rec["attempts"].append(rec)
                    results["attempts"].append(rec)
                    print(f"{model} run{run_idx} att{attempt}: ОШИБКА {str(e)[:200]}", flush=True)
                    break
                usage = resp.get("usage") or {}
                cost = attempt_cost(model, usage, snap)
                spent += cost
                text = message_text(resp)
                details = usage.get("prompt_tokens_details") or {}
                code = extract_code(text)
                tag = f"{model.replace('/', '__')}__run{run_idx}__att{attempt}"
                (out_dir / f"{tag}.response.txt").write_text(text, encoding="utf-8")
                if code:
                    (out_dir / f"{tag}.reconciler.py").write_text(code, encoding="utf-8")
                    pub = run_pytest(code, "test_public.py")
                    hid = run_pytest(code, "test_hidden.py")
                else:
                    pub = {"passed": 0, "total": base_pub["total"], "ok": False, "output": "Код не извлечён из ответа"}
                    hid = {"passed": 0, "total": base_hid["total"], "ok": False, "output": "Код не извлечён из ответа"}
                rec.update({
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                    "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                    "cached_tokens": details.get("cached_tokens", usage.get("cached_tokens")),
                    "latency_sec": round(latency, 2),
                    "cost_rub": float(round(cost, 6)),
                    "finish_reason": (resp.get("choices") or [{}])[0].get("finish_reason"),
                    "code_extracted": bool(code),
                    "public_passed": pub["passed"], "public_total": pub["total"],
                    "hidden_passed": hid["passed"], "hidden_total": hid["total"],
                    "public_output": pub["output"][-8000:],
                    "hidden_failed_tests": sorted(set(re.findall(r"FAILED tests/test_hidden.py::(\S+)", hid["output"]) + re.findall(r"ERROR tests/test_hidden.py::(\S+)", hid["output"]))),
                    "hidden_output": hid["output"][-12000:],
                    "response_chars": len(text),
                    "usage_raw": usage,
                })
                run_rec["attempts"].append(rec)
                results["attempts"].append(rec)
                print(f"{model} run{run_idx} att{attempt}: public {pub['passed']}/{pub['total']} hidden {hid['passed']}/{hid['total']} "
                      f"{latency:.1f}s {cost:.4f} ₽ (всего {spent:.4f} ₽) finish={rec['finish_reason']}", flush=True)
                run_rec["final"] = rec
                if pub["ok"] or attempt == MAX_ATTEMPTS:
                    break
                messages = messages + [
                    {"role": "assistant", "content": text if text.strip() else "(пустой ответ)"},
                    {"role": "user", "content": (
                        "Твой вариант reconciler.py не прошёл открытые тесты tests/test_public.py. "
                        "Результат pytest:\n" + FENCE + "\n" + pub["output"][-6000:] + "\n" + FENCE + "\n"
                        "Исправь ошибки и верни полный файл reconciler.py целиком в одном блоке " + FENCE + "python."
                    )},
                ]
            results["runs"].append(run_rec)
            (results_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    results["finished_at_msk"] = now_msk()
    results["total_spent_rub"] = float(round(spent, 6))
    results["stopped_by_budget"] = stopped
    (results_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    write_summary(results, snap, models, results_dir)
    print(f"Готово. Потрачено всего: {spent:.4f} ₽. Результаты: {results_dir}", flush=True)


def write_summary(results: dict, snap: dict, models: list[str], results_dir: Path):
    lines = ["# Сводка бенчмарка: починка сверки заявок сайта и CRM", ""]
    lines.append(f"Запуск: {results['started_at_msk']} — {results.get('finished_at_msk', '')}. Цены сняты: {snap['snapshot_at_msk']} из {snap['source']}. temperature={TEMPERATURE}.")
    b = results["baseline"]
    lines.append(f"Исходный reconciler.py: public {b['buggy']['public']}, hidden {b['buggy']['hidden']}. Эталон: public {b['reference']['public']}, hidden {b['reference']['hidden']}.")
    lines.append("")
    lines.append("| Модель | Вход ₽/1M | Выход ₽/1M | Кэш ₽/1M | pass@1 public | Итог public (финал) | Итог hidden (финал) | Ср. попыток | Ср. время попытки, с | Ср. стоимость прогона, ₽ | Сумма за прогоны, ₽ |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for model in models:
        runs = [r for r in results["runs"] if r["model"] == model and r["attempts"]]
        if not runs:
            continue
        p = snap["models"][model]
        atts = [a for r in runs for a in r["attempts"] if "cost_rub" in a]
        first = [r["attempts"][0] for r in runs if "public_passed" in r["attempts"][0]]
        pass1 = sum(1 for a in first if a["public_total"] and a["public_passed"] == a["public_total"])
        finals = [r["final"] for r in runs if r["final"] and "public_passed" in r["final"]]
        pub_ok = sum(1 for f in finals if f["public_passed"] == f["public_total"])
        hid_str = ", ".join(f"{f['hidden_passed']}/{f['hidden_total']}" for f in finals)
        hid_avg = statistics.mean([f["hidden_passed"] / f["hidden_total"] for f in finals]) * 100 if finals else 0
        avg_att = statistics.mean([len([a for a in r["attempts"] if "cost_rub" in a]) for r in runs])
        avg_lat = statistics.mean([a["latency_sec"] for a in atts]) if atts else 0
        total_cost = sum(a["cost_rub"] for a in atts)
        lines.append(
            f"| {model} | {p['input_per_1m']} | {p['output_per_1m']} | {p['cache_read_per_1m']} | {pass1}/{len(first)} | {pub_ok}/{len(finals)} | "
            f"{hid_str} (ср. {hid_avg:.0f}%) | {avg_att:.2f} | {avg_lat:.1f} | {total_cost / len(runs):.4f} | {total_cost:.4f} |"
        )
    lines.append("")
    lines.append(f"**Общие траты за эксперимент: {results['total_spent_rub']:.4f} ₽.** Остановка по бюджету: {'да' if results.get('stopped_by_budget') else 'нет'}.")
    lines.append("")
    lines.append("## Все попытки")
    lines.append("")
    lines.append("| Модель | Прогон | Попытка | prompt | completion | reasoning | cached | Время, с | Стоимость, ₽ | public | hidden | finish |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for a in results["attempts"]:
        if "cost_rub" not in a:
            lines.append(f"| {a['model']} | {a['run']} | {a['attempt']} | ошибка: {a.get('error', '')[:80]} | | | | | | | | |")
            continue
        lines.append(f"| {a['model']} | {a['run']} | {a['attempt']} | {a['prompt_tokens']} | {a['completion_tokens']} | {a['reasoning_tokens']} | {a['cached_tokens']} | {a['latency_sec']} | {a['cost_rub']:.4f} | {a['public_passed']}/{a['public_total']} | {a['hidden_passed']}/{a['hidden_total']} | {a['finish_reason']} |")
    lines.append("")
    lines.append("## Провалы на скрытых тестах (финальная версия каждого прогона)")
    lines.append("")
    for model in models:
        lines.append(f"### {model}")
        for r in results["runs"]:
            if r["model"] != model or not r["final"] or "hidden_failed_tests" not in r["final"]:
                continue
            f = r["final"]
            lines.append(f"- run_{r['run']} (public {f['public_passed']}/{f['public_total']}, hidden {f['hidden_passed']}/{f['hidden_total']}): " + (", ".join(f["hidden_failed_tests"]) or "нет провалов"))
        lines.append("")
    (results_dir / "SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
