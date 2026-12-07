#!/usr/bin/env python3
"""Квалификация входящих писем и черновик ответа через API Heli.

Читает локальный CSV с текстами писем и записывает локальный CSV с полями:
intent, urgency, lead_quality, next_step, summary, draft_reply, model, warning.
Для каждой строки выполняет два последовательных запроса:
1) квалификация в JSON;
2) черновик ответа по исходному письму и JSON первого шага.

Heli почтовый ящик не читает и не подключает, автоотправки нет.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "https://getheli.ru/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4-flash"
REQUIRED_INPUT_COLUMNS = ("email_id", "from_email", "subject", "body")
OUTPUT_EXTRA_COLUMNS = (
    "intent",
    "urgency",
    "lead_quality",
    "next_step",
    "summary",
    "draft_reply",
    "model",
    "warning",
)
STEP1_KEYS = ("intent", "urgency", "lead_quality", "next_step", "summary")
ALLOWED_LEVELS = {"высокий", "средний", "низкий"}

SYSTEM_PROMPT_STEP1 = (
    "Ты помощник отдела продаж. Разбери входящее письмо и верни строго JSON-объект "
    "без markdown и без пояснений вокруг со следующими ключами:\n"
    '- "intent": короткая категория / намерение клиента по-русски;\n'
    '- "urgency": одно из "высокий", "средний", "низкий";\n'
    '- "lead_quality": одно из "высокий", "средний", "низкий";\n'
    '- "next_step": рекомендуемый следующий шаг менеджера без выдуманных цен, сроков и гарантий;\n'
    '- "summary": краткая выжимка письма в 1-2 предложениях.'
)

SYSTEM_PROMPT_STEP2 = (
    "Ты помощник менеджера. Напиши короткий вежливый черновик ответа на входящее письмо "
    "по-русски (3-5 предложений), опираясь на текст письма и результат квалификации. "
    "Запрещено выдумывать цены, точные сроки, скидки, гарантии и условия, которых не было "
    "в письме клиента. Если данных не хватает, предложи уточнить детали на коротком созвоне. "
    "Верни только текст письма без пояснений и заголовков."
)


class FatalApiError(Exception):
    """Фатальная ошибка API (401, 402, 429) — прерываем прогон, сохранив готовые строки."""


def load_dotenv(env_path: Path) -> None:
    """Подхватывает переменные из .env рядом со скриптом, не затирая окружение."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def resolve_api_key() -> str:
    key = os.environ.get("HELI_API_KEY", "").strip()
    if not key or "ВАШ_КЛЮЧ" in key or key == "sk-heli-...":
        print(
            "Ошибка: не задан HELI_API_KEY (или в нём остался плейсхолдер из .env.example).\n"
            "Скопируйте .env.example в .env и впишите ключ sk-heli-... из кабинета getheli.ru.\n"
            "Подробнее: см. README.md в папке шаблона.",
            file=sys.stderr,
        )
        sys.exit(1)
    return key


def resolve_base_url() -> str:
    raw = os.environ.get("HELI_BASE_URL", "").strip() or DEFAULT_BASE_URL
    return raw.rstrip("/")


def resolve_model(cli_model: str | None) -> str:
    if cli_model and cli_model.strip():
        return cli_model.strip()
    return os.environ.get("HELI_MODEL", "").strip() or DEFAULT_MODEL


def build_chat_url(base_url: str) -> str:
    if base_url.endswith("/chat/completions"):
        return base_url
    return f"{base_url}/chat/completions"


def call_heli_chat(
    *,
    url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    json_mode: bool = False,
    timeout: int = 60,
) -> tuple[str | None, str | None]:
    """Вызывает POST /v1/chat/completions.

    Возвращает (content, warning). При 401/402/429 бросает FatalApiError.
    Ключ в сообщениях об ошибках не печатается.
    """
    try:
        import requests
    except ImportError:
        raise FatalApiError(
            "Ошибка: не установлен пакет requests. Выполните: pip install -r requirements.txt"
        ) from None

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    except requests.RequestException:
        return None, "Нет соединения с API Heli: проверьте интернет и попробуйте снова."

    if resp.status_code == 401:
        raise FatalApiError(
            "Ошибка 401: неверный или отозванный ключ. Проверьте HELI_API_KEY во вкладке «Ключи» кабинета getheli.ru."
        )
    if resp.status_code == 402:
        raise FatalApiError(
            "Ошибка 402: баланс Heli равен нулю — пополните его в кабинете getheli.ru "
            "(картой или СБП от 10 ₽ или тест-счёт по ИНН от 1 ₽)."
        )
    if resp.status_code == 429:
        raise FatalApiError(
            "Ошибка 429: слишком много неуспешных попыток авторизации с одного IP. Подождите и запустите снова."
        )
    if resp.status_code >= 400:
        return None, f"HTTP {resp.status_code} от API Heli"

    try:
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        return None, "Неожиданный формат ответа API"

    if not isinstance(content, str) or not content.strip():
        return None, "Пустой ответ модели"

    return content.strip(), None


