"""Agent 1 - Scout.

Finds Bangalore businesses, checks their name/address/phone, then visits each website
and tags the platform it is built on (WordPress, Shopify, Wix, Other builder, Custom, None).

  python agent1_scout.py search  [--localities 40] [--categories all] [--target 1000]
  python agent1_scout.py import  my_leads.csv --source "Justdial (manual)"
  python agent1_scout.py inspect [--limit 50] [--workers 4] [--redo]
"""
import argparse
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import requests

import config
from common import (DATA_DIR, MASTER_CSV, PoliteFetcher, fetch_home, host_of, is_aggregator, normalize_phone,
                    normalize_url, now_stamp, read_rows, site_key, write_rows, yn)

PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
PLACES_FIELDS = ",".join([
    "places.id", "places.displayName", "places.formattedAddress", "places.nationalPhoneNumber",
    "places.websiteUri", "places.rating", "places.userRatingCount", "places.primaryType",
    "places.types", "places.businessStatus", "nextPageToken",
])

# (bucket, name, fingerprints). Checked in order against the page HTML and response headers.
PLATFORM_RULES = [
    ("Shopify", "Shopify", [r"cdn\.shopify\.com", r"shopify\.theme", r"myshopify\.com", r"x-shopify-stage"]),
    ("Wix", "Wix", [r"static\.wixstatic\.com", r"x-wix-request-id", r"wix-bolt", r"_wixcss",
                    r'generator" content="wix']),
    ("WordPress", "WordPress", [r"/wp-content/", r"/wp-includes/", r'generator" content="wordpress',
                                r"wp-json"]),
    ("Other builder", "Squarespace", [r"static1\.squarespace\.com", r"squarespace-cdn"]),
    ("Other builder", "Webflow", [r"data-wf-site", r"website-files\.com"]),
    ("Other builder", "GoDaddy Website Builder", [r"img1\.wsimg\.com", r"godaddy website builder"]),
    ("Other builder", "Zoho Sites", [r"zohositescontent", r'generator" content="zoho']),
    ("Other builder", "Dukaan", [r"mydukaan"]),
    ("Other builder", "Hostinger Builder", [r"zyrosite", r'generator" content="hostinger']),
    ("Other builder", "Google Sites", [r"sites\.google\.com", r"gstatic\.com/atari"]),
    ("Other builder", "Blogger", [r"blogger\.com/static", r"\.blogspot\.com"]),
    ("Other builder", "Weebly", [r"weebly\.com", r"editmysite\.com"]),
    ("Other builder", "Strikingly", [r"strikinglycdn\.com"]),
    ("Other builder", "Jimdo", [r"jimdo"]),
    ("Other builder", "BigCommerce", [r"bigcommerce\.com"]),
    ("Custom", "Magento", [r"mage/cookies", r"magento"]),
    ("Custom", "Drupal", [r'generator" content="drupal', r"/sites/default/files/"]),
    ("Custom", "Joomla", [r'generator" content="joomla', r"/media/jui/"]),
]
EXTRA_TECH = [
    ("WooCommerce", r"woocommerce"), ("Elementor", r"elementor"), ("Next.js", r"/_next/static"),
    ("React", r"data-reactroot|react-dom"), ("Angular", r"ng-version"), ("Laravel", r"laravel_session"),
    ("PHP", r"x-powered-by: php"), ("ASP.NET", r"asp\.net"),
]
DEAD_PAGE = re.compile(
    r"domain (is )?(for sale|parked)|buy this domain|this domain may be for sale|sedoparking|"
    r"parkingcrew|hugedomains|account (has been )?suspended|apache2 (ubuntu|debian) default page|"
    r"welcome to nginx|<title>\s*index of /|default web site page", re.I)


# ---------- search ----------

DONE_QUERIES = DATA_DIR / "searched_queries.txt"  # queries already searched, so a rerun doesn't pay for them again


def places_post(api_key, body, tries=4):
    """POST one Places request. Rate limits (429), server errors (5xx) and network drops are retried after 2, 4, 8 s."""
    for attempt in range(tries):
        try:
            r = requests.post(PLACES_URL, json=body, timeout=30, headers={
                "X-Goog-Api-Key": api_key, "X-Goog-FieldMask": PLACES_FIELDS})
            if r.status_code != 429 and r.status_code < 500:
                return r
            problem = f"error {r.status_code}: {r.text[:300]}"
        except (requests.ConnectionError, requests.Timeout) as e:
            problem = f"not reachable ({type(e).__name__})"
        if attempt < tries - 1:
            wait = 2 ** (attempt + 1)
            print(f"  Places API {problem.split(':')[0]}, trying again in {wait} s")
            time.sleep(wait)
    raise RuntimeError(f"Places API {problem}")


def places_search(api_key, query, pages):
    token = None
    for _ in range(pages):
        body = {
            "textQuery": query, "pageSize": 20, "regionCode": "IN", "languageCode": "en",
            "locationBias": {"circle": {
                "center": {"latitude": config.CITY_CENTER[0], "longitude": config.CITY_CENTER[1]},
                "radius": float(config.CITY_RADIUS_M)}},
        }
        if token:
            body["pageToken"] = token
        r = places_post(api_key, body)
        if r.status_code != 200:
            raise RuntimeError(f"Places API error {r.status_code}: {r.text[:300]}")
        data = r.json()
        yield from data.get("places", [])
        token = data.get("nextPageToken")
        if not token:
            return
        time.sleep(1)


