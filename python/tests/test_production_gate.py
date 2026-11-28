"""生产分流层的单元测试，不改变模型契约测试。"""
import unittest

from list_extract_v4.production_gate import input_health, production_decision


class ProductionGateTest(unittest.TestCase):
    def test_high_confidence_list_goes_fast(self):
        d = production_decision({
            "status": "list", "list_prob": 0.95,
            "entries": [{"url": "https://a/x", "link_status": "href"}],
        })
        self.assertEqual(d["action"], "fast_list")
        self.assertEqual(d["queue"], "fast")

    def test_low_confidence_list_goes_review(self):
        d = production_decision({
            "status": "list", "list_prob": 0.35,
            "entries": [{"url": "https://a/x", "link_status": "href"}],
        })
        self.assertEqual(d["action"], "review")
        self.assertIn("low_list_confidence", d["reasons"])

    def test_list_without_entries_goes_review(self):
        d = production_decision({"status": "list", "list_prob": 0.95, "entries": []})
        self.assertEqual(d["action"], "review")
        self.assertIn("list_without_entries", d["reasons"])

    def test_text_only_list_goes_review(self):
        d = production_decision({
            "status": "list", "list_prob": 0.95,
            "entries": [{"url": "", "link_status": "no_href"}],
        })
        self.assertEqual(d["action"], "review")
        self.assertIn("has_text_only_entry", d["reasons"])

    def test_confident_no_is_slow_not_deleted(self):
        d = production_decision({"status": "no_list", "list_prob": 0.05, "entries": []})
        self.assertEqual(d["action"], "slow_no")
        self.assertEqual(d["queue"], "slow")

    def test_borderline_no_goes_review(self):
        d = production_decision({"status": "no_list", "list_prob": 0.2975, "entries": []})
        self.assertEqual(d["action"], "review")
        self.assertIn("no_list_above_auto_no_band", d["reasons"])

    def test_input_health_flags(self):
        flags = input_health({
            "candidates": [], "url": "https://a/x",
            "entries": [{"url": "", "link_status": "no_href"}],
        })
        self.assertIn("no_structural_candidates", flags)
        self.assertIn("text_only_entries_no_href", flags)


if __name__ == "__main__":
    unittest.main()
