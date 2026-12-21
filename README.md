# Repo Intelligence Agent

A local command-line tool for finding Python functions and classes by name, documentation, or implementation. Results point to the matching file and line number.

## Run locally

Requires Python 3.11 or later. The tool uses the standard library and runs offline without API keys.

```sh
python -m repo_agent search "normalize label" --root examples
python -m unittest discover -s tests -v
```

Search uses Python's syntax tree to identify symbols and ranks matches by keyword overlap. It reads Python files without importing them. Symbol names and docstrings carry more weight than matches in the function body.
