"""Extract named source ranges without executing repository code."""

from importlib import import_module
from pathlib import Path
import os

from tree_sitter import Language, Parser

from .search import SKIP_DIRS, Symbol

GRAMMARS = {
    ".py": ("python", "language"), ".js": ("javascript", "language"),
    ".jsx": ("javascript", "language"), ".ts": ("typescript", "language_typescript"),
    ".tsx": ("typescript", "language_tsx"), ".go": ("go", "language"),
}
DEFINITIONS = {"function_definition", "class_definition", "class_declaration",
               "function_declaration", "method_definition", "method_declaration",
               "generator_function_declaration", "interface_declaration", "type_spec"}


def parse_repository(root: Path):
    parsers = {}
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                         and not (Path(folder) / d).is_symlink()
                         and not (Path(folder) / d).is_junction())
        for filename in sorted(files):
            path = Path(folder) / filename
            grammar = GRAMMARS.get(path.suffix.lower())
            if not grammar or filename.startswith(".") or path.is_symlink():
                continue
            try:
                if path.stat().st_size > 1_000_000 or not path.resolve().is_relative_to(root):
                    continue
                data = path.read_bytes()
            except OSError:
                continue
            if grammar not in parsers:
                module, function = grammar
                language = getattr(import_module("tree_sitter_" + module), function)()
                parsers[grammar] = Parser(Language(language))
            stack = [parsers[grammar].parse(data).root_node]
            while stack:
                node = stack.pop()
                stack.extend(reversed(node.named_children))
                if node.type == "variable_declarator":
                    value = node.child_by_field_name("value")
                    if not value or value.type not in {"arrow_function", "function_expression"}:
                        continue
                elif node.type not in DEFINITIONS:
                    continue
                name = node.child_by_field_name("name")
                if name and not node.has_error:
                    yield Symbol(path.relative_to(root).as_posix(), node.start_point.row + 1,
                                 name.text.decode(errors="replace"), "",
                                 node.text.decode(errors="replace"))
