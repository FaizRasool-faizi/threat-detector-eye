import type { Camera } from "../types";

export function cameraStatusFromHealth(health: {
  status?: string;
  is_running?: boolean;
  worker_status?: string | null;
}): Camera["status"] {
  const reported = (health.status || "").toUpperCase();
  if (health.is_running && health.worker_status?.toUpperCase() === "STREAMING") return "ONLINE";
  if (reported === "TAMPER_DETECTED" || reported === "DEGRADED" || reported === "OFFLINE") return reported;
  return "STANDBY";
}
