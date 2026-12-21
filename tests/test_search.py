import tempfile
import unittest
from pathlib import Path

from repo_agent.search import find_symbols, search


class SymbolSearchTest(unittest.TestCase):
    def test_ranks_name_match_and_reports_location(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "module.py").write_text(
                "def format_title():\n    return 'normalize label'\n\n"
                "async def normalize_label():\n    pass\n", encoding="utf-8")
            matches = search(find_symbols(root), "normalize label")
            self.assertEqual(matches[0].name, "normalize_label")
            self.assertEqual((matches[0].path, matches[0].line), ("module.py", 4))

    def test_skips_hidden_and_invalid_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            hidden = root / ".private"
            hidden.mkdir()
            (hidden / "hidden.py").write_text("def secret(): pass", encoding="utf-8")
            (root / "broken.py").write_text("def invalid(", encoding="utf-8")
            self.assertEqual(find_symbols(root), [])

    def test_returns_empty_when_there_is_no_match(self):
        root = Path(__file__).resolve().parents[1] / "examples"
        self.assertEqual(search(find_symbols(root), "quasar"), [])
