# Troubleshooting

Messages the agents print, and values you may see in the sheet: what they mean and what to do. Bugs that were found in the code itself and fixed are listed separately in [errors-and-fixes.md](errors-and-fixes.md).

## Setup

| You see | Why | Do this |
|---|---|---|
| `ModuleNotFoundError: No module named 'requests'` (or `bs4`, `anthropic`, `pydantic`) | Dependencies not installed for this Python | `pip install -r requirements.txt`, using the same `python` you run the agents with |
| `'python' is not recognized` (Windows) | Python isn't on PATH | Use `py` instead of `python`, or reinstall Python with "Add to PATH" ticked |
| A `DeprecationWarning` about `output_format` when running the tests | The Anthropic SDK (0.79) prefers a newer parameter, but needs `output_format` to turn Claude's reply into the review fields | Nothing; it's expected |

## Agent 1: search and import

| You see | Why | Do this |
|---|---|---|
| `Set GOOGLE_PLACES_API_KEY first (see README), or add leads by hand with the import command.` | No Places key in this window | `$env:GOOGLE_PLACES_API_KEY = "…"`, or use `import` |
| `No GOOGLE_PLACES_API_KEY set and no --import file; using rows already in data/master.csv` | `run_pipeline.py` found no key and no CSV | Fine if you already have rows; otherwise set the key or pass `--import` |
| `Unknown category 'X'. Choose from: …` | The name doesn't match `config.CATEGORIES` exactly | Copy the name from the list. Quote names with spaces or `&`: `--categories "Salon & Spa"` |
| `Places API error 403: …` then `Stopped. Everything found so far is saved; …` | Places API (New) isn't enabled for the key's project, billing is off, or the key is restricted to another API | Fix it in Google Cloud Console, then run the same command again |
| `Places API error 400: …` | Google rejected the request | Read the message Google returns after the code; it names the bad field |
| `Places API error 429, trying again in 2 s` | Too many requests | Nothing: it waits 2, 4, 8 s and retries. If it still stops, your quota is used up; wait or raise it in Cloud Console. |
| `Places API not reachable (ConnectionError), trying again …` | Network problem | Check your connection; rerun to continue |
| `Skipped N queries searched in an earlier run` | Those (locality, category) searches were done before | Nothing. Delete `data/searched_queries.txt` to search them again. |
| `Imported 0 new rows, skipped N` | Every row had no website, or its website is already in the sheet | Check the CSV has a website column (`website`, `url`, `site`, `web` or `website_url`) |
| `data_valid = no` or `partial` | Name, Bengaluru address or Indian phone missing or invalid | Fix the row by hand, or ignore it: scoring still uses what the website shows |

## Agent 1: inspect (the `platform_detail` column)

| `platform_detail` | `site_live` | What to do |
|---|---|---|
| `no website listed` | no | Nothing to check |
| `only a instagram.com page, no own website` (or facebook, justdial, …) | no | The business has no own site; maybe a lead for a new website instead |
| `robots.txt asks bots not to visit` | unknown | The site owner asked bots to stay away, so it's skipped. Look at it yourself in a browser if it matters. |
| `could not connect`, `timed out`, `HTTP 404`, `HTTP 500` | no | Probably down or moved. The result is cached for 7 days; `inspect --redo` checks again without the cache. |
| `SSL certificate error` | no | The site's HTTPS certificate is broken. Often a sign of a neglected site; check in a browser. |
| `parked, suspended or default server page` | no | Domain for sale, hosting suspended, or a blank server page |
| `redirects to <host>` | no | The domain forwards to a listing such as Instagram |
| `checker error: <ErrorType>` | unknown | A bug in Agent 1 for this page. Report it with the website address (see [CONTRIBUTING](../../CONTRIBUTING.md)). |
| `no known site builder found` | yes | Platform `Custom`: hand-made or an unknown builder |

## Agent 2

| You see | Why | Do this |
|---|---|---|
| `Nothing to analyse. Run Agent 1 (search/import, then inspect) first.` | No rows have been inspected, or all are already analysed | Run `agent1_scout.py inspect`, or use `--redo` |
| `business_model = Could not re-read website` | The homepage failed on this run, though it worked for Agent 1. The row is not eligible. | The failure is cached for 7 days. Run `python agent1_scout.py inspect --redo` (fetches fresh), then `python agent2_analyst.py --redo`. |
| `business_model = analyser error: <ErrorType>` | A bug in Agent 2 for this page | Report it with the website address |
| `thin_html = yes` | The homepage has almost no text in its HTML (built with JavaScript) | Signals may be missing. Check the site by hand. |
| `category = Uncategorized` or `category_confidence = low` | Few category words on the site | Check by hand, or add better keywords in `config.py` |

## Agent 3

| You see | Why | Do this |
|---|---|---|
| `No data yet. Run Agents 1 and 2 first.` | `data/master.csv` doesn't exist or is empty | Run Agents 1 and 2 |
| `Ranked N businesses (0 eligible)` / `Demo category: none yet` | No row passes all four eligibility checks | Check `site_live`, `platform`, `pages_read` and `score_real_identity` in `master.csv`. Has Agent 2 run? |
| A working site isn't eligible | Agent 2 hasn't read it yet, or Real identity is under 3 | Run Agent 2; look at `score_reasons` |
| `could not test <url>: HTTPError` during `--pagespeed` | PageSpeed daily limit, or the site blocks Google's tester | Set `PAGESPEED_API_KEY`, or try fewer sites |

## Agent 4

| You see | Why | Do this |
|---|---|---|
| `No Anthropic API key found. Set ANTHROPIC_API_KEY (see README).` | No key in this window | `$env:ANTHROPIC_API_KEY = "…"`. Reviews finished before the stop are saved. |
| `Anthropic API key missing or wrong. …` | The key was rejected | Check or create the key at console.anthropic.com |
| `No ranked sites yet. Run Agent 3 (agent3_ranker.py) first.` | No eligible, ranked rows | Run Agent 3; see "0 eligible" above |
| `The top sites are already reviewed. Use --redo to review them again.` | Every site in the top N has `ai_reviewed_at` | Raise `--top`, or use `--redo` |
| `skipped <business>: RateLimitError` (or `APIConnectionError`, `InternalServerError`, …) | That one request failed after the SDK's own retries | Run again later; skipped rows are picked up again |
| `ai_review = No review (stop reason: refusal)` | Claude declined to review that site, even after the server-side fallback | Review it by hand |
| An error mentioning a beta header or an unknown parameter | The installed `anthropic` package is too old | `pip install -U anthropic` |

## The spreadsheet

| You see | Why | Do this |
|---|---|---|
| `! master.csv is open in another program (Excel?). Saved to master_HHMMSS.csv instead.` | Excel locks files it has open | Close Excel. The **new** data is in `master_HHMMSS.csv`: delete or rename `master.csv`, rename the new file to `master.csv`, then continue. Otherwise the next agent starts from the old file. |
| Phones look like `+91 98450 12345` with a space in front, or text starts with a space | On purpose: it stops Excel turning numbers into `9.19845E+11` and text into formulas | Nothing. The agents remove the space when they read the file. |
| Your own columns or notes disappeared | Something other than the agents rewrote the file | The agents keep extra columns and never overwrite your `notes`. Check whether a spreadsheet program saved over it. |
