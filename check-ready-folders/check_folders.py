#!/usr/bin/env python3
"""
Перевірка створення / зміни (переносу) папки за чеклистом (xlsx).

Для кожного рядка таблиці скрипт:
  1. обчислює URL сторінки ПІСЛЯ зміни папки (та сама логіка, що у колонці U),
  2. завантажує його,
  3. перевіряє: HTTP 200, canonical == колонка L,
     набір <link rel="alternate" hreflang> == пари (M,N), (O,P), (Q,R),
  4. для "зміна папки" додатково показує, що відбувається зі старим URL (колонка J),
  5. попереджає про підозрілі дані в самій таблиці (напр. canonical без папки з колонки K).

Запуск:
    pip install requests openpyxl
    python check_folders.py чек.xlsx
    python check_folders.py чек.xlsx --task 2878 --out report.xlsx
    python check_folders.py чек.xlsx --domain bananzia-germany.com --verbose
"""
import argparse
import threading
from types import SimpleNamespace
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit

import openpyxl
import requests
from openpyxl.styles import Alignment, Font, PatternFill

HEADERS = {
    "id": "№",
    "type": "Тип задачі",
    "domain": "Домен",
    "page": "Сторінка для роботи",
    "folder": "Folder",
    "canonical": "Canonical",
    "hl": [("hreflang 1", "URL 1"), ("hreflang 2", "URL 2"), ("hreflang 3", "URL 3")],
}

OK, WARN, FAIL = "OK", "WARN", "FAIL"


# ───────────────────────── допоміжні функції ─────────────────────────
def norm_url(u):
    """Нормалізація для порівняння: схема/хост в нижньому регістрі,
    порожній шлях == '/', без fragment. Інший trailing slash НЕ ігнорується."""
    if not u:
        return ""
    p = urlsplit(u.strip())
    path = p.path or "/"
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), path, p.query, ""))


def target_url(page, folder):
    """Та сама логіка, що у формулі колонки U (Google Sheets)."""
    page = (page or "").strip()
    folder = (folder or "").strip()
    if not folder:
        return page
    if re.match(r"^https?://[^/]+/[^/]+/$", page):          # є одна папка -> замінюємо
        return re.sub(r"/[^/]+/$", "/" + folder + "/", page)
    if re.match(r"^https?://[^/]+/$", page):                 # корінь зі слешем
        return page + folder + "/"
    return page.rstrip("/") + "/" + folder + "/"             # інше (в т.ч. корінь без слеша)


class HeadParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.canonicals, self.alternates, self.robots = [], [], []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "link":
            rel = a.get("rel", "").lower().split()
            if "canonical" in rel:
                self.canonicals.append(a.get("href", "").strip())
            if "alternate" in rel and "hreflang" in a:
                self.alternates.append((a["hreflang"].strip(), a.get("href", "").strip()))
        elif tag == "meta" and a.get("name", "").lower() == "robots":
            self.robots.append(a.get("content", ""))


def fetch(url, session, timeout, retries):
    last = None
    for _ in range(retries + 1):
        try:
            r = session.get(url, timeout=timeout, allow_redirects=True)
            chain = [(h.status_code, h.url) for h in r.history]
            return {"status": r.status_code, "final": r.url, "chain": chain, "html": r.text, "error": None}
        except requests.RequestException as e:
            last = f"{type(e).__name__}: {e}"
    return {"status": None, "final": None, "chain": [], "html": "", "error": last}


def probe_old(url, session, timeout):
    """Що відбувається зі старим URL: без слідування редіректам."""
    try:
        r = session.get(url, timeout=timeout, allow_redirects=False)
        loc = r.headers.get("Location", "")
        return f"{r.status_code}" + (f" -> {loc}" if loc else "")
    except requests.RequestException as e:
        return f"error: {type(e).__name__}"


# ───────────────────────── Google Таблиця за посиланням ─────────────────────────
GSHEET_HELP = ("Google не віддав таблицю. Відкрийте доступ: «Налаштування доступу» → «Усі, хто має посилання» → "
               "«Читач» (або «Файл» → «Поділитися» → «Опублікувати в інтернеті»), і спробуйте ще раз.")


