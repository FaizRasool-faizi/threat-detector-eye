"""Event Display & Security Intelligence Translation Utilities.

Translates raw technical events, telemetry, and machine identifiers into
intuitive, human-readable, non-technical security representations.
"""

from typing import Any, Dict, Optional, Tuple


# Centralized Event Translation Matrix
EVENT_TRANSLATION_MAP: Dict[str, Dict[str, Any]] = {
    "OBJECT_ENTERED_ZONE": {
        "title": "Person Entered Zone",
        "icon": "🚪",
        "default_severity": "MEDIUM",
        "description": "A person crossed into a monitored perimeter boundary.",
        "badge_class": "badge-medium",
    },
    "OBJECT_LEFT_ZONE": {
        "title": "Person Left Zone",
        "icon": "🚶",
        "default_severity": "LOW",
        "description": "A person exited a monitored perimeter boundary.",
        "badge_class": "badge-low",
    },
    "OBJECT_PRESENT_TOO_LONG": {
        "title": "Loitering / Prolonged Stay",
        "icon": "⏱️",
        "default_severity": "HIGH",
        "description": "A person remained stationary inside the zone past the dwell limit.",
        "badge_class": "badge-high",
    },
    "OBJECT_COUNT_THRESHOLD": {
        "title": "Crowd Limit Reached",
        "icon": "👥",
        "default_severity": "HIGH",
        "description": "Zone occupancy reached or exceeded the authorized crowd limit.",
        "badge_class": "badge-high",
    },
}

# Standardized SecOps Severity Colors (Hex & RGB)
SEVERITY_COLORS: Dict[str, str] = {
    "HIGH": "#ef4444",      # Crimson Red
    "MEDIUM": "#f59e0b",    # Amber / Orange
    "LOW": "#38bdf8",       # Sky Blue
    "SAFE": "#22c55e",      # Emerald Green
    "MUTED": "#94a3b8",     # Slate Gray
}


def mask_rtsp_url(url: str) -> str:
    """Safely redact credentials from an RTSP or HTTP URL."""
    if not url:
        return "Not Configured"
    if "@" in url and "://" in url:
        prefix, rest = url.split("://", 1)
        _, host_path = rest.split("@", 1)
        return f"{prefix}://***:***@{host_path}"
    return url


def get_event_display_info(event_type: str) -> Dict[str, Any]:
    """Retrieve human-readable display metadata for an event type."""
    return EVENT_TRANSLATION_MAP.get(
        event_type,
        {
            "title": event_type.replace("_", " ").title(),
            "icon": "⚠️",
            "default_severity": "MEDIUM",
            "description": "Security perimeter event detected.",
            "badge_class": "badge-medium",
        },
    )


def format_human_event_title(event_type: str) -> str:
    """Format a clean, user-friendly event title with icon."""
    info = get_event_display_info(event_type)
    return f"{info['icon']} {info['title']}"


def format_human_severity(severity: str) -> str:
    """Format severity with clean visual icon and text."""
    sev = severity.upper()
    if sev == "HIGH":
        return "🔴 HIGH PRIORITY"
    elif sev == "MEDIUM":
        return "🟠 MEDIUM PRIORITY"
    elif sev == "LOW":
        return "🔵 INFORMATIONAL"
    return f"⚪ {sev}"


def get_severity_color(severity: str) -> str:
    """Get the HEX color code for a severity level."""
    return SEVERITY_COLORS.get(severity.upper(), SEVERITY_COLORS["MUTED"])


def format_time_ago(seconds: float) -> str:
    """Convert an elapsed time into a human-friendly string."""
    if seconds < 5:
        return "just now"
    elif seconds < 60:
        return f"{int(seconds)}s ago"
    elif seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    else:
        return f"{int(seconds // 3600)}h ago"
