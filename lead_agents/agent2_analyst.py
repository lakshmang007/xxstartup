"""Agent 2 - Analyst.

Reads each working website (homepage + up to 2 inner pages + sitemap) and:
  1. spots patterns of manual work (WhatsApp/phone ordering, PDF catalogues, UPI by hand...)
  2. spots automation already in place (cart, booking, payment gateway, chatbot)
  3. finds real contact details (phone, email, address, named person, GSTIN)
  4. finds the most recent update and what changed
  5. puts the business in a category

  python agent2_analyst.py [--limit 50] [--workers 4] [--redo]
"""
import argparse
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup

import config
from common import (PoliteFetcher, fetch_home, host_of, normalize_phone, normalize_url, now_stamp,
                    parse_date, read_rows, write_rows, yn)

# ---------- patterns ----------

WHATSAPP_LINK = re.compile(r"wa\.me/|api\.whatsapp\.com|web\.whatsapp\.com|whatsapp://", re.I)
WHATSAPP_TEXT = re.compile(r"\b(order|book|enquir\w*|message|chat|ping)\w*\W+(?:\w+\W+){0,5}?whatsapp"
                           r"|\bwhatsapp\W+(?:\w+\W+){0,5}?(order|book|enquir|catalog|menu)", re.I)
PHONE_ORDER = re.compile(r"\b(call|phone|dial|ring)\b(?:\W+\w+){0,4}?\W+(order|book|reserve|appointment|enquir|deliver)"
                         r"|\bfor\s+(orders?|bookings?|appointments?|home delivery|bulk orders?|enquiries)\b"
                         r"(?:\W+\w+){0,4}?\W+(call|phone|dial|contact|whatsapp)\b", re.I)
FORM_SHEET = re.compile(r"docs\.google\.com/forms|forms\.gle/|docs\.google\.com/spreadsheets|\.xlsx?[\"'?]", re.I)
UPI_MANUAL = re.compile(r"\b[\w.\-]{2,}@(ok(axis|hdfcbank|icici|sbi)|ybl|ibl|axl|paytm|upi|apl|icici|sbi|hdfcbank|"
                        r"axisbank|kotak|yesbank|freecharge|pt(hdfc|sbi|yes|axis))\b(?!\.\w)|\bupi id\b|\bscan (the |our |this )?qr\b"
                        r"|\bpay (via|using|through|by) (gpay|google pay|phonepe|paytm|upi)\b", re.I)
CART = re.compile(r"add[\s_-]?to[\s_-]?(cart|bag|basket)|/cart\b|/checkout\b|woocommerce-cart|cdn\.shopify\.com|"
                  r"snipcart|ecwid|shopping[\s_-]cart|data-product-id|mydukaan", re.I)
BOOKING = re.compile(r"calendly\.com|setmore\.com|simplybook|bookings\.zoho|zoho\.com/bookings|fresha\.com|picktime\.com|"
                     r"appointy\.com|squareup\.com/appointments|booksy\.com|acuityscheduling|youcanbook\.me|vagaro\.com|"
                     r"zenoti|opentable|/book-online|bookly|ameliabooking|wpamelia|latepoint|tablereservation", re.I)
CHAT = re.compile(r"tawk\.to|crisp\.chat|widget\.intercom|intercomcdn|freshchat|wati\.io|interakt|gallabox|zdassets|"
                  r"zopim|tidio|livechatinc|botpenguin|aisensy|kommunicate|haptik|yellow\.ai|manychat|landbot|wotnot|salesiq", re.I)