def gsheet_export_url(link):
    """Посилання на Google Таблицю -> URL вивантаження xlsx."""
    link = (link or "").strip()
    m = re.search(r"docs\.google\.com/spreadsheets/d/e/([\w-]+)", link)       # опублікована
    if m:
        return f"https://docs.google.com/spreadsheets/d/e/{m.group(1)}/pub?output=xlsx"
    m = re.search(r"docs\.google\.com/spreadsheets/d/([\w-]+)", link)
    if m:
        return f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=xlsx"
    raise ValueError("Це не схоже на посилання на Google Таблицю (очікується docs.google.com/spreadsheets/d/…)")


def download_gsheet(link, timeout=30):
    url = gsheet_export_url(link)
    try:
        r = requests.get(url, timeout=timeout, allow_redirects=True,
                         headers={"User-Agent": "Mozilla/5.0 (compatible; folder-check/1.0)"})
    except requests.RequestException as e:
        raise ValueError(f"Не вдалося завантажити Google Таблицю: {type(e).__name__}") from None
    if r.status_code in (401, 403, 404) or not r.content.startswith(b"PK"):
        raise ValueError(GSHEET_HELP + (f" (HTTP {r.status_code})" if r.status_code != 200 else ""))
    return r.content


# ───────────────────────── читання таблиці ─────────────────────────
def _need_cols():
    need = [HEADERS[k] for k in ("id", "type", "domain", "page", "folder", "canonical")]
    return need + [x for pair in HEADERS["hl"] for x in pair]


def read_rows(path, sheet):
    """Без назви аркуша береться перший аркуш, на якому є всі потрібні колонки
    (Google Таблиця вивантажується всією книгою)."""
    wb = openpyxl.load_workbook(path, data_only=True)
    need = _need_cols()

    def head_of(w):
        first = list(w.iter_rows(max_row=1))
        return {str(c.value).strip(): i for i, c in enumerate(first[0]) if c.value} if first else {}

    if sheet:
        ws = wb[sheet]
    else:
        ws = next((w for w in wb.worksheets if all(h in head_of(w) for h in need)), wb.worksheets[0])
    head = head_of(ws)
    missing = [h for h in need if h not in head]
    if missing:
        raise ValueError(f"У таблиці немає колонок: {missing}"
                         + ("" if sheet else f" (переглянуто аркуші: {', '.join(w.title for w in wb.worksheets)})"))

    def val(row, name):
        v = row[head[name]]
        return "" if v is None else str(v).strip()

    rows = []
    for n, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        tid = val(row, HEADERS["id"])
        tid = tid[:-2] if tid.endswith(".0") else tid
        exp = []
        for lang_col, url_col in HEADERS["hl"]:
            lang, url = val(row, lang_col), val(row, url_col)
            if lang and url:
                exp.append((lang, url))
        rows.append({
            "row": n, "task": tid, "type": val(row, HEADERS["type"]),
            "domain": val(row, HEADERS["domain"]), "page": val(row, HEADERS["page"]),
            "folder": val(row, HEADERS["folder"]), "canonical": val(row, HEADERS["canonical"]),
            "alternates": exp,
        })
    return rows


# ───────────────────────── перевірки ─────────────────────────
def _bare_host(h):
    h = (h or "").strip().lower()
    h = re.sub(r"^[a-z]+://", "", h).split("/")[0]
    return h[4:] if h.startswith("www.") else h


def cross_domain(r):
    """Якщо canonical і всі hreflang у ТЗ ведуть на ОДИН інший домен (дроп / підклейка) — цей домен,
    інакше None. Такий сетап свідомий, тож не вважається помилкою в таблиці."""
    own = _bare_host(r["domain"])
    hosts = {_bare_host(urlsplit(u).netloc) for u in [r["canonical"]] + [u for _, u in r["alternates"]] if u}
    hosts.discard("")
    if len(hosts) == 1 and own not in hosts:
        return hosts.pop()
    return None


def sheet_sanity(r):
    """Підозрілі місця в самій таблиці (не на сайті)."""
    w = []
    if r["folder"]:
        want = f"/{r['folder']}/"
        if not urlsplit(r["canonical"]).path.endswith(want):
            w.append(f"canonical в таблиці не закінчується на {want}")
        for lang, url in r["alternates"]:
            p = urlsplit(url).path
            if p not in ("", "/") and not p.endswith("/"):
                w.append(f"hreflang {lang}: URL без слеша в кінці ({url})")
    if urlsplit(r["canonical"]).path not in ("", "/") and not r["canonical"].endswith("/"):
        w.append("canonical без слеша в кінці")
    own = _bare_host(r["domain"])
    tag_urls = [r["canonical"]] + [u for _, u in r["alternates"]]
    foreign = [u for u in tag_urls if _bare_host(urlsplit(u).netloc) != own]
    if foreign and cross_domain(r) is None:      # змішані хости — схоже на помилку в ТЗ
        w.append("інший хост у: " + ", ".join(dict.fromkeys(foreign)))
    langs = [l.lower() for l, _ in r["alternates"]]
    if len(langs) != len(set(langs)):
        w.append("повторюється hreflang у таблиці")
    return w


