"""Shared helpers: the master sheet (CSV), polite web fetching, and small cleaners."""
import csv
import hashlib
import json
import os
import re
import threading
import time
from datetime import date, datetime
from pathlib import Path
from urllib import robotparser
from urllib.parse import urlparse

import requests

import config

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("LEADS_DATA_DIR", ROOT / "data"))
CACHE_DIR = DATA_DIR / "cache"
MASTER_CSV = DATA_DIR / "master.csv"

# Column order of the master sheet. Each agent fills its own block.
MASTER_COLUMNS = [
    # Agent 1: who the business is
    "business_name", "category_searched", "locality", "address", "phone", "website",
    "google_rating", "review_count", "place_id", "primary_type", "place_types",
    "business_status", "source", "date_found",
    "name_ok", "address_ok", "phone_ok", "data_valid",
    # Agent 1: the website check
    "site_live", "http_status", "final_url", "https", "mobile_ready", "response_time_s",
    "page_kb", "platform", "platform_detail", "checked_at",
    # Agent 2: patterns and category
    "category", "category_confidence", "business_model", "manual_signals", "automation_signals",
    "has_whatsapp", "has_phone_ordering", "has_pdf_catalog", "has_form_or_sheet_ordering",
    "has_upi_manual", "big_list_no_search", "has_online_cart", "has_online_booking",
    "has_live_chat", "has_site_search", "has_contact_form", "payment_gateways", "aggregator_links",
    "email_on_site", "phone_on_site", "address_on_site", "named_person", "gstin",
    "price_mentions", "product_items", "has_catalog_page", "has_hours", "placeholder_text",
    "thin_html", "copyright_year", "last_update_date", "last_update_source", "last_update_what",
    "pages_read", "analyzed_at",
    # Agent 3: scores
    "score_automation_gap", "score_ui_ux", "score_real_identity", "score_catalog_info",
    "score_recent_update", "pagespeed_mobile", "lead_score", "eligible", "rank_overall",
    "rank_in_category", "score_reasons",
    # Agent 4: Claude's Pass-2 review
    "ai_demo_fit", "ai_category_check", "ai_review", "ai_reviewed_at",
    # You: notes from your manual (Pass 2) look
    "notes",
]

# Links that point to a listing on someone else's platform, not the business's own website.
AGGREGATOR_DOMAINS = (
    "instagram.com", "facebook.com", "fb.com", "linktr.ee", "wa.me", "whatsapp.com",
    "zomato.com", "swiggy.com", "justdial.com", "practo.com", "sulekha.com", "indiamart.com",
    "business.site", "google.com", "goo.gl", "g.page", "youtube.com", "twitter.com", "x.com",
    "linkedin.com", "magicpin.in", "dineout.co.in", "eazydiner.com", "urbancompany.com",
    "lybrate.com", "tradeindia.com",
)
# Website builders where each business has its own site under a path on one shared host. A site here is the
# business's own website (not an aggregator listing), but the duplicate check has to use the full link.
SHARED_SITE_HOSTS = ("sites.google.com",)


def yn(flag):
    return "yes" if flag else "no"


def now_stamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def parse_date(text):
    """Return a date from '2026-09-14...' style text, or None."""
    m = re.match(r"\s*(\d{4})-(\d{2})-(\d{2})", text or "")
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


# ---------- master sheet ----------

# Excel runs a CSV cell that starts with one of these as a formula ("- new menu" shows #NAME?, "=HYPERLINK(...)"
# becomes a live link). write_rows puts one space in front of such cells so Excel keeps them as text;
# read_rows takes it off again.
FORMULA_START = ("=", "+", "-", "@")


def _to_cell(value):
    return " " + value if isinstance(value, str) and value.startswith(FORMULA_START) else value


def _from_cell(value):
    return value[1:] if isinstance(value, str) and value.startswith(" ") and value[1:].startswith(FORMULA_START) else value


def read_rows(path=MASTER_CSV):
    path = Path(path)
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [{k: _from_cell(v) for k, v in r.items()} for r in csv.DictReader(f)]


def write_rows(rows, path=MASTER_CSV, columns=None):
    """Save rows as CSV (opens in Excel and Google Sheets). Writes to a temp file first so a crash can't half-write."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = list(columns or MASTER_COLUMNS)
    if not columns:  # keep any extra columns you added by hand
        for r in rows:
            for k in r:
                if k not in cols:
                    cols.append(k)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: _to_cell(r.get(c, "")) for c in cols})
    try:
        tmp.replace(path)
    except PermissionError:
        backup = path.with_name(f"{path.stem}_{datetime.now():%H%M%S}{path.suffix}")
        tmp.replace(backup)
        print(f"  ! {path.name} is open in another program (Excel?). Saved to {backup.name} instead.")


# ---------- cleaners ----------

def normalize_url(url):
    url = (url or "").strip()
    if url and not re.match(r"^https?://", url, re.I):
        url = "http://" + url
    return url


def host_of(url):
    """'https://www.Shop.in:8080/x' -> 'shop.in:8080' (used to spot the same website twice)."""
    netloc = urlparse(normalize_url(url)).netloc.lower()
    return netloc.removeprefix("www.")


def _host(url):
    return (urlparse(normalize_url(url)).hostname or "").lower().removeprefix("www.")


def is_aggregator(url):
    host = _host(url)
    if host in SHARED_SITE_HOSTS:
        return False
    return any(host == d or host.endswith("." + d) for d in AGGREGATOR_DOMAINS)


def site_key(url):
    """Duplicate check key: the host, or the full link for shared hosts such as instagram.com or sites.google.com."""
    if is_aggregator(url) or _host(url) in SHARED_SITE_HOSTS:
        return normalize_url(url).lower().rstrip("/")
    return host_of(url)


def normalize_phone(raw):
    """Indian numbers -> '+91 98450 12345'. Returns '' if it isn't a valid-looking number.

    The spaces matter: Excel turns '+919845012345' into the number 9.19845E+11 and drops the '+'.
    """
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("1800") and len(digits) in (10, 11):
        return f"{digits[:4]} {digits[4:7]} {digits[7:]}"  # toll-free, e.g. 1800 419 0000
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 13 and digits.startswith("091"):
        digits = digits[3:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10 and digits[0] in "23456789":
        return f"+91 {digits[:5]} {digits[5:]}"
    return ""


# ---------- polite fetching ----------

class PoliteFetcher:
    """Downloads public pages one at a time per website.

    - reads robots.txt first and skips pages it disallows
    - waits DELAY_SECONDS (or the site's Crawl-delay) between requests to the same site
    - caches pages on disk so Agent 2 reuses what Agent 1 already downloaded
    """

    def __init__(self, use_cache=True):
        self.use_cache = use_cache
        self._local = threading.local()
        self._lock = threading.Lock()
        self._robots = {}
        self._next_slot = {}
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def _session(self):
        s = getattr(self._local, "session", None)
        if s is None:
            s = requests.Session()
            s.headers.update({"User-Agent": config.USER_AGENT, "Accept-Language": "en-IN,en;q=0.8"})
            self._local.session = s
        return s

    def _wait_turn(self, host, delay):
        with self._lock:
            start = max(time.monotonic(), self._next_slot.get(host, 0.0))
            self._next_slot[host] = start + max(config.DELAY_SECONDS, delay)
        time.sleep(max(0.0, start - time.monotonic()))

    def robots(self, url):
        p = urlparse(normalize_url(url))
        origin = f"{p.scheme}://{p.netloc}"
        with self._lock:
            if origin in self._robots:
                return self._robots[origin]
        rp = robotparser.RobotFileParser()
        try:
            self._wait_turn(p.netloc, 0)
            r = self._session().get(origin + "/robots.txt", timeout=config.TIMEOUT_SECONDS)
            if r.status_code in (401, 403):
                rp.disallow_all = True
            elif r.status_code >= 400 or "html" in r.headers.get("content-type", ""):
                rp.allow_all = True
            else:
                rp.parse(r.text.splitlines())
        except requests.RequestException:
            rp.allow_all = True  # no robots.txt reachable; the page fetch will show if the site is down
        with self._lock:
            self._robots[origin] = rp
        return rp

    def get(self, url):
        """Returns a dict: ok, status, final_url, html, headers, elapsed, error."""
        url = normalize_url(url)
        cache_file = CACHE_DIR / (hashlib.sha1(url.encode()).hexdigest() + ".json")
        if self.use_cache and cache_file.exists():
            if (time.time() - cache_file.stat().st_mtime) / 86400 <= config.CACHE_DAYS:
                return json.loads(cache_file.read_text(encoding="utf-8"))

        result = {"url": url, "ok": False, "status": 0, "final_url": "", "html": "",
                  "headers": {}, "elapsed": 0.0, "error": "", "fetched": now_stamp()}
        rp = self.robots(url)
        if not rp.can_fetch(config.USER_AGENT, url):
            result["error"] = "robots.txt asks bots not to visit"
            return result

        delay = min(float(rp.crawl_delay(config.USER_AGENT) or 0), 30.0)
        self._wait_turn(urlparse(url).netloc, delay)
        t0 = time.monotonic()
        try:
            with self._session().get(url, timeout=config.TIMEOUT_SECONDS, stream=True) as r:
                body = b""
                for chunk in r.iter_content(65536):
                    body += chunk
                    if len(body) >= config.MAX_PAGE_BYTES:
                        break
                result.update(status=r.status_code, final_url=r.url, ok=r.status_code < 400,
                              headers={k.lower(): v for k, v in r.headers.items()},
                              html=body.decode(_charset(r.headers, body), errors="replace"))
        except requests.exceptions.SSLError:
            result["error"] = "SSL certificate error"
        except requests.exceptions.Timeout:
            result["error"] = "timed out"
        except requests.exceptions.ConnectionError:
            result["error"] = "could not connect"
        except requests.RequestException as e:
            result["error"] = type(e).__name__
        result["elapsed"] = round(time.monotonic() - t0, 2)
        cache_file.write_text(json.dumps(result), encoding="utf-8")
        return result


def fetch_home(fetcher, url):
    """Homepage fetch used by Agents 1 and 2 (same calls, so Agent 2 hits the cache)."""
    url = normalize_url(url)
    res = fetcher.get(url)
    if res["error"] == "could not connect" and url.startswith("http://"):
        res = fetcher.get("https://" + url[len("http://"):])
    return res


def _charset(headers, body):
    m = re.search(r"charset=([\w-]+)", headers.get("content-type", ""), re.I)
    name = m[1] if m else ""
    if not name:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4000], re.I)
        name = m[1].decode("ascii", "ignore") if m else "utf-8"
    try:
        "".encode(name)
    except LookupError:
        name = "utf-8"
    return name
