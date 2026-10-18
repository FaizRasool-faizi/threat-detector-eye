export type ThreatLevel = "P0" | "P1" | "P2" | "P3" | "P4";

export interface Camera {
  id: string;
  name: string;
  location: string;
  /** Browser MJPEG proxy URL used by CameraCard <img> */
  stream_url?: string;
  /** Raw backend source (RTSP/HTTP/file/webcam index) for config forms */
  source_url?: string;
  sub_stream_url?: string;
  source_type: string;
  status: "ONLINE" | "OFFLINE" | "DEGRADED" | "TAMPER_DETECTED" | "STANDBY";
  fps_target: number;
  is_enabled: boolean;
  demo_mode?: boolean;
  tamper_status?: {
    is_tampered: boolean;
    tamper_types: string[];
    confidence: number;
  };
  configuration?: {
    gps_latitude?: number;
    gps_longitude?: number;
    azimuth_deg?: number;
    fov_deg?: number;
    range_meters?: number;
    ip_address?: string;
    brand?: string;
    channel_number?: number;
    [key: string]: any;
  };
}

export interface EntityCounts {
  persons: number;
  vehicles: number;
  weapons: number;
  breaches: number;
}

export interface DetectionDto {
  class_name: string;
  category?: string;
  confidence: number;
  box: [number, number, number, number];
  vehicle_color?: string;
}

export interface LicensePlateDto {
  plate_number: string;
  confidence: number;
  box: [number, number, number, number];
  region?: string | null;
}

export interface TrackDto {
  track_id: number;
  class_name: string;
  confidence: number;
  box: [number, number, number, number]; // [x1, y1, x2, y2]
  normalized_box?: [number, number, number, number];
  velocity?: [number, number];
  speed_px_per_sec?: number;
  trail?: [number, number][];
  zones?: string[];
  threat_level?: ThreatLevel | null;
  is_breach?: boolean;
  vehicle_color?: string | null;
  license_plate?: string | null;
  license_plate_confidence?: number | null;
}

export interface ZoneDto {
  id: string;
  name: string;
  tier: string;
  polygon: [number, number][];
  coordinate_mode: string;
  color?: number[];
  active?: boolean;
}

export interface TripwireDto {
  id: string;
  name: string;
  start: [number, number];
  end: [number, number];
  coordinate_mode: string;
  direction: string;
  severity: string;
  active?: boolean;
}

export interface CameraTelemetry {
  fps: number;
  latency_ms: number;
  inference_ms?: number;
  frame_width?: number;
  frame_height?: number;
  active_tracks: number;
  highest_threat: ThreatLevel | null;
  breach_active: boolean;
  red_zone_occupied?: boolean;
  red_zone_person_occupied?: boolean;
  red_zone_vehicle_occupied?: boolean;
  red_zone_weapon_occupied?: boolean;
  is_running?: boolean;
  worker_status?: string | null;
  frames_dropped?: number;
  last_error?: string | null;
  counts?: EntityCounts;
  tracks?: TrackDto[];
  detections?: DetectionDto[];
  license_plates?: LicensePlateDto[];
  model_capabilities?: {
    license_plate: string;
    firearm: string;
    knife: string;
    vehicle_color: string;
  };
  zones?: ZoneDto[];
  tripwires?: TripwireDto[];
  events_count?: number;
  detected_weapon?: {
    type: "KNIFE" | "FIREARM" | "CONCEALED";
    confidence: number;
    target_id: string;
  };
  detected_vehicle?: {
    type: "CAR" | "TRUCK" | "MOTORCYCLE";
    speed_kmh: number;
    target_id: string;
  };
  breach_details?: {
    type: "LINE_CROSS" | "ZONE_INTRUSION" | "DWELL_VIOLATION" | "TAMPER" | "WEAPON_DETECTED" | "VEHICLE_BREACH";
    severity: ThreatLevel;
    timestamp: string;
    zone_or_line: string;
    track_id?: number;
    description: string;
  };
}

export interface OverlayToggles {
  bboxes: boolean;
  vectors: boolean;
  zones: boolean;
  tripwires: boolean;
  labels: boolean;
  hud: boolean;
}

export type GridViewMode = "1-up" | "2x2" | "3x3" | "focus-side";

export interface SystemStatus {
  soc_state: "DEFCON_NORMAL" | "GUARD_DISPATCHED" | "PATROL_DISPATCHED" | "CRITICAL_ALERT";
  threat_level: "LOW" | "GUARDED" | "ELEVATED" | "HIGH" | "SEVERE";
  active_cameras: number;
  total_tracks: number;
  open_incidents: number;
  ws_connected: boolean;
}

export type SpectrumMode = "OPTICAL" | "FLIR_WHITE" | "NVG_GREEN";
