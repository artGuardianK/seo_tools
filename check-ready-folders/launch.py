# -*- coding: utf-8 -*-
"""
Перевірка запуску сайту за таблицею ТЗ (кожен рядок — одна сторінка: Domain + URL).

3) Як у Screaming Frog: HTTP 200 без редіректу, Indexable (noindex, robots.txt, canonical на себе),
   Title / Description / H1 — точно як у ТЗ.
4) Код: html lang і hreflang відповідають «lang/alternate hreflang», URL у мікророзмітці
   (JSON-LD, microdata) — на цьому домені й https, priceCurrency.
Додатково (WARN): посилання «Link на кнопки» на сторінці, пункт меню з головної, дисклеймери.

Лише стандартна бібліотека + requests, openpyxl. Сумісно з Python 3.8+.
"""
import html
import io
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests

DEFAULTS = {"workers": 6, "timeout": 20, "verify": True,
            "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36"}

# назва поля -> як колонка називається в ТЗ (порівняння без регістру й пробілів на краях; «*» = початок назви)
COLS = {
    "task": "№", "status": "Статус", "domain": "Domain", "lang": "lang/alternate hreflang", "path": "URL",
    "title": "Title", "desc": "Description", "h1": "H1", "currency": "priceCurrency",
    "link": "Link на кнопки", "menu": "Назва у меню навігації*", "disc_h": "Текст дісклаймера header",
    "disc_f": "Текст дісклаймера в футері", "crumbs": "ХК", "btn": "Текст кнопки",
}
NEED = ("domain", "path", "title")
MICRO_KEYS = {"url", "@id", "item", "mainEntityOfPage", "logo"}