def validate(row):
    """Checks name, address and phone. Fills name_ok/address_ok/phone_ok/data_valid."""
    name_ok = bool(row.get("business_name", "").strip())
    addr = row.get("address", "")
    address_ok = bool(re.search(r"\b56\d{4}\b", addr) or re.search(r"bengaluru|bangalore", addr, re.I))
    phone = normalize_phone(row.get("phone", ""))
    if phone:
        row["phone"] = phone
    row.update(name_ok=yn(name_ok), address_ok=yn(address_ok), phone_ok=yn(phone))
    good = name_ok + address_ok + bool(phone)
    row["data_valid"] = "yes" if good == 3 else "partial" if name_ok and good == 2 else "no"
    return row


def cmd_search(args):
    api_key = os.environ.get("GOOGLE_PLACES_API_KEY")
    if not api_key:
        sys.exit("Set GOOGLE_PLACES_API_KEY first (see README), or add leads by hand with the import command.")
    rows = read_rows()
    seen = {r["place_id"] for r in rows if r.get("place_id")}
    seen |= {site_key(r["website"]) for r in rows if r.get("website")}
    with_site = sum(1 for r in rows if r.get("website"))
    cats = list(config.CATEGORIES) if args.categories == "all" else [c.strip() for c in args.categories.split(",")]
    for c in cats:
        if c not in config.CATEGORIES:
            sys.exit(f"Unknown category '{c}'. Choose from: {', '.join(config.CATEGORIES)}")

    jobs = [(loc, cat) for loc in config.LOCALITIES[:args.localities] for cat in cats]
    done = set(DONE_QUERIES.read_text(encoding="utf-8").splitlines()) if DONE_QUERIES.exists() else set()
    print(f"Searching {args.localities} localities x {len(cats)} categories, stopping at {args.target} websites")
    skipped = 0
    for loc, cat in jobs:
        if with_site >= args.target:
            break
        query = f"{config.CATEGORIES[cat]['search']} in {loc}, {config.CITY}"
        if query in done:
            skipped += 1
            continue
        new = 0
        try:
            results = list(places_search(api_key, query, args.pages))
        except RuntimeError as e:
            write_rows(rows)
            sys.exit(f"{e}\nStopped. Everything found so far is saved; run the same command again to continue.")
        for p in results:
            site = p.get("websiteUri", "")
            if p.get("businessStatus") == "CLOSED_PERMANENTLY":
                continue
            if not site and not args.keep_no_website:
                continue
            if p["id"] in seen or (site and site_key(site) in seen):
                continue  # already listed (often another branch with the same website)
            seen.add(p["id"])
            if site:
                seen.add(site_key(site))
                with_site += 1
            rows.append(validate({
                "business_name": p.get("displayName", {}).get("text", ""),
                "category_searched": cat, "locality": loc,
                "address": p.get("formattedAddress", ""),
                "phone": p.get("nationalPhoneNumber", ""),
                "website": site,
                "google_rating": p.get("rating", ""),
                "review_count": p.get("userRatingCount", ""),
                "place_id": p["id"],
                "primary_type": p.get("primaryType", ""),
                "place_types": "|".join(p.get("types", [])),
                "business_status": p.get("businessStatus", ""),
                "source": "Google Places API",
                "date_found": date.today().isoformat(),
            }))
            new += 1
        print(f"  {query}: +{new}  (websites so far: {with_site})")
        write_rows(rows)  # save after every query, so a stop loses nothing
        with DONE_QUERIES.open("a", encoding="utf-8") as f:
            f.write(query + "\n")
    if skipped:
        print(f"Skipped {skipped} queries searched in an earlier run (delete {DONE_QUERIES.name} to search them again)")
    write_rows(rows)
    print(f"Done. {len(rows)} rows in {MASTER_CSV}")


# ---------- import ----------

HEADER_ALIASES = {
    "business_name": ["business_name", "name", "business", "company", "shop_name"],
    "website": ["website", "url", "site", "web", "website_url"],
    "phone": ["phone", "mobile", "phone_number", "contact", "contact_number"],
    "address": ["address", "full_address"],
    "locality": ["locality", "area", "location"],
    "category_searched": ["category", "category_searched", "type"],
    "google_rating": ["google_rating", "rating"],
    "review_count": ["review_count", "reviews"],
    "source": ["source"],
}


def cmd_import(args):
    import csv
    with open(args.file, newline="", encoding="utf-8-sig") as f:
        incoming = list(csv.DictReader(f))
    rows = read_rows()
    seen = {site_key(r["website"]) for r in rows if r.get("website")}
    added = skipped = 0
    for raw in incoming:
        clean = {k.strip().lower().replace(" ", "_"): (v or "").strip() for k, v in raw.items() if k}
        row = {}
        for field, names in HEADER_ALIASES.items():
            row[field] = next((clean[n] for n in names if clean.get(n)), "")
        if not row["website"] or site_key(row["website"]) in seen:
            skipped += 1
            continue
        row["website"] = normalize_url(row["website"])
        row["source"] = row["source"] or args.source
        row["date_found"] = date.today().isoformat()
        seen.add(site_key(row["website"]))
        rows.append(validate(row))
        added += 1
    write_rows(rows)
    print(f"Imported {added} new rows, skipped {skipped} (no website or already listed).")


