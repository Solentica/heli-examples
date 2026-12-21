#!/usr/bin/env python3
"""CLI для Video API Heli: оценка стоимости, генерация MP4, опрос статуса, отмена."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import requests

DEFAULT_BASE_URL = "https://getheli.ru/v1"
DEFAULT_MODEL = "pixverse/c1/text-to-video"
DEFAULT_MAX_COST_RUB = 100.0
DEFAULT_POLL_INTERVAL = 15
DEFAULT_TIMEOUT = 600
TERMINAL_STATUSES = frozenset(
    {"completed", "failed", "expired", "cancelled"}
)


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


def base_url() -> str:
    return os.getenv("HELI_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def api_key() -> str:
    key = os.getenv("HELI_API_KEY", "")
    if not key:
        sys.stderr.write("Ошибка: задайте HELI_API_KEY (см. .env.example).\n")
        sys.exit(2)
    return key


def auth_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key()}",
        "Content-Type": "application/json",
    }


def _parse_api_error(response: requests.Response) -> tuple[str | None, dict[str, Any]]:
    try:
        data = response.json()
    except ValueError:
        return None, {}
    err = data.get("error") or {}
    if isinstance(err, dict):
        code = err.get("code")
        return str(code) if code else None, err
    return None, {}


def post_estimate(
    session: requests.Session,
    payload: dict[str, Any],
) -> dict[str, Any]:
    url = f"{base_url()}/videos/estimate"
    resp = session.post(url, json=payload, headers=auth_headers(), timeout=60)
    if resp.status_code != 200:
        code, err = _parse_api_error(resp)
        msg = err.get("message") or resp.text
        sys.stderr.write(f"Оценка стоимости: HTTP {resp.status_code} ({code}): {msg}\n")
        sys.exit(1)
    return resp.json()


def post_video(
    session: requests.Session,
    payload: dict[str, Any],
) -> dict[str, Any]:
    url = f"{base_url()}/videos"
    resp = session.post(url, json=payload, headers=auth_headers(), timeout=120)
    if resp.status_code == 400:
        code, err = _parse_api_error(resp)
        if code == "max_cost_exceeded":
            sys.stderr.write(
                "Превышен лимит max_cost_rub: "
                f"резерв {err.get('reserve_rub')} ₽, "
                f"оценка {err.get('estimated_cost_rub')} ₽, "
                f"лимит {err.get('max_cost_rub')} ₽.\n"
            )
            sys.exit(1)
        code_s, err = _parse_api_error(resp)
        msg = err.get("message") or resp.text
        sys.stderr.write(f"Создание видео: HTTP 400 ({code_s}): {msg}\n")
        sys.exit(1)
    if resp.status_code == 402:
        sys.stderr.write(
            "Недостаточно средств на балансе (402). Пополните кабинет Heli.\n"
        )
        sys.exit(1)
    if resp.status_code == 429:
        sys.stderr.write(
            "Слишком много активных видеозадач (429). Дождитесь завершения или отмените лишние.\n"
        )
        sys.exit(1)
    if resp.status_code != 200:
        code, err = _parse_api_error(resp)
        msg = err.get("message") or resp.text
        sys.stderr.write(f"Создание видео: HTTP {resp.status_code} ({code}): {msg}\n")
        sys.exit(1)
    return resp.json()


def get_video(session: requests.Session, video_id: str) -> dict[str, Any]:
    url = f"{base_url()}/videos/{video_id}"
    resp = session.get(url, headers=auth_headers(), timeout=60)
    if resp.status_code != 200:
        code, err = _parse_api_error(resp)
        msg = err.get("message") or resp.text
        sys.stderr.write(f"Статус видео: HTTP {resp.status_code} ({code}): {msg}\n")
        sys.exit(1)
    return resp.json()


def post_cancel(session: requests.Session, video_id: str) -> dict[str, Any]:
    url = f"{base_url()}/videos/{video_id}/cancel"
    resp = session.post(url, headers=auth_headers(), timeout=60)
    if resp.status_code not in (200, 202):
        code, err = _parse_api_error(resp)
        msg = err.get("message") or resp.text
        sys.stderr.write(f"Отмена: HTTP {resp.status_code} ({code}): {msg}\n")
        sys.exit(1)
    if resp.text:
        try:
            return resp.json()
        except ValueError:
            return {}
    return {}


def download_content(
    session: requests.Session,
    content_url: str,
    out_path: Path,
) -> None:
    headers = {"Authorization": f"Bearer {api_key()}"}
    with session.get(content_url, headers=headers, stream=True, timeout=300) as resp:
        if resp.status_code != 200:
            sys.stderr.write(f"Скачивание MP4: HTTP {resp.status_code}\n")
            sys.exit(1)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    fh.write(chunk)


def build_estimate_payload(args: argparse.Namespace) -> dict[str, Any]:
    payload: dict[str, Any] = {"model": args.model}
    if args.duration is not None:
        payload["duration"] = args.duration
    if args.resolution:
        payload["resolution"] = args.resolution
    if args.aspect_ratio:
        payload["aspect_ratio"] = args.aspect_ratio
    if args.audio is not None:
        payload["generate_audio"] = args.audio
    if args.max_cost_rub is not None:
        payload["max_cost_rub"] = args.max_cost_rub
    return payload


def print_estimate_human(data: dict[str, Any]) -> None:
    est = data.get("estimated_cost_rub")
    reserve = data.get("reserve_rub")
    print(f"Модель: {data.get('model')}")
    print(f"Оценка стоимости: {est} ₽ (резерв {reserve} ₽), валюта {data.get('currency', 'RUB')}")
    if data.get("seconds") is not None:
        print(f"Длительность: {data.get('seconds')} с")
    if data.get("resolution"):
        print(f"Разрешение: {data.get('resolution')}")
    if "max_cost_rub" in data:
        within = data.get("within_max_cost")
        print(
            f"Лимит max_cost_rub: {data.get('max_cost_rub')} ₽ — "
            f"{'в пределах лимита' if within else 'ПРЕВЫШЕН'}"
        )
    if data.get("note"):
        print(f"Примечание: {data.get('note')}")


def cmd_estimate(args: argparse.Namespace) -> None:
    session = requests.Session()
    payload = build_estimate_payload(args)
    data = post_estimate(session, payload)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print_estimate_human(data)


def cmd_generate(args: argparse.Namespace) -> None:
    session = requests.Session()
    est_payload = build_estimate_payload(args)
    est = post_estimate(session, est_payload)

    if args.json:
        print(json.dumps({"step": "estimate", "data": est}, ensure_ascii=False))
    elif not args.dry_run:
        print_estimate_human(est)

    if est.get("within_max_cost") is False:
        sys.stderr.write(
            "Оценка превышает max_cost_rub (within_max_cost=false). Генерация не запущена.\n"
        )
        sys.exit(1)

    if args.dry_run:
        if not args.json:
            print("Режим --dry-run: только оценка, POST /videos не вызывался.")
        return

    if not args.prompt:
        sys.stderr.write("Укажите --prompt для генерации.\n")
        sys.exit(2)

    create_payload: dict[str, Any] = {
        "model": args.model,
        "prompt": args.prompt,
    }
    if args.duration is not None:
        create_payload["duration"] = args.duration
    if args.resolution:
        create_payload["resolution"] = args.resolution
    if args.aspect_ratio:
        create_payload["aspect_ratio"] = args.aspect_ratio
    if args.audio is not None:
        create_payload["generate_audio"] = args.audio
    if args.image_url:
        create_payload["image_url"] = args.image_url
    if args.max_cost_rub is not None:
        create_payload["max_cost_rub"] = args.max_cost_rub

    video = post_video(session, create_payload)
    video_id = video["id"]
    print(f"Создано видео {video_id}, статус {video.get('status')}")

    deadline = time.monotonic() + args.timeout
    while True:
        if time.monotonic() > deadline:
            sys.stderr.write(f"Таймаут опроса ({args.timeout} с). ID: {video_id}\n")
            sys.exit(1)
        time.sleep(args.poll_interval)
        status_doc = get_video(session, video_id)
        status = status_doc.get("status")
        print(f"Статус: {status}")
        if status in TERMINAL_STATUSES:
            if status == "completed":
                url = status_doc.get("content_url")
                if not url:
                    sys.stderr.write("completed, но content_url пуст.\n")
                    sys.exit(1)
                out = Path(args.out)
                print(f"Скачивание в {out}...")
                download_content(session, url, out)
                print(f"Готово: {out.resolve()}")
                if args.json:
                    print(json.dumps(status_doc, ensure_ascii=False, indent=2))
                return
            err = status_doc.get("error")
            sys.stderr.write(f"Генерация завершилась со статусом {status}: {err}\n")
            sys.exit(1)


def cmd_cancel(args: argparse.Namespace) -> None:
    session = requests.Session()
    data = post_cancel(session, args.video_id)
    if args.json:
        print(json.dumps(data or {"cancelled": args.video_id}, ensure_ascii=False, indent=2))
    else:
        print(f"Запрос отмены отправлен для {args.video_id}")


def add_common_video_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--model",
        default=os.getenv("HELI_VIDEO_MODEL", DEFAULT_MODEL),
        help="Слаг модели provider/model",
    )
    parser.add_argument(
        "--duration",
        type=lambda x: int(x) if str(x).isdigit() else x,
        default=5,
        help="Длительность (число секунд или строка, напр. 5s)",
    )
    parser.add_argument("--resolution", default=None, help="Разрешение, напр. 720p")
    parser.add_argument("--aspect-ratio", dest="aspect_ratio", default=None)
    parser.add_argument(
        "--audio",
        dest="audio",
        action="store_true",
        default=None,
        help="Генерировать звук",
    )
    parser.add_argument(
        "--no-audio",
        dest="audio",
        action="store_false",
        help="Без звука",
    )
    parser.add_argument(
        "--max-cost-rub",
        dest="max_cost_rub",
        type=float,
        default=float(os.getenv("HELI_MAX_COST_RUB", DEFAULT_MAX_COST_RUB)),
    )
    parser.add_argument("--json", action="store_true", help="Вывод JSON")


def main() -> None:
    load_dotenv(Path(__file__).resolve().parent / ".env")

    parser = argparse.ArgumentParser(
        description="Video API Heli — оценка, генерация MP4, отмена"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_est = sub.add_parser("estimate", help="POST /videos/estimate")
    add_common_video_flags(p_est)
    p_est.set_defaults(func=cmd_estimate)

    p_gen = sub.add_parser("generate", help="Оценка + POST /videos + опрос + MP4")
    add_common_video_flags(p_gen)
    p_gen.add_argument("--prompt", required=False, help="Текстовый промпт")
    p_gen.add_argument("--image-url", dest="image_url", default=None)
    p_gen.add_argument("--poll-interval", type=int, default=DEFAULT_POLL_INTERVAL)
    p_gen.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    p_gen.add_argument("--out", default="output.mp4")
    p_gen.add_argument(
        "--dry-run",
        action="store_true",
        help="Только estimate, без списания",
    )
    p_gen.set_defaults(func=cmd_generate)

    p_cancel = sub.add_parser("cancel", help="POST /videos/{id}/cancel")
    p_cancel.add_argument("video_id", help="Идентификатор video_...")
    p_cancel.add_argument("--json", action="store_true")
    p_cancel.set_defaults(func=cmd_cancel)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()