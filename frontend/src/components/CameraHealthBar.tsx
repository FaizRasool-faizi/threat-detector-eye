import React from "react";
import { Activity, AlertTriangle, Radio, MapPin } from "lucide-react";
import { Camera } from "../types";

interface CameraHealthBarProps {
  cameras: Camera[];
  attentionIds: string[];
  onFocusCamera?: (cameraId: string) => void;
  healthState: "checking" | "fresh" | "stale" | "unavailable";
  healthUpdatedAt: number | null;
}

export const CameraHealthBar: React.FC<CameraHealthBarProps> = ({
  cameras,
  attentionIds,
  onFocusCamera,
  healthState,
  healthUpdatedAt,
}) => {
  const groups = React.useMemo(() => {
    const map = new Map<string, Camera[]>();
    for (const cam of cameras) {
      const key = (cam.location || "Unassigned").trim() || "Unassigned";
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(cam);
    }
    return Array.from(map.entries());
  }, [cameras]);

  const online = healthState === "fresh" ? cameras.filter((c) => c.status === "ONLINE").length : 0;
  const attention = attentionIds.length;
  const healthLabel = healthState === "fresh"
    ? `HEALTH CHECKED ${healthUpdatedAt ? new Date(healthUpdatedAt * 1000).toLocaleTimeString() : "JUST NOW"}`
    : healthState === "checking" ? "CHECKING CAMERA HEALTH"
    : healthState === "stale"
    ? `HEALTH DATA STALE · LAST CHECKED ${healthUpdatedAt ? new Date(healthUpdatedAt * 1000).toLocaleTimeString() : "UNKNOWN"}`
    : "HEALTH UNAVAILABLE · STATUS UNVERIFIED";

  return (
    <div className="mx-4 lg:mx-5 mb-2 rounded-xl border border-ink-700/70 bg-ink-900/80 backdrop-blur-md px-3.5 py-2 font-mono text-[10px] shadow-sm select-none">
      <div className="flex items-center justify-between gap-3 mb-1.5 flex-wrap">
        <div className="flex items-center gap-2 text-slate-300">
          <Radio className="w-3.5 h-3.5 text-cyan-400 animate-pulse" />
          <span className="font-bold tracking-wider text-slate-200 uppercase">CAMERA ARRAY TELEMETRY</span>
          <span className={`px-1.5 py-0.5 rounded border font-bold ${healthState === "fresh" ? "bg-emerald-950/70 border-emerald-500/50 text-emerald-400" : "bg-amber-950/70 border-amber-500/50 text-amber-300"}`}>{online}/{cameras.length} ONLINE</span>
          {attention > 0 && (
            <span className="flex items-center gap-1 text-amber-300 px-1.5 py-0.5 rounded bg-amber-950/70 border border-amber-500/50 animate-pulse font-bold">
              <AlertTriangle className="w-3 h-3" />
              {attention} ATTENTION REQUIRED
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5 text-slate-400 text-[10px]">
          <Activity className="w-3 h-3 text-cyan-400" />
          <span className={healthState === "fresh" ? "text-emerald-300" : "text-amber-300"}>{healthLabel}</span>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {groups.map(([location, cams]) => (
          <div
            key={location}
            className="flex items-center gap-1.5 rounded border border-ink-700 bg-ink-950/60 px-2 py-1"
          >
            <MapPin className="w-3 h-3 text-slate-500 shrink-0" />
            <span className="text-slate-400 max-w-[120px] truncate" title={location}>
              {location}
            </span>
            <div className="flex items-center gap-1">
              {cams.map((cam) => {
                const needsAttention = attentionIds.includes(cam.id);
                const color =
                  healthState !== "fresh"
                    ? "bg-amber-400"
                    : cam.status === "ONLINE"
                    ? "bg-emerald-500"
                    : cam.status === "TAMPER_DETECTED"
                    ? "bg-red-500"
                    : cam.status === "DEGRADED"
                    ? "bg-amber-400"
                    : "bg-slate-500";
                return (
                  <button
                    key={cam.id}
                    title={`${cam.id} · ${cam.status} · ${cam.source_type}`}
                    onClick={() => onFocusCamera?.(cam.id)}
                    className={`px-1.5 py-0.5 rounded text-[9px] font-bold border transition-all ${
                      needsAttention
                        ? "border-amber-500/60 text-amber-200 bg-amber-950/40"
                        : "border-ink-600 text-slate-300 hover:border-cyan-500/50"
                    }`}
                  >
                    <span className={`inline-block w-1.5 h-1.5 rounded-full mr-1 ${color}`} />
                    {cam.id.toUpperCase()}
                    <span className="ml-1 text-[8px] text-cyan-300/80">{cam.source_type.toUpperCase()}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
