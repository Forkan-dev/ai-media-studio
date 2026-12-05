"""`uv run dev`: the BFF (the API the UI calls) on :8000, restarting when the code changes."""
from pathlib import Path

import uvicorn

PORT = 8000


def main() -> None:
    uvicorn.run("app.main:app", port=PORT, reload=True, reload_dirs=[str(Path(__file__).parent)])
