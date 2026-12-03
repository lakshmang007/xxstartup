## What and why

<!-- One or two sentences. Link the issue if there is one: "Fixes #12". -->

## Checklist

- [ ] `python -m unittest discover tests` passes (run inside `lead_agents/`)
- [ ] A test covers the change (fails without it)
- [ ] Docs updated where behaviour changed (README, `docs/scoring.md`, `docs/configuration.md`, `docs/troubleshooting.md`)
- [ ] A line added under `[Unreleased]` in `CHANGELOG.md`
- [ ] Bug fix: entry added to `lead_agents/docs/errors-and-fixes.md`
- [ ] Every web request still goes through `PoliteFetcher` (robots.txt, delay, cache)
- [ ] No API keys, `data/` files or collected lead CSVs in the diff
