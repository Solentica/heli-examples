"""Черновики ответов на отзывы Wildberries и Ozon через API Heli.

Скрипт читает локальный CSV, для каждого отзыва вызывает
POST https://getheli.ru/v1/chat/completions и пишет черновики в другой CSV.
Кабинеты маркетплейсов не открывает и ответы не публикует.

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env   # вписать HELI_API_KEY, файл .env не коммитить
    python reviews.py --input examples/reviews.sample.csv --output replies.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_BASE_URL = "https://getheli.ru/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4-flash"
PLACEHOLDER_MARK = "ВАШ_КЛЮЧ"

REQUIRED_COLUMNS = ("platform", "review_id", "rating", "review_text")
OPTIONAL_COLUMNS = ("product_name", "order_facts")
OUTPUT_COLUMNS = ("draft_reply", "tone", "model", "warning")
ALLOWED_TONES = {"благодарность", "извинение", "нейтральный"}
ALLOWED_PLATFORMS = {"wb", "ozon"}

SYSTEM_PROMPT = """Ты помощник продавца на Wildberries и Ozon. Пиши ответ покупателю по-русски.
Объём — короткий ответ на маркетплейсе, 2–4 предложения, не эссе и не канцелярит.
Не выдумывай обязательства магазина. Не обещай скидку, возврат, компенсацию или срок, если этого нет в поле order_facts.
Не добавляй факты о товаре, заказе и доставке, которых нет в отзыве и в order_facts.
Если оценка 1–3: извинись. Следующий шаг назови только из order_facts. Если таких фактов нет, попроси дождаться ответа сотрудника магазина и ничего не обещай.
Если оценка 4–5: короткая благодарность без воды и без новых обещаний.
Верни только JSON-объект без markdown:
{"draft_reply":"текст ответа","tone":"благодарность"}
Поле tone — одно из: благодарность, извинение, нейтральный."""

PROMISE_STEMS = (
    ("скидк", "скидка"),
    ("промокод", "скидка"),
    ("купон", "скидка"),
    ("возврат", "возврат"),
    ("вернем", "возврат"),
    ("компенс", "компенсация"),
    ("гарант", "факт"),
)
NEGATION_RE = re.compile(r"не\b|без\b|нет\b|нельзя|отказ", re.IGNORECASE)
DEADLINE_RE = re.compile(
    r"(?:в течение|за|через)\s+(\d+)(?:\s*[–\-—]\s*(\d+))?\s*"
    r"(?:час\w*|дн\w*|недел\w*|сут\w*)",
    re.IGNORECASE,
)
FUTURE_DELIVERY_RE = re.compile(r"доставим|привезем|отправим", re.IGNORECASE)
PERCENT_RE = re.compile(r"\d+\s*%")


class FatalAPIError(Exception):
    """Ошибка ключа или баланса: остальные запросы бессмысленны."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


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
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def key_problem(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text:
        return (
            "Не задан HELI_API_KEY. Скопируйте .env.example в .env, вставьте ключ "
            "sk-heli-… из кабинета и запустите снова. Подробности — в README.md. "
            "Запрос к API не отправлялся."
        )
    if PLACEHOLDER_MARK in text:
        return (
            "В HELI_API_KEY остался пример из .env.example. Вставьте свой ключ "
            "sk-heli-… из кабинета Heli. Запрос к API не отправлялся."
        )
    return None


def normalize(text: str) -> str:
    return text.lower().replace("ё", "е")


def stem_allowed(facts: str, stem: str) -> bool:
    """Стем разрешён, если хотя бы одна фраза order_facts говорит о нём без отрицания."""
    haystack = normalize(facts)
    needle = normalize(stem)
    for clause in re.split(r"[.!?;\n]+", haystack):
        if needle in clause and NEGATION_RE.search(clause) is None:
            return True
    return False


def promise_warning(draft: str, order_facts: str, review_text: str) -> str:
    """Предупреждение, если черновик обещает то, чего не было в order_facts."""
    labels: list[str] = []
    draft_norm = normalize(draft)
    facts_norm = normalize(order_facts)
    known_numbers = set(re.findall(r"\d+", f"{order_facts} {review_text}"))

    def add(label: str) -> None:
        if label not in labels:
            labels.append(label)

    for stem, label in PROMISE_STEMS:
        if normalize(stem) in draft_norm and not stem_allowed(order_facts, stem):
            add(label)

    for match in PERCENT_RE.finditer(draft):
        compact = re.sub(r"\s+", "", match.group(0))
        if compact not in re.sub(r"\s+", "", order_facts):
            add("скидка")

    for match in DEADLINE_RE.finditer(draft):
        numbers = [item for item in match.groups() if item]
        if any(number not in known_numbers for number in numbers):
            add("срок")
            break

    if "срок" in draft_norm and not stem_allowed(order_facts, "срок"):
        add("срок")

    if FUTURE_DELIVERY_RE.search(draft_norm) and not FUTURE_DELIVERY_RE.search(facts_norm):
        add("срок")

    if not labels:
        return ""
    joined = ", ".join(labels)
    return (
        f"В черновике есть обещание ({joined}), которого не было в order_facts. "
        "Не публикуйте ответ, пока человек это не проверит."
    )


def strip_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z]*\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


