"""Agent 3 - Ranker.

Gives every business five 1-5 scores, a 0-100 lead score, and a rank. Then writes:
  data/ranked.csv     every business, best first
  data/shortlist.md   funnel, category table, and both demo options (Top 10, Top 3 + Bottom 3)

  python agent3_ranker.py [--category "Salon & Spa"] [--pagespeed 20]

--pagespeed N asks Google PageSpeed Insights to test the top N sites on a phone
(slow, about 15 s each; set PAGESPEED_API_KEY for a higher daily limit).
"""
import argparse
import os
import time
from datetime import date

import requests

import config
from common import DATA_DIR, parse_date, read_rows, write_rows

HIGH_SCORE = 60
PSI_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
RANKED_COLUMNS = [
    "rank_overall", "rank_in_category", "lead_score", "eligible", "business_name", "category", "locality",
    "website", "platform", "business_model", "score_automation_gap", "score_ui_ux", "score_real_identity",
    "score_catalog_info", "score_recent_update", "manual_signals", "automation_signals",
    "last_update_date", "last_update_what", "phone", "email_on_site", "named_person",
    "google_rating", "review_count", "score_reasons", "ai_demo_fit", "ai_review", "notes",
]


def yes(v):
    return str(v).strip().lower() == "yes"


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def clamp(x):
    return max(1, min(5, int(round(x))))


# ---------- the five scores (5 = best lead on that point) ----------

def score_automation_gap(r):
    """More visible manual work = higher. A site that already sells online scores low."""
    if not yes(r.get("site_live")):
        return 1
    manual = sum(yes(r.get(c)) for c in ("has_whatsapp", "has_phone_ordering", "has_pdf_catalog",
                                          "has_form_or_sheet_ordering", "has_upi_manual", "big_list_no_search"))
    if yes(r.get("has_online_cart")):
        gap = 1 + min(manual, 1)
    elif yes(r.get("has_online_booking")):
        gap = 2 + min(manual, 1)
    else:
        gap = 3 + min(manual, 2)
    if yes(r.get("has_live_chat")):
        gap -= 1
    return clamp(gap)


def score_ui_ux(r):
    """Loads, HTTPS, phone-ready, quick, no placeholder text. Blended with PageSpeed when available."""
    if not yes(r.get("site_live")):
        return 1
    s = 1 + yes(r.get("https")) + yes(r.get("mobile_ready")) + (num(r.get("response_time_s"), 99) < 3) \
        + (not yes(r.get("placeholder_text")))
    psi = r.get("pagespeed_mobile")
    if psi not in ("", None):
        s = (s + 1 + num(psi) / 25) / 2
    return clamp(s)


def score_real_identity(r):
    """Real phone, email, street address, a named person, and GSTIN or 20+ Google reviews."""
    s = (bool(r.get("phone_on_site")) or yes(r.get("phone_ok"))) \
        + bool(r.get("email_on_site")) \
        + (yes(r.get("address_on_site")) or yes(r.get("address_ok"))) \
        + bool(r.get("named_person")) \
        + (bool(r.get("gstin")) or num(r.get("review_count")) >= 20)
    return clamp(max(s, 1))


def score_catalog_info(r):
    """Catalogue/services listed, prices shown, hours shown, no placeholder, copyright not stale."""
    if not yes(r.get("site_live")):
        return 1
    s = 1
    s += yes(r.get("has_catalog_page")) or num(r.get("product_items")) >= 6 or num(r.get("price_mentions")) >= 5
    s += num(r.get("price_mentions")) >= 1
    s += yes(r.get("has_hours"))
    s += not yes(r.get("placeholder_text"))
    cy = num(r.get("copyright_year"))
    if cy and cy < date.today().year - 2:
        s -= 1
    return clamp(s)


def score_recent_update(r):
    """How long since the last dated change (sitemap, page dates, metadata)."""
    d = parse_date(r.get("last_update_date", ""))
    if d:
        months = (date.today() - d).days / 30.4
        return 5 if months <= 3 else 4 if months <= 6 else 3 if months <= 12 else 2 if months <= 24 else 1
    cy = num(r.get("copyright_year"))
    return 2 if cy >= date.today().year - 1 else 1  # copyright year alone is weak evidence


def score_row(r):
    scores = {
        "automation_gap": score_automation_gap(r),
        "ui_ux": score_ui_ux(r),
        "real_identity": score_real_identity(r),
        "catalog_info": score_catalog_info(r),
        "recent_update": score_recent_update(r),
    }
    for k, v in scores.items():
        r[f"score_{k}"] = v
    r["lead_score"] = round(100 * sum(config.WEIGHTS[k] * (v - 1) / 4 for k, v in scores.items()))
    r["eligible"] = "yes" if (yes(r.get("site_live")) and r.get("platform") not in ("None", "Unknown", "")
                              and num(r.get("pages_read")) > 0  # Agent 2 has actually read the site
                              and scores["real_identity"] >= config.MIN_IDENTITY_FOR_SHORTLIST) else "no"
    updated = r.get("last_update_date") or "unknown"
    r["score_reasons"] = (f"gap {scores['automation_gap']}: {r.get('manual_signals') or r.get('business_model', '')}"
                          f" | identity {scores['real_identity']} | updated {updated}"
                          f" ({r.get('last_update_source', '')}) | ui {scores['ui_ux']} | catalog {scores['catalog_info']}")


