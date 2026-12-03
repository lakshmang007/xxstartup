# Changelog

All notable changes to this project are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). No version has been released yet, so everything is under *Unreleased*.

Each bug is explained in full (what went wrong, the fix, the test that guards it) in [lead_agents/docs/errors-and-fixes.md](lead_agents/docs/errors-and-fixes.md).

## [Unreleased]

### Added

- **Agent 1, Scout** (`lead_agents/agent1_scout.py`):
  - `search`: Google Places API (New) search over 40 localities × 10 categories;
  - `import`: hand-collected CSVs, with loose header matching;
  - name, Bengaluru address and phone checks;
  - `inspect`: website platform tagging (WordPress, Shopify, Wix, other builders, Custom, None), catching parked, dead and listing-only sites.
- **Agent 2, Analyst** (`lead_agents/agent2_analyst.py`):
  - manual-work signals (WhatsApp, phone ordering, PDF catalogues, Google Forms, UPI by hand, long lists with no search);
  - existing automation (cart, booking, payment gateways, chat);
  - contact details and named person;
  - latest dated update, and what changed;
  - category with confidence.
- **Agent 3, Ranker** (`lead_agents/agent3_ranker.py`): five 1–5 scores, a weighted 0–100 lead score, eligibility, ranks, optional PageSpeed Insights, `ranked.csv`, and `shortlist.md` with Top 10 and Top 3 + Bottom 3 options.
- **Agent 4, Reviewer** (`lead_agents/agent4_reviewer.py`): optional Claude review of the top sites, giving manual work, demo ideas, red flags and a 1–5 demo fit. It uses structured output and server-side fallback, treats page text as data, and never overwrites your own notes.
- **Running and politeness:**
  - `lead_agents/run_pipeline.py` runs the agents in order (`--trial`, `--import`, `--pagespeed`, `--review`);
  - polite fetching for every agent: robots.txt, a 2-second gap per site, a 7-day page cache, a 2 MB page limit;
  - Places search retries a busy API (2, 4, 8 s) and remembers finished queries in `data/searched_queries.txt`, so a rerun doesn't pay for them again.
- **Tests and docs:**
  - offline test suite in `lead_agents/tests/` (31 tests: fake websites on 127.0.0.1, fake Places and Claude APIs);
  - documentation: READMEs, `docs/` (architecture, scoring, configuration, troubleshooting, errors and fixes), this changelog, `CONTRIBUTING.md`, issue and pull request templates.

### Changed

- Phone numbers are written as `+91 98450 12345` (toll-free `1800 419 0000`), so Excel keeps them as text.
- Any spreadsheet cell starting with `=`, `+`, `-` or `@` is written with one leading space, so Excel shows it as text instead of running it as a formula. The agents remove the space when they read the file.
- A business is only eligible for the shortlist once Agent 2 has read its website.

### Fixed

- Websites Agent 2 hadn't read were shortlisted with no category and a lead score of about 46 ([F1](lead_agents/docs/errors-and-fixes.md#f1-unread-websites-were-shortlisted)).
- Agent 4 crashed with a traceback when no API key was set, and lost reviews already paid for on unexpected errors ([F2](lead_agents/docs/errors-and-fixes.md#f2-agent-4-crashed-on-a-missing-api-key-and-lost-paid-reviews-on-other-errors)).
- Google Sites websites were treated as "no own website" ([F3](lead_agents/docs/errors-and-fixes.md#f3-google-sites-websites-were-treated-as-no-website)).
- One Places API error stopped the whole search, and a rerun paid for finished queries again ([F4](lead_agents/docs/errors-and-fixes.md#f4-one-places-api-error-stopped-the-search-and-a-rerun-paid-again)).
- Excel showed phones as `9.19845E+11` and ran scraped text as formulas ([F5](lead_agents/docs/errors-and-fixes.md#f5-excel-changed-phone-numbers-and-ran-scraped-text-as-formulas)).
- The project had no tests ([F6](lead_agents/docs/errors-and-fixes.md#f6-no-tests-in-the-project)).
- The UPI check matched bank email addresses such as `hr@kotak.com` ([F7](lead_agents/docs/errors-and-fixes.md#f7-upi-pattern-matched-bank-email-addresses)).
- The named person ran onto the next line ("Priya Sharma Open") ([D1](lead_agents/docs/errors-and-fixes.md#d1-named-person-ran-onto-the-next-line)).
- A site that answered in 0.0 seconds didn't get the "fast" point ([D2](lead_agents/docs/errors-and-fixes.md#d2-a-very-fast-website-was-not-counted-as-fast)).
