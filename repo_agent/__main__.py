"""Run the repository search CLI."""

import argparse
from pathlib import Path

from .search import find_symbols, search


def main() -> None:
    parser = argparse.ArgumentParser(description="Find symbols in a Python repository.")
    commands = parser.add_subparsers(dest="command", required=True)
    lookup = commands.add_parser("search", help="Search Python functions and classes.")
    lookup.add_argument("query")
    lookup.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()

    if not args.root.is_dir():
        parser.error(f"not a directory: {args.root}")

    results = search(find_symbols(args.root), args.query)
    for symbol in results:
        print(f"{symbol.path}:{symbol.line}  {symbol.name}")
    if not results:
        print("No matching Python symbols.")


if __name__ == "__main__":
    main()