def check_row(r, page, args, session):
    issues = []  # (level, text)
    res = {"url": page["url"]}
    f = page["fetch"]

    # 1. доступність
    if f["error"]:
        issues.append((FAIL, f"сторінка не завантажилась: {f['error']}"))
        return res, issues
    res["status"] = f["status"]
    if f["status"] != 200:
        issues.append((FAIL, f"HTTP {f['status']} (очікується 200)"))
        return res, issues
    if f["chain"]:
        chain = " → ".join(f"{c}" for c, _ in f["chain"])
        if norm_url(f["final"]) != norm_url(page["url"]):
            issues.append((FAIL, f"редірект {chain} на {f['final']} (очікувався {page['url']})"))
        else:
            issues.append((WARN, f"є редірект ({chain}) на той самий URL"))

    p = HeadParser()
    p.feed(f["html"])

    # 2. canonical
    exp_c = norm_url(r["canonical"])
    if not p.canonicals:
        issues.append((FAIL, "canonical відсутній"))
    else:
        if len(p.canonicals) > 1:
            issues.append((FAIL, f"canonical більше одного ({len(p.canonicals)}): {p.canonicals}"))
        got = [norm_url(urljoin_safe(page["url"], c)) for c in p.canonicals]
        if exp_c not in got:
            issues.append((FAIL, f"canonical: є {p.canonicals[0]!r}, очікується {r['canonical']!r}"))
    res["canonical"] = p.canonicals[0] if p.canonicals else ""

    # 3. hreflang
    exp = {(l.lower(), norm_url(u)) for l, u in r["alternates"]}
    got_list = [(l.lower(), norm_url(urljoin_safe(page["url"], u))) for l, u in p.alternates]
    got = set(got_list)
    dup = sorted({x for x in got_list if got_list.count(x) > 1})
    if dup:
        issues.append((FAIL, f"дублі hreflang: {dup}"))
    by_lang = {}
    for l, u in got_list:
        by_lang.setdefault(l, set()).add(u)
    for l, us in by_lang.items():
        if len(us) > 1:
            issues.append((FAIL, f"hreflang={l} веде на різні URL: {sorted(us)}"))
    for l, u in sorted(exp - got):
        actual = sorted(by_lang.get(l, []))
        if actual:
            issues.append((FAIL, f"hreflang {l}: є {actual}, очікується {u}"))
        else:
            issues.append((FAIL, f"hreflang {l} відсутній (очікується {u})"))
    for l, u in sorted(got - exp):
        if l not in {x for x, _ in exp}:
            issues.append((FAIL, f"зайвий hreflang {l} → {u}"))
    res["hreflang"] = "; ".join(f"{l}={u}" for l, u in got_list)

    if args.check_robots and any("noindex" in x.lower() for x in p.robots):
        issues.append((FAIL, "meta robots містить noindex"))
    return res, issues


def check_delete_row(r, f):
    """«Видалити папку»: сторінка має віддавати 404/410 (або редіректити кудись)."""
    res = {"url": r["target"], "status": f["status"], "canonical": "", "hreflang": "", "old": "", "cross": "",
           "del_row": True, "note": ""}
    issues = []
    if f["error"]:
        issues.append((FAIL, f"сторінка не завантажилась: {f['error']}"))
    elif f["status"] in (404, 410) and not f["chain"]:
        res["note"] = f"🗑 папку видалено ({f['status']})"
    elif f["chain"]:
        res["note"] = f"↪ папка редіректить ({f['chain'][0][0]}) на {f['final']}" + \
            (f", там HTTP {f['status']}" if f["status"] != 200 else "")
    elif f["status"] == 200:
        issues.append((FAIL, "папку не видалено: сторінка досі відкривається (HTTP 200), очікується 404/410"))
    else:
        issues.append((WARN, f"сторінка віддає HTTP {f['status']} (очікується 404/410)"))
    return res, issues


