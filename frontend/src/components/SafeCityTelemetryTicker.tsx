import React, { useState, useEffect } from "react";
import { Cpu, ShieldCheck, Activity, Radio, Wifi, Zap, Globe2 } from "lucide-react";

export const SafeCityTelemetryTicker: React.FC = () => {
  return (
    <div className="bg-ink-950/95 border-b border-ink-800/80 px-4 py-1 flex items-center justify-between text-[10px] font-mono text-slate-400 select-none overflow-x-auto gap-4 shadow-sm">
      {/* Left side telemetry badges */}
      <div className="flex items-center gap-5 shrink-0">
        <div className="flex items-center gap-1.5 text-cyan-400">
          <Cpu className="w-3 h-3 text-cyan-400 animate-pulse" />
          <span className="text-slate-500">NEURAL ENGINE:</span>
          <span className="font-bold">YOLO11n (CUDA / PyTorch)</span>
        </div>

        <div className="hidden md:flex items-center gap-1.5 text-emerald-400">
          <ShieldCheck className="w-3 h-3 text-emerald-400" />
          <span className="text-slate-500">PERIMETER GRID:</span>
          <span className="font-bold">4.2 KM (100% SECURE)</span>
        </div>

        <div className="hidden lg:flex items-center gap-1.5 text-indigo-400">
          <Activity className="w-3 h-3 text-indigo-400" />
          <span className="text-slate-500">THROUGHPUT:</span>
          <span className="font-bold">48.0 MB/s</span>
        </div>

        <div className="hidden xl:flex items-center gap-1.5 text-slate-400">
          <Globe2 className="w-3 h-3 text-cyan-400" />
          <span className="text-slate-500">GPS GRID:</span>
          <span className="font-bold text-slate-300">33°41'04"N 73°02'52"E</span>
        </div>
      </div>

      {/* Right side live status */}
      <div className="flex items-center gap-4 shrink-0">
        <div className="flex items-center gap-1.5 text-amber-400">
          <Zap className="w-3 h-3 text-amber-400" />
          <span className="text-slate-500">SUPPRESSION:</span>
          <span className="font-bold">99.4% ANTI-FALSE ALARM</span>
        </div>

        <div className="flex items-center gap-1.5 text-slate-300">
          <Radio className="w-3 h-3 text-red-400 animate-pulse" />
          <span className="text-slate-500">COMMS:</span>
          <span className="font-bold text-red-400">MIL-STD-188 // AES-256</span>
        </div>
      </div>
    </div>
  );
};

