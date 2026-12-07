#!/usr/bin/env bash
# Экспортирует переменные окружения для запуска Claude Code через Heli API.
# Использование:
#   source ./setup.sh          # подхватить переменные из .env в текущую оболочку
#   bash ./setup.sh --help     # показать справку (без сети)
set -euo pipefail

usage() {
  cat <<'EOF'
Настройка переменных окружения Claude Code для работы через Heli API.

Использование:
  cp .env.example .env         # впишите свой ключ sk-heli-...
  source ./setup.sh            # экспортировать переменные в текущую сессию
  bash ./setup.sh --help       # показать эту справку

Переменные из .env:
  ANTHROPIC_AUTH_TOKEN          ключ Heli (sk-heli-...)
  ANTHROPIC_BASE_URL            https://getheli.ru (строго без /v1)
  ANTHROPIC_MODEL               основная модель (по умолчанию deepseek/deepseek-v4-flash)
  ANTHROPIC_DEFAULT_HAIKU_MODEL служебная быстрая модель (по умолчанию deepseek/deepseek-v4-flash)
EOF
}

if [ "${1:-}" = "--help" ] || [ "${1:-}" = "-h" ]; then
  usage
  return 0 2>/dev/null || exit 0
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${HELI_ENV_FILE:-${SCRIPT_DIR}/.env}"

if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

TOKEN="${ANTHROPIC_AUTH_TOKEN:-${ANTHROPIC_API_KEY:-}}"
if [ -z "$TOKEN" ] || [[ "$TOKEN" == *"ВАШ_КЛЮЧ"* ]] || [[ "$TOKEN" == *"YOUR_KEY"* ]] || [[ "$TOKEN" == "sk-heli-..." ]]; then
  echo "Ошибка: не задан ключ ANTHROPIC_AUTH_TOKEN (или ANTHROPIC_API_KEY). Скопируйте .env.example в .env и укажите ваш ключ sk-heli-..." >&2
  return 1 2>/dev/null || exit 1
fi

export ANTHROPIC_AUTH_TOKEN="$TOKEN"
export ANTHROPIC_BASE_URL="${ANTHROPIC_BASE_URL:-https://getheli.ru}"
export ANTHROPIC_BASE_URL="${ANTHROPIC_BASE_URL%/}"
export ANTHROPIC_MODEL="${ANTHROPIC_MODEL:-deepseek/deepseek-v4-flash}"
export ANTHROPIC_DEFAULT_HAIKU_MODEL="${ANTHROPIC_DEFAULT_HAIKU_MODEL:-deepseek/deepseek-v4-flash}"

echo "Переменные окружения Claude Code настроены:"
echo "  ANTHROPIC_BASE_URL=${ANTHROPIC_BASE_URL}"
echo "  ANTHROPIC_MODEL=${ANTHROPIC_MODEL}"
echo "  ANTHROPIC_DEFAULT_HAIKU_MODEL=${ANTHROPIC_DEFAULT_HAIKU_MODEL}"
echo "  ANTHROPIC_AUTH_TOKEN=sk-heli-***"
