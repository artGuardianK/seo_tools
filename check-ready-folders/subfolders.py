# -*- coding: utf-8 -*-
"""
Перевірка підпапок (копій головної під мовою/гео, напр. https://домен/en-gb/).

Вхід — довільний список сторінок (усі сторінки домену, кілька доменів разом).
  * сторінки в підпапках залишаються, решта відкидається;
  * домен без шляху (або лише з головною) -> підпапки шукаються на сайті
    (hreflang, посилання головної, sitemap, типові варіанти);
  * для кожної підпапки перевіряється її коренева сторінка: статус, редірект,
    noindex, robots.txt, canonical, hreflang, sitemap, посилання з головної, дубль.

Лише стандартна бібліотека + requests (openpyxl — для xlsx-звіту).
Сумісно з Python 3.8+.
"""
import difflib
import re
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests

COPY_SIM = 0.80          # від цього порогу текст підпапки вважаємо копією головної
SM_FILES_LIMIT = 15      # скільки sitemap-файлів читати на домен
SM_LOCS_LIMIT = 5000     # скільки <loc> брати з одного файлу
BUILTIN_GUESSES = ["en", "de", "el", "gr", "hr", "hu", "it", "pl", "cs", "pt", "es", "fr"]
DEFAULT_OPTS = {
    "workers": 6, "timeout": 20, "verify": True, "scheme": "https",
    "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "probe": False,
}
PROBE_LIMIT = 12         # скільки «невідомих» перших сегментів на домен перевіряти в режимі probe

_FOLDER_RE = re.compile(r"^[a-z]{2}([-_]([a-z]{2}|[a-z]{4}))?$")
_LANGNUM_RE = re.compile(r"^[a-z]{2}([-_][a-z]{2})?\d{1,2}$")   # es1, de2, el-gr1
_HOST_RE = re.compile(r"^[\w.-]+(:\d+)?$", re.UNICODE)
_NOISE = ("casinos", "casino", "kasino", "kaszino", "cazino")
_SLD = {"co", "com", "org", "net", "gov", "edu", "ac"}
COUNTRY_MAP = {
    "germany": "de", "deutschland": "de", "deutsch": "de", "deu": "de", "austria": "at",
    "osterreich": "at", "switzerland": "ch", "swiss": "ch", "schweiz": "ch", 
    "italy": "it", "italia": "it", "ita": "it", "spain": "es", "espana": "es", "esp": "es",
    "portugal": "pt", "prt": "pt", "greece": "gr", "ellada": "gr", "hellas": "gr",
    "grc": "gr", "hungary": "hu", "magyar": "hu", "hun": "hu", "croatia": "hr",
    "hrvatska": "hr", "hrv": "hr", "poland": "pl", "polska": "pl", "pol": "pl", "romania": "ro",
    "rou": "ro", "serbia": "rs", "srb": "rs", "czech": "cz", "czechia": "cz",
    "cesko": "cz", "cze": "cz", "slovakia": "sk", "svk": "sk", "bulgaria": "bg", "bgr": "bg",
    "france": "fr", "fra": "fr", "belgium": "be", "belgie": "be", "netherlands": "nl",
    "nederland": "nl", "nld": "nl", "sweden": "se", "sverige": "se", "swe": "se", "norway": "no",
    "norge": "no", "finland": "fi", "suomi": "fi", "denmark": "dk",
    "danmark": "dk", "dnk": "dk", "turkey": "tr", "uk": "gb", "england": "gb",
    "britain": "gb", "british": "gb", "gbr": "gb", "ireland": "ie", "eire": "ie", "irish": "ie",
    "canada": "ca", "australia": "au", "aussie": "au", "aussies": "au",
    "aus": "au", "newzealand": "nz", "kiwi": "nz", "nzl": "nz", "brazil": "br",
    "brasil": "br", "mexico": "mx", "chile": "cl", "peru": "pe",
    "argentina": "ar", "india": "in", "usa": "us",
}
_COUNTRY_WORDS = set(COUNTRY_MAP) | {"gb"}
# код країни з домену -> типові підпапки (мова-країна, мова)
GEO_LOCALES = {
    "gb": ["en-gb", "en"], "uk": ["en-gb", "en"], "en": ["en"], "us": ["en-us", "en"],
    "es": ["es-es", "es"], "gr": ["el-gr", "gr", "el"], "el": ["el-gr", "el"], "hr": ["hr-hr", "hr"],
    "hu": ["hu-hu", "hu"], "de": ["de-de", "de"], "at": ["de-at", "de"], "ch": ["de-ch", "de"],
    "it": ["it-it", "it"], "cz": ["cs-cz", "cs"], "pt": ["pt-pt", "pt"], "br": ["pt-br", "pt"],
    "au": ["en-au", "en"], "ca": ["en-ca", "en"], "ie": ["en-ie", "en"], "nz": ["en-nz", "en"],
    "pl": ["pl-pl", "pl"], "ro": ["ro-ro", "ro"], "fr": ["fr-fr", "fr"], "rs": ["sr-rs", "sr"],
    "sk": ["sk-sk", "sk"], "bg": ["bg-bg", "bg"], "se": ["sv-se", "sv"], "no": ["nb-no", "no"],
    "fi": ["fi-fi", "fi"], "dk": ["da-dk", "da"], "nl": ["nl-nl", "nl"], "be": ["nl-be", "nl"],
    "tr": ["tr-tr", "tr"],
}


# ----------------------------------------------------------------------------
# Розбір введення
# ----------------------------------------------------------------------------
def looks_like_folder(seg):
    """Схоже на мову/гео: en, gr, en-gb, pt_br, zh-hans, es1."""
    s = (seg or "").lower()
    return bool(_FOLDER_RE.match(s) or _LANGNUM_RE.match(s))


def _strip_noise(s):
    for w in _NOISE:
        s = s.replace(w, "")
    return s


def _domain_tokens(host):
    """Ім'я домену без TLD, розбите на частини: sharkroll-casino-es.com -> [sharkroll, casino, es]."""
    parts = norm_host(host).split(":")[0].split(".")
    if len(parts) >= 3 and parts[-2] in _SLD and len(parts[-1]) == 2:
        parts = parts[:-2]
    else:
        parts = parts[:-1]
    name = parts[-1] if parts else ""
    return [t for t in re.split(r"[-_]+", name) if t]


_FILLER = {"play", "online", "official", "site", "app", "login", "web", "win", "real", "money",
           "top", "best", "new", "the", "get", "go", "my", "vip", "bonus", "review"}


_LEAD_GEO = set("es de gr el it pt uk gb au ca nz ie at ch hu hr pl cz ro fr nl se no fi dk tr mx br".split())


