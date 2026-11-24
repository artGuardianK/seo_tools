#!/usr/bin/env python3
"""
Локальний інтерфейс для перевірки створення / зміни папки.
Запуск:  python app.py        (відкриється браузер на http://127.0.0.1:8501)
Потрібно: pip install requests openpyxl   (інше — стандартна бібліотека)
Увімкніть корпоративний VPN перед запуском, якщо він потрібен для доступу до сайтів.
"""
import json
import os
import tempfile
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import check_folders as cf
import subfolders as sf
import linkcheck as lc
import launch as ln

import socket
import sys

FROZEN = getattr(sys, "frozen", False)
# поруч із .exe / скриптом лежать presets.json і app.log; ui.html у .exe вбудований
HERE = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
RES = getattr(sys, "_MEIPASS", HERE)
PORT = int(os.environ.get("PORT", 8501))
JOBS = {}
SUB_JOBS = {}
LINK_JOBS = {}
LAUNCH_JOBS = {}


SETTINGS = os.path.join(HERE, "settings.json")      # локальні налаштування (посилання на Google Таблицю)


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa
        return {}


def save_settings(upd):
    cur = load_settings()
    cur.update(upd)
    with open(SETTINGS, "w", encoding="utf-8") as f:
        json.dump(cur, f, ensure_ascii=False, indent=2)
    return cur


def rows_from_xlsx(data):
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        f.write(data)
    try:
        rows = cf.read_rows(f.name, None)
    finally:
        os.remove(f.name)
    for r in rows:
        r["target"] = cf.target_url(r["page"], r["folder"])
    return rows


