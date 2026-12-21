"""Read Python symbols and rank them with a small lexical search baseline."""

import ast
import os
import re
import tokenize
from dataclasses import dataclass
from pathlib import Path


SKIP_DIRS = {"__pycache__", "node_modules", "venv", "build", "dist"}
SYMBOL_TYPES = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Symbol:
    path: str
    line: int
    name: str
    docstring: str
    source: str


def find_symbols(root: Path) -> list[Symbol]:
    """Read Python files in the repository without importing or executing them."""
    root = root.resolve()
    symbols = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(
            name for name in dirs
            if not name.startswith(".") and name not in SKIP_DIRS
            and not (Path(folder) / name).is_symlink()
        )
        for name in sorted(files):
            path = Path(folder) / name
            if path.suffix != ".py" or name.startswith(".") or path.is_symlink():
                continue
            try:
                if path.stat().st_size > 1_000_000:
                    continue
                with tokenize.open(path) as handle:
                    source = handle.read()
                tree = ast.parse(source, filename=str(path))
            except (OSError, SyntaxError, UnicodeError):
                continue
            relative = path.relative_to(root).as_posix()
            lines = source.splitlines()
            for node in ast.walk(tree):
                if isinstance(node, SYMBOL_TYPES):
                    symbols.append(Symbol(relative, node.lineno, node.name,
                                          ast.get_docstring(node) or "",
                                          "\n".join(lines[node.lineno - 1:node.end_lineno])))
    return symbols


def tokens(text: str) -> set[str]:
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def search(symbols: list[Symbol], query: str, limit: int = 5) -> list[Symbol]:
    terms = tokens(query)
    ranked = []
    for symbol in symbols:
        score = 4 * len(terms & tokens(symbol.name))
        score += 2 * len(terms & tokens(symbol.docstring))
        score += len(terms & tokens(symbol.source))
        if score:
            ranked.append((score, symbol))
    ranked.sort(key=lambda hit: (-hit[0], hit[1].path, hit[1].line))
    return [symbol for _, symbol in ranked[:limit]]