GATEWAYS = {
    "Razorpay": r"razorpay", "PayU": r"payu(money|biz)|secure\.payu\.in", "Paytm PG": r"securegw\.paytm|paytmpayments",
    "Cashfree": r"cashfree\.com", "CCAvenue": r"ccavenue\.com", "Instamojo": r"instamojo\.com",
    "PhonePe PG": r"mercury\.phonepe|api\.phonepe\.com", "Stripe": r"js\.stripe\.com", "BillDesk": r"billdesk\.com",
    "Easebuzz": r"easebuzz\.in", "PayPal": r"paypal\.com/sdk|paypalobjects\.com",
}
AGGREGATORS = {
    "Swiggy": r"swiggy\.com", "Zomato": r"zomato\.com", "Practo": r"practo\.com", "Magicpin": r"magicpin\.in",
    "Urban Company": r"urbancompany\.com", "Justdial": r"justdial\.com", "Amazon": r"amazon\.in",
    "Flipkart": r"flipkart\.com", "Meesho": r"meesho\.com", "Lybrate": r"lybrate\.com", "IndiaMART": r"indiamart\.com",
}
PRICE = re.compile(r"(?:₹|\brs\.?|\binr)\s?\d", re.I)
HOURS = re.compile(r"(opening|working|business|store|clinic|shop) hours|\btimings?\b|"
                   r"\b(mon|monday)\s*(?:-|to|–)\s*(sat|saturday|sun|sunday|fri|friday)\b|"
                   r"\b\d{1,2}(:\d\d)?\s*(am|pm)\s*(?:-|to|–)\s*\d{1,2}(:\d\d)?\s*(am|pm)", re.I)
PLACEHOLDER = re.compile(r"lorem ipsum|under construction|coming soon|just another wordpress site|hello world!|"
                         r"sample page|this is an example page|your (company|business) name", re.I)
PRODUCT_CLASS = re.compile(r"^(product|product-item|product-card|product_item|product-block|card-product|grid-product|"
                           r"product-grid-item|product-small|type-product|productitem)$")
LINK_HINTS = {
    "contact": r"contact|reach us|get in touch|find us|visit us",
    "catalog": r"product|shop|store|menu|services?\b|collection|catalog|catalogue|price|pricing|treatment|course|package",
    "about": r"about|our story|our team|doctors?\b|founder",
}

# identity
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
JUNK_EMAIL = re.compile(r"example\.|sentry|wixpress|domain\.com|email\.com|yourname|yourdomain|"
                        r"\.(png|jpe?g|gif|webp|svg)$|@2x|^test@", re.I)
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?(?:[6-9]\d{4}[\s-]?\d{5}|80[\s-]?\d{4}[\s-]?\d{4})(?!\d)")
PINCODE = re.compile(r"\b56\d{4}\b")
GSTIN = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
_NAME = r"[A-Z][a-z]+(?:[ ]+[A-Z][a-z]*\.?){0,2}"  # spaces only, so a name never runs onto the next line
_ROLE = r"(?:Founder|Co-?Founder|Proprietor|Owner|Managing Director|Director|CEO|Head Chef|Principal)"
PERSON = [
    (re.compile(rf"\bDr\.?[ ]+({_NAME})"), "Dr. {}"),
    (re.compile(rf"\b{_ROLE}[ ]*[:\-–,][ ]*({_NAME})"), "{}"),
    (re.compile(rf"\b({_NAME})[ ]*[,\-–(][ ]*{_ROLE}\b"), "{}"),
    (re.compile(rf"\b(?:[Ff]ounded|[Rr]un|[Mm]anaged|[Oo]wned) by[ ]+({_NAME})"), "{}"),
]
NOT_A_NAME = {"Our", "The", "About", "Contact", "Meet", "Home", "Us", "Your", "With", "Message", "From", "And"}

# freshness
_MON = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
MONTH_NUM = {m: i + 1 for i, m in enumerate(_MON.split("|"))}
DATE_DMY = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})[a-z]*\.?,?\s+(20\d\d)\b", re.I)
DATE_MDY = re.compile(rf"\b({_MON})[a-z]*\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d\d)\b", re.I)
DATE_ISO = re.compile(r"\b(20\d\d)-(\d{2})-(\d{2})\b")
DATE_NUM = re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](20\d\d)\b")  # Indian day/month/year
META_DATE = re.compile(r"(?:modified_time|updated_time|published_time|datemodified|datepublished)[\"']?\s*"
                       r"(?:content=|:)\s*[\"'](20\d\d-\d\d-\d\d)", re.I)
