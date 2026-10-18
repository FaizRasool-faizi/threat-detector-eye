import React from "react";
import {
  Home,
  Video,
  Search,
  Shield,
  BarChart2,
  FileText,
  Settings,
} from "lucide-react";
import { GridViewMode } from "../types";
import { soundManager } from "../utils/audio";

interface SidebarProps {
  onOpenConfig: () => void;
  onOpenDossier: () => void;
  onOpenGISMap: () => void;
  onOpenAnalytics: () => void;
  onOpenGuide: () => void;
  onOpenDiscovery?: () => void;
  viewMode: GridViewMode;
  onViewModeChange: (mode: GridViewMode) => void;
  onToggleRadio?: () => void;
  isRadioOpen?: boolean;
  hasRadioAlert?: boolean;
  activeNav?: string;
  onSelectNav?: (nav: string) => void;
  onToggleTriage?: () => void;
  incidentCount?: number;
}

export const Sidebar: React.FC<SidebarProps> = ({
  onOpenConfig,
  onOpenAnalytics,
  onOpenGISMap,
  onToggleRadio,
  activeNav = "Home",
  onSelectNav,
  onToggleTriage,
  incidentCount = 0,
}) => {
  const navItems = [
    {
      id: "Home",
      label: "Home",
      icon: Home,
      action: () => onSelectNav?.("Home"),
    },
    {
      id: "Live View",
      label: "Live View",
      icon: Video,
      action: () => onSelectNav?.("Cameras"),
    },
    {
      id: "Investigations",
      label: "Investigations",
      icon: Search,
      action: () => onOpenGISMap(),
    },
    {
      id: "Incidents",
      label: "Incidents",
      icon: Shield,
      action: () => onSelectNav?.("Incidents"),
      badge: incidentCount > 0 ? String(incidentCount) : undefined,
    },
    {
      id: "Analytics",
      label: "Analytics",
      icon: BarChart2,
      action: () => onOpenAnalytics(),
    },
    {
      id: "Reports",
      label: "Reports",
      icon: FileText,
      action: () => onOpenAnalytics(),
    },
    {
      id: "Settings",
      label: "Settings",
      icon: Settings,
      action: () => onOpenConfig(),
    },
  ];

  return (
    <aside className="w-48 lg:w-52 flex-shrink-0 border-r border-[#121c2e] bg-[#070c18] flex flex-col justify-between py-3 z-40 select-none relative overflow-hidden">
      {/* Top Navigation List */}
      <div className="flex flex-col gap-1.5 px-3">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive =
            (activeNav === "Home" && item.id === "Home") ||
            (activeNav === "Cameras" && item.id === "Live View") ||
            activeNav === item.id;

          return (
            <button
              key={item.id}
              onClick={() => {
                soundManager.playAck();
                item.action();
              }}
              className={`relative flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-medium transition-all duration-200 group text-left ${
                isActive
                  ? "bg-gradient-to-r from-cyan-950/80 to-[#0e2a44] text-cyan-300 border border-cyan-500/50 shadow-[0_0_15px_rgba(6,182,212,0.3)]"
                  : "text-slate-400 hover:text-slate-200 hover:bg-[#0c1524] border border-transparent"
              }`}
            >
              <Icon
                className={`w-4 h-4 transition-transform group-hover:scale-105 shrink-0 ${
                  isActive ? "text-cyan-400" : "text-slate-400 group-hover:text-slate-200"
                }`}
              />
              <span className="flex-1 font-medium tracking-wide truncate">
                {item.label}
              </span>
              {item.badge !== undefined && (
                <span className="px-1.5 py-0.2 min-w-[16px] h-4 text-[10px] font-bold rounded-full bg-red-500 text-white flex items-center justify-center shrink-0 shadow-[0_0_8px_rgba(239,68,68,0.7)]">
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Bottom Area: 3D Holographic Globe Contour & Slogan */}
      <div className="relative mt-auto pt-6 px-4 pb-2">
        {/* Globe image background */}
        <div className="relative w-full h-32 rounded-2xl overflow-hidden mb-2 bg-[#091222]/60 border border-[#142642]">
          <img
            src="/assets/sidebar_globe.jpg"
            alt="Global Security"
            className="w-full h-full object-cover opacity-60 mix-blend-screen"
            onError={(e) => {
              e.currentTarget.style.display = "none";
            }}
          />
          {/* Glowing gradient aura */}
          <div className="absolute inset-0 bg-gradient-to-t from-[#070c18] via-transparent to-transparent" />

          {/* Inspirational text */}
          <div className="absolute bottom-3 left-3 flex flex-col text-left leading-tight pointer-events-none">
            <span className="text-[11px] font-semibold text-slate-300">Smarter</span>
            <span className="text-[11px] font-semibold text-slate-300">Safer</span>
            <span className="text-[11px] font-semibold text-cyan-400">Together</span>
          </div>
        </div>

        {/* Footer brand and version */}
        <div className="flex items-center justify-between text-[11px] font-mono px-1">
          <span className="font-bold text-white tracking-wide">Threat Detection Eye</span>
          <span className="text-slate-500 font-semibold">v3.0</span>
        </div>
      </div>
    </aside>
  );
};
