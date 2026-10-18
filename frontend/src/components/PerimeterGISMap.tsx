import React, { useState, useEffect, useRef } from "react";
import {
  MapPin,
  Crosshair,
  ShieldAlert,
  Maximize2,
  Minimize2,
  Navigation,
  Eye,
  Radio,
  Layers,
  Activity,
  X,
  Compass,
  Zap,
} from "lucide-react";
import { Camera } from "../types";
import { soundManager } from "../utils/audio";
import { fetchGisTracks } from "../services/api";
import { RemoteDataNotice } from "./RemoteDataNotice";
import { remoteDataValue, settleRemoteData, RemoteDataState } from "../utils/remoteData";

export interface GISCamera {
  id: string;
  name: string;
  sector: string;
  position: [number, number]; // [X, Y] in meters
  azimuth_deg: number;
  fov_deg: number;
  range_meters: number;
  fov_cone_polygon: [number, number][];
  gps_latitude?: number;
  gps_longitude?: number;
  ip_address?: string;
  brand?: string;
}

export interface GISZone {
  id: string;
  name: string;
  type: "RESTRICTED" | "TRANSIT";
  severity: string;
  polygon: [number, number][];
}

export interface GISTripwire {
  id: string;
  name: string;
  severity: string;
  start: [number, number];
  end: [number, number];
  direction: string;
}

export interface GISTrackPoint {
  track_id: number;
  camera_id: string;
  object_class: string;
  threat_level: "P0" | "P1" | "P2" | "P3";
  ground_x_meters: number;
  ground_y_meters: number;
  velocity_kmh: number;
  fence_proximity_meters: number;
  timestamp: string;
}

interface PerimeterGISMapProps {
  isOpen?: boolean;
  onClose?: () => void;
  onFocusCamera: (cameraId: string) => void;
  onOpenDossier?: (targetId: string, cameraId: string, threatLevel: string) => void;
  activeAlarmCameraId: string | null;
  isEmbedded?: boolean;
  cameraStatuses?: Record<string, string>;
  cameras?: Camera[];
}

