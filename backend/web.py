"""Configure and expose the stateful repository assistant."""

import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import jwt
import logging
import os
import sqlite3
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from langgraph.checkpoint.sqlite import SqliteSaver
from pydantic import BaseModel, Field, StrictBool, field_validator

from repo_agent.assistant import Assistant
from repo_agent.index import CodeIndex
from repo_agent.integrations import GitHubWriter, gemini_tools
from repo_agent.storage import Store


logger = logging.getLogger("uvicorn.error")


class Message(BaseModel):
    thread_id: UUID
    request: str = Field(min_length=1, max_length=500)

    @field_validator("request")
    @classmethod
    def trim_request(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Enter a request.")
        return value


class Approval(BaseModel):
    thread_id: UUID
    action_id: UUID
    approved: StrictBool


def telemetry_sink():
    if os.getenv("REPO_AGENT_LANGSMITH") != "1":
        return None
    from langsmith import Client

    token = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
    if not token:
        raise ValueError("Set a LangSmith API key before enabling telemetry.")
    client = Client(api_key=token)
    project = os.getenv("LANGSMITH_PROJECT", "repo-intelligence-agent")

    def send(metrics: dict) -> None:
        try:
            parent = uuid4()
            end = datetime.now(timezone.utc)
            start = end - timedelta(milliseconds=metrics["elapsed_ms"])
            client.create_run("repo-assistant", id=parent, inputs={}, run_type="chain",
                              start_time=start, end_time=end, outputs=metrics, project_name=project)
            for span in metrics.get("nodes", []):
                stop = start + timedelta(milliseconds=span["elapsed_ms"])
                client.create_run(span["node"], parent_run_id=parent, trace_id=parent,
                                  run_type="chain", inputs={}, outputs=span, start_time=start,
                                  end_time=stop, project_name=project)
                start = stop
        except Exception:
            logger.warning("Assistant telemetry could not be delivered.")

    return send


def build_assistant(fixture: Path, access_token: str) -> Assistant:
    directory = Path(os.getenv("REPO_AGENT_DATA_DIR", ".repo-agent")).resolve()
    custom_root = os.getenv("REPO_AGENT_CODE_ROOT")
    github_token = os.getenv("GITHUB_TOKEN", "")
    github_repo = os.getenv("GITHUB_REPO", "")
    demo_approval = os.getenv("REPO_AGENT_DEMO_APPROVAL") == "1"
    if (custom_root or github_token or os.getenv("GEMINI_API_KEY") or
            os.getenv("REPO_AGENT_LANGSMITH") == "1") and not access_token:
        raise ValueError("Set REPO_AGENT_ACCESS_TOKEN to use a custom index or live integrations.")
    root = Path(custom_root).resolve() if custom_root else fixture
    if not root.is_dir():
        raise ValueError("The configured repository folder does not exist.")
    directory.mkdir(parents=True, exist_ok=True)
    store = Store(Path(os.getenv("SQLITE_DB_PATH") or directory / "issues.sqlite3"))
    connection = sqlite3.connect(directory / "threads.sqlite3", check_same_thread=False)
    checkpoints = SqliteSaver(connection)
    index = CodeIndex(root, Path(os.getenv("CHROMA_PERSIST_DIR") or directory / "chroma"))

    writer = GitHubWriter(github_repo, github_token) if github_token else None
    if github_token and demo_approval:
        raise ValueError("Set REPO_AGENT_DEMO_APPROVAL=0 before enabling GitHub writes.")
    if writer is None and demo_approval:
        writer = lambda action: {"simulated": True}
    model = os.getenv("REPO_AGENT_GEMINI_MODEL")
    key = os.getenv("GEMINI_API_KEY")
    classifier, reporter = gemini_tools(key, model, store) if key and model else (None, None)

    def cleanup():
        try:
            index.close()
        finally:
            connection.close()

    return Assistant(index.search, store, checkpoints, writer=writer,
                     repository=github_repo if github_token else "", classifier=classifier, reporter=reporter,
                     telemetry=telemetry_sink(), cleanup=cleanup)


def api_routes(access_token: str) -> APIRouter:
    signing_key = secrets.token_bytes(32)
    router = APIRouter(prefix="/api")

    @router.post("/token")
    def login(authorization: str = Header(default="")):
        """Exchange the operator secret for a short-lived, process-local JWT."""
        expected = f"Bearer {access_token}".encode()
        if not access_token or not hmac.compare_digest(authorization.encode(), expected):
            raise HTTPException(401, "A valid access token is required.",
                                headers={"WWW-Authenticate": "Bearer"})

        now = datetime.now(timezone.utc)
        token = jwt.encode({"sub": "operator", "aud": "repo-agent", "iat": now,
                            "exp": now + timedelta(minutes=30)}, signing_key, algorithm="HS256")
        return {"access_token": token, "token_type": "bearer", "expires_in": 1800}

    def authorize(authorization: str = Header(default="")):
        if not access_token:
            return
        try:
            if not authorization.startswith("Bearer "):
                raise jwt.InvalidTokenError()
            jwt.decode(authorization[7:], signing_key, algorithms=["HS256"], audience="repo-agent",
                       options={"require": ["sub", "iat", "exp", "aud"]})
        except jwt.InvalidTokenError:
            raise HTTPException(401, "Enter your operator secret to sign in.") from None

    protected = APIRouter(dependencies=[Depends(authorize)])

    def invoke(http_request: Request, thread: UUID, **options):
        try:
            return http_request.app.state.assistant.invoke(str(thread), **options)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @protected.post("/message")
    def message(payload: Message, request: Request):
        return invoke(request, payload.thread_id, request=payload.request)

    @protected.post("/approval")
    def approval(payload: Approval, request: Request):
        return invoke(request, payload.thread_id, decision={
            "id": str(payload.action_id), "approved": payload.approved})

    @protected.get("/thread/{thread_id}")
    def thread(thread_id: UUID, request: Request):
        return request.app.state.assistant.inspect(str(thread_id))

    router.include_router(protected)
    return router, authorize
