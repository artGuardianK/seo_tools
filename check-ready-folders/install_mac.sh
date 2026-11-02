#!/bin/bash
# Одноразове встановлення на macOS: створює окреме середовище Python і програму
# «Перевірка папок.app», яку потім запускають подвійним кліком (без Терміналу).
# Запуск:  bash install_mac.sh
set -e
cd "$(dirname "$0")"
DIR="$(pwd)"
APP_NAME="Перевірка папок"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Не знайдено python3. macOS запропонує встановити Command Line Tools — погодьтеся,"
  echo "або встановіть Python з https://www.python.org/downloads/ і запустіть скрипт ще раз."
  xcode-select --install 2>/dev/null || true
  exit 1
fi

echo "→ Створюю середовище (.venv) і ставлю requests та openpyxl…"
python3 -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q requests openpyxl

echo "→ Створюю «$APP_NAME.app»…"
ESC_DIR=${DIR//\\/\\\\}
ESC_DIR=${ESC_DIR//\"/\\\"}
TMP_SCRIPT="$(mktemp "${TMPDIR:-/tmp}/folder_check.XXXXXX")"
cat > "$TMP_SCRIPT" <<APPLESCRIPT
set appDir to "$ESC_DIR"
do shell script "cd " & quoted form of appDir & " && nohup .venv/bin/python start.pyw >/dev/null 2>&1 &"
APPLESCRIPT
rm -rf "$APP_NAME.app"
osacompile -o "$APP_NAME.app" "$TMP_SCRIPT"
rm -f "$TMP_SCRIPT"

echo
echo "Готово: $DIR/$APP_NAME.app"
echo "Подвійний клік — запуск (відкриється браузер). Можна перетягнути в Dock або в «Програми»."
echo "Якщо перенесете цю папку в інше місце — запустіть install_mac.sh ще раз."
