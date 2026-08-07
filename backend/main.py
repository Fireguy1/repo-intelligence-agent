# backend/main.py

from fastapi import FastAPI
from backend.config import settings

app = FastAPI(title="Repo Intelligence Agent")


@app.get("/health")
async def health():
    return {"status": "ok"}


# ── Run the server (for local development) ──
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        port=8000,
        reload=True,  # Auto-reload on code changes during development
    )