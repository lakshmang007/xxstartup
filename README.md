# xxstartup

Tools for a startup that builds automation (online ordering, booking, payments, catalogue updates) for small businesses in Bengaluru.

The first tool, **[lead_agents](lead_agents/README.md)**, finds out which local businesses would gain the most from that. It collects about 1,000 Bengaluru business websites and checks each one's name, address and phone. It tags what each site is built on, spots the work being done by hand (WhatsApp orders, PDF menus, UPI checked by hand) and ranks the best candidates for a demo.

## What's here

```
xxstartup/
├── lead_agents/            Step 1: collect, check, categorise and rank business websites
│   ├── agent1_scout.py     find businesses, tag the website platform
│   ├── agent2_analyst.py   manual work, contacts, last update, category
│   ├── agent3_ranker.py    scores, lead score, shortlist
│   ├── agent4_reviewer.py  optional second look by Claude
│   ├── run_pipeline.py     runs them in order
│   ├── config.py           every setting
│   ├── tests/              offline tests (no internet, no keys)
│   └── docs/               architecture, scoring, configuration, troubleshooting, bug log
├── CHANGELOG.md
└── CONTRIBUTING.md
```

## Quick start

You need Python 3.9 or newer.

```powershell
cd lead_agents
pip install -r requirements.txt
python -m unittest discover tests
python run_pipeline.py --trial
```

The test command checks everything offline in about 15 seconds. The trial run needs a Google Places API key, or a CSV of leads you collected yourself. [lead_agents/README.md](lead_agents/README.md) explains both.

## Documentation

- [lead_agents/README.md](lead_agents/README.md): install, run, output, scoring summary
- [Architecture](lead_agents/docs/architecture.md): how the agents fit together
- [Signals and scoring](lead_agents/docs/scoring.md): every rule behind the lead score
- [Configuration](lead_agents/docs/configuration.md): `config.py` and environment variables
- [Troubleshooting](lead_agents/docs/troubleshooting.md): messages you may see and what to do
- [Errors found and how they were fixed](lead_agents/docs/errors-and-fixes.md): the bug log
- [CHANGELOG.md](CHANGELOG.md): what changed

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Run `python -m unittest discover tests` inside `lead_agents/` before and after a change.

## License

No license file has been added yet, so by default all rights are reserved by the author.
