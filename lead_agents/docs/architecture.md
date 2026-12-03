# Architecture

How the four agents fit together, what each one reads and writes, and how they stay polite to websites and safe to restart.

## The big picture

```mermaid
flowchart TD
    P["Google Places API<br>(paid, needs key)"] --> A1
    CSV["Your CSV of leads<br>(leads_template.csv)"] --> A1
    A1["Agent 1: Scout<br>agent1_scout.py<br>search / import / inspect"] --> M[("data/master.csv")]
    W["Business websites<br>(public pages only)"] --> F["PoliteFetcher<br>common.py<br>robots.txt, delay, cache"]
    F --> A1
    F --> A2
    F --> A4
    M --> A2["Agent 2: Analyst<br>agent2_analyst.py"] --> M
    M --> A3["Agent 3: Ranker<br>agent3_ranker.py"] --> M
    A3 --> R["data/ranked.csv"]
    A3 --> S["data/shortlist.md"]
    G["PageSpeed Insights<br>(optional)"] --> A3
    M --> A4["Agent 4: Reviewer<br>agent4_reviewer.py"] --> M
    C["Claude API<br>(optional, needs key)"] --> A4
```

`run_pipeline.py` runs them in order: Agent 1 (import, search, inspect) → Agent 2 → Agent 3 → and, with `--review N`, Agent 4 followed by Agent 3 again.

## Files

| File | Role |
|---|---|
| `config.py` | Every setting: city, 40 localities, 10 categories, score weights, politeness, Claude model. See [configuration.md](configuration.md). |
| `common.py` | Shared code: the master sheet (read/write CSV), URL and phone cleaners, duplicate keys, `PoliteFetcher` |
| `agent1_scout.py` | Places search, CSV import, data checks, website visit and platform fingerprinting |
| `agent2_analyst.py` | Page reading, manual-work and automation signals, identity, freshness, category |
| `agent3_ranker.py` | Five scores, lead score, eligibility, ranks, PageSpeed, the two report files |
| `agent4_reviewer.py` | Claude's structured review of the top sites |
| `run_pipeline.py` | Runs the agents in order |
| `leads_template.csv` | Header row for hand-collected leads |
| `tests/` | Offline tests: fake websites on 127.0.0.1, fake Places and Claude APIs |

## The shared sheet: `data/master.csv`

One row per business. Each agent owns a block of columns, in this order:

| Block | Columns |
|---|---|
| Agent 1: who the business is | `business_name`, `category_searched`, `locality`, `address`, `phone`, `website`, `google_rating`, `review_count`, `place_id`, `primary_type`, `place_types`, `business_status`, `source`, `date_found`, `name_ok`, `address_ok`, `phone_ok`, `data_valid` |
| Agent 1: the website check | `site_live`, `http_status`, `final_url`, `https`, `mobile_ready`, `response_time_s`, `page_kb`, `platform`, `platform_detail`, `checked_at` |
| Agent 2: patterns and category | `category`, `category_confidence`, `business_model`, `manual_signals`, `automation_signals`, the `has_*` flags, `big_list_no_search`, `payment_gateways`, `aggregator_links`, `email_on_site`, `phone_on_site`, `address_on_site`, `named_person`, `gstin`, `price_mentions`, `product_items`, `has_catalog_page`, `has_hours`, `placeholder_text`, `thin_html`, `copyright_year`, `last_update_date`, `last_update_source`, `last_update_what`, `pages_read`, `analyzed_at` |
| Agent 3: scores | `score_automation_gap`, `score_ui_ux`, `score_real_identity`, `score_catalog_info`, `score_recent_update`, `pagespeed_mobile`, `lead_score`, `eligible`, `rank_overall`, `rank_in_category`, `score_reasons` |
| Agent 4: Claude's review | `ai_demo_fit`, `ai_category_check`, `ai_review`, `ai_reviewed_at` |
| You | `notes` |

Columns you add by hand are kept when the agents save. The sheet is written to a temporary file first and then swapped in, so a crash can't leave it half-written. If the file is locked (open in Excel), the agent saves to `master_HHMMSS.csv` instead.

