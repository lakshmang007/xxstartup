# Errors found and how they were fixed

A record of every bug found in the lead agents so far: what went wrong, why, what changed, and which test now guards it. Newest review first. For problems you may hit while *using* the agents (missing keys, sites that won't load), see [troubleshooting.md](troubleshooting.md).

## Summary

| ID | Found | Severity | Area | Problem | Status |
|---|---|---|---|---|---|
| [F1](#f1-unread-websites-were-shortlisted) | Code review, 2026-12-03 | 🟠 Major | Agent 3 | Websites Agent 2 hadn't read were shortlisted | Fixed |
| [F2](#f2-agent-4-crashed-on-a-missing-api-key-and-lost-paid-reviews-on-other-errors) | Code review, 2026-12-03 | 🟡 Minor | Agent 4 | Crash on a missing API key; other errors lost paid reviews | Fixed |
| [F3](#f3-google-sites-websites-were-treated-as-no-website) | Code review, 2026-12-03 | 🟡 Minor | Agent 1 | Google Sites websites counted as "no own website" | Fixed |
| [F4](#f4-one-places-api-error-stopped-the-search-and-a-rerun-paid-again) | Code review, 2026-12-03 | 🟡 Minor | Agent 1 | One Places API error stopped the search; a rerun paid again | Fixed |
| [F5](#f5-excel-changed-phone-numbers-and-ran-scraped-text-as-formulas) | Code review, 2026-12-03 | 🟡 Minor | Spreadsheet | Excel mangled phones and ran scraped text as formulas | Fixed |
| [F6](#f6-no-tests-in-the-project) | Code review, 2026-12-03 | 🟡 Minor | Project | No tests in the project | Fixed |
| [F7](#f7-upi-pattern-matched-bank-email-addresses) | Code review, 2026-12-03 | 🔵 Nitpick | Agent 2 | UPI check matched bank email addresses | Fixed |
| [D1](#d1-named-person-ran-onto-the-next-line) | First offline test run | Bug | Agent 2 | Named person picked up the next word ("Priya Sharma Open") | Fixed |
| [D2](#d2-a-very-fast-website-was-not-counted-as-fast) | First offline test run | Bug | Agent 3 | A 0.0-second response wasn't counted as fast | Fixed |

The 2026-12-03 review was a local CodeRabbit-style review of the whole project (profile "chill"). Its verdict was *request changes* because of F1. Every finding was fixed the same day and all 29 tests pass.

---

## Code review, 2026-12-03

### F1. Unread websites were shortlisted

**Severity:** 🟠 Major · **File:** `agent3_ranker.py`, `score_row()`

**What went wrong.** Agent 3 decided `eligible` from Agent 1's columns only: the site works, the platform is known, and Real identity ≥ 3. Agent 1 alone can reach identity 3 (valid phone + Bengaluru address + 20 Google reviews). So a row Agent 2 had never read got through, which happens after:

- `agent2_analyst.py --limit 50`;
- pressing Ctrl+C;
- "Could not re-read website".

With no signal flags, such a row scored automation gap 3 and a lead score of about 46, with an empty category. In a test, 5 unread rows all came out eligible at 46. They outranked every analysed site that already had a cart, could fill the Top 10, and could make the shortlist say "Demo category: none yet". Agent 4 would then pay Claude to review them.

**Fix.** Eligibility also requires that Agent 2 read at least one page:

```python
r["eligible"] = "yes" if (yes(r.get("site_live")) and r.get("platform") not in ("None", "Unknown", "")
                          and num(r.get("pages_read")) > 0  # Agent 2 has actually read the site
                          and scores["real_identity"] >= config.MIN_IDENTITY_FOR_SHORTLIST) else "no"
```

**Guarded by:** `test_helpers.EligibilityTests`, `test_pipeline.PipelineTests.test_nothing_is_eligible_before_agent2_reads_the_sites`.

### F2. Agent 4 crashed on a missing API key and lost paid reviews on other errors

**Severity:** 🟡 Minor · **File:** `agent4_reviewer.py`, `main()`

**What went wrong.** The loop caught only `AuthenticationError`, `APIStatusError` and `APIConnectionError`. With `ANTHROPIC_API_KEY` unset, the SDK raises a `TypeError` ("Could not resolve authentication method") instead. So the friendly message never showed and you got a long traceback.

Any other unexpected error (a page that fails to parse, an unreadable reply) also ended the run before saving, losing up to 9 reviews already paid for. The `AuthenticationError` branch didn't save either.

**Fix.**

- Every exit path saves first.
- A missing key stops with `No Anthropic API key found. Set ANTHROPIC_API_KEY (see README).`
- Any other error skips that one site (`skipped <business>: <ErrorType>`) and the run continues. Skipped sites are retried on the next run.

**Guarded by:** `test_pipeline.ReviewerTests.test_missing_api_key_stops_with_a_clear_message` and `test_a_bad_reply_skips_the_site_and_the_run_finishes`.

### F3. Google Sites websites were treated as "no website"

**Severity:** 🟡 Minor · **File:** `common.py`, `is_aggregator()` and `site_key()`

**What went wrong.** `google.com` is on the list of listing sites (for Google Maps links), so `sites.google.com/view/glowsalon` also matched. Agent 1 marked it `platform: None, only a sites.google.com page, no own website`. A real business website built with Google Sites was never eligible, and the "Google Sites" platform rule could never fire.

Removing it from the list alone wasn't enough. The duplicate check uses the host, and every Google Sites business shares the host `sites.google.com`, so all but the first would have been dropped as duplicates.

**Fix.** A new `SHARED_SITE_HOSTS = ("sites.google.com",)`:

- `is_aggregator()` returns `False` for those hosts;
- `site_key()` uses the full link for them, as it already did for listing sites.

**Guarded by:** `test_helpers.UrlTests`.

### F4. One Places API error stopped the search, and a rerun paid again

**Severity:** 🟡 Minor · **File:** `agent1_scout.py`, `places_search()` and `cmd_search()`

**What went wrong.** Any reply other than 200 from the Places API raised `RuntimeError` and ended the search with a traceback, including a temporary 429 (rate limit) or 503. There was no retry.

Rows were saved after each query, but nothing recorded which queries were finished. A rerun started again at the first locality and re-sent every completed query: each a billed request that now only returned duplicates. If a 400-query run failed at query 300, the rerun paid for 300 queries again.

**Fix.**

- New `places_post()`: retries 429, 5xx and network drops after 2, 4 and 8 seconds.
- If it still fails, the search saves, stops with "run the same command again to continue", and doesn't mark that query done.
- Finished queries are appended to `data/searched_queries.txt` and skipped on the next run. Delete the file to search everything again.

**Guarded by:** `test_places.PlacesSearchTests` (paging and skips, rerun makes no new calls, busy API retried, API down saves and resumes).

### F5. Excel changed phone numbers and ran scraped text as formulas

**Severity:** 🟡 Minor · **File:** `common.py`, `normalize_phone()`, `write_rows()`, `read_rows()`

**What went wrong.** This was confirmed by opening the CSV in Excel (en-IN) on the development machine:

| Cell in the CSV | What Excel showed |
|---|---|
| `+919845012345` | `9.19845E+11` (a number; the `+` is lost) |
| `- new menu added` (scraped text) | `#NAME?` (treated as a formula) |
| `=HYPERLINK("http://x.in","click")` | A live link (CSV injection: a website could plant a formula) |
| `+91-98450-12345` | `-110704` (calculated as 91 − 98450 − 12345) |
| `18004190000` | `1.8E+10` |

The README tells you to open these files in Excel, so the phone columns would have been unusable for outreach.

**Fix.**

- Phones are written with spaces: `+91 98450 12345`; toll-free `1800 419 0000`. Excel keeps those as text.
- `write_rows()` adds one leading space to any cell starting with `=`, `+`, `-` or `@`. Excel then shows it as text. `read_rows()` removes that space, so the agents read back exactly what they wrote.
- A leading apostrophe (the usual trick) was tested and rejected: Excel shows it as part of the text when opening a CSV.

Re-checked in Excel after the fix: every cell above shows as text.

**Guarded by:** `test_helpers.PhoneTests`, `test_helpers.CsvTests`.

### F6. No tests in the project

**Severity:** 🟡 Minor · **Folder:** `tests/`

**What went wrong.** The agents had been checked during development with an offline harness, but it lived in a temporary folder outside the project. Any later change to a pattern or weight could silently change who gets shortlisted. F1, F3 and F7 are exactly the kind of bug tests catch.

**Fix.** 29 tests (more added since) using Python's built-in `unittest` (nothing extra to install), run with `python -m unittest discover tests`:

| File | Covers |
|---|---|
| `tests/test_helpers.py` | Phones, CSV safety, duplicate keys, platform rules, UPI pattern, UI/UX speed point, eligibility |
| `tests/test_places.py` | Places search with the API faked: paging, skips, duplicates, retries, resume |
| `tests/test_pipeline.py` | Agents 1–3 on five fake websites on 127.0.0.1, then Agent 4 with Claude's API faked: request shape, refusal, your own notes kept, bad replies, missing key |
| `tests/support.py` | Shared setup: temporary data folder, fake websites |

### F7. UPI pattern matched bank email addresses

**Severity:** 🔵 Nitpick · **File:** `agent2_analyst.py`, `UPI_MANUAL`

**What went wrong.** The pattern for UPI handles (`name@icici`, `name@kotak`, …) also matched emails such as `accounts@icici.co.in` or `hr@kotak.com`. A site listing a bank email got a false "UPI ID/QR payment checked by hand" signal and a higher automation gap.

**Fix.** A UPI handle is never followed by a dot and more letters, so the pattern now ends with `(?!\.\w)`. `name@okaxis` still matches; `hr@kotak.com` doesn't.

**Guarded by:** `test_helpers.UpiTests`.

---

## Found while building

These came up in the first offline run of all three agents against fake websites, before the code was shared.

### D1. Named person ran onto the next line

**File:** `agent2_analyst.py`, `parse_page()` and the `PERSON` patterns

**What went wrong.** The bakery page said `Founder: Priya Sharma`, and the next line said `Open Mon - Sat`. Agent 2 recorded `named_person = Priya Sharma Open`.

Two things combined:

- the page text was flattened into one line, so the line break disappeared;
- the name patterns used `\s+`, which matches line breaks too.

**Fix.**

- `parse_page()` now puts a line break after every block element (paragraph, heading, list item, table cell, …), so the text keeps one line per block.
- The name patterns use `[ ]+` (spaces only), so a name can't continue onto the next line.

**Guarded by:** `test_pipeline.PipelineTests.test_identity_and_freshness` (expects exactly `Priya Sharma`).

### D2. A very fast website was not counted as fast

**File:** `agent3_ranker.py`, `score_ui_ux()`

**What went wrong.** The UI/UX score gives a point for answering in under 3 seconds:

```python
(0 < num(r.get("response_time_s"), 99) < 3)
```

The `0 <` was meant to skip rows with no time recorded, but a missing time already becomes 99. A site that answered in 0.0 seconds (rounded) lost the point.

**Fix.**

```python
(num(r.get("response_time_s"), 99) < 3)
```

**Guarded by:** `test_helpers.UiScoreTests` (added when this log was written).

---

## Known and left as is

| Item | Why it stays |
|---|---|
| `DeprecationWarning: The 'output_format' parameter is deprecated` while running tests | In the installed Anthropic SDK (0.79), `output_format` is the only way to have the reply parsed into the `SiteReview` fields. Switching would break the review. Revisit after upgrading `anthropic`. |
| Docstring coverage is 30% (16 of 53 public functions) | Flagged as a warning in the review, not a bug. |
| Landlines are written in the mobile layout, e.g. `+91 80412 34567` | Mobile and landline numbers can't be told apart reliably (both can start with 80). The digits are correct, and Excel keeps it as text. |

## Adding an entry

When you fix a bug, add a row to the summary and a section with **What went wrong** (including a concrete example), the **Fix**, and the test that now **guards** it. Add a line to [CHANGELOG.md](../../CHANGELOG.md) too.
