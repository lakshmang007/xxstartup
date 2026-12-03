"""Fast unit tests: cleaners, CSV safety, platform rules, regex signals, scoring. No network."""
import support  # noqa: F401  (sets the test data folder first)

import os
import tempfile
import unittest

import agent1_scout
import agent3_ranker
from agent2_analyst import UPI_MANUAL
from common import is_aggregator, normalize_phone, read_rows, site_key, write_rows


class PhoneTests(unittest.TestCase):
    def test_indian_numbers_get_one_spaced_format(self):
        for raw in ("098450 12345", "+91 98450 12345", "+919845012345", "9845012345", "+91-98450-12345"):
            self.assertEqual(normalize_phone(raw), "+91 98450 12345", raw)

    def test_landline_and_toll_free(self):
        self.assertEqual(normalize_phone("080 4123 4567"), "+91 80412 34567")
        self.assertEqual(normalize_phone("1800-419-0000"), "1800 419 0000")

    def test_invalid_numbers_are_dropped(self):
        for raw in ("12345", "", None, "0000000000"):
            self.assertEqual(normalize_phone(raw), "", raw)

    def test_normalising_twice_changes_nothing(self):
        once = normalize_phone("098450 12345")
        self.assertEqual(normalize_phone(once), once)


class CsvTests(unittest.TestCase):
    def test_formula_like_cells_are_written_as_text_and_read_back_unchanged(self):
        values = ["+91 98450 12345", "- new menu added", '=HYPERLINK("http://x.in","click")', "@home",
                  "plain text", " already has a space", "", "-"]
        path = os.path.join(tempfile.mkdtemp(), "t.csv")
        write_rows([{"v": v} for v in values], path, columns=["v"])
        with open(path, encoding="utf-8-sig") as f:
            raw = f.read()
        self.assertIn('" =HYPERLINK(', raw)   # Excel sees text, not a formula
        self.assertIn("\n - new menu added", raw)
        self.assertEqual([r["v"] for r in read_rows(path)], values)


class UrlTests(unittest.TestCase):
    def test_google_sites_is_an_own_website(self):
        self.assertFalse(is_aggregator("https://sites.google.com/view/glowsalon"))

    def test_google_sites_businesses_do_not_count_as_duplicates(self):
        a = site_key("https://sites.google.com/view/glowsalon/")
        b = site_key("https://sites.google.com/view/otherspa")
        self.assertNotEqual(a, b)
        self.assertEqual(a, site_key("https://sites.google.com/view/glowsalon"))

    def test_listing_sites_are_still_aggregators(self):
        for url in ("https://instagram.com/x", "https://maps.google.com/?cid=1", "https://www.google.com/maps/place/x",
                    "https://www.justdial.com/Bangalore/x"):
            self.assertTrue(is_aggregator(url), url)

    def test_same_host_is_a_duplicate(self):
        self.assertEqual(site_key("http://www.Shop.in/menu"), site_key("https://shop.in"))


class PlatformTests(unittest.TestCase):
    def check(self, html, bucket, detail_part, headers=None):
        got_bucket, got_detail = agent1_scout.detect_platform(html, headers or {})
        self.assertEqual(got_bucket, bucket)
        self.assertIn(detail_part, got_detail)

    def test_builders(self):
        self.check('<script src="https://cdn.shopify.com/x.js"></script>', "Shopify", "Shopify")
        self.check('<meta name="generator" content="Wix.com Website Builder">', "Wix", "Wix")
        self.check('<link href="/wp-content/themes/astra/style.css"> woocommerce', "WordPress", "WooCommerce")
        self.check('<script src="https://www.gstatic.com/atari/js/x.js"></script>', "Other builder", "Google Sites")
        self.check("<html><body>hand made</body></html>", "Custom", "no known site builder")

    def test_header_fingerprint(self):
        self.check("<html></html>", "Shopify", "Shopify", headers={"x-shopify-stage": "production"})


class UpiTests(unittest.TestCase):
    def test_upi_handles_match(self):
        for text in ("Pay to sweetcrumbs@okaxis", "UPI: shop@ybl.", "name@paytm", "scan the QR to pay"):
            self.assertTrue(UPI_MANUAL.search(text), text)

    def test_bank_email_addresses_do_not_match(self):
        for text in ("accounts@icici.co.in", "hr@kotak.com", "write to sbi@sbi.co.in"):
            self.assertIsNone(UPI_MANUAL.search(text), text)


class UiScoreTests(unittest.TestCase):
    BASE = {"site_live": "yes", "https": "yes", "mobile_ready": "yes"}

    def test_instant_response_counts_as_fast(self):
        self.assertEqual(agent3_ranker.score_ui_ux({**self.BASE, "response_time_s": "0.0"}), 5)

    def test_slow_or_unknown_response_does_not(self):
        self.assertEqual(agent3_ranker.score_ui_ux({**self.BASE, "response_time_s": "4.2"}), 4)
        self.assertEqual(agent3_ranker.score_ui_ux(self.BASE), 4)


class EligibilityTests(unittest.TestCase):
    BASE = {"site_live": "yes", "platform": "WordPress", "phone_ok": "yes", "address_ok": "yes",
            "review_count": "50", "category": "Salon & Spa"}

    def eligible(self, **extra):
        row = {**self.BASE, **extra}
        agent3_ranker.score_row(row)
        return row["eligible"]

    def test_site_read_by_agent2_is_eligible(self):
        self.assertEqual(self.eligible(pages_read="3"), "yes")

    def test_site_agent2_has_not_read_is_not_eligible(self):
        self.assertEqual(self.eligible(), "no")
        self.assertEqual(self.eligible(pages_read="0"), "no")

    def test_weak_identity_is_not_eligible(self):
        self.assertEqual(self.eligible(pages_read="3", phone_ok="no", review_count="2"), "no")


if __name__ == "__main__":
    unittest.main()
