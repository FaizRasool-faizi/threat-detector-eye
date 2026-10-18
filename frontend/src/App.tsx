import React, { useState, useEffect, useCallback, useRef } from "react";
import { Header } from "./components/Header";
import { Sidebar } from "./components/Sidebar";
import { CameraWall } from "./components/CameraWall";
import { AlarmBanner } from "./components/AlarmBanner";
import { OverlayControls } from "./components/OverlayControls";
import { SourceConfigModal } from "./components/SourceConfigModal";
import { OperatorGuideModal } from "./components/OperatorGuideModal";
import { LegendBar } from "./components/LegendBar";
import { ThreatTriageDeck } from "./components/ThreatTriageDeck";
import { SafeCityTelemetryTicker } from "./components/SafeCityTelemetryTicker";
import { SeismicSensorBar } from "./components/SeismicSensorBar";
import { TargetDossierModal, DossierData } from "./components/TargetDossierModal";
import { PerimeterGISMap } from "./components/PerimeterGISMap";
import { TacticalAnalyticsModal } from "./components/TacticalAnalyticsModal";
import { TacticalCounterBar } from "./components/TacticalCounterBar";
import { TacticalRadioCommsBar } from "./components/TacticalRadioCommsBar";
import { GuardDebriefModal } from "./components/GuardDebriefModal";
import { CCTVDiscoveryModal } from "./components/CCTVDiscoveryModal";
import { AegisKpiBar } from "./components/AegisKpiBar";
import { AegisLiveCameraFeed } from "./components/AegisLiveCameraFeed";
import { AegisThreatIntelligence } from "./components/AegisThreatIntelligence";
import { AegisActivityFeed } from "./components/AegisActivityFeed";
import { AegisTacticalChat } from "./components/AegisTacticalChat";
import { IncidentHistoryPage } from "./components/IncidentHistoryPage";
import {
  Camera,
  CameraTelemetry,
  EntityCounts,
  GridViewMode,
  OverlayToggles,
  SystemStatus,
  SpectrumMode,
} from "./types";
import {
  createDemoCameras,
  fetchCameras,
  createWebSocket,
  fetchCameraHealthSummary,
  startCamera,
  stopCamera,
  probeCamera,
  checkCameraTamper,
  API_BASE,
  WirelessDispatch,
  AfterActionReport,
  triggerManualDispatch,
  dispatchGuard,
  fetchIncidents,
  markIncidentFalseAlarm,
  verifyIncident,
} from "./services/api";
import { CameraHealthBar } from "./components/CameraHealthBar";
import { soundManager } from "./utils/audio";

function cameraStatusFromHealth(health: {
  status?: string;
  is_running?: boolean;
  worker_status?: string | null;
}): Camera["status"] {
  const reported = (health.status || "").toUpperCase();
  if (health.is_running && health.worker_status?.toUpperCase() === "STREAMING") return "ONLINE";
  if (reported === "TAMPER_DETECTED" || reported === "DEGRADED" || reported === "OFFLINE") return reported;
  return "STANDBY";
}

