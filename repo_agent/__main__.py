"""Run the local repository and issue tools."""

import argparse
from pathlib import Path

from .search import find_symbols, search
from .tools import REPORTS, draft_issue, issue_counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Search Python code and inspect sample issues.")
    commands = parser.add_subparsers(dest="command", required=True)
    lookup = commands.add_parser("search", help="Search Python functions and classes.")
    lookup.add_argument("query")
    lookup.add_argument("--root", type=Path, default=Path.cwd())
    summary = commands.add_parser("issues", help="Summarize bundled example issues.")
    summary.add_argument("--by", choices=REPORTS, default="status")
    draft = commands.add_parser("draft", help="Preview an issue as local Markdown.")
    draft.add_argument("title")
    draft.add_argument("--body", default="")
    ask = commands.add_parser("ask", help="Route a request through the LangGraph workflow.")
    ask.add_argument("request")
    ask.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()

    if args.command == "issues":
        for name, count in issue_counts(args.by):
            print(f"{name}: {count}")
        return

    if args.command == "draft":
        try:
            print(draft_issue(args.title, args.body), end="")
        except ValueError as exc:
            parser.error(str(exc))
        return

    if not args.root.is_dir():
        parser.error(f"not a directory: {args.root}")
    if args.command == "ask":
        try:
            from .graph import build_graph, run_request
        except ModuleNotFoundError as exc:
            if exc.name != "langgraph":
                raise
            parser.error("install the project requirements to use the ask command")
        result = run_request(build_graph(args.root), args.request)
        print(result["output"])
        return

    results = search(find_symbols(args.root), args.query)
    for symbol in results:
        print(f"{symbol.path}:{symbol.line}  {symbol.name}")
    if not results:
        print("No matching Python symbols.")


if __name__ == "__main__":
    main()
