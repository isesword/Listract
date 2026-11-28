import hashlib
import json
import unittest
from pathlib import Path


class BundledModelTest(unittest.TestCase):
    def test_bundled_model_is_present(self):
        import listract

        root = Path(listract.__file__).resolve().parent / "model"
        self.assertTrue((root / "ranker_v4.json").exists())
        self.assertTrue((root / "page_status_v4.json").exists())
        self.assertTrue((root / "policy_v4.json").exists())

    def test_bundled_model_matches_manifest(self):
        import listract

        root = Path(listract.__file__).resolve().parent / "model"
        manifest = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))
        for name, meta in manifest.items():
            if not isinstance(meta, dict):
                continue
            path = root / name
            self.assertTrue(path.exists(), name)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, meta["sha256"], name)


if __name__ == "__main__":
    unittest.main()
