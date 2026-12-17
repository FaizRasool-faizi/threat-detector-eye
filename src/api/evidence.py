"""Serve incident media from the configured evidence root."""

from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse


_MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".avi": "video/x-msvideo",
}


def evidence_candidate(root: Path, location: str) -> Path | None:
    """Resolve a stored absolute path or a path relative to the evidence root."""
    normalized = location.replace("\\", "/")
    if normalized.startswith("/outputs/"):
        normalized = normalized.removeprefix("/outputs/")
    elif normalized.startswith("outputs/"):
        normalized = normalized.removeprefix("outputs/")
    candidate = Path(normalized)
    if not normalized or ".." in candidate.parts:
        return None
    if candidate.anchor and not candidate.is_relative_to(root):
        return None
    if any(":" in part for part in candidate.parts if part != candidate.anchor):
        return None
    try:
        path = (root / candidate).resolve()
        if path.is_relative_to(root) and path.suffix.lower() in _MEDIA_TYPES:
            return path
    except (OSError, RuntimeError, ValueError):
        return None
    return None


def evidence_response(root: Path, *locations: str | None) -> FileResponse:
    for location in locations:
        path = evidence_candidate(root, location) if location else None
        if path and path.is_file():
            return FileResponse(path, media_type=_MEDIA_TYPES[path.suffix.lower()], headers={
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            })
    raise HTTPException(404, "Evidence file not found")
