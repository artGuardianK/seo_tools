# Запуск подвійним кліком, без вікна консолі (Windows: .pyw відкривається через pythonw).
# Під час першого запуску сам доставляє requests та openpyxl.
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)


def ensure(pkg, mod=None):
    try:
        __import__(mod or pkg)
    except ImportError:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", pkg], creationflags=flags)


try:
    ensure("requests")
    ensure("openpyxl")
    import app
    app.main()
except Exception as e:  # без консолі помилку видно лише в логу
    import traceback
    with open(os.path.join(HERE, "app.log"), "a", encoding="utf-8") as f:
        f.write(traceback.format_exc() + "\n")
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, f"Не вдалося запустити:\n{e}\n\nДеталі: app.log", "Перевірка папок", 0x10)
    except Exception:
        pass
