import { Camera } from "../types";

const defaultHost = typeof window !== "undefined" && window.location.hostname ? window.location.hostname : "127.0.0.1";
export const API_BASE = ((import.meta as any).env?.VITE_API_URL as string) || `http://${defaultHost}:8001/api/v1`;
export const API_ORIGIN = API_BASE.replace(/\/api\/v1\/?$/, "");

export type ApiOutcome<T> =
  | { ok: true; data: T; updatedAt: number }
  | { ok: false; error: string };

async function getApiData<T>(url: string, timeoutMs = 8000): Promise<ApiOutcome<T>> {
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(timeoutMs) });
    if (!response.ok) return { ok: false, error: `Request failed (HTTP ${response.status}).` };
    return { ok: true, data: await response.json() as T, updatedAt: Date.now() };
  } catch (error) {
    const message = error instanceof Error && error.name === "TimeoutError"
      ? "The request timed out."
      : "The service could not be reached.";
    return { ok: false, error: message };
  }
}

export function createDemoCameras(): Camera[] {
  return Array.from({ length: 4 }, (_, index) => ({
    id: `demo-cam-${String(index + 1).padStart(2, "0")}`,
    name: `Demo camera ${index + 1}`,
    location: `Sample sector ${index + 1}`,
    source_type: "demo",
    status: "OFFLINE" as const,
    fps_target: 0,
    is_enabled: false,
    demo_mode: true,
  }));
}

function mapCamera(c: any, cacheBust?: number): Camera {
  if (!c || typeof c.id !== "string" || !c.id || typeof c.name !== "string") {
    throw new Error("Camera registry returned a record without a valid ID or name.");
  }
  const bust = cacheBust ? `?t=${cacheBust}` : "";
  return {
    id: c.id,
    name: c.name,
    location: c.location || "Unassigned",
    stream_url: `${API_BASE}/streams/${c.id}/live.mjpeg${bust}`,
    source_url: c.stream_url || c.source_url || "",
    sub_stream_url: c.sub_stream_url,
    source_type: c.source_type || "unknown",
    // Registry status is configuration metadata; operational state comes from health-summary.
    status: "STANDBY",
    fps_target: typeof c.fps_target === "number" ? c.fps_target : 0,
    is_enabled: c.is_enabled === true,
  };
}

export async function fetchCameras(): Promise<ApiOutcome<Camera[]>> {
  const result = await getApiData<unknown>(`${API_BASE}/cameras?enabled_only=false`);
  if (!result.ok) return result;
  if (!Array.isArray(result.data)) return { ok: false, error: "Camera registry returned an invalid response." };
  try {
    return { ...result, data: result.data.map((camera) => mapCamera(camera)) };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "Camera registry data is invalid." };
  }
}

export interface CameraSavePayload {
  id: string;
  name: string;
  location: string;
  stream_url: string;
  source_type: string;
  fps_target?: number;
  is_enabled?: boolean;
}

export interface ProbeResult {
  camera_id: string;
  source_url: string;
  is_online: boolean;
  width: number;
  height: number;
  native_fps: number;
  latency_ms: number;
  codec: string;
  error_message?: string | null;
}

/** Build rtsp://user:pass@host... when credentials are supplied separately. */
export function buildAuthenticatedUrl(
  rawUrl: string,
  username?: string,
  password?: string
): string {
  const url = rawUrl.trim();
  if (!username || !password) return url;
  try {
    // Already has userinfo
    if (/^rtsp:\/\/[^/@]+@/i.test(url) || /^https?:\/\/[^/@]+@/i.test(url)) {
      return url;
    }
    return url.replace(/^(rtsp|https?):\/\//i, `$1://${encodeURIComponent(username)}:${encodeURIComponent(password)}@`);
  } catch {
    return url;
  }
}

export async function probeStreamUrl(streamUrl: string): Promise<ProbeResult> {
  const res = await fetch(`${API_BASE}/cameras/probe-url?timeout_seconds=5`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ stream_url: streamUrl }),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(detail || `Probe failed (${res.status})`);
  }
  return res.json();
}

