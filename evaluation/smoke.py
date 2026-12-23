"""Smoke-test the HTTP app with real local embeddings and simulated approval."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
from fastapi.testclient import TestClient

from backend.main import create_app


def main():
    cache = os.getenv("REPO_AGENT_SMOKE_MODEL_CACHE")
    if cache:
        ONNXMiniLM_L6_V2.DOWNLOAD_PATH = Path(cache)
    with TemporaryDirectory() as temporary:
        os.environ["REPO_AGENT_DATA_DIR"] = temporary
        os.environ["REPO_AGENT_DEMO_APPROVAL"] = "1"
        for key in ("GITHUB_TOKEN", "GITHUB_REPO", "REPO_AGENT_CODE_ROOT",
                    "REPO_AGENT_GEMINI_MODEL", "REPO_AGENT_LANGSMITH", "GEMINI_API_KEY",
                    "SQLITE_DB_PATH", "CHROMA_PERSIST_DIR"):
            os.environ.pop(key, None)
        verify_restart(lambda: TestClient(create_app()))


def verify_restart(open_client):
    thread = str(uuid4())
    with open_client() as client:
        assert "Repo Intelligence Agent" in client.get("/").text
        response = client.post("/api/message", json={
            "thread_id": thread, "request": "find normalize_label; count issues by status"})
        response.raise_for_status()
        result = response.json()
        assert result["tools"] == ["search_code", "issue_summary"]
        assert result["results"][0]["matches"][0]["name"] == "normalize_label"
        assert result["results"][1]["counts"]["open"] == 22
        response = client.post("/api/message", json={
            "thread_id": thread, "request": "draft an issue: Verify approvals"})
        response.raise_for_status()
        action_id = response.json()["pending"]["id"]

    with open_client() as client:
        response = client.post("/api/approval", json={
            "thread_id": thread, "action_id": action_id, "approved": True})
        response.raise_for_status()
        assert response.json()["results"][0]["status"] == "simulated"
        response = client.post("/api/message", json={
            "thread_id": thread, "request": "show me that function"})
        response.raise_for_status()
        assert response.json()["results"][0]["matches"][0]["name"] == "normalize_label"
    print("Verified semantic search, SQLite, approval, and thread memory across app restart.")


if __name__ == "__main__":
    main()
