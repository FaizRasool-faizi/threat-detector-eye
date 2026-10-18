import React from "react";
import { EntityCounts } from "../types";
import { soundManager } from "../utils/audio";

interface TacticalCounterBarProps {
  counts: EntityCounts;
  currentVideoSource: "sample" | "unknown";
  onSwitchVideoSource: (source: "sample" | "unknown") => void;
  onSimulateRedBoxBreach: () => void;
  onSimulateWeapon: () => void;
  onSimulateVehicle: () => void;
  onStandDown: () => void;
  hasActiveBreach: boolean;
  activeAlarmType?: string | null;
}

export const TacticalCounterBar: React.FC<TacticalCounterBarProps> = ({
  counts,
  currentVideoSource,
  onSwitchVideoSource,
  onSimulateRedBoxBreach,
  onSimulateWeapon,
  onSimulateVehicle,
  onStandDown,
  hasActiveBreach,
  activeAlarmType,
}) => {
  return (
    <div className="mx-4 lg:mx-5 mb-3 p-2.5 rounded-lg bg-slate-900/90 border border-slate-800 shadow-xl backdrop-blur-md flex flex-wrap items-center justify-between gap-3 text-xs font-mono">
      {/* 1. Tactical Entity HUD Counters */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider px-2 py-1 bg-slate-800/80 rounded border border-slate-700/60">
          🎯 AI ENTITY COUNTERS
        </span>

        {/* Persons Count */}
        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-slate-950/80 border border-cyan-500/30 text-cyan-300">
          <span className="text-sm">👥</span>
          <span className="font-semibold text-slate-400">PERSONS:</span>
          <span className="text-cyan-400 font-bold text-sm tracking-widest">{counts.persons}</span>
        </div>

        {/* Vehicles Count */}
        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-slate-950/80 border border-amber-500/30 text-amber-300">
          <span className="text-sm">🚗</span>
          <span className="font-semibold text-slate-400">VEHICLES:</span>
          <span className="text-amber-400 font-bold text-sm tracking-widest">{counts.vehicles}</span>
        </div>

        {/* Weapons Detected Count */}
        <div
          className={`flex items-center gap-1.5 px-2.5 py-1 rounded border transition-all ${
            counts.weapons > 0
              ? "bg-rose-950/90 border-rose-500 text-rose-300 shadow-[0_0_12px_rgba(244,63,94,0.4)] animate-pulse"
              : "bg-slate-950/80 border-slate-800 text-slate-400"
          }`}
        >
          <span className="text-sm">⚔️</span>
          <span className="font-semibold text-slate-400">WEAPONS (GUN/KNIFE):</span>
          <span
            className={`font-bold text-sm tracking-widest ${
              counts.weapons > 0 ? "text-rose-400" : "text-slate-500"
            }`}
          >
            {counts.weapons > 0 ? `🚨 ${counts.weapons} LETHAL` : "0 CLEAR"}
          </span>
        </div>

        {/* Red Box Zone Breaches */}
        <div
          className={`flex items-center gap-1.5 px-2.5 py-1 rounded border transition-all ${
            counts.breaches > 0 || hasActiveBreach
              ? "bg-red-950/90 border-red-500 text-red-300 shadow-[0_0_12px_rgba(239,68,68,0.4)] animate-pulse"
              : "bg-slate-950/80 border-slate-800 text-slate-400"
          }`}
        >
          <span className="text-sm">🚨</span>
          <span className="font-semibold text-slate-400">RED BOX INTRUSIONS:</span>
          <span
            className={`font-bold text-sm tracking-widest ${
              counts.breaches > 0 || hasActiveBreach ? "text-red-400" : "text-slate-500"
            }`}
          >
            {counts.breaches > 0 || hasActiveBreach ? "P0 ACTIVE" : "0 NOMINAL"}
          </span>
        </div>
      </div>

      {/* 2. Video Source Switcher & Interactive Test Triggers */}
      <div className="flex flex-wrap items-center gap-2">
        {/* Switch Video Source */}
        <div className="flex items-center gap-1 bg-slate-950 p-1 rounded border border-slate-700">
          <span className="text-[10px] text-slate-400 px-1 font-bold">SOURCE:</span>
          <button
            onClick={() => {
              soundManager.playAck();
              onSwitchVideoSource("sample");
            }}
            className={`px-2 py-0.5 rounded text-[11px] transition-all font-semibold ${
              currentVideoSource === "sample"
                ? "bg-cyan-600 text-white shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            📹 FACILITY PERIMETER
          </button>
          <button
            onClick={() => {
              soundManager.playAck();
              onSwitchVideoSource("unknown");
            }}
            className={`px-2 py-0.5 rounded text-[11px] transition-all font-semibold ${
              currentVideoSource === "unknown"
                ? "bg-emerald-600 text-white shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            🎯 UNKNOWN TEST VIDEO
          </button>
        </div>

        {/* Test Red Box Intrusion */}
        <button
          onClick={() => {
            soundManager.playCriticalAlarm();
            onSimulateRedBoxBreach();
          }}
          className="px-2.5 py-1 rounded bg-red-600/90 hover:bg-red-500 text-white font-bold text-[11px] flex items-center gap-1.5 shadow-[0_0_8px_rgba(239,68,68,0.5)] transition-all cursor-pointer"
          title="Simulate subject crossing into the red restricted box (Zone A)"
        >
          <span>🛑</span> TEST RED BOX
        </button>

        {/* Test Weapon Detection */}
        <button
          onClick={() => {
            soundManager.playTargetLock();
            onSimulateWeapon();
          }}
          className="px-2.5 py-1 rounded bg-rose-700/90 hover:bg-rose-600 text-white font-bold text-[11px] flex items-center gap-1.5 shadow-[0_0_8px_rgba(190,18,60,0.5)] transition-all cursor-pointer"
          title="Simulate knife or gun detection with tactical weapon lock"
        >
          <span>⚔️</span> TEST WEAPON
        </button>

        {/* Test Vehicle Detection */}
        <button
          onClick={() => {
            soundManager.playAck();
            onSimulateVehicle();
          }}
          className="px-2.5 py-1 rounded bg-amber-600/90 hover:bg-amber-500 text-white font-bold text-[11px] flex items-center gap-1.5 shadow-[0_0_8px_rgba(217,119,6,0.5)] transition-all cursor-pointer"
          title="Simulate vehicle detection and velocity tracking"
        >
          <span>🚗</span> TEST VEHICLE
        </button>

        {/* Stand Down */}
        {(hasActiveBreach || counts.breaches > 0 || counts.weapons > 0) && (
          <button
            onClick={() => {
              soundManager.playAck();
              onStandDown();
            }}
            className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-emerald-400 border border-emerald-500/40 font-bold text-[11px] transition-all cursor-pointer"
          >
            ✅ STAND DOWN
          </button>
        )}
      </div>
    </div>
  );
};
