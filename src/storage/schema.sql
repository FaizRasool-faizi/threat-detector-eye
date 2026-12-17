-- Perimeter Awareness Relational Schema
-- SQLite 3 compatible with WAL mode and foreign key constraints enabled.

-- 1. Cameras Registry
CREATE TABLE IF NOT EXISTS cameras (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    stream_url TEXT NOT NULL,
    sub_stream_url TEXT NOT NULL DEFAULT '',
    source_type TEXT NOT NULL DEFAULT 'rtsp',
    status TEXT NOT NULL DEFAULT 'STANDBY',
    fps_target REAL DEFAULT 25.0,
    is_enabled INTEGER NOT NULL DEFAULT 1,
    configuration_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'utc')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'utc'))
);

CREATE INDEX IF NOT EXISTS idx_cameras_status ON cameras(status);
CREATE INDEX IF NOT EXISTS idx_cameras_enabled ON cameras(is_enabled);

-- 2. Perimeter Zones
CREATE TABLE IF NOT EXISTS zones (
    id TEXT PRIMARY KEY,
    camera_id TEXT,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    coordinate_mode TEXT NOT NULL DEFAULT 'normalized',
    zone_type TEXT NOT NULL DEFAULT 'transit',
    security_level TEXT NOT NULL DEFAULT 'NORMAL',
    max_dwell_seconds REAL DEFAULT 15.0,
    max_occupancy INTEGER DEFAULT 5,
    polygon_json TEXT NOT NULL,
    color_json TEXT DEFAULT '[0, 220, 0]',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'utc')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'utc')),
    FOREIGN KEY (camera_id) REFERENCES cameras(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_zones_camera_id ON zones(camera_id);
CREATE INDEX IF NOT EXISTS idx_zones_type ON zones(zone_type);
CREATE INDEX IF NOT EXISTS idx_zones_active ON zones(active);

-- 3. Virtual Tripwires
CREATE TABLE IF NOT EXISTS tripwires (
    id TEXT PRIMARY KEY,
    camera_id TEXT,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    coordinate_mode TEXT NOT NULL DEFAULT 'normalized',
    line_coordinates_json TEXT NOT NULL,
    directional_vector TEXT NOT NULL DEFAULT 'INBOUND',
    severity TEXT NOT NULL DEFAULT 'HIGH',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'utc')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'utc')),
    FOREIGN KEY (camera_id) REFERENCES cameras(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_tripwires_camera_id ON tripwires(camera_id);
CREATE INDEX IF NOT EXISTS idx_tripwires_active ON tripwires(active);

-- 4. Perimeter Security Incidents
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    camera_id TEXT,
    zone_id TEXT,
    tripwire_id TEXT,
    event_type TEXT NOT NULL,
    threat_level TEXT NOT NULL DEFAULT 'P3',
    threat_score REAL NOT NULL DEFAULT 0.0,
    object_class TEXT NOT NULL DEFAULT 'person',
    track_id INTEGER,
    confidence REAL DEFAULT 1.0,
    status TEXT NOT NULL DEFAULT 'DETECTED',
    snapshot_path TEXT DEFAULT '',
    thumbnail_path TEXT DEFAULT '',
    video_clip_path TEXT DEFAULT '',
    details_json TEXT DEFAULT '{}',
    timestamp REAL NOT NULL,
    incident_key TEXT,
    first_detected_at REAL,
    last_detected_at REAL,
    resolved_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'utc')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'utc'))
);

CREATE INDEX IF NOT EXISTS idx_incidents_camera_id ON incidents(camera_id);
CREATE INDEX IF NOT EXISTS idx_incidents_zone_id ON incidents(zone_id);
CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status);
CREATE INDEX IF NOT EXISTS idx_incidents_threat_level ON incidents(threat_level);
CREATE INDEX IF NOT EXISTS idx_incidents_created_at ON incidents(created_at);
-- 4a. Correlated raw event history for each operational incident
CREATE TABLE IF NOT EXISTS incident_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id TEXT NOT NULL,
    event_key TEXT NOT NULL,
    event_type TEXT NOT NULL,
    object_id TEXT,
    confidence REAL,
    first_seen_at REAL NOT NULL,
    last_seen_at REAL NOT NULL,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    details_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE (incident_id, event_key),
    FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_incident_events_incident_id ON incident_events(incident_id, first_seen_at);

-- 5. Incident Lifecycle Audit Logs
CREATE TABLE IF NOT EXISTS incident_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id TEXT NOT NULL,
    operator_id TEXT NOT NULL DEFAULT 'system',
    previous_status TEXT NOT NULL,
    new_status TEXT NOT NULL,
    notes TEXT DEFAULT '',
    timestamp TEXT NOT NULL DEFAULT (datetime('now', 'utc')),
    FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_audit_incident_id ON incident_audit_logs(incident_id);

-- 6. Camera Health Logs
CREATE TABLE IF NOT EXISTS camera_health_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    camera_id TEXT NOT NULL,
    status TEXT NOT NULL,
    fps REAL DEFAULT 0.0,
    latency_ms REAL DEFAULT 0.0,
    dropped_frames INTEGER DEFAULT 0,
    error_message TEXT DEFAULT NULL,
    timestamp TEXT NOT NULL DEFAULT (datetime('now', 'utc')),
    FOREIGN KEY (camera_id) REFERENCES cameras(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_health_camera_id ON camera_health_logs(camera_id);
CREATE INDEX IF NOT EXISTS idx_health_timestamp ON camera_health_logs(timestamp);

CREATE TABLE IF NOT EXISTS operator_dispatches (
    id TEXT PRIMARY KEY,
    incident_id TEXT REFERENCES incidents(id) ON DELETE SET NULL,
    operator_id TEXT NOT NULL,
    created_at REAL NOT NULL,
    channel TEXT NOT NULL,
    receipt TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    acknowledged_by TEXT,
    acknowledged_at TEXT,
    debrief_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_operator_dispatches_created
    ON operator_dispatches(created_at DESC, id);
