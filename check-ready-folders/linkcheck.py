# -*- coding: utf-8 -*-
"""
Перевірка посилань на донорах.

Для кожного рядка: відкриває сторінку-донора і перевіряє, чи стоїть на ній
посилання на потрібний URL та чи збігається анкор (текст посилання).

Статуси:
    "Є"              — посилання на URL знайдено, анкор збігається (або збіг анкора не вимагається)
    "Інший анкор"    — посилання на URL є, але текст посилання інший
    "Немає"          — посилання на URL на сторінці нема
    "ERROR: …"       — сторінку не вдалося відкрити

Залежності: requests, openpyxl (парсер HTML — стандартна бібліотека).
"""
import io
import re
import ssl
import threading
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from types import SimpleNamespace

import openpyxl
import requests

try:
    from urllib3.util.ssl_ import create_urllib3_context
except Exception:  # noqa
    from requests.packages.urllib3.util.ssl_ import create_urllib3_context


class _LegacyAdapter(requests.adapters.HTTPAdapter):
    """З'єднання зі «слабкими» SSL-сайтами (старий TLS, короткий DH-ключ,
    legacy renegotiation) — як кнопка «Continue to site» у браузері."""

    def _ctx(self):
        ctx = create_urllib3_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        try:
            ctx.minimum_version = ssl.TLSVersion.TLSv1
        except Exception:  # noqa
            pass
        try:
            ctx.set_ciphers("DEFAULT@SECLEVEL=0")
        except ssl.SSLError:
            pass
        for opt in ("OP_LEGACY_SERVER_CONNECT", "OP_ALLOW_UNSAFE_LEGACY_RENEGOTIATION"):
            ctx.options |= getattr(ssl, opt, 0)
        return ctx

    def init_poolmanager(self, *a, **k):
        k["ssl_context"] = self._ctx()
        return super().init_poolmanager(*a, **k)

    def proxy_manager_for(self, *a, **k):
        k["ssl_context"] = self._ctx()
        return super().proxy_manager_for(*a, **k)

DEFAULTS = {
    "workers": 15,
    "timeout": 20,
    "verify": False,
    "match_domain": False,   # True — зараховувати будь-яке посилання на той самий домен
    "need_anchor": True,     # True — вимагати збіг анкора
    "ua": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
}


# ───────────────────────── нормалізація ─────────────────────────
def norm_url(u):
    u = (u or "").strip().lower()
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^www\.", "", u)
    u = u.split("#")[0].split("?")[0]
    return u.rstrip("/")


def norm_text(t):
    return re.sub(r"\s+", " ", (t or "")).strip().lower()


def looks_like_host(s):
    """Домен або URL: є крапка і немає пробілів усередині."""
    s = (s or "").strip()
    return bool(s) and " " not in s and "." in s


def ensure_scheme(u):
    u = (u or "").strip()
    return u if re.match(r"^https?://", u, re.I) else "https://" + u


# ───────────────────────── парсер <a> з текстом ─────────────────────────
class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchors = []   # [{href, text}]
        self._stack = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = ""
            for k, v in attrs:
                if k == "href":
                    href = v or ""
            a = {"href": href, "text": ""}
            self.anchors.append(a)
            self._stack.append(a)

    def handle_data(self, data):
        if self._stack:
            self._stack[-1]["text"] += data

    def handle_endtag(self, tag):
        if tag == "a" and self._stack:
            self._stack.pop()


# ───────────────────────── читання адрес ─────────────────────────
def _col_to_index(letter):
    letter = (letter or "").strip().upper()
    idx = 0
    for ch in letter:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1  # 0-based


def list_sheets(xlsx_bytes):
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    return wb.sheetnames


def rows_from_xlsx(xlsx_bytes, sheet, url_col, anchor_col, donor_col, first_row=2):
    """-> список dict(row, url, anchor, donor). Рядки без донора-URL пропускаються."""
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    ui, ai, di = _col_to_index(url_col), _col_to_index(anchor_col), _col_to_index(donor_col)
    out = []
    for n, row in enumerate(ws.iter_rows(min_row=1, values_only=True), start=1):
        if n < first_row:
            continue

        def cell(i):
            return "" if i >= len(row) or row[i] is None else str(row[i]).strip()

        donor = cell(di)
        if not looks_like_host(donor):
            continue
        out.append({"row": n, "url": cell(ui), "anchor": cell(ai), "donor": donor})
    return out


