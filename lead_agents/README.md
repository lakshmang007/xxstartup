# Lead agents

Four small Python command-line programs that collect about 1,000 Bengaluru business websites, tag what each one is built on, spot the manual work on it (WhatsApp orders, PDF menus, UPI checked by hand), and rank the best candidates for an automation demo.

All four share one spreadsheet, `data/master.csv`. Each agent fills its own columns, skips rows it has already done, and can be stopped and restarted.

```mermaid
flowchart LR
    A["Agent 1: Scout<br>find businesses,<br>tag platform"] --> B["Agent 2: Analyst<br>manual work, contacts,<br>last update, category"]
    B --> C["Agent 3: Ranker<br>5 scores, lead score,<br>shortlist"]
    C -. optional .-> D["Agent 4: Reviewer<br>Claude's second look"]
    D -.-> C
```

Example `data/shortlist.md`, from the fake websites the tests use:

| # | Business | Platform | Score | Gap | ID | Manual work seen |
|---|---|---|---|---|---|---|
| 1 | Sweet Crumbs Bakery | WordPress | 96 | 5 | 5 | orders/enquiries over WhatsApp; 'call to order/book' text; PDF catalogue/menu/price list; UPI ID/QR payment checked by hand; long product/price list with no search |

## Features

- **Find businesses**: through the Google Places API (40 localities × 10 categories), or from a CSV you collected by hand.
- **Check the details**: name, Bengaluru address (PIN code `56xxxx` or the city name) and Indian phone number.
- **Tag the platform**: WordPress, Shopify, Wix, Other builder (Squarespace, Webflow, Google Sites, …), Custom, or None. Parked domains, dead sites and Instagram-only listings are caught.
- **Spot manual work and existing automation**: WhatsApp or phone ordering, PDF catalogues, Google Forms, UPI by hand, long lists with no search; carts, booking widgets, payment gateways, chatbots.
- **Find real identity and freshness**: email, phone, address, a named person, GSTIN, and the latest dated change (sitemap, page dates, metadata), with *what* changed.
- **Rank and shortlist**: five 1–5 scores, a 0–100 lead score, and two demo options: Top 10, or Top 3 + Bottom 3.
- **Optional Claude review (Agent 4)**: demo ideas, red flags and a 1–5 demo fit for the top sites.

## Installation

You need **Python 3.9 or newer** (tested on 3.13) and pip.

```powershell
cd "E:\xxcompany(startup)\lead_agents"
pip install -r requirements.txt
```

This installs `requests`, `beautifulsoup4`, `anthropic` and `pydantic`. `anthropic` and `pydantic` are only used by Agent 4.

Before a big run, open [`config.py`](config.py) and replace `add-your-email-here` in `USER_AGENT` with your business email, so site owners can see who is visiting.

## Quick start

**1. Check everything works (offline, about 15 seconds):**

```powershell
python -m unittest discover tests
```

This runs 31 tests against fake websites on your own computer. It needs no internet and no API keys.

**2. Do a small real run.** Choose one of these:

