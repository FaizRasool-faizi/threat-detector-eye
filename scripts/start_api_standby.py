"""Start the API without camera capture or CV pipeline background workers."""

import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.api.main import create_app


if __name__ == "__main__":
    uvicorn.run(
        create_app(start_background_services=False),
        host="127.0.0.1",
        port=8001,
    )
