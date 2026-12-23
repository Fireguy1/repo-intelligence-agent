import unittest
from unittest.mock import Mock, patch

import httpx

from backend.web import telemetry_sink
from repo_agent.integrations import GitHubWriter


class IntegrationTest(unittest.TestCase):
    def test_writer_uses_only_configured_repository_and_records_the_action_id(self):
        writer = GitHubWriter("example/demo", "fixture-token")
        draft = {"id": "action-123", "title": "Update docs", "body": "Add an example.",
                 "repository": "other/repository"}
        reply = httpx.Response(201, json={"number": 7, "html_url": "https://github.com/example/demo/issues/7"})
        with patch("repo_agent.integrations.httpx.post", return_value=reply) as sender:
            result = writer(draft)
        self.assertEqual(result["number"], 7)
        self.assertEqual(sender.call_args.args[0], "https://api.github.com/repos/example/demo/issues")
        self.assertIn("repo-agent-action:action-123", sender.call_args.kwargs["json"]["body"])

    def test_telemetry_only_sends_supplied_metrics(self):
        metrics = {"tools": ["search_code"], "pending_approval": False, "elapsed_ms": 12}
        environment = {"REPO_AGENT_LANGSMITH": "1", "LANGSMITH_API_KEY": "fixture-token"}
        with patch.dict("os.environ", environment, clear=True), patch("langsmith.Client") as factory:
            client = Mock()
            factory.return_value = client
            telemetry_sink()(metrics)
        self.assertEqual(client.create_run.call_args.kwargs["inputs"], {})
        self.assertEqual(client.create_run.call_args.kwargs["outputs"], metrics)
