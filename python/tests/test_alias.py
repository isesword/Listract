import unittest


class PublicFacadeTest(unittest.TestCase):
    def test_listract_exports_extractor(self):
        from listract import ListExtractor

        self.assertTrue(callable(ListExtractor))

    def test_listract_exports_version(self):
        import listract

        self.assertEqual(listract.__version__, "4.3.0")


if __name__ == "__main__":
    unittest.main()