export async function saveCamera(payload: CameraSavePayload): Promise<Camera> {
  const existingRes = await fetch(`${API_BASE}/cameras/${encodeURIComponent(payload.id)}`, {
    signal: AbortSignal.timeout(3000),
  });

  let saved: any;
  if (existingRes.ok) {
    const patchRes = await fetch(`${API_BASE}/cameras/${encodeURIComponent(payload.id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: payload.name,
        location: payload.location,
        stream_url: payload.stream_url,
        source_type: payload.source_type,
        fps_target: payload.fps_target ?? 25,
        is_enabled: payload.is_enabled ?? true,
      }),
    });
    if (!patchRes.ok) throw new Error(await patchRes.text());
    saved = await patchRes.json();
  } else {
    const createRes = await fetch(`${API_BASE}/cameras?autostart=true`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id: payload.id,
        name: payload.name,
        location: payload.location,
        stream_url: payload.stream_url,
        source_type: payload.source_type,
        fps_target: payload.fps_target ?? 25,
        is_enabled: payload.is_enabled ?? true,
      }),
    });
    if (!createRes.ok) throw new Error(await createRes.text());
    saved = await createRes.json();
  }

  // Ensure live worker is running after save
  await fetch(`${API_BASE}/cameras/${encodeURIComponent(payload.id)}/start`, {
    method: "POST",
  }).catch(() => undefined);

  return mapCamera(saved, Date.now());
}

export interface CameraHealthEntry {
  id: string;
  name: string;
  location: string;
  status: string;
  is_enabled: boolean;
  is_running: boolean;
  source_type: string;
  fps: number;
  latency_ms: number;
  frames_dropped: number;
  worker_status?: string | null;
  last_error?: string | null;
}

export interface CameraHealthSummary {
  total: number;
  online: number;
  attention_required: string[];
  cameras: CameraHealthEntry[];
  timestamp: number;
}

export async function fetchCameraHealthSummary(): Promise<ApiOutcome<CameraHealthSummary>> {
  const result = await getApiData<CameraHealthSummary>(`${API_BASE}/cameras/health-summary`, 4000);
  if (result.ok && (!result.data || !Array.isArray(result.data.cameras))) {
    return { ok: false, error: "Camera health endpoint returned an invalid response." };
  }
  return result;
}

export async function startCamera(cameraId: string): Promise<boolean> {
  const res = await fetch(`${API_BASE}/cameras/${encodeURIComponent(cameraId)}/start`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(await res.text());
  const data = await res.json();
  return Boolean(data.started);
}

export async function stopCamera(cameraId: string): Promise<boolean> {
  const res = await fetch(`${API_BASE}/cameras/${encodeURIComponent(cameraId)}/stop`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(await res.text());
  const data = await res.json();
  return Boolean(data.stopped);
}

export async function probeCamera(cameraId: string): Promise<ProbeResult> {
  const res = await fetch(
    `${API_BASE}/cameras/${encodeURIComponent(cameraId)}/probe?timeout_seconds=5`,
    { method: "POST" }
  );
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function checkCameraTamper(cameraId: string): Promise<{
  is_tampered: boolean;
  tamper_type?: string;
  confidence?: number;
  details?: string;
}> {
  const res = await fetch(
    `${API_BASE}/cameras/${encodeURIComponent(cameraId)}/tamper-check`,
    { method: "POST" }
  );
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export function createWebSocket(
  onMessage: (data: any) => void,
  onOpen?: () => void,
  onClose?: () => void
): { close: () => void } {
  let ws: WebSocket | null = null;
  let isClosed = false;
  let reconnectTimer: any = null;

  const connect = () => {
    if (isClosed) return;
    try {
      const wsUrl = ((import.meta as any).env?.VITE_WS_URL as string) || (API_BASE.replace(/^http/, "ws") + "/ws/telemetry");
      ws = new WebSocket(wsUrl);
      ws.onopen = () => {
        onOpen?.();
      };
      ws.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          onMessage(payload);
        } catch (e) {
          console.error("WS Parse error", e);
        }
      };
      ws.onclose = () => {
        onClose?.();
        if (!isClosed) {
          clearTimeout(reconnectTimer);
          reconnectTimer = setTimeout(connect, 3000);
        }
      };
      ws.onerror = () => {
        ws?.close();
      };
    } catch {
      onClose?.();
      if (!isClosed) {
        clearTimeout(reconnectTimer);
        reconnectTimer = setTimeout(connect, 3000);
      }
    }
  };

  connect();

  return {
    close: () => {
      isClosed = true;
      clearTimeout(reconnectTimer);
      if (ws) {
        ws.onclose = null;
        ws.onerror = null;
        ws.close();
      }
    },
  };
}

export interface TacticalSummary {
  facility_defense_index: number;
  total_incidents: number;
  active_threats: number;
  critical_p0_count: number;
  top_vulnerable_sectors: any[];
  all_sectors: any[];
  temporal_summary: {
    hourly_counts: number[];
    hourly_p0_p1_counts: number[];
    peak_hours: number[];
    peak_window_label: string;
    peak_hour_count: number;
    nocturnal_breaches: number;
    diurnal_breaches: number;
    nocturnal_ratio_pct: number;
  };
  guard_performance: {
    total_dispatches: number;
    active_dispatches: number;
    mean_dispatch_latency_seconds: number;
    median_dispatch_latency_seconds: number;
    p95_dispatch_latency_seconds: number;
    mean_resolution_seconds: number;
    target_sla_seconds: number;
    sla_compliance_rate_pct: number;
  };
  false_alarm_reduction: {
    total_incidents: number;
    false_alarms_count: number;
    false_alarm_rate_pct: number;
    taxonomy_breakdown: Record<string, number>;
    noisy_cameras: any[];
  };
  target_classification: {
    total_classified: number;
    breakdown: Record<string, number>;
    percentages: Record<string, number>;
  };
  tactical_recommendations: string[];
  generated_at: string;
}

export async function fetchTacticalSummary(): Promise<ApiOutcome<TacticalSummary>> {
  const result = await getApiData<TacticalSummary>(`${API_BASE}/analytics/tactical-summary`);
  if (result.ok && (!result.data || typeof result.data !== "object" ||
    typeof result.data.facility_defense_index !== "number" ||
    typeof result.data.total_incidents !== "number" ||
    typeof result.data.active_threats !== "number")) {
    return { ok: false, error: "Analytics endpoint returned an invalid response." };
  }
  return result;
}

export interface ApiIncident {
  id: string;
  event_type: string;
  timestamp: number;
  camera_id?: string;
  zone_id?: string;
  tripwire_id?: string;
  threat_level: "P0" | "P1" | "P2" | "P3" | "P4";
  threat_score: number;
  object_class: string;
  track_id?: number;
  confidence: number;
  status: "DETECTED" | "VERIFIED" | "GUARD_DISPATCHED" | "RESOLVED" | "FALSE_ALARM";
  snapshot_path?: string;
  thumbnail_path?: string;
  video_clip_path?: string;
  details?: Record<string, any>;
  incident_key?: string;
  first_detected_at?: number;
  last_detected_at?: number;
  resolved_at?: string;
  created_at: string;
  updated_at: string;
}

export async function fetchIncidents(limit = 50): Promise<ApiOutcome<ApiIncident[]>> {
  const result = await getApiData<unknown>(`${API_BASE}/incidents?limit=${Math.min(Math.max(limit, 1), 500)}`);
  if (result.ok && !Array.isArray(result.data)) return { ok: false, error: "Incident endpoint returned an invalid response." };
  return result.ok ? { ...result, data: result.data as ApiIncident[] } : result;
}

export interface ApiIncidentAudit {
  id?: number;
  incident_id: string;
  operator_id: string;
  previous_status: string;
  new_status: string;
  notes: string;
  timestamp: string;
}

export interface ApiIncidentEvent {
  id: number;
  incident_id: string;
  event_key: string;
  event_type: string;
  object_id?: string | null;
  confidence?: number | null;
  first_seen_at: number;
  last_seen_at: number;
  occurrence_count: number;
  details?: Record<string, any>;
}

export async function fetchIncidentAudits(incidentId: string): Promise<ApiOutcome<ApiIncidentAudit[]>> {
  const result = await getApiData<unknown>(`${API_BASE}/incidents/${encodeURIComponent(incidentId)}/audits`);
  if (result.ok && !Array.isArray(result.data)) return { ok: false, error: "Incident audit endpoint returned an invalid response." };
  return result.ok ? { ...result, data: result.data as ApiIncidentAudit[] } : result;
}

export async function fetchIncidentEvents(incidentId: string): Promise<ApiOutcome<ApiIncidentEvent[]>> {
  const result = await getApiData<unknown>(`${API_BASE}/incidents/${encodeURIComponent(incidentId)}/events`);
  if (result.ok && !Array.isArray(result.data)) return { ok: false, error: "Incident events endpoint returned an invalid response." };
  return result.ok ? { ...result, data: result.data as ApiIncidentEvent[] } : result;
}

export async function verifyIncident(incidentId: string, operatorId = "SOC_OP_01"): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/incidents/${encodeURIComponent(incidentId)}/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ operator_id: operatorId, notes: "Verified via Tactical Console" }),
    });
    return res.ok;
  } catch (err) {
    console.error("Failed to verify incident:", err);
    return false;
  }
}

export async function dispatchGuard(
  incidentId: string,
  callsign = "PATROL-01",
  zone = "PERIMETER",
  operatorId = "SOC_OP_01",
  broadcastRadio = true
): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/incidents/${encodeURIComponent(incidentId)}/dispatch`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
          operator_id: operatorId,
          guard_callsign: callsign,
          target_zone: zone,
          estimated_arrival_minutes: 2,
          broadcast_radio: broadcastRadio,
      }),
    });
    return res.ok;
  } catch (err) {
    console.error("Failed to dispatch guard:", err);
    return false;
  }
}

