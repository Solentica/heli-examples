"""Три шага на одном ключе Heli и локальный журнал токенов.

Скрипт вызывает POST https://getheli.ru/v1/chat/completions три раза
и пишет CSV: шаг, модель, время запроса и токены из поля usage.
Если usage в ответе нет, ячейки токенов остаются пустыми.

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env   # вписать HELI_API_KEY, файл .env не коммитить
    python journal.py --text "Заказ пришёл без инструкции" --output journal.csv
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_BASE_URL = "https://getheli.ru/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4-flash"
PLACEHOLDER_MARK = "ВАШ_КЛЮЧ"
COLUMNS = (
    "шаг",
    "model",
    "время_запроса",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
)
TOKEN_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens")

STEP1_SYSTEM = (
    "Ты классификатор обращений. Кратко по-русски укажи тему, срочность "
    "(низкая, средняя, высокая) и тон. Не добавляй фактов, которых нет в тексте."
)
STEP2_SYSTEM = (
    "Ты помощник поддержки. Напиши короткий вежливый ответ по-русски, "
    "3-5 предложений. Не обещай скидку, срок или компенсацию, если этого нет "
    "в обращении и в классификации."
)
STEP3_SYSTEM = (
    "Сократи черновик до 2-4 предложений. Убери обещания, которых не было "
    "в исходном обращении. Верни только итоговый текст."
)

STATUS_MESSAGES = {
    401: (
        "401: неверный или отозванный ключ. Проверьте HELI_API_KEY "
        "во вкладке «Ключи» кабинета. Ключ в это сообщение не попадает."
    ),
    402: "402: баланс Heli равен нулю — пополните его в кабинете getheli.ru",
    429: (
        "429: слишком много неуспешных попыток авторизации с одного IP. "
        "Подождите и запустите снова."
    ),
}


class FatalAPIError(Exception):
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


def model_from_env(name: str) -> str:
    return (os.getenv(name) or "").strip() or DEFAULT_MODEL


def chat_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/chat/completions"


def token_cell(usage: object, key: str) -> object:
    if not isinstance(usage, dict) or usage.get(key) is None:
        return ""
    return usage[key]


def message_text(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    return str(message.get("content") or "")


def build_session():
    try:
        import requests
    except ImportError as exc:
        raise FatalAPIError(
            "Не установлен пакет requests. В каталоге шаблона выполните: "
            "pip install -r requirements.txt"
        ) from exc
    return requests.Session()


def post_chat(session, url: str, api_key: str, model: str, messages: list[dict[str, str]]):
    try:
        import requests
    except ImportError as exc:
        raise FatalAPIError(
            "Не установлен пакет requests. В каталоге шаблона выполните: "
            "pip install -r requirements.txt"
        ) from exc
    try:
        return session.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={"model": model, "temperature": 0.2, "messages": messages},
            timeout=60,
        )
    except requests.RequestException as exc:
        raise FatalAPIError("Нет соединения с API Heli. Запрос не завершился.") from exc


def read_completion(response) -> tuple[str, dict]:
    status = getattr(response, "status_code", None)
    if status in STATUS_MESSAGES:
        raise FatalAPIError(STATUS_MESSAGES[status])
    if status is None or status >= 400:
        code = status if status is not None else "неизвестный"
        raise FatalAPIError(f"Ошибка API HTTP {code}.")
    try:
        payload = response.json()
    except ValueError as exc:
        raise FatalAPIError(f"Ответ API не JSON (HTTP {status}).") from exc
    usage = payload.get("usage") if isinstance(payload, dict) else None
    if not isinstance(usage, dict):
        usage = {}
    return message_text(payload), usage


def journal_row(step: str, model: str, requested_at: str, usage: dict) -> dict[str, object]:
    row: dict[str, object] = {
        "шаг": step,
        "model": model,
        "время_запроса": requested_at,
    }
    for key in TOKEN_KEYS:
        row[key] = token_cell(usage, key)
    return row


def write_journal(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(COLUMNS), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Три последовательных запроса к API Heli "
            f"({DEFAULT_BASE_URL}/chat/completions) и журнал токенов в CSV. "
            "Рубли за запрос скрипт не считает: их видно в кабинете Heli."
        ),
    )
    parser.add_argument("--text", required=True, help="Текст обращения, которое пройдёт три шага")
    parser.add_argument("--output", required=True, help="Куда записать CSV-журнал")
    return parser


def run(argv: list[str] | None = None, session_factory=build_session) -> int:
    args = build_parser().parse_args(argv)
    load_env_file(Path(__file__).resolve().parent / ".env")

    problem = key_problem(os.environ.get("HELI_API_KEY"))
    if problem:
        print(problem, file=sys.stderr)
        return 1

    text = args.text.strip()
    if not text:
        print("Пустой --text. Передайте текст обращения.", file=sys.stderr)
        return 1

    output_path = Path(args.output)
    if output_path.exists() and output_path.is_dir():
        print(f"--output указывает на каталог, нужен файл: {output_path}", file=sys.stderr)
        return 1
    if not output_path.parent.exists():
        print(f"Нет каталога для файла журнала: {output_path.parent}", file=sys.stderr)
        return 1

    base_url = (os.getenv("HELI_BASE_URL") or "").strip() or DEFAULT_BASE_URL
    url = chat_url(base_url)
    api_key = os.environ["HELI_API_KEY"].strip()
    models = {
        "Классификация": model_from_env("MODEL_STEP1"),
        "Черновик ответа": model_from_env("MODEL_STEP2"),
        "Проверка": model_from_env("MODEL_STEP3"),
    }
    try:
        session = session_factory()
    except FatalAPIError as exc:
        print(exc.message, file=sys.stderr)
        return 1

    rows: list[dict[str, object]] = []
    classification = ""
    draft = ""
    # Сообщения шагов 2 и 3 читают ответы предыдущих шагов в момент вызова.
    builders = (
        lambda: [
            {"role": "system", "content": STEP1_SYSTEM},
            {"role": "user", "content": text},
        ],
        lambda: [
            {"role": "system", "content": STEP2_SYSTEM},
            {
                "role": "user",
                "content": f"Исходное обращение:\n{text}\n\nКлассификация:\n{classification}",
            },
        ],
        lambda: [
            {"role": "system", "content": STEP3_SYSTEM},
            {
                "role": "user",
                "content": f"Исходное обращение:\n{text}\n\nЧерновик:\n{draft}",
            },
        ],
    )
    names = ("Классификация", "Черновик ответа", "Проверка")

    fatal: FatalAPIError | None = None
    try:
        for name, build_messages in zip(names, builders):
            requested_at = datetime.now().astimezone().isoformat(timespec="seconds")
            response = post_chat(session, url, api_key, models[name], build_messages())
            content, usage = read_completion(response)
            rows.append(journal_row(name, models[name], requested_at, usage))
            if name == "Классификация":
                classification = content
            elif name == "Черновик ответа":
                draft = content
    except FatalAPIError as exc:
        fatal = exc

    if fatal is not None and not rows:
        print(fatal.message, file=sys.stderr)
        return 1
    if rows:
        write_journal(output_path, rows)
    if fatal is not None:
        print(fatal.message, file=sys.stderr)
        print(
            f"Уже записанные шаги ({len(rows)}) сохранены в {output_path}.",
            file=sys.stderr,
        )
        return 1

    print(
        f"Готово: {len(rows)} шага в {output_path}. "
        "Токены взяты из usage, если поле пришло. Сумму в рублях сверьте в кабинете Heli."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
