import React, { useState, useEffect } from "react";
import { Video, Users, Car, Radio, HeartPulse, MapPin, Sun } from "lucide-react";

interface AegisKpiBarProps {
  activeCameras: number;
  totalCameras: number;
  persons: number;
  vehicles: number;
  sensorCount?: number;
  healthPercent?: number;
}

export const AegisKpiBar: React.FC<AegisKpiBarProps> = ({
  activeCameras,
  totalCameras,
  persons,
  vehicles,
  sensorCount = 8,
  healthPercent = 98,
}) => {
  const cameraAvailability = totalCameras === 0
    ? "No cameras"
    : activeCameras === totalCameras
    ? "All online"
    : "Attention required";
  const cameraStatusClass = activeCameras === totalCameras && totalCameras > 0
    ? "text-emerald-400"
    : "text-amber-400";
  const [currentTimeStr, setCurrentTimeStr] = useState("15:28:25");
  const [currentDateStr, setCurrentDateStr] = useState("Apr 16, 2025");

  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      const monthNames = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
      ];
      const m = monthNames[now.getMonth()];
      const d = now.getDate();
      const y = now.getFullYear();
      setCurrentDateStr(`${m} ${d}, ${y}`);

      const hh = String(now.getHours()).padStart(2, "0");
      const mm = String(now.getMinutes()).padStart(2, "0");
      const ss = String(now.getSeconds()).padStart(2, "0");
      setCurrentTimeStr(`${hh}:${mm}:${ss}`);
    };

    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="flex flex-col 2xl:flex-row items-stretch justify-between gap-4 w-full">
      {/* 1. Left Command Center Title */}
      <div className="flex flex-col justify-center shrink-0 min-w-[240px]">
        <h1 className="text-2xl font-bold text-white tracking-tight font-sans">
          Command Center
        </h1>
        <p className="text-xs text-slate-400 font-normal mt-0.5">
          Real-time AI surveillance. Faster decisions. Safer communities.
        </p>
      </div>

      {/* 2. Middle 5 KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-5 gap-2.5 flex-1 max-w-4xl">
        {/* Card 1: Active Cameras */}
        <div className="p-3 rounded-2xl bg-[#091222]/90 border border-[#142642] flex items-center gap-3 shadow-[0_4px_20px_rgba(0,0,0,0.3)] hover:border-cyan-500/40 transition">
          <div className="w-10 h-10 rounded-xl bg-cyan-950/60 text-cyan-400 border border-cyan-500/30 flex items-center justify-center shrink-0 shadow-[0_0_10px_rgba(6,182,212,0.2)]">
            <Video className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] text-slate-400 font-medium truncate">
              Active Cameras
            </div>
            <div className="text-base font-bold text-white font-mono leading-tight mt-0.5">
              {activeCameras} / {totalCameras}
            </div>
            <div className={`text-[10px] ${cameraStatusClass} font-medium flex items-center gap-1 mt-0.5`}>
              <span className={`w-1.5 h-1.5 rounded-full ${activeCameras === totalCameras && totalCameras > 0 ? "bg-emerald-400 animate-pulse" : "bg-amber-400"}`} />
              <span>{cameraAvailability}</span>
            </div>
          </div>
        </div>

        {/* Card 2: Personnel */}
        <div className="p-3 rounded-2xl bg-[#091222]/90 border border-[#142642] flex items-center gap-3 shadow-[0_4px_20px_rgba(0,0,0,0.3)] hover:border-cyan-500/40 transition">
          <div className="w-10 h-10 rounded-xl bg-cyan-950/60 text-cyan-400 border border-cyan-500/30 flex items-center justify-center shrink-0 shadow-[0_0_10px_rgba(6,182,212,0.2)]">
            <Users className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] text-slate-400 font-medium truncate">
              Personnel
            </div>
            <div className="text-base font-bold text-white font-mono leading-tight mt-0.5">
              {persons}
            </div>
            {persons > 0 ? (
              <div className="text-[10px] text-emerald-400 font-semibold flex items-center gap-1 mt-0.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                <span>Live Detected</span>
              </div>
            ) : (
              <div className="text-[10px] text-slate-400 font-medium mt-0.5">
                <span>None in frame</span>
              </div>
            )}
          </div>
        </div>

        {/* Card 3: Vehicles */}
        <div className="p-3 rounded-2xl bg-[#091222]/90 border border-[#142642] flex items-center gap-3 shadow-[0_4px_20px_rgba(0,0,0,0.3)] hover:border-cyan-500/40 transition">
          <div className="w-10 h-10 rounded-xl bg-cyan-950/60 text-cyan-400 border border-cyan-500/30 flex items-center justify-center shrink-0 shadow-[0_0_10px_rgba(6,182,212,0.2)]">
            <Car className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] text-slate-400 font-medium truncate">
              Vehicles
            </div>
            <div className="text-base font-bold text-white font-mono leading-tight mt-0.5">
              {vehicles}
            </div>
            {vehicles > 0 ? (
              <div className="text-[10px] text-cyan-400 font-semibold flex items-center gap-1 mt-0.5">
                <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                <span>Live Detected</span>
              </div>
            ) : (
              <div className="text-[10px] text-slate-400 font-medium mt-0.5">
                <span>None in frame</span>
              </div>
            )}
          </div>
        </div>

        {/* Card 4: Sensors */}
        <div className="p-3 rounded-2xl bg-[#091222]/90 border border-[#142642] flex items-center gap-3 shadow-[0_4px_20px_rgba(0,0,0,0.3)] hover:border-cyan-500/40 transition">
          <div className="w-10 h-10 rounded-xl bg-cyan-950/60 text-cyan-400 border border-cyan-500/30 flex items-center justify-center shrink-0 shadow-[0_0_10px_rgba(6,182,212,0.2)]">
            <Radio className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] text-slate-400 font-medium truncate">
              Sensor Feeds
            </div>
            <div className="text-base font-bold text-white font-mono leading-tight mt-0.5">
              {sensorCount}
            </div>
            <div className={`text-[10px] ${sensorCount > 0 ? "text-emerald-400" : "text-amber-400"} font-medium flex items-center gap-1 mt-0.5`}>
              <span className={`w-1.5 h-1.5 rounded-full ${sensorCount > 0 ? "bg-emerald-400 animate-pulse" : "bg-amber-400"}`} />
              <span>{sensorCount > 0 ? "Reporting" : "No live telemetry"}</span>
            </div>
          </div>
        </div>

        {/* Card 5: System Health */}
        <div className="p-3 rounded-2xl bg-[#091222]/90 border border-[#142642] flex items-center gap-3 shadow-[0_4px_20px_rgba(0,0,0,0.3)] col-span-2 sm:col-span-1 hover:border-cyan-500/40 transition">
          <div className="w-10 h-10 rounded-xl bg-cyan-950/60 text-cyan-400 border border-cyan-500/30 flex items-center justify-center shrink-0 shadow-[0_0_10px_rgba(6,182,212,0.2)]">
            <HeartPulse className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] text-slate-400 font-medium truncate">
              Camera Availability
            </div>
            <div className="text-base font-bold text-white font-mono leading-tight mt-0.5">
              {healthPercent}%
            </div>
            <div className={`text-[10px] ${cameraStatusClass} font-medium flex items-center gap-1 mt-0.5`}>
              <span className={`w-1.5 h-1.5 rounded-full ${activeCameras === totalCameras && totalCameras > 0 ? "bg-emerald-400 animate-pulse" : "bg-amber-400"}`} />
              <span>{cameraAvailability}</span>
            </div>
          </div>
        </div>
      </div>

      {/* 3. Right Holographic City Twin & Time/Weather Widget */}
      <div className="relative rounded-2xl bg-[#091222]/90 border border-[#142642] px-4 py-2.5 flex items-center justify-between gap-6 shadow-[0_4px_20px_rgba(0,0,0,0.3)] overflow-hidden shrink-0 min-w-[240px]">
        {/* Hologram City Background Graphic */}
        <div className="absolute right-0 top-0 bottom-0 w-32 opacity-40 pointer-events-none mix-blend-screen overflow-hidden">
          <img
            src="/assets/city_hologram.jpg"
            alt="Campus Hologram"
            className="w-full h-full object-cover"
            onError={(e) => {
              e.currentTarget.style.display = "none";
            }}
          />
        </div>

        {/* Date and Clock */}
        <div className="relative z-10 flex flex-col">
          <span className="text-[11px] font-medium text-slate-400">
            {currentDateStr}
          </span>
          <span className="text-base font-bold text-white font-mono tracking-wider">
            {currentTimeStr}
          </span>
        </div>

        {/* Location & Weather */}
        <div className="relative z-10 flex flex-col items-end text-right">
          <div className="flex items-center gap-1 text-[11px] text-slate-300 font-medium">
            <MapPin className="w-3 h-3 text-cyan-400" />
            <span>Park Campus</span>
          </div>
          <div className="flex items-center gap-1 text-[11px] text-amber-400 font-medium mt-0.5">
            <Sun className="w-3 h-3 text-amber-400" />
            <span>22°C Clear</span>
          </div>
        </div>
      </div>
    </div>
  );
};
