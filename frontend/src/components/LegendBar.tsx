import React from "react";
import { Info, HelpCircle, Shield, Slash, Crosshair, Box } from "lucide-react";
import { soundManager } from "../utils/audio";

interface LegendBarProps {
  onOpenGuide: () => void;
}

export const LegendBar: React.FC<LegendBarProps> = ({ onOpenGuide }) => {
  return (
    <div className="mx-4 lg:mx-5 mb-2 px-4 py-1.5 rounded-xl bg-ink-900/80 border border-ink-700/70 backdrop-blur-md flex flex-wrap items-center justify-between gap-3 text-xs font-mono select-none shadow-sm">
      {/* Legend Items */}
      <div className="flex flex-wrap items-center gap-3.5 text-slate-300">
        <span className="flex items-center gap-1.5 text-slate-400 font-bold uppercase tracking-wider text-[10px]">
          <Info className="w-3.5 h-3.5 text-cyan-400" />
          HUD LEGEND:
        </span>

        {/* Red Zone */}
        <div className="flex items-center gap-1.5" title="Restricted Zone: Entry triggers immediate P0 Security Alarm">
          <span className="w-2.5 h-2.5 rounded-sm bg-red-500/40 border border-red-500 shadow-[0_0_8px_#ef4444]"></span>
          <span className="text-red-400 font-bold text-[11px]">ZONE A [RESTRICTED]</span>
        </div>

        <span className="text-ink-700 hidden sm:inline">•</span>

        {/* Green Zone */}
        <div className="flex items-center gap-1.5" title="Transit Corridor: Permitted walkway for normal foot traffic">
          <span className="w-2.5 h-2.5 rounded-sm bg-emerald-500/40 border border-emerald-500 shadow-[0_0_8px_#10b981]"></span>
          <span className="text-emerald-400 font-bold text-[11px]">ZONE B [TRANSIT]</span>
        </div>

        <span className="text-ink-700 hidden sm:inline">•</span>

        {/* Yellow Tripwire */}
        <div className="flex items-center gap-1.5" title="Virtual Laser Tripwire: Crossing line triggers breach alarm">
          <span className="w-3.5 border-b-2 border-dashed border-amber-400 shadow-[0_0_6px_#f59e0b]"></span>
          <span className="text-amber-400 font-bold text-[11px]">TRIPWIRE #1 [LASER]</span>
        </div>

        <span className="text-ink-700 hidden sm:inline">•</span>

        {/* Blue Bounding Box */}
        <div className="flex items-center gap-1.5" title="AI Track Box: Real-time person detection and motion vector">
          <span className="w-2.5 h-3 border border-cyan-400 rounded-sm shadow-[0_0_6px_#06b6d4]"></span>
          <span className="text-cyan-400 font-bold text-[11px]">AI TARGET LOCK</span>
        </div>
      </div>

      {/* Quick Guide Trigger */}
      <button
        onClick={() => {
          soundManager.playAck();
          onOpenGuide();
        }}
        onMouseEnter={() => soundManager.playHover()}
        className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-cyan-950/70 hover:bg-cyan-900/80 border border-cyan-500/50 text-cyan-300 font-mono text-xs font-bold transition hover:shadow-[0_0_12px_rgba(6,182,212,0.4)]"
      >
        <HelpCircle className="w-3.5 h-3.5 text-cyan-400" />
        <span>OPERATOR GUIDE</span>
      </button>
    </div>
  );
};

