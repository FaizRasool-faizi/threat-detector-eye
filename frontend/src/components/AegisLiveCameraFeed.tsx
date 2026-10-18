import React, { useState } from "react";
import {
  Grid,
  Crosshair,
  LayoutGrid,
  Columns,
  MoreHorizontal,
  Camera as CameraIcon,
  Maximize2,
  Sliders,
  Shield,
  ShieldAlert,
  Zap,
} from "lucide-react";
import { Camera, CameraTelemetry, OverlayToggles, SpectrumMode } from "../types";
import { API_BASE } from "../services/api";
import { soundManager } from "../utils/audio";

interface AegisLiveCameraFeedProps {
  cameras: Camera[];
  telemetries: Record<string, CameraTelemetry>;
  focusedCameraId: string | null;
  onFocusCamera: (cameraId: string) => void;
  onUnfocusCamera: () => void;
  toggles: OverlayToggles;
  spectrumMode: SpectrumMode;
  onStartCamera?: (cameraId: string) => Promise<void> | void;
  onStopCamera?: (cameraId: string) => Promise<void> | void;
  onProbeCamera?: (cameraId: string) => Promise<void> | void;
  onTamperCheck?: (cameraId: string) => Promise<void> | void;
  actionBusyId?: string | null;
  gameMode?: boolean;
  onOpenConfig?: () => void;
}

interface CameraZone {
  id: string;
  name: string;
  tier: "RESTRICTED_CORE" | "STERILE_BUFFER" | "TRANSIT_CORRIDOR" | "EARLY_WARNING";
  points: string; // SVG polygon points e.g. "5,25 35,28 32,95 5,95"
  fill: string;
  stroke: string;
  labelX: string;
  labelY: string;
  isBreached?: boolean;
}

interface CameraTripwire {
  id: string;
  name: string;
  x1: string;
  y1: string;
  x2: string;
  y2: string;
  color: string;
  direction: "INBOUND" | "OUTBOUND" | "BIDIRECTIONAL";
  isTriggered?: boolean;
}

interface DefaultCameraFeedConfig {
  id: string;
  name: string;
  location: string;
  res: string;
  fps: string;
  sampleImg: string;
  zones: CameraZone[];
  tripwires: CameraTripwire[];
  boxes: Array<{
    label: string;
    color: string;
    borderColor: string;
    bgColor: string;
    rect: { top: string; left: string; width: string; height: string };
    tagPos?: "top" | "bottom";
  }>;
}