def load_presets():
    try:
        with open(os.path.join(HERE, "presets.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def load_guesses():
    """Типові підпапки для пошуку на сайті — мови та локалі з presets.json."""
    out = []
    for v in load_presets().values():
        for k in ("lang", "locale"):
            if isinstance(v, dict) and v.get(k):
                out.append(str(v[k]).lower())
    return out


def build_rows(d):
    """Форма 'Нова задача' -> два рядки в тому ж форматі, що й у таблиці."""
    domain = d["domain"].strip().lower().replace("https://", "").replace("http://", "").strip("/")
    folder = d["folder"].strip().strip("/")
    root = "https://" + domain
    folder_url = f"{root}/{folder}/"
    alts = [(d["lang"].strip(), root), (d["locale"].strip(), folder_url)]
    if d.get("third_lang", "").strip():
        alts.append((d["third_lang"].strip(), folder_url if d.get("third_target") == "folder" else root))
    typ = d["type"]
    old = d.get("old_folder", "").strip().strip("/")
    page2 = f"{root}/{old}/" if typ == "зміна папки" and old else root
    base = dict(task=d.get("task", "").strip() or "—", type=typ, domain=domain,
                canonical=folder_url, alternates=[list(a) for a in alts])
    return [dict(base, row="нова", page=root, folder=""),
            dict(base, row="нова", page=page2, folder=folder)]


def ser(results):
    out = []
    for r, res, level, issues in results:
        out.append(dict(r=r, res=res, level=level, issues=[list(i) for i in issues]))
    return out


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))

    def do_GET(self):
        u = urlsplit(self.path)
        q = parse_qs(u.query)
        if u.path == "/":
            with open(os.path.join(RES, "ui.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if u.path in ("/sub", "/sub/"):
            with open(os.path.join(RES, "subfolders.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if u.path == "/api/sub/job":
            j = SUB_JOBS.get(q.get("id", [""])[0])
            if not j:
                return self._send(404, {"error": "unknown job"})
            out = {"state": j["state"], "done": j["done"], "total": j["total"], "error": j.get("error")}
            if j["state"] == "done":
                out["results"] = j["results"]
            return self._send(200, out)
        if u.path == "/api/sub/report":
            j = SUB_JOBS.get(q.get("id", [""])[0])
            if not j or j["state"] != "done":
                return self._send(404, {"error": "no report"})
            tmp = os.path.join(tempfile.gettempdir(), f"subfolders_{uuid.uuid4().hex}.xlsx")
            if j.get("mode") == "pages":
                sf.write_pages_report(j["results"], tmp)
            else:
                sf.write_report(j["results"], j["parsed"], tmp)
            with open(tmp, "rb") as f:
                data = f.read()
            os.remove(tmp)
            return self._send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                              {"Content-Disposition": 'attachment; filename="%s.xlsx"'
                               % ("pages" if j.get("mode") == "pages" else "subfolders")})
        if u.path in ("/rank", "/rank/"):
            with open(os.path.join(RES, "rank.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if u.path in ("/launch", "/launch/"):
            with open(os.path.join(RES, "launch.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if u.path == "/api/launch/job":
            j = LAUNCH_JOBS.get(q.get("id", [""])[0])
            if not j:
                return self._send(404, {"error": "unknown job"})
            out = {"state": j["state"], "done": j["done"], "total": j["total"], "error": j.get("error")}
            if j["state"] == "done":
                out["results"] = j["results"]
            return self._send(200, out)
        if u.path == "/api/launch/report":
            j = LAUNCH_JOBS.get(q.get("id", [""])[0])
            if not j or j["state"] != "done":
                return self._send(404, {"error": "no report"})
            tmp = os.path.join(tempfile.gettempdir(), f"launch_{uuid.uuid4().hex}.xlsx")
            ln.write_report(j["results"], tmp)
            with open(tmp, "rb") as f:
                data = f.read()
            os.remove(tmp)
            return self._send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                              {"Content-Disposition": 'attachment; filename="launch.xlsx"'})
        if u.path in ("/links", "/links/"):
            with open(os.path.join(RES, "links.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if u.path == "/api/links/job":
            j = LINK_JOBS.get(q.get("id", [""])[0])
            if not j:
                return self._send(404, {"error": "unknown job"})
            out = {"state": j["state"], "done": j["done"], "total": j["total"], "error": j.get("error")}
            if j["state"] == "done":
                out["results"] = j["results"]
            return self._send(200, out)
        if u.path == "/api/links/report":
            j = LINK_JOBS.get(q.get("id", [""])[0])
            if not j or j["state"] != "done":
                return self._send(404, {"error": "no report"})
            tmp = os.path.join(tempfile.gettempdir(), f"links_{uuid.uuid4().hex}.xlsx")
            lc.write_report(j["results"], tmp)
            with open(tmp, "rb") as f:
                data = f.read()
            os.remove(tmp)
            return self._send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                              {"Content-Disposition": 'attachment; filename="links.xlsx"'})
        if u.path == "/rank/bookmarklet.txt":
            with open(os.path.join(RES, "rank-bookmarklet.txt"), "rb") as f:
                return self._send(200, f.read(), "text/plain; charset=utf-8", {"Cache-Control": "no-store"})
        if u.path == "/api/settings":
            return self._send(200, load_settings())
        if u.path == "/api/presets":
            return self._send(200, load_presets())
        if u.path == "/api/job":
            j = JOBS.get(q.get("id", [""])[0])
            if not j:
                return self._send(404, {"error": "unknown job"})
            out = {"state": j["state"], "done": j["done"], "total": j["total"], "error": j.get("error")}
            if j["state"] == "done":
                out["results"] = ser(j["results"])
            return self._send(200, out)
        if u.path == "/api/report":
            j = JOBS.get(q.get("id", [""])[0])
            if not j or j["state"] != "done":
                return self._send(404, {"error": "no report"})
            tmp = os.path.join(tempfile.gettempdir(), f"report_{uuid.uuid4().hex}.xlsx")
            cf.write_report(j["results"], tmp)
            with open(tmp, "rb") as f:
                data = f.read()
            os.remove(tmp)
            return self._send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                              {"Content-Disposition": 'attachment; filename="report.xlsx"'})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urlsplit(self.path)
        try:
            if u.path == "/api/launch/parse":
                try:
                    return self._send(200, {"rows": ln.read_rows(self._body())})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                except Exception as e:  # noqa
                    return self._send(400, {"error": f"Не вдалося прочитати файл: {type(e).__name__}"})
            if u.path == "/api/parse":
                try:
                    return self._send(200, {"rows": rows_from_xlsx(self._body())})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            d = json.loads(self._body() or b"{}")
            if u.path == "/api/settings":
                return self._send(200, save_settings({k: d[k] for k in ("gsheet_url", "source") if k in d}))
            if u.path == "/api/gsheet":
                link = (d.get("url") or "").strip()
                try:
                    rows = rows_from_xlsx(cf.download_gsheet(link))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                save_settings({"gsheet_url": link, "source": "gsheet"})
                return self._send(200, {"rows": rows})
            if u.path == "/api/quit":
                self._send(200, {"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if u.path == "/api/new":
                rows = build_rows(d)
                for r in rows:
                    r["target"] = cf.target_url(r["page"], r["folder"])
                return self._send(200, {"rows": rows})
            if u.path == "/api/sub/preview":
                if d.get("mode") == "pages":
                    return self._send(200, sf.parse_pages(d.get("text", "")))
                return self._send(200, sf.parse_input(d.get("text", ""), d.get("folders", "")))
            if u.path == "/api/sub/start" and d.get("mode") == "pages":
                parsed = sf.parse_pages(d.get("text", ""))
                if not parsed["urls"]:
                    return self._send(400, {"error": "У списку немає жодного коректного URL"})
                jid = uuid.uuid4().hex
                job = SUB_JOBS[jid] = {"state": "running", "done": 0, "total": len(parsed["urls"]),
                                       "parsed": parsed, "mode": "pages"}

                def pages_work():
                    try:
                        def prog(done, total):
                            job["done"], job["total"] = done, total
                        job["results"] = sf.run_pages(parsed, d.get("opts"), progress=prog)
                        job["state"] = "done"
                    except Exception as e:  # noqa
                        job["state"], job["error"] = "error", f"{type(e).__name__}: {e}"
                threading.Thread(target=pages_work, daemon=True).start()
                return self._send(200, {"id": jid})
            if u.path == "/api/sub/start":
                parsed = sf.parse_input(d.get("text", ""), d.get("folders", ""))
                if not (parsed["targets"] or parsed["bare"] or parsed["nofolder"]):
                    return self._send(400, {"error": "У списку немає жодного коректного URL чи домену"})
                jid = uuid.uuid4().hex
                job = SUB_JOBS[jid] = {"state": "running", "done": 0, "total": 0, "parsed": parsed}

                def sub_work():
                    try:
                        def prog(done, total):
                            job["done"], job["total"] = done, total
                        job["results"] = sf.run(parsed, d.get("opts"), guesses=load_guesses(),
                                                extra=d.get("extra", ""), progress=prog)
                        job["state"] = "done"
                    except Exception as e:  # noqa
                        job["state"], job["error"] = "error", f"{type(e).__name__}: {e}"
                threading.Thread(target=sub_work, daemon=True).start()
                return self._send(200, {"id": jid})
            if u.path == "/api/launch/gsheet":
                link = (d.get("url") or "").strip()
                try:
                    rows = ln.read_rows(cf.download_gsheet(link))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                save_settings({"launch_url": link})
                return self._send(200, {"rows": rows})
            if u.path == "/api/launch/start":
                rows = d.get("rows") or []
                if not rows:
                    return self._send(400, {"error": "Немає сторінок для перевірки"})
                jid = uuid.uuid4().hex
                job = LAUNCH_JOBS[jid] = {"state": "running", "done": 0, "total": len(rows)}

                def launch_work():
                    try:
                        def prog(done, total):
                            job["done"], job["total"] = done, total
                        job["results"] = ln.run(rows, d.get("opts"), progress=prog)
                        job["state"] = "done"
                    except Exception as e:  # noqa
                        job["state"], job["error"] = "error", f"{type(e).__name__}: {e}"
                threading.Thread(target=launch_work, daemon=True).start()
                return self._send(200, {"id": jid})
            if u.path == "/api/links/sheets":
                link = (d.get("url") or "").strip()
                try:
                    data = cf.download_gsheet(link)
                    return self._send(200, {"sheets": lc.list_sheets(data)})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if u.path == "/api/links/start":
                try:
                    if d.get("mode") == "paste":
                        target = (d.get("target") or "").strip()
                        if not target:
                            return self._send(400, {"error": "Не вказано URL, який шукати"})
                        rows = lc.rows_from_text(d.get("text", ""), target, d.get("anchor", ""))
                    else:
                        data = cf.download_gsheet((d.get("url") or "").strip())
                        rows = lc.rows_from_xlsx(data, d.get("sheet") or "",
                                                 d.get("url_col") or "A", d.get("anchor_col") or "B",
                                                 d.get("donor_col") or "D", int(d.get("first_row") or 2))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                except Exception as e:  # noqa
                    return self._send(400, {"error": f"{type(e).__name__}: {e}"})
                if not rows:
                    return self._send(400, {"error": "У джерелі немає донорів (http…) для перевірки"})
                jid = uuid.uuid4().hex
                job = LINK_JOBS[jid] = {"state": "running", "done": 0, "total": len(rows)}

                def links_work():
                    try:
                        def prog(done, total):
                            job["done"], job["total"] = done, total
                        job["results"] = lc.run(rows, d.get("opts"), progress=prog)
                        job["state"] = "done"
                    except Exception as e:  # noqa
                        job["state"], job["error"] = "error", f"{type(e).__name__}: {e}"
                threading.Thread(target=links_work, daemon=True).start()
                return self._send(200, {"id": jid})
            if u.path == "/api/start":
                rows = d["rows"]
                jid = uuid.uuid4().hex
                job = JOBS[jid] = {"state": "running", "done": 0, "total": 0}

                def work():
                    try:
                        def prog(done, total):
                            job["done"], job["total"] = done, total
                        job["results"] = cf.run_checks(rows, d.get("opts"), prog)
                        job["state"] = "done"
                    except Exception as e:  # noqa
                        job["state"], job["error"] = "error", f"{type(e).__name__}: {e}"
                threading.Thread(target=work, daemon=True).start()
                return self._send(200, {"id": jid})
            self._send(404, {"error": "not found"})
        except Exception as e:  # noqa
            self._send(400, {"error": f"{type(e).__name__}: {e}"})


def port_busy(port):
    with socket.socket() as sk:
        sk.settimeout(0.5)
        return sk.connect_ex(("127.0.0.1", port)) == 0


def say(msg):
    if sys.stdout:  # у режимі без консолі (.pyw / .exe) stdout = None
        print(msg)


def main():
    url = f"http://127.0.0.1:{PORT}"
    if port_busy(PORT):            # уже запущено — просто відкриваємо вкладку
        webbrowser.open(url)
        return
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except Exception as e:  # noqa
        with open(os.path.join(HERE, "app.log"), "a", encoding="utf-8") as f:
            f.write(f"Не вдалося запустити сервер: {e}\n")
        raise
    say(f"Інтерфейс: {url}   (Ctrl+C — зупинити)")
    if not os.environ.get("NO_BROWSER"):
        threading.Timer(0.7, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
