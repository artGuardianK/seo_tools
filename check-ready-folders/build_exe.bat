@echo off
chcp 65001 >nul
echo Збірка Перевірка_папок.exe ...
python -m pip install --upgrade pyinstaller requests openpyxl
python -m PyInstaller --noconfirm --onefile --noconsole --name "Перевірка_папок" --add-data "ui.html;." --add-data "rank.html;." --add-data "subfolders.html;." --add-data "rank-bookmarklet.txt;." start.pyw
copy /y presets.json dist\presets.json >nul
echo.
echo Готово: dist\Перевірка_папок.exe  (поруч лежить presets.json)
pause
