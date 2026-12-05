"""`uv run dev`: the system API on :8001, restarting when the code changes."""
from pathlib import Path

import uvicorn

PORT = 8001


def main() -> None:
    uvicorn.run("app.main:app", port=PORT, reload=True, reload_dirs=[str(Path(__file__).parent)])
