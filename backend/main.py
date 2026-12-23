"""Local HTTP interface for the repository assistant."""

from contextlib import asynccontextmanager
from pathlib import Path
import os
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request
import json
import logging
from time import perf_counter
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from repo_agent.graph import build_graph, run_request
from repo_agent.router import IntentName
from backend.web import api_routes, build_assistant

EXAMPLE_REPO = Path(__file__).resolve().parents[1] / "examples"
STATIC = Path(__file__).resolve().parent / "static"


class AskRequest(BaseModel):
    request: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class AskResponse(BaseModel):
    tool: IntentName
    output: str


def create_app(root: Path = EXAMPLE_REPO, *, assistant=None, access_token: str = "") -> FastAPI:
    @asynccontextmanager
    async def lifespan(api: FastAPI):
        if assistant is None:
            api.state.assistant = build_assistant(root, access_token)
        try:
            yield
        finally:
            if assistant is None:
                api.state.assistant.close()

    api = FastAPI(title="Repo Intelligence Agent", lifespan=lifespan)
    api.state.assistant = assistant
    graph = build_graph(root)
    routes, authorize = api_routes(access_token)
    api.include_router(routes)

    @api.middleware("http")
    async def log_request(request: Request, call_next):
        start = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            logging.getLogger("uvicorn.error").info("%s", json.dumps({
                "event": "http", "method": request.method, "status": status,
                "route": getattr(request.scope.get("route"), "path", "static"),
                "elapsed_ms": round((perf_counter() - start) * 1000)}))

    api.mount("/assets", StaticFiles(directory=STATIC), name="assets")

    @api.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC / "index.html")

    @api.get("/health")
    async def health():
        return {"status": "ok"}

    @api.post("/ask", dependencies=[Depends(authorize)])
    def ask(payload: AskRequest) -> AskResponse:
        result = run_request(graph, payload.request)
        return AskResponse(tool=result["intent"]["name"], output=result["output"])

    return api


load_dotenv()
app = create_app(access_token=os.getenv("REPO_AGENT_ACCESS_TOKEN", ""))


# ── Run the server (for local development) ──
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        port=8000,
        reload=True,  # Auto-reload on code changes during development
    )
