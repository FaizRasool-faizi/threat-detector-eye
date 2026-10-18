"""Configuration loader and hardening validator utility for YAML configuration files."""

from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import yaml


def get_project_root() -> Path:
    """Return the absolute path to the project root directory."""
    return Path(__file__).resolve().parent.parent.parent


def load_yaml(file_path: Union[str, Path]) -> Dict[str, Any]:
    """Safely load a YAML configuration file.

    Args:
        file_path: Path to the YAML file (relative to project root or absolute).

    Returns:
        Parsed configuration dictionary.

    Raises:
        FileNotFoundError: If the config file does not exist.
        ValueError: If the YAML content is invalid.
    """
    path = Path(file_path)
    if not path.is_absolute():
        path = get_project_root() / path

    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected dictionary in {path}, got {type(data).__name__}")

    return data


def validate_settings(settings: Dict[str, Any]) -> List[str]:
    """Validate settings configuration dictionary for errors and bounds violations.

    Returns:
        List of validation error messages (empty if valid).
    """
    issues: List[str] = []

    # Detection validation
    det = settings.get("detection", {})
    conf = det.get("confidence_threshold")
    if conf is not None:
        if not isinstance(conf, (int, float)) or not (0.0 < float(conf) <= 1.0):
            issues.append(f"detection.confidence_threshold must be between 0.0 and 1.0, got {conf}")

    iou = det.get("iou_threshold")
    if iou is not None:
        if not isinstance(iou, (int, float)) or not (0.0 < float(iou) <= 1.0):
            issues.append(f"detection.iou_threshold must be between 0.0 and 1.0, got {iou}")

    imgsz = det.get("imgsz")
    if imgsz is not None:
        if not isinstance(imgsz, int) or imgsz <= 0:
            issues.append(f"detection.imgsz must be a positive integer, got {imgsz}")

    class_thresh = det.get("class_thresholds")
    if class_thresh is not None and isinstance(class_thresh, dict):
        for cid, thresh in class_thresh.items():
            if not isinstance(thresh, (int, float)) or not (0.0 < float(thresh) <= 1.0):
                issues.append(f"detection.class_thresholds[{cid}] must be between 0.0 and 1.0, got {thresh}")

    # Tracking validation
    trk = settings.get("tracking", {})
    trk_thresh = trk.get("track_activation_threshold")
    if trk_thresh is not None:
        if not isinstance(trk_thresh, (int, float)) or not (0.0 < float(trk_thresh) <= 1.0):
            issues.append(f"tracking.track_activation_threshold must be in (0, 1], got {trk_thresh}")

    lost_buf = trk.get("lost_track_buffer")
    if lost_buf is not None and (not isinstance(lost_buf, int) or lost_buf < 1):
        issues.append(f"tracking.lost_track_buffer must be positive int, got {lost_buf}")

    # Logging validation
    log_cfg = settings.get("logging", {})
    flush_int = log_cfg.get("flush_interval")
    if flush_int is not None and (not isinstance(flush_int, int) or flush_int < 1):
        issues.append(f"logging.flush_interval must be >= 1, got {flush_int}")

    max_mb = log_cfg.get("max_log_size_mb")
    if max_mb is not None and (not isinstance(max_mb, (int, float)) or max_mb <= 0):
        issues.append(f"logging.max_log_size_mb must be > 0, got {max_mb}")

    # Dashboard validation
    dash = settings.get("dashboard", {})
    src_type = dash.get("default_source_type")
    if src_type is not None and src_type not in ("recorded", "webcam", "rtsp", "file"):
        issues.append(f"dashboard.default_source_type must be 'recorded', 'webcam', or 'rtsp', got '{src_type}'")

    # Mobile Camera validation
    mob_cfg = settings.get("mobile_camera", {})
    if mob_cfg:
        mob_type = mob_cfg.get("source_type")
        if mob_type is not None and mob_type not in ("rtsp", "http", "mjpeg", "network"):
            issues.append(f"mobile_camera.source_type must be 'rtsp', 'http', or 'mjpeg', got '{mob_type}'")

        reconn = mob_cfg.get("reconnect", {})
        max_att = reconn.get("max_attempts")
        if max_att is not None and (not isinstance(max_att, int) or max_att < 0):
            issues.append(f"mobile_camera.reconnect.max_attempts must be non-negative int, got {max_att}")

        delay_sec = reconn.get("delay_seconds")
        if delay_sec is not None and (not isinstance(delay_sec, (int, float)) or delay_sec < 0):
            issues.append(f"mobile_camera.reconnect.delay_seconds must be non-negative float, got {delay_sec}")

    return issues


