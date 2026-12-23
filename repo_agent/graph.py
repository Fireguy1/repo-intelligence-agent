"""Connect the local repository tools with a deterministic LangGraph router."""

from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langsmith import tracing_context

from .router import Intent, route_request
from .search import find_symbols, search
from .tools import draft_issue, issue_counts


class State(TypedDict, total=False):
    request: str
    intent: Intent
    output: str


def build_graph(root: Path) -> CompiledStateGraph:
    repository = root.resolve()
    if not repository.is_dir():
        raise ValueError(f"not a directory: {root}")

    def choose_tool(state: State) -> dict:
        return {"intent": route_request(state["request"])}

    def lookup(state: State) -> dict:
        results = search(find_symbols(repository), state["intent"]["argument"])
        matches = [f"{item.path}:{item.line}  {item.name}" for item in results]
        return {"output": "\n".join(matches) or "No matching Python symbols."}

    def summarize(state: State) -> dict:
        rows = issue_counts(state["intent"]["argument"])
        return {"output": "\n".join(f"{name}: {count}" for name, count in rows)}

    def preview(state: State) -> dict:
        markdown = draft_issue(state["intent"]["argument"], "")
        return {"output": f"Issue draft preview\n\n{markdown.rstrip()}"}

    def help_text(state: State) -> dict:
        return {"output": (
            "Try 'find function normalize_label', 'count issues by status', "
            "or 'draft an issue: Improve the docs'."
        )}

    tools = {
        "search_code": lookup,
        "issue_summary": summarize,
        "preview_draft": preview,
        "help": help_text,
    }
    graph = StateGraph(State)
    graph.add_node("route", choose_tool)
    graph.add_edge(START, "route")
    for name, handler in tools.items():
        graph.add_node(name, handler)
        graph.add_edge(name, END)
    graph.add_conditional_edges("route", lambda state: state["intent"]["name"],
                                {name: name for name in tools})
    return graph.compile()


def run_request(graph: CompiledStateGraph, request: str) -> State:
    # Keep local requests offline even when LangSmith is enabled in the shell.
    with tracing_context(enabled=False):
        return graph.invoke({"request": request})
