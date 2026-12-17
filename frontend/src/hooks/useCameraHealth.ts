import { useEffect, useRef, useState, type Dispatch, type SetStateAction, type MutableRefObject } from "react";
import { fetchCameraHealthSummary } from "../services/api";
import type { Camera, CameraTelemetry, SystemStatus } from "../types";
import { cameraStatusFromHealth } from "./cameraHealth";

export function useCameraHealth(
  registeredCameraIdsRef: MutableRefObject<Set<string>>,
  setCameras: Dispatch<SetStateAction<Camera[]>>,
  setTelemetries: Dispatch<SetStateAction<Record<string, CameraTelemetry>>>,
  setStatus: Dispatch<SetStateAction<SystemStatus>>,
) {
  const [cameraHealthState, setCameraHealthState] = useState<"checking" | "fresh" | "stale" | "unavailable">("checking");
  const [cameraHealthUpdatedAt, setCameraHealthUpdatedAt] = useState<number | null>(null);
  const [attentionIds, setAttentionIds] = useState<string[]>([]);
  const [healthAlert, setHealthAlert] = useState("");
  const cameraHealthUpdatedAtRef = useRef<number | null>(null);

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
        setCameraHealthState((current) => current === "unavailable" || current === "checking" ? "unavailable" : "stale");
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

      const healthByCamera = new Map(summary.cameras.map((item) => [item.id, item]));
      setCameras((prev) => prev.map((cam) => {
        if (cam.demo_mode) return cam;
        const h = healthByCamera.get(cam.id);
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
  }, [registeredCameraIdsRef, setCameras, setStatus, setTelemetries]);

  return { cameraHealthState, cameraHealthUpdatedAt, attentionIds, setAttentionIds, healthAlert, setHealthAlert };
}