def check_old_row(r, f, new):
    """Стара адреса після зміни папки: очікується, що її видалено (404/410) або вона редіректить на нову."""
    res = {"url": r["target"], "status": f["status"], "canonical": "", "hreflang": "", "old": "", "cross": "",
           "old_row": True, "new": new, "note": ""}
    issues = []
    if f["error"]:
        issues.append((FAIL, f"стара URL не завантажилась: {f['error']}"))
    elif f["chain"] and norm_url(f["final"]) == norm_url(new):
        res["note"] = f"↪ стара URL редіректить на нову ({f['chain'][0][0]})"
    elif f["status"] in (404, 410):
        res["note"] = f"🗑 стара URL видалена ({f['status']})"
    elif f["status"] == 200 and not f["chain"]:
        issues.append((WARN, "стара URL досі відкривається (HTTP 200), очікувалось видалення"))
    elif f["chain"]:
        issues.append((WARN, f"стара URL редіректить на {f['final']} (HTTP {f['status']}), а не на нову {new}"))
    else:
        issues.append((WARN, f"стара URL віддає HTTP {f['status']}"))
    return res, issues


def urljoin_safe(base, href):
    from urllib.parse import urljoin
    return urljoin(base, href) if href else ""


# ───────────────────────── запуск перевірок (спільне для CLI та UI) ─────────────────────────
DEFAULTS = dict(workers=8, timeout=20.0, retries=1, ua="Mozilla/5.0 (compatible; folder-check/1.0)",
                verify=True, check_robots=False, old_url="info")


def run_checks(rows, opts=None, progress=None):
    """rows -> список (row, res, level, issues). progress(done, total) викликається по ходу."""
    o = SimpleNamespace(**{**DEFAULTS, **(opts or {})})
    session = requests.Session()
    session.headers["User-Agent"] = o.ua
    session.verify = o.verify
    if not o.verify:
        requests.packages.urllib3.disable_warnings()

    for r in rows:
        r["target"] = target_url(r["page"], r["folder"])
    urls = sorted({r["target"] for r in rows})
    old_urls = sorted({r["page"] for r in rows
                       if r["type"] == "зміна папки" and r["folder"]
                       and norm_url(r["page"]) != norm_url(r["target"])})
    total, done, lock = len(urls) + len(old_urls), [0], threading.Lock()

    def tick():
        with lock:
            done[0] += 1
            if progress:
                progress(done[0], total)

    def f_new(u):
        x = fetch(u, session, o.timeout, o.retries); tick(); return x

    def f_old(u):
        x = probe_old(u, session, o.timeout); tick(); return x

    with ThreadPoolExecutor(o.workers) as ex:
        fetched = dict(zip(urls, ex.map(f_new, urls)))
        old = dict(zip(old_urls, ex.map(f_old, old_urls)))

    # «зміна папки»: старі адреси (звідки перенесли папку) -> нова адреса в тій самій задачі
    moved = {}
    for r in rows:
        if r["type"] == "зміна папки" and r["folder"] and norm_url(r["page"]) != norm_url(r["target"]):
            moved[(r["task"], norm_url(r["page"]))] = r["target"]

    results = []
    for r in rows:
        if r["type"].strip().lower() == "видалити папку":           # очікується 404/410 або редірект
            res, issues = check_delete_row(r, fetched[r["target"]])
            level = FAIL if any(l == FAIL for l, _ in issues) else WARN if issues else OK
            results.append((r, res, level, issues))
            continue
        new = moved.get((r["task"], norm_url(r["target"])))
        if new and norm_url(new) != norm_url(r["target"]):         # рядок зі СТАРОЮ адресою
            res, issues = check_old_row(r, fetched[r["target"]], new)
            level = FAIL if any(l == FAIL for l, _ in issues) else WARN if issues else OK
            results.append((r, res, level, issues))
            continue
        res, issues = check_row(r, {"url": r["target"], "fetch": fetched[r["target"]]}, o, session)
        for w in sheet_sanity(r):
            issues.append((WARN, "дані в таблиці: " + w))
        res["cross"] = cross_domain(r) or ""
        res["old"] = ""
        if r["page"] in old:
            res["old"] = old[r["page"]]
            code = res["old"].split()[0]
            if o.old_url == "redirect" and code not in {"301", "302", "307", "308"}:
                issues.append((FAIL, f"старий URL {r['page']}: {res['old']} (очікувався редірект)"))
            elif o.old_url == "gone" and code not in {"404", "410"}:
                issues.append((FAIL, f"старий URL {r['page']}: {res['old']} (очікувався 404/410)"))
        level = FAIL if any(l == FAIL for l, _ in issues) else WARN if issues else OK
        results.append((r, res, level, issues))
    return results


