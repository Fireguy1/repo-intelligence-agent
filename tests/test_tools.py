import subprocess
import sys
import unittest
from pathlib import Path

from repo_agent.tools import draft_issue, issue_counts


ROOT = Path(__file__).resolve().parents[1]


class ToolTest(unittest.TestCase):
    def run_cli(self, *arguments):
        return subprocess.run([sys.executable, "-m", "repo_agent", *arguments],
                              cwd=ROOT, check=True, capture_output=True, text=True).stdout

    def test_counts_sample_issues_by_status(self):
        self.assertEqual(issue_counts("status"), [("closed", 1), ("open", 3)])
        self.assertEqual(self.run_cli("issues"), "closed: 1\nopen: 3\n")

    def test_counts_sample_issues_by_label(self):
        self.assertIn(("documentation", 1), issue_counts("label"))

    def test_draft_previews_markdown(self):
        output = self.run_cli("draft", "Improve docs", "--body", "Add a local example.")
        self.assertEqual(output, "# Improve docs\n\nAdd a local example.\n")

    def test_draft_validates_title(self):
        with self.assertRaises(ValueError):
            draft_issue("  ", "A description")
