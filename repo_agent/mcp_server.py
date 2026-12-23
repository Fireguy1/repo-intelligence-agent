"""Expose code search as a read-only MCP tool over stdio."""

import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .index import CodeIndex


def main() -> None:
    fixture = Path(__file__).resolve().parents[1] / "examples"
    root = Path(os.getenv("REPO_AGENT_CODE_ROOT", str(fixture)))
    if not root.is_dir():
        raise ValueError("The configured repository folder does not exist.")
    storage = Path(os.getenv("REPO_AGENT_DATA_DIR", ".repo-agent"))
    if cache := os.getenv("REPO_AGENT_SMOKE_MODEL_CACHE"):
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
        ONNXMiniLM_L6_V2.DOWNLOAD_PATH = Path(cache)
    index = CodeIndex(root, storage / "mcp-chroma")
    server = FastMCP("Repo Intelligence Agent")

    @server.tool()
    def search_code(query: str, limit: int = 5) -> list[dict]:
        """Find relevant code symbols and return file and line references."""
        query = query.strip()
        if not 1 <= len(query) <= 500 or not 1 <= limit <= 10:
            raise ValueError("Use a 1–500 character query and a result limit from 1 to 10.")
        return index.search(query, limit)

    try:
        server.run(transport="stdio")
    finally:
        index.close()


if __name__ == "__main__":
    main()