def parse_model_payload(content: str) -> tuple[str, str | None]:
    raw = strip_fence(content)
    candidates = [raw]
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        candidates.append(match.group(0))
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        draft = str(data.get("draft_reply") or "").strip()
        tone = str(data.get("tone") or "").strip().lower().rstrip(".")
        if draft:
            return draft, tone or None
    return raw, None


def parse_rating(value: str | None) -> int | None:
    text = (value or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if number.is_integer() and 1 <= int(number) <= 5:
        return int(number)
    return None


def tone_from_rating(rating: int) -> str:
    if rating <= 2:
        return "извинение"
    if rating == 3:
        return "нейтральный"
    return "благодарность"


def skip_reason(row: dict[str, str]) -> str:
    platform = (row.get("platform") or "").strip().lower()
    if platform not in ALLOWED_PLATFORMS:
        return "Колонка platform должна быть wb или ozon. Запрос к API не отправлялся."
    if parse_rating(row.get("rating")) is None:
        return "Колонка rating должна быть числом от 1 до 5. Запрос к API не отправлялся."
    if not (row.get("review_id") or "").strip():
        return "Пустой review_id. Запрос к API не отправлялся."
    if not (row.get("review_text") or "").strip():
        return "Пустой review_text. Запрос к API не отправлялся."
    return ""


def output_fieldnames(input_fields: list[str]) -> list[str]:
    fields: list[str] = []
    for name in (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS):
        fields.append(name)
    for name in input_fields:
        if name not in fields and name not in OUTPUT_COLUMNS:
            fields.append(name)
    for name in OUTPUT_COLUMNS:
        if name not in fields:
            fields.append(name)
    return fields


def blank_output(row: dict[str, str], fieldnames: list[str]) -> dict[str, str]:
    return {name: (row.get(name) or "") for name in fieldnames}


def user_message(row: dict[str, str]) -> str:
    return (
        f"Площадка: {(row.get('platform') or '').strip()}\n"
        f"Оценка: {(row.get('rating') or '').strip()} из 5\n"
        f"Товар: {(row.get('product_name') or '').strip() or 'не указан'}\n"
        f"Проверенные факты продавца (order_facts): "
        f"{(row.get('order_facts') or '').strip() or 'нет'}\n"
        f"Текст отзыва:\n{(row.get('review_text') or '').strip()}"
    )


def build_client(api_key: str, base_url: str):
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise FatalAPIError(
            "Не установлен пакет openai. В каталоге шаблона выполните: "
            "pip install -r requirements.txt"
        ) from exc
    return OpenAI(api_key=api_key, base_url=base_url, timeout=60)


def request_draft(client, model: str, row: dict[str, str]) -> tuple[str, str, str]:
    import openai

    rating = parse_rating(row.get("rating")) or 3
    try:
        response = client.chat.completions.create(
            model=model,
            temperature=0.2,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message(row)},
            ],
        )
    except openai.APIStatusError as exc:
        status = getattr(exc, "status_code", None)
        if status == 401:
            raise FatalAPIError(
                "401: неверный или отозванный ключ. Проверьте HELI_API_KEY "
                "(см. README.md). Ключ в это сообщение не попадает."
            ) from exc
        if status == 402:
            raise FatalAPIError(
                "402: нулевой баланс. Пополните его в кабинете Heli "
                "(от 1 ₽ или тест-счёт по ИНН) и запустите скрипт снова."
            ) from exc
        code = status if status is not None else "неизвестный"
        return "", tone_from_rating(rating), f"Ошибка API HTTP {code}. Черновик не получен."
    except openai.APIConnectionError:
        return "", tone_from_rating(rating), "Нет соединения с API Heli. Черновик не получен."
    except openai.APIError as exc:
        status = getattr(exc, "status_code", None)
        if status == 401:
            raise FatalAPIError(
                "401: неверный или отозванный ключ. Проверьте HELI_API_KEY "
                "(см. README.md). Ключ в это сообщение не попадает."
            ) from exc
        if status == 402:
            raise FatalAPIError(
                "402: нулевой баланс. Пополните его в кабинете Heli "
                "(от 1 ₽ или тест-счёт по ИНН) и запустите скрипт снова."
            ) from exc
        return "", tone_from_rating(rating), "Ошибка API Heli. Черновик не получен."

    try:
        content = response.choices[0].message.content or ""
    except (AttributeError, IndexError):
        content = ""
    if not content.strip():
        return "", tone_from_rating(rating), "Модель вернула пустой ответ."

    draft, tone = parse_model_payload(content)
    if tone not in ALLOWED_TONES:
        tone = tone_from_rating(rating)
    warning = promise_warning(
        draft,
        row.get("order_facts") or "",
        row.get("review_text") or "",
    )
    return draft, tone, warning