def parse_step1_json(raw_text: str) -> tuple[dict[str, str] | None, list[str]]:
    """Проверяет JSON шага 1. При невалидном JSON или markdown-ограждении возвращает (None, [warning])."""
    text = raw_text.strip()
    if text.startswith("```"):
        return None, ["Шаг 1: модель вернула markdown-ограждение вместо чистого JSON; шаг 2 пропущен."]

    try:
        obj = json.loads(text)
    except ValueError:
        return None, ["Шаг 1: невалидный JSON от модели; шаг 2 пропущен."]

    if not isinstance(obj, dict):
        return None, ["Шаг 1: ответ не является JSON-объектом; шаг 2 пропущен."]

    missing = [k for k in STEP1_KEYS if k not in obj or obj[k] is None or not str(obj[k]).strip()]
    if missing:
        return None, [f"Шаг 1: в JSON отсутствуют обязательные поля ({', '.join(missing)}); шаг 2 пропущен."]

    parsed: dict[str, str] = {k: str(obj[k]).strip() for k in STEP1_KEYS}
    warnings: list[str] = []
    if parsed["urgency"].lower() not in ALLOWED_LEVELS:
        warnings.append(f"urgency вне списка (высокий/средний/низкий): {parsed['urgency']}")
    if parsed["lead_quality"].lower() not in ALLOWED_LEVELS:
        warnings.append(f"lead_quality вне списка (высокий/средний/низкий): {parsed['lead_quality']}")

    return parsed, warnings