COPYRIGHT = re.compile(r"(?:©|&copy;|\(c\)|copyright)\s*(?:\d{4}\s*[-–]\s*)?(20\d\d)", re.I)


# ---------- reading pages ----------

BLOCK_TAGS = ["p", "div", "li", "br", "tr", "td", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
              "header", "footer", "nav", "ul", "ol", "table", "form", "address"]

def parse_page(res):
    html = res["html"]
    soup = BeautifulSoup(html, "html.parser")
    links = [(a["href"].strip(), a.get_text(" ", strip=True)) for a in soup.find_all("a", href=True)]
    iframes = " ".join(f.get("src", "") for f in soup.find_all("iframe"))
    has_search = bool(soup.find("input", attrs={"type": "search"})
                      or soup.find("input", attrs={"name": re.compile(r"^(s|q|search|query|keyword|search_query)$", re.I)})
                      or soup.find(attrs={"role": "search"}))
    has_contact_form = any(f.find("textarea") or f.find("input", attrs={"type": "email"}) for f in soup.find_all("form"))
    has_date_input = bool(soup.find("input", attrs={"type": re.compile(r"^(date|datetime-local|time)$", re.I)}))
    product_items = len(soup.find_all(class_=PRODUCT_CLASS))
    times = [t.get("datetime", "") for t in soup.find_all("time")]
    title_bits = [soup.title.get_text(" ", strip=True) if soup.title else ""]
    desc = soup.find("meta", attrs={"name": "description"})
    title_bits.append(desc.get("content", "") if desc else "")
    title_bits += [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2"])[:8]]
    for t in soup(["script", "style", "noscript", "svg", "template"]):
        t.decompose()
    for t in soup.find_all(BLOCK_TAGS):  # keep one line per block so patterns don't run across paragraphs
        t.insert_after("\n")
    text = re.sub(r"[ \t\r\f\v\xa0]+", " ", soup.get_text(" "))
    text = re.sub(r"\s*\n\s*", "\n", text).strip()
    return {"url": res["final_url"] or res["url"], "html": html, "headers": res["headers"], "links": links,
            "iframes": iframes, "text": text, "title_text": " ".join(title_bits).lower(), "times": times,
            "has_search": has_search, "has_contact_form": has_contact_form, "has_date_input": has_date_input,
            "product_items": product_items}


def pick_inner_pages(links, base_url):
    base_host = host_of(base_url)
    found = {}
    for href, text in links:
        if href.startswith(("mailto:", "tel:", "javascript:", "#", "whatsapp:")):
            continue
        full = urljoin(base_url, href).split("#")[0]
        if host_of(full) != base_host or full.rstrip("/") == base_url.rstrip("/"):
            continue
        if re.search(r"\.(pdf|jpe?g|png|gif|webp|zip|docx?|xlsx?)(\?|$)", full, re.I):
            continue
        label = f"{text} {unquote(urlparse(full).path)}".lower()
        for kind, pat in LINK_HINTS.items():
            if kind not in found and re.search(pat, label):
                found[kind] = full
    order = [found[k] for k in ("contact", "catalog", "about") if k in found]
    return list(dict.fromkeys(order))[:config.EXTRA_PAGES], "catalog" in found


# ---------- signals ----------

def detect_signals(pages, has_catalog_page):
    raw = "\n".join(p["html"] for p in pages)
    low = " ".join(p["text"] for p in pages).lower()
    links = [(h.lower(), t.lower()) for p in pages for h, t in p["links"]]
    hrefs = " ".join(h for h, _ in links)
    s = {
        "whatsapp": bool(WHATSAPP_LINK.search(raw) or WHATSAPP_TEXT.search(low)),
        "phone_order": bool(PHONE_ORDER.search(low)),
        "pdf_catalog": any(re.search(r"\.pdf(\?|$)", h) and
                           re.search(r"catalog|catalogue|menu|price|brochure|rate|product|list|order", h + " " + t)
                           for h, t in links),
        "form_sheet": bool(FORM_SHEET.search(raw)),
        "upi_manual": bool(UPI_MANUAL.search(low)),
        "cart": bool(CART.search(raw)),
        "booking": bool(BOOKING.search(raw)) or any(
            p["has_date_input"] and re.search(r"\b(book|appointment|reserv)", p["text"], re.I) for p in pages),
        "chat": bool(CHAT.search(raw)),
        "search": any(p["has_search"] for p in pages),
        "contact_form": any(p["has_contact_form"] for p in pages),
        "gateways": [n for n, pat in GATEWAYS.items() if re.search(pat, raw, re.I)],
        "aggregators": [n for n, pat in AGGREGATORS.items() if re.search(pat, hrefs)],
        "price_mentions": len(PRICE.findall(low)),
        "product_items": max(p["product_items"] for p in pages),
        "hours": bool(HOURS.search(low)),
        "placeholder": bool(PLACEHOLDER.search(low)),
        "catalog_page": has_catalog_page,
        "thin": len(pages[0]["text"]) < 400,
    }
    s["big_list"] = (s["product_items"] >= 12 or s["price_mentions"] >= 15) and not s["search"]
    return s


def describe(s):
    self_serve = s["cart"] or s["booking"]
    manual = []
    if s["whatsapp"] and not self_serve:
        manual.append("orders/enquiries over WhatsApp")
    if s["phone_order"]:
        manual.append("'call to order/book' text")
    if s["pdf_catalog"]:
        manual.append("PDF catalogue/menu/price list")
    if s["form_sheet"]:
        manual.append("Google Form or Excel sheet for orders")
    if s["upi_manual"] and not s["gateways"]:
        manual.append("UPI ID/QR payment checked by hand")
    if s["big_list"]:
        manual.append("long product/price list with no search")
    if s["aggregators"] and not self_serve:
        manual.append(f"sells only through {', '.join(s['aggregators'])} (commission)")
    if s["contact_form"] and not self_serve:
        manual.append("enquiry form only")
    auto = []
    if s["cart"]:
        auto.append("online cart/checkout")
    if s["booking"]:
        auto.append("online booking")
    if s["gateways"]:
        auto.append("payment gateway: " + ", ".join(s["gateways"]))
    if s["chat"]:
        auto.append("live chat/chatbot")
    if s["search"]:
        auto.append("site search")

    if s["cart"]:
        model = "Online store"
    elif s["booking"]:
        model = "Online booking"
    elif s["whatsapp"] or s["phone_order"] or s["pdf_catalog"] or s["form_sheet"] or s["upi_manual"]:
        model = "Manual ordering (WhatsApp/phone/PDF/form)"
    elif s["aggregators"]:
        model = "Sells via marketplaces"
    elif s["contact_form"]:
        model = "Enquiry form only"
    else:
        model = "Brochure / info only"
    return model, "; ".join(manual), "; ".join(auto)


def find_identity(pages):
    text = " ".join(p["text"] for p in pages)
    hrefs = [h for p in pages for h, _ in p["links"]]
    emails = {h[7:].split("?")[0].strip().lower() for h in hrefs if h.lower().startswith("mailto:")}
    emails |= {e.lower() for e in EMAIL.findall(text)}
    emails = sorted(e for e in emails if e and not JUNK_EMAIL.search(e))
    phones = {normalize_phone(h[4:]) for h in hrefs if h.lower().startswith("tel:")}
    phones |= {normalize_phone(m) for m in PHONE.findall(text)}
    phones = sorted(p for p in phones if p)
    iframes = " ".join(p["iframes"] for p in pages).lower()
    has_map = "google.com/maps" in iframes or "maps.google" in iframes
    address = bool(PINCODE.search(text)) or has_map
    person = ""
    for rx, fmt in PERSON:
        for m in rx.finditer(text):
            name = m.group(1).strip()
            if name.split()[0] not in NOT_A_NAME and len(name) > 3:
                person = fmt.format(name)
                break
        if person:
            break
    gst = GSTIN.search(text)
    return {"email_on_site": ", ".join(emails[:3]), "phone_on_site": ", ".join(phones[:3]),
            "address_on_site": yn(address), "named_person": person, "gstin": gst.group(0) if gst else ""}


# ---------- freshness ----------

def _safe_date(y, m, d):
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def dates_in_text(text):
    found = []
    for rx, order in ((DATE_DMY, "dmy"), (DATE_MDY, "mdy"), (DATE_ISO, "ymd"), (DATE_NUM, "dmy_num")):
        for m in rx.finditer(text):
            if order == "dmy":
                d = _safe_date(m[3], MONTH_NUM[m[2][:3].lower()], m[1])
            elif order == "mdy":
                d = _safe_date(m[3], MONTH_NUM[m[1][:3].lower()], m[2])
            elif order == "ymd":
                d = _safe_date(m[1], m[2], m[3])
            else:
                d = _safe_date(m[3], m[2], m[1])
            if d:
                snippet = " ".join(text[max(0, m.start() - 40): m.end() + 20].split())
                found.append((d, snippet))
    return found


def _sitemap_entries(xml):
    out = []
    for block in re.findall(r"<(?:\w+:)?(?:url|sitemap)\b[^>]*>(.*?)</(?:\w+:)?(?:url|sitemap)>", xml, re.S | re.I):
        loc = re.search(r"<loc>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</loc>", block, re.S | re.I)
        mod = re.search(r"<(?:\w+:)?lastmod>\s*(.*?)\s*</", block, re.S | re.I)
        if loc:
            out.append((loc[1].strip(), parse_date(mod[1]) if mod else None))
    return out


def sitemap_latest(fetcher, base_url):
    """Most recently changed page listed in the sitemap: (url, date) or None. At most 2 requests."""
    listed = fetcher.robots(base_url).site_maps() or []
    res = fetcher.get(listed[0] if listed else urljoin(base_url, "/sitemap.xml"))
    xml = res["html"] if res["ok"] else ""
    if re.search(r"<(?:\w+:)?sitemapindex", xml, re.I):
        children = _sitemap_entries(xml)
        if not children:
            return None
        child = max(children, key=lambda e: e[1] or date.min)
        res = fetcher.get(child[0])
        xml = res["html"] if res["ok"] else ""
    today = date.today()
    entries = [e for e in _sitemap_entries(xml) if e[1] and e[1] <= today]
    return max(entries, key=lambda e: e[1]) if entries else None


def find_freshness(pages, fetcher, base_url):
    today = date.today()
    candidates = []  # (date, source, what)
    for p in pages:
        for d, snip in dates_in_text(p["text"]):
            candidates.append((d, "date on page", snip))
        for t in p["times"]:
            d = parse_date(t)
            if d:
                candidates.append((d, "page date tag", p["url"]))
        for m in META_DATE.finditer(p["html"]):
            d = parse_date(m[1])
            if d:
                candidates.append((d, "page metadata", p["url"]))
        lm = p["headers"].get("last-modified")
        if lm:
            try:
                d = parsedate_to_datetime(lm).date()
                if d < today - timedelta(days=2):  # dynamic pages report 'now', which tells us nothing
                    candidates.append((d, "server header", p["url"]))
            except (TypeError, ValueError):
                pass
    sm = sitemap_latest(fetcher, base_url)
    if sm:
        candidates.append((sm[1], "sitemap", unquote(urlparse(sm[0]).path) or "/"))
    candidates = [c for c in candidates if date(2005, 1, 1) <= c[0] <= today]

    years = [int(y) for p in pages for y in COPYRIGHT.findall(p["text"]) if int(y) <= today.year]
    out = {"copyright_year": max(years) if years else ""}
    if candidates:
        d, source, what = max(candidates, key=lambda c: c[0])
        out.update(last_update_date=d.isoformat(), last_update_source=source, last_update_what=what[:120])
    else:
        out.update(last_update_date="", last_update_source="copyright year only (weak)" if years else "unknown",
                   last_update_what="")
    return out


# ---------- category ----------

def categorize(row, title_text, body_text):
    scores = {}
    types = set(filter(None, row.get("place_types", "").split("|")))
    for cat, spec in config.CATEGORIES.items():
        sc = 0.0
        pt = set(spec["place_types"])
        if row.get("primary_type") in pt:
            sc += 4
        elif types & pt:
            sc += 2
        if row.get("category_searched") == cat:
            sc += 2
        for kw in spec["keywords"]:
            pat = r"\b" + re.escape(kw) + r"\b"
            if title_text and re.search(pat, title_text):
                sc += 2
            if body_text:
                sc += min(len(re.findall(pat, body_text)), 3) * 0.5
        scores[cat] = sc
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    (best, top), (_, second) = ranked[0], ranked[1]
    if top < 2:
        return "Uncategorized", "low"
    conf = "high" if top >= 6 and top - second >= 2 else "medium" if top - second >= 1 else "low"
    return best, conf


# ---------- run ----------

def analyze(row, fetcher):
    out = {"analyzed_at": now_stamp()}
    if row.get("site_live") != "yes":
        cat, conf = categorize(row, "", "")
        return {**out, "category": cat, "category_confidence": conf, "business_model": "No working website"}

    home = fetch_home(fetcher, row["website"])
    if not home["ok"]:
        return {**out, "business_model": "Could not re-read website", "pages_read": 0}
    base = home["final_url"] or normalize_url(row["website"])
    pages = [parse_page(home)]
    inner, has_catalog_page = pick_inner_pages(pages[0]["links"], base)
    for link in inner:
        res = fetcher.get(link)
        if res["ok"] and res["html"]:
            pages.append(parse_page(res))

    s = detect_signals(pages, has_catalog_page)
    model, manual, auto = describe(s)
    cat, conf = categorize(row, pages[0]["title_text"], pages[0]["text"].lower())
    return {
        **out, "category": cat, "category_confidence": conf, "business_model": model,
        "manual_signals": manual, "automation_signals": auto,
        "has_whatsapp": yn(s["whatsapp"]), "has_phone_ordering": yn(s["phone_order"]),
        "has_pdf_catalog": yn(s["pdf_catalog"]), "has_form_or_sheet_ordering": yn(s["form_sheet"]),
        "has_upi_manual": yn(s["upi_manual"] and not s["gateways"]), "big_list_no_search": yn(s["big_list"]),
        "has_online_cart": yn(s["cart"]), "has_online_booking": yn(s["booking"]),
        "has_live_chat": yn(s["chat"]), "has_site_search": yn(s["search"]),
        "has_contact_form": yn(s["contact_form"]), "payment_gateways": ", ".join(s["gateways"]),
        "aggregator_links": ", ".join(s["aggregators"]),
        "price_mentions": s["price_mentions"], "product_items": s["product_items"],
        "has_catalog_page": yn(s["catalog_page"]), "has_hours": yn(s["hours"]),
        "placeholder_text": yn(s["placeholder"]), "thin_html": yn(s["thin"]),
        "pages_read": len(pages),
        **find_identity(pages), **find_freshness(pages, fetcher, base),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Agent 2 - Analyst")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--redo", action="store_true", help="analyse again even if already done")
    args = ap.parse_args(argv)

    rows = read_rows()
    todo = [r for r in rows if r.get("checked_at") and (args.redo or not r.get("analyzed_at"))]
    if args.limit:
        todo = todo[:args.limit]
    if not todo:
        print("Nothing to analyse. Run Agent 1 (search/import, then inspect) first.")
        return
    print(f"Analysing {len(todo)} businesses with {args.workers} workers")
    fetcher = PoliteFetcher()
    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(analyze, r, fetcher): r for r in todo}
        for fut in as_completed(futures):
            row = futures[fut]
            try:
                row.update(fut.result())
            except Exception as e:  # one bad site must not stop the run
                row.update(analyzed_at=now_stamp(), business_model=f"analyser error: {type(e).__name__}")
            done += 1
            print(f"  [{done}/{len(todo)}] {row.get('category', ''):<24} {row.get('business_model', ''):<42} "
                  f"{row.get('website', '')}")
            if done % 25 == 0:
                write_rows(rows)
    write_rows(rows)


if __name__ == "__main__":
    main()
