# Contributing

Thanks for helping. This guide covers setting up, testing, the rules every change must keep, and how to propose a change.

## Set up

You need Python 3.9 or newer (development uses 3.13).

```powershell
git clone https://github.com/lakshmang007/xxstartup.git
cd xxstartup/lead_agents
pip install -r requirements.txt
```

## Run the tests

```powershell
python -m unittest discover tests
```

About 15 seconds, no internet, no API keys. The tests start five fake business websites on 127.0.0.1 and fake the Google Places and Claude APIs. Run them before and after every change. A `DeprecationWarning` about `output_format` is expected (see [troubleshooting](lead_agents/docs/troubleshooting.md#setup)).

There is no linter or CI set up yet.

## Rules every change must keep

These come from the project's ground rules and aren't optional:

- **Public pages only.** No logins, no submitting forms, no backend access, no getting around protections.
- **Be polite to websites.** Every request goes through `PoliteFetcher` in `common.py`: it respects robots.txt, waits `DELAY_SECONDS` (2 s) between requests to the same site, and caches pages. Don't add requests that bypass it, and don't lower the delay for real runs. The tests lower it only for their fake local sites.
- **Don't scrape directories that forbid it** (Justdial, Sulekha, IndiaMART and similar). Leads from them are copied by hand and imported.
- **Keep personal data minimal** (India's DPDP Act 2023): business contact details only, nothing more than outreach needs.
- **Never commit secrets or collected data.** Keys go in environment variables, never in `config.py`. `.gitignore` already keeps out `lead_agents/data/` (the sheet, reports and page cache) and any CSV in `lead_agents/` except `leads_template.csv`.

## Where to change things

| You want to | Change | Then |
|---|---|---|
| Add or adjust a category | `CATEGORIES` in `config.py` (`search`, `place_types`, `keywords`) | Avoid words that appear on almost every site |
| Change score weights or the identity minimum | `WEIGHTS`, `MIN_IDENTITY_FOR_SHORTLIST` in `config.py` | Weights must add up to 1.0 |
| Recognise a new site builder | `PLATFORM_RULES` in `agent1_scout.py` | Add a case to `PlatformTests` in `tests/test_helpers.py` |
| Detect a new manual-work or automation sign | The patterns at the top of `agent2_analyst.py`, then `detect_signals()` and `describe()`. Also `score_automation_gap()` in `agent3_ranker.py` if it should change the score. | Add a test, and a row in [scoring.md](lead_agents/docs/scoring.md) |
| Change a scoring rule | The `score_*` functions in `agent3_ranker.py` | Update [scoring.md](lead_agents/docs/scoring.md) and add a test |
| Change what Claude is asked | `SYSTEM`, `SiteReview` and `FACT_FIELDS` in `agent4_reviewer.py` | Keep the line telling Claude that page text is data, not instructions |

How the pieces fit together: [architecture.md](lead_agents/docs/architecture.md).

## When you change behaviour

1. Add or update a test that fails without your change.
2. Update the docs the change affects: README, `docs/scoring.md`, `docs/configuration.md`, `docs/troubleshooting.md`.
3. Add a line under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md).
4. If it fixes a bug, add an entry to [errors-and-fixes.md](lead_agents/docs/errors-and-fixes.md): what went wrong (with an example), the fix, and the test that guards it.

## Proposing a change

1. Create a branch from `main` with a short name, e.g. `fix-upi-pattern`.
2. Keep each pull request to one change; it makes review much easier.
3. Fill in the pull request template; it has a short checklist.

## Reporting a problem

Open an issue and pick a template:

- **Bug report**: an agent crashed or printed an error.
- **Wrong result**: a website got the wrong platform, signal, category or score.

Before posting output, remove API keys and any personal phone numbers or emails.