def validate_zones_config(zones_config: Dict[str, Any]) -> List[str]:
    """Validate perimeter zones configuration.

    Returns:
        List of validation error messages (empty if valid).
    """
    issues: List[str] = []
    zones = zones_config.get("zones")
    if not isinstance(zones, list) or len(zones) == 0:
        issues.append("zones.yaml must contain a non-empty 'zones' list")
        return issues

    for idx, z in enumerate(zones):
        zid = z.get("id")
        if not zid or not isinstance(zid, str):
            issues.append(f"Zone at index {idx} is missing a valid string 'id'")

        mode = z.get("coordinate_mode", "normalized")
        if mode not in ("normalized", "absolute"):
            issues.append(f"Zone '{zid}' has invalid coordinate_mode '{mode}' (must be 'normalized' or 'absolute')")

        poly = z.get("polygon")
        if not isinstance(poly, (list, tuple)) or len(poly) < 3:
            issues.append(f"Zone '{zid}' polygon must have at least 3 vertices, got {len(poly) if poly else 0}")
        else:
            if mode == "normalized":
                for v_idx, pt in enumerate(poly):
                    if not (isinstance(pt, (list, tuple)) and len(pt) == 2):
                        issues.append(f"Zone '{zid}' vertex {v_idx} must be a 2-element coordinate pair")
                    elif not (0.0 <= pt[0] <= 1.0 and 0.0 <= pt[1] <= 1.0):
                        issues.append(f"Zone '{zid}' normalized vertex {v_idx} {pt} out of bounds [0, 1]")

    return issues


def validate_events_config(events_config: Dict[str, Any]) -> List[str]:
    """Validate event engine and alert configuration.

    Returns:
        List of validation error messages (empty if valid).
    """
    issues: List[str] = []

    # Alerts validation
    alerts_cfg = events_config.get("alerts", {})
    snap_cfg = alerts_cfg.get("snapshots", {})
    quality = snap_cfg.get("jpeg_quality")
    if quality is not None and (not isinstance(quality, int) or not (1 <= quality <= 100)):
        issues.append(f"alerts.snapshots.jpeg_quality must be an integer between 1 and 100, got {quality}")

    max_files = snap_cfg.get("max_files")
    if max_files is not None and (not isinstance(max_files, int) or max_files < 1):
        issues.append(f"alerts.snapshots.max_files must be a positive integer, got {max_files}")

    # Events validation
    ev_rules = events_config.get("events", {})
    valid_severities = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
    for ev_name, rule in ev_rules.items():
        sev = rule.get("severity")
        if sev is not None and str(sev).upper() not in valid_severities:
            issues.append(f"Event rule '{ev_name}' has invalid severity '{sev}' (must be LOW, MEDIUM, HIGH, or CRITICAL)")

        cd = rule.get("cooldown_seconds")
        if cd is not None and (not isinstance(cd, (int, float)) or cd < 0):
            issues.append(f"Event rule '{ev_name}' cooldown_seconds must be non-negative, got {cd}")

    # Specific event rule checks
    dwell_rule = ev_rules.get("OBJECT_PRESENT_TOO_LONG", {})
    dwell_thresh = dwell_rule.get("dwell_threshold_seconds")
    if dwell_thresh is not None and (not isinstance(dwell_thresh, (int, float)) or dwell_thresh <= 0):
        issues.append(f"OBJECT_PRESENT_TOO_LONG.dwell_threshold_seconds must be > 0, got {dwell_thresh}")

    crowd_rule = ev_rules.get("OBJECT_COUNT_THRESHOLD", {})
    count_limit = crowd_rule.get("zone_count_limit")
    if count_limit is not None and (not isinstance(count_limit, int) or count_limit < 1):
        issues.append(f"OBJECT_COUNT_THRESHOLD.zone_count_limit must be >= 1, got {count_limit}")

    return issues


def validate_all_configs(strict: bool = False) -> Dict[str, List[str]]:
    """Validate all three project configurations and optionally raise on errors.

    Args:
        strict: If True, raises ValueError if any validation issues are discovered.

    Returns:
        Dictionary mapping config name to list of issues.
    """
    settings = load_settings()
    zones = load_zones_config()
    events = load_events_config()

    report = {
        "settings": validate_settings(settings),
        "zones": validate_zones_config(zones),
        "events": validate_events_config(events),
    }

    all_issues = []
    for cfg_name, issues in report.items():
        for iss in issues:
            all_issues.append(f"[{cfg_name}] {iss}")

    if strict and all_issues:
        raise ValueError("Configuration validation failed:\n" + "\n".join(all_issues))

    return report


def load_settings(config_path: Union[str, Path] = "configs/settings.yaml") -> Dict[str, Any]:
    """Load application and hardware settings."""
    return load_yaml(config_path)


def load_zones_config(config_path: Union[str, Path] = "configs/zones.yaml") -> Dict[str, Any]:
    """Load zone geometry and status definitions."""
    return load_yaml(config_path)


def load_events_config(config_path: Union[str, Path] = "configs/events.yaml") -> Dict[str, Any]:
    """Load event triggers, cooldowns, and threshold rules."""
    return load_yaml(config_path)
