@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Одноразове встановлення на Windows: окреме середовище Python (.venv) і ярлик
rem «Перевірка папок» на робочому столі (запуск без вікна консолі).

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto :nopy
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if errorlevel 1 goto :nopy

echo -^> Створюю середовище .venv і ставлю requests та openpyxl...
%PY% -m venv .venv
if errorlevel 1 goto :err
".venv\Scripts\python.exe" -m pip install -q --upgrade pip
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 goto :err

echo -^> Створюю ярлик на робочому столі...
set "APPDIR=%CD%"
set "LNKNAME=Перевірка папок"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d ($env:LNKNAME + '.lnk'))); $s.TargetPath=(Join-Path $env:APPDIR '.venv\Scripts\pythonw.exe'); $s.Arguments='\"' + (Join-Path $env:APPDIR 'start.pyw') + '\"'; $s.WorkingDirectory=$env:APPDIR; $s.Description='Перевірка папок, підпапок і ранжування'; $s.Save()"
if errorlevel 1 echo Ярлик створити не вдалося: запускайте подвійним кліком по start.pyw у цій папці.

echo.
echo Готово. Запуск: ярлик «Перевірка папок» на робочому столі (відкриється браузер).
echo Якщо перенесете цю папку в інше місце, запустіть install_windows.bat ще раз.
pause
exit /b 0

:nopy
echo Не знайдено Python.
echo Встановіть Python 3.9 або новіший з https://www.python.org/downloads/
echo Під час встановлення позначте галочку "Add python.exe to PATH", потім запустіть цей файл ще раз.
pause
exit /b 1

:err
echo.
echo Помилка встановлення. Перевірте інтернет або VPN і запустіть install_windows.bat ще раз.
pause
exit /b 1
