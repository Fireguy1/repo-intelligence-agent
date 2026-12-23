"""Persistent Chroma index over the configured repository's code symbols."""

from hashlib import sha256
from pathlib import Path
from threading import Lock

from .parsing import parse_repository


class CodeIndex:
    def __init__(self, root: Path, directory: Path, embedding_function=None):
        self.root = root.resolve()
        self.directory = directory
        self.embedding_function = embedding_function
        self.client = None
        self.collection = None
        self.lock = Lock()

    def _refresh(self):
        import chromadb

        if self.collection is None:
            self.client = chromadb.PersistentClient(path=str(self.directory))
            name = "symbols-v2-" + sha256(str(self.root).encode()).hexdigest()[:20]
            options = {}
            if self.embedding_function is not None:
                options["embedding_function"] = self.embedding_function
            self.collection = self.client.get_or_create_collection(name=name, **options)

        collection = self.collection
        existing = set(collection.get(include=[])["ids"])
        symbols = {}
        for symbol in parse_repository(self.root):
            document = f"{symbol.name}\n{symbol.docstring}\n{symbol.source}"[:8000]
            identity = f"{symbol.path}:{symbol.line}:{document}"
            symbols[sha256(identity.encode()).hexdigest()] = (symbol, document)
        additions = [key for key in symbols if key not in existing]
        for start in range(0, len(additions), 64):
            batch = additions[start:start + 64]
            collection.upsert(
                ids=batch,
                documents=[symbols[key][1] for key in batch],
                metadatas=[
                    dict(path=s.path, line=s.line, name=s.name,
                         end_line=s.line + s.source.count("\n"))
                    for key in batch for s in [symbols[key][0]]
                ],
            )
        stale = sorted(existing - set(symbols))
        if stale:
            collection.delete(ids=stale)
        return collection, len(symbols)

    def search(self, query: str, limit: int = 5) -> list[dict]:
        with self.lock:
            collection, count = self._refresh()
            if not count:
                return []
            result = collection.query(query_texts=[query], n_results=min(limit, count),
                                      include=["metadatas", "distances", "documents"])
            return [
                {**metadata, "distance": distance, "excerpt": document.split("\n", 2)[-1][:900]}
                for metadata, distance, document in zip(
                    result["metadatas"][0], result["distances"][0], result["documents"][0])
            ]

    def close(self) -> None:
        with self.lock:
            if self.client is not None:
                self.client.close()
                self.client = None
                self.collection = None