def rows_from_text(text, target_url, anchor):
    """Швидкий режим: список донорів (по одному на рядок) під один URL/анкор."""
    out = []
    for i, line in enumerate(text.splitlines(), start=1):
        s = line.strip()
        if looks_like_host(s):
            out.append({"row": i, "url": target_url, "anchor": anchor, "donor": s})
    return out


# ───────────────────────── перевірка ─────────────────────────
def _fetch(donor, session, legacy, o):
    """Відкриває донора. https → (при SSL-помилці) legacy-SSL → http."""
    bare = donor.strip()
    had_scheme = bool(re.match(r"^https?://", bare, re.I))
    url = ensure_scheme(bare)
    try:
        return session.get(url, timeout=o.timeout, allow_redirects=True)
    except requests.exceptions.SSLError:
        # «слабкий» SSL — повторюємо через legacy-адаптер (як Continue to site)
        try:
            return legacy.get(url, timeout=o.timeout, allow_redirects=True)
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError):
            if not had_scheme:
                return session.get("http://" + bare, timeout=o.timeout, allow_redirects=True)
            raise
    except requests.exceptions.ConnectionError:
        if not had_scheme:
            return session.get("http://" + bare, timeout=o.timeout, allow_redirects=True)
        raise


def _check(donor, target_url, anchor, session, legacy, o):
    try:
        r = _fetch(donor, session, legacy, o)
        if r.status_code != 200:
            return "ERROR", "", f"HTTP {r.status_code}"
        p = AnchorParser()
        p.feed(r.text)

        tn = norm_url(target_url)
        thost = tn.split("/")[0]
        matches = []
        for a in p.anchors:
            hn = norm_url(a["href"])
            if not hn:
                continue
            if hn == tn or (o.match_domain and hn.split("/")[0] == thost and thost):
                matches.append(a)

        if not matches:
            return "Немає", "", ""

        found = (matches[0]["text"].strip() or "—")[:150]
        anc = norm_text(anchor)
        if not anc or not o.need_anchor:
            return "Є", found, ""

        texts = [norm_text(a["text"]) for a in matches]
        if any(t == anc for t in texts):
            return "Є", anchor, ""
        if any(anc in t or (t and t in anc) for t in texts):
            return "Є", found, "анкор частковий збіг"
        return "Інший анкор", found, "лінк є, анкор не збігається"
    except requests.exceptions.SSLError:
        return "ERROR", "", "SSL error"
    except requests.exceptions.Timeout:
        return "ERROR", "", "timeout"
    except requests.exceptions.ConnectionError:
        return "ERROR", "", "connection error"
    except Exception as e:  # noqa
        return "ERROR", "", str(e)[:120]


def run(rows, opts=None, progress=None):
    """
    rows: список dict(row, url, anchor, donor).
    -> список dict(row, donor, url, anchor, status, found_anchor, detail).
    progress(done, total) викликається по ходу.
    """
    o = SimpleNamespace(**{**DEFAULTS, **(opts or {})})
    session = requests.Session()
    session.headers["User-Agent"] = o.ua
    session.verify = o.verify
    if not o.verify:
        requests.packages.urllib3.disable_warnings()

    legacy = requests.Session()
    legacy.headers["User-Agent"] = o.ua
    legacy.verify = False
    legacy.mount("https://", _LegacyAdapter())

    total, done, lock = len(rows), [0], threading.Lock()

    def work(item):
        status, found, detail = _check(item["donor"], item["url"], item["anchor"], session, legacy, o)
        with lock:
            done[0] += 1
            if progress:
                progress(done[0], total)
        return {"row": item["row"], "donor": item["donor"], "url": item["url"],
                "anchor": item["anchor"], "status": status,
                "found_anchor": found, "detail": detail}

    with ThreadPoolExecutor(max_workers=o.workers) as ex:
        return list(ex.map(work, rows))


# ───────────────────────── звіт xlsx ─────────────────────────
def write_report(results, path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "links"
    ws.append(["рядок", "Донор", "URL", "Анкор", "Статус", "Знайдений анкор", "деталь"])
    for r in results:
        ws.append([r["row"], r["donor"], r["url"], r["anchor"],
                   r["status"], r["found_anchor"], r["detail"]])
    wb.save(path)
