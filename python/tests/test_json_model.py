import unittest

from list_extract_v4 import ListExtractor
from list_extract_v4.features import FEATURE_NAMES_V3, PAGE_FEATURE_NAMES_V3
from list_extract_v4.extractor import DEFAULT_RANKER
from list_extract_v4.model import TreeEnsemble


def page(body: str) -> str:
    return f"<html><head><title>招生信息</title></head><body>{body}</body></html>"


class JsonModelContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extractor = ListExtractor()

    def test_models_are_json_and_schema_matches(self):
        self.assertEqual(self.extractor.ranker.feature_names, list(FEATURE_NAMES_V3))
        self.assertEqual(self.extractor.page_model.feature_names, list(PAGE_FEATURE_NAMES_V3))
        self.assertEqual(len(FEATURE_NAMES_V3), 134)
        self.assertEqual(len(PAGE_FEATURE_NAMES_V3), 162)
        self.assertEqual(self.extractor.threshold, 0.3)

    def test_no_candidates_is_no_list(self):
        result = self.extractor.extract_html(page("<p>没有列表</p>"), "https://example.edu/")
        self.assertEqual(result["status"], "no_list")
        self.assertEqual(result["entries"], [])

    def test_repeated_rows_are_list(self):
        rows = "".join(
            f'<li><a href="/info/{i}.html">2024年招生章程{i}</a></li>' for i in range(1, 6)
        )
        result = self.extractor.extract_html(
            page(f'<ul class="news_list">{rows}</ul>'), "https://example.edu/"
        )
        self.assertEqual(result["status"], "list")
        self.assertGreaterEqual(len(result["entries"]), 5)

    def test_tree_ensemble_round_trip(self):
        model = TreeEnsemble.load(DEFAULT_RANKER)
        self.assertEqual(len(model.trees), 700)


if __name__ == "__main__":
    unittest.main()