# ----------------------------------------------------------------------------
# Таблиця ТЗ
# ----------------------------------------------------------------------------
def _hkey(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def _map_header(row):
    idx = {}
    heads = [_hkey(c) for c in row]
    for k, name in COLS.items():
        want = _hkey(name.rstrip("*"))
        for i, h in enumerate(heads):
            if (h == want) or (name.endswith("*") and h.startswith(want)):
                idx[k] = i
                break
    return idx


def read_rows(xlsx_bytes):
    """xlsx (файл або вивантаження Google Таблиці) -> список сторінок."""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        try:
            head = next(rows)
        except StopIteration:
            continue
        idx = _map_header(head)
        if not all(k in idx for k in NEED):
            continue
        out = []
        for n, r in enumerate(rows, start=2):
            def v(k):
                i = idx.get(k)
                x = r[i] if i is not None and i < len(r) else None
                return "" if x is None else str(x).strip()
            dom = v("domain").lower()
            dom = re.sub(r"^https?://", "", dom).strip("/")
            if not dom or "." not in dom:
                continue
            path = v("path") or "/"
            url = path if path.startswith("http") else "https://%s/%s" % (dom, path.lstrip("/"))
            task = v("task")
            task = task[:-2] if task.endswith(".0") else task
            out.append({"row": n, "task": task, "status": v("status"), "domain": dom, "path": path, "url": url,
                        "lang": v("lang"), "title": v("title"), "desc": v("desc"), "h1": v("h1"),
                        "currency": v("currency"), "link": v("link"), "menu": v("menu"),
                        "disc_h": v("disc_h"), "disc_f": v("disc_f"), "crumbs": v("crumbs"),
                        "btn": v("btn")})
        return out
    raise ValueError("Не знайдено аркуша з колонками Domain, URL і Title")


# ----------------------------------------------------------------------------
# Розбір сторінки
# ----------------------------------------------------------------------------
class Page(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.lang, self.title, self.desc, self.canonical = "", "", "", ""
        self.robots, self.alts, self.h1, self.anchors, self.jsonld, self.micro = [], [], [], [], [], []
        self._t, self._h1, self._a, self._ld, self._skip = False, None, None, None, 0
        self.nav_anchors, self._nav = [], 0     # посилання всередині <nav> (меню)
        self._text = []

    def handle_starttag(self, tag, attrs):
        a = dict((k.lower(), v or "") for k, v in attrs)
        if tag == "nav":
            self._nav += 1
        if tag == "html" and not self.lang:
            self.lang = a.get("lang", "").strip()
        elif tag == "title" and not self.title:
            self._t = True
        elif tag == "meta":
            n = a.get("name", "").lower()
            if n == "description" and not self.desc:
                self.desc = a.get("content", "")
            elif n in ("robots", "googlebot"):
                self.robots.append(a.get("content", ""))
            if a.get("itemprop") in ("url", "item") and a.get("content"):
                self.micro.append(a["content"])
        elif tag == "link":
            rel = a.get("rel", "").lower().split()
            if "canonical" in rel and not self.canonical:
                self.canonical = a.get("href", "").strip()
            if "alternate" in rel and a.get("hreflang"):
                self.alts.append((a["hreflang"].strip(), a.get("href", "").strip()))
            if a.get("itemprop") in ("url", "item") and a.get("href"):
                self.micro.append(a["href"])
        elif tag == "h1":
            self._h1 = []
        elif tag == "a":
            self._a = [a.get("href", ""), []]
            if a.get("itemprop") in ("url", "item") and a.get("href"):
                self.micro.append(a["href"])
        elif tag == "script":
            if "ld+json" in a.get("type", "").lower():
                self._ld = []
            else:
                self._skip += 1
        elif tag in ("style", "noscript"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._t = False
        elif tag == "h1" and self._h1 is not None:
            self.h1.append(" ".join(self._h1))
            self._h1 = None
        elif tag == "a" and self._a is not None:
            self.anchors.append((self._a[0], " ".join(self._a[1])))
            if self._nav:
                self.nav_anchors.append((self._a[0], " ".join(self._a[1])))
            self._a = None
        elif tag == "nav" and self._nav:
            self._nav -= 1
        elif tag == "script":
            if self._ld is not None:
                self.jsonld.append("".join(self._ld))
                self._ld = None
            elif self._skip:
                self._skip -= 1
        elif tag in ("style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, d):
        if self._ld is not None:
            self._ld.append(d)
            return
        if self._skip:
            return
        if self._t:
            self.title += d
        if self._h1 is not None:
            self._h1.append(d)
        if self._a is not None:
            self._a[1].append(d)
        self._text.append(d)

    @property
    def text(self):
        return norm(" ".join(self._text))


def parse(html_text):
    p = Page()
    try:
        p.feed(html_text or "")
        p.close()
    except Exception:  # noqa — зламана розмітка не валить перевірку
        pass
    return p


def norm(s):
    return re.sub(r"\s+", " ", html.unescape(s or "").replace("\xa0", " ")).strip()


def _empty(v):
    return (v or "").strip() in ("", "-", "—", "–")


def _link_key(u):
    p = urlparse((u or "").strip())
    return (p.netloc.lower().replace("www.", "", 1) + p.path.rstrip("/")) if p.netloc else ""


def _decode_btn(v):
    """Посилання кнопки, сховане в data-атрибуті: як є, base64, або base64 зі зсувом символів (шаблон з data-ray-id)."""
    v = (v or "").strip()
    if v.startswith("http"):
        return v
    import base64
    try:
        a = base64.b64decode(v + "=" * (-len(v) % 4)).decode("latin-1")
    except Exception:  # noqa
        return ""
    if a.startswith("http"):
        return a
    if a:
        k = ord(a[0]) - ord("h")                 # зсув, при якому рядок починається з «http»
        d = "".join(chr(ord(c) - k) if 0 <= ord(c) - k < 0x110000 else c for c in a)
        if d.startswith("http"):
            return d
    return ""


def button_links(raw_html):
    """URL з data-атрибутів кнопок (data-ray-id, data-href, data-url, data-link…), у т.ч. закодовані."""
    out = []
    for name, v in re.findall(r"""\sdata-([\w-]+)\s*=\s*["']([^"']{8,600})["']""", raw_html or ""):
        if name.lower() in ("src", "srcset", "bg", "lazy-src", "background"):
            continue
        u = _decode_btn(html.unescape(v))
        if u:
            out.append(u)
    return out


def squash(s):
    """Для пошуку тексту на сторінці: без пробілів і регістру (HTML-теги додають зайві пробіли)."""
    return re.sub(r"\s+", "", norm(s)).lower()


def nurl(u):
    p = urlparse(u or "")
    host = p.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    return host + (p.path or "/").rstrip("/").lower()


def same_host(a, b):
    a, b = (a or "").lower(), (b or "").lower()
    return a.replace("www.", "", 1) == b.replace("www.", "", 1)


def _json_urls(obj, out, key=None):
    if isinstance(obj, dict):
        for k, v in obj.items():
            _json_urls(v, out, k)
    elif isinstance(obj, list):
        for v in obj:
            _json_urls(v, out, key)
    elif isinstance(obj, str) and key in MICRO_KEYS and (obj.startswith("http") or obj.startswith("/")):
        out.append((key, obj))


def _json_currency(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "priceCurrency" and isinstance(v, str):
                out.append(v)
            else:
                _json_currency(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _json_currency(v, out)


# ----------------------------------------------------------------------------
# Перевірка
# ----------------------------------------------------------------------------
def _get(url, o):
    try:
        r = requests.get(url, headers={"User-Agent": o["ua"]}, timeout=o["timeout"], verify=o["verify"],
                         allow_redirects=True)
    except requests.RequestException as e:
        return e
    if "charset" not in r.headers.get("Content-Type", "").lower():
        m = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", r.content[:4096], re.I)
        r.encoding = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    return r


def _err(e):
    if isinstance(e, requests.exceptions.SSLError):
        return "помилка SSL-сертифіката"
    if isinstance(e, requests.exceptions.Timeout):
        return "таймаут"
    if isinstance(e, requests.exceptions.ConnectionError):
        return "немає з'єднання (домен не відповідає або потрібен VPN)"
    return str(e)[:120]


def nav_check(t, home, dom_paths, add):
    """Зайві пункти меню на головній: внутрішні посилання в <nav>, яких немає серед сторінок ТЗ."""
    if home is None:
        add("WARN", "Зайві пункти меню", "лише сторінки з ТЗ", "головна не відкрилась — перевірку пропущено")
        return
    if not home["nav"]:
        add("WARN", "Зайві пункти меню", "лише сторінки з ТЗ", "меню (<nav>) на головній не знайдено — перевірку пропущено")
        return
    seen, extra, total = set(), [], 0
    for u, txt in home["nav"]:
        pu = urlparse(u)
        if not same_host(pu.netloc, t["domain"]) or (pu.path or "/") == "/" or re.search(r"\.(xml|pdf|jpg|png|webp)$", pu.path):
            continue
        k = nurl(u)
        if k in seen:
            continue
        seen.add(k)
        total += 1
        if k not in dom_paths:
            extra.append("%s «%s»" % (pu.path, norm(txt)) if norm(txt) else pu.path)
    exp = "лише сторінки з ТЗ (%d)" % len(dom_paths)
    if extra:
        add("WARN", "Зайві пункти меню", exp, "немає в ТЗ: " + "; ".join(extra))
    else:
        add("OK", "Зайві пункти меню", exp, "усі %d пункти меню є в ТЗ" % total)


def check_page(t, fetch, robots_for, home_anchors, home=None, dom_paths=None):
    """t — рядок ТЗ; повертає dict з checks [[рівень, назва, очікується, на сайті]] і level."""
    res = {"t": t, "checks": [], "level": "OK", "status": None, "final": ""}
    ch = res["checks"]

    def add(level, name, exp, got):
        ch.append([level, name, exp, got])

    r = fetch(t["url"])
    if isinstance(r, Exception):
        add("FAIL", "HTTP", "200", "запит не вдався: %s" % _err(r))
        return _done(res)
    res["status"], res["final"] = r.status_code, r.url
    chain = " → ".join(str(h.status_code) for h in r.history)
    if r.history:
        add("FAIL", "HTTP", "200 без редіректу", "%s → %s (%s)" % (chain, r.status_code, r.url))
    elif r.status_code != 200:
        add("FAIL", "HTTP", "200", str(r.status_code))
        return _done(res)
    else:
        add("OK", "HTTP", "200", "200")
    p = parse(r.text)
    me = nurl(r.url)

    # --- Indexability
    why = []
    xr = str(r.headers.get("X-Robots-Tag", ""))
    if "noindex" in xr.lower():
        why.append("noindex у X-Robots-Tag")
    if any("noindex" in x.lower() for x in p.robots):
        why.append("noindex у meta robots")
    rb = robots_for(urlparse(r.url).scheme, urlparse(r.url).netloc)
    if rb:
        rp = RobotFileParser()
        rp.parse(rb.splitlines())
        if not rp.can_fetch("Googlebot", r.url):
            why.append("закрито в robots.txt")
    canon = urljoin(r.url, p.canonical) if p.canonical else ""
    if not canon:
        why.append("немає canonical")
    elif nurl(canon) != me:
        why.append("canonical на інший URL: %s" % canon)
    add("FAIL" if why else "OK", "Indexability", "Indexable", "; ".join(why) or "Indexable")

    # --- Title / Description / H1
    for key, name, got in (("title", "Title", p.title), ("desc", "Description", p.desc)):
        exp = t[key]
        if not exp:
            continue
        g = norm(got)
        if g == norm(exp):
            add("OK", name, exp, g)
        elif g.lower() == norm(exp).lower():
            add("WARN", name, exp, g + "  (відрізняється лише регістр)")
        else:
            add("FAIL", name, exp, g or "немає")
    if t["h1"]:
        h1s = [norm(x) for x in p.h1 if norm(x)]
        if not h1s:
            add("FAIL", "H1", t["h1"], "немає (або H1 — картинка без тексту)")
        elif norm(t["h1"]) in h1s:
            same = len(set(h1s)) == 1
            if len(h1s) == 1:
                add("OK", "H1", t["h1"], h1s[0])
            elif same:                     # шаблон з мобільною і десктопною версією банера
                add("OK", "H1", t["h1"], "%s  (%d однакові H1 у коді: мобільна й десктопна версія)" % (h1s[0], len(h1s)))
            else:
                add("WARN", "H1", t["h1"], "різні H1 на сторінці: " + " | ".join(h1s))
        else:
            add("FAIL", "H1", t["h1"], " | ".join(h1s))

    # --- html lang / hreflang
    if t["lang"]:
        want = t["lang"].strip().lower().replace("_", "-")
        lang = p.lang.strip().lower().replace("_", "-")
        if lang == want:
            add("OK", "html lang", t["lang"], p.lang)
        elif lang and lang == want.split("-")[0]:
            add("WARN", "html lang", t["lang"], "%s (без регіону)" % p.lang)
        else:
            add("FAIL", "html lang", t["lang"], p.lang or "немає")
        alts = [(l.strip().lower().replace("_", "-"), urljoin(r.url, h)) for l, h in p.alts]
        mine = [u for l, u in alts if l == want]
        listed = "; ".join("%s → %s" % (l, u) for l, u in alts) or "немає"
        if not alts:
            add("FAIL", "hreflang", "%s → ця сторінка" % t["lang"], "немає")
        elif not mine:
            add("FAIL", "hreflang", "%s → ця сторінка" % t["lang"], listed)
        elif not any(nurl(u) == me for u in mine):
            add("FAIL", "hreflang", "%s → ця сторінка" % t["lang"], listed)
        else:
            bad = [u for _, u in alts if urlparse(u).scheme != "https"]
            add("WARN" if bad else "OK", "hreflang", "%s → ця сторінка" % t["lang"],
                listed + ("  (не https: %s)" % ", ".join(bad) if bad else ""))

    # --- мікророзмітка
    urls, cur, broken = [], [], 0
    for blob in p.jsonld:
        try:
            data = json.loads(blob.strip())
        except Exception:  # noqa
            broken += 1
            continue
        _json_urls(data, urls)
        _json_currency(data, cur)
    urls += [("itemprop", u) for u in p.micro]
    bad = []
    for k, u in urls:
        a = urljoin(r.url, u)
        pu = urlparse(a)
        if k == "logo" and not same_host(pu.netloc, t["domain"]):
            continue                      # логотип може лежати на CDN
        if pu.scheme != "https" or not same_host(pu.netloc, t["domain"]):
            bad.append("%s: %s" % (k, u))
    if broken:
        add("FAIL", "Мікророзмітка", "валідний JSON-LD", "не розбирається JSON-LD: %d блок(и)" % broken)
    service = _empty(t.get("currency")) and _empty(t.get("btn", "-"))
    if not urls and not broken and service:
        pass                              # службова сторінка (у ТЗ немає ні валюти, ні кнопки)
    elif not urls and not broken:
        add("WARN", "Мікророзмітка", "URL на %s" % t["domain"], "мікророзмітки з URL не знайдено")
    elif bad:
        add("FAIL", "Мікророзмітка", "усі URL на https://%s" % t["domain"], "; ".join(bad[:6]))
    elif urls:
        add("OK", "Мікророзмітка", "усі URL на https://%s" % t["domain"], "%d URL — усі правильні" % len(urls))
    if not _empty(t["currency"]):
        if not cur:
            add("WARN", "priceCurrency", t["currency"], "немає в мікророзмітці")
        elif all(c.upper() == t["currency"].upper() for c in cur):
            add("OK", "priceCurrency", t["currency"], ", ".join(sorted(set(cur))))
        else:
            add("FAIL", "priceCurrency", t["currency"], ", ".join(sorted(set(cur))))

    # --- додатково: кнопки, меню, дисклеймери
    if t["link"] and t["link"].startswith("http") and not _empty(t.get("btn", "+")):
        want = _link_key(t["link"])
        btns = button_links(r.text)                  # справжні кнопки (посилання в data-атрибутах)
        found = [urljoin(r.url, h) for h, _ in p.anchors] + btns
        ext = [u for u in btns if urlparse(u).netloc and not same_host(urlparse(u).netloc, t["domain"])]
        n = sum(1 for u in found if _link_key(u) == want)
        raw = r.text.replace("\\/", "/").count(t["link"].split("?")[0].rstrip("/"))
        if n:
            add("OK", "Link на кнопки", t["link"], "кнопок/посилань з ним: %d" % n)
        elif raw:
            add("OK", "Link на кнопки", t["link"], "є в коді сторінки %d раз(и)" % raw)
        else:
            others = sorted(set(_link_key(u) for u in ext if _link_key(u) != want))
            add("FAIL", "Link на кнопки", t["link"],
                ("кнопки ведуть на інше: " + ", ".join(others[:4])) if others else
                "посилання для кнопки «%s» у коді сторінки немає — кнопка, ймовірно, не працює" % (t.get("btn") or "…"))
    if t["menu"] and t["menu"] not in ("-", "+") and home_anchors is not None and t["path"].strip("/"):
        hit = [norm(txt) for h, txt in home_anchors if nurl(h) == me]
        okm = any(norm(t["menu"]).lower() in x.lower() for x in hit)
        add("OK" if okm else "WARN", "Пункт меню (на головній)", t["menu"],
            ("є: " + " | ".join(x for x in hit if x)) if hit else "немає посилання на цю сторінку з головної")
    if dom_paths is not None:
        nav_check(t, home, dom_paths, add)
    text = squash(p.text)

    def present(part):
        if squash(part) in text:
            return True
        # рядок копірайту: рік часто підставляє скрипт, формат може відрізнятись — досить «copyright» + домен
        if "copyright" in part.lower() or "©" in part:
            return ("copyright" in text or "©" in text) and squash(t["domain"]) in text
        return False

    if t["disc_h"]:
        okh = present(norm(t["disc_h"]))
        add("OK" if okh else "WARN", "Дисклеймер header", t["disc_h"], "є" if okh else "не знайдено на сторінці")
    if t["disc_f"]:
        parts = [norm(x) for x in re.split(r"\n+", t["disc_f"]) if norm(x)]
        miss = [x for x in parts if not present(x)]
        add("WARN" if miss else "OK", "Дисклеймер footer", t["disc_f"],
            "є" if not miss else "не знайдено: " + " | ".join(m[:80] for m in miss))
    return _done(res)


def _done(res):
    lv = [c[0] for c in res["checks"]]
    res["level"] = "FAIL" if "FAIL" in lv else ("WARN" if "WARN" in lv else "OK")
    return res


def run(rows, opts=None, progress=None):
    o = dict(DEFAULTS)
    for k, v in (opts or {}).items():
        if k in o and v not in (None, ""):
            o[k] = v
    o["workers"] = max(1, min(16, int(o["workers"])))
    o["timeout"] = max(3, int(o["timeout"]))
    o["verify"] = bool(o["verify"])
    if not o["verify"]:
        try:
            import urllib3
            urllib3.disable_warnings()
        except Exception:  # noqa
            pass
    lock = threading.Lock()
    cache, robots = {}, {}
    st = {"done": 0}

    def fetch(url):
        with lock:                      # кожен URL завантажується один раз (головна — для меню й сторінки)
            owner = url not in cache
            if owner:
                cache[url] = [threading.Event(), None]
            ev = cache[url]
        if owner:
            ev[1] = _get(url, o)
            ev[0].set()
        else:
            ev[0].wait()
        return ev[1]

    def robots_for(scheme, host):
        key = (scheme, host)
        with lock:
            if key in robots:
                return robots[key]
        rb = _get("%s://%s/robots.txt" % (scheme or "https", host), o)
        val = rb.text if (not isinstance(rb, Exception) and rb.status_code == 200
                          and "<html" not in rb.text[:300].lower()) else None
        with lock:
            robots[key] = val
        return val

    homes = {}

    def home_data(dom):
        if dom not in homes:
            h = fetch("https://%s/" % dom)
            if isinstance(h, Exception) or h.status_code != 200:
                homes[dom] = None
            else:
                hp = parse(h.text)
                homes[dom] = {"anchors": [(urljoin(h.url, a), x) for a, x in hp.anchors],
                              "nav": [(urljoin(h.url, a), x) for a, x in hp.nav_anchors]}
        return homes[dom]

    # сторінки ТЗ по доменах і рядок, до якого чіпляється перевірка меню (головна або перший рядок домену)
    dom_paths, nav_row = {}, {}
    for i, t in enumerate(rows):
        dom_paths.setdefault(t["domain"], set()).add(nurl(t["url"]))
        if t["domain"] not in nav_row or (t["path"].strip("/") == "" and rows[nav_row[t["domain"]]]["path"].strip("/")):
            nav_row[t["domain"]] = i
    pos = {id(t): i for i, t in enumerate(rows)}

    def one(t):
        home = home_data(t["domain"])
        is_nav = nav_row.get(t["domain"]) == pos[id(t)]
        res = check_page(t, fetch, robots_for, home["anchors"] if (home and t["menu"]) else None,
                         home, dom_paths[t["domain"]] if is_nav else None)
        with lock:
            st["done"] += 1
            if progress:
                progress(st["done"], len(rows))
        return res

    with ThreadPoolExecutor(max_workers=o["workers"]) as pool:
        return list(pool.map(one, rows))


def write_report(results, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    fills = {"OK": "DFF5E7", "WARN": "FFF1CC", "FAIL": "FDE4E1"}
    wb = Workbook()
    ws = wb.active
    ws.title = "Перевірка запуску"
    ws.append(["Статус", "№", "Domain", "URL", "HTTP", "Проблеми", "Усі перевірки"])
    for r in results:
        t = r["t"]
        probs = ["%s %s: очікується «%s», на сайті «%s»" % (l, n, e, g) for l, n, e, g in r["checks"] if l != "OK"]
        ws.append([r["level"], t["task"], t["domain"], t["url"], r["status"], "\n".join(probs) or "—",
                   "\n".join("%s %s" % (l, n) for l, n, _, _ in r["checks"])])
        c = ws.cell(row=ws.max_row, column=1)
        c.fill = PatternFill("solid", fgColor=fills.get(r["level"], "FFFFFF"))
        c.font = Font(bold=True)
        for col in (6, 7):
            ws.cell(row=ws.max_row, column=col).alignment = Alignment(wrap_text=True, vertical="top")
    for col, w in zip("ABCDEFG", (9, 8, 26, 46, 7, 90, 30)):
        ws.column_dimensions[col].width = w
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "A2"
    wb.save(path)
