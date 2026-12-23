"""Stateful tool routing, approval, and execution for the web assistant."""

import json
import logging
import re
from functools import wraps
from threading import Lock
from time import perf_counter
from typing import TypedDict
from uuid import uuid4

from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context

from .router import Intent, route_request
from .storage import Store


logger = logging.getLogger("uvicorn.error")
FOLLOW_UP = re.compile(r"(?:show(?: me)? (?:that|it)(?: (?:function|class|symbol))?|where is it)\??", re.I)


class State(TypedDict, total=False):
    request: str
    summary: str
    plan: list[Intent]
    cursor: int
    tools: list[str]
    output: list[dict]
    last_match: dict
    pending: dict


def plan_request(request: str, classifier=None) -> list[Intent]:
    if re.search(r"(?i)^\s*(delete|drop|alter|update|insert|truncate|remove)\b", request):
        return [{"name": "blocked", "argument": ""}]
    if classifier and not FOLLOW_UP.fullmatch(request):
        proposed = classifier(request)
        if proposed:
            wants_draft = re.search(r"(?i)\b(draft|prepare|open|create|file)\b.*\bissue\b", request)
            if not any(step["name"] == "preview_draft" for step in proposed) or wants_draft:
                return [dict(step, origin="model") for step in proposed]

    parts = re.split(r"\s+and then\s+|;\s*", request.strip(), maxsplit=3, flags=re.I)
    plan = []
    for part in parts:
        if FOLLOW_UP.fullmatch(part):
            plan.append({"name": "repeat_match", "argument": ""})
            continue
        choice = route_request(part)
        if choice["name"] == "help":
            if re.search(r"\b(?:open|create)\s+(?:an?\s+)?(?:github\s+)?issue\s*:", part, re.I):
                choice = route_request(re.sub(r"^(?:open|create)", "draft", part, flags=re.I))
            elif re.fullmatch(r"how many (?:sample )?issues are (?:open|closed)\??", part, re.I):
                choice = {"name": "issue_summary", "argument": "status"}
        plan.append(choice)
    return plan