def _brand_tokens(host):
    """Частини бренду з домену: без країни, casino і службових слів (play, online, official...)."""
    toks = _domain_tokens(host)
    while len(toks) > 1 and (len(toks[-1]) == 2 or toks[-1] in _COUNTRY_WORDS):
        toks.pop()
    while len(toks) > 1 and (toks[0] in _LEAD_GEO or toks[0] in _COUNTRY_WORDS):   # esp-vincispin, aus-spinwinera
        toks.pop(0)
    toks = [_strip_noise(t) for t in toks]
    toks = [t for t in toks if t] or toks
    while len(toks) > 1 and toks[-1] in _FILLER and len("".join(toks[:-1])) >= 4:
        toks.pop()
    if toks:                                   # номер дзеркала: betninja1 -> betninja (bet365 лишається)
        toks[-1] = re.sub(r"(?<=[a-z]{3})\d{1,2}$", "", toks[-1])
    return toks


def brand_variants(host):
    """Можливі написання бренду, від повного до коротшого: [potterslots, ...]."""
    toks = _brand_tokens(host)
    out = []
    for k in range(len(toks), 0, -1):
        v = "".join(toks[:k])
        if v not in out and (k == len(toks) or (len(v) >= 5 and toks[0] not in _FILLER)):
            out.append(v)
    return out or ["".join(toks)]


def brand_of(host):
    """Бренд із домену без країни, casino та службових слів: potterslots-play.com -> potterslots."""
    return brand_variants(host)[0]


def geo_of(host):
    """Код країни з домену (…-es.com -> es, …gr -> gr) або ''."""
    toks = _domain_tokens(host)
    parts = norm_host(host).split(":")[0].split(".")
    tld = parts[-1] if parts else ""
    if len(tld) == 2 and tld in GEO_LOCALES:
        return tld
    if len(toks) > 1 and len(toks[-1]) == 2:
        return "gb" if toks[-1] == "uk" else toks[-1]
    for t in toks:                         # -deu, -germany, -italia, -aussie…
        if t in COUNTRY_MAP:
            return COUNTRY_MAP[t]
    return ""


def classify(host, seg, fset=None):
    """Чому цей сегмент вважаємо підпапкою: 'явно' | 'мова/гео' | 'бренд' | None."""
    s = (seg or "").lower()
    if fset:
        return "явно" if s in fset else None
    if looks_like_folder(s) or re.sub(r"[^a-z]", "", s) in _COUNTRY_WORDS:
        return "мова/гео"
    n = _strip_noise(re.sub(r"[^a-z0-9]", "", s))
    toks = _domain_tokens(host)
    while len(toks) > 1 and (len(toks[-1]) == 2 or toks[-1] in _COUNTRY_WORDS):
        toks.pop()
    for b in set(brand_variants(host) + [_strip_noise("".join(toks))]):
        if len(b) >= 3 and (n == b or (n.startswith(b) and re.fullmatch(r"[a-z]{2}|\d{1,2}", n[len(b):] or "-"))):
            return "бренд"
    return None


def norm_host(h):
    h = (h or "").strip().lower()
    return h[4:] if h.startswith("www.") else h


def norm_url(u):
    """host + шлях без www, кінцевого слеша, query та fragment — для порівняння."""
    p = urlparse(u)
    return norm_host(p.netloc) + p.path.rstrip("/").lower()


def _split_list(v):
    if isinstance(v, (list, tuple)):
        v = ",".join(map(str, v))
    return [x.strip().strip("/").lower() for x in re.split(r"[\s,;]+", v or "") if x.strip().strip("/")]


def parse_input(text, folders=None):
    """Список сторінок -> цілі для перевірки.

    folders: необов'язковий явний список підпапок (рядок або список). Якщо порожній —
    підпапкою вважається перший сегмент виду en / en-gb / pt_br.
    """
    fset = set(_split_list(folders))
    folder_pages = {}          # host -> Counter(folder -> унікальних сторінок)
    why = {}                   # (host, folder) -> чому визнано підпапкою
    unmatched = {}             # host -> Counter(перший сегмент) для решти сторінок
    other = Counter()          # host -> сторінок поза підпапками (відфільтровано)
    bare = []                  # хости, у яких є лише домен/головна
    seen = set()
    order, order_set = [], set()
    invalid = 0
    for tok in re.split(r"[\s,;]+", text or ""):
        tok = tok.strip().strip("'\"<>()[]")
        if not tok:
            continue
        raw = re.sub(r"^[a-z][a-z0-9+.-]*://", "", tok, flags=re.I).split("#")[0].split("?")[0]
        host, _, path = raw.partition("/")
        host = norm_host(host)
        if not host or not _HOST_RE.match(host) or ("." not in host and ":" not in host):
            invalid += 1
            continue
        segs = [s for s in path.split("/") if s]
        key = (host, tuple(s.lower() for s in segs))
        if key in seen:
            continue
        seen.add(key)
        if host not in order_set:          # порядок, у якому домени вставлено
            order_set.add(host)
            order.append(host)
        if not segs:
            bare.append(host)
            continue
        first = segs[0].lower()
        kind = classify(host, first, fset)
        if kind:
            folder_pages.setdefault(host, Counter())[first] += 1
            why[(host, first)] = kind
        else:
            other[host] += 1
            if "." not in first:
                unmatched.setdefault(host, Counter())[first] += 1
    page_hosts = set(folder_pages) | set(other)
    bare_only = [h for h in order if h in set(bare) and h not in page_hosts]
    targets = [(h, f, n) for h in order for f, n in folder_pages.get(h, Counter()).items()]
    nofolder = {h: other[h] for h in order if h in other and h not in folder_pages}
    hosts = []
    for h in [h for h in order if h in page_hosts]:
        c = folder_pages.get(h, Counter())
        hosts.append({"host": h, "brand": brand_of(h),
                      "folders": [{"folder": f, "pages": n, "why": why.get((h, f), "")} for f, n in c.items()],
                      "dropped": other.get(h, 0)})
    return {
        "targets": [list(t) for t in targets],
        "order": order,
        "unmatched": {h: [s for s, _ in c.most_common(PROBE_LIMIT)] for h, c in unmatched.items()},
        "unmatched_pages": {h: dict(c.most_common(PROBE_LIMIT)) for h, c in unmatched.items()},
        "bare": bare_only,
        "nofolder": nofolder,
        "hosts": hosts,
        "wanted": sorted(fset),
        "totals": {
            "hosts": len(page_hosts | set(bare_only)),
            "folders": len(targets),
            "kept": sum(t[2] for t in targets),
            "dropped": sum(other.values()),
            "bare": len(bare_only),
            "invalid": invalid,
        },
    }


# ----------------------------------------------------------------------------
# HTTP і розбір HTML
# ----------------------------------------------------------------------------
def _opts(o):
    r = dict(DEFAULT_OPTS)
    for k, v in (o or {}).items():
        if k in r and v not in (None, ""):
            r[k] = v
    r["workers"] = max(1, min(20, int(r["workers"])))
    r["timeout"] = max(3, int(r["timeout"]))
    r["verify"] = bool(r["verify"])
    if not r["verify"]:
        try:
            import urllib3
            urllib3.disable_warnings()
        except Exception:  # noqa
            pass
    return r


