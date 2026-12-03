# Signals and scoring

What Agent 2 looks for on each website, and exactly how Agent 3 turns that into scores, a lead score, a rank and the shortlist. Everything here is taken from `agent2_analyst.py` and `agent3_ranker.py`; weights and limits live in `config.py`.

## What Agent 2 looks for

Agent 2 reads the homepage, up to 2 inner pages and the sitemap (see [architecture.md](architecture.md#agent-2-analyst)). These are fingerprints, not proof.

### Manual work (raises the automation gap)

| Column | Set to `yes` when |
|---|---|
| `has_whatsapp` | A WhatsApp link (`wa.me`, `api.whatsapp.com`, `web.whatsapp.com`, `whatsapp://`), or text like "order on WhatsApp" / "WhatsApp us for orders, bookings, the menu" |
| `has_phone_ordering` | Text like "call to order", "phone to book an appointment", "for home delivery call …" |
| `has_pdf_catalog` | A link to a `.pdf` whose address or text mentions catalogue, menu, price, brochure, rate, product, list or order |
| `has_form_or_sheet_ordering` | A Google Form (`docs.google.com/forms`, `forms.gle`), a Google Sheet, or a link to an `.xls`/`.xlsx` file |
| `has_upi_manual` | A UPI handle (`name@okaxis`, `@ybl`, `@paytm`, `@icici`, … but not an email such as `hr@kotak.com`), "UPI ID", "scan the QR", or "pay via GPay/PhonePe/Paytm/UPI", **and** no payment gateway on the site |
| `big_list_no_search` | 12 or more product cards, or 15 or more prices, and no search box |

### Automation already in place (lowers the automation gap)

| Column | Set when |
|---|---|
| `has_online_cart` | "Add to cart/bag/basket", `/cart`, `/checkout`, Shopify, WooCommerce cart, Snipcart, Ecwid, Dukaan, product IDs in the markup |
| `has_online_booking` | A booking tool (Calendly, Setmore, SimplyBook, Zoho Bookings, Fresha, Picktime, Appointy, Square Appointments, Booksy, Acuity, YouCanBook.me, Vagaro, Zenoti, OpenTable, Bookly, Amelia, LatePoint, `/book-online`, table reservation), or a date/time field on a page that talks about booking, appointments or reservations |
| `has_live_chat` | A chat widget (Tawk.to, Crisp, Intercom, Freshchat, WATI, Interakt, Gallabox, Zendesk, Tidio, LiveChat, BotPenguin, AiSensy, Kommunicate, Haptik, Yellow.ai, ManyChat, Landbot, WotNot, Zoho SalesIQ) |
| `payment_gateways` | Razorpay, PayU, Paytm PG, Cashfree, CCAvenue, Instamojo, PhonePe PG, Stripe, BillDesk, Easebuzz, PayPal |
| `aggregator_links` | Links to Swiggy, Zomato, Practo, Magicpin, Urban Company, Justdial, Amazon, Flipkart, Meesho, Lybrate, IndiaMART |
| `has_site_search` | A search box (`type="search"`, a field named `s`/`q`/`search`/…, or `role="search"`) |
| `has_contact_form` | A form with a text area or an email field |

### Business model

The first match wins:

| `business_model` | When |
|---|---|
| Online store | Cart found |
| Online booking | Booking found |
| Manual ordering (WhatsApp/phone/PDF/form) | Any of WhatsApp, phone ordering, PDF catalogue, form/sheet, UPI |
| Sells via marketplaces | Only marketplace links |
| Enquiry form only | Only a contact form |
| Brochure / info only | None of the above |

Agent 2 can also write `No working website` (Agent 1 found no live site), `Could not re-read website` (the homepage failed this time) or `analyser error: <type>`.

`manual_signals` lists the manual work in words. WhatsApp, marketplaces and an enquiry form only count as manual work when the site has no cart or booking, and UPI only counts when there's no payment gateway.

### Catalogue and information

| Column | Meaning |
|---|---|
| `price_mentions` | Count of `₹`, `Rs` or `INR` followed by a number |
| `product_items` | Most product cards on one page (elements with classes like `product`, `product-card`, `grid-product`) |
| `has_catalog_page` | The homepage links to something that looks like a catalogue: products, shop, menu, services, collection, pricing, treatments, courses, packages |
| `has_hours` | "Opening hours", "timings", "Mon – Sat", "9 am – 9 pm" and similar |
| `placeholder_text` | "Lorem ipsum", "under construction", "coming soon", "Just another WordPress site", "Hello world!", "sample page", "your company name" |
| `thin_html` | The homepage has under 400 characters of visible text (usually a JavaScript-built site: check by hand) |

### Real identity

| Column | Found from |
|---|---|
| `email_on_site` | `mailto:` links and email addresses in the text, minus junk (example.com, tracking addresses, image file names). Up to 3. |
| `phone_on_site` | `tel:` links and numbers in the text: Indian mobiles and Bengaluru `080` landlines, normalised to `+91 98450 12345`. Up to 3. |
| `address_on_site` | A `56xxxx` PIN code, or an embedded Google Map |
| `named_person` | "Dr. Name", "Founder: Name", "Name, Owner", "founded/run/managed/owned by Name". Roles: Founder, Co-founder, Proprietor, Owner, Managing Director, Director, CEO, Head Chef, Principal. A name never runs onto the next line. |
| `gstin` | A 15-character GST number |

### Last update

Agent 2 collects every date it can find and keeps the newest one that isn't in the future and isn't before 2005:

| `last_update_source` | Where the date came from | `last_update_what` |
|---|---|---|
| `sitemap` | The newest `<lastmod>` in the sitemap | The page path, e.g. `/diwali-hampers/` |
| `date on page` | A written date: `12 Nov 2026`, `Nov 12, 2026`, `2026-11-12`, `12/11/2026` (day first) | The text around the date |
| `page date tag` | `<time datetime="…">` | The page address |
| `page metadata` | `modified_time`, `updated_time`, `published_time`, `dateModified`, `datePublished` | The page address |
| `server header` | `Last-Modified`, if it's more than 2 days old (dynamic pages always say "now") | The page address |

With no date at all, `last_update_source` is `copyright year only (weak)` when there's a © year, otherwise `unknown`. `copyright_year` is the newest © year on the pages.

### Category

Every category in `config.CATEGORIES` gets points:

| Evidence | Points |
|---|---|
| Google's primary type is one of the category's `place_types` | +4 |
| …otherwise, any Google type matches | +2 |
| The business was found by searching this category | +2 |
| Each category keyword in the page title, description or main headings | +2 |
| Each category keyword in the homepage text | +0.5 per mention, at most 3 mentions |

The highest wins. If the best total is under 2, the category is `Uncategorized`.

| `category_confidence` | When |
|---|---|
| high | Best ≥ 6 and at least 2 ahead of the runner-up |
| medium | At least 1 ahead |
| low | Otherwise |

## The five scores (1–5, 5 = better lead)

### Automation gap (weight 35%)

*Manual signs* = how many of these are `yes`: WhatsApp, phone ordering, PDF catalogue, form/sheet, UPI by hand, long list with no search.

| Site | Score |
|---|---|
| Not live | 1 |
| Has an online cart | 1 + (1 if any manual sign) |
| Has online booking | 2 + (1 if any manual sign) |
| Neither | 3 + manual signs, at most +2 |

Then −1 if there's a live chat widget. The result is kept between 1 and 5.

### UI/UX and working (15%)

Not live → 1. Otherwise start at 1 and add 1 for each: HTTPS, phone-ready (`viewport` tag), homepage answered in under 3 seconds, no placeholder text.

If PageSpeed was run (`--pagespeed`), the score is averaged with `1 + PageSpeed ÷ 25` (PageSpeed 0–100 becomes 1–5).

### Real identity (20%)

One point each, minimum 1:

1. A phone (on the site, or a valid one from Places/your CSV)
2. An email on the site
3. An address (on the site, or a Bengaluru address from Places/your CSV)
4. A named person
5. A GSTIN, or 20 or more Google reviews

### Catalogue and information (15%)

Not live → 1. Otherwise start at 1 and add 1 for each:

- a catalogue (a catalogue page, 6+ product cards, or 5+ prices);
- at least one price;
- opening hours;
- no placeholder text.

Subtract 1 if the copyright year is more than 2 years old.

### Recent update (15%)

| Newest date found | Score |
|---|---|
| Within 3 months | 5 |
| 3–6 months | 4 |
| 6–12 months | 3 |
| 1–2 years | 2 |
| Older | 1 |
| No date, but © this year or last year | 2 |
| Nothing | 1 |

## Lead score

```
lead_score = round(100 × Σ weight × (score − 1) ÷ 4)
```

All fives give 100; all ones give 0. Weights are `config.WEIGHTS` and must add up to 1.0. `score_reasons` explains each row in one line, for example `gap 5: orders/enquiries over WhatsApp; … | identity 5 | updated 2026-11-13 (sitemap) | ui 5 | catalog 5`.

## Eligible for the shortlist

A row is `eligible = yes` only when **all** of these hold:

1. `site_live` is `yes`.
2. `platform` is known (not `None`, `Unknown` or empty).
3. Agent 2 has read the site (`pages_read` > 0). Without this, an unread site with a good phone and address was shortlisted with no category; see [errors-and-fixes.md](errors-and-fixes.md#f1-unread-websites-were-shortlisted).
4. Real identity ≥ `MIN_IDENTITY_FOR_SHORTLIST` (3), so you can reach the owner.

## Ranking

Eligible rows come first, then higher lead score, then more Google reviews. `rank_overall` and `rank_in_category` are filled for eligible rows only.

## The shortlist (`data/shortlist.md`)

1. **Funnel**: businesses found → website listed → website works → shows manual work (gap 4–5) → eligible → lead score 60+.
2. **Categories**: for each category with eligible rows, the count, how many score 60+, and the average score.
3. **Demo category**: the one you pass with `--category`. Otherwise the category with the most 60+ leads, then the most eligible rows, then the highest average.
4. **Option A: Top 10**: the 10 best eligible rows in that category.
5. **Option B: Top 3 + Bottom 3**: the 3 best, plus the 3 lowest-scoring rows that are still eligible (working site, reachable owner). With 3 or fewer eligible rows, the bottom list is empty.

Option B is for trial and error: if owners at the bottom respond as well as those at the top, the scoring needs changing.
