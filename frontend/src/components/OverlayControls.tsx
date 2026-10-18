import React from "react";
import { Eye, Box, ArrowUpRight, Shield, Slash, Tag, SlidersHorizontal } from "lucide-react";
import { OverlayToggles } from "../types";
import { soundManager } from "../utils/audio";

interface OverlayControlsProps {
  toggles: OverlayToggles;
  onChange: (key: keyof OverlayToggles) => void;
}

export const OverlayControls: React.FC<OverlayControlsProps> = ({
  toggles,
  onChange,
}) => {
  const handleToggle = (key: keyof OverlayToggles) => {
    soundManager.playAck();
    onChange(key);
  };

  return (
    <div className="flex items-center gap-1.5 p-1.5 rounded-xl bg-ink-950/90 border border-cyan-500/40 backdrop-blur-xl shadow-[0_10px_35px_rgba(0,0,0,0.85)] text-xs font-mono select-none">
      <div className="flex items-center gap-1.5 px-2.5 text-slate-400 border-r border-ink-800 text-[11px] font-bold">
        <SlidersHorizontal className="w-3.5 h-3.5 text-cyan-400 animate-pulse" />
        <span className="hidden sm:inline text-cyan-300">HUD LAYERS</span>
      </div>

      {/* Bounding Boxes */}
      <button
        onClick={() => handleToggle("bboxes")}
        onMouseEnter={() => soundManager.playHover()}
        className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg transition-all ${
          toggles.bboxes
            ? "bg-cyan-950/80 border border-cyan-400 text-cyan-300 shadow-[0_0_10px_rgba(6,182,212,0.35)] font-bold"
            : "text-slate-500 hover:text-slate-300 hover:bg-ink-850"
        }`}
        title="Toggle AI Bounding Box Detects"
      >
        <Box className="w-3 h-3" />
        <span>BBOX</span>
      </button>

      {/* Velocity Vectors */}
      <button
        onClick={() => handleToggle("vectors")}
        onMouseEnter={() => soundManager.playHover()}
        className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg transition-all ${
          toggles.vectors
            ? "bg-cyan-950/80 border border-cyan-400 text-cyan-300 shadow-[0_0_10px_rgba(6,182,212,0.35)] font-bold"
            : "text-slate-500 hover:text-slate-300 hover:bg-ink-850"
        }`}
        title="Toggle Velocity Direction Vectors"
      >
        <ArrowUpRight className="w-3 h-3" />
        <span>VECTORS</span>
      </button>

      {/* Perimeter Zones */}
      <button
        onClick={() => handleToggle("zones")}
        onMouseEnter={() => soundManager.playHover()}
        className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg transition-all ${
          toggles.zones
            ? "bg-emerald-950/80 border border-emerald-400 text-emerald-300 shadow-[0_0_10px_rgba(16,185,129,0.35)] font-bold"
            : "text-slate-500 hover:text-slate-300 hover:bg-ink-850"
        }`}
        title="Toggle Monitored Security Zones"
      >
        <Shield className="w-3 h-3" />
        <span>ZONES</span>
      </button>

      {/* Tripwire Lines */}
      <button
        onClick={() => handleToggle("tripwires")}
        onMouseEnter={() => soundManager.playHover()}
        className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg transition-all ${
          toggles.tripwires
            ? "bg-amber-950/80 border border-amber-400 text-amber-300 shadow-[0_0_10px_rgba(245,158,11,0.35)] font-bold"
            : "text-slate-500 hover:text-slate-300 hover:bg-ink-850"
        }`}
        title="Toggle Virtual Laser Tripwires"
      >
        <Slash className="w-3 h-3" />
        <span>WIRES</span>
      </button>

      {/* Threat Labels */}
      <button
        onClick={() => handleToggle("labels")}
        onMouseEnter={() => soundManager.playHover()}
        className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg transition-all ${
          toggles.labels
            ? "bg-violet-950/80 border border-violet-400 text-violet-300 shadow-[0_0_10px_rgba(139,92,246,0.35)] font-bold"
            : "text-slate-500 hover:text-slate-300 hover:bg-ink-850"
        }`}
        title="Toggle Classification Labels"
      >
        <Tag className="w-3 h-3" />
        <span>TAGS</span>
      </button>

      {/* Full HUD Toggle */}
      <button
        onClick={() => handleToggle("hud")}
        onMouseEnter={() => soundManager.playHover()}
        className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg transition-all ${
          toggles.hud
            ? "bg-slate-800 text-slate-100 border border-slate-600 shadow-[0_0_10px_rgba(255,255,255,0.2)] font-bold"
            : "text-slate-500 hover:text-slate-300 hover:bg-ink-850"
        }`}
        title="Toggle HUD Telemetry Overlay"
      >
        <Eye className="w-3 h-3" />
        <span>HUD</span>
      </button>
    </div>
  );
};