*With a Google Places API key* (setup steps under [Google Places API key](#google-places-api-key)):

```powershell
$env:GOOGLE_PLACES_API_KEY = "paste-key-here"
python run_pipeline.py --trial
```

`--trial` searches 2 localities × 2 categories (Salon & Spa, Clinic & Healthcare) and stops at 40 websites.

*Without a key:* copy [`leads_template.csv`](leads_template.csv), fill in a few businesses by hand, then:

```powershell
python run_pipeline.py --import my_leads.csv --source "Justdial (manual)"
```

**3. Open `data/shortlist.md`** for the funnel, the category table and both demo options. Open `data/ranked.csv` in Excel or Google Sheets for every row.

> Step 2 visits real websites and calls the paid Places API. It was not run while writing these docs; the test suite covers the same code against fake sites and a fake API.

## Usage

### The whole pipeline

```powershell
python run_pipeline.py                                  # full run: 40 localities x 10 categories, about 1,000 websites
python run_pipeline.py --trial                          # small run first
python run_pipeline.py --import my_leads.csv --source "Justdial (manual)"
python run_pipeline.py --review 50                      # also run Agent 4 on the top 50, then re-rank
```

| Flag | Default | What it does |
|---|---|---|
| `--trial` | off | Search 2 localities × 2 categories, stop at 40 websites |
| `--import FILE` | — | Add leads from your CSV before the search |
| `--source TEXT` | `manual` | Where the imported leads came from |
| `--workers N` | `4` | Websites checked at the same time (each site still gets its own 2-second gap) |
| `--pagespeed N` | `0` | Test the top N sites on Google PageSpeed Insights (about 15 s each) |
| `--review N` | `0` | Have Claude review the top N sites (needs `ANTHROPIC_API_KEY`) |

The Places search runs only when `GOOGLE_PLACES_API_KEY` is set. With no key and no `--import`, the pipeline works on the rows already in `data/master.csv`.

### Each agent on its own

| Command | Options | What it does |
|---|---|---|
| `python agent1_scout.py search` | `--localities 40` `--categories all` `--target 1000` `--pages 1` `--keep-no-website` | Google Places search. `--categories` takes `all` or a comma list such as `"Salon & Spa,Clinic & Healthcare"`. `--pages` is 1–3 result pages of 20 per query. |
| `python agent1_scout.py import FILE` | `--source manual` | Add leads from a CSV. Header names are matched loosely (`name`/`business_name`, `url`/`website`, `mobile`/`phone`, …). Rows without a website, or with a website already listed, are skipped. |
| `python agent1_scout.py inspect` | `--limit 0` `--workers 4` `--redo` | Visit each website and tag its platform |
| `python agent2_analyst.py` | `--limit 0` `--workers 4` `--redo` | Read each working site and fill the pattern, identity, freshness and category columns |
| `python agent3_ranker.py` | `--category ""` `--pagespeed 0` | Score, rank and write `ranked.csv` and `shortlist.md`. `--category` picks the demo category yourself. |
| `python agent4_reviewer.py` | `--top 50` `--category ""` `--workers 4` `--redo` | Claude reviews the top eligible sites |

`--limit 0` means no limit. `--redo` checks rows again that were already done.

### Agent 4: Claude review (optional)

Get an API key at console.anthropic.com (prepaid credits), then:

```powershell
$env:ANTHROPIC_API_KEY = "paste-key-here"
python agent4_reviewer.py --top 50
python agent3_ranker.py
```

The second command reviews the top 50 eligible sites; the third re-ranks so `shortlist.md` and `ranked.csv` show the AI fit. `python run_pipeline.py --review 50` does both.

- Model `claude-opus-5-5` at medium effort (`REVIEW_*` in `config.py`). It prints the token count and an approximate cost at the end; expect roughly $2–4 for 50 sites.
- Each site is reviewed once; `--redo` reviews again.
- The one-line summary goes into `notes` as `AI: ...` only when `notes` is empty or holds an earlier AI line. Anything you typed yourself is never overwritten. The full review is in `ai_review`.
- Page text over 12,000 characters per page is cut, and Claude is told so.
- Website text is treated as data: the prompt tells Claude to ignore any instructions inside it.
- If safety checks decline a request, the API retries it on another model in the same call (server-side fallback). If that also declines, the row says `No review (stop reason: refusal)` and the run continues.

## Configuration

| Environment variable | Needed for | Notes |
|---|---|---|
| `GOOGLE_PLACES_API_KEY` | `agent1_scout.py search` | Without it, use `import` instead |
| `ANTHROPIC_API_KEY` | Agent 4 only | |
| `PAGESPEED_API_KEY` | `--pagespeed` (optional) | Raises the PageSpeed daily limit |
| `LEADS_DATA_DIR` | optional | Where the data folder lives; default `lead_agents/data`. The tests use it. |

Set one in PowerShell for the current window with `$env:NAME = "value"`.

Everything else (localities, categories and their keywords, score weights, politeness delays, the Claude model) is in [`config.py`](config.py). See [docs/configuration.md](docs/configuration.md).

### Google Places API key

1. In Google Cloud Console, create a project, turn on billing, and enable **Places API (New)**.
2. Create an API key and restrict it to Places API (New).
3. Set it in PowerShell: `$env:GOOGLE_PLACES_API_KEY = "paste-key-here"`.

Places API is paid per request with a monthly free allowance. The fields used here (website, phone, rating) sit in a higher price tier, so check the current pricing page and run `--trial` first. About 400 searches (40 localities × 10 categories) usually reach 1,000 websites.

No key? Collect leads by hand from Justdial, Sulekha, IndiaMART, association lists etc. into `leads_template.csv` and use `import`. Those directories don't allow automated scraping, so copy by hand.

## Output

| File | What's in it |
|---|---|
| `data/master.csv` | Every business, every column. Add your own Pass-2 findings in `notes`. |
| `data/ranked.csv` | The readable columns, best lead first |
| `data/shortlist.md` | Funnel counts, category table, and both demo options |
| `data/searched_queries.txt` | Places queries already searched, so a rerun doesn't pay for them again. Delete it to search everything afresh. |
| `data/cache/` | Downloaded pages, reused for 7 days |

Close `master.csv` in Excel while agents run. If it's open, the agent saves to `master_HHMMSS.csv` instead and tells you.

Phones are written as `+91 98450 12345` so Excel keeps them as text. Any cell that starts with `=`, `+`, `-` or `@` gets one space in front, so Excel shows scraped text instead of running it as a formula.

## How the scores work (5 = better lead)

| Score | Weight | 5 means | 1 means |
|---|---|---|---|
| Automation gap | 35% | No cart or booking, plus 2+ manual signs | Already has cart and checkout |
| Real identity | 20% | Phone, email, street address, named person, and GSTIN or 20+ reviews | None of these |
| Recent update | 15% | Something dated in the last 3 months | Over 2 years, or unknown |
| Catalogue & info | 15% | Catalogue/services, prices, hours, no placeholder text, copyright not stale | Missing or placeholder |
| UI/UX & working | 15% | Loads, HTTPS, phone-ready, quick, no placeholder (averaged with PageSpeed if run) | Broken |

A row is **eligible** for the shortlist only if the site works, Agent 2 has read it, and Real identity is 3 or more. The exact rules, and how the demo category, Top 10 and Top 3 + Bottom 3 are picked, are in [docs/scoring.md](docs/scoring.md).

`last_update_what` tells you *what* changed: the sitemap page path (for example `/diwali-hampers/`) or the dated text found.

## Ground rules built in

- Public pages only: no logins, no forms submitted, no backend access.
- Reads `robots.txt` and skips pages it blocks; waits 2 s between requests to the same site (longer if the site's `Crawl-delay` asks); caches pages for 7 days so nothing is downloaded twice; reads at most 2 MB of a page.
- Google's Maps Platform terms limit how long you may store Places data. Place IDs can be kept; re-check the terms before keeping ratings or phone numbers long term.
- Stores business contact details only (DPDP Act 2023: keep only what outreach needs).

## Known limits

- Sites built entirely in JavaScript show little in raw HTML (`thin_html = yes`). Check those by hand in Pass 2.
- A copyright year can be auto-generated, so it only counts as weak evidence of an update.
- Platform and pattern checks are fingerprints, not proof. The AI review is a second opinion, not proof either: open the site yourself before calling an owner.
- Running the tests prints a `DeprecationWarning` about `output_format` from the Anthropic SDK. It is expected: SDK 0.79 needs that parameter to parse Claude's reply.

## Documentation

| Page | What it covers |
|---|---|
| [docs/architecture.md](docs/architecture.md) | How the agents fit together, the shared sheet, polite fetching, restart behaviour |
| [docs/scoring.md](docs/scoring.md) | Every signal Agent 2 looks for and every scoring rule Agent 3 applies |
| [docs/configuration.md](docs/configuration.md) | Every setting in `config.py` and every environment variable |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Messages you may see, what they mean, and what to do |
| [docs/errors-and-fixes.md](docs/errors-and-fixes.md) | Bugs found so far, their causes, and how each was fixed and tested |
| [../CHANGELOG.md](../CHANGELOG.md) | What changed, in order |

## Contributing

See [CONTRIBUTING.md](../CONTRIBUTING.md). Run `python -m unittest discover tests` before and after a change.

## License

No license file has been added yet, so by default all rights are reserved by the author.
