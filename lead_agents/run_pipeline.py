"""Runs the three agents in order.

  python run_pipeline.py --trial                  # small test: 2 localities x 2 categories
  python run_pipeline.py                          # full run (about 1,000 websites)
  python run_pipeline.py --import my_leads.csv    # skip Google search, use your own CSV of leads
  python run_pipeline.py --review 50              # also have Claude review the top 50 (Agent 4)
"""
import argparse
import os

import agent1_scout
import agent2_analyst
import agent3_ranker


def main():
    ap = argparse.ArgumentParser(description="Run Scout -> Analyst -> Ranker")
    ap.add_argument("--trial", action="store_true", help="small run to test everything first")
    ap.add_argument("--import", dest="import_file", help="CSV of leads you collected by hand")
    ap.add_argument("--source", default="manual", help="where the imported leads came from")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--pagespeed", type=int, default=0)
    ap.add_argument("--review", type=int, default=0, help="have Claude review the top N sites (needs ANTHROPIC_API_KEY)")
    args = ap.parse_args()
    w = ["--workers", str(args.workers)]

    print("\n=== Agent 1: Scout ===")
    if args.import_file:
        agent1_scout.main(["import", args.import_file, "--source", args.source])
    if os.environ.get("GOOGLE_PLACES_API_KEY"):
        cats = "Salon & Spa,Clinic & Healthcare" if args.trial else "all"
        agent1_scout.main(["search", "--localities", "2" if args.trial else "40", "--categories", cats,
                           "--target", "40" if args.trial else "1000"])
    elif not args.import_file:
        print("No GOOGLE_PLACES_API_KEY set and no --import file; using rows already in data/master.csv")
    agent1_scout.main(["inspect", *w])

    print("\n=== Agent 2: Analyst ===")
    agent2_analyst.main(w)

    print("\n=== Agent 3: Ranker ===")
    agent3_ranker.main(["--pagespeed", str(args.pagespeed)])

    if args.review:
        import agent4_reviewer  # imported here so the first three agents run without the anthropic package
        print("\n=== Agent 4: Reviewer (Claude) ===")
        agent4_reviewer.main(["--top", str(args.review), *w])
        agent3_ranker.main([])  # re-rank so shortlist.md shows the AI fit


if __name__ == "__main__":
    main()