def read_table(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("В CSV нет строки заголовков.")
        fieldnames = [(name or "").strip() for name in reader.fieldnames]
        missing = [name for name in REQUIRED_COLUMNS if name not in fieldnames]
        if missing:
            joined = ", ".join(missing)
            raise ValueError(f"В CSV не хватает колонок: {joined}.")
        rows: list[dict[str, str]] = []
        for raw in reader:
            row = {(key or "").strip(): (value or "") for key, value in raw.items()}
            if not any(value.strip() for value in row.values()):
                continue
            rows.append(row)
        return fieldnames, rows


def write_table(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Черновики ответов на отзывы Wildberries и Ozon через API Heli "
            f"({DEFAULT_BASE_URL}). Скрипт не заходит в кабинеты маркетплейсов "
            "и не публикует ответы. Каждый черновик проверяет человек."
        ),
    )
    parser.add_argument("--input", required=True, help="CSV с отзывами (UTF-8, запятая)")
    parser.add_argument(
        "--output",
        required=True,
        help="Куда записать CSV с черновиками. Входной файл не изменяется.",
    )
    return parser


def run(argv: list[str] | None = None, client_factory=build_client) -> int:
    args = build_parser().parse_args(argv)
    load_env_file(Path(__file__).resolve().parent / ".env")

    problem = key_problem(os.environ.get("HELI_API_KEY"))
    if problem:
        print(problem, file=sys.stderr)
        return 1

    input_path = Path(args.input)
    output_path = Path(args.output)
    if not input_path.is_file():
        print(
            f"Нет файла с отзывами: {input_path}. Образец: examples/reviews.sample.csv",
            file=sys.stderr,
        )
        return 1
    try:
        if input_path.resolve() == output_path.resolve():
            print(
                "Файл --output совпадает с --input. Укажите другой путь: "
                "входной файл скрипт не перезаписывает.",
                file=sys.stderr,
            )
            return 1
    except OSError:
        pass
    if output_path.exists() and output_path.is_dir():
        print(f"--output указывает на каталог, нужен файл: {output_path}", file=sys.stderr)
        return 1
    if not output_path.parent.exists():
        print(f"Нет каталога для файла результата: {output_path.parent}", file=sys.stderr)
        return 1

    try:
        input_fields, rows = read_table(input_path)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except UnicodeError:
        print(f"Файл {input_path} не удалось прочитать как UTF-8.", file=sys.stderr)
        return 1

    fieldnames = output_fieldnames(input_fields)
    base_url = (os.getenv("HELI_BASE_URL") or "").strip() or DEFAULT_BASE_URL
    model = (os.getenv("HELI_MODEL") or "").strip() or DEFAULT_MODEL
    api_key = os.environ["HELI_API_KEY"].strip()
    before = input_path.read_bytes()

    results: list[dict[str, str]] = []
    client = None
    fatal: FatalAPIError | None = None
    try:
        for row in rows:
            prepared = blank_output(row, fieldnames)
            reason = skip_reason(row)
            if reason:
                prepared["warning"] = reason
                results.append(prepared)
                continue
            if client is None:
                client = client_factory(api_key, base_url)
            draft, tone, warning = request_draft(client, model, row)
            prepared["draft_reply"] = draft
            prepared["tone"] = tone
            prepared["model"] = model
            prepared["warning"] = warning
            results.append(prepared)
    except FatalAPIError as exc:
        fatal = exc

    if input_path.read_bytes() != before:
        print("Входной файл изменился во время работы, результат не записан.", file=sys.stderr)
        return 1

    if fatal is not None and not results:
        print(fatal.message, file=sys.stderr)
        return 1

    write_table(output_path, fieldnames, results)
    if fatal is not None:
        print(fatal.message, file=sys.stderr)
        print(
            f"Уже обработанные строки ({len(results)}) записаны в {output_path}.",
            file=sys.stderr,
        )
        return 1

    warnings = sum(1 for row in results if (row.get("warning") or "").strip())
    print(
        f"Готово: {len(results)} строк, с предупреждением: {warnings}. "
        f"Файл: {output_path}. Проверьте каждый черновик перед публикацией."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
