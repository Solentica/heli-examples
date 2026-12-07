#!/usr/bin/env bash
# Проверка эндпоинта POST https://getheli.ru/v1/messages (совместим с Claude Code).
# Использование:
#   bash ./check-messages.sh --help      # справка (без сети)
#   bash ./check-messages.sh --dry-run   # офлайн-проверка формируемого запроса (без сети и ключа)
#   bash ./check-messages.sh             # реальный запрос с ключом из .env / окружения
set -euo pipefail

usage() {
  cat <<'EOF'
Проверка работы эндпоинта POST https://getheli.ru/v1/messages для Claude Code.

Использование:
  bash ./check-messages.sh --help      показать справку (без сети)
  bash ./check-messages.sh --dry-run   показать запрос с замаскированным ключом (без сети)
  bash ./check-messages.sh             выполнить тестовый запрос к Heli API
EOF
}

DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    -h|--help)
      usage
      exit 0
      ;;
    --dry-run)
      DRY_RUN=1
      ;;
    *)
      echo "Неизвестный аргумент: $arg" >&2
      usage >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${HELI_ENV_FILE:-${SCRIPT_DIR}/.env}"
if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

BASE_URL="${ANTHROPIC_BASE_URL:-https://getheli.ru}"
BASE_URL="${BASE_URL%/}"
MODEL="${ANTHROPIC_MODEL:-deepseek/deepseek-v4-flash}"
ENDPOINT="${BASE_URL}/v1/messages"
PAYLOAD="$(cat <<JSON
{"model":"${MODEL}","max_tokens":32,"messages":[{"role":"user","content":"Ответь одним словом: ок"}]}
JSON
)"

if [ "$DRY_RUN" = "1" ]; then
  echo "DRY RUN (сеть не используется):"
  echo "POST ${ENDPOINT}"
  echo "Header: x-api-key: sk-heli-***"
  echo "Header: anthropic-version: 2023-06-01"
  echo "Header: Content-Type: application/json"
  echo "Body: ${PAYLOAD}"
  exit 0
fi

TOKEN="${ANTHROPIC_AUTH_TOKEN:-${ANTHROPIC_API_KEY:-}}"
if [ -z "$TOKEN" ] || [[ "$TOKEN" == *"ВАШ_КЛЮЧ"* ]] || [[ "$TOKEN" == *"YOUR_KEY"* ]] || [[ "$TOKEN" == "sk-heli-..." ]]; then
  echo "Ошибка: задайте ANTHROPIC_AUTH_TOKEN (или ANTHROPIC_API_KEY) в .env или окружении. Ключ не должен быть плейсхолдером." >&2
  exit 1
fi

TMP_BODY="$(mktemp)"
trap 'rm -f "$TMP_BODY"' EXIT

HTTP_CODE="$(curl -sS -o "$TMP_BODY" -w "%{http_code}" \
  -X POST "$ENDPOINT" \
  -H "x-api-key: ${TOKEN}" \
  -H "anthropic-version: 2023-06-01" \
  -H "Content-Type: application/json" \
  -d "$PAYLOAD")"

case "$HTTP_CODE" in
  200)
    echo "OK (HTTP 200) — модель ${MODEL} ответила:"
    cat "$TMP_BODY"
    echo ""
    ;;
  401)
    echo "Ошибка 401: неверный или отозванный ключ Heli. Проверьте ключ в кабинете." >&2
    exit 1
    ;;
  402)
    echo "Ошибка 402: недостаточно средств на балансе. Пополните баланс в кабинете Heli." >&2
    exit 1
    ;;
  429)
    echo "Ошибка 429: превышен лимит запросов (RPM/бюджет). Повторите позже или проверьте лимиты ключа." >&2
    exit 1
    ;;
  502)
    echo "Ошибка 502: временный сбой на стороне модели. Повторите запрос или выберите другую модель." >&2
    exit 1
    ;;
  *)
    echo "Ошибка HTTP ${HTTP_CODE}:" >&2
    cat "$TMP_BODY" >&2
    echo "" >&2
    exit 1
    ;;
esac