class Assistant:
    def __init__(self, search_code, store: Store, checkpointer, *,
                 writer=None, repository="", classifier=None, reporter=None, telemetry=None, cleanup=None):
        self.store = store
        self.writer = writer
        self.repository = repository
        self.telemetry = telemetry
        self.cleanup = cleanup
        self.lock = Lock()

        @tool
        def code_search(query: str) -> list[dict]:
            """Find relevant indexed code symbols with file and line references."""
            return search_code(query)

        @tool
        def report_issues(group: str) -> list[tuple[str, int]]:
            """Count seeded issues grouped by status or label."""
            return store.summary(group)

        def route(state: State) -> dict:
            return {"plan": plan_request(state["request"], classifier), "cursor": 0,
                    "output": [], "tools": [], "pending": {}}

        def next_node(state: State) -> str:
            if state["cursor"] == len(state["plan"]):
                return "respond"
            return state["plan"][state["cursor"]]["name"]

        def advance(state: State, result: dict) -> dict:
            name = state["plan"][state["cursor"]]["name"]
            return {"cursor": state["cursor"] + 1, "output": [*state["output"], result],
                    "tools": [*state["tools"], name]}

        def lookup(state: State) -> dict:
            query = state["plan"][state["cursor"]]["argument"]
            matches = code_search.invoke({"query": query})
            changes = advance(state, {"matches": matches})
            if matches:
                changes["last_match"] = matches[0]
            return changes

        def repeat(state: State) -> dict:
            prior = state.get("last_match")
            return advance(state, {"matches": [prior]} if prior else
                           {"message": "Search for a function in this thread first."})

        def summarize(state: State) -> dict:
            group = state["plan"][state["cursor"]]["argument"]
            rows = report_issues.invoke({"group": group})
            return advance(state, {"group": group, "counts": dict(rows), "source": "sample issues"})

        def dynamic_query(state: State) -> dict:
            question = state["plan"][state["cursor"]]["argument"]
            return advance(state, reporter.invoke({"question": question}))

        def blocked(state: State) -> dict:
            return advance(state, {"message": "Issue reports are read-only. No changes made."})

        @tool
        def draft_issue(title: str) -> dict:
            """Prepare an issue preview for review without writing to GitHub."""
            return {"id": str(uuid4()), "title": " ".join(title.split())[:200], "body": "",
                    "repository": self.repository or "local preview"}

        def prepare(state: State) -> dict:
            title = state["plan"][state["cursor"]]["argument"]
            action = draft_issue.invoke({"title": title})
            if self.writer is None:
                return advance(state, {"draft": action, "status": "preview"})
            return {"pending": action}

        def after_draft(state: State) -> str:
            return "approval" if state.get("pending") else next_node(state)

        def approve(state: State) -> dict:
            action = state["pending"]
            decision = interrupt(action)
            if decision.get("id") != action["id"] or decision.get("approved") is not True:
                result = {"status": "denied"}
            else:
                if not self.writer or action["repository"] != (self.repository or "local preview"):
                    result = {"status": "cancelled", "message": "Destination changed. Draft again."}
                else:
                    result = self.publish(action)
            return {**advance(state, {"draft": action, **result}), "pending": {}}

        def help_message(state: State) -> dict:
            return advance(state, {"message": "Try: find function normalize_label, "
                           "count issues by status, or draft an issue: Improve the docs."})

        def timed(name, handler):
            @wraps(handler)
            def run(state):
                span = {"node": name}
                start = perf_counter()
                try:
                    result = handler(state)
                    if name == "route":
                        span["selection"] = [step["name"] for step in result["plan"]]
                        span["origin"] = result["plan"][0].get("origin", "local rules")
                    if name == "approval":
                        span["decision"] = result["output"][-1]["status"]
                    return result
                finally:
                    span["elapsed_ms"] = round((perf_counter() - start) * 1000, 2)
                    self.spans.append(span)
            return run

        def respond(state: State):
            parts = []
            for item in state["output"]:
                if "matches" in item:
                    parts.append(f"{len(item['matches'])} code matches")
                elif "counts" in item:
                    parts.append(f"{sum(item['counts'].values())} sample issues")
                elif "rows" in item:
                    parts.append(f"{len(item['rows'])} report rows")
                elif "status" in item:
                    parts.append("Issue " + item["status"])
            return {"summary": " · ".join(parts)}

        builder = StateGraph(State)
        builder.add_node("respond", timed("respond", respond))
        builder.add_edge("respond", END)
        builder.add_node("route", timed("route", route))
        builder.add_edge(START, "route")
        for name, handler in {"search_code": lookup, "repeat_match": repeat,
                              "issue_summary": summarize, "help": help_message,
                              "query_issues": dynamic_query, "blocked": blocked, "approval": approve}.items():
            builder.add_node(name, timed(name, handler))
            builder.add_conditional_edges(name, next_node)
        builder.add_node("preview_draft", timed("preview_draft", prepare))
        builder.add_conditional_edges("preview_draft", after_draft)
        builder.add_conditional_edges("route", next_node)
        self.graph = builder.compile(checkpointer=checkpointer)

    def publish(self, action: dict) -> dict:
        claimed, existing = self.store.claim(action["id"])
        if not claimed:
            return existing
        try:
            result = self.writer(action)
        except Exception:
            # Sending twice after a timeout could create two issues.
            return self.store.record(action["id"], "uncertain", {
                "message": "Check GitHub for this action ID before attempting another write."})
        return self.store.record(action["id"], "simulated" if result.get("simulated") else
                                 "published", result)

    def close(self):
        if self.cleanup:
            self.cleanup()

    def inspect(self, thread: str) -> dict:
        config = {"configurable": {"thread_id": thread}}
        with self.lock:
            snapshot = self.graph.get_state(config)
        return {"thread_id": thread, "tools": snapshot.values.get("tools", []),
                "results": snapshot.values.get("output", []),
                "pending": snapshot.interrupts[0].value if snapshot.interrupts else None}

    def invoke(self, thread: str, request: str = "", decision: dict | None = None) -> dict:
        config = {"configurable": {"thread_id": thread}}
        started = perf_counter()
        with self.lock, tracing_context(enabled=False):
            pending = self.graph.get_state(config).interrupts
            if pending and (decision is None or decision.get("id") != pending[0].value["id"]):
                raise ValueError("Resolve the pending draft for this thread first.")
            if decision is not None and not pending:
                raise ValueError("This thread has no pending draft.")
            data = Command(resume=decision) if decision is not None else {"request": request}
            self.spans = []
            result = self.graph.invoke(data, config)
            spans = self.spans
        interrupts = result.get("__interrupt__", ())
        response = {"summary": "" if interrupts else result.get("summary", ""), "thread_id": thread, "tools": result.get("tools", []),
                    "results": result.get("output", []),
                    "pending": interrupts[0].value if interrupts else None}
        metrics = {"nodes": spans, "event": "assistant_request", "tools": response["tools"],
                   "outcome": "paused" if interrupts else (response["results"][-1].get("status", "completed") if response["results"] else "completed"),
                   "pending_approval": bool(response["pending"]),
                   "elapsed_ms": round((perf_counter() - started) * 1000)}
        logger.info("%s", json.dumps(metrics))
        if self.telemetry:
            self.telemetry(metrics)
        return response
