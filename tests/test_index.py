import tempfile
import unittest
from pathlib import Path

from chromadb.api.types import EmbeddingFunction

from repo_agent.index import CodeIndex


class FixtureEmbedding(EmbeddingFunction):
    def __init__(self):
        pass

    @staticmethod
    def name():
        return "fixture-embedding"

    def __call__(self, input):
        return [[1.0, 0.0] if "normalize" in document.lower() else [0.0, 1.0]
                for document in input]

    def get_config(self):
        return {}

    @staticmethod
    def build_from_config(config):
        return FixtureEmbedding()


class IndexTest(unittest.TestCase):
    def test_chroma_persists_and_removes_stale_symbols(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            root = path / "code"
            root.mkdir()
            files = root / "labels.py"
            files.write_text("def normalize_label():\n    pass\n\ndef format_title():\n    pass\n",
                             encoding="utf-8")
            first = CodeIndex(root, path / "index", FixtureEmbedding())
            try:
                self.assertEqual(first.search("normalize")[0]["name"], "normalize_label")
            finally:
                first.close()
            second = CodeIndex(root, path / "index", FixtureEmbedding())
            try:
                self.assertEqual(len(second.search("normalize")), 2)
                files.write_text("def format_title():\n    pass\n", encoding="utf-8")
                self.assertEqual([row["name"] for row in second.search("normalize")], ["format_title"])
            finally:
                second.close()