export async function resolveIncident(
  incidentId: string,
  operatorId = "SOC_OP_01",
  notes = "Dismissed by SOC operator"
): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/incidents/${encodeURIComponent(incidentId)}/resolve`, {
      method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          operator_id: operatorId,
          summary: "Incident dismissed by SOC operator",
          actions_taken: ["Reviewed and dismissed in threat triage"],
          perimeter_status: "SECURED",
          notes,
        }),
    });
    return res.ok;
  } catch (err) {
    console.error("Failed to resolve incident:", err);
    return false;
  }
}

export async function markIncidentFalseAlarm(
  incidentId: string,
  operatorId = "SOC_OP_01",
  reason = "OTHER",
  notes = "Reviewed by SOC operator"
): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/incidents/${encodeURIComponent(incidentId)}/false-alarm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ operator_id: operatorId, reason, notes }),
    });
    return res.ok;
  } catch (err) {
    console.error("Failed to mark incident as false alarm:", err);
    return false;
  }
}

export async function dispatchAllIncidents(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/incidents/dispatch-all`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
    return res.ok;
  } catch (err) {
    console.error("Failed to dispatch all incidents:", err);
    return false;
  }
}

export async function resolveAllIncidents(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/incidents/resolve-all`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
    return res.ok;
  } catch (err) {
    console.error("Failed to resolve all incidents:", err);
    return false;
  }
}

export async function fetchGisTracks(): Promise<ApiOutcome<any[]>> {
  const result = await getApiData<unknown>(`${API_BASE}/gis/tracks`);
  if (result.ok && !Array.isArray(result.data)) return { ok: false, error: "GIS tracks endpoint returned an invalid response." };
  return result.ok ? { ...result, data: result.data as any[] } : result;
}

// =========================================================================
// AGENTIC TACTICAL SOC & WIRELESS RADIO COMMS
// =========================================================================

export interface DutyTeam {
  team_id: string;
  callsign: string;
  lead_officer: string;
  radio_channel: string;
  radio_freq: string;
  members_count: number;
  assigned_sectors: string[];
  status: "ON_PATROL" | "STANDBY" | "ENGAGED" | "RESPONDING";
  shift_name: string;
  contact_signal: string;
}

export interface WirelessDispatch {
  dispatch_id: string;
  timestamp: number;
  iso_time: string;
  camera_id: string;
  sector: string;
  threat_level: "P0" | "P1" | "P2";
  threat_class: "WEAPON" | "RESTRICTED_ZONE" | "TRIPWIRE_BREACH" | "VEHICLE" | "OBJECT";
  target_track_id?: number | null;
  recipient_team_id: string;
  recipient_callsign: string;
  recipient_officer: string;
  radio_channel: string;
  radio_transmission_text: string;
  siren_tone: string;
  status: "TRANSMITTED" | "RESOLVED" | "FALSE_ALARM" | "DEBRIEFED";
  acknowledged?: boolean;
  incident_id?: string;
  details?: Record<string, any>;
}

export interface AfterActionReport {
  report_id: string;
  dispatch_id: string;
  incident_id?: string;
  timestamp: number;
  iso_time: string;
  sector: string;
  camera_id: string;
  threat_level: string;
  threat_class: string;
  responding_team: string;
  lead_officer: string;
  radio_channel: string;
  resolution: "TARGET_APPREHENDED" | "FALSE_ALARM_VERIFIED" | "SUSPECT_FLED" | "ESCALATION_REQUIRED";
  guard_notes: string;
  action_taken: string;
  aar_summary: string;
  audit_hash: string;
}

export async function fetchAgentStatus(): Promise<ApiOutcome<any>> {
  return getApiData<any>(`${API_BASE}/agents/status`);
}

export async function fetchDutyRoster(): Promise<ApiOutcome<DutyTeam[]>> {
  const result = await getApiData<unknown>(`${API_BASE}/agents/duty-roster`);
  if (result.ok && !Array.isArray(result.data)) return { ok: false, error: "Duty roster endpoint returned an invalid response." };
  return result.ok ? { ...result, data: result.data as DutyTeam[] } : result;
}

export async function fetchDispatches(limit = 50): Promise<ApiOutcome<WirelessDispatch[]>> {
  const result = await getApiData<unknown>(`${API_BASE}/agents/dispatches?limit=${limit}`);
  if (result.ok && !Array.isArray(result.data)) return { ok: false, error: "Dispatch endpoint returned an invalid response." };
  return result.ok ? { ...result, data: result.data as WirelessDispatch[] } : result;
}

export async function triggerManualDispatch(payload: {
  camera_id: string;
  threat_class: string;
  severity: string;
  message?: string;
}): Promise<WirelessDispatch | null> {
  try {
    const res = await fetch(`${API_BASE}/agents/dispatch-manual`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();
    return data.record;
  } catch (err) {
    console.error("Manual wireless drill dispatch failed:", err);
    return null;
  }
}

export async function submitGuardDebrief(payload: {
  dispatch_id: string;
  resolution: string;
  guard_notes: string;
  action_taken?: string;
  officer_name?: string;
  incident_id?: string;
}): Promise<AfterActionReport | null> {
  try {
    const res = await fetch(`${API_BASE}/agents/debrief`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();
    return data.report;
  } catch (err) {
    console.error("Failed to submit guard debrief:", err);
    return null;
  }
}

export async function fetchAfterActionReports(limit = 50): Promise<ApiOutcome<AfterActionReport[]>> {
  const result = await getApiData<unknown>(`${API_BASE}/agents/reports?limit=${limit}`);
  if (result.ok && !Array.isArray(result.data)) return { ok: false, error: "After-action reports endpoint returned an invalid response." };
  return result.ok ? { ...result, data: result.data as AfterActionReport[] } : result;
}

export async function updateDutyTeamStatus(
  teamId: string,
  status: "ON_PATROL" | "STANDBY" | "ENGAGED" | "RESPONDING"
): Promise<DutyTeam | null> {
  try {
    const res = await fetch(`${API_BASE}/agents/teams/${encodeURIComponent(teamId)}/status`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();
    return data.team;
  } catch (err) {
    console.error("Failed to update team status:", err);
    return null;
  }
}

export interface DiscoveredCameraDTO {
  id: string;
  name: string;
  ip_address: string;
  port: number;
  brand: string;
  stream_url: string;
  sub_stream_url?: string;
  discovery_method: string;
  is_online: boolean;
  channel_number?: number;
  gps_latitude: number;
  gps_longitude: number;
  azimuth_deg: number;
  fov_deg: number;
  range_meters: number;
  location_label: string;
  resolution?: string;
  fps?: number;
}

export async function discoverCctvCameras(payload: {
  mode?: string;
  subnet?: string;
  nvr_ip?: string;
  nvr_port?: number;
  channel_count?: number;
  username?: string;
  password?: string;
  brand?: string;
  base_lat?: number;
  base_lon?: number;
}): Promise<{ status: string; total_discovered: number; cameras: DiscoveredCameraDTO[] } | null> {
  try {
    const res = await fetch(`${API_BASE}/cameras/discover`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  } catch (err) {
    console.error("CCTV discovery request failed:", err);
    return null;
  }
}

export async function adoptCctvCamerasBatch(payload: {
  cameras: DiscoveredCameraDTO[];
  autostart?: boolean;
}): Promise<{ status: string; total_adopted: number; adopted_ids: string[] } | null> {
  try {
    const res = await fetch(`${API_BASE}/cameras/adopt-batch`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  } catch (err) {
    console.error("CCTV batch adoption failed:", err);
    return null;
  }
}
