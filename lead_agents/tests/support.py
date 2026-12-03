"""Shared test setup. Import this before any project module.

It points LEADS_DATA_DIR at a throwaway folder (common.py reads it at import time), puts the project
folder on sys.path, and serves small fake business websites on 127.0.0.1 so nothing touches the internet.
"""
import atexit
import os
import shutil
import socket
import sys
import tempfile
import threading
from datetime import date, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(tempfile.mkdtemp(prefix="leads_test_data_"))
os.environ["LEADS_DATA_DIR"] = str(DATA)
sys.path.insert(0, str(ROOT))
atexit.register(shutil.rmtree, DATA, ignore_errors=True)

import config  # noqa: E402  (must come after LEADS_DATA_DIR is set)

config.DELAY_SECONDS = 0.05
config.TIMEOUT_SECONDS = 3


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def _serve(folder):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(_QuietHandler, directory=str(folder)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _write(folder, path, text):
    p = folder / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def start_fake_sites():
    """Serve five fake sites and return (leads_csv_path, {name: base_url}, [servers])."""
    sites = Path(tempfile.mkdtemp(prefix="leads_test_sites_"))
    atexit.register(shutil.rmtree, sites, ignore_errors=True)
    today, year = date.today(), date.today().year
    servers, url = [], {}
    for name in ("bakery", "boutique", "clinic", "parked", "blocked"):
        (sites / name).mkdir()
        srv, url[name] = _serve(sites / name)
        servers.append(srv)

    # WordPress bakery that takes orders by WhatsApp, phone, PDF price list and UPI
    prices = "".join(f"<li>Cake {i} - ₹{400 + i * 50}</li>" for i in range(16))
    _write(sites, "bakery/index.html", f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sweet Crumbs Bakery | Cakes in Jayanagar</title>
<link rel="stylesheet" href="/wp-content/themes/astra/style.css">
<meta property="article:modified_time" content="{today - timedelta(days=120)}T10:00:00+05:30"></head><body>
<h1>Sweet Crumbs Bakery</h1>
<nav><a href="/contact-us/">Contact</a> <a href="/menu/">Our Menu</a> <a href="/about/">About</a></nav>
<p>Custom cakes for birthdays. To order, WhatsApp us your design or call to order: 98450 12345.</p>
<a href="https://wa.me/919845012345">Order on WhatsApp</a>
<a href="/files/menu-price-list.pdf">Download price list (PDF)</a>
<p>Pay by UPI: sweetcrumbs@okaxis</p><p>Founder: Priya Sharma</p>
<p>Open Mon - Sat, 9 am - 9 pm</p>
<footer>&copy; {year} Sweet Crumbs. 12, 9th Main, Jayanagar 4th Block, Bengaluru 560041. hello@sweetcrumbs.in</footer>
</body></html>""")
    _write(sites, "bakery/menu/index.html", f"<html><body><h1>Menu</h1><ul>{prices}</ul></body></html>")
    _write(sites, "bakery/contact-us/index.html", '<html><body><h1>Contact</h1><a href="tel:+919845012345">Call</a></body></html>')
    _write(sites, "bakery/about/index.html", "<html><body>About us</body></html>")
    _write(sites, "bakery/robots.txt", f"User-agent: *\nAllow: /\nSitemap: {url['bakery']}/sitemap.xml\n")
    _write(sites, "bakery/sitemap.xml", f"""<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>{url['bakery']}/menu/</loc><lastmod>{today - timedelta(days=40)}</lastmod></url>
<url><loc>{url['bakery']}/diwali-hampers/</loc><lastmod>{today - timedelta(days=20)}T09:00:00+05:30</lastmod></url>
</urlset>""")

    # Shopify boutique that already sells online
    card = '<div class="product-card">Silk saree ₹4,999 <button>Add to cart</button></div>'
    _write(sites, "boutique/index.html", f"""<html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ananya Boutique - Designer Sarees</title>
<script src="https://cdn.shopify.com/s/files/theme.js"></script>
<script src="https://checkout.razorpay.com/v1/checkout.js"></script>
<script src="https://embed.tawk.to/abc/default"></script></head><body>
<form role="search" action="/search"><input type="search" name="q"></form>
<h1>Designer sarees and kurtis</h1>{card * 3}
<a href="/collections/all">Shop</a> <a href="/pages/contact">Contact</a>
<footer>&copy; {year - 1} Ananya Boutique. care@ananyaboutique.com</footer></body></html>""")

    # Wix clinic: phone booking and a Google Form, old copyright, no viewport tag
    _write(sites, "clinic/index.html", """<html><head><meta name="generator" content="Wix.com Website Builder">
<title>Smile Dental Clinic Indiranagar</title><link href="https://static.wixstatic.com/x.css" rel="stylesheet"></head><body>
<h1>Smile Dental Clinic</h1><p>Dr. Ramesh Kumar, BDS MDS - 15 years of dental care for patients.</p>
<p>Call us to book an appointment: 080 4123 4567</p>
<a href="https://forms.gle/abc123">Fill appointment request form</a>
<p>Clinic hours: 10 am - 7 pm</p><p>Address: 100 Feet Road, Indiranagar, Bangalore 560038</p>
<footer>&copy; 2021 Smile Dental</footer></body></html>""")

    # parked domain, and a site whose robots.txt blocks everyone
    _write(sites, "parked/index.html", "<html><head><title>smilestore.in</title></head><body>"
           + "This domain is for sale! Buy this domain today. " * 6 + "</body></html>")
    _write(sites, "blocked/index.html", "<html><body>" + "hello " * 100 + "</body></html>")
    _write(sites, "blocked/robots.txt", "User-agent: *\nDisallow: /\n")

    dead = f"http://127.0.0.1:{_free_port()}"
    leads = sites / "leads.csv"
    leads.write_text(f"""business_name,category,locality,address,phone,website,rating,reviews,source
Sweet Crumbs Bakery,Restaurant & Cafe,Jayanagar,"12 9th Main, Jayanagar, Bengaluru 560041",098450 12345,{url['bakery']}/,4.6,212,test
Ananya Boutique,Fashion & Boutique,Indiranagar,"Indiranagar, Bengaluru 560038",+91 99000 11111,{url['boutique'].removeprefix('http://')},4.4,88,test
Smile Dental Clinic,Clinic & Healthcare,Indiranagar,"100 Feet Rd, Bangalore 560038",080 4123 4567,{url['clinic']},4.8,15,test
Parked Co,Jewellery & Gifts,MG Road,,12345,{url['parked']},,,test
Robots Blocked,Salon & Spa,HSR Layout,"HSR, Bengaluru",9900099000,{url['blocked']},,,test
Insta Only Salon,Salon & Spa,HSR Layout,"HSR, Bengaluru",9900099001,https://instagram.com/instasalon,,,test
Dead Site,Salon & Spa,Koramangala,"Koramangala, Bengaluru 560034",9900099002,{dead},,,test
Duplicate Bakery,Restaurant & Cafe,Jayanagar,,,{url['bakery'].replace('://', '://www.')}/menu,,,test
""", encoding="utf-8")
    return leads, url, servers


def reset_data():
    """Delete the master sheet, query log and page cache so a test starts from nothing."""
    for name in ("master.csv", "ranked.csv", "shortlist.md", "searched_queries.txt"):
        (DATA / name).unlink(missing_ok=True)
    shutil.rmtree(DATA / "cache", ignore_errors=True)
