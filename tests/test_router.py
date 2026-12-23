import unittest

from repo_agent.router import route_request


class RouterTest(unittest.TestCase):
    def test_routes_search_and_preserves_symbol_case(self):
        self.assertEqual(route_request("Find the class SomeObject"),
                         {"name": "search_code", "argument": "SomeObject"})

    def test_routes_sample_summary(self):
        self.assertEqual(route_request("Summarize the sample issues by LABEL?"),
                         {"name": "issue_summary", "argument": "label"})

    def test_routes_draft_with_original_title(self):
        self.assertEqual(route_request("Draft an issue: Improve Docs"),
                         {"name": "preview_draft", "argument": "Improve Docs"})

    def test_unsupported_request_routes_to_help(self):
        self.assertEqual(route_request("Open a GitHub issue now"),
                         {"name": "help", "argument": ""})