const DEFAULT_FEED_CONFIGS: Record<string, DefaultCameraFeedConfig> = {
  "cam-01": {
    id: "cam-01",
    name: "CAM-01 Main Plaza (North)",
    location: "Main Plaza (North)",
    res: "1080p",
    fps: "23 FPS",
    sampleImg: "/assets/cam_01.jpg",
    zones: [
      {
        id: "z-01-core",
        name: "RESTRICTED CORE // NO ENTRY",
        tier: "RESTRICTED_CORE",
        points: "2,20 38,24 35,98 2,98",
        fill: "rgba(239, 68, 68, 0.16)",
        stroke: "#ef4444",
        labelX: "5%",
        labelY: "28%",
      },
      {
        id: "z-01-transit",
        name: "TRANSIT CORRIDOR // ALLOWED WALKWAY",
        tier: "TRANSIT_CORRIDOR",
        points: "38,24 88,24 88,98 35,98",
        fill: "rgba(16, 185, 129, 0.09)",
        stroke: "#10b981",
        labelX: "42%",
        labelY: "28%",
      },
    ],
    tripwires: [
      {
        id: "tw-01",
        name: "TRIPWIRE-NORTH [INBOUND]",
        x1: "5%",
        y1: "24%",
        x2: "92%",
        y2: "24%",
        color: "#f59e0b",
        direction: "INBOUND",
      },
    ],
    boxes: [],
  },
  "cam-02": {
    id: "cam-02",
    name: "CAM-02 East Gate",
    location: "East Gate",
    res: "1080p",
    fps: "23 FPS",
    sampleImg: "/assets/cam_02.jpg",
    zones: [
      {
        id: "z-02-sterile",
        name: "STERILE BUFFER // FENCE LINE",
        tier: "STERILE_BUFFER",
        points: "3,8 97,8 97,25 3,25",
        fill: "rgba(245, 158, 11, 0.16)",
        stroke: "#f59e0b",
        labelX: "8%",
        labelY: "18%",
      },
      {
        id: "z-02-transit",
        name: "EAST GATE TRANSIT CORRIDOR",
        tier: "TRANSIT_CORRIDOR",
        points: "28,26 95,26 95,98 22,98",
        fill: "rgba(6, 182, 212, 0.09)",
        stroke: "#06b6d4",
        labelX: "32%",
        labelY: "32%",
      },
    ],
    tripwires: [
      {
        id: "tw-02",
        name: "GATE TRIPWIRE [BIDIRECTIONAL]",
        x1: "26%",
        y1: "65%",
        x2: "92%",
        y2: "65%",
        color: "#06b6d4",
        direction: "BIDIRECTIONAL",
      },
    ],
    boxes: [],
  },
  "cam-03": {
    id: "cam-03",
    name: "CAM-03 West Path",
    location: "West Path",
    res: "1080p",
    fps: "23 FPS",
    sampleImg: "/assets/cam_03.jpg",
    zones: [
      {
        id: "z-03-buffer",
        name: "WEST PERIMETER BUFFER",
        tier: "STERILE_BUFFER",
        points: "2,15 36,15 32,98 2,98",
        fill: "rgba(245, 158, 11, 0.15)",
        stroke: "#f59e0b",
        labelX: "5%",
        labelY: "22%",
      },
      {
        id: "z-03-transit",
        name: "WEST PATH TRANSIT [PUBLIC]",
        tier: "TRANSIT_CORRIDOR",
        points: "36,15 96,15 96,98 32,98",
        fill: "rgba(16, 185, 129, 0.09)",
        stroke: "#10b981",
        labelX: "42%",
        labelY: "22%",
      },
    ],
    tripwires: [
      {
        id: "tw-03",
        name: "TRIPWIRE-WEST [INBOUND]",
        x1: "5%",
        y1: "42%",
        x2: "95%",
        y2: "42%",
        color: "#f59e0b",
        direction: "INBOUND",
      },
    ],
    boxes: [],
  },
  "cam-04": {
    id: "cam-04",
    name: "CAM-04 South Entrance",
    location: "South Entrance",
    res: "1080p",
    fps: "23 FPS",
    sampleImg: "/assets/cam_04.jpg",
    zones: [
      {
        id: "z-04-restricted",
        name: "RESTRICTED CORE // STERILE BUFFER",
        tier: "RESTRICTED_CORE",
        points: "42,42 88,42 88,98 42,98",
        fill: "rgba(239, 68, 68, 0.15)",
        stroke: "#ef4444",
        labelX: "44%",
        labelY: "48%",
        isBreached: false,
      },
      {
        id: "z-04-transit",
        name: "SOUTH APPROACH [CLEAR]",
        tier: "TRANSIT_CORRIDOR",
        points: "2,15 42,15 42,98 2,98",
        fill: "rgba(16, 185, 129, 0.08)",
        stroke: "#10b981",
        labelX: "5%",
        labelY: "22%",
      },
    ],
    tripwires: [
      {
        id: "tw-04",
        name: "PERIMETER TRIPWIRE (South Boundary)",
        x1: "42%",
        y1: "42%",
        x2: "88%",
        y2: "42%",
        color: "#06b6d4",
        direction: "INBOUND",
        isTriggered: false,
      },
    ],
    boxes: [],
  },
};