def load_dry_run_fixture(fixture_path: Path) -> dict[str, Any]:
    if not fixture_path.is_file():
        return {}
    try:
        data = json.loads(fixture_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def format_email_user_message(row: dict[str, str]) -> str:
    parts = [
        f"ID письма: {row.get('email_id', '')}",
        f"От: {row.get('from_name', '')} <{row.get('from_email', '')}>".strip(),
    ]
    if row.get("received_at"):
        parts.append(f"Дата: {row.get('received_at', '')}")
    parts.append(f"Тема: {row.get('subject', '')}")
    parts.append(f"Текст письма:\n{row.get('body', '')}")
    return "\n".join(parts)


def file_signature(path: Path) -> tuple[int, int]:
    st = path.stat()
    return (st.st_mtime_ns, st.st_size)


def write_output_csv(output_path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Квалификация входящих писем и черновик ответа через API Heli "
            "(POST https://getheli.ru/v1/chat/completions). "
            "Читает локальный CSV и пишет локальный CSV."
        )
    )
    parser.add_argument(
        "--input",
        "--in",
        dest="input_path",
        required=True,
        help="Путь к входному CSV (обязательные колонки: email_id, from_email, subject, body).",
    )
    parser.add_argument(
        "--output",
        "--out",
        dest="output_path",
        required=True,
        help="Путь к выходному CSV (исходные колонки + результат квалификации и черновик).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help=f"Слаг модели Heli (по умолчанию из HELI_MODEL или {DEFAULT_MODEL}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Офлайн-режим без сети и без ключа: использует фикстуру из examples/dry-run.fixture.json.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    script_dir = Path(__file__).resolve().parent
    load_dotenv(script_dir / ".env")

    input_path = Path(args.input_path)
    output_path = Path(args.output_path)

    if not input_path.is_file():
        print(f"Ошибка: входной файл не найден: {input_path}", file=sys.stderr)
        return 1

    if input_path.resolve() == output_path.resolve():
        print("Ошибка: входной и выходной файлы не должны совпадать.", file=sys.stderr)
        return 1

    model = resolve_model(args.model)
    api_key = ""
    chat_url = build_chat_url(resolve_base_url())
    fixture: dict[str, Any] = {}

    if args.dry_run:
        fixture = load_dry_run_fixture(script_dir / "examples" / "dry-run.fixture.json")
    else:
        api_key = resolve_api_key()

    initial_sig = file_signature(input_path)

    with input_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            print("Ошибка: входной CSV пустой или без заголовка.", file=sys.stderr)
            return 1
        input_fields = list(reader.fieldnames)
        missing_cols = [c for c in REQUIRED_INPUT_COLUMNS if c not in input_fields]
        if missing_cols:
            print(
                f"Ошибка: во входном CSV не хватает обязательных колонок: {', '.join(missing_cols)}",
                file=sys.stderr,
            )
            return 1
        input_rows = list(reader)

    output_fields = list(input_fields)
    for col in OUTPUT_EXTRA_COLUMNS:
        if col not in output_fields:
            output_fields.append(col)

    results: list[dict[str, str]] = []
    fatal_error: str | None = None

    for row in input_rows:
        out_row = {k: (row.get(k) or "") for k in input_fields}
        for col in OUTPUT_EXTRA_COLUMNS:
            out_row[col] = ""
        out_row["model"] = model

        email_id = (row.get("email_id") or "").strip()
        body = (row.get("body") or "").strip()
        if not email_id or not body:
            out_row["warning"] = "Пропущено: пустой email_id или body; запрос не отправлялся."
            results.append(out_row)
            continue

        warnings: list[str] = []

        if args.dry_run:
            entry = fixture.get(email_id)
            if isinstance(entry, dict) and "step1" in entry:
                step1_raw = json.dumps(entry["step1"], ensure_ascii=False)
                step2_raw = str(entry.get("step2", ""))
            else:
                step1_raw = json.dumps(
                    {
                        "intent": "общий запрос",
                        "urgency": "средний",
                        "lead_quality": "средний",
                        "next_step": "уточнить детали на коротком созвоне",
                        "summary": f"Офлайн-заглушка для письма {email_id}.",
                    },
                    ensure_ascii=False,
                )
                step2_raw = (
                    "Здравствуйте! Спасибо за обращение. Предлагаю уточнить детали задачи на коротком созвоне."
                )
            parsed, step1_warnings = parse_step1_json(step1_raw)
            warnings.extend(step1_warnings)
            if parsed is not None:
                for k in STEP1_KEYS:
                    out_row[k] = parsed[k]
                if step2_raw.strip():
                    out_row["draft_reply"] = step2_raw.strip()
                else:
                    warnings.append("Шаг 2: пустой ответ модели.")
            out_row["warning"] = "; ".join(warnings)
            results.append(out_row)
            continue

        email_text = format_email_user_message(row)

        try:
            # Шаг 1: квалификация в JSON
            step1_content, step1_err = call_heli_chat(
                url=chat_url,
                api_key=api_key,
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_STEP1},
                    {"role": "user", "content": email_text},
                ],
                json_mode=True,
            )
            if step1_err or step1_content is None:
                out_row["warning"] = f"Шаг 1: {step1_err or 'ошибка запроса'}; шаг 2 пропущен."
                results.append(out_row)
                continue

            parsed, step1_warnings = parse_step1_json(step1_content)
            warnings.extend(step1_warnings)
            if parsed is None:
                out_row["warning"] = "; ".join(warnings)
                results.append(out_row)
                continue

            for k in STEP1_KEYS:
                out_row[k] = parsed[k]

            # Шаг 2: черновик ответа по исходному письму и JSON первого шага
            step2_user = (
                f"{email_text}\n\n"
                f"Результат квалификации (JSON):\n{json.dumps(parsed, ensure_ascii=False)}"
            )
            step2_content, step2_err = call_heli_chat(
                url=chat_url,
                api_key=api_key,
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_STEP2},
                    {"role": "user", "content": step2_user},
                ],
                json_mode=False,
            )
            if step2_err or step2_content is None:
                warnings.append(f"Шаг 2: {step2_err or 'пустой ответ модели'}.")
            else:
                out_row["draft_reply"] = step2_content

            out_row["warning"] = "; ".join(warnings)
            results.append(out_row)
        except FatalApiError as exc:
            fatal_error = str(exc)
            break

    if file_signature(input_path) != initial_sig:
        print(
            "Ошибка: входной файл изменился во время работы скрипта. Результат не записан.",
            file=sys.stderr,
        )
        return 1

    if results:
        write_output_csv(output_path, output_fields, results)

    if fatal_error:
        print(fatal_error, file=sys.stderr)
        if results:
            print(f"Уже обработанные строки ({len(results)}) сохранены в {output_path}.", file=sys.stderr)
        return 1

    mode_label = "dry-run (офлайн)" if args.dry_run else model
    print(f"Готово: обработано строк — {len(results)} ({mode_label}). Файл: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
