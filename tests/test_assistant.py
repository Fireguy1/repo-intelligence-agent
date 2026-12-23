import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver

from backend.main import create_app
from repo_agent.assistant import Assistant
from repo_agent.storage import Store


class AssistantTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.writer = Mock(return_value={"number": 1, "url": "https://github.com/example/demo/issues/1"})
        self.search = Mock(return_value=[{"path": "labels.py", "line": 4, "name": "normalize_label"}])
        self.thread = str(uuid4())
        self.assistant = self.build()

    def build(self):
        checkpoint = sqlite3.connect(self.root / "threads.sqlite3", check_same_thread=False)
        self.addCleanup(checkpoint.close)
        return Assistant(self.search, Store(self.root / "issues.sqlite3"), SqliteSaver(checkpoint),
                         writer=self.writer, repository="example/demo")

    def request(self, text):
        return self.assistant.invoke(self.thread, request=text)

    def test_mixed_request_keeps_order_and_thread_memory_survives_restart(self):
        result = self.request("find normalize_label; count issues by status")
        self.assertEqual(result["tools"], ["search_code", "issue_summary"])
        self.assertEqual(result["results"][1]["counts"], {"closed": 10, "open": 22})
        restored = self.build()
        followup = restored.invoke(self.thread, request="show me that function")
        self.assertEqual(followup["results"][0]["matches"][0]["path"], "labels.py")
        fresh = restored.invoke(str(uuid4()), request="show me that function")
        self.assertIn("message", fresh["results"][0])

    def test_approval_requires_explicit_decision_and_cannot_be_replayed(self):
        result = self.request("draft an issue: Update docs")
        action = result["pending"]
        self.writer.assert_not_called()
        with self.assertRaises(ValueError):
            self.request("yes")
        with self.assertRaises(ValueError):
            self.assistant.invoke(self.thread, decision={"id": str(uuid4()), "approved": True})
        restored = self.build()
        decision = {"id": action["id"], "approved": True}
        approved = restored.invoke(self.thread, decision=decision)
        self.assertEqual(approved["results"][0]["status"], "published")
        with self.assertRaises(ValueError):
            restored.invoke(self.thread, decision=decision)
        self.assertEqual(restored.publish(action)["status"], "published")
        self.writer.assert_called_once_with(action)

    def test_denial_is_side_effect_free(self):
        draft = self.request("draft an issue: Update docs")["pending"]
        result = self.assistant.invoke(self.thread, decision={"id": draft["id"], "approved": False})
        self.assertEqual(result["results"][0]["status"], "denied")
        self.writer.assert_not_called()

    def test_ambiguous_failure_requires_reconciliation(self):
        self.writer.side_effect = TimeoutError
        draft = self.request("draft an issue: Update docs")["pending"]
        self.assistant.invoke(self.thread, decision={"id": draft["id"], "approved": True})
        self.assertEqual(self.build().publish(draft)["status"], "uncertain")
        self.writer.assert_called_once()

    def test_api_auth_and_approval(self):
        app = create_app(assistant=self.assistant, access_token="test-only-token")
        with TestClient(app) as client:
            payload = {"thread_id": self.thread, "request": "draft an issue: Add a demo"}
            self.assertEqual(client.post("/api/message", json=payload).status_code, 401)
            headers = {"Authorization": "Bearer test-only-token"}
            self.assertEqual(client.post("/api/message", json=payload, headers=headers).status_code, 401)
            token = client.post("/api/token", headers=headers).json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            pending = client.post("/api/message", json=payload, headers=headers).json()["pending"]
            restored = client.get(f"/api/thread/{self.thread}", headers=headers).json()
            self.assertEqual(restored["pending"], pending)
            decision = {"thread_id": self.thread, "action_id": pending["id"], "approved": "yes"}
            self.assertEqual(client.post("/api/approval", json=decision, headers=headers).status_code, 422)
            decision["approved"] = True
            result = client.post("/api/approval", json=decision, headers=headers).json()
            self.assertEqual(result["results"][0]["status"], "published")
            self.writer.assert_called_once()