export const AegisLiveCameraFeed: React.FC<AegisLiveCameraFeedProps> = ({
  cameras,
  telemetries,
  focusedCameraId,
  onFocusCamera,
  onUnfocusCamera,
  toggles,
  onOpenConfig,
  spectrumMode,
}) => {
  const [activeLayout, setActiveLayout] = useState<"grid" | "focus">("grid");
  const [flashingCamId, setFlashingCamId] = useState<string | null>(null);
  const [showZones, setShowZones] = useState<boolean>(true);
  const [showLegend, setShowLegend] = useState<boolean>(true);

  // Take snapshot simulation
  const handleSnapshot = (e: React.MouseEvent, camId: string) => {
    e.stopPropagation();
    soundManager.playCameraShutter();
    setFlashingCamId(camId);
    setTimeout(() => setFlashingCamId(null), 300);
  };

  // Render registry records only; demo tiles are handled by the explicit demo action.
  const feedSlots = cameras.slice(0, 4).map((registeredCam, index) => {
    const slotId = registeredCam.id;
    const cfg = DEFAULT_FEED_CONFIGS[registeredCam.id] || DEFAULT_FEED_CONFIGS[`cam-0${index + 1}`] || DEFAULT_FEED_CONFIGS["cam-01"];
    return {
      slotId,
      // Restore the three visible perimeter areas (restricted red, warning
      // amber, and permitted staff transit) and tripwire overlays.
      cfg: { ...cfg, id: slotId, name: registeredCam.name, location: registeredCam.location || "Unassigned" },
      registeredCam,
      telemetry: telemetries[registeredCam.id],
    };
  });

  // If focus mode is requested
  const focusedSlot = feedSlots.find((s) => s.slotId === focusedCameraId) || feedSlots[0];

  if (feedSlots.length === 0) {
    return (
      <div className="flex flex-col h-full min-h-64 items-center justify-center rounded-3xl border border-cyan-500/25 bg-[#070c18] p-8 text-center text-sm gap-3 shadow-inner">
        <div className="w-9 h-9 rounded-full border-2 border-cyan-500/80 border-t-transparent animate-spin shadow-[0_0_12px_rgba(6,182,212,0.4)]" />
        <span className="font-mono text-cyan-300 font-bold text-xs tracking-wider">CONNECTING TO CAMERA REGISTRY & YOLO PIPELINE...</span>
        <span className="text-[11px] text-slate-500 font-mono">Syncing 4-camera multi-sector optical array with backend gateway</span>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full bg-[#070c18] border border-[#142642] rounded-3xl overflow-hidden shadow-[0_4px_28px_rgba(0,0,0,0.6)]">
      {/* Top Header Bar */}
      <div className="px-5 py-3 border-b border-[#142642] flex items-center justify-between gap-3 bg-[#091222]/80">
        {/* Left: Title & Status */}
        <div className="flex items-center gap-3">
          <h2 className="text-base font-bold text-white tracking-wide font-sans">
            Live AI Feeds
          </h2>
          <span className="flex items-center gap-1.5 text-xs text-slate-300 font-medium">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            <span className="text-slate-400">{cameras.filter((camera) => camera.status === "ONLINE").length} online / {cameras.length} registered · YOLO telemetry</span>
          </span>
        </div>

        {/* Right: Controls & Layout Switcher */}
        <div className="flex items-center gap-2">
          {/* Zones Visibility Toggle Pill */}
          <button
            onClick={() => {
              soundManager.playAck();
              setShowZones((prev) => !prev);
            }}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-semibold transition ${
              showZones
                ? "bg-red-950/60 text-red-300 border border-red-500/60 shadow-[0_0_12px_rgba(239,68,68,0.3)]"
                : "bg-[#091426] text-slate-400 border border-[#172947] hover:text-white"
            }`}
            title="Toggle Restricted & Perimeter Zone Overlays"
          >
            <Shield className="w-3.5 h-3.5" />
            <span>Zones: {showZones ? "ON" : "OFF"}</span>
          </button>

          {/* Grid Button (Active) */}
          <button
            onClick={() => {
              soundManager.playAck();
              setActiveLayout("grid");
              onUnfocusCamera();
            }}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-semibold transition ${
              activeLayout === "grid" && !focusedCameraId
                ? "bg-gradient-to-r from-cyan-600/30 to-blue-600/30 text-cyan-300 border border-cyan-500/60 shadow-[0_0_12px_rgba(6,182,212,0.3)]"
                : "bg-[#091426] text-slate-400 border border-[#172947] hover:text-white"
            }`}
          >
            <Grid className="w-3.5 h-3.5" />
            <span>Grid</span>
          </button>

          {/* Focus Button */}
          <button
            onClick={() => {
              soundManager.playAck();
              if (focusedCameraId) {
                onUnfocusCamera();
                setActiveLayout("grid");
              } else {
                onFocusCamera("cam-04");
                setActiveLayout("focus");
              }
            }}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-semibold transition ${
              activeLayout === "focus" || focusedCameraId
                ? "bg-gradient-to-r from-cyan-600/30 to-blue-600/30 text-cyan-300 border border-cyan-500/60 shadow-[0_0_12px_rgba(6,182,212,0.3)]"
                : "bg-[#091426] text-slate-400 border border-[#172947] hover:text-white"
            }`}
          >
            <Crosshair className="w-3.5 h-3.5" />
            <span>Focus</span>
          </button>

          {/* Icon buttons */}
          <div className="flex items-center gap-1 pl-1">
            <button
              onClick={() => {
                soundManager.playAck();
                setActiveLayout("grid");
                onUnfocusCamera();
              }}
              className="p-1.5 rounded-lg bg-[#091426] border border-[#172947] text-slate-400 hover:text-white transition"
              title="2x2 Grid View"
            >
              <LayoutGrid className="w-3.5 h-3.5" />
            </button>

            <button
              onClick={() => {
                soundManager.playAck();
                onFocusCamera("cam-01");
              }}
              className="p-1.5 rounded-lg bg-[#091426] border border-[#172947] text-slate-400 hover:text-white transition"
              title="Split View"
            >
              <Columns className="w-3.5 h-3.5" />
            </button>

            <button
              onClick={() => {
                soundManager.playAck();
                onOpenConfig?.();
              }}
              className="p-1.5 rounded-lg bg-[#091426] border border-[#172947] text-slate-400 hover:text-white transition"
              title="More Options / Camera Settings"
            >
              <MoreHorizontal className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Clear Tactical Zone Legend Banner (Visible so operator knows which zone is which) */}
      {showLegend && (
        <div className="px-5 py-2 bg-[#050a14] border-b border-[#142642] flex flex-wrap items-center justify-between gap-3 text-[11px] font-mono select-none">
          <div className="flex items-center gap-4 flex-wrap">
            <span className="text-slate-400 font-bold uppercase tracking-wider text-[10px]">
              Security Zones:
            </span>

            {/* Restricted Zone */}
            <div className="flex items-center gap-1.5 px-2 py-0.5 rounded bg-red-950/80 border border-red-500/80 text-red-300 font-bold">
              <span className="w-2 h-2 rounded-sm bg-red-500 shadow-[0_0_6px_rgba(239,68,68,1)] animate-pulse" />
              <span>RESTRICTED ZONE (Zero Tolerance / Sterile Buffer)</span>
            </div>

            {/* Warning Buffer */}
            <div className="flex items-center gap-1.5 px-2 py-0.5 rounded bg-amber-950/80 border border-amber-500/70 text-amber-300 font-bold">
              <span className="w-2 h-2 rounded-sm bg-amber-400 shadow-[0_0_6px_rgba(245,158,11,1)]" />
              <span>WARNING BUFFER (Approach)</span>
            </div>

            {/* Transit Corridor */}
            <div className="flex items-center gap-1.5 px-2 py-0.5 rounded bg-emerald-950/80 border border-emerald-500/70 text-emerald-300 font-bold">
              <span className="w-2 h-2 rounded-sm bg-emerald-400 shadow-[0_0_6px_rgba(16,185,129,1)]" />
              <span>TRANSIT CORRIDOR (Allowed Walkway)</span>
            </div>

            {/* Virtual Tripwire */}
            <div className="flex items-center gap-1.5 px-2 py-0.5 rounded bg-cyan-950/80 border border-cyan-500/70 text-cyan-300 font-bold">
              <Zap className="w-3 h-3 text-cyan-400" />
              <span>VIRTUAL TRIPWIRE (Boundary Sensor)</span>
            </div>
          </div>

          <button
            onClick={() => setShowLegend(false)}
            className="text-[10px] text-slate-500 hover:text-slate-300 uppercase tracking-wider"
          >
            Hide Legend
          </button>
        </div>
      )}

      {/* Main Feeds Container */}
      <div className="p-3 flex-1 flex flex-col min-h-0 overflow-hidden">
        {activeLayout === "focus" && focusedCameraId ? (
          /* Focused Single View */
          <div className="relative w-full h-full min-h-[440px] rounded-2xl overflow-hidden border border-cyan-500/50 shadow-[0_0_25px_rgba(6,182,212,0.25)] flex flex-col bg-black">
            <div className="absolute top-0 left-0 right-0 p-3 bg-gradient-to-b from-black/80 to-transparent flex items-center justify-between z-20">
              <div className="flex items-center gap-2">
                <span className="font-bold text-white text-xs font-mono">
                  {focusedSlot.cfg.name}
                </span>
                <span className="px-2 py-0.5 rounded-full bg-slate-900 border border-slate-700 text-slate-300 text-[10px] font-bold flex items-center gap-1">
                  {focusedSlot.registeredCam.status}
                </span>
              </div>
              <span className="text-[11px] font-mono text-slate-300">
                {focusedSlot.telemetry?.frame_width && focusedSlot.telemetry?.frame_height
                  ? `${focusedSlot.telemetry.frame_width}×${focusedSlot.telemetry.frame_height}`
                  : "Resolution n/a"} | {focusedSlot.telemetry?.fps ? `${focusedSlot.telemetry.fps.toFixed(1)} FPS` : "FPS n/a"}
              </span>
            </div>

            {focusedSlot.registeredCam.is_enabled ? (
              <img
                src={`${API_BASE}/streams/${focusedSlot.registeredCam.id}/live.mjpeg`}
                onError={(e) => {
                  e.currentTarget.style.display = "none";
                }}
                alt={focusedSlot.cfg.name}
                style={{
                  filter:
                    spectrumMode === "FLIR_WHITE"
                      ? "grayscale(100%) contrast(180%) brightness(1.2) invert(1)"
                      : spectrumMode === "NVG_GREEN"
                      ? "sepia(100%) hue-rotate(85deg) saturate(380%) contrast(150%) brightness(1.15)"
                      : "none",
                }}
                className="w-full h-full object-cover"
              />
            ) : null}

            {/* Tactical SVG Zones Overlay for Focused Camera */}
            {showZones && (
              <svg className="absolute inset-0 w-full h-full pointer-events-none z-10" viewBox="0 0 100 100" preserveAspectRatio="none">
                {focusedSlot.cfg.zones.map((zone) => (
                  <g key={zone.id}>
                    <polygon
                      points={zone.points}
                      fill={zone.fill}
                      stroke={zone.stroke}
                      strokeWidth="1.2"
                      strokeDasharray={zone.tier === "STERILE_BUFFER" ? "3,2" : undefined}
                      className={zone.isBreached ? "animate-pulse" : ""}
                    />
                  </g>
                ))}

                {/* Tripwire Lines */}
                {focusedSlot.cfg.tripwires.map((tw) => (
                  <line
                    key={tw.id}
                    x1={tw.x1}
                    y1={tw.y1}
                    x2={tw.x2}
                    y2={tw.y2}
                    stroke={tw.color}
                    strokeWidth="1.5"
                    strokeDasharray="4,2"
                    className={tw.isTriggered ? "animate-pulse" : ""}
                  />
                ))}
              </svg>
            )}

            {/* Zone Badges */}
            {showZones &&
              focusedSlot.cfg.zones.map((zone) => (
                <div
                  key={zone.id + "-badge"}
                  className="absolute pointer-events-none z-20"
                  style={{ top: zone.labelY, left: zone.labelX }}
                >
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-bold font-mono uppercase tracking-wider border shadow-md flex items-center gap-1 ${
                      zone.tier === "RESTRICTED_CORE"
                        ? "bg-red-950/90 text-red-200 border-red-500 animate-pulse shadow-[0_0_10px_rgba(239,68,68,0.8)]"
                        : zone.tier === "STERILE_BUFFER"
                        ? "bg-amber-950/90 text-amber-200 border-amber-500"
                        : "bg-emerald-950/90 text-emerald-200 border-emerald-500"
                    }`}
                  >
                    <span>{zone.tier === "RESTRICTED_CORE" ? "🛑" : "🛡️"}</span>
                    <span>
                      {zone.tier === "RESTRICTED_CORE" && focusedSlot.telemetry?.red_zone_person_occupied
                        ? "RESTRICTED CORE // PERSON DETECTED"
                        : zone.name}
                    </span>
                  </span>
                </div>
              ))}

            {/* Dynamic AI Detection & Track Bounding boxes */}
            {toggles.bboxes &&
              focusedSlot.telemetry?.tracks?.map((trk: any) => {
                const [x1, y1, x2, y2] = trk.normalized_box || [0, 0, 0, 0];
                const isThreat = trk.is_breach || trk.threat_level === "P0" || trk.threat_level === "P1";
                const borderColor = isThreat ? "#ef4444" : "#06b6d4";
                const bgColor = isThreat ? "#b91c1c" : "#0891b2";
                return (
                  <div
                    key={`focused-trk-${trk.track_id}`}
                    className="absolute pointer-events-none transition-all duration-75"
                    style={{
                      top: `${y1 * 100}%`,
                      left: `${x1 * 100}%`,
                      width: `${Math.max((x2 - x1) * 100, 2)}%`,
                      height: `${Math.max((y2 - y1) * 100, 2)}%`,
                      border: `2px solid ${borderColor}`,
                      boxShadow: `0 0 12px ${borderColor}`,
                    }}
                  >
                    <span
                      className="absolute -top-5 left-0 px-1.5 py-0.2 rounded text-[10px] font-bold text-white uppercase tracking-wider shadow-sm flex items-center gap-1"
                      style={{ backgroundColor: ["gun", "firearm", "knife", "blade", "weapon"].includes(trk.class_name.toLowerCase()) ? "#b91c1c" : bgColor }}
                    >
                      {["gun", "firearm", "knife", "blade", "weapon"].includes(trk.class_name.toLowerCase()) ? (
                        <span>⚔️ WEAPON: {trk.class_name.toUpperCase()} #{trk.track_id}</span>
                      ) : (
                        <span>
                          {trk.class_name} #{trk.track_id}
                          {trk.vehicle_color ? ` [${trk.vehicle_color.toUpperCase()}]` : ""}
                          {trk.license_plate ? ` [${trk.license_plate}]` : ""}
                        </span>
                      )}
                      <span className="opacity-80 text-[8px]">({Math.round((trk.confidence || 0.9) * 100)}%)</span>
                    </span>
                  </div>
                );
              })}

            {/* Static demo fallback bounding boxes */}
            {toggles.bboxes &&
              focusedSlot.cfg.boxes.map((box, bIdx) => (
                <div
                  key={bIdx}
                  className="absolute pointer-events-none transition-all"
                  style={{
                    top: box.rect.top,
                    left: box.rect.left,
                    width: box.rect.width,
                    height: box.rect.height,
                    border: `2px solid ${box.borderColor}`,
                    boxShadow: `0 0 12px ${box.borderColor}`,
                  }}
                >
                  <span
                    className="absolute -top-5 left-0 px-1.5 py-0.2 rounded text-[10px] font-bold text-white uppercase tracking-wider"
                    style={{ backgroundColor: box.bgColor }}
                  >
                    {box.label}
                  </span>
                </div>
              ))}

            {/* Bottom Bar */}
            <div className="absolute bottom-0 left-0 right-0 p-3 bg-gradient-to-t from-black/80 to-transparent flex items-center justify-between z-20">
              <button
                onClick={() => {
                  soundManager.playAck();
                  setActiveLayout("grid");
                  onUnfocusCamera();
                }}
                className="px-3 py-1 rounded-lg bg-black/60 border border-slate-700 text-xs text-white hover:bg-slate-800"
              >
                ← Back to Grid
              </button>
            </div>
            {!focusedSlot.registeredCam.is_enabled && (
              <div className="absolute inset-0 z-30 flex flex-col items-center justify-center gap-2 bg-[#050a13] text-center">
                <CameraIcon className="h-8 w-8 text-slate-500" />
                <span className="text-sm font-semibold text-slate-300">CAMERA OFF</span>
                <span className="text-xs text-slate-500">Video capture and detection are paused</span>
              </div>
            )}
          </div>
        ) : (
          /* Exact 2x2 Grid View with Clear Security Zones */
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 flex-1 h-full min-h-[440px]">
            {feedSlots.map((slot) => {
              const { slotId, cfg, registeredCam } = slot;
              const isFlashing = flashingCamId === slotId;
              const hasAlert = Boolean(slot.telemetry?.breach_active);

              return (
                <div
                  key={slotId}
                  onClick={() => {
                    soundManager.playAck();
                    setActiveLayout("focus");
                    onFocusCamera(slotId);
                  }}
                  className={`group relative rounded-2xl overflow-hidden cursor-pointer transition-all duration-300 flex flex-col bg-black border ${
                    hasAlert
                      ? "border-red-500/80 shadow-[0_0_20px_rgba(239,68,68,0.35)]"
                      : "border-[#142642] hover:border-cyan-500/50 hover:shadow-[0_0_15px_rgba(6,182,212,0.2)]"
                  }`}
                >
                  {/* Visual Snapshot Flash */}
                  {isFlashing && (
                    <div className="absolute inset-0 bg-white z-50 animate-screen-flash pointer-events-none" />
                  )}

                  {/* Top Bar inside Feed */}
                  <div className="absolute top-0 left-0 right-0 px-3 py-2 bg-gradient-to-b from-black/90 via-black/50 to-transparent flex items-center justify-between z-20 text-xs font-mono select-none">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-slate-100 text-[11px] tracking-wide">
                        {cfg.name}
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-emerald-950/80 border border-emerald-500/40 text-emerald-400 text-[9px] font-bold flex items-center gap-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                        {registeredCam.status}
                      </span>
                    </div>

                    <div className="text-[10px] text-slate-300 font-mono">
                      {slot.telemetry?.frame_width && slot.telemetry?.frame_height
                        ? `${slot.telemetry.frame_width}×${slot.telemetry.frame_height}`
                        : "Resolution n/a"} | {slot.telemetry?.fps ? `${slot.telemetry.fps.toFixed(1)} FPS` : "FPS n/a"}
                    </div>
                  </div>

                  {/* Camera Video / High-Res Frame */}
                  <div className="relative w-full h-full flex-1 overflow-hidden">
                    {registeredCam.is_enabled ? (
                      <img
                        src={`${API_BASE}/streams/${registeredCam.id}/live.mjpeg`}
                        onError={(e) => {
                          e.currentTarget.style.display = "none";
                        }}
                        alt={cfg.name}
                        style={{
                          filter:
                            spectrumMode === "FLIR_WHITE"
                              ? "grayscale(100%) contrast(180%) brightness(1.2) invert(1)"
                              : spectrumMode === "NVG_GREEN"
                              ? "sepia(100%) hue-rotate(85deg) saturate(380%) contrast(150%) brightness(1.15)"
                              : "none",
                        }}
                        className="w-full h-full object-cover select-none pointer-events-none"
                      />
                    ) : null}

                    {/* SVG Tactical Zones Overlay */}
                    {showZones && (
                      <svg className="absolute inset-0 w-full h-full pointer-events-none z-10" viewBox="0 0 100 100" preserveAspectRatio="none">
                        {cfg.zones.map((zone) => (
                          <g key={zone.id}>
                            <polygon
                              points={zone.points}
                              fill={zone.fill}
                              stroke={zone.stroke}
                              strokeWidth="1.2"
                              strokeDasharray={zone.tier === "STERILE_BUFFER" ? "3,2" : undefined}
                              className={zone.isBreached ? "animate-pulse" : ""}
                            />
                          </g>
                        ))}

                        {/* Tripwire Line */}
                        {cfg.tripwires.map((tw) => (
                          <g key={tw.id}>
                            <line
                              x1={tw.x1}
                              y1={tw.y1}
                              x2={tw.x2}
                              y2={tw.y2}
                              stroke={tw.color}
                              strokeWidth="1.2"
                              strokeDasharray="4,2"
                              className={tw.isTriggered ? "animate-pulse" : ""}
                            />
                          </g>
                        ))}
                      </svg>
                    )}

                    {/* Zone Names & Labels */}
                    {showZones &&
                      cfg.zones.map((zone) => (
                        <div
                          key={zone.id + "-lbl"}
                          className="absolute pointer-events-none z-20"
                          style={{ top: zone.labelY, left: zone.labelX }}
                        >
                          <span
                            className={`px-1.5 py-0.2 rounded text-[8px] font-bold font-mono uppercase tracking-wider border shadow-md flex items-center gap-1 ${
                              zone.tier === "RESTRICTED_CORE"
                                ? "bg-red-950/90 text-red-200 border-red-500 animate-pulse shadow-[0_0_8px_rgba(239,68,68,0.7)]"
                                : zone.tier === "STERILE_BUFFER"
                                ? "bg-amber-950/90 text-amber-200 border-amber-500"
                                : "bg-emerald-950/90 text-emerald-200 border-emerald-500"
                            }`}
                          >
                            <span>{zone.tier === "RESTRICTED_CORE" ? "🛑" : "🛡️"}</span>
                            <span>{zone.name}</span>
                          </span>
                        </div>
                      ))}

                    {/* Dynamic AI Detection & Track Bounding boxes */}
                    {toggles.bboxes &&
                      slot.telemetry?.tracks?.map((trk: any) => {
                        const [x1, y1, x2, y2] = trk.normalized_box || [0, 0, 0, 0];
                        const isThreat = trk.is_breach || trk.threat_level === "P0" || trk.threat_level === "P1";
                        const borderColor = isThreat ? "#ef4444" : "#06b6d4";
                        const bgColor = isThreat ? "#b91c1c" : "#0891b2";
                        return (
                          <div
                            key={`grid-${slotId}-trk-${trk.track_id}`}
                            className="absolute pointer-events-none transition-all duration-75"
                            style={{
                              top: `${y1 * 100}%`,
                              left: `${x1 * 100}%`,
                              width: `${Math.max((x2 - x1) * 100, 2)}%`,
                              height: `${Math.max((y2 - y1) * 100, 2)}%`,
                              border: `2px solid ${borderColor}`,
                              boxShadow: `0 0 10px ${borderColor}`,
                            }}
                          >
                            <span
                              className="absolute -top-4 left-0 px-1 py-0.1 rounded text-[8px] font-bold text-white tracking-wider uppercase leading-tight shadow-sm flex items-center gap-1"
                              style={{ backgroundColor: ["gun", "firearm", "knife", "blade", "weapon"].includes(trk.class_name.toLowerCase()) ? "#b91c1c" : bgColor }}
                            >
                              {["gun", "firearm", "knife", "blade", "weapon"].includes(trk.class_name.toLowerCase()) ? (
                                <span>⚔️ WEAPON: {trk.class_name.toUpperCase()}</span>
                              ) : (
                                <span>
                                  {trk.class_name} #{trk.track_id}
                                  {trk.vehicle_color ? ` [${trk.vehicle_color.toUpperCase()}]` : ""}
                                  {trk.license_plate ? ` [${trk.license_plate}]` : ""}
                                </span>
                              )}
                              <span className="opacity-80 text-[7px]">({Math.round((trk.confidence || 0.9) * 100)}%)</span>
                            </span>
                          </div>
                        );
                      })}

                    {/* Static demo fallback bounding boxes */}
                    {toggles.bboxes &&
                      cfg.boxes.map((box, bIdx) => (
                        <div
                          key={bIdx}
                          className={`absolute pointer-events-none transition-all ${
                            box.label === "Loitering" ? "animate-pulse" : ""
                          }`}
                          style={{
                            top: box.rect.top,
                            left: box.rect.left,
                            width: box.rect.width,
                            height: box.rect.height,
                            border: `2px solid ${box.borderColor}`,
                            boxShadow: `0 0 10px ${box.borderColor}`,
                          }}
                        >
                          <span
                            className="absolute -top-4 left-0 px-1 py-0.1 rounded text-[9px] font-bold text-white tracking-wider uppercase leading-tight shadow-sm"
                            style={{ backgroundColor: box.bgColor }}
                          >
                            {box.label}
                          </span>
                        </div>
                      ))}
                  </div>

                  {/* Bottom Controls Bar inside Feed */}
                  <div className="absolute bottom-0 left-0 right-0 px-3 py-2 bg-gradient-to-t from-black/90 via-black/50 to-transparent flex items-center justify-between z-20 text-slate-300">
                    {/* Left Quick Action Icons */}
                    <div className="flex items-center gap-2">
                      <button
                        onClick={(e) => handleSnapshot(e, slotId)}
                        className="p-1 rounded bg-black/40 hover:bg-slate-800 text-slate-300 hover:text-white transition"
                        title="Snapshot"
                      >
                        <CameraIcon className="w-3.5 h-3.5" />
                      </button>

                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          soundManager.playAck();
                          onFocusCamera(slotId);
                        }}
                        className="p-1 rounded bg-black/40 hover:bg-slate-800 text-slate-300 hover:text-white transition"
                        title="Crosshair Focus"
                      >
                        <Crosshair className="w-3.5 h-3.5" />
                      </button>

                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          soundManager.playAck();
                          onOpenConfig?.();
                        }}
                        className="p-1 rounded bg-black/40 hover:bg-slate-800 text-slate-300 hover:text-white transition"
                        title="Camera Settings"
                      >
                        <Sliders className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    {/* Right Maximize Icon */}
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        soundManager.playAck();
                        onFocusCamera(slotId);
                      }}
                      className="p-1 rounded bg-black/40 hover:bg-slate-800 text-slate-300 hover:text-white transition"
                      title="Expand to Full"
                    >
                      <Maximize2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  {!registeredCam.is_enabled && (
                    <div className="absolute inset-0 z-30 flex flex-col items-center justify-center gap-2 bg-[#050a13] text-center pointer-events-none">
                      <CameraIcon className="h-7 w-7 text-slate-500" />
                      <span className="text-xs font-semibold text-slate-300">CAMERA OFF</span>
                      <span className="text-[10px] text-slate-500">Video capture and detection are paused</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
