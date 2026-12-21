# Repo Intelligence Agent

A local command-line tool for exploring Python repositories and preparing GitHub issue drafts.

| Command | Behavior |
| --- | --- |
| `search` | Finds Python classes and functions by name, documentation, or implementation and returns file and line references. |
| `issues` | Counts bundled sample issues by status or label using SQLite. |
| `draft` | Prints an issue title and description as Markdown for review. |

## Run locally

Requires Python 3.11 or later. The tool uses the standard library and runs offline without API keys.

```sh
python -m repo_agent search "normalize label" --root examples
python -m repo_agent issues --by status
python -m repo_agent draft "Improve the docs" --body "Add a local search example."
python -m unittest discover -s tests -v
```

## How it works

Search indexes Python definitions with the syntax tree parser and ranks them by keyword overlap, giving more weight to matches in symbol names and docstrings. It reads files without importing them.

The issue reports use in-memory SQLite with synthetic data and a fixed set of read-only queries. Drafts are printed locally for review. The current CLI has no GitHub write integration.
