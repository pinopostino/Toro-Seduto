#!/usr/bin/env bash
# Toro Seduto installer for Linux/macOS (research and knowledge graph only: MetaTrader 5 needs Windows).
# Usage: ./install.sh [--with-kg] [--with-ollama] [--dev]
set -euo pipefail
cd "$(dirname "$0")"
extras=()
for a in "$@"; do
  case "$a" in
    --with-kg) extras+=(kg) ;;
    --dev) extras+=(dev) ;;
    --with-ollama) WITH_OLLAMA=1 ;;
    *) echo "unknown option $a"; exit 1 ;;
  esac
done
PY=$(command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3)
"$PY" -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ required"'
[ -d .venv ] || "$PY" -m venv .venv
spec="."; [ ${#extras[@]} -gt 0 ] && spec=".[$(IFS=,; echo "${extras[*]}")]"
.venv/bin/python -m pip install --upgrade pip --quiet
.venv/bin/python -m pip install -e "$spec" --quiet
[ -f .env ] || cp .env.example .env
.venv/bin/python -m toro kg init
if [ "${WITH_OLLAMA:-0}" = 1 ]; then
  command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
  .venv/bin/python -m toro models pull
fi
.venv/bin/python -m toro doctor || true
echo "Done. Activate with: source .venv/bin/activate"
