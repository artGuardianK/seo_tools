@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Збирає один файл dist\Перевірка_папок.exe (для ПК без Python).

set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Не знайдено Python. Спершу запустіть install_windows.bat.
  pause
  exit /b 1
)

echo Збірка Перевірка_папок.exe ...
%PY% -m pip install -q --upgrade pyinstaller requests openpyxl
%PY% -m PyInstaller --noconfirm --onefile --noconsole --name "Перевірка_папок" --add-data "ui.html;." --add-data "rank.html;." --add-data "subfolders.html;." --add-data "links.html;." --add-data "launch.html;." --add-data "rank-bookmarklet.txt;." start.pyw
if errorlevel 1 (
  echo Збірка не вдалася.
  pause
  exit /b 1
)
copy /y presets.json dist\presets.json >nul
echo.
echo Готово: dist\Перевірка_папок.exe  (поруч лежить presets.json)
pause