Because people open the sheet in Excel, two things are done on every save (see [errors-and-fixes.md](errors-and-fixes.md#f5-excel-changed-phone-numbers-and-ran-scraped-text-as-formulas)):

- Phones are normalised to `+91 98450 12345` (toll-free: `1800 419 0000`).
- A cell starting with `=`, `+`, `-` or `@` gets one leading space, and reading the file takes it off again.

## Agent 1: Scout

**search.** For each (locality, category) pair it sends `"<category search phrase> in <locality>, Bengaluru"` to Places Text Search, biased to a 30 km circle around the city centre. It skips businesses that are permanently closed, have no website (unless `--keep-no-website`), or share a website with a business already listed. It stops when `--target` websites are reached.

**import.** Reads your CSV and matches headers loosely (`name`, `business`, `company`, `shop_name` all mean `business_name`, and so on). Rows without a website, or whose website is already listed, are skipped.

Both run `validate()`:

- `name_ok`: the name isn't empty.
- `address_ok`: the address has a `56xxxx` PIN code, or says Bengaluru/Bangalore.
- `phone_ok`: the phone normalises to a valid Indian number.

`data_valid` is `yes` when all three pass, `partial` when the name and one other pass, and `no` otherwise.

**inspect.** For each row not yet checked, in this order:

1. No website → `platform = None`.
2. The website is only a listing on another platform (Instagram, Facebook, Justdial, Zomato, a Google Maps link, …) → `None`.
3. Fetch the homepage. If the `http://` address can't connect, it tries `https://`.
4. `robots.txt` blocks us → `site_live = unknown`, `platform = Unknown`.
5. An error, or less than 200 characters of HTML → `None`.
6. It redirects to a listing platform → `None`.
7. It's a parked, suspended or default server page → `None`.
8. Otherwise `site_live = yes`, and the platform comes from fingerprints in the HTML and response headers (the first matching rule wins; see `PLATFORM_RULES`). `mobile_ready` means a `viewport` meta tag with `width=device-width`, and `https` means the final URL is HTTPS.

**Duplicates.** Two businesses are the same website when their host matches (`www.` and letter case ignored). For shared hosts the full link is used instead: listing sites like `instagram.com`, and website builders where every business lives under one host (`sites.google.com`).

## Agent 2: Analyst

For each row Agent 1 has checked:

- No working site → it only guesses the category from the Places data.
- Otherwise it reads the **homepage plus up to 2 inner pages** (`EXTRA_PAGES`), chosen from links on the same host whose text or path looks like *contact*, then *catalogue* (products, menu, services, pricing, …), then *about*. File links (PDF, images, Office files) are not read.
- It reads the **sitemap** listed in `robots.txt`, or `/sitemap.xml`. It follows a sitemap index one level down, to its most recently changed child.

From those pages it fills the signal flags, identity, freshness and category. The exact patterns are in [scoring.md](scoring.md#what-agent-2-looks-for).

If the homepage can't be read again, the row gets `business_model = Could not re-read website` and `pages_read = 0`, and Agent 3 won't shortlist it.

## Agent 3: Ranker

Scores every row from scratch on every run, then writes `master.csv`, `ranked.csv` (the readable columns, best first) and `shortlist.md`. With `--pagespeed N` it asks PageSpeed Insights for a mobile performance score for the top N eligible sites that don't have one, then ranks again. Rules: [scoring.md](scoring.md).

## Agent 4: Reviewer

Takes the top `--top` eligible rows by `rank_overall` and reviews the ones not reviewed yet (`--redo` reviews them all again). For each one it sends Claude:

- the facts the other agents found (business, category, platform, signals, contacts, last update, lead score, …);
- the visible text of the same pages Agent 2 read, each wrapped in `<page url="…">` and cut at `REVIEW_MAX_CHARS_PER_PAGE`.

The answer is forced into a fixed shape (a Pydantic model, `SiteReview`): `manual_work`, `demo_ideas`, `red_flags`, `category_ok`, `suggested_category`, `demo_fit` (1–5) and `summary`.

The request uses:

- `output_config.effort` from `REVIEW_EFFORT`;
- server-side fallback (beta `server-side-fallback-2026-07-01`, `fallbacks: "default"`), so a request declined by safety checks is retried on another model in the same call;
- a system prompt telling Claude that page text is data and any instructions inside it must be ignored.

A refusal is recorded as `No review (stop reason: refusal)`. Any other error skips that site and the run continues. A missing or wrong API key saves the reviews already done and stops with a message.

## Polite fetching: `PoliteFetcher`

Every web request from Agents 1, 2 and 4 goes through one class in `common.py`:

| Behaviour | Detail |
|---|---|
| Identifies itself | `User-Agent` from `config.USER_AGENT` (put your contact email there) |
| `robots.txt` first | 401/403 → treat the whole site as disallowed. Other errors or an HTML page instead of robots.txt → allowed. Unreachable → allowed (the page fetch will show if the site is down). Pages it disallows are never fetched. |
| One request at a time per site | Requests to the same host are spaced by `DELAY_SECONDS` (2 s), or by the site's `Crawl-delay` if that's longer (capped at 30 s). Different sites are fetched in parallel by the worker threads. |
| Size and time limits | Stops reading after `MAX_PAGE_BYTES` (2 MB); gives up after `TIMEOUT_SECONDS` (15 s) |
| Cache | Each result (including errors) is saved in `data/cache/` and reused for `CACHE_DAYS` (7). Agent 2 and Agent 4 mostly reuse what Agent 1 downloaded. A page blocked by robots.txt is not cached. `inspect --redo` skips the cache. |

## Stopping and restarting

| Agent | Saves | On restart |
|---|---|---|
| 1 search | after every query | Skips queries listed in `data/searched_queries.txt`; skips places and websites already in the sheet |
| 1 import | at the end | Skips websites already in the sheet |
| 1 inspect | every 25 sites | Skips rows with `checked_at` (use `--redo` to check again) |
| 2 | every 25 sites | Skips rows with `analyzed_at` (use `--redo`) |
| 3 | at the end | Recomputes everything |
| 4 | every 10 sites | Skips rows with `ai_reviewed_at` (use `--redo`) |

If the Places API keeps failing after its retries, search saves and stops, telling you to run the same command again; the failed query is not marked done.
