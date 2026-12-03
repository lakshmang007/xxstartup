# Configuration

Two places control the agents: environment variables (keys and the data folder) and [`config.py`](../config.py) (everything else). Edit `config.py` instead of the agent code.

## Environment variables

| Variable | Used by | Required | Notes |
|---|---|---|---|
| `GOOGLE_PLACES_API_KEY` | `agent1_scout.py search`, `run_pipeline.py` | Only for automatic search | Without it, add leads with `import`. `run_pipeline.py` skips the search when it isn't set. |
| `ANTHROPIC_API_KEY` | `agent4_reviewer.py`, `run_pipeline.py --review` | Only for Agent 4 | |
| `PAGESPEED_API_KEY` | `agent3_ranker.py --pagespeed` | No | PageSpeed Insights works without a key, at a lower daily limit |
| `LEADS_DATA_DIR` | every agent | No | Folder for `master.csv`, the reports and the cache. Default: `data/` next to the code. The tests point it at a temporary folder. |

In PowerShell a variable set like this lasts until the window closes:

```powershell
$env:GOOGLE_PLACES_API_KEY = "paste-key-here"
```

Never put keys in `config.py` or any file you commit.

## `config.py`

### Where to search

| Setting | Default | Meaning |
|---|---|---|
| `CITY` | `"Bengaluru"` | Added to every search: `"<search> in <locality>, Bengaluru"` |
| `CITY_CENTER` | `(12.9716, 77.5946)` | Centre of the search area (latitude, longitude) |
| `CITY_RADIUS_M` | `30000` | Search area radius in metres. Results are biased to this circle, not strictly limited to it. |
| `LOCALITIES` | 40 names, Jayanagar … Kalyan Nagar | Searched in this order. `search --localities N` uses the first N. |

### Categories

`CATEGORIES` maps each of the 10 category names to:

| Key | Used by | Meaning |
|---|---|---|
| `search` | Agent 1 | The phrase sent to Google Places, e.g. `"salon"` |
| `place_types` | Agent 2 | Google Places types that mean this category, e.g. `beauty_salon`, `spa` |
| `keywords` | Agent 2 | Words looked for on the website to confirm the category |

The 10 categories: Grocery & Supermarket, Fashion & Boutique, Restaurant & Cafe, Clinic & Healthcare, Salon & Spa, Fitness & Yoga, Education & Coaching, Electronics & Hardware, Home & Furniture, Jewellery & Gifts.

To add a category, add an entry with all three keys. Pick keywords that only fit that category: a word like "store" or "health" appears on almost every site and would pull unrelated businesses in. How the points add up is in [scoring.md](scoring.md#category).

### Scoring

| Setting | Default | Meaning |
|---|---|---|
| `WEIGHTS` | gap 0.35, identity 0.20, update 0.15, catalogue 0.15, UI/UX 0.15 | How much each 1–5 score counts toward the 0–100 lead score. Must add up to 1.0. |
| `MIN_IDENTITY_FOR_SHORTLIST` | `3` | Minimum Real identity score to be shortlisted |

### Polite fetching

| Setting | Default | Meaning |
|---|---|---|
| `USER_AGENT` | `"LeadResearchBot/0.1 (public-page check; contact: add-your-email-here)"` | Sent with every request. **Put your business email in place of `add-your-email-here` before a big run.** |
| `DELAY_SECONDS` | `2.0` | Gap between two requests to the same website. A longer `Crawl-delay` in the site's robots.txt wins, up to 30 s. |
| `TIMEOUT_SECONDS` | `15` | Give up on a request after this long |
| `MAX_PAGE_BYTES` | `2_000_000` | Stop reading a page after 2 MB |
| `CACHE_DAYS` | `7` | Reuse a downloaded page for this many days |
| `EXTRA_PAGES` | `2` | Inner pages Agent 2 reads besides the homepage |

### Agent 4 (Claude review)

| Setting | Default | Meaning |
|---|---|---|
| `REVIEW_MODEL` | `"claude-opus-5-5"` | Claude model used for the review |
| `REVIEW_EFFORT` | `"medium"` | `low`, `medium` or `high`. More effort means a deeper review and more tokens. |
| `REVIEW_TOP_N` | `50` | Default for `agent4_reviewer.py --top` |
| `REVIEW_MAX_CHARS_PER_PAGE` | `12000` | Page text sent per page. Longer pages are cut, and Claude is told so. |
| `REVIEW_PRICE_PER_M` | `(4.00, 20.00)` | USD per million input/output tokens. Only used for the cost estimate printed at the end; check current pricing. |

## Flags that change behaviour

| Flag | Effect |
|---|---|
| `--redo` (inspect, Agent 2, Agent 4) | Process rows again that were already done. For `inspect` it also skips the page cache. |
| `--limit N` (inspect, Agent 2) | Process at most N rows this run |
| `--workers N` | Sites processed at the same time. Each site is still fetched one request at a time. |
| `search --keep-no-website` | Keep businesses that have no website. They are never eligible, since there's no site to check. |
| `search --pages 1..3` | Result pages per query, 20 businesses each. More pages = more paid requests. |

To search everything again from the start, delete `data/searched_queries.txt`.
