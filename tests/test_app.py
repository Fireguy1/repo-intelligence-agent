import unittest

from httpx import ASGITransport, AsyncClient

from backend.main import create_app

app = create_app()


class RepositoryAppTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def ask(self, request):
        response = await self.client.post("/ask", json={"request": request})
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def test_preserves_health_endpoint(self):
        response = await self.client.get("/health")
        self.assertEqual(response.json(), {"status": "ok"})

    async def test_returns_a_symbol_location(self):
        result = await self.ask("find function normalize_label")
        self.assertEqual(result["tool"], "search_code")
        self.assertIn("labels.py:4  normalize_label", result["output"])

    async def test_reports_sample_issues(self):
        self.assertEqual(await self.ask("count issues by status"),
                         {"tool": "issue_summary", "output": "closed: 1\nopen: 3"})

    async def test_previews_a_draft(self):
        result = await self.ask("draft an issue: Improve the docs")
        self.assertEqual(result["tool"], "preview_draft")
        self.assertIn("# Improve the docs", result["output"])

    async def test_unsupported_request_returns_help(self):
        self.assertEqual((await self.ask("publish the draft"))["tool"], "help")

    async def test_rejects_blank_requests(self):
        response = await self.client.post("/ask", json={"request": "   "})
        self.assertEqual(response.status_code, 422)