def filter_rows(rows, task=None, domain=None, type_=None):
    if task:
        s = {x.strip() for x in task.split(",")}
        rows = [r for r in rows if r["task"] in s]
    if domain:
        s = {x.strip().lower() for x in domain.split(",")}
        rows = [r for r in rows if r["domain"].lower() in s]
    if type_:
        rows = [r for r in rows if r["type"] == type_]
    return rows


def write_report(results, path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Результат"
    ws.append(["Рядок", "№ задачі", "Тип", "Домен", "Сторінка (після змін)", "Результат", "Проблеми",
               "HTTP", "Canonical на сторінці", "Canonical за таблицею", "hreflang на сторінці",
               "hreflang за таблицею", "Старий URL (J)", "Старий URL: відповідь", "Теги на інший домен"])
    fills = {OK: "C6EFCE", WARN: "FFEB9C", FAIL: "FFC7CE"}
    for r, res, level, issues in results:
        ws.append([r["row"], r["task"], r["type"], r["domain"], r["target"], level,
                   "\n".join(f"{l}: {t}" for l, t in issues) or res.get("note", ""), res.get("status"),
                   res.get("canonical", ""), r["canonical"], res.get("hreflang", ""),
                   "; ".join(f"{l}={u}" for l, u in r["alternates"]),
                   r["page"] if res["old"] else "", res["old"], res.get("cross", "")])
        ws.cell(ws.max_row, 6).fill = PatternFill("solid", fgColor=fills[level])
    for c in ws[1]:
        c.font = Font(bold=True)
    for col, w in zip("ABCDEFGHIJKLMNO", [7, 9, 15, 28, 45, 10, 70, 7, 42, 42, 60, 60, 40, 28, 26]):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(path)


# ───────────────────────── CLI ─────────────────────────
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xlsx")
    ap.add_argument("--sheet")
    ap.add_argument("--task", help="лише задача з цим № (можна через кому)")
    ap.add_argument("--domain", help="лише цей домен (можна через кому)")
    ap.add_argument("--type", choices=["створення папки", "зміна папки"])
    ap.add_argument("--workers", type=int, default=DEFAULTS["workers"])
    ap.add_argument("--timeout", type=float, default=DEFAULTS["timeout"])
    ap.add_argument("--retries", type=int, default=DEFAULTS["retries"])
    ap.add_argument("--ua", default=DEFAULTS["ua"])
    ap.add_argument("--no-verify-ssl", action="store_true")
    ap.add_argument("--check-robots", action="store_true", help="падати, якщо є meta robots noindex")
    ap.add_argument("--old-url", choices=["info", "redirect", "gone"], default="info",
                    help="для 'зміна папки': info - лише показати (за замовч.); "
                         "redirect - старий URL має віддавати 301/302/307/308; gone - 404/410")
    ap.add_argument("--out", default="report.xlsx")
    ap.add_argument("-v", "--verbose", action="store_true", help="друкувати і OK-рядки")
    args = ap.parse_args()

    src = args.xlsx
    if re.match(r"^https?://", src):
        import tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        tmp.write(download_gsheet(src))
        tmp.close()
        src = tmp.name
    try:
        rows = filter_rows(read_rows(src, args.sheet), args.task, args.domain, args.type)
    except ValueError as e:
        sys.exit(str(e))
    if not rows:
        sys.exit("Немає рядків для перевірки")
    results = run_checks(rows, dict(workers=args.workers, timeout=args.timeout, retries=args.retries,
                                    ua=args.ua, verify=not args.no_verify_ssl,
                                    check_robots=args.check_robots, old_url=args.old_url))
    for r, res, level, issues in results:
        if level == OK and not args.verbose:
            continue
        print(f"\n[{level}] задача {r['task']} · {r['type']} · {r['domain']} · {r['target']}")
        for l, t in issues:
            print(f"   {l}: {t}")
        if r["type"] == "зміна папки" and res.get("old"):
            print(f"   старий URL {r['page']} → {res['old']}")
    cnt = {k: sum(1 for x in results if x[2] == k) for k in (OK, WARN, FAIL)}
    print(f"\nПідсумок: OK {cnt[OK]} · WARN {cnt[WARN]} · FAIL {cnt[FAIL]}  (всього {len(results)})")
    write_report(results, args.out)
    print(f"Звіт: {args.out}")
    sys.exit(1 if cnt[FAIL] else 0)


if __name__ == "__main__":
    main()