# ---------- inspect ----------

def detect_platform(html, headers):
    hay = html.lower() + "\n" + "\n".join(f"{k}: {v}" for k, v in headers.items()).lower()
    found = [(bucket, name) for bucket, name, pats in PLATFORM_RULES if any(re.search(p, hay) for p in pats)]
    extras = [name for name, pat in EXTRA_TECH if re.search(pat, hay)]
    if found:
        bucket = found[0][0]
        detail = ", ".join([n for _, n in found] + extras)
    else:
        bucket = "Custom"
        detail = ", ".join(extras) if extras else "no known site builder found"
    return bucket, detail


def inspect_site(row, fetcher):
    url = normalize_url(row.get("website", ""))
    out = {"checked_at": now_stamp()}
    if not url:
        return {**out, "site_live": "no", "platform": "None", "platform_detail": "no website listed"}
    if is_aggregator(url):
        return {**out, "site_live": "no", "platform": "None",
                "platform_detail": f"only a {host_of(url)} page, no own website"}

    res = fetch_home(fetcher, url)
    html, headers = res["html"], res["headers"]
    out.update(http_status=res["status"] or "", final_url=res["final_url"],
               response_time_s=res["elapsed"], page_kb=round(len(html) / 1024))
    if res["error"].startswith("robots"):
        return {**out, "site_live": "unknown", "platform": "Unknown", "platform_detail": res["error"]}
    if not res["ok"] or len(html) < 200:
        return {**out, "site_live": "no", "platform": "None",
                "platform_detail": res["error"] or f"HTTP {res['status']}"}
    if is_aggregator(res["final_url"]):
        return {**out, "site_live": "no", "platform": "None",
                "platform_detail": f"redirects to {host_of(res['final_url'])}"}
    if DEAD_PAGE.search(html[:20000]):
        return {**out, "site_live": "no", "platform": "None", "platform_detail": "parked, suspended or default server page"}

    bucket, detail = detect_platform(html, headers)
    mobile = re.search(r"<meta[^>]+name=[\"']viewport[\"'][^>]*width=device-width", html, re.I) or \
        re.search(r"<meta[^>]+content=[\"'][^\"']*width=device-width[^>]+name=[\"']viewport", html, re.I)
    return {**out, "site_live": "yes", "https": yn(res["final_url"].startswith("https://")),
            "mobile_ready": yn(mobile), "platform": bucket, "platform_detail": detail}


def cmd_inspect(args):
    rows = read_rows()
    todo = [r for r in rows if args.redo or not r.get("checked_at")]
    if args.limit:
        todo = todo[:args.limit]
    print(f"Checking {len(todo)} websites with {args.workers} workers (polite: {config.DELAY_SECONDS}s per site)")
    fetcher = PoliteFetcher(use_cache=not args.redo)
    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(inspect_site, r, fetcher): r for r in todo}
        for fut in as_completed(futures):
            row = futures[fut]
            try:
                row.update(fut.result())
            except Exception as e:  # one bad site must not stop the run
                row.update(checked_at=now_stamp(), site_live="unknown", platform="Unknown",
                           platform_detail=f"checker error: {type(e).__name__}")
            done += 1
            print(f"  [{done}/{len(todo)}] {row.get('platform', ''):<13} {row.get('website', '')}")
            if done % 25 == 0:
                write_rows(rows)
    write_rows(rows)
    counts = {}
    for r in rows:
        counts[r.get("platform") or "not checked"] = counts.get(r.get("platform") or "not checked", 0) + 1
    print("Platforms:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda x: -x[1])))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Agent 1 - Scout")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="find businesses with the Google Places API")
    s.add_argument("--localities", type=int, default=len(config.LOCALITIES))
    s.add_argument("--categories", default="all", help='"all" or comma list, e.g. "Salon & Spa,Clinic & Healthcare"')
    s.add_argument("--target", type=int, default=1000, help="stop after this many websites")
    s.add_argument("--pages", type=int, default=1, choices=[1, 2, 3], help="result pages per query (20 each)")
    s.add_argument("--keep-no-website", action="store_true")
    i = sub.add_parser("import", help="add leads you collected by hand (CSV)")
    i.add_argument("file")
    i.add_argument("--source", default="manual")
    c = sub.add_parser("inspect", help="visit each website and tag its platform")
    c.add_argument("--limit", type=int, default=0)
    c.add_argument("--workers", type=int, default=4)
    c.add_argument("--redo", action="store_true", help="check again even if already checked")
    args = ap.parse_args(argv)
    {"search": cmd_search, "import": cmd_import, "inspect": cmd_inspect}[args.cmd](args)


if __name__ == "__main__":
    main()