def http_get(url, o):
    try:
        r = requests.get(url, headers={"User-Agent": o["ua"], "Accept-Language": "en,uk;q=0.8"},
                         timeout=o["timeout"], allow_redirects=True, verify=o["verify"])
    except requests.RequestException as e:
        return e
    if "charset" not in r.headers.get("Content-Type", "").lower():
        # без charset requests читає як latin-1 і ламає кирилицю/грецьку: беремо з <meta> або UTF-8
        m = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", r.content[:4096], re.I)
        r.encoding = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    return r


def _short(e):
    if isinstance(e, requests.exceptions.SSLError):
        return "помилка SSL-сертифіката (у налаштуваннях можна вимкнути перевірку)"
    if isinstance(e, requests.exceptions.Timeout):
        return "таймаут: сайт не відповів"
    if isinstance(e, requests.exceptions.ConnectionError):
        return "немає з'єднання (домен не відповідає або потрібен VPN)"
    return re.sub(r"\s+", " ", str(e))[:140]


class Page(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.title, self.canonical, self.site_name, self.h1 = "", "", "", ""
        self.description = ""
        self.lang = ""
        self.robots, self.alt, self.links, self._text = [], [], [], []
        self._in_title, self._skip, self._in_h1 = False, 0, 0

    def handle_starttag(self, tag, attrs):
        a = dict((k.lower(), v or "") for k, v in attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "html" and not self.lang:
            self.lang = (a.get("lang") or a.get("xml:lang") or "").strip()
        elif tag == "h1" and not self.h1:
            self._in_h1 += 1
        elif tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag == "meta":
            if a.get("name", "").lower() in ("robots", "googlebot"):
                self.robots.append((a["name"].lower(), a.get("content", "")))
            if a.get("name", "").lower() == "description" and not self.description:
                self.description = re.sub(r"\s+", " ", a.get("content", "")).strip()
            if a.get("property", "").lower() == "og:site_name" and not self.site_name:
                self.site_name = a.get("content", "").strip()
        elif tag == "link":
            rel = a.get("rel", "").lower().split()
            if "canonical" in rel and not self.canonical:
                self.canonical = a.get("href", "").strip()
            if "alternate" in rel and a.get("hreflang"):
                self.alt.append((a["hreflang"].strip(), a.get("href", "").strip()))
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "h1" and self._in_h1:
            self._in_h1 = 0
            self.h1 = self.h1.strip() or " "
        elif tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            if self._in_h1:
                self.h1 += data
            self._text.append(data)

    @property
    def text(self):
        return re.sub(r"\s+", " ", " ".join(self._text)).strip()


def parse_html(html):
    p = Page()
    try:
        p.feed(html or "")
        p.close()
    except Exception:  # noqa — зламана розмітка не повинна валити перевірку
        pass
    p.title = re.sub(r"\s+", " ", p.title).strip()
    p.h1 = re.sub(r"\s+", " ", p.h1).strip()
    return p


# ----------------------------------------------------------------------------
# Бренд зі сторінки (для ключів Rank Checker)
# ----------------------------------------------------------------------------
_GENERIC = set("""casino casinos kasino kaszino kaszinó kasyno cazino casinò καζίνο καζινο казино online onlajn
official oficial officiel offiziell ufficiale oficjalna hivatalos επίσημο site website sitio web login
app bonus bonuses bono bonos review greece uk gb""".split())
_LOCAL_GEO = """españa espana ελλάδα ελλαδα hellas australia deutschland österreich osterreich schweiz italia
magyarország magyarorszag polska česko cesko slovensko hrvatska românia romania portugal brasil canada ireland
newzealand nz au de es gr it pt pl hu cz hr ro uk gb us en el ελλάδας greece germany spain italy hungary poland
austria czech croatia online casino kazino kasyno slots spielothek spielbank""".split()


def _title_stop():
    return set(filter(None, (_nk(w) for w in list(_GENERIC) + list(_COUNTRY_WORDS) + _LOCAL_GEO)))


def title_brand(text):
    """Бренд із самого title/H1 (для дропів, де домен не схожий на бренд):
    перший шматок до розділювача (▷ | – ✅ …) без службових слів і назв країн. «SpinBet Casino Deutschland ▷ …» -> SpinBet."""
    stop = _title_stop()
    head = re.match(r"[\w'’&.\- ]+", (text or "").strip(), re.UNICODE)
    words = re.findall(r"[\w'’&.+]+", head.group(0) if head else "", re.UNICODE)
    out = []
    for w in words:
        if _nk(w) in stop or not _nk(w):
            if out:
                break                      # бренд закінчився на першому службовому слові
            continue                       # службові слова на початку («Καζίνο PiperSpin») пропускаємо
        out.append(w)
        if len(out) == 3:
            break
    b = " ".join(out).strip(".'’-")
    return b if len(_nk(b)) >= 3 else ""


_SEP_RE = re.compile(r"\s+[|\-\u2013\u2014:\u00b7\u2022/]\s+|\s*[|\u00b7\u2022]\s*")


def _nk(s):
    return re.sub(r"[^0-9a-z\u0370-\u03ff\u0400-\u04ff]", "", (s or "").lower())


def _close(n, k):
    """Слова зі сторінки (n) відповідають бренду з домену (k): betninja ~ betninja1, waboom ~ waboom77."""
    if n == k:
        return 2
    if k.startswith(n) and len(n) >= 4 and len(n) >= 0.6 * len(k):
        return 1
    if n.startswith(k) and n[len(k):].isdigit():
        return 1
    return 0


def brand_from_page(host, page):
    """(бренд, звідки). Головне джерело — title, далі h1 і og:site_name: беремо слова, що відповідають
    бренду домену, у тому написанні, як на сайті (44aces -> «44 Aces», betninja1 -> «Betninja»).
    Якщо збігу немає ніде — бренд із домену."""
    toks = _domain_tokens(host)
    while len(toks) > 1 and (len(toks[-1]) == 2 or toks[-1] in _COUNTRY_WORDS):
        toks.pop()
    full = _strip_noise("".join(toks))           # з play/online: mr-play-gr -> mrplay
    keys = set(k for k in [full, re.sub(r"\d+$", "", full)] + brand_variants(host) if len(k) >= 3)
    texts = [("title", page.title), ("h1", page.h1), ("og:site_name", page.site_name)] if page else []
    for src, t in texts:
        words = re.findall(r"[\w'’.&+]+", t or "", re.UNICODE)
        best = None                              # (точність, довжина, i, j)
        for i in range(len(words)):
            if _nk(words[i]) in _GENERIC:
                continue
            acc = ""
            for j in range(i, min(i + 4, len(words))):
                acc += _nk(words[j])
                n = _strip_noise(acc)
                sc = max([_close(n, k) for k in keys] or [0]) if n else 0
                if sc and (best is None or (sc, len(n)) > best[:2]):
                    best = (sc, len(n), i, j)
        if best:
            name = [w for w in words[best[2]:best[3] + 1] if _nk(w) not in _GENERIC]
            if name:
                b = " ".join(name).strip(".'’")
                base = re.sub(r"\d{1,2}$", "", b)          # WomBet4 -> WomBet, якщо «WomBet» теж є в title
                if base != b and len(_nk(base)) >= 3 and any(_nk(w) == _nk(base) for w in words):
                    b = base
                return b, src
    # збігу з доменом немає (дроп): бренд — з самого title, далі H1
    for src, t in texts[:2]:
        b = title_brand(t)
        if b:
            return b, src
    return brand_of(host), "домен"


def page_lang(p, url):
    """(мова сайту, звідки): <html lang> або hreflang, який сторінка ставить сама на себе. 'de-de', 'el-gr', 'pt'."""
    def norm(v):
        v = (v or "").strip().lower().replace("_", "-")
        return v if re.match(r"^[a-z]{2,3}(-[a-z]{2})?$", v) else ""
    me = norm_url(url)
    for l, h in p.alt:
        if l.lower() != "x-default" and norm_url(urljoin(url, h)) == me and norm(l):
            hl = norm(l)
            if "-" in hl or not norm(p.lang):
                return hl, "hreflang"
    if norm(p.lang):
        return norm(p.lang), "html lang"
    return "", ""


def _first_seg(url, host):
    p = urlparse(url)
    if p.netloc and norm_host(p.netloc) != host:
        return None
    segs = [s for s in p.path.split("/") if s]
    return segs[0].lower() if segs else None


# ----------------------------------------------------------------------------
# Контекст домену: головна, robots.txt, sitemap — читаються один раз
# ----------------------------------------------------------------------------
class Ctx(object):
    def __init__(self, host, o):
        self.host, self.root = host, "%s://%s/" % (o["scheme"], host)
        self.error = ""
        self.home = None
        self.home_text = ""
        self.glue_to = ""               # URL на іншому домені, куди веде головна (canonical / редірект)
        self.home_canon_seg = ""        # canonical головної веде на підпапку цього ж домену
        self.glue_how = ""
        self.home_diag = []             # що віддала головна (для діагностики): [[назва, значення]]
        self.home_status, self.home_final = None, ""
        self.hreflang = set()           # норм. URL з hreflang головної
        self.alt_segs = set()           # перші сегменти цих URL
        self.link_segs = set()          # перші сегменти внутрішніх посилань головної
        self.robots = None
        self.sm_found = False
        self.sm_cnt = Counter()         # перший сегмент -> кількість URL у sitemap


def load_ctx(host, o):
    c = Ctx(host, o)
    r = http_get(c.root, o)
    if isinstance(r, Exception):
        c.error = "головна недоступна: %s" % _short(r)
    elif r.status_code >= 400:
        c.error = "головна недоступна: HTTP %s" % r.status_code
    else:
        c.home = parse_html(r.text)
        c.home_text = c.home.text[:6000]
        c.home_status, c.home_final = r.status_code, r.url
        c.home_diag = [["HTTP", "%s%s" % (r.status_code, " → %s" % r.url if r.history else "")],
                       ["title", c.home.title[:120] or "—"],
                       ["canonical", c.home.canonical or "немає"],
                       ["hreflang", ", ".join("%s → %s" % (l, h) for l, h in c.home.alt[:6]) or "немає"]]
        if norm_host(urlparse(r.url).netloc) != host:
            c.glue_to, c.glue_how = r.url, "редірект"
        elif c.home.canonical:
            cu = urljoin(r.url, c.home.canonical)
            if norm_host(urlparse(cu).netloc) not in ("", host):
                c.glue_to, c.glue_how = cu, "canonical"
            else:
                c.home_canon_seg = _first_seg(cu, host) or ""
        if not c.glue_to:                   # головна веде на підпапку іншого домену лише через hreflang
            for lang, href in c.home.alt:
                u = urljoin(r.url, href)
                if norm_host(urlparse(u).netloc) not in ("", host) and _first_seg(u, norm_host(urlparse(u).netloc)):
                    c.glue_to, c.glue_how = u, "hreflang " + lang
                    break
        for _, href in c.home.alt:
            u = urljoin(r.url, href)
            c.hreflang.add(norm_url(u))
            s = _first_seg(u, host)
            if s:
                c.alt_segs.add(s)
        for href in c.home.links:
            s = _first_seg(urljoin(r.url, href), host)
            if s:
                c.link_segs.add(s)
    rb = http_get(urljoin(c.root, "robots.txt"), o)
    sm_urls = []
    if not isinstance(rb, Exception) and rb.status_code == 200 and "<html" not in rb.text[:300].lower():
        c.robots = rb.text
        sm_urls = re.findall(r"(?im)^sitemap:\s*(\S+)", rb.text)
    queue, seen = list(sm_urls or [urljoin(c.root, "sitemap.xml")]), set()
    while queue and len(seen) < SM_FILES_LIMIT:
        sm = queue.pop(0)
        if sm in seen or sm.lower().endswith(".gz"):
            continue
        seen.add(sm)
        s = http_get(sm, o)
        if isinstance(s, Exception) or s.status_code != 200:
            continue
        c.sm_found = True
        for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", s.text)[:SM_LOCS_LIMIT]:
            if loc.lower().split("?")[0].endswith(".xml"):
                queue.append(loc)
                continue
            seg = _first_seg(loc, host)
            if seg and "." not in seg:
                c.sm_cnt[seg] += 1
    return c


# ----------------------------------------------------------------------------
# Підклейка: інший домен (донор) веде на підпапку через canonical / hreflang / редірект
# ----------------------------------------------------------------------------
GLUE_LIMIT = 3


def glue_check(donor_url, folder_url, seen_as, o):
    """seen_as: як підпапка посилається на донора (напр. ['hreflang x-default'])."""
    g = {"donor": norm_host(urlparse(donor_url).netloc), "url": donor_url, "from_folder": seen_as,
         "back": [], "state": ""}
    r = http_get(donor_url, o)
    if isinstance(r, Exception):
        g["state"] = "донор недоступний: %s" % _short(r)
        return g
    fin = norm_url(r.url)
    if r.history and (fin == folder_url or fin.startswith(folder_url + "/")):
        g["back"].append("%s-редірект" % r.history[0].status_code)
    elif r.status_code >= 400:
        g["state"] = "донор віддає HTTP %s" % r.status_code
        return g
    else:
        p = parse_html(r.text)
        if p.canonical and norm_url(urljoin(r.url, p.canonical)) == folder_url:
            g["back"].append("canonical")
        for lang, h in p.alt:
            if norm_url(urljoin(r.url, h)) == folder_url:
                g["back"].append("hreflang " + lang)
    if any(b == "canonical" or b.endswith("-редірект") for b in g["back"]):
        g["state"] = "підклейка"
    elif g["back"]:
        g["state"] = "hreflang-зв'язка"
    else:
        g["state"] = "донор не посилається на підпапку"
    return g


def glue_text(g):
    via = ", ".join(g["back"]) or "—"
    if g["state"] == "підклейка":
        return "підклеєно з %s (%s)" % (g["donor"], via)
    if g["state"] == "hreflang-зв'язка":
        return "hreflang-зв'язка з %s (%s), canonical донора на підпапку не веде" % (g["donor"], via)
    return "%s: %s" % (g["donor"], g["state"])


# ----------------------------------------------------------------------------
# Перевірка однієї підпапки
# ----------------------------------------------------------------------------
def check_folder(c, folder, pages, source, o, kind="", donors=None):
    url = "%s%s/" % (c.root, folder)
    row = {"domain": c.host, "folder": folder, "url": url, "pages": pages, "source": source, "kind": kind,
           "copy": False, "brand": brand_of(c.host), "brand_src": "домен",
           "status": None, "final_url": "", "title": "", "canonical": "", "hreflang": 0,
           "similarity": None, "exists": False, "level": "OK", "issues": [], "glue": []}
    issues = row["issues"]

    def add(level, text):
        issues.append([level, text])

    def done():
        issues.sort(key=lambda x: 0 if x[0] == "FAIL" else 1)
        row["level"] = "FAIL" if any(i[0] == "FAIL" for i in issues) else ("WARN" if issues else "OK")
        return row

    r = http_get(url, o)
    if not isinstance(r, Exception) and r.status_code == 404:        # деякі сайти віддають без слеша
        r2 = http_get(url.rstrip("/"), o)
        if not isinstance(r2, Exception) and r2.status_code == 200:
            r = r2
    if isinstance(r, Exception):
        add("FAIL", "запит не вдався: %s" % _short(r))
        return done()
    row["status"], row["final_url"] = r.status_code, r.url
    if r.status_code != 200:
        add("FAIL", "HTTP %s%s" % (r.status_code, " (після редіректу: %s)" % r.url if r.history else ""))
        return done()
    fin = urlparse(r.url)
    stays = (norm_host(fin.netloc) == c.host and (fin.path.lower().rstrip("/") + "/").startswith("/%s/" % folder))
    if not stays:
        dh = set(norm_host(urlparse(u).netloc) for u in donors or [])
        if norm_host(fin.netloc) in dh:
            add("FAIL", "підпапка редіректить назад на донора (%s). Canonical донора веде на URL з редіректом — "
                        "Google такий canonical зазвичай ігнорує, підклейка не працює. Треба, щоб canonical "
                        "донора вів на сторінку, яка відкривається з кодом 200 (або прибрати редірект)" % r.url)
        else:
            add("FAIL", "редірект з підпапки на %s" % r.url)
        return done()
    row["exists"] = True

    p = parse_html(r.text)
    row["title"], row["canonical"], row["hreflang"] = p.title, p.canonical, len(p.alt)
    row["brand"], row["brand_src"] = brand_from_page(c.host, p)
    row["lang"], row["lang_src"] = page_lang(p, r.url)
    folder_url = norm_url(url)

    # 1) прямі заборони індексації
    if "noindex" in str(r.headers.get("X-Robots-Tag", "")).lower():
        add("FAIL", "noindex у заголовку X-Robots-Tag")
    for name, content in p.robots:
        if "noindex" in content.lower():
            add("FAIL", "noindex у meta %s" % name)
            break
    if c.robots:
        rp = RobotFileParser()
        rp.parse(c.robots.splitlines())
        if not rp.can_fetch("Googlebot", url):
            add("FAIL", "підпапку закрито в robots.txt для Googlebot")

    # 2) canonical
    canonical_bad = False
    if not p.canonical:
        add("WARN", "немає canonical")
    else:
        cn = norm_url(urljoin(r.url, p.canonical))
        if cn == folder_url or cn.startswith(folder_url + "/"):
            pass
        elif cn == norm_url(c.root):
            add("FAIL", "canonical веде на головну: Google індексуватиме головну замість підпапки")
            canonical_bad = True
        else:
            add("FAIL", "canonical веде на інший URL: %s" % p.canonical)
            canonical_bad = True

    # 3) hreflang
    alts = set(norm_url(urljoin(r.url, h)) for _, h in p.alt)
    if not alts:
        add("WARN", "немає hreflang")
    elif folder_url not in alts:
        add("WARN", "hreflang не містить самої підпапки")
    if c.home is not None and c.hreflang and folder_url not in c.hreflang:
        add("WARN", "головна не посилається на підпапку через hreflang")

    # 3b) підклейка: інші домени в hreflang підпапки (+ відомі донори)
    ext = {}
    for lang, h in p.alt:
        u = urljoin(r.url, h)
        if norm_host(urlparse(u).netloc) not in ("", c.host):
            ext.setdefault(u, []).append("hreflang " + lang)
    for u in donors or []:
        ext.setdefault(u, [])

    for u, seen in list(ext.items())[:GLUE_LIMIT]:
        g = glue_check(u, folder_url, seen, o)
        row["glue"].append(g)
        if g["state"] not in ("підклейка", "hreflang-зв'язка"):
            add("WARN", "hreflang підпапки веде на %s, але %s" % (g["donor"], g["state"])
                if seen else "%s: %s" % (g["donor"], g["state"]))

    # 4) виявлення: sitemap і внутрішні посилання
    if c.sm_found and c.sm_cnt.get(folder, 0) == 0:
        add("WARN", "підпапки немає в sitemap")
    if c.home is not None and folder not in c.link_segs and folder not in c.alt_segs:
        add("WARN", "з головної немає посилань на підпапку")

    # 5) дубль контенту
    if c.home is not None:
        sim = round(difflib.SequenceMatcher(None, c.home_text[:3000], p.text[:3000]).quick_ratio(), 2)
        row["similarity"] = sim
        row["copy"] = bool(sim >= COPY_SIM or (p.title and p.title == c.home.title))
        if not canonical_bad and row["copy"] and c.home_canon_seg != folder:
            add("WARN", "контент майже ідентичний головній (%s): Google може вважати дублем" % sim)
    else:
        add("WARN", "%s: перевірки, що потребують головної, пропущено" % c.error)
    return done()


# ----------------------------------------------------------------------------
# Пошук підпапок для доменів без шляху
# ----------------------------------------------------------------------------
def candidates(c, extra, guesses):
    """folder -> (звідки, тип). Типи: мова/гео, бренд, явно."""
    cands = {}
    if c.home_canon_seg:
        cands[c.home_canon_seg] = ("головна → canonical на підпапку", classify(c.host, c.home_canon_seg) or "")
    for src, segs in (("hreflang", sorted(c.alt_segs)), ("посилання", sorted(c.link_segs)),
                      ("sitemap", sorted(c.sm_cnt))):
        for s in segs:
            k = classify(c.host, s)
            if k:
                cands.setdefault(s, (src, k))
    b = brand_of(c.host)
    if len(b) >= 3:
        cands.setdefault(b, ("вгадано", "бренд"))
    geo = geo_of(c.host)
    for loc in GEO_LOCALES.get(geo, []):
        cands.setdefault(loc, ("вгадано", "мова/гео"))
        if "-" not in loc:
            cands.setdefault(loc + "1", ("вгадано", "мова/гео"))
    for g in list(extra):
        cands.setdefault(g, ("вгадано", "явно"))
    for g in list(guesses) + BUILTIN_GUESSES:
        cands.setdefault(g, ("вгадано", "мова/гео"))
    return cands


# ----------------------------------------------------------------------------
# Запуск
# ----------------------------------------------------------------------------
def _blank(h, url, level, source, text):
    return {"domain": h, "folder": "", "url": url, "pages": 0, "source": source, "kind": "", "copy": False,
            "glue": [],
            "brand": "", "brand_src": "",
            "status": None, "final_url": "", "title": "", "canonical": "", "hreflang": 0, "similarity": None,
            "exists": False, "level": level, "issues": [[level, text]], "diag": [], "hint": ""}


def run(parsed, opts=None, guesses=None, extra=None, progress=None):
    o = _opts(opts)
    guesses = [g.lower() for g in (guesses or [])]
    extra = _split_list(extra)
    targets = [tuple(t) for t in parsed["targets"]]
    bare = list(parsed["bare"])
    kinds = {}
    for hh in parsed.get("hosts", []):
        for ff in hh["folders"]:
            kinds[(hh["host"], ff["folder"])] = ff.get("why", "")
    probe = {}                      # host -> сегменти, які перевіряємо як можливі копії головної
    if o.get("probe"):
        for h, segs in parsed.get("unmatched", {}).items():
            have = set(f for hh, f, _ in targets if hh == h)
            probe[h] = [x for x in segs if x not in have]
    hosts = sorted(set(h for h, _, _ in targets) | set(bare) | set(probe))
    lock = threading.Lock()
    st = {"done": 0, "total": len(hosts) + len(targets) + len(bare) + sum(len(v) for v in probe.values())}
    rows = []

    def tick(n=1, extra_total=0):
        with lock:
            st["done"] += n
            st["total"] += extra_total
            if progress:
                progress(st["done"], st["total"])

    with ThreadPoolExecutor(max_workers=o["workers"]) as pool:
        def load(h):
            c = load_ctx(h, o)
            tick()
            return c

        ctxs = dict(zip(hosts, pool.map(load, hosts)))

        def do_target(t):
            h, f, n = t
            row = check_folder(ctxs[h], f, n, "список", o, kinds.get((h, f), ""))
            tick()
            return [row]

        def do_probe(h):
            c = ctxs[h]
            if c.home is None:
                tick(len(probe[h]))
                return []
            pages = parsed.get("unmatched_pages", {}).get(h, {})
            out = []
            for seg in probe[h]:
                row = check_folder(c, seg, pages.get(seg, 0), "перевірка розділів", o, "копія головної")
                tick()
                if row["exists"] and row["copy"]:
                    out.append(row)         # інші розділи (blog, bonus…) не показуємо
            return out

        def do_bare(h):
            c = ctxs[h]
            tick()
            if c.home is None and not c.sm_found:
                return [_blank(h, c.root, "FAIL", "пошук", c.error or "домен недоступний")]
            if c.glue_to:                       # головна веде на інший домен: шукаємо там підпапку
                t = urlparse(c.glue_to)
                th = norm_host(t.netloc)
                seg = [x for x in t.path.split("/") if x]
                if seg:
                    tc = load_ctx(th, dict(o, scheme=t.scheme or o["scheme"]))
                    row = check_folder(tc, seg[0].lower(), 0, "підклейка з %s (%s)" % (h, c.glue_how), o,
                                       classify(th, seg[0]) or "", donors=[c.root])
                    row["glue_from"] = [h, c.glue_how]      # донор, з якого знайдено (навіть якщо підклейка зламана)
                    return [row]
                return [_blank(h, c.root, "WARN", "пошук", "головна веде на інший домен без підпапки: %s"
                               % c.glue_to)]
            cands = candidates(c, extra, guesses)
            tick(0, len(cands))
            with ThreadPoolExecutor(max_workers=min(4, o["workers"])) as inner:
                res = list(inner.map(lambda kv: (kv[1], check_folder(c, kv[0], 0, kv[1][0], o, kv[1][1])),
                                     cands.items()))
            out = []
            for (src, _), row in res:
                tick()
                if src == "вгадано" and not row["exists"]:
                    continue            # вгадані варіанти, яких нема, не показуємо
                out.append(row)
            if not out:                         # жодного кандидата (знайдені, але зламані — вже є окремими рядками)
                nf = _blank(h, c.root, "WARN", "пошук", "Підпапок на сайті не знайдено")
                nf.update(status=c.home_status, final_url=c.home_final, diag=c.home_diag,
                          hint="Якщо в браузері на головній є canonical/hreflang на підпапку, а тут їх немає — сайт "
                               "показує скрипту іншу сторінку: спробуйте інший User-Agent у налаштуваннях або VPN.")
                out.append(nf)
            return out

        futs = ([pool.submit(do_target, t) for t in targets] + [pool.submit(do_bare, h) for h in bare]
                + [pool.submit(do_probe, h) for h in sorted(probe)])
        for f in futs:
            rows.extend(f.result())

    merged = {}                         # одна підпапка, знайдена кількома шляхами -> один рядок
    for r in rows:
        k = (r["domain"], r["folder"]) if r["folder"] else (r["domain"], "", id(r))
        if k not in merged:
            merged[k] = r
            continue
        m = merged[k]
        if r["source"] not in m["source"]:
            m["source"] += "; " + r["source"]
        if r.get("glue_from") and not m.get("glue_from"):
            m["glue_from"] = r["glue_from"]
        known = set(g["url"] for g in m["glue"])
        m["glue"] += [g for g in r["glue"] if g["url"] not in known]
        m["issues"] = [i for i in m["issues"] if not i[1].startswith("hreflang підпапки веде на")] + \
            [i for i in r["issues"] if i[1].startswith("hreflang підпапки веде на") and i not in m["issues"]] \
            if any(g["state"] == "підклейка" for g in r["glue"]) else m["issues"]
    rows = list(merged.values())
    have = set(r["domain"] for r in rows if r["exists"] or r["folder"])
    want = parsed.get("wanted")
    for h, n in sorted(parsed.get("nofolder", {}).items()):
        if h in have:
            continue
        hint = "" if want else ("; увімкніть «Шукати копії головної серед інших розділів»" if not o.get("probe") else "")
        rows.append(_blank(h, "", "WARN", "список",
                           "у списку немає сторінок у підпапках (відфільтровано сторінок: %d%s)%s"
                           % (n, "; шукали: " + ", ".join(want) if want else "", hint)))

    for r in rows:
        donors = [g for g in r.get("glue", []) if g["state"] == "підклейка"]
        r["donors"] = ["%s (%s)" % (g["donor"], ", ".join(g["back"])) for g in donors]
        gf = r.get("glue_from")
        if gf and not any(g["donor"] == norm_host(gf[0]) for g in donors):
            r["donors"].append("%s (%s)" % (gf[0], gf[1]))
        r["glue_broken"] = bool(r["donors"]) and not r["exists"]
        if r["donors"]:
            r["type"] = "підклейка"                 # у т.ч. зламана: донор веде сюди, але сторінка не працює
        elif r["folder"]:
            r["type"] = "підпапка"                  # підпапка зі списку чи знайдена (може бути з FAIL)
        else:
            r["type"] = "не знайдено"               # на сайті немає ні підпапки, ні підклейки
    # кілька робочих підпапок на одному домені
    per = {}
    for r in rows:
        if r["folder"] and r["exists"]:
            per.setdefault(r["domain"], []).append(r["folder"])
    for r in rows:
        fs = per.get(r["domain"], [])
        r["multi"] = len(fs) if r["folder"] and r["exists"] and len(fs) > 1 else 0
        r["siblings"] = sorted(fs) if r["multi"] else []
        r["main"] = bool(r["multi"]) and "головна → canonical" in r["source"]
    pos = {h: i for i, h in enumerate(parsed.get("order", []))}

    def where(r):                          # місце в списку користувача (для підклейки — місце донора)
        src = (r.get("glue_from") or [None])[0]
        return pos.get(src, pos.get(r["domain"], len(pos)))
    rows.sort(key=where)                   # стабільне сортування: порядок як у вставленому списку
    return rows


# ----------------------------------------------------------------------------
# Звіт xlsx
# ----------------------------------------------------------------------------
def write_report(rows, parsed, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    fills = {"OK": "DFF5E7", "WARN": "FFF1CC", "FAIL": "FDE4E1"}
    wb = Workbook()
    ws = wb.active
    ws.title = "Підпапки"
    head = ["Статус", "Тип", "Донор", "Домен", "Підпапка", "URL", "HTTP", "Кінцевий URL", "Сторінок у списку",
            "Схожість на головну", "Canonical", "hreflang", "Звідки", "Проблеми", "Бренд", "Бренд звідки", "Підклейка", "Підпапок на домені", "Мова сайту"]
    ws.append(head)
    for r in rows:
        ws.append([r["level"], r.get("type", ""), "\n".join(r.get("donors", [])) or "", r["domain"], r["folder"], r["url"], r["status"], r["final_url"], r["pages"],
                   r["similarity"], r["canonical"], r["hreflang"],
                   (r["source"] + (" / " + r["kind"] if r.get("kind") else "")),
                   ("\n".join("%s: %s" % (l, t) for l, t in r["issues"]) or "—")
                   + "".join("\n  %s: %s" % (k, v) for k, v in r.get("diag") or []),
                   r.get("brand", ""), r.get("brand_src", ""),
                   "\n".join(glue_text(g) for g in r.get("glue", [])) or "—",
                   ("%d: %s%s" % (r["multi"], ", ".join(r["siblings"]), " (ця — основна)" if r.get("main") else ""))
                   if r.get("multi") else "", r.get("lang", "")])
        c = ws.cell(row=ws.max_row, column=1)
        c.fill = PatternFill("solid", fgColor=fills.get(r["level"], "FFFFFF"))
        c.font = Font(bold=True)
        if r.get("type") == "підклейка":
            ws.cell(row=ws.max_row, column=2).fill = PatternFill("solid", fgColor="E4E9FB")
            ws.cell(row=ws.max_row, column=2).font = Font(bold=True)
        for col in (3, 14, 17):
            ws.cell(row=ws.max_row, column=col).alignment = Alignment(wrap_text=True, vertical="top")
    for col, w in zip("ABCDEFGHIJKLMNOPQRS", (9, 12, 30, 28, 12, 42, 7, 42, 10, 11, 42, 9, 22, 70, 20, 13, 50, 30, 11)):
        ws.column_dimensions[col].width = w
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "A2"

    ws2 = wb.create_sheet("Відфільтровано")
    ws2.append(["Домен", "Підпапки зі списку", "Сторінок у підпапках", "Відкинуто сторінок"])
    for h in parsed.get("hosts", []):
        ws2.append([h["host"], ", ".join(f["folder"] for f in h["folders"]) or "—",
                    sum(f["pages"] for f in h["folders"]), h["dropped"]])
    for h in parsed.get("bare", []):
        ws2.append([h, "(лише домен — підпапки шукались на сайті)", 0, 0])
    for col, w in zip("ABCD", (30, 44, 20, 18)):
        ws2.column_dimensions[col].width = w
    for c in ws2[1]:
        c.font = Font(bold=True)
    wb.save(path)


# ----------------------------------------------------------------------------
# Режим «Аналіз сторінок»: кожен URL зі списку як є, без фільтрів
# ----------------------------------------------------------------------------
def parse_pages(text):
    urls, seen, hosts, invalid = [], set(), set(), 0
    for tok in re.split(r"[\s,;]+", text or ""):
        tok = tok.strip().strip("'\"<>()[]")
        if not tok:
            continue
        if not re.match(r"^[a-z][a-z0-9+.-]*://", tok, re.I):
            tok = "https://" + tok
        p = urlparse(tok.split("#")[0])
        host = (p.netloc or "").lower()
        if not host or not _HOST_RE.match(host) or ("." not in host and ":" not in host):
            invalid += 1
            continue
        u = "%s://%s%s%s" % (p.scheme.lower(), host, p.path or "/", "?" + p.query if p.query else "")
        k = norm_url(u) + ("?" + p.query if p.query else "")
        if k in seen:
            continue
        seen.add(k)
        hosts.add(norm_host(host))
        urls.append(u)
    return {"mode": "pages", "urls": urls,
            "totals": {"pages": len(urls), "hosts": len(hosts), "invalid": invalid}}


def analyze_page(url, o, robots_for):
    pu = urlparse(url)
    host = norm_host(pu.netloc)
    row = _blank(host, url, "OK", "список", "")
    row["issues"] = []
    row.update(type="сторінка", folder=pu.path.strip("/"), chain=[], description="", h1="", alts=[],
               robots_meta="", x_robots="", robots_txt="", out=[])
    issues = row["issues"]

    def add(level, text):
        issues.append([level, text])

    def done():
        issues.sort(key=lambda x: 0 if x[0] == "FAIL" else 1)
        row["level"] = "FAIL" if any(i[0] == "FAIL" for i in issues) else ("WARN" if issues else "OK")
        return row

    r = http_get(url, o)
    if isinstance(r, Exception):
        add("FAIL", "запит не вдався: %s" % _short(r))
        return done()
    row["chain"] = [[h.status_code, h.url] for h in r.history] + [[r.status_code, r.url]]
    row["status"], row["final_url"] = r.status_code, r.url
    fin_host = norm_host(urlparse(r.url).netloc)
    if r.history and fin_host != host:
        row["out"].append({"to": r.url, "how": "%s-редірект" % r.history[0].status_code})
    elif r.history:
        add("WARN", "редірект: %s → %s" % (r.history[0].status_code, r.url))
    if r.status_code != 200:
        add("FAIL", "HTTP %s" % r.status_code)
        if not row["out"]:
            return done()
    p = parse_html(r.text)
    away = bool(r.history) and fin_host != host     # після редіректу це вже сторінка іншого домену
    row["exists"] = r.status_code == 200
    row.update(title=p.title, description=p.description, h1=p.h1.strip(), canonical=p.canonical,
               hreflang=len(p.alt), alts=[[l, h] for l, h in p.alt])
    row["brand"], row["brand_src"] = brand_from_page(fin_host, p)
    row["lang"], row["lang_src"] = page_lang(p, r.url)

    xr = str(r.headers.get("X-Robots-Tag", ""))
    row["x_robots"] = xr
    row["robots_meta"] = "; ".join("%s: %s" % (n, c) for n, c in p.robots)
    if "noindex" in xr.lower():
        add("FAIL", "noindex у заголовку X-Robots-Tag")
    if any("noindex" in c.lower() for _, c in p.robots):
        add("FAIL", "noindex у meta robots")
    rb = robots_for(fin_host, urlparse(r.url).scheme)
    if rb is not None:
        rp = RobotFileParser()
        rp.parse(rb.splitlines())
        ok = rp.can_fetch("Googlebot", r.url)
        row["robots_txt"] = "дозволено" if ok else "заборонено"
        if not ok:
            add("FAIL", "сторінку закрито в robots.txt для Googlebot")
    else:
        row["robots_txt"] = "немає robots.txt"

    me = norm_url(r.url)
    if not p.canonical:
        add("WARN", "немає canonical")
    else:
        cu = urljoin(r.url, p.canonical)
        ch = norm_host(urlparse(cu).netloc)
        if ch not in ("", fin_host):
            if not away:
                row["out"].append({"to": cu, "how": "canonical"})
        elif norm_url(cu) != me:
            add("WARN", "canonical веде на іншу сторінку цього сайту: %s" % cu)
    for lang, h in p.alt:
        hu = urljoin(r.url, h)
        if norm_host(urlparse(hu).netloc) not in ("", fin_host) and not away:
            row["out"].append({"to": hu, "how": "hreflang " + lang})
    if not p.title:
        add("WARN", "немає title")
    if not p.description:
        add("WARN", "немає meta description")
    if not row["h1"]:
        add("WARN", "немає H1 (або H1 — картинка без тексту)")

    # куди веде сторінка: перевіряємо головну ціль (редірект або canonical)
    main = next((x for x in row["out"] if x["how"] == "canonical" or x["how"].endswith("-редірект")), None)
    for x in row["out"]:
        x["state"] = ""
    if main and not main["how"].endswith("-редірект"):
        t = http_get(main["to"], o)
        if isinstance(t, Exception):
            main["state"] = "ціль недоступна: %s" % _short(t)
            add("FAIL", "canonical веде на %s, але ціль недоступна" % main["to"])
        else:
            back = norm_host(urlparse(t.url).netloc) == fin_host
            main["state"] = "HTTP %s%s" % (t.status_code, " → %s" % t.url if t.history else "")
            if back:
                add("FAIL", "canonical веде на %s, а та редіректить назад на цей домен (%s): Google такий "
                            "canonical зазвичай ігнорує" % (main["to"], t.url))
            elif t.status_code != 200:
                add("FAIL", "canonical веде на %s, а вона віддає HTTP %s" % (main["to"], t.status_code))
    if main:
        row["type"] = "донор"
    return done()


def run_pages(parsed, opts=None, progress=None):
    o = _opts(opts)
    urls = list(parsed["urls"])
    lock = threading.Lock()
    st = {"done": 0}
    cache = {}

    def robots_for(host, scheme):
        key = (scheme, host)
        with lock:
            if key in cache:
                return cache[key]
        rb = http_get("%s://%s/robots.txt" % (scheme or "https", host), o)
        val = rb.text if (not isinstance(rb, Exception) and rb.status_code == 200
                          and "<html" not in rb.text[:300].lower()) else None
        with lock:
            cache[key] = val
        return val

    def one(u):
        row = analyze_page(u, o, robots_for)
        with lock:
            st["done"] += 1
            if progress:
                progress(st["done"], len(urls))
        return row

    with ThreadPoolExecutor(max_workers=o["workers"]) as pool:
        rows = list(pool.map(one, urls))
    return rows


def out_text(x):
    return "%s (%s)%s" % (x["to"], x["how"], " — %s" % x["state"] if x.get("state") else "")


def write_pages_report(rows, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    fills = {"OK": "DFF5E7", "WARN": "FFF1CC", "FAIL": "FDE4E1"}
    wb = Workbook()
    ws = wb.active
    ws.title = "Сторінки"
    head = ["Статус", "Тип", "URL", "HTTP", "Редіректи", "Title", "Description", "H1", "Canonical",
            "hreflang", "Meta robots", "robots.txt", "Веде на інший домен", "Бренд", "Проблеми", "Мова сайту"]
    ws.append(head)
    for r in rows:
        ws.append([r["level"], r.get("type", ""), r["url"], r["status"],
                   " → ".join("%s %s" % (c, u) for c, u in r.get("chain", [])[:-1]) or "—",
                   r.get("title", ""), r.get("description", ""), r.get("h1", ""), r.get("canonical", ""),
                   "\n".join("%s → %s" % (l, h) for l, h in r.get("alts", [])) or "—",
                   "; ".join(x for x in (r.get("robots_meta", ""), r.get("x_robots", "")) if x) or "—",
                   r.get("robots_txt", ""),
                   "\n".join(out_text(x) for x in r.get("out", [])) or "—",
                   r.get("brand", ""),
                   "\n".join("%s: %s" % (l, t) for l, t in r["issues"]) or "—", r.get("lang", "")])
        c = ws.cell(row=ws.max_row, column=1)
        c.fill = PatternFill("solid", fgColor=fills.get(r["level"], "FFFFFF"))
        c.font = Font(bold=True)
        if r.get("type") == "донор":
            ws.cell(row=ws.max_row, column=2).fill = PatternFill("solid", fgColor="E4E9FB")
        for col in (5, 7, 10, 13, 15):
            ws.cell(row=ws.max_row, column=col).alignment = Alignment(wrap_text=True, vertical="top")
    for col, w in zip("ABCDEFGHIJKLMNO", (9, 11, 42, 7, 40, 40, 50, 30, 40, 44, 20, 12, 50, 16, 60)):
        ws.column_dimensions[col].width = w
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "A2"
    wb.save(path)