export const App: React.FC = () => {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [cameraRegistryState, setCameraRegistryState] = useState<"loading" | "success" | "empty" | "error">("loading");
  const [cameraRegistryError, setCameraRegistryError] = useState<string | null>(null);
  const [cameraHealthState, setCameraHealthState] = useState<"checking" | "fresh" | "stale" | "unavailable">("checking");
  const [cameraHealthUpdatedAt, setCameraHealthUpdatedAt] = useState<number | null>(null);
  const cameraHealthUpdatedAtRef = useRef<number | null>(null);
  const registeredCameraIdsRef = useRef(new Set<string>());
  const [demoLayoutActive, setDemoLayoutActive] = useState(false);
  const [viewMode, setViewMode] = useState<GridViewMode>("2x2");
  const [spectrumMode, setSpectrumMode] = useState<SpectrumMode>("OPTICAL");
  const [focusedCameraId, setFocusedCameraId] = useState<string | null>(null);
  const [activeAlarmCameraId, setActiveAlarmCameraId] = useState<string | null>(null);
  const [activeIncidentId, setActiveIncidentId] = useState<string | null>(null);
  const [activeIncidentStatus, setActiveIncidentStatus] = useState<string | null>(null);
  const redZonePresenceRef = React.useRef<Record<string, boolean>>({});
  const triggerIntrusionAlarmRef = React.useRef<(camId: string, severity: "P0" | "P1", details: any) => void>(() => {});
  const [autoFocusEnabled, setAutoFocusEnabled] = useState<boolean>(true);
  const [gameMode, setGameMode] = useState<boolean>(true);
  const [isMuted, setIsMuted] = useState<boolean>(false);
  const [isConfigOpen, setIsConfigOpen] = useState<boolean>(false);
  const [isGuideOpen, setIsGuideOpen] = useState<boolean>(false);
  const [isTriageOpen, setIsTriageOpen] = useState<boolean>(false);
  const [isDrillBarOpen, setIsDrillBarOpen] = useState<boolean>(false);
  const [isHealthBarOpen, setIsHealthBarOpen] = useState<boolean>(false);
  const [isLegendOpen, setIsLegendOpen] = useState<boolean>(false);
  const [isDossierOpen, setIsDossierOpen] = useState<boolean>(false);
  const [isGISMapOpen, setIsGISMapOpen] = useState<boolean>(false);
  const [isAnalyticsOpen, setIsAnalyticsOpen] = useState<boolean>(false);
  const [isRadioCommsOpen, setIsRadioCommsOpen] = useState<boolean>(false);
  const [isDebriefModalOpen, setIsDebriefModalOpen] = useState<boolean>(false);
  const [isDiscoveryOpen, setIsDiscoveryOpen] = useState<boolean>(false);
  const [activeDebriefDispatch, setActiveDebriefDispatch] = useState<WirelessDispatch | null>(null);
  const [latestRadioDispatch, setLatestRadioDispatch] = useState<WirelessDispatch | null>(null);
  const [hasRadioAlert, setHasRadioAlert] = useState<boolean>(false);
  const [dossierTarget, setDossierTarget] = useState<DossierData>({
    targetId: "TRK-019",
    cameraId: "cam-01",
    threatLevel: "P0",
    objectClass: "person",
  });

  const handleOpenDossier = useCallback(
    (target: DossierData | string, cameraId?: string, threatLevel?: string) => {
      soundManager.playAck();
      if (typeof target === "object") {
        setDossierTarget(target);
      } else {
        setDossierTarget((prev) => ({
          ...prev,
          targetId: target,
          cameraId: cameraId || "cam-01",
          threatLevel: threatLevel || "P0",
        }));
      }
      setIsDossierOpen(true);
    },
    []
  );

  const [toggles, setToggles] = useState<OverlayToggles>({
    bboxes: true,
    vectors: true,
    zones: true,
    tripwires: true,
    labels: true,
    hud: true,
  });

  const [telemetries, setTelemetries] = useState<Record<string, CameraTelemetry>>({
    "cam-01": { fps: 0, latency_ms: 0, active_tracks: 0, highest_threat: null, breach_active: false },
    "cam-02": { fps: 0, latency_ms: 0, active_tracks: 0, highest_threat: null, breach_active: false },
    "cam-03": { fps: 0, latency_ms: 0, active_tracks: 0, highest_threat: null, breach_active: false },
    "cam-04": { fps: 0, latency_ms: 0, active_tracks: 0, highest_threat: null, breach_active: false },
  });
  const [entityCounts, setEntityCounts] = useState<EntityCounts>({
    persons: 0,
    vehicles: 0,
    weapons: 0,
    breaches: 0,
  });
  const [currentVideoSource, setCurrentVideoSource] = useState<"sample" | "unknown">("sample");
  const [attentionIds, setAttentionIds] = useState<string[]>([]);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);
  const [healthAlert, setHealthAlert] = useState<string>("");
  const [activeNav, setActiveNav] = useState<string>("Home");

  const [status, setStatus] = useState<SystemStatus>({
    soc_state: "DEFCON_NORMAL",
    threat_level: "LOW",
    active_cameras: 0,
    total_tracks: 0,
    open_incidents: 0,
    ws_connected: false,
  });

  const [actionableIncidentCount, setActionableIncidentCount] = useState<number | null>(null);
  const displayIncidentCount = actionableIncidentCount !== null
    ? actionableIncidentCount
    : (status.open_incidents || (activeAlarmCameraId ? 1 : 0));

  // Browser speech is gated until a user gesture. Unlock it once on the first
  // interaction so an autonomous dispatch can play instead of being discarded.
  useEffect(() => {
    let unlocked = false;
    const unlockAudio = () => {
      if (unlocked) return;
      unlocked = true;
      soundManager.unlockFromUserGesture();
    };
    window.addEventListener("pointerdown", unlockAudio, true);
    window.addEventListener("keydown", unlockAudio, true);
    return () => {
      window.removeEventListener("pointerdown", unlockAudio, true);
      window.removeEventListener("keydown", unlockAudio, true);
    };
  }, []);

  const refreshCameraRegistry = useCallback(async () => {
    setCameraRegistryState((current) => current === "success" || current === "empty" ? current : "loading");
    setCameraRegistryError(null);
    const result = await fetchCameras();
    if (!result.ok) {
      const message = result.error;
      setCameraRegistryError(message);
      setCameraRegistryState((current) => current === "success" || current === "empty" ? current : "error");
      return;
    }
    const registered = result.data;
    setDemoLayoutActive(false);
    registeredCameraIdsRef.current = new Set(registered.map((camera) => camera.id));
    setCameras(registered);
    setCameraRegistryState(registered.length ? "success" : "empty");
    setStatus((current) => ({ ...current, active_cameras: 0 }));
  }, []);

  // The registry is the source of camera identities; fixtures are only loaded by an explicit demo action.
  useEffect(() => {
    void refreshCameraRegistry();
  }, [refreshCameraRegistry]);

  // If cameras registry is empty on boot, auto-retry every 3 seconds until loaded
  useEffect(() => {
    if (cameras.length === 0) {
      const timer = window.setInterval(() => {
        void refreshCameraRegistry();
      }, 3000);
      return () => window.clearInterval(timer);
    }
  }, [cameras.length, refreshCameraRegistry]);

  // Poll camera health every 3s (Task 7)
  useEffect(() => {
    let cancelled = false;
    let pollInFlight = false;

    const poll = async () => {
      if (pollInFlight) return;
      pollInFlight = true;
      const outcome = await fetchCameraHealthSummary();
      if (cancelled) {
        pollInFlight = false;
        return;
      }
      if (!outcome.ok) {
        setCameraHealthState((current) => current === "fresh" ? "stale" : "unavailable");
        setCameras((prev) => prev.map((camera) =>
          !camera.demo_mode && camera.status === "ONLINE" ? { ...camera, status: "STANDBY" } : camera
        ));
        setStatus((current) => ({ ...current, active_cameras: 0 }));
        if (cameraHealthUpdatedAtRef.current === null) {
          setCameras((prev) => prev.map((camera) => !camera.demo_mode ? { ...camera, status: "STANDBY" } : camera));
        }
        pollInFlight = false;
        return;
      }
      const summary = outcome.data;

      const checkedAt = summary.timestamp || Date.now() / 1000;
      cameraHealthUpdatedAtRef.current = checkedAt;
      setCameraHealthUpdatedAt(checkedAt);
      setCameraHealthState("fresh");

      setAttentionIds(summary.attention_required || []);
      if (summary.attention_required?.length) {
        setHealthAlert(
          `CAMERA HEALTH ALERT: ${summary.attention_required.join(", ").toUpperCase()} need attention`
        );
      } else {
        setHealthAlert("");
      }

      setCameras((prev) => prev.map((cam) => {
        if (cam.demo_mode) return cam;
        const h = summary.cameras.find((item) => item.id === cam.id);
        if (!h) return { ...cam, status: "STANDBY" };
        const status = cameraStatusFromHealth(h);
        return { ...cam, status, source_type: h.source_type || cam.source_type, location: h.location || cam.location, name: h.name || cam.name };
      }));

      setTelemetries((prev) => {
        const next = { ...prev };
        for (const h of summary.cameras) {
          const existing = next[h.id] || {
            fps: 0,
            latency_ms: 0,
            active_tracks: 0,
            highest_threat: null,
            breach_active: false,
          };
          next[h.id] = {
            ...existing,
            fps: h.fps ?? existing.fps,
            latency_ms: h.latency_ms ?? existing.latency_ms,
            frames_dropped: h.frames_dropped,
            is_running: h.is_running,
            worker_status: h.worker_status,
            last_error: h.last_error,
          };
        }
        return next;
      });

      setStatus((s) => ({
        ...s,
        active_cameras: summary.cameras.filter((camera) =>
          registeredCameraIdsRef.current.has(camera.id) && cameraStatusFromHealth(camera) === "ONLINE"
        ).length,
      }));
      pollInFlight = false;
    };

    poll();
    const id = window.setInterval(poll, 3000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, []);

  const withBusy = useCallback(async (cameraId: string, fn: () => Promise<void>) => {
    setActionBusyId(cameraId);
    try {
      await fn();
      soundManager.playAck();
    } catch (err: any) {
      setHealthAlert(err?.message || `Action failed on ${cameraId}`);
    } finally {
      setActionBusyId(null);
      const outcome = await fetchCameraHealthSummary();
      if (outcome.ok) {
        const summary = outcome.data;
        setAttentionIds(summary.attention_required || []);
        setCameras((prev) =>
          prev.map((cam) => {
            const h = summary.cameras.find((c) => c.id === cam.id);
            return h
              ? { ...cam, status: cameraStatusFromHealth(h) }
              : cam;
          })
        );
      }
    }
  }, []);

  const handleStartCamera = useCallback(
    (cameraId: string) =>
      withBusy(cameraId, async () => {
        await startCamera(cameraId);
        setCameras((prev) =>
          prev.map((c) =>
            c.id === cameraId
              ? { ...c, status: "STANDBY", stream_url: `${c.stream_url?.split("?")[0]}?t=${Date.now()}` }
              : c
          )
        );
      }),
    [withBusy]
  );

  const handleStopCamera = useCallback(
    (cameraId: string) =>
      withBusy(cameraId, async () => {
        const stopped = await stopCamera(cameraId);
        setCameras((prev) =>
          prev.map((c) => (c.id === cameraId ? { ...c, status: stopped ? "OFFLINE" : "STANDBY" } : c))
        );
      }),
    [withBusy]
  );

  const handleProbeCamera = useCallback(
    (cameraId: string) =>
      withBusy(cameraId, async () => {
        const result = await probeCamera(cameraId);
        setHealthAlert(
          result.is_online
            ? `${cameraId.toUpperCase()} PROBE OK — ${result.width}x${result.height}`
            : `${cameraId.toUpperCase()} PROBE FAILED — ${result.error_message || "unreachable"}`
        );
        setCameras((prev) =>
          prev.map((c) =>
            c.id === cameraId
              ? { ...c, status: result.is_online ? "STANDBY" : "OFFLINE" }
              : c
          )
        );
      }),
    [withBusy]
  );

  const handleTamperCheck = useCallback(
    (cameraId: string) =>
      withBusy(cameraId, async () => {
        const result = await checkCameraTamper(cameraId);
        setCameras((prev) =>
          prev.map((c) =>
            c.id === cameraId
              ? {
                  ...c,
                  status: result.is_tampered ? "TAMPER_DETECTED" : c.status,
                  tamper_status: {
                    is_tampered: Boolean(result.is_tampered),
                    tamper_types: result.tamper_type ? [result.tamper_type] : [],
                    confidence: result.confidence || 0,
                  },
                }
              : c
          )
        );
        setHealthAlert(
          result.is_tampered
            ? `${cameraId.toUpperCase()} TAMPER: ${result.tamper_type || "DETECTED"}`
            : `${cameraId.toUpperCase()} tamper check clear`
        );
      }),
    [withBusy]
  );

  // WebSocket connection to FastAPI real-time CV telemetry bridge
  useEffect(() => {
    const ws = createWebSocket(
      (data) => {
        if (!data) return;

        // 1. Live Telemetry Frame from Computer Vision Pipeline
        if (data.type === "telemetry" && data.camera_id) {
          const cid = data.camera_id;
          setTelemetries((prev) => {
            const existing = prev[cid] || {
              fps: 0,
              latency_ms: 0,
              active_tracks: 0,
              highest_threat: null,
              breach_active: false,
            };
            return {
              ...prev,
              [cid]: {
                ...existing,
                fps: data.fps ?? existing.fps,
                latency_ms: data.latency_ms ?? existing.latency_ms,
                inference_ms: data.inference_ms,
                frame_width: data.frame_width,
                frame_height: data.frame_height,
                active_tracks: data.active_tracks ?? 0,
                highest_threat: data.highest_threat ?? null,
                breach_active: Boolean(data.breach_active),
                red_zone_occupied: Boolean(data.red_zone_occupied),
                red_zone_person_occupied: Boolean(data.red_zone_person_occupied),
                counts: data.counts,
                tracks: data.tracks,
                detections: data.detections,
                license_plates: data.license_plates,
                model_capabilities: data.model_capabilities,
                zones: data.zones,
                tripwires: data.tripwires,
                events_count: data.events_count,
              },
            };
          });

          if (data.red_zone_occupied) {
            if (!redZonePresenceRef.current[cid]) {
              const alarmCategory = data.red_zone_weapon_occupied
                ? "WEAPON"
                : data.red_zone_person_occupied
                ? "PERSON"
                : data.red_zone_vehicle_occupied
                ? "VEHICLE"
                : "GENERAL";
              triggerIntrusionAlarmRef.current(cid, "P1", {
                category: alarmCategory,
                type: "ZONE_INTRUSION",
                severity: "P1",
                timestamp: new Date().toLocaleTimeString(),
                zone_or_line: "Restricted Core",
                description: alarmCategory === "WEAPON"
                  ? "Weapon detected inside the red restricted zone."
                  : alarmCategory === "PERSON"
                  ? "Person detected inside the red restricted zone."
                  : alarmCategory === "VEHICLE"
                  ? "Vehicle detected inside the red restricted zone."
                  : "Unauthorized object detected inside the red restricted zone.",
              });
            }
            redZonePresenceRef.current[cid] = true;
          } else {
            redZonePresenceRef.current[cid] = false;
          }

          // Aggregate entity counts across real detections
          if (data.counts) {
            setEntityCounts((prev) => ({
              ...prev,
              persons: data.counts.persons ?? prev.persons,
              vehicles: data.counts.vehicles ?? prev.vehicles,
              weapons: data.counts.weapons ?? prev.weapons,
            }));
          }

          // Real breach events are handled by dedicated PERIMETER_ALERT messages below,
          // rather than spamming alarms on every 60ms telemetry frame.
        }
        // 2. Immediate Threat / Intrusion Alert Event
        else if (data.type === "PERIMETER_ALERT") {
          const alertCameraId = data.camera_id || "cam-01";
          if (data.incident_id) {
            setActiveIncidentId(String(data.incident_id));
            setActiveIncidentStatus("DETECTED");
          }
          const alertClass = String(data.object_class || "").toLowerCase();
          const alarmCategory = ["gun", "firearm", "rifle", "pistol", "knife", "blade", "weapon"].includes(alertClass)
            ? "WEAPON"
            : ["car", "truck", "bus", "motorcycle", "vehicle"].includes(alertClass)
            ? "VEHICLE"
            : alertClass === "person"
            ? "PERSON"
            : "GENERAL";
          if (data.event_type === "OBJECT_ENTERED_ZONE" && ["person", "car", "truck", "bus", "motorcycle", "vehicle"].includes(data.object_class)) {
            redZonePresenceRef.current[alertCameraId] = true;
          }
          const targetId = data.track_id != null ? `TRK-${String(data.track_id).padStart(3, "0")}` : (data.incident_id ? String(data.incident_id) : "TRK-001");
          const snapUrl = data.snapshot_path
            ? (data.snapshot_path.startsWith("http") || data.snapshot_path.startsWith("/") ? data.snapshot_path : `/${data.snapshot_path}`)
            : (data.incident_id ? `/api/v1/incidents/${data.incident_id}/snapshot` : undefined);
          setDossierTarget((prev) => ({
            ...prev,
            targetId,
            cameraId: alertCameraId,
            threatLevel: data.threat_level || "P0",
            incidentId: data.incident_id ? String(data.incident_id) : undefined,
            objectClass: data.object_class,
            vehicleColor: data.vehicle_color,
            licensePlate: data.license_plate,
            apparelColor: data.apparel_color,
            snapshotUrl: snapUrl || prev.snapshotUrl,
          }));

          triggerIntrusionAlarm(alertCameraId, data.threat_level || "P0", {
            type: data.event_type || "ZONE_INTRUSION",
            severity: data.threat_level || "P0",
            category: alarmCategory,
            object_class: data.object_class,
            timestamp: new Date().toLocaleTimeString(),
            zone_or_line: data.camera_id,
            track_id: data.track_id,
            description: data.message || "Perimeter Breach Detected",
          });

          // The dedicated AGENT_WIRELESS_DISPATCH message owns radio playback.
          // A PERIMETER_ALERT may carry the same dispatch payload; speaking it here
          // would duplicate every autonomous callout.
          if (data.dispatch) {
            const dispatch = data.dispatch as unknown as WirelessDispatch;
            setLatestRadioDispatch(dispatch);
            setActiveDebriefDispatch(dispatch);
            setHasRadioAlert(true);
            setIsRadioCommsOpen(true);
          }
        }
        // 3. Autonomous Tactical SOC Agent Wireless Dispatch
        else if (data.type === "AGENT_WIRELESS_DISPATCH") {
          const dispatch = data as unknown as WirelessDispatch;
          if ((dispatch as any).incident_id) {
            const incId = String((dispatch as any).incident_id);
            setActiveIncidentId(incId);
            setActiveIncidentStatus("GUARD_DISPATCHED");
            setDossierTarget((prev) => ({
              ...prev,
              incidentId: incId,
              cameraId: (dispatch as any).camera_id || (dispatch as any).sector || prev.cameraId,
              threatLevel: (dispatch as any).threat_level || prev.threatLevel,
              vehicleColor: (dispatch as any).vehicle_color || prev.vehicleColor,
              licensePlate: (dispatch as any).license_plate || prev.licensePlate,
              apparelColor: (dispatch as any).apparel_color || prev.apparelColor,
              snapshotUrl: `/api/v1/incidents/${incId}/snapshot`,
            }));
          }
          setLatestRadioDispatch(dispatch);
          setActiveDebriefDispatch(dispatch);
          setHasRadioAlert(true);
          setIsRadioCommsOpen(true);
          const callout = dispatch.radio_transmission_text || (dispatch as any).callout_text;
          if (callout) {
            soundManager.speakRadioTransmission(callout);
          }
          // Auto-transition to Dispatched: decrement actionable count and mark dispatched
          setActionableIncidentCount(0);
          setStatus((s) => ({
            ...s,
            soc_state: "GUARD_DISPATCHED",
            threat_level: "ELEVATED",
            open_incidents: 0,
          }));
          setTimeout(() => {
            setActiveAlarmCameraId(null);
          }, 8000);
        }
        // 4. Agent Incident Debrief Resolution Completed
        else if (data.type === "AGENT_DEBRIEF_COMPLETED") {
          soundManager.playAck();
          const redZoneStillOccupied = Object.values(redZonePresenceRef.current).some(Boolean);
          setTelemetries((prev) => {
            const next = { ...prev };
            Object.keys(next).forEach((cid) => {
              if (next[cid].breach_active && !redZonePresenceRef.current[cid]) {
                next[cid] = { ...next[cid], breach_active: false, highest_threat: null };
              }
            });
            return next;
          });
          if (redZoneStillOccupied) return;
          setActiveAlarmCameraId(null);
          setStatus((s) => ({
            ...s,
            threat_level: "LOW",
            soc_state: "DEFCON_NORMAL",
          }));
        }
      },
      () => setStatus((s) => ({ ...s, ws_connected: true })),
      () => setStatus((s) => ({ ...s, ws_connected: false }))
    );

    return () => {
      ws?.close();
    };
  }, [autoFocusEnabled]);

  // Audio debounce tracker: prevents rapid-fire siren spam
  const lastAlarmSoundTimeRef = React.useRef<Record<string, number>>({});

  // Intrusion Alarm Trigger with Alarm-to-Focus
  const triggerIntrusionAlarm = useCallback(
    (camId: string, severity: "P0" | "P1" = "P0", customDetails?: any) => {
      const now = Date.now();
      const alarmCategory = String(customDetails?.category || "GENERAL").toUpperCase();
      // Debounce each category independently so one alarm type cannot suppress another.
      if (now - (lastAlarmSoundTimeRef.current[alarmCategory] || 0) > 10000) {
        soundManager.playCategoryAlarm(alarmCategory);
        lastAlarmSoundTimeRef.current[alarmCategory] = now;
      }

      setActiveAlarmCameraId((prevActive) => {
        if (prevActive !== camId) {
          setStatus((s) => ({
            ...s,
            threat_level: "SEVERE",
            soc_state: "CRITICAL_ALERT",
            open_incidents: s.open_incidents + 1,
          }));
        }
        return camId;
      });

      setTelemetries((prev) => ({
        ...prev,
        [camId]: {
          ...(prev[camId] || { fps: 30, latency_ms: 1.5, active_tracks: 1, highest_threat: null, breach_active: false }),
          breach_active: true,
          highest_threat: severity,
          breach_details: customDetails || {
            type: "LINE_CROSS",
            severity,
            timestamp: new Date().toLocaleTimeString(),
            zone_or_line: "Zone A: Restricted Area (Tripwire TW-01)",
            track_id: 104,
            description: "High-Priority Perimeter Breach: Forbidden Zone A Entry Detected.",
          },
        },
      }));

      // ALARM-TO-FOCUS AUTOMATION: Automatically spotlight the breached camera without hiding other cameras
      if (autoFocusEnabled) {
        setFocusedCameraId(camId);
      }
    },
    [autoFocusEnabled]
  );
  triggerIntrusionAlarmRef.current = triggerIntrusionAlarm;

  // Clear / Stand Down Alarm
  const clearAlarm = useCallback(() => {
    soundManager.playAck();
    if (activeAlarmCameraId) {
      setTelemetries((prev) => ({
        ...prev,
        [activeAlarmCameraId]: {
          ...prev[activeAlarmCameraId],
          breach_active: false,
          highest_threat: null,
          detected_weapon: undefined,
        },
      }));
    }
    setEntityCounts((prev) => ({ ...prev, breaches: 0, weapons: 0 }));
    setActiveAlarmCameraId(null);
    setStatus((s) => ({
      ...s,
      threat_level: "LOW",
      soc_state: "DEFCON_NORMAL",
    }));
    setViewMode("2x2");
    setFocusedCameraId(null);
  }, [activeAlarmCameraId]);

  const resolveAlarmIncidentId = useCallback(async () => {
    if (activeIncidentId) return activeIncidentId;
    const result = await fetchIncidents(100);
    if (!result.ok) return null;
    const matching = result.data.find((incident) =>
      incident.camera_id === activeAlarmCameraId
      && ["DETECTED", "VERIFIED", "GUARD_DISPATCHED"].includes(incident.status)
    );
    if (matching) {
      setActiveIncidentId(matching.id);
      setActiveIncidentStatus(matching.status);
      return matching.id;
    }
    return null;
  }, [activeIncidentId, activeAlarmCameraId]);

  const handleAlarmAcknowledge = useCallback(async () => {
    const incidentId = await resolveAlarmIncidentId();
    if (!incidentId) {
      setHealthAlert("This alarm is not linked to a database incident yet.");
      return;
    }
    if (await verifyIncident(incidentId)) setActiveIncidentStatus("VERIFIED");
    else setHealthAlert(`Could not acknowledge incident ${incidentId}.`);
  }, [resolveAlarmIncidentId]);

  const handleAlarmDispatch = useCallback(async () => {
    const incidentId = await resolveAlarmIncidentId();
    if (!incidentId || !["DETECTED", "VERIFIED"].includes(activeIncidentStatus || "")) {
      setHealthAlert("No dispatchable active incident is linked to this alarm.");
      return;
    }
    if (await dispatchGuard(incidentId)) {
      setActiveIncidentStatus("GUARD_DISPATCHED");
      setIsRadioCommsOpen(true);
    } else {
      setHealthAlert(`Could not dispatch patrol for incident ${incidentId}.`);
    }
  }, [resolveAlarmIncidentId, activeIncidentStatus]);

  const handleAlarmFalseAlarm = useCallback(async () => {
    const incidentId = await resolveAlarmIncidentId();
    if (!incidentId) {
      setHealthAlert("This alarm is not linked to a database incident yet.");
      return;
    }
    if (await markIncidentFalseAlarm(incidentId)) {
      setActiveIncidentStatus("FALSE_ALARM");
      clearAlarm();
    } else {
      setHealthAlert(`Could not classify incident ${incidentId} as a false alarm.`);
    }
  }, [resolveAlarmIncidentId, clearAlarm]);

  // Switch video stream source between facility perimeter and unknown test video
  const handleSwitchVideoSource = useCallback((source: "sample" | "unknown") => {
    setCurrentVideoSource(source);
    setCameras((prev) =>
      prev.map((c) => {
        const baseUrl = c.stream_url?.split("?")[0] || `${API_BASE}/streams/${c.id}/live.mjpeg`;
        const updatedUrl =
          source === "unknown"
            ? `${baseUrl}?source_video=recordings/input/unknown_test_perimeter.mp4&t=${Date.now()}`
            : `${baseUrl}?t=${Date.now()}`;
        return {
          ...c,
          stream_url: updatedUrl,
        };
      })
    );
    // Real counts are updated dynamically via WebSocket telemetry
  }, []);

  // Simulate Red Box (Zone A) Intrusion Breach
  const handleSimulateRedBoxBreach = useCallback(async () => {
    setEntityCounts((prev) => ({ ...prev, breaches: 1 }));
    triggerIntrusionAlarm("cam-01", "P0", {
      type: "ZONE_INTRUSION",
      severity: "P0",
      timestamp: new Date().toLocaleTimeString(),
      zone_or_line: "Zone A: Restricted Boundary [Red Box]",
      track_id: 104,
      description: "RED BOX PERIMETER BREACH: Intruder crossed forbidden boundary into Zone A!",
    });
    try {
      const record = await triggerManualDispatch({
        camera_id: "cam-01",
        threat_class: "RESTRICTED_ZONE",
        severity: "P0",
        message: "RED BOX PERIMETER BREACH: Intruder crossed forbidden boundary into Zone A Restricted Core!",
      });
      if (record) {
        setLatestRadioDispatch(record);
        setActiveDebriefDispatch(record);
        setIsRadioCommsOpen(true);
        soundManager.speakRadioTransmission(record.radio_transmission_text);
      }
    } catch (e) {
      console.warn("Autonomous agent drill dispatch failed:", e);
    }
  }, [triggerIntrusionAlarm]);

  // Simulate Weapon Detection (Gun / Knife)
  const handleSimulateWeapon = useCallback(async () => {
    setEntityCounts((prev) => ({ ...prev, weapons: 1, breaches: 1 }));
    setTelemetries((prev) => ({
      ...prev,
      "cam-01": {
        ...prev["cam-01"],
        detected_weapon: {
          type: "FIREARM",
          confidence: 0.96,
          target_id: "TRK-019",
        },
      },
    }));
    triggerIntrusionAlarm("cam-01", "P0", {
      type: "WEAPON_DETECTED",
      severity: "P0",
      timestamp: new Date().toLocaleTimeString(),
      zone_or_line: "Sector 1 Access Corridor",
      track_id: 104,
      description: "LETHAL THREAT: Brandished Weapon (Knife / Firearm) Identified by AI Neural Engine!",
    });
    try {
      const record = await triggerManualDispatch({
        camera_id: "cam-01",
        threat_class: "WEAPON",
        severity: "P0",
        message: "LETHAL ARMED INTRUDER: Brandished Weapon (Knife / Firearm) Identified by AI Neural Engine!",
      });
      if (record) {
        setLatestRadioDispatch(record);
        setActiveDebriefDispatch(record);
        setIsRadioCommsOpen(true);
        soundManager.speakRadioTransmission(record.radio_transmission_text);
      }
    } catch (e) {
      console.warn("Autonomous agent drill dispatch failed:", e);
    }
  }, [triggerIntrusionAlarm]);

  // Simulate Vehicle Detection
  const handleSimulateVehicle = useCallback(async () => {
    soundManager.playTargetLock();
    setEntityCounts((prev) => ({ ...prev, vehicles: prev.vehicles + 1 }));
    setTelemetries((prev) => ({
      ...prev,
      "cam-01": {
        ...prev["cam-01"],
        detected_vehicle: {
          type: "TRUCK",
          speed_kmh: 38,
          target_id: "VEH-04",
        },
      },
    }));
    try {
      const record = await triggerManualDispatch({
        camera_id: "cam-01",
        threat_class: "VEHICLE",
        severity: "P1",
        message: "UNAUTHORIZED VEHICLE BREACH: Perimeter boundary penetration at Cam-01",
      });
      if (record) {
        setLatestRadioDispatch(record);
        setActiveDebriefDispatch(record);
        setIsRadioCommsOpen(true);
        soundManager.speakRadioTransmission(record.radio_transmission_text);
      }
    } catch (e) {
      console.warn("Autonomous agent drill dispatch failed:", e);
    }
  }, []);

  const breachedCam = cameras.find((c) => c.id === activeAlarmCameraId);
  const breachedTelem = activeAlarmCameraId ? telemetries[activeAlarmCameraId] : null;

  // Dispatch Patrol Action (Autonomous AI Multi-Agent Wireless Dispatch)
  const handleDispatchPatrol = useCallback(async () => {
    soundManager.playAck();
    const sector = activeAlarmCameraId || "cam-01";
    setStatus((s) => ({
      ...s,
      soc_state: "GUARD_DISPATCHED",
      threat_level: "HIGH",
    }));

    try {
      const record = await triggerManualDispatch({
        camera_id: sector,
        threat_class: breachedTelem?.detected_weapon ? "WEAPON" : "BREACH",
        severity: "P0",
      });
      if (record) {
        setLatestRadioDispatch(record);
        setActiveDebriefDispatch(record);
        setIsRadioCommsOpen(true);
        soundManager.speakRadioTransmission(record.radio_transmission_text);
      }
    } catch (err) {
      console.error("Failed to trigger patrol dispatch:", err);
    }
  }, [activeAlarmCameraId, breachedTelem]);

  // Toggle Overlay Items
  const handleToggleOverlay = useCallback((key: keyof OverlayToggles) => {
    soundManager.playAck();
    setToggles((prev) => ({ ...prev, [key]: !prev[key] }));
  }, []);

  const livePersonsCount = Math.max(
    ...["cam-01", "cam-02", "cam-03", "cam-04"].map((id) => telemetries[id]?.counts?.persons ?? 0),
    entityCounts.persons ?? 0
  );
  const liveVehiclesCount = Math.max(
    ...["cam-01", "cam-02", "cam-03", "cam-04"].map((id) => telemetries[id]?.counts?.vehicles ?? 0),
    entityCounts.vehicles ?? 0
  );
  const liveWeaponsCount = Math.max(
    ...["cam-01", "cam-02", "cam-03", "cam-04"].map((id) => telemetries[id]?.counts?.weapons ?? 0),
    entityCounts.weapons ?? 0
  );

  return (
    <div className="flex flex-col w-screen h-[100dvh] overflow-hidden bg-[#060A12] text-slate-100 font-sans">
      {/* Top Aegis Navigation Header (Full Width) */}
      <Header
        status={status}
        incidentCount={displayIncidentCount}
        viewMode={viewMode}
        onViewModeChange={(mode) => {
          soundManager.playAck();
          setViewMode(mode);
        }}
        onOpenDiscovery={() => {
          soundManager.playAck();
          setIsDiscoveryOpen(true);
        }}
        autoFocusEnabled={autoFocusEnabled}
        onToggleAutoFocus={() => {
          soundManager.playAck();
          setAutoFocusEnabled((prev) => !prev);
        }}
        isMuted={isMuted}
        onToggleMute={() => {
          const nextMuted = !isMuted;
          setIsMuted(nextMuted);
          soundManager.setMuted(nextMuted);
        }}
        onTriggerTestAlarm={async () => {
          triggerIntrusionAlarm("cam-02", "P0");
          try {
            const record = await triggerManualDispatch({
              camera_id: "cam-02",
              threat_class: "RESTRICTED_ZONE",
              severity: "P0",
              message: "SIMULATED P0 PERIMETER BREACH: North Boundary Laser Fence Breach",
            });
            if (record) {
              setLatestRadioDispatch(record);
              setActiveDebriefDispatch(record);
              setIsRadioCommsOpen(true);
              soundManager.speakRadioTransmission(record.radio_transmission_text);
            }
          } catch (e) {
            console.warn("Manual P0 drill error:", e);
          }
        }}
        onClearAlarm={clearAlarm}
        hasActiveAlarm={activeAlarmCameraId !== null}
        onOpenConfig={() => {
          soundManager.playAck();
          setIsConfigOpen(true);
        }}
        onOpenGuide={() => {
          soundManager.playAck();
          setIsGuideOpen(true);
        }}
        isTriageOpen={isTriageOpen}
        onToggleTriage={() => {
          soundManager.playAck();
          setIsTriageOpen((prev) => !prev);
        }}
        spectrumMode={spectrumMode}
        onSpectrumModeChange={(mode) => {
          soundManager.playAck();
          setSpectrumMode(mode);
        }}
        gameMode={gameMode}
        onToggleGameMode={() => {
          soundManager.playAck();
          setGameMode((prev) => !prev);
        }}
      />

      {/* Main Body: Left Sidebar + Center Dashboard Content */}
      <div className="flex-1 flex w-screen overflow-hidden relative">
        <Sidebar
          onOpenConfig={() => {
            soundManager.playAck();
            setIsConfigOpen(true);
          }}
          onOpenDossier={() => {
            soundManager.playAck();
            setIsDossierOpen(true);
          }}
          onOpenGISMap={() => {
            soundManager.playAck();
            setIsGISMapOpen(true);
          }}
          onOpenAnalytics={() => {
            soundManager.playAck();
            setIsAnalyticsOpen(true);
          }}
          onOpenGuide={() => {
            soundManager.playAck();
            setIsGuideOpen(true);
          }}
          viewMode={viewMode}
          onViewModeChange={(mode) => {
            soundManager.playAck();
            setViewMode(mode);
          }}
          onToggleRadio={() => {
            soundManager.playAck();
            setIsRadioCommsOpen((prev) => !prev);
            setHasRadioAlert(false);
          }}
          isRadioOpen={isRadioCommsOpen}
          hasRadioAlert={hasRadioAlert}
          onOpenDiscovery={() => {
            soundManager.playAck();
            setIsDiscoveryOpen(true);
          }}
          activeNav={activeNav}
          onSelectNav={(nav) => {
            setActiveNav(nav);
            if (nav === "Sensors") setIsGISMapOpen(true);
            if (nav === "Analytics") setIsAnalyticsOpen(true);
            if (nav === "Settings") setIsConfigOpen(true);
            if (nav === "Comms" || nav === "Dispatch") setIsRadioCommsOpen(true);
          }}
          onToggleTriage={() => setIsTriageOpen((prev) => !prev)}
          incidentCount={displayIncidentCount}
        />


      {/* Tactical Security Analytics & Vulnerability Heatmaps Modal (Task 17) */}
      <TacticalAnalyticsModal
        isOpen={isAnalyticsOpen}
        onClose={() => setIsAnalyticsOpen(false)}
      />

      {/* Tactical 2D GIS Perimeter Blueprint Map Modal (Task 15) */}
      <PerimeterGISMap
        isOpen={isGISMapOpen}
        onClose={() => setIsGISMapOpen(false)}
        onFocusCamera={(camId) => {
          soundManager.playAck();
          setFocusedCameraId(camId);
          setViewMode("focus-side");
          setIsGISMapOpen(false);
        }}
        onOpenDossier={handleOpenDossier}
        activeAlarmCameraId={activeAlarmCameraId}
        cameraStatuses={Object.fromEntries(cameras.map((c) => [c.id, c.status]))}
        cameras={cameras}
      />

      {/* Operator Manual & System Guide Modal */}
      <OperatorGuideModal
        isOpen={isGuideOpen}
        onClose={() => setIsGuideOpen(false)}
        onOpenSourceConfig={() => setIsConfigOpen(true)}
        onTriggerDemoBreach={() => triggerIntrusionAlarm("cam-02", "P0")}
      />

      {/* Classified Target Intelligence & Kinetic Intercept Dossier Modal */}
      <TargetDossierModal
        isOpen={isDossierOpen}
        onClose={() => setIsDossierOpen(false)}
        targetId={dossierTarget.targetId}
        cameraId={dossierTarget.cameraId}
        threatLevel={dossierTarget.threatLevel}
        incidentId={dossierTarget.incidentId}
        objectClass={dossierTarget.objectClass}
        zoneName={dossierTarget.zoneName}
        vehicleColor={dossierTarget.vehicleColor}
        licensePlate={dossierTarget.licensePlate}
        apparelColor={dossierTarget.apparelColor}
        speedKmh={dossierTarget.speedKmh}
        dwellSeconds={dossierTarget.dwellSeconds}
        snapshotUrl={dossierTarget.snapshotUrl}
        isArmed={dossierTarget.isArmed}
        weaponType={dossierTarget.weaponType}
        ballisticHazard={dossierTarget.ballisticHazard}
        onDispatchDrone={() => {
          soundManager.playAck();
          alert(
            `🚨 PATROL OFFICER DISPATCHED TO SECTOR\nSector: ${(dossierTarget.cameraId || "CAM-01").toUpperCase()}\nTarget ID: ${dossierTarget.targetId || "TARGET"}\nSecurity Patrol ETA: 2 Minutes.`
          );
          setIsDossierOpen(false);
        }}
      />

      {/* Tactical Threat Triage & Radar Drawer (Task 14) */}
      <ThreatTriageDeck
        isOpen={isTriageOpen}
        onToggle={() => {
          soundManager.playAck();
          setIsTriageOpen((prev) => !prev);
        }}
        onFocusCamera={(camId) => {
          soundManager.playAck();
          setFocusedCameraId(camId);
          setViewMode("focus-side");
        }}
        activeAlarmCameraId={activeAlarmCameraId}
        onOpenDossier={handleOpenDossier}
        onDispatchPatrol={(threat) => {
          setHasRadioAlert(true);
          setIsRadioCommsOpen(true);
        }}
        onDispatchAll={(threats) => {
          setHasRadioAlert(true);
          setIsRadioCommsOpen(true);
          const reports = threats.map((threat) => `${threat.title}, ${threat.threatLevel}, ${threat.cameraName}, target ${threat.targetId}`).join(". ");
          const radioCallout = `Dispatch complete. ${threats.length} patrol response${threats.length === 1 ? "" : "s"} assigned. ${reports}.`;
          soundManager.speakRadioTransmission(radioCallout);
        }}
        onActionableCountChange={(count) => {
          setActionableIncidentCount(count);
        }}
      />

      {/* Camera Stream & Monitored Area Configuration Modal */}
      <SourceConfigModal
        isOpen={isConfigOpen}
        onClose={() => setIsConfigOpen(false)}
        cameras={cameras.filter((camera) => !camera.demo_mode)}
        onUpdateCamera={(updated) => {
          soundManager.playAck();
          if (!updated.demo_mode) {
            registeredCameraIdsRef.current.add(updated.id);
            setDemoLayoutActive(false);
            setCameraRegistryState("success");
          }
          setCameras((prev) => {
            const registered = prev.filter((camera) => !camera.demo_mode);
            const exists = registered.some((c) => c.id === updated.id);
            const next = exists
              ? registered.map((c) => (c.id === updated.id ? { ...c, ...updated } : c))
              : [...registered, updated];
            setStatus((s) => ({ ...s, active_cameras: next.filter((c) => c.status === "ONLINE").length }));
            return next;
          });
        }}
      />

      {/* Autonomous Tactical Radio Comms & Squad Dispatch Drawer */}
      <TacticalRadioCommsBar
        isOpen={isRadioCommsOpen}
        onToggle={() => {
          soundManager.playAck();
          setIsRadioCommsOpen((prev) => !prev);
          setHasRadioAlert(false);
        }}
        onOpenDebrief={(dispatch) => {
          soundManager.playAck();
          setActiveDebriefDispatch(dispatch);
          setIsDebriefModalOpen(true);
        }}
        latestDispatch={latestRadioDispatch}
      />

      {/* Post-Incident Guard Debrief & After-Action Report (AAR) Modal */}
      <GuardDebriefModal
        isOpen={isDebriefModalOpen}
        onClose={() => {
          soundManager.playAck();
          setIsDebriefModalOpen(false);
          setActiveDebriefDispatch(null);
        }}
        dispatch={activeDebriefDispatch}
        onDebriefSubmitted={() => {
          soundManager.playAck();
          setIsDebriefModalOpen(false);
          setActiveDebriefDispatch(null);
          setHasRadioAlert(false);
          if (activeAlarmCameraId) {
            clearAlarm();
          }
        }}
      />

      {/* Zero-Touch CCTV Auto-Discovery & 40+ Camera Bulk Ingest Modal */}
      <CCTVDiscoveryModal
        isOpen={isDiscoveryOpen}
        onClose={() => setIsDiscoveryOpen(false)}
        onCamerasAdopted={() => {
          void refreshCameraRegistry();
        }}
      />

      {/* Main Content Area */}
      <main
        className={`flex-1 relative overflow-y-auto bg-[#060A12] flex flex-col transition-all duration-300 custom-scrollbar ${
          isTriageOpen ? "mr-[420px]" : "mr-0"
        }`}
      >
        {/* Alarm Banner on Active Breach */}
        {breachedCam && breachedTelem && breachedTelem.breach_active && (
          <AlarmBanner
            breachedCamera={breachedCam}
            telemetry={breachedTelem}
            incidentStatus={activeIncidentStatus}
            hasLinkedIncident={Boolean(activeIncidentId)}
            onAcknowledge={handleAlarmAcknowledge}
            onDispatchPatrol={handleAlarmDispatch}
            onMarkFalseAlarm={handleAlarmFalseAlarm}
          />
        )}

        {healthAlert && activeNav === "Cameras" && (
          <div className="mx-4 mt-3 mb-1 rounded-xl border border-amber-500/50 bg-amber-950/40 px-4 py-2.5 text-xs font-mono text-amber-200 flex items-center justify-between gap-3 shadow-lg">
            <span>{healthAlert}</span>
            <button
              className="text-amber-400 hover:text-white text-[10px] font-bold uppercase tracking-wider"
              onClick={() => setHealthAlert("")}
            >
              Dismiss
            </button>
          </div>
        )}

        {activeNav === "Incidents" ? (
          <IncidentHistoryPage />
        ) : activeNav === "Home" ? (
          /* VigilantIQ Security Operations Dashboard View (Exact match to screenshot) */
          <div className="p-4 sm:p-5 flex-1 flex flex-col gap-4 max-w-[1920px] mx-auto w-full select-none">
            {/* Top Command Center Title, 5-Metric KPI Strip & City Hologram Weather Widget */}
            <div className="w-full">
              <AegisKpiBar
                activeCameras={cameras.filter((c) => c.status === "ONLINE").length}
                totalCameras={cameras.length}
                persons={livePersonsCount}
                vehicles={liveVehiclesCount}
                sensorCount={0}
                healthPercent={cameras.length > 0 ? Math.round((cameras.filter((camera) => camera.status === "ONLINE").length / cameras.length) * 100) : 0}
              />
            </div>

            {/* Main Content Grid: 8 cols (Feeds + Recent Activity) & 4 cols (Threat Intelligence) */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
              {/* Left Column (8 cols): Live AI Feeds (Top) + Recent Activity (Bottom) */}
              <div className="lg:col-span-8 flex flex-col gap-4">
                <div className="flex-1 min-h-[460px]">
                  <AegisLiveCameraFeed
                    cameras={cameras}
                    telemetries={telemetries}
                    focusedCameraId={focusedCameraId}
                    onFocusCamera={(camId) => {
                      soundManager.playAck();
                      setFocusedCameraId(camId);
                    }}
                    onUnfocusCamera={() => {
                      soundManager.playAck();
                      setFocusedCameraId(null);
                    }}
                    toggles={toggles}
                    spectrumMode={spectrumMode}
                    onStartCamera={handleStartCamera}
                    onStopCamera={handleStopCamera}
                    onProbeCamera={handleProbeCamera}
                    onTamperCheck={handleTamperCheck}
                    actionBusyId={actionBusyId}
                    gameMode={gameMode}
                    onOpenConfig={() => setIsConfigOpen(true)}
                  />
                </div>

                <div className="min-h-[220px]">
                  <AegisActivityFeed
                    onOpenDossier={handleOpenDossier}
                    onOpenGISMap={() => setIsGISMapOpen(true)}
                    onViewCamera={(cameraId) => {
                      setActiveNav("Cameras");
                      setFocusedCameraId(cameraId);
                      setViewMode("focus-side");
                    }}
                    incidentCount={displayIncidentCount}
                  />
                </div>
              </div>

              {/* Right Column (4 cols): Threat Intelligence Panel */}
              <div className="lg:col-span-4 flex flex-col">
                <AegisThreatIntelligence
                  status={status}
                  incidentCount={displayIncidentCount}
                  hasActiveAlarm={activeAlarmCameraId !== null}
                  activeIncidentStatus={activeIncidentStatus}
                  persons={livePersonsCount}
                  vehicles={liveVehiclesCount}
                  weapons={liveWeaponsCount}
                  onOpenTriage={() => setIsTriageOpen(true)}
                  onOpenGISMap={() => setIsGISMapOpen(true)}
                  onOpenConfig={() => setIsConfigOpen(true)}
                  onSwitchToCameras={() => setActiveNav("Cameras")}
                  onToggleRadio={() => {
                    soundManager.playAck();
                    setIsRadioCommsOpen((prev) => !prev);
                  }}
                />
              </div>
            </div>

            {/* Footer Navigation & Status Strip */}
            <div className="flex items-center justify-center gap-6 py-2 text-[11px] text-slate-500 font-medium tracking-widest uppercase select-none">
              <span>Vision</span>
              <span className="w-1 h-1 rounded-full bg-slate-600" />
              <span>Intelligence</span>
              <span className="w-1 h-1 rounded-full bg-slate-600" />
              <span>Action</span>
              <div className="flex items-center gap-1.5 ml-4">
                <span className="w-4 h-1 rounded-full bg-cyan-400" />
                <span className="w-1 h-1 rounded-full bg-slate-700" />
                <span className="w-1 h-1 rounded-full bg-slate-700" />
              </div>
            </div>
          </div>
        ) : (
          /* Multi-Camera Wall View with Tools (Active when Cameras tab selected) */
          <div className="flex-1 flex flex-col w-full h-full pt-2">
            {/* Sleek Tactical Status & Quick Control Strip */}
            <div className="mx-3 mb-2 px-3 py-1.5 rounded-lg bg-ink-900/90 border border-ink-800 backdrop-blur-md flex items-center justify-between gap-3 text-xs font-mono select-none shadow-sm">
              <div className="flex items-center gap-2 flex-wrap">
                <div className="flex items-center gap-1.5 px-2 py-0.5 rounded bg-ink-950 border border-cyan-500/30 text-cyan-300">
                  <span className="text-xs">👥</span>
                  <span className="text-[10px] text-slate-400 font-semibold">PERS:</span>
                  <span className="font-bold text-cyan-400">{entityCounts.persons}</span>
                </div>

                <div className="flex items-center gap-1.5 px-2 py-0.5 rounded bg-ink-950 border border-amber-500/30 text-amber-300">
                  <span className="text-xs">🚗</span>
                  <span className="text-[10px] text-slate-400 font-semibold">VEH:</span>
                  <span className="font-bold text-amber-400">{entityCounts.vehicles}</span>
                </div>

                <div className={`flex items-center gap-1.5 px-2 py-0.5 rounded border transition-all ${
                  entityCounts.weapons > 0 ? "bg-rose-950/80 border-rose-500 text-rose-300 animate-pulse" : "bg-ink-950 border-ink-800 text-slate-400"
                }`}>
                  <span className="text-xs">⚔️</span>
                  <span className="text-[10px] text-slate-400 font-semibold">WEAPONS:</span>
                  <span className={`font-bold ${entityCounts.weapons > 0 ? "text-rose-400" : "text-emerald-400"}`}>
                    {entityCounts.weapons > 0 ? `${entityCounts.weapons} DETECTED` : "CLEAR"}
                  </span>
                </div>

                <div className={`flex items-center gap-1.5 px-2 py-0.5 rounded border transition-all ${
                  entityCounts.breaches > 0 || activeAlarmCameraId ? "bg-red-950/80 border-red-500 text-red-300 animate-pulse" : "bg-ink-950 border-ink-800 text-slate-400"
                }`}>
                  <span className="text-xs">🚨</span>
                  <span className="text-[10px] text-slate-400 font-semibold">RED BOX:</span>
                  <span className={`font-bold ${entityCounts.breaches > 0 || activeAlarmCameraId ? "text-red-400" : "text-emerald-400"}`}>
                    {entityCounts.breaches > 0 || activeAlarmCameraId ? "P0 ACTIVE" : "0 NOMINAL"}
                  </span>
                </div>

                {(activeAlarmCameraId || entityCounts.breaches > 0) && (
                  <button
                    onClick={clearAlarm}
                    className="px-2.5 py-0.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-[10px] flex items-center gap-1 shadow-[0_0_8px_rgba(16,185,129,0.4)] animate-pulse"
                  >
                    <span>✅</span> STAND DOWN
                  </button>
                )}
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={() => {
                    soundManager.playAck();
                    setIsDrillBarOpen((prev) => !prev);
                  }}
                  className={`px-2.5 py-1 rounded text-[11px] font-bold border transition-all flex items-center gap-1.5 ${
                    isDrillBarOpen
                      ? "bg-amber-500/20 text-amber-300 border-amber-500/60 shadow-[0_0_10px_rgba(245,158,11,0.3)]"
                      : "bg-ink-800/80 text-slate-400 border-ink-700/80 hover:text-white hover:border-slate-600"
                  }`}
                >
                  <span>🧪</span>
                  <span>TEST DRILLS & SIMULATION</span>
                  <span className="text-[9px] opacity-70">{isDrillBarOpen ? "▲" : "▼"}</span>
                </button>

                <button
                  onClick={() => {
                    soundManager.playAck();
                    setIsHealthBarOpen((prev) => !prev);
                  }}
                  className={`px-2.5 py-1 rounded text-[11px] font-bold border transition-all flex items-center gap-1.5 ${
                    isHealthBarOpen
                      ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/60 shadow-[0_0_10px_rgba(6,182,212,0.3)]"
                      : "bg-ink-800/80 text-slate-400 border-ink-700/80 hover:text-white hover:border-slate-600"
                  }`}
                >
                  <span>⚡</span>
                  <span>SENSORS & HEALTH</span>
                  <span className="text-[9px] opacity-70">{isHealthBarOpen ? "▲" : "▼"}</span>
                </button>

                <button
                  onClick={() => {
                    soundManager.playAck();
                    setIsLegendOpen((prev) => !prev);
                  }}
                  className={`px-2.5 py-1 rounded text-[11px] font-bold border transition-all flex items-center gap-1 ${
                    isLegendOpen
                      ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/60"
                      : "bg-ink-800/80 text-slate-400 border-ink-700/80 hover:text-white"
                  }`}
                >
                  <span>ℹ️</span>
                  <span>LEGEND</span>
                  <span className="text-[9px] opacity-70">{isLegendOpen ? "▲" : "▼"}</span>
                </button>
              </div>
            </div>

            {/* Collapsible Simulation & Drill Bar */}
            {isDrillBarOpen && (
              <div className="mb-2">
                <TacticalCounterBar
                  counts={entityCounts}
                  currentVideoSource={currentVideoSource}
                  onSwitchVideoSource={handleSwitchVideoSource}
                  onSimulateRedBoxBreach={handleSimulateRedBoxBreach}
                  onSimulateWeapon={handleSimulateWeapon}
                  onSimulateVehicle={handleSimulateVehicle}
                  onStandDown={clearAlarm}
                  hasActiveBreach={activeAlarmCameraId !== null}
                />
              </div>
            )}

            {/* Collapsible Sensors & Health Bars */}
            {isHealthBarOpen && (
              <div className="mb-2 space-y-1">
                <CameraHealthBar
                  cameras={cameras}
                  attentionIds={attentionIds}
                  healthState={cameraHealthState}
                  healthUpdatedAt={cameraHealthUpdatedAt}
                  onFocusCamera={(camId) => {
                    soundManager.playAck();
                    setFocusedCameraId(camId);
                    setViewMode("focus-side");
                  }}
                />
                <SeismicSensorBar
                  hasActiveBreach={activeAlarmCameraId !== null}
                  breachCameraId={activeAlarmCameraId}
                />
              </div>
            )}

            {/* Collapsible Visual Legend */}
            {isLegendOpen && (
              <div className="mb-2">
                <LegendBar
                  onOpenGuide={() => {
                    soundManager.playAck();
                    setIsGuideOpen(true);
                  }}
                />
              </div>
            )}

            <div className="flex-1 w-full min-h-0 relative overflow-hidden flex flex-col">
              {cameraRegistryError && cameraRegistryState !== "error" && !demoLayoutActive && (
                <div role="status" className="mx-3 mb-2 rounded-lg border border-amber-500/50 bg-amber-950/50 px-4 py-2 text-xs font-mono text-amber-200">
                  Camera registry refresh failed. Showing the last registry snapshot; {cameraRegistryError}
                </div>
              )}
              {cameraRegistryState === "loading" && cameras.length === 0 && !demoLayoutActive ? (
                <div role="status" className="flex-1 grid place-items-center text-center text-slate-300 font-mono">
                  <div><div className="text-cyan-300 font-bold tracking-widest">LOADING CAMERA REGISTRY</div><p className="mt-2 text-xs text-slate-500">Camera identities and status are provided by the backend.</p></div>
                </div>
              ) : cameraRegistryState === "error" && cameras.length === 0 && !demoLayoutActive ? (
                <div role="alert" className="flex-1 grid place-items-center px-6 text-center font-mono">
                  <div className="max-w-xl rounded-xl border border-rose-500/40 bg-ink-900/90 p-7">
                    <div className="text-rose-300 font-bold tracking-widest">CAMERA REGISTRY UNAVAILABLE</div>
                    <p className="mt-2 text-sm text-slate-300">No camera feeds are shown because the backend registry could not be reached.</p>
                    <p className="mt-2 text-xs text-slate-500">{cameraRegistryError}</p>
                    <div className="mt-5 flex justify-center gap-3 text-xs">
                      <button onClick={() => void refreshCameraRegistry()} className="rounded border border-cyan-500/50 px-3 py-2 text-cyan-200 hover:bg-cyan-950/60">Retry registry</button>
                      <button onClick={() => { registeredCameraIdsRef.current = new Set(); setCameras(createDemoCameras()); setDemoLayoutActive(true); setCameraRegistryState("success"); setCameraRegistryError(null); setStatus((current) => ({ ...current, active_cameras: 0 })); }} className="rounded border border-slate-600 px-3 py-2 text-slate-300 hover:bg-slate-800">Show sample layout (demo)</button>
                    </div>
                  </div>
                </div>
              ) : cameraRegistryState === "empty" && cameras.length === 0 && !demoLayoutActive ? (
                <div role="status" className="flex-1 grid place-items-center px-6 text-center font-mono">
                  <div className="rounded-xl border border-slate-700 bg-ink-900/90 p-7">
                    <div className="text-slate-200 font-bold tracking-widest">NO CAMERAS REGISTERED</div>
                    <p className="mt-2 text-xs text-slate-400">The backend registry is empty. Add a configured camera or open a clearly labeled demo layout.</p>
                    <div className="mt-5 flex justify-center gap-3 text-xs">
                      <button onClick={() => { registeredCameraIdsRef.current = new Set(); setCameras(createDemoCameras()); setDemoLayoutActive(true); setCameraRegistryState("success"); setStatus((current) => ({ ...current, active_cameras: 0 })); }} className="rounded border border-cyan-500/50 px-3 py-2 text-cyan-200 hover:bg-cyan-950/60">Show sample layout (demo)</button>
                      <button onClick={() => void refreshCameraRegistry()} className="rounded border border-slate-600 px-3 py-2 text-slate-300 hover:bg-slate-800">Refresh</button>
                    </div>
                  </div>
                </div>
              ) : (
                <>
                  {demoLayoutActive && <div role="status" className="mx-3 mb-2 flex items-center justify-between rounded-lg border border-cyan-500/40 bg-cyan-950/40 px-4 py-2 text-xs font-mono text-cyan-100"><span>DEMO LAYOUT · unregistered offline placeholders; no camera streams are connected.{cameraRegistryError ? ` Registry refresh failed: ${cameraRegistryError}` : ""}</span><button onClick={() => void refreshCameraRegistry()} className="ml-3 underline">Return to registry</button></div>}
                  <CameraWall
                    cameras={cameras}
                    telemetries={telemetries}
                    toggles={toggles}
                    viewMode={viewMode}
                    focusedCameraId={focusedCameraId}
                    onFocusCamera={(id) => {
                      soundManager.playAck();
                      setFocusedCameraId(id);
                    }}
                    onUnfocusCamera={() => {
                      soundManager.playAck();
                      setFocusedCameraId(null);
                    }}
                    spectrumMode={spectrumMode}
                    onStartCamera={handleStartCamera}
                    onStopCamera={handleStopCamera}
                    onProbeCamera={handleProbeCamera}
                    onTamperCheck={handleTamperCheck}
                    actionBusyId={actionBusyId}
                    gameMode={gameMode}
                  />
                </>
              )}

              {/* Floating Bottom HUD Overlay Controls */}
              <div className="absolute bottom-2 left-1/2 transform -translate-x-1/2 z-30 shadow-[0_10px_30px_rgba(0,0,0,0.8)] rounded-lg scale-90 opacity-85 hover:opacity-100 transition-opacity">
                <OverlayControls toggles={toggles} onChange={handleToggleOverlay} />
              </div>
            </div>
          </div>
        )}
      </main>
      </div>
    </div>
  );
};

export default App;