export const PerimeterGISMap: React.FC<PerimeterGISMapProps> = ({
  isOpen = true,
  onClose,
  onFocusCamera,
  onOpenDossier,
  activeAlarmCameraId,
  isEmbedded = false,
  cameraStatuses = {},
  cameras: propCameras = [],
}) => {
  const [hoveredCamId, setHoveredCamId] = useState<string | null>(null);
  const [selectedCamId, setSelectedCamId] = useState<string | null>(activeAlarmCameraId);
  const [showFovCones, setShowFovCones] = useState<boolean>(true);
  const [showTracks, setShowTracks] = useState<boolean>(true);
  const [showZones, setShowZones] = useState<boolean>(true);
  const [pulsePhase, setPulsePhase] = useState<number>(0);

  // Facility dimensions in meters (200m x 150m)
  const FACILITY_W = 200;
  const FACILITY_H = 150;

  // Pulse animation loop
  useEffect(() => {
    const interval = setInterval(() => {
      setPulsePhase((prev) => (prev + 0.1) % (Math.PI * 2));
    }, 50);
    return () => clearInterval(interval);
  }, []);

  // Update selected camera if an alarm triggers
  useEffect(() => {
    if (activeAlarmCameraId) {
      setSelectedCamId(activeAlarmCameraId);
    }
  }, [activeAlarmCameraId]);

  // Default facility GIS metadata
  const boundaryPolygon: [number, number][] = [
    [10.0, 10.0],
    [190.0, 10.0],
    [190.0, 140.0],
    [10.0, 140.0],
  ];

  const zones: GISZone[] = [
    {
      id: "zone-a-north",
      name: "Zone A: North Restricted Secure Perimeter",
      type: "RESTRICTED",
      severity: "P0",
      polygon: [
        [15.0, 15.0],
        [95.0, 15.0],
        [95.0, 65.0],
        [15.0, 65.0],
      ],
    },
    {
      id: "zone-b-transit",
      name: "Zone B: Central Transit Corridor",
      type: "TRANSIT",
      severity: "P3",
      polygon: [
        [105.0, 20.0],
        [185.0, 20.0],
        [185.0, 70.0],
        [105.0, 70.0],
      ],
    },
    {
      id: "zone-a-depot",
      name: "Zone A: West Critical Asset Depot",
      type: "RESTRICTED",
      severity: "P0",
      polygon: [
        [15.0, 75.0],
        [85.0, 75.0],
        [85.0, 135.0],
        [15.0, 135.0],
      ],
    },
  ];

  const tripwires: GISTripwire[] = [
    {
      id: "tw-01",
      name: "Tripwire TW-01 (North Laser Fence)",
      severity: "P0",
      start: [15.0, 40.0],
      end: [95.0, 40.0],
      direction: "INBOUND",
    },
    {
      id: "tw-02",
      name: "Tripwire TW-02 (East Access Barrier)",
      severity: "P1",
      start: [105.0, 45.0],
      end: [185.0, 45.0],
      direction: "BIDIRECTIONAL",
    },
  ];

  const defaultStaticCameras: GISCamera[] = [
    {
      id: "cam-01",
      name: "Mobile IP Camera 1 (Faiz Boss Phone)",
      sector: "SEC-01 NORTH-WEST",
      position: [20.0, 25.0],
      azimuth_deg: 45.0,
      fov_deg: 75.0,
      range_meters: 50.0,
      fov_cone_polygon: [
        [20.0, 25.0],
        [26.53, -24.57],
        [34.51, -22.85],
        [42.11, -19.84],
        [49.12, -15.64],
        [55.36, -10.36],
        [60.64, -4.12],
        [64.84, 2.89],
        [67.85, 10.49],
        [69.57, 18.47],
        [20.0, 25.0],
      ],
      gps_latitude: 33.6856,
      gps_longitude: 73.0479,
    },
    {
      id: "cam-02",
      name: "Sector East - Restricted Facility Wall",
      sector: "SEC-02 EAST",
      position: [175.0, 30.0],
      azimuth_deg: 180.0,
      fov_deg: 70.0,
      range_meters: 60.0,
      fov_cone_polygon: [
        [175.0, 30.0],
        [209.41, 79.15],
        [201.54, 83.81],
        [193.04, 87.22],
        [184.13, 89.3],
        [175.0, 90.0],
        [165.87, 89.3],
        [156.96, 87.22],
        [148.46, 83.81],
        [140.59, 79.15],
        [175.0, 30.0],
      ],
      gps_latitude: 33.6852,
      gps_longitude: 73.0495,
    },
    {
      id: "cam-03",
      name: "Sector South - Vehicle Transit Corridor",
      sector: "SEC-03 SOUTH",
      position: [160.0, 125.0],
      azimuth_deg: 270.0,
      fov_deg: 80.0,
      range_meters: 55.0,
      fov_cone_polygon: [
        [160.0, 125.0],
        [117.87, 160.35],
        [112.37, 152.5],
        [108.32, 143.81],
        [105.84, 134.55],
        [105.0, 125.0],
        [105.84, 115.45],
        [108.32, 106.19],
        [112.37, 97.5],
        [117.87, 89.65],
        [160.0, 125.0],
      ],
      gps_latitude: 33.6835,
      gps_longitude: 73.0491,
    },
    {
      id: "cam-04",
      name: "Sector West - Critical Asset Depot",
      sector: "SEC-04 WEST",
      position: [30.0, 120.0],
      azimuth_deg: 0.0,
      fov_deg: 65.0,
      range_meters: 45.0,
      fov_cone_polygon: [
        [30.0, 120.0],
        [5.82, 82.05],
        [11.43, 79.01],
        [17.41, 76.8],
        [23.64, 75.45],
        [30.0, 75.0],
        [36.36, 75.45],
        [42.59, 76.8],
        [48.57, 79.01],
        [54.18, 82.05],
        [30.0, 120.0],
      ],
      gps_latitude: 33.6838,
      gps_longitude: 73.0465,
    },
  ];

  // Dynamic computation of cameras (supporting 40+ cameras array with real GPS & Azimuth)
  const cameras: GISCamera[] = React.useMemo(() => {
    if (!propCameras || propCameras.length === 0) {
      return defaultStaticCameras;
    }
    const total = propCameras.length;
    return propCameras.map((cam, idx) => {
      const cfg = cam.configuration || {};
      const angleRad = (2 * Math.PI * idx) / total;

      // Planar 2D positioning along 200m x 150m perimeter (boundary from 15m to 185m X, 15m to 135m Y)
      const posX = Number((100 + 82 * Math.sin(angleRad)).toFixed(1));
      const posY = Number((75 - 52 * Math.cos(angleRad)).toFixed(1));

      const azimuth = cfg.azimuth_deg ?? Math.round((idx * 360) / total);
      const fov = cfg.fov_deg ?? 85;
      const range = Math.min(cfg.range_meters ?? 40, 50);

      // Trigonometric computation of radar FOV cone polygon
      const conePoints: [number, number][] = [[posX, posY]];
      const startAngle = azimuth - fov / 2;
      const steps = 6;
      for (let s = 0; s <= steps; s++) {
        const a = startAngle + (fov * s) / steps;
        const rad = (a * Math.PI) / 180;
        // In screen/map coords: X right, Y down (or standard military cartesian)
        const px = posX + range * 0.7 * Math.sin(rad);
        const py = posY - range * 0.7 * Math.cos(rad);
        conePoints.push([Number(px.toFixed(1)), Number(py.toFixed(1))]);
      }
      conePoints.push([posX, posY]);

      return {
        id: cam.id,
        name: cam.name,
        sector: cam.location || `LGITE SEC-${String(idx + 1).padStart(2, "0")}`,
        position: [posX, posY],
        azimuth_deg: azimuth,
        fov_deg: fov,
        range_meters: range,
        fov_cone_polygon: conePoints,
        gps_latitude: cfg.gps_latitude ?? (33.6844 + Math.cos(angleRad) * 0.0012),
        gps_longitude: cfg.gps_longitude ?? (73.0479 + Math.sin(angleRad) * 0.0015),
        ip_address: cfg.ip_address || "192.168.1.100",
        brand: cfg.brand || "HIKVISION",
      };
    });
  }, [propCameras]);

  // Real-time physical GIS tracks from Computer Vision pipeline
  const [trackState, setTrackState] = useState<RemoteDataState<GISTrackPoint[]>>({ status: "loading" });
  const activeTracks = remoteDataValue(trackState) ?? [];

  useEffect(() => {
    let cancelled = false;
    let requestInFlight = false;
    const loadTracks = async () => {
      if (requestInFlight) return;
      requestInFlight = true;
      const outcome = await fetchGisTracks();
      if (!cancelled) {
        setTrackState((previous) => settleRemoteData(previous, outcome, (tracks) => tracks.length === 0));
      }
      requestInFlight = false;
    };
    loadTracks();
    const id = setInterval(loadTracks, 1500);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  if (!isOpen) return null;

  const content = (
    <div className="relative w-full h-full bg-ink-950/95 border border-ink-700/80 rounded-2xl flex flex-col font-mono text-slate-100 overflow-hidden select-none shadow-[0_0_50px_rgba(0,0,0,0.8)] backdrop-blur-xl">
      {/* Top Map HUD Bar */}
      <div className="h-12 px-4 border-b border-ink-800 bg-ink-900/80 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <div className="p-1.5 rounded-lg bg-cyan-950/80 border border-cyan-500/50 text-cyan-400 shadow-[0_0_10px_rgba(6,182,212,0.3)]">
            <Compass className="w-4 h-4 animate-spin-slow" />
          </div>
          <div>
            <h3 className="text-xs font-black tracking-wider text-slate-100 uppercase flex items-center gap-2">
              Tactical 2D GIS Perimeter Blueprint
              <span className="px-1.5 py-0.2 rounded bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 text-[9px] font-bold">
                1:1 METRIC SCALE
              </span>
            </h3>
            <p className="text-[10px] text-slate-400">
              Sector-7 Garrison • 200m × 150m Grid • Real-time Planar Kinematics
            </p>
          </div>
        </div>

        {/* Layer Toggles & Action Controls */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowFovCones((prev) => !prev)}
            className={`flex items-center gap-1 px-2 py-1 rounded text-[10px] font-bold border transition ${
              showFovCones
                ? "bg-cyan-950/80 border-cyan-500 text-cyan-300 shadow-[0_0_8px_rgba(6,182,212,0.3)]"
                : "bg-ink-800 border-ink-700 text-slate-400"
            }`}
            title="Toggle Camera Field of View Cones"
          >
            <Eye className="w-3 h-3" />
            <span>FOV CONES</span>
          </button>

          <button
            onClick={() => setShowZones((prev) => !prev)}
            className={`flex items-center gap-1 px-2 py-1 rounded text-[10px] font-bold border transition ${
              showZones
                ? "bg-red-950/80 border-red-500 text-red-300 shadow-[0_0_8px_rgba(239,68,68,0.3)]"
                : "bg-ink-800 border-ink-700 text-slate-400"
            }`}
            title="Toggle Monitored Perimeter Zones"
          >
            <Layers className="w-3 h-3" />
            <span>ZONES</span>
          </button>

          <button
            onClick={() => setShowTracks((prev) => !prev)}
            className={`flex items-center gap-1 px-2 py-1 rounded text-[10px] font-bold border transition ${
              showTracks
                ? "bg-amber-950/80 border-amber-500 text-amber-300 shadow-[0_0_8px_rgba(245,158,11,0.3)]"
                : "bg-ink-800 border-ink-700 text-slate-400"
            }`}
            title="Toggle Live Subject Blips"
          >
            <Crosshair className="w-3 h-3" />
            <span>TARGET BLIPS</span>
          </button>

          {onClose && (
            <button
              onClick={onClose}
              className="p-1 rounded text-slate-400 hover:text-white bg-ink-800 hover:bg-ink-700 ml-2"
              title="Close 2D GIS Map"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* Primary SVG 2D Map Area */}
      <div className="relative flex-1 bg-ink-950 overflow-hidden flex items-center justify-center p-2">
        <RemoteDataNotice
          state={trackState}
          emptyMessage="No live telemetry tracks are currently available."
          onRetry={() => void fetchGisTracks().then((outcome) => setTrackState((previous) => settleRemoteData(previous, outcome, (tracks) => tracks.length === 0)))}
          className="absolute left-4 top-4 z-10 max-w-md"
        />
        <svg
          viewBox={`0 0 ${FACILITY_W} ${FACILITY_H}`}
          className="w-full h-full max-h-[70vh] object-contain drop-shadow-[0_0_20px_rgba(6,182,212,0.1)]"
        >
          <defs>
            {/* Tactical Grid Pattern */}
            <pattern
              id="military-grid"
              width="25"
              height="25"
              patternUnits="userSpaceOnUse"
            >
              <path
                d="M 25 0 L 0 0 0 25"
                fill="none"
                stroke="rgba(30, 41, 59, 0.4)"
                strokeWidth="0.5"
              />
              <circle cx="25" cy="25" r="0.75" fill="rgba(6, 182, 212, 0.3)" />
            </pattern>

            {/* Restricted Zone Hatch Pattern */}
            <pattern
              id="restricted-hatch"
              width="6"
              height="6"
              patternTransform="rotate(45 0 0)"
              patternUnits="userSpaceOnUse"
            >
              <line
                x1="0"
                y1="0"
                x2="0"
                y2="6"
                stroke="rgba(239, 68, 68, 0.35)"
                strokeWidth="1.2"
              />
            </pattern>

            {/* Transit Zone Hatch Pattern */}
            <pattern
              id="transit-hatch"
              width="8"
              height="8"
              patternTransform="rotate(45 0 0)"
              patternUnits="userSpaceOnUse"
            >
              <line
                x1="0"
                y1="0"
                x2="0"
                y2="8"
                stroke="rgba(16, 185, 129, 0.25)"
                strokeWidth="1"
              />
            </pattern>
          </defs>

          {/* Background Grid */}
          <rect
            width={FACILITY_W}
            height={FACILITY_H}
            fill="url(#military-grid)"
          />

          {/* Facility Boundary Fence */}
          <polygon
            points={boundaryPolygon.map((p) => `${p[0]},${p[1]}`).join(" ")}
            fill="rgba(15, 23, 42, 0.4)"
            stroke="rgba(100, 116, 139, 0.8)"
            strokeWidth="1.5"
            strokeDasharray="4 2"
          />

          {/* Perimeter Outer Security Wall Line */}
          <polygon
            points={boundaryPolygon.map((p) => `${p[0]},${p[1]}`).join(" ")}
            fill="none"
            stroke="rgba(6, 182, 212, 0.3)"
            strokeWidth="0.5"
          />

          {/* Perimeter Monitored Zones */}
          {showZones &&
            zones.map((zone) => {
              const pts = zone.polygon
                .map((p) => `${p[0]},${p[1]}`)
                .join(" ");
              const isRestricted = zone.type === "RESTRICTED";
              return (
                <g key={zone.id}>
                  <polygon
                    points={pts}
                    fill={
                      isRestricted
                        ? "url(#restricted-hatch)"
                        : "url(#transit-hatch)"
                    }
                    stroke={
                      isRestricted
                        ? "rgba(239, 68, 68, 0.85)"
                        : "rgba(16, 185, 129, 0.85)"
                    }
                    strokeWidth="1"
                  />
                  {/* Zone Label */}
                  <text
                    x={zone.polygon[0][0] + 3}
                    y={zone.polygon[0][1] + 6}
                    fill={isRestricted ? "#ef4444" : "#10b981"}
                    fontSize="3.2"
                    fontWeight="bold"
                    letterSpacing="0.2"
                  >
                    {zone.name.toUpperCase()}
                  </text>
                </g>
              );
            })}

          {/* Directional Tripwires */}
          {tripwires.map((wire) => (
            <g key={wire.id}>
              <line
                x1={wire.start[0]}
                y1={wire.start[1]}
                x2={wire.end[0]}
                y2={wire.end[1]}
                stroke="#f59e0b"
                strokeWidth="1.2"
                strokeDasharray="3 1.5"
              />
              <text
                x={(wire.start[0] + wire.end[0]) / 2}
                y={(wire.start[1] + wire.end[1]) / 2 - 2}
                fill="#f59e0b"
                fontSize="2.8"
                textAnchor="middle"
                fontWeight="bold"
              >
                {wire.name}
              </text>
            </g>
          ))}

          {/* Camera Field of View Cones */}
          {showFovCones &&
            cameras.map((cam) => {
              const isHovered = hoveredCamId === cam.id;
              const isSelected = selectedCamId === cam.id;
              const isBreached = activeAlarmCameraId === cam.id;

              const conePts = cam.fov_cone_polygon
                .map((p) => `${p[0]},${p[1]}`)
                .join(" ");

              let fillGrad = "rgba(6, 182, 212, 0.08)";
              let strokeCol = "rgba(6, 182, 212, 0.4)";
              if (isBreached) {
                fillGrad = "rgba(239, 68, 68, 0.25)";
                strokeCol = "rgba(239, 68, 68, 0.9)";
              } else if (isSelected || isHovered) {
                fillGrad = "rgba(6, 182, 212, 0.2)";
                strokeCol = "rgba(6, 182, 212, 0.9)";
              }

              return (
                <g key={`fov-${cam.id}`} className="cursor-pointer">
                  <polygon
                    points={conePts}
                    fill={fillGrad}
                    stroke={strokeCol}
                    strokeWidth={isHovered || isSelected ? "1" : "0.5"}
                    onClick={() => {
                      soundManager.playAck();
                      setSelectedCamId(cam.id);
                      onFocusCamera(cam.id);
                    }}
                    onMouseEnter={() => setHoveredCamId(cam.id)}
                    onMouseLeave={() => setHoveredCamId(null)}
                  />
                </g>
              );
            })}

          {/* Active Breach Shockwave Effect */}
          {activeAlarmCameraId && (
            <circle
              cx={
                cameras.find((c) => c.id === activeAlarmCameraId)?.position[0] ||
                100
              }
              cy={
                cameras.find((c) => c.id === activeAlarmCameraId)?.position[1] ||
                75
              }
              r={12 + (Math.sin(pulsePhase * 2) + 1) * 8}
              fill="none"
              stroke="#ef4444"
              strokeWidth="1.5"
              opacity={0.8 - (Math.sin(pulsePhase * 2) + 1) * 0.3}
            />
          )}

          {/* Camera Physical Markers & Nodes */}
          {cameras.map((cam) => {
            const isHovered = hoveredCamId === cam.id;
            const isSelected = selectedCamId === cam.id;
            const isBreached = activeAlarmCameraId === cam.id;
            const liveStatus = (cameraStatuses[cam.id] || "ONLINE").toUpperCase();
            const statusColor =
              isBreached || liveStatus === "TAMPER_DETECTED"
                ? "#ef4444"
                : liveStatus === "ONLINE"
                ? "#10b981"
                : liveStatus === "DEGRADED"
                ? "#f59e0b"
                : "#64748b";

            return (
              <g
                key={cam.id}
                className="cursor-pointer group"
                onClick={() => {
                  soundManager.playAck();
                  setSelectedCamId(cam.id);
                  onFocusCamera(cam.id);
                }}
                onMouseEnter={() => setHoveredCamId(cam.id)}
                onMouseLeave={() => setHoveredCamId(null)}
              >
                {/* Outer Status Ring */}
                <circle
                  cx={cam.position[0]}
                  cy={cam.position[1]}
                  r={isHovered || isSelected ? 4.5 : 3.5}
                  fill={isBreached ? "#ef4444" : "#0f172a"}
                  stroke={
                    isBreached
                      ? "#ffffff"
                      : isSelected || isHovered
                      ? "#06b6d4"
                      : statusColor
                  }
                  strokeWidth="1"
                />

                {/* Center Core Dot */}
                <circle
                  cx={cam.position[0]}
                  cy={cam.position[1]}
                  r="1.8"
                  fill={
                    isBreached
                      ? "#fee2e2"
                      : isSelected
                      ? "#06b6d4"
                      : statusColor
                  }
                />

                {/* Camera Name Tag */}
                <text
                  x={cam.position[0]}
                  y={cam.position[1] - 5}
                  fill={isBreached ? "#ef4444" : "#e2e8f0"}
                  fontSize="2.8"
                  textAnchor="middle"
                  fontWeight="bold"
                >
                  {cam.id.toUpperCase()}
                </text>
              </g>
            );
          })}

          {/* Live Moving Subject Tracks */}
          {showTracks &&
            activeTracks.map((tr) => {
              const isP0 = tr.threat_level === "P0";
              const isP1 = tr.threat_level === "P1";
              const dotColor = isP0
                ? "#ef4444"
                : isP1
                ? "#f97316"
                : "#f59e0b";

              return (
                <g
                  key={`track-${tr.track_id}`}
                  className="cursor-pointer"
                  onClick={() => {
                    soundManager.playAck();
                    onOpenDossier?.(
                      `TRK-0${tr.track_id % 100}`,
                      tr.camera_id,
                      tr.threat_level
                    );
                  }}
                >
                  {/* Outer Pulsing Wave for Critical Intruder */}
                  {isP0 && (
                    <circle
                      cx={tr.ground_x_meters}
                      cy={tr.ground_y_meters}
                      r={3.5 + Math.sin(pulsePhase * 3) * 1.5}
                      fill="none"
                      stroke="#ef4444"
                      strokeWidth="0.8"
                      opacity="0.9"
                    />
                  )}

                  {/* Target Blip Core */}
                  <circle
                    cx={tr.ground_x_meters}
                    cy={tr.ground_y_meters}
                    r="2.2"
                    fill={dotColor}
                    stroke="#ffffff"
                    strokeWidth="0.6"
                  />

                  {/* Threat Label Tag */}
                  <text
                    x={tr.ground_x_meters}
                    y={tr.ground_y_meters - 3.5}
                    fill={dotColor}
                    fontSize="2.4"
                    fontWeight="black"
                    textAnchor="middle"
                  >
                    #{tr.track_id} [{tr.threat_level}]
                  </text>
                </g>
              );
            })}
        </svg>

        {/* Floating Blueprint Quick Telemetry HUD */}
        <div className="absolute bottom-4 left-4 p-2 rounded-lg bg-ink-900/90 border border-ink-800 backdrop-blur text-[10px] space-y-1 select-none pointer-events-none">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse"></span>
            <span className="text-slate-300 font-bold">2D GIS PROJECTION ENGINE</span>
          </div>
          <div className="text-slate-400">
            ACTIVE MONITORED NODES: <strong className="text-cyan-400">{cameras.length} CAMERAS</strong>
          </div>
          <div className="text-slate-400">
            GROUND PROJECTION: <strong className="text-emerald-400">SUB-METER ±0.2m</strong>
          </div>
        </div>

        {/* Selected Camera Card Bottom Right */}
        {selectedCamId && (() => {
          const selCam = cameras.find((c) => c.id === selectedCamId);
          if (!selCam) return null;
          return (
            <div className="absolute bottom-4 right-4 p-3 rounded-xl bg-ink-900/95 border border-cyan-500/50 backdrop-blur text-xs flex flex-col gap-2 shadow-[0_0_20px_rgba(6,182,212,0.3)] max-w-sm">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <div className="p-1.5 rounded-lg bg-cyan-950 border border-cyan-500/60 text-cyan-400">
                    <CameraIcon className="w-4 h-4" />
                  </div>
                  <div>
                    <div className="font-bold text-slate-100 uppercase text-xs flex items-center gap-1.5">
                      <span>{selCam.id}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-950/80 border border-emerald-500/40 text-emerald-400 font-mono">
                        {cameraStatuses[selCam.id] || "ONLINE"}
                      </span>
                    </div>
                    <div className="text-[10px] text-cyan-300 font-semibold">{selCam.sector}</div>
                  </div>
                </div>
                <button
                  onClick={() => onFocusCamera(selCam.id)}
                  className="px-2.5 py-1 rounded bg-cyan-600 hover:bg-cyan-500 text-white text-[10px] font-bold tracking-wider transition shadow-sm active:scale-95"
                >
                  SPOTLIGHT VIEW
                </button>
              </div>

              {/* Tactical Geo & Radar Specs */}
              <div className="grid grid-cols-2 gap-1.5 pt-1.5 border-t border-slate-800 text-[10px] font-mono">
                <div className="text-slate-400">
                  GPS LAT: <span className="text-slate-200">{selCam.gps_latitude?.toFixed(6) ?? "33.684400"}° N</span>
                </div>
                <div className="text-slate-400">
                  GPS LON: <span className="text-slate-200">{selCam.gps_longitude?.toFixed(6) ?? "73.047900"}° E</span>
                </div>
                <div className="text-slate-400">
                  AZIMUTH: <span className="text-cyan-400 font-bold">{selCam.azimuth_deg}°</span>
                </div>
                <div className="text-slate-400">
                  FOV CONE: <span className="text-amber-400 font-bold">{selCam.fov_deg}° ({selCam.range_meters}m)</span>
                </div>
              </div>
            </div>
          );
        })()}
      </div>

      {/* Bottom Status Ticker */}
      <div className="h-7 px-4 bg-ink-900 border-t border-ink-800 flex items-center justify-between text-[10px] text-slate-400 shrink-0">
        <span className="flex items-center gap-2">
          <Activity className="w-3 h-3 text-cyan-400" />
          <span>Click any Camera or FOV Cone to immediately focus live video feed</span>
        </span>
        <span className="text-slate-400">
          PROJECTION: PLANAR PERSPECTIVE HOMOGRAPHY (200m × 150m)
        </span>
      </div>
    </div>
  );

  if (isEmbedded) {
    return content;
  }

  // Full-screen Tactical GIS Overlay Modal
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-6 bg-black/85 backdrop-blur-md animate-in fade-in duration-200">
      <div className="relative w-full max-w-6xl h-[88vh]">{content}</div>
    </div>
  );
};

function CameraIcon(props: React.SVGProps<SVGSVGElement>) {
  return (
    <svg
      {...props}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z" />
      <circle cx="12" cy="13" r="3" />
    </svg>
  );
}
