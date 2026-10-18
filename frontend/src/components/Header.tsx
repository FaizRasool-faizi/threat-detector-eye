import React, { useState } from "react";
import {
  Search,
  Bell,
  Sun,
  Flame,
  Eye,
} from "lucide-react";
import { GridViewMode, SystemStatus, SpectrumMode } from "../types";
import { soundManager } from "../utils/audio";

interface HeaderProps {
  status: SystemStatus;
  viewMode: GridViewMode;
  onViewModeChange: (mode: GridViewMode) => void;
  autoFocusEnabled: boolean;
  onToggleAutoFocus: () => void;
  isMuted: boolean;
  onToggleMute: () => void;
  onTriggerTestAlarm: () => void;
  onClearAlarm: () => void;
  hasActiveAlarm: boolean;
  onOpenConfig: () => void;
  onOpenGuide: () => void;
  isTriageOpen: boolean;
  onToggleTriage: () => void;
  spectrumMode: SpectrumMode;
  onSpectrumModeChange: (mode: SpectrumMode) => void;
  gameMode: boolean;
  onToggleGameMode: () => void;
  onOpenDiscovery?: () => void;
  incidentCount: number;
}

export const Header: React.FC<HeaderProps> = ({
  status,
  hasActiveAlarm,
  onToggleTriage,
  incidentCount,
  spectrumMode,
  onSpectrumModeChange,
}) => {
  const [searchQuery, setSearchQuery] = useState("");
  const isSevere = hasActiveAlarm || status.threat_level === "SEVERE";

  return (
    <header className="h-16 border-b border-[#121c2e] bg-[#070c18] px-4 lg:px-6 flex items-center justify-between z-30 select-none shadow-[0_4px_24px_rgba(0,0,0,0.6)] relative">
      {/* Left: Threat Detection Eye Logo & Subtitle */}
      <div className="flex items-center gap-4 shrink-0">
        <div className="flex items-center gap-3">
          {/* Stylized Modern Threat Detection Eye Logo Icon */}
          <div className="relative flex items-center justify-center w-9 h-9 rounded-xl bg-[#091426] border border-cyan-500/40 shadow-[0_0_18px_rgba(6,182,212,0.45)]">
            <svg viewBox="0 0 48 48" className="w-7 h-7 drop-shadow-[0_0_8px_rgba(6,182,212,0.8)]" fill="none">
              <defs>
                <linearGradient id="eyeGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#22d3ee" />
                  <stop offset="50%" stopColor="#06b6d4" />
                  <stop offset="100%" stopColor="#3b82f6" />
                </linearGradient>
                <linearGradient id="irisGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#38bdf8" />
                  <stop offset="60%" stopColor="#0284c7" />
                  <stop offset="100%" stopColor="#1e3a8a" />
                </linearGradient>
                <filter id="eyeGlow" x="-20%" y="-20%" width="140%" height="140%">
                  <feGaussianBlur stdDeviation="1.5" result="blur" />
                  <feComposite in="SourceGraphic" in2="blur" operator="over" />
                </filter>
              </defs>

              {/* Outer cyber corner brackets */}
              <path d="M6 14 L6 8 L12 8" stroke="#06b6d4" strokeWidth="2" strokeLinecap="round" opacity="0.8" />
              <path d="M42 14 L42 8 L36 8" stroke="#06b6d4" strokeWidth="2" strokeLinecap="round" opacity="0.8" />
              <path d="M6 34 L6 40 L12 40" stroke="#06b6d4" strokeWidth="2" strokeLinecap="round" opacity="0.8" />
              <path d="M42 34 L42 40 L36 40" stroke="#06b6d4" strokeWidth="2" strokeLinecap="round" opacity="0.8" />

              {/* Outer Eye Contour (Upper & Lower lids) */}
              <path
                d="M8 24 C14 13 34 13 40 24 C34 35 14 35 8 24 Z"
                stroke="url(#eyeGrad)"
                strokeWidth="2.2"
                fill="#071224"
                fillOpacity="0.85"
              />

              {/* Inner scan ring / Iris boundary */}
              <circle cx="24" cy="24" r="8.5" stroke="#38bdf8" strokeWidth="1.2" strokeDasharray="3 2" opacity="0.9" />

              {/* Glowing Iris */}
              <circle cx="24" cy="24" r="6.5" fill="url(#irisGrad)" filter="url(#eyeGlow)" />

              {/* Center Pupil / Optical Sensor */}
              <circle cx="24" cy="24" r="3" fill="#030814" stroke="#22d3ee" strokeWidth="1.5" />

              {/* Core sensor lens reflex dot */}
              <circle cx="24" cy="24" r="1.2" fill="#ffffff" className="animate-pulse" />

              {/* Crosshair / Threat Detection Ticks */}
              <line x1="24" y1="12" x2="24" y2="15" stroke="#22d3ee" strokeWidth="1.8" strokeLinecap="round" />
              <line x1="24" y1="33" x2="24" y2="36" stroke="#22d3ee" strokeWidth="1.8" strokeLinecap="round" />
              <line x1="12" y1="24" x2="15" y2="24" stroke="#22d3ee" strokeWidth="1.8" strokeLinecap="round" />
              <line x1="33" y1="24" x2="36" y2="24" stroke="#22d3ee" strokeWidth="1.8" strokeLinecap="round" />
            </svg>
          </div>

          <div className="flex items-center gap-3">
            <span className="text-xl font-bold tracking-tight text-white font-sans flex items-center gap-1.5">
              <span>Threat Detection</span>
              <span className="text-cyan-400">Eye</span>
            </span>

            <div className="h-4 w-[1px] bg-slate-700/60" />

            <span className="text-xs text-slate-400 font-normal hidden sm:inline-block">
              AI-Powered Threat Perception &amp; Perimeter Defense
            </span>
          </div>
        </div>
      </div>

      {/* Center: Global Search Bar */}
      <div className="hidden lg:flex items-center flex-1 max-w-lg mx-8">
        <div className="w-full flex items-center gap-2.5 px-4 py-2 rounded-xl bg-[#091222]/80 border border-[#172844] text-slate-400 focus-within:border-cyan-500/60 focus-within:shadow-[0_0_15px_rgba(6,182,212,0.25)] transition-all">
          <Search className="w-4 h-4 text-slate-400 shrink-0" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search cameras, zones, people, vehicles, incidents..."
            className="w-full bg-transparent border-none outline-none text-xs text-slate-200 placeholder-slate-400"
          />
          <kbd className="px-2 py-0.5 rounded bg-[#101c33] border border-[#1e3458] text-[10px] text-slate-300 font-mono shrink-0 flex items-center gap-1 shadow-sm">
            <span>⌘</span>
            <span>K</span>
          </kbd>
        </div>
      </div>

      {/* Right: Status Indicator, Notifications Bell & User Profile */}
      <div className="flex items-center gap-5 shrink-0">
        {/* Camera spectrum modes */}
        <div
          role="group"
          aria-label="Camera spectrum mode"
          className="flex items-center gap-1 rounded-xl border border-[#172844] bg-[#091222]/80 p-1"
        >
          {([
            { mode: "OPTICAL", label: "Optical", Icon: Sun, active: "border-slate-500 bg-slate-800 text-slate-100" },
            { mode: "FLIR_WHITE", label: "FLIR Thermal", Icon: Flame, active: "border-amber-500/70 bg-amber-950/70 text-amber-300" },
            { mode: "NVG_GREEN", label: "NVG Green", Icon: Eye, active: "border-emerald-500/70 bg-emerald-950/70 text-emerald-300" },
          ] as const).map(({ mode, label, Icon, active }) => {
            const selected = spectrumMode === mode;
            return (
              <button
                key={mode}
                type="button"
                aria-pressed={selected}
                onClick={() => {
                  if (!selected) onSpectrumModeChange(mode);
                }}
                className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-wide transition ${
                  selected ? active : "border-transparent text-slate-400 hover:border-slate-700 hover:text-slate-200"
                }`}
                title={`Switch camera feed to ${label}`}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden xl:inline">{label}</span>
              </button>
            );
          })}
        </div>

        {/* System Online Status Pill */}
        <div className="flex items-center gap-2.5 pl-2">
          <span className="relative flex h-2.5 w-2.5">
            <span className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${
              isSevere ? "bg-red-400" : "bg-emerald-400"
            }`} />
            <span className={`relative inline-flex rounded-full h-2.5 w-2.5 ${
              isSevere ? "bg-red-500" : "bg-emerald-400"
            }`} />
          </span>
          <div className="flex flex-col text-left leading-tight">
            <span className="text-xs font-semibold text-white">
              {isSevere ? "System Alert" : status.ws_connected ? "System Online" : "System Degraded"}
            </span>
            <span className="text-[10px] text-teal-400 font-normal">
              {isSevere ? "Intrusion detected" : status.ws_connected ? `${status.active_cameras} cameras reporting` : "SOC connection unavailable"}
            </span>
          </div>
        </div>

        {/* Notification Bell with Badge */}
        <button
          onClick={() => {
            soundManager.playAck();
            onToggleTriage();
          }}
          className="relative p-2 rounded-xl text-slate-300 hover:text-white hover:bg-[#121c2e] border border-transparent hover:border-[#1a2b44] transition"
          title="Incident Triage & Threat Notifications"
        >
          <Bell className="w-5 h-5 text-slate-300" />
          {incidentCount > 0 && (
            <span className="absolute top-1.5 right-1.5 min-w-[16px] h-4 px-1 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center shadow-[0_0_8px_rgba(239,68,68,0.8)]">
              {incidentCount > 99 ? "99+" : incidentCount}
            </span>
          )}
        </button>

        {/* User Profile Avatar (Sawera Sagheer) */}
        <div className="flex items-center gap-2.5 pl-3 border-l border-[#16243b]">
          <div className="relative w-8 h-8 rounded-full overflow-hidden border border-cyan-400/60 shadow-[0_0_12px_rgba(6,182,212,0.4)] bg-gradient-to-tr from-cyan-600 via-blue-600 to-indigo-600 flex items-center justify-center text-white font-bold text-xs select-none">
            SS
          </div>
          <div className="hidden sm:flex flex-col text-left leading-tight">
            <span className="text-xs font-semibold text-slate-100">
              Sawera Sagheer
            </span>
            <span className="text-[10px] text-cyan-400 font-medium">
              SOC Operator
            </span>
          </div>
        </div>
      </div>
    </header>
  );
};
