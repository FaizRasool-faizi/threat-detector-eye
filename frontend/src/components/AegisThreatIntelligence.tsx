import React from "react";
import {
  ShieldAlert,
  ArrowRight,
  AlertTriangle,
  Video,
  PlusCircle,
  Sliders,
  Grid,
  Radio,
  Sparkles,
  ShieldCheck,
} from "lucide-react";
import { SystemStatus } from "../types";
import { soundManager } from "../utils/audio";

interface AegisThreatIntelligenceProps {
  status: SystemStatus;
  incidentCount: number;
  hasActiveAlarm: boolean;
  activeIncidentStatus?: string | null;
  persons?: number;
  vehicles?: number;
  weapons?: number;
  onOpenTriage: () => void;
  onOpenGISMap: () => void;
  onOpenConfig?: () => void;
  onSwitchToCameras?: () => void;
  onToggleRadio?: () => void;
}

export const AegisThreatIntelligence: React.FC<AegisThreatIntelligenceProps> = ({
  status,
  incidentCount,
  hasActiveAlarm,
  activeIncidentStatus,
  persons,
  vehicles,
  weapons,
  onOpenTriage,
  onOpenGISMap,
  onOpenConfig,
  onSwitchToCameras,
  onToggleRadio,
}) => {
  const liveCounts = [
    { label: "People", value: persons ?? 0, color: "bg-cyan-400" },
    { label: "Vehicles", value: vehicles ?? 0, color: "bg-amber-400" },
    { label: "Weapons", value: weapons ?? 0, color: "bg-red-400" },
  ];
  const maxLiveCount = Math.max(1, ...liveCounts.map((item) => item.value));

  return (
    <div className="flex flex-col h-full bg-[#070c18] border border-[#142642] rounded-3xl overflow-hidden shadow-[0_4px_28px_rgba(0,0,0,0.6)]">
      {/* 1. Top Header */}
      <div className="px-5 py-3 border-b border-[#142642] flex items-center justify-between bg-[#091222]/80">
        <div className="flex items-center gap-2.5">
          <div className="px-2 py-0.5 rounded-lg bg-blue-600/30 border border-blue-500/50 text-blue-400 font-bold text-xs">
            AI
          </div>
          <h2 className="text-sm font-bold text-white tracking-wide font-sans">
            Threat Intelligence
          </h2>
        </div>

        <div className="flex items-center gap-1.5 text-xs text-emerald-400 font-medium">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          <span>Incident Summary</span>
        </div>
      </div>

      <div className="p-4 flex flex-col gap-4 flex-1 justify-between overflow-y-auto custom-scrollbar">
        {/* 2. Actionable incident summary */}
        {hasActiveAlarm || incidentCount > 0 ? (
          activeIncidentStatus === "GUARD_DISPATCHED" ? (
            <div className="p-3.5 rounded-2xl bg-gradient-to-r from-amber-950/40 to-slate-900/90 border border-amber-500/50 shadow-[0_0_20px_rgba(245,158,11,0.25)] flex flex-col gap-2 relative overflow-hidden">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className="w-12 h-16 rounded-xl border border-amber-500/60 shadow-[0_0_10px_rgba(245,158,11,0.4)] shrink-0 bg-amber-950/50 flex items-center justify-center text-amber-300">
                    <Radio className="w-6 h-6 animate-pulse" />
                  </div>

                  <div className="flex flex-col text-left">
                    <h3 className="text-xs font-bold text-amber-100">
                      Patrol Dispatched
                    </h3>
                    <span className="text-[11px] text-amber-400 mt-0.5 font-medium">
                      Autonomous Field Unit Intercepting
                    </span>
                    <p className="text-[11px] text-slate-300 mt-1 leading-snug line-clamp-2">
                      Tactical patrol deployed via encrypted wireless comms. Interception in progress.
                    </p>
                  </div>
                </div>

                <span className="px-2 py-0.5 rounded-md bg-amber-600/80 text-white text-[10px] font-bold uppercase tracking-wider shrink-0 shadow-sm animate-pulse">
                  Dispatched
                </span>
              </div>

              <div className="pt-1 flex justify-start">
                <button
                  onClick={() => {
                    soundManager.playAck();
                    onOpenTriage();
                  }}
                  className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-black/60 border border-amber-500/50 text-amber-300 hover:bg-amber-950/60 text-xs font-semibold shadow-[0_0_10px_rgba(245,158,11,0.2)] transition"
                >
                  <span>View Response</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ) : (
            <div className="p-3.5 rounded-2xl bg-gradient-to-r from-red-950/40 to-slate-900/90 border border-red-500/50 shadow-[0_0_20px_rgba(239,68,68,0.25)] flex flex-col gap-2 relative overflow-hidden">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className="w-12 h-16 rounded-xl border border-red-500/60 shadow-[0_0_10px_rgba(239,68,68,0.4)] shrink-0 bg-red-950/50 flex items-center justify-center text-red-300">
                    <ShieldAlert className="w-6 h-6" />
                  </div>

                  <div className="flex flex-col text-left">
                    <h3 className="text-xs font-bold text-red-100">
                      {hasActiveAlarm ? "Live Alarm Active" : `${incidentCount} Actionable Incidents`}
                    </h3>
                    <span className="text-[11px] text-slate-400 mt-0.5">
                      Operator review required
                    </span>
                    <p className="text-[11px] text-slate-300 mt-1 leading-snug line-clamp-2">
                      Open triage to review each incident's severity, location, and evidence.
                    </p>
                  </div>
                </div>

                <span className="px-2 py-0.5 rounded-md bg-red-600/80 text-white text-[10px] font-bold uppercase tracking-wider shrink-0 shadow-sm">
                  Review
                </span>
              </div>

              <div className="pt-1 flex justify-start">
                <button
                  onClick={() => {
                    soundManager.playAck();
                    onOpenTriage();
                  }}
                  className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-black/60 border border-cyan-500/50 text-cyan-300 hover:bg-cyan-950/60 text-xs font-semibold shadow-[0_0_10px_rgba(6,182,212,0.2)] transition"
                >
                  <span>View Details</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )
        ) : (
          <div className="p-3.5 rounded-2xl bg-gradient-to-r from-emerald-950/30 to-slate-900/90 border border-emerald-500/40 shadow-[0_0_15px_rgba(16,185,129,0.15)] flex flex-col gap-2 relative overflow-hidden">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-emerald-950/80 border border-emerald-500/50 text-emerald-400">
                <ShieldCheck className="w-5 h-5" />
              </div>
              <div className="flex flex-col text-left">
                <h3 className="text-xs font-bold text-emerald-300">
                  No Actionable Incidents
                </h3>
                <span className="text-[11px] text-slate-400 mt-0.5">
                  No reports currently require triage
                </span>
                <p className="text-[11px] text-slate-300 mt-1 leading-snug">
                  Check camera health and recent activity to confirm monitored coverage.
                </p>
              </div>
            </div>
          </div>
        )}

        {/* 3. Live entity counts from camera telemetry (no radar sensor is configured). */}
        <div className="flex flex-col gap-2 pt-1">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-slate-200 tracking-wide">
              Live Detection Summary
            </span>
            <span className={`text-[10px] ${status.ws_connected ? "text-emerald-400" : "text-amber-400"}`}>
              {status.ws_connected ? "Telemetry connected" : "Telemetry unavailable"}
            </span>
          </div>
          <div className="flex flex-col gap-3 rounded-xl border border-[#142642] bg-[#091222]/60 p-3">
            {liveCounts.map((item) => (
              <div key={item.label} className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-slate-300">{item.label}</span>
                  <span className="font-mono font-bold text-white">
                    {status.ws_connected ? item.value : "—"}
                  </span>
                </div>
                <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className={`h-full rounded-full ${item.color} transition-[width] duration-300`}
                    style={{ width: `${status.ws_connected ? Math.min(100, (item.value / maxLiveCount) * 100) : 0}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* 4. Actionable incidents */}
        <div className="flex flex-col gap-2 pt-1 border-t border-[#142642]">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-200 tracking-wide">
              Actionable Incidents
            </span>
            {incidentCount > 0 && (
              <button
                onClick={() => {
                  soundManager.playAck();
                  onOpenTriage();
                }}
                className="text-[11px] text-cyan-400 hover:text-cyan-300 font-semibold"
              >
                View All
              </button>
            )}
          </div>

          {/* Dynamic Incidents / Zero Incidents State */}
          <div className="flex flex-col gap-2">
            {incidentCount === 0 ? (
              <div className="p-3 rounded-xl bg-[#091222]/60 border border-[#142642] flex items-center gap-3">
                <div className="w-8 h-8 rounded-lg bg-emerald-950/60 border border-emerald-500/30 text-emerald-400 flex items-center justify-center shrink-0">
                  <ShieldCheck className="w-4 h-4" />
                </div>
                <div className="flex flex-col text-left">
                  <span className="text-xs font-semibold text-slate-200">No Actionable Incidents</span>
                  <span className="text-[10px] text-slate-400 font-mono">No reports currently require triage</span>
                </div>
              </div>
            ) : (
              <div
                onClick={() => {
                  soundManager.playAck();
                  onOpenTriage();
                }}
                className="p-2.5 rounded-xl bg-red-950/40 border border-red-500/60 hover:border-red-400 cursor-pointer flex items-center justify-between gap-2 transition"
              >
                <div className="flex items-center gap-2.5">
                  <div className="w-7 h-7 rounded-lg bg-red-950/80 border border-red-500/50 text-red-400 flex items-center justify-center shrink-0">
                    <AlertTriangle className="w-3.5 h-3.5" />
                  </div>
                  <div className="flex flex-col text-left leading-tight">
                    <span className="text-xs font-bold text-slate-100">{incidentCount} incidents require review</span>
                    <span className="text-[10px] text-red-400">Open triage for event-specific details</span>
                  </div>
                </div>
                <span className="px-2 py-0.5 rounded bg-red-600 text-white text-[9px] font-bold">
                  REVIEW
                </span>
              </div>
            )}
          </div>
        </div>

        {/* 5. Bottom: Quick Actions + AI Orb */}
        <div className="pt-2 border-t border-[#142642] flex items-center justify-between gap-4">
          {/* Left Quick Actions */}
          <div className="flex flex-col gap-1.5 flex-1">
            <span className="text-[11px] font-bold text-slate-300 flex items-center gap-1">
              <span>◇</span> Quick Actions
            </span>

            <div className="grid grid-cols-2 gap-1.5">
              <button
                disabled
                title="Recording controls are not connected"
                className="flex items-center gap-1.5 px-2 py-1.5 rounded-lg bg-[#091426] border border-[#172947] text-[10px] text-slate-500 font-medium opacity-50 cursor-not-allowed"
              >
                <Video className="w-3 h-3 text-cyan-400 shrink-0" />
                <span className="truncate">Recording Unavailable</span>
              </button>

              <button
                onClick={() => {
                  soundManager.playAck();
                  onOpenTriage();
                }}
                className="flex items-center gap-1.5 px-2 py-1.5 rounded-lg bg-[#091426] border border-[#172947] hover:border-cyan-500/40 text-[10px] text-slate-300 font-medium transition"
              >
                <PlusCircle className="w-3 h-3 text-cyan-400 shrink-0" />
                <span className="truncate">Open Triage</span>
              </button>

              <button
                onClick={() => {
                  soundManager.playAck();
                  onOpenConfig?.();
                }}
                className="flex items-center gap-1.5 px-2 py-1.5 rounded-lg bg-[#091426] border border-[#172947] hover:border-cyan-500/40 text-[10px] text-slate-300 font-medium transition"
              >
                <Sliders className="w-3 h-3 text-cyan-400 shrink-0" />
                <span className="truncate">Camera Settings</span>
              </button>

              <button
                onClick={() => {
                  soundManager.playAck();
                  onSwitchToCameras?.();
                }}
                className="flex items-center gap-1.5 px-2 py-1.5 rounded-lg bg-[#091426] border border-[#172947] hover:border-cyan-500/40 text-[10px] text-slate-300 font-medium transition"
              >
                <Grid className="w-3 h-3 text-cyan-400 shrink-0" />
                <span className="truncate">View All Cameras</span>
              </button>
            </div>
          </div>

          {/* Right Live AI Orb */}
          <div
            onClick={() => {
              soundManager.playAck();
              onToggleRadio?.();
            }}
            className="flex flex-col items-center justify-center shrink-0 w-28 text-center cursor-pointer group"
            title="Open Autonomous Tactical Radio Comms & Squad Dispatch"
          >
            {/* Glowing Orb */}
            <div className="relative w-12 h-12 rounded-full bg-gradient-to-tr from-cyan-600 to-blue-500 group-hover:from-cyan-500 group-hover:to-blue-400 flex items-center justify-center shadow-[0_0_20px_rgba(6,182,212,0.6)] group-hover:shadow-[0_0_25px_rgba(6,182,212,0.9)] transition-all mb-1">
              <span className="text-white font-bold text-xs">AI</span>
              {/* Outer pulse ring */}
              <span className="absolute inset-0 rounded-full border border-cyan-300 animate-ping opacity-30" />
            </div>

            {/* Waveform graphic */}
            <div className="flex items-center justify-center gap-0.5 h-3 w-16 mb-1">
              <span className="w-1 h-2 bg-cyan-400 rounded-full animate-pulse" />
              <span className="w-1 h-3 bg-cyan-400 rounded-full animate-pulse delay-75" />
              <span className="w-1 h-1.5 bg-cyan-400 rounded-full animate-pulse delay-150" />
              <span className="w-1 h-3.5 bg-cyan-400 rounded-full animate-pulse" />
              <span className="w-1 h-2 bg-cyan-400 rounded-full animate-pulse delay-100" />
            </div>

            <span className="text-[9px] text-slate-400 group-hover:text-cyan-300 leading-tight transition">
              AI Tactical Radio Comms
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
