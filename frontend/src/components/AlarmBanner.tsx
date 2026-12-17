import React, { useEffect, useState } from "react";
import { AlertCircle, ShieldAlert, UserCheck, CheckCircle2, Siren } from "lucide-react";
import { Camera, CameraTelemetry } from "../types";

interface AlarmBannerProps {
  breachedCamera: Camera;
  telemetry: CameraTelemetry;
  onAcknowledge: () => void;
  onDispatchPatrol: () => void;
  onMarkFalseAlarm: () => void;
  incidentStatus?: string | null;
  hasLinkedIncident?: boolean;
}

export const AlarmBanner: React.FC<AlarmBannerProps> = ({
  breachedCamera,
  telemetry,
  onAcknowledge,
  onDispatchPatrol,
  onMarkFalseAlarm,
  incidentStatus,
  hasLinkedIncident = false,
}) => {
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  useEffect(() => {
    setElapsedSeconds(0);
    const timer = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [breachedCamera.id, telemetry.breach_details?.timestamp]);

  const breach = telemetry.breach_details || {
    type: "LINE_CROSS",
    severity: "P0",
    timestamp: new Date().toLocaleTimeString(),
    zone_or_line: "North Boundary Fence (Tripwire TW-01)",
    track_id: 104,
    description: "Perimeter Tripwire Breach: Unauthorized Human Crossing detected with high inbound velocity.",
  };

  return (
    <div className="bg-gradient-to-r from-red-950/95 via-red-900/90 to-red-950/95 border-b-2 border-red-500 text-slate-100 px-5 py-2.5 flex flex-wrap items-center justify-between gap-4 shadow-[0_4px_25px_rgba(239,68,68,0.5)] z-20 animate-fade-in">
      {/* Alert Header & Details */}
      <div className="flex items-center gap-3.5">
        <div className="flex items-center justify-center w-10 h-10 rounded-lg bg-red-600/30 border border-red-400 text-red-300 animate-pulse">
          <Siren className="w-6 h-6 animate-bounce" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <span className="bg-red-600 text-white font-mono font-black text-xs px-2 py-0.5 rounded shadow">
              {breach.severity} CRITICAL INTRUSION
            </span>
            <span className="font-mono text-xs font-bold text-red-200">
              {breachedCamera.name.toUpperCase()} ({breachedCamera.id})
            </span>
            <span className="text-xs text-red-300/80 font-mono">
              • T+{elapsedSeconds}s elapsed
            </span>
          </div>
          <p className="text-xs text-slate-200 font-sans mt-0.5 flex items-center gap-2">
            <span>{breach.description}</span>
            {breach.track_id && (
              <span className="px-1.5 py-0.2 bg-black/40 rounded border border-red-500/40 font-mono text-[11px] text-amber-300">
                SUBJECT #{breach.track_id}
              </span>
            )}
            <span className="text-red-300 font-mono text-[11px]">
              [{breach.zone_or_line}]
            </span>
          </p>
        </div>
      </div>

      {/* Action Buttons */}
      <div className="flex items-center gap-2.5">
        {hasLinkedIncident && incidentStatus === "DETECTED" && <button
          onClick={onAcknowledge}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800/80 border border-slate-600 text-slate-200 text-xs font-mono font-bold hover:bg-slate-700 transition-all hover:border-slate-400"
        >
          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
          ACKNOWLEDGE
        </button>}

        <button
          onClick={onDispatchPatrol}
          disabled={!hasLinkedIncident || !["DETECTED", "VERIFIED"].includes(incidentStatus || "")}
          className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-red-600 hover:bg-red-500 border border-red-400 text-white text-xs font-mono font-black tracking-wide shadow-[0_0_15px_rgba(239,68,68,0.7)] transition-all hover:scale-105 active:scale-95 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:bg-red-600"
        >
          <ShieldAlert className="w-4 h-4" />
          {incidentStatus === "GUARD_DISPATCHED" ? "SIMULATED DISPATCH RECORDED" : hasLinkedIncident ? "SIMULATE DISPATCH" : "NO LINKED INCIDENT"}
        </button>

        {hasLinkedIncident && ["DETECTED", "VERIFIED"].includes(incidentStatus || "") && <button
          onClick={onMarkFalseAlarm}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-900/80 border border-zinc-700 text-zinc-400 text-xs font-mono hover:text-zinc-200 hover:bg-zinc-800 transition-all"
        >
          <AlertCircle className="w-3.5 h-3.5" />
          FALSE ALARM
        </button>}
      </div>
    </div>
  );
};