def rank(rows):
    for r in rows:
        score_row(r)
    order = sorted(rows, key=lambda r: (r["eligible"] != "yes", -r["lead_score"], -num(r.get("review_count"))))
    per_cat = {}
    n = 0
    for r in order:
        if r["eligible"] == "yes":
            n += 1
            per_cat[r.get("category", "")] = per_cat.get(r.get("category", ""), 0) + 1
            r["rank_overall"], r["rank_in_category"] = n, per_cat[r.get("category", "")]
        else:
            r["rank_overall"] = r["rank_in_category"] = ""
    return order


def add_pagespeed(order, n):
    key = os.environ.get("PAGESPEED_API_KEY", "")
    picked = [r for r in order if r["eligible"] == "yes" and r.get("pagespeed_mobile", "") == ""][:n]
    print(f"PageSpeed check for {len(picked)} sites (about 15 s each)")
    for i, r in enumerate(picked, 1):
        params = [("url", r.get("final_url") or r["website"]), ("strategy", "mobile"), ("category", "performance")]
        if key:
            params.append(("key", key))
        try:
            resp = requests.get(PSI_URL, params=params, timeout=120)
            resp.raise_for_status()
            r["pagespeed_mobile"] = round(resp.json()["lighthouseResult"]["categories"]["performance"]["score"] * 100)
        except (requests.RequestException, KeyError, TypeError, ValueError) as e:
            print(f"  could not test {r['website']}: {type(e).__name__}")
        print(f"  [{i}/{len(picked)}] {r.get('pagespeed_mobile', '-')}  {r['website']}")
        time.sleep(1)


# ---------- report ----------

def md_table(rows, cols):
    head = "| " + " | ".join(c for c, _ in cols) + " |\n|" + "---|" * len(cols) + "\n"
    body = "".join("| " + " | ".join(str(f(r)).replace("|", "/") for _, f in cols) + " |\n" for r in rows)
    return head + body


def shortlist(order, category):
    eligible = [r for r in order if r["eligible"] == "yes"]
    cats = {}
    for r in eligible:
        cats.setdefault(r.get("category", ""), []).append(r)
    table = sorted(((c, len(rs), sum(r["lead_score"] >= HIGH_SCORE for r in rs),
                     round(sum(r["lead_score"] for r in rs) / len(rs))) for c, rs in cats.items()),
                   key=lambda t: (-t[2], -t[1], -t[3]))
    if not category:
        category = table[0][0] if table else ""
    pool = cats.get(category, [])
    top10, top3 = pool[:10], pool[:3]
    bottom3 = [r for r in pool[3:]][-3:]

    funnel = [
        ("Businesses found", len(order)),
        ("Website listed", sum(bool(r.get("website")) for r in order)),
        ("Website works", sum(yes(r.get("site_live")) for r in order)),
        ("Shows manual work (gap 4-5)", sum(r["score_automation_gap"] >= 4 for r in order)),
        ("Owner reachable (eligible)", len(eligible)),
        (f"High score ({HIGH_SCORE}+)", sum(r["lead_score"] >= HIGH_SCORE for r in eligible)),
    ]
    lead_cols = [
        ("#", lambda r: r["rank_in_category"]), ("Business", lambda r: r.get("business_name", "")),
        ("Locality", lambda r: r.get("locality", "")), ("Platform", lambda r: r.get("platform", "")),
        ("Score", lambda r: r["lead_score"]), ("Gap", lambda r: r["score_automation_gap"]),
        ("ID", lambda r: r["score_real_identity"]), ("AI fit", lambda r: r.get("ai_demo_fit") or "-"),
        ("Updated", lambda r: r.get("last_update_date") or "?"),
        ("Manual work seen", lambda r: r.get("manual_signals") or r.get("business_model", "")),
        ("Website", lambda r: r.get("website", "")),
    ]
    md = f"# Lead shortlist ({date.today().isoformat()})\n\n## Funnel\n\n"
    md += md_table(funnel, [("Step", lambda t: t[0]), ("Count", lambda t: t[1])])
    md += "\n## Categories (eligible leads)\n\n"
    md += md_table(table, [("Category", lambda t: t[0]), ("Eligible", lambda t: t[1]),
                           (f"Score {HIGH_SCORE}+", lambda t: t[2]), ("Avg score", lambda t: t[3])])
    md += f"\n## Demo category: {category or 'none yet'}\n\n"
    md += "### Option A: Top 10\n\n" + md_table(top10, lead_cols)
    md += "\n### Option B: Top 3 + Bottom 3\n\nTop 3:\n\n" + md_table(top3, lead_cols)
    md += ("\nBottom 3 (lowest scores that still have a working site and a reachable owner):\n\n"
           + md_table(bottom3, lead_cols))
    return md, category


def main(argv=None):
    ap = argparse.ArgumentParser(description="Agent 3 - Ranker")
    ap.add_argument("--category", default="", help="pick the demo category yourself")
    ap.add_argument("--pagespeed", type=int, default=0, help="test the top N sites with PageSpeed Insights")
    args = ap.parse_args(argv)

    rows = read_rows()
    if not rows:
        print("No data yet. Run Agents 1 and 2 first.")
        return
    order = rank(rows)
    if args.pagespeed:
        add_pagespeed(order, args.pagespeed)
        order = rank(rows)
    write_rows(order)
    write_rows(order, DATA_DIR / "ranked.csv", columns=RANKED_COLUMNS)
    md, category = shortlist(order, args.category)
    (DATA_DIR / "shortlist.md").write_text(md, encoding="utf-8")
    eligible = sum(r["eligible"] == "yes" for r in order)
    print(f"Ranked {len(order)} businesses ({eligible} eligible). Demo category: {category or 'none yet'}")
    print(f"See {DATA_DIR / 'shortlist.md'} and {DATA_DIR / 'ranked.csv'}")


if __name__ == "__main__":
    main()
