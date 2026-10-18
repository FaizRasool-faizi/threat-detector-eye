import React, { useRef, useEffect, useState } from "react";
import {
  Camera,
  CameraTelemetry,
  OverlayToggles,
  SpectrumMode,
} from "../types";
import { API_BASE } from "../services/api";
import {
  Maximize2,
  Minimize2,
  AlertTriangle,
  Activity,
  Users,
  EyeOff,
  Radio,
  Play,
  Square,
  PlugZap,
  ShieldAlert,
  Loader2,
  Camera as CameraIcon,
  ZoomIn,
  ZoomOut,
  Crosshair,
  Compass,
} from "lucide-react";
import { soundManager } from "../utils/audio";

interface CameraCardProps {
  camera: Camera;
  telemetry: CameraTelemetry;
  toggles: OverlayToggles;
  isFocused: boolean;
  onFocusClick: (cameraId: string) => void;
  onUnfocusClick: () => void;
  spectrumMode?: SpectrumMode;
  onStart?: (cameraId: string) => Promise<void> | void;
  onStop?: (cameraId: string) => Promise<void> | void;
  onProbe?: (cameraId: string) => Promise<void> | void;
  onTamperCheck?: (cameraId: string) => Promise<void> | void;
  actionBusyId?: string | null;
  gameMode?: boolean;
}

function statusTone(status: string, hasBreach: boolean) {
  if (hasBreach || status === "TAMPER_DETECTED") return "bg-red-500";
  if (status === "ONLINE") return "bg-emerald-500";
  if (status === "DEGRADED") return "bg-amber-400";
  return "bg-slate-500";
}

export const CameraCard: React.FC<CameraCardProps> = ({
  camera,
  telemetry,
  toggles,
  isFocused,
  onFocusClick,
  onUnfocusClick,
  spectrumMode = "OPTICAL",
  onStart,
  onStop,
  onProbe,
  onTamperCheck,
  actionBusyId = null,
  gameMode = true,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [streamError, setStreamError] = useState(false);
  const [zoomLevel, setZoomLevel] = useState<number>(1.0);
  const [isFlashing, setIsFlashing] = useState<boolean>(false);
  const [showCenterCrosshair, setShowCenterCrosshair] = useState<boolean>(true);

  const hasBreach = telemetry.breach_active;
  const busy = actionBusyId === camera.id;
  const isOffline = camera.status !== "ONLINE";

  useEffect(() => {
    setStreamError(false);
  }, [camera.stream_url, camera.status]);

  // Handle Snapshot Capture
  const handleSnapshot = (e: React.MouseEvent) => {
    e.stopPropagation();
    soundManager.playCameraShutter();
    setIsFlashing(true);
    setTimeout(() => setIsFlashing(false), 300);
  };

  // Cycle digital zoom
  const handleCycleZoom = (e: React.MouseEvent) => {
    e.stopPropagation();
    soundManager.playAck();
    setZoomLevel((prev) => (prev === 1.0 ? 2.0 : prev === 2.0 ? 3.5 : 1.0));
  };

  useEffect(() => {
    let animId: number;
    let t = 0;

    const renderTacticalCanvas = () => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const w = (canvas.width = canvas.parentElement?.clientWidth || 640);
      const h = (canvas.height = canvas.parentElement?.clientHeight || 360);
      ctx.clearRect(0, 0, w, h);

      const frameW = telemetry.frame_width || 640;
      const frameH = telemetry.frame_height || 480;
      const scaleX = w / frameW;
      const scaleY = h / frameH;

      // 1. REAL ZONES OVERLAY FROM CV PIPELINE
      if (toggles.zones && telemetry.zones && telemetry.zones.length > 0) {
        telemetry.zones.forEach((zone) => {
          if (!zone.polygon || zone.polygon.length < 3) return;
          const isNorm = zone.coordinate_mode === "normalized";
          const isRestricted =
            zone.tier === "RESTRICTED_CORE" ||
            zone.tier === "STERILE_BUFFER" ||
            zone.tier?.toLowerCase().includes("restricted");
          const strokeCol = isRestricted ? "#ef4444" : "#10b981";
          const fillCol = isRestricted ? "rgba(239, 68, 68, 0.12)" : "rgba(16, 185, 129, 0.08)";

          ctx.strokeStyle = strokeCol;
          ctx.fillStyle = fillCol;
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          zone.polygon.forEach((pt, pIdx) => {
            const px = isNorm ? pt[0] * w : pt[0] * scaleX;
            const py = isNorm ? pt[1] * h : pt[1] * scaleY;
            if (pIdx === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
          });
          ctx.closePath();
          ctx.fill();
          ctx.stroke();

          // Zone name tag with clean dark pill
          const firstPt = zone.polygon[0];
          const labelX = (isNorm ? firstPt[0] * w : firstPt[0] * scaleX) + 6;
          const labelY = (isNorm ? firstPt[1] * h : firstPt[1] * scaleY) + 16;
          ctx.font = "bold 9px monospace";
          const text = `${zone.name.toUpperCase()} [${zone.tier}]`;
          const textW = ctx.measureText(text).width;
          ctx.fillStyle = "rgba(0, 0, 0, 0.75)";
          ctx.fillRect(labelX - 3, labelY - 10, textW + 6, 13);
          ctx.fillStyle = strokeCol;
          ctx.fillText(text, labelX, labelY);
        });
      }

      // 2. REAL TRIPWIRES OVERLAY FROM CV PIPELINE
      if (toggles.tripwires && telemetry.tripwires && telemetry.tripwires.length > 0) {
        telemetry.tripwires.forEach((tw) => {
          if (!tw.start || !tw.end) return;
          const isNorm = tw.coordinate_mode === "normalized";
          const sx = isNorm ? tw.start[0] * w : tw.start[0] * scaleX;
          const sy = isNorm ? tw.start[1] * h : tw.start[1] * scaleY;
          const ex = isNorm ? tw.end[0] * w : tw.end[0] * scaleX;
          const ey = isNorm ? tw.end[1] * h : tw.end[1] * scaleY;

          ctx.strokeStyle = hasBreach ? "#ff0000" : "rgba(245, 158, 11, 0.9)";
          ctx.lineWidth = hasBreach ? 3 : 2;
          ctx.setLineDash([8, 4]);
          ctx.beginPath();
          ctx.moveTo(sx, sy);
          ctx.lineTo(ex, ey);
          ctx.stroke();
          ctx.setLineDash([]);

          const twText = `${tw.name.toUpperCase()} [${tw.direction}]`;
          ctx.font = "bold 9px monospace";
          const twW = ctx.measureText(twText).width;
          const midX = (sx + ex) / 2;
          const midY = (sy + ey) / 2 - 6;
          ctx.fillStyle = "rgba(0, 0, 0, 0.75)";
          ctx.fillRect(midX - 3, midY - 10, twW + 6, 13);
          ctx.fillStyle = "#f59e0b";
          ctx.fillText(twText, midX, midY);
        });
      }

      // 3. REAL TARGET BOUNDING BOXES & MILITARY HUD BRACKETS
      if (toggles.bboxes && telemetry.tracks && telemetry.tracks.length > 0) {
        telemetry.tracks.forEach((track) => {
          if (!track.box || track.box.length < 4) return;
          const [rx1, ry1, rx2, ry2] = track.box;
          const x1 = rx1 * scaleX;
          const y1 = ry1 * scaleY;
          const bw = Math.max(16, (rx2 - rx1) * scaleX);
          const bh = Math.max(16, (ry2 - ry1) * scaleY);
          const trackX = x1 + bw / 2;
          const trackY = y1 + bh / 2;
          const isTargetBreach = track.is_breach || track.threat_level === "P0" || track.threat_level === "P1";
          const trackColor = isTargetBreach
            ? "#ff1111"
            : track.class_name === "person"
            ? "#06b6d4"
            : "#f59e0b";

          if (gameMode) {
            const cornerLen = Math.min(12, Math.min(bw, bh) / 3);
            ctx.strokeStyle = trackColor;
            ctx.lineWidth = 2.5;

            // Corner brackets
            ctx.beginPath();
            ctx.moveTo(x1, y1 + cornerLen);
            ctx.lineTo(x1, y1);
            ctx.lineTo(x1 + cornerLen, y1);
            ctx.stroke();

            ctx.beginPath();
            ctx.moveTo(x1 + bw - cornerLen, y1);
            ctx.lineTo(x1 + bw, y1);
            ctx.lineTo(x1 + bw, y1 + cornerLen);
            ctx.stroke();

            ctx.beginPath();
            ctx.moveTo(x1, y1 + bh - cornerLen);
            ctx.lineTo(x1, y1 + bh);
            ctx.lineTo(x1 + cornerLen, y1 + bh);
            ctx.stroke();

            ctx.beginPath();
            ctx.moveTo(x1 + bw - cornerLen, y1 + bh);
            ctx.lineTo(x1 + bw, y1 + bh);
            ctx.lineTo(x1 + bw, y1 + bh - cornerLen);
            ctx.stroke();

            // Inner crosshair pip
            ctx.fillStyle = isTargetBreach ? "rgba(239,68,68,0.3)" : "rgba(6,182,212,0.2)";
            ctx.fillRect(trackX - 2, trackY - 2, 4, 4);

            // Rotating lock on breach
            if (isTargetBreach) {
              ctx.save();
              ctx.translate(trackX, trackY);
              ctx.rotate(t * 0.05);
              ctx.strokeStyle = "rgba(239,68,68,0.8)";
              ctx.lineWidth = 2;
              ctx.beginPath();
              ctx.arc(0, 0, Math.max(bw, bh) * 0.6, 0, Math.PI * 0.6);
              ctx.stroke();
              ctx.beginPath();
              ctx.arc(0, 0, Math.max(bw, bh) * 0.6, Math.PI, Math.PI * 1.6);
              ctx.stroke();
              ctx.restore();
            }
          } else {
            ctx.strokeStyle = trackColor;
            ctx.lineWidth = 2;
            ctx.strokeRect(x1, y1, bw, bh);
          }

          // Breadcrumb Trail
          if (toggles.hud && track.trail && track.trail.length > 1) {
            ctx.strokeStyle = isTargetBreach ? "rgba(239,68,68,0.5)" : "rgba(6,182,212,0.4)";
            ctx.lineWidth = 1.5;
            ctx.beginPath();
            track.trail.forEach((pt, pIdx) => {
              const tx = pt[0] * scaleX;
              const ty = pt[1] * scaleY;
              if (pIdx === 0) ctx.moveTo(tx, ty);
              else ctx.lineTo(tx, ty);
            });
            ctx.stroke();
          }

          // Real Velocity Vectors
          if (
            toggles.vectors &&
            track.velocity &&
            (Math.abs(track.velocity[0]) > 0.05 || Math.abs(track.velocity[1]) > 0.05)
          ) {
            ctx.strokeStyle = isTargetBreach ? "#ef4444" : "#10b981";
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.moveTo(trackX, trackY);
            ctx.lineTo(trackX + track.velocity[0] * scaleX * 0.35, trackY + track.velocity[1] * scaleY * 0.35);
            ctx.stroke();
          }

          // Tactical Target Tags
          if (toggles.labels) {
            const isWeapon = ["gun", "firearm", "knife", "blade", "weapon"].includes(track.class_name.toLowerCase());
            const isVehicle = ["car", "truck", "bus", "motorcycle", "vehicle"].includes(track.class_name.toLowerCase());
            const tagBg = isWeapon || isTargetBreach ? "rgba(220, 38, 38, 0.95)" : "rgba(15, 23, 42, 0.85)";
            const tagW = isVehicle && track.license_plate ? 170 : 145;
            const tagH = 24;
            const tagY = Math.max(26, y1 - 26);

            ctx.fillStyle = tagBg;
            ctx.fillRect(x1, tagY, tagW, tagH);
            ctx.strokeStyle = isWeapon ? "#ef4444" : trackColor;
            ctx.lineWidth = 1;
            ctx.strokeRect(x1, tagY, tagW, tagH);

            ctx.fillStyle = "#ffffff";
            ctx.font = "bold 9px monospace";
            const icon =
              isWeapon
                ? "⚔️"
                : track.class_name === "person"
                ? "👤"
                : isVehicle
                ? "🚗"
                : "🎯";
            const colorBadge = isVehicle && track.vehicle_color ? ` [${track.vehicle_color.toUpperCase()}]` : "";
            ctx.fillText(
              `${icon} ${track.class_name.toUpperCase()} #${track.track_id}${colorBadge} (${Math.round(track.confidence * 100)}%)`,
              x1 + 4,
              tagY + 10
            );

            ctx.fillStyle = isWeapon ? "#ffedd5" : isTargetBreach ? "#fef08a" : "#67e8f9";
            ctx.font = "8px monospace";
            if (isWeapon) {
              ctx.fillText("⚠️ LETHAL WEAPON DETECTED", x1 + 4, tagY + 20);
            } else if (isVehicle && track.license_plate) {
              ctx.fillText(`PLATE: ${track.license_plate} | ${Math.round(track.speed_px_per_sec || 0)}px/s`, x1 + 4, tagY + 20);
            } else {
              const zoneLabel =
                track.zones && track.zones.length > 0 ? track.zones.join(",") : "PERIMETER";
              ctx.fillText(
                `ZONE: ${zoneLabel.toUpperCase()} | ${Math.round(track.speed_px_per_sec || 0)}px/s`,
                x1 + 4,
                tagY + 20
              );
            }
          }
        });
      }

      // 4. GAME MODE CENTER RETICLE & SENSORY GAUGES
      if (gameMode && showCenterCrosshair) {
        const cx = w / 2;
        const cy = h / 2;
        ctx.strokeStyle = "rgba(6, 182, 212, 0.35)";
        ctx.lineWidth = 1;

        // Subtle center crosshair lines
        ctx.beginPath();
        ctx.moveTo(cx - 20, cy);
        ctx.lineTo(cx - 5, cy);
        ctx.moveTo(cx + 5, cy);
        ctx.lineTo(cx + 20, cy);
        ctx.moveTo(cx, cy - 20);
        ctx.lineTo(cx, cy - 5);
        ctx.moveTo(cx, cy + 5);
        ctx.lineTo(cx, cy + 20);
        ctx.stroke();

        // Artificial horizon tick marks
        ctx.beginPath();
        ctx.moveTo(cx - 40, cy - 15);
        ctx.lineTo(cx - 30, cy - 15);
        ctx.moveTo(cx + 30, cy - 15);
        ctx.lineTo(cx + 40, cy - 15);
        ctx.stroke();
      }

      t += 1;
      animId = requestAnimationFrame(renderTacticalCanvas);
    };

    animId = requestAnimationFrame(renderTacticalCanvas);
    return () => cancelAnimationFrame(animId);
  }, [streamError, toggles, hasBreach, gameMode, showCenterCrosshair]);

  const runAction = async (
    e: React.MouseEvent,
    fn?: (cameraId: string) => Promise<void> | void
  ) => {
    e.stopPropagation();
    if (!fn || busy) return;
    await fn(camera.id);
  };

  return (
    <div
      onClick={() => onFocusClick(camera.id)}
      className={`relative w-full h-full min-h-0 rounded-xl overflow-hidden cursor-pointer transition-all duration-300 flex flex-col glass-panel ${
        hasBreach || camera.status === "TAMPER_DETECTED"
          ? "border-red-500 shadow-[0_0_35px_rgba(239,68,68,0.7)] ring-2 ring-red-500 animate-strobe"
          : isOffline
          ? "border-amber-500/70 shadow-[0_0_18px_rgba(245,158,11,0.35)]"
          : isFocused
          ? "border-cyan-500 shadow-[0_0_20px_rgba(6,182,212,0.6)] ring-1 ring-cyan-500"
          : "hover:border-cyan-500/50 hover:shadow-[0_0_15px_rgba(6,182,212,0.3)]"
      }`}
    >
      {/* Visual Flash effect on snapshot capture */}
      {isFlashing && (
        <div className="absolute inset-0 bg-white z-50 animate-screen-flash pointer-events-none" />
      )}

      {/* Top Tactical Status Bar */}
      <div className="absolute top-0 left-0 right-0 h-9 bg-gradient-to-b from-ink-950/95 via-ink-950/80 to-transparent p-2 px-3 flex items-center justify-between z-20 text-xs font-mono select-none">
        <div className="flex items-center gap-2 min-w-0">
          <span className="flex h-2 w-2 relative shrink-0">
            <span
              className={`animate-ping absolute inline-flex h-2 w-2 rounded-full opacity-75 ${statusTone(
                camera.status,
                hasBreach
              )}`}
            />
            <span
              className={`relative inline-flex rounded-full h-2 w-2 ${statusTone(
                camera.status,
                hasBreach
              )}`}
            />
          </span>
          <span className="font-bold text-slate-100 tracking-wide truncate">{camera.name}</span>
          <span
            className={`text-[9px] px-1.5 py-0.5 rounded border font-bold shrink-0 ${
              camera.status === "ONLINE"
                ? "border-emerald-500/50 text-emerald-300 bg-emerald-950/40"
                : camera.status === "TAMPER_DETECTED"
                ? "border-red-500/50 text-red-300 bg-red-950/40"
                : "border-amber-500/50 text-amber-300 bg-amber-950/40"
            }`}
          >
            {camera.status}
          </span>
          <span className="text-[8px] px-1 py-0.5 rounded border border-cyan-500/40 text-cyan-200 bg-cyan-950/60 font-bold uppercase shrink-0">
            {camera.demo_mode ? "DEMO" : camera.source_type}
          </span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {/* Digital Zoom Badge */}
          {zoomLevel > 1.0 && (
            <span className="px-1.5 py-0.5 rounded bg-cyan-950/90 border border-cyan-500 text-cyan-300 text-[10px] font-bold">
              {zoomLevel}X ZOOM
            </span>
          )}

          {camera.tamper_status?.is_tampered && (
            <div className="flex items-center gap-1 px-1.5 py-0.5 rounded bg-red-950/80 border border-red-500 text-red-300 text-[10px] font-bold">
              <EyeOff className="w-3 h-3 text-red-400" />
              TAMPER
            </div>
          )}
          {hasBreach && (
            <div className="flex items-center gap-1 px-2 py-0.5 rounded bg-red-600 text-white text-[10px] font-bold uppercase tracking-wider animate-pulse">
              <AlertTriangle className="w-3 h-3" />
              SPOTLIGHT
            </div>
          )}
          <button
            onClick={(e) => {
              e.stopPropagation();
              soundManager.playAck();
              if (isFocused) onUnfocusClick();
              else onFocusClick(camera.id);
            }}
            className="p-1 rounded bg-black/40 hover:bg-slate-700/70 text-slate-300 hover:text-white transition-all"
            title={isFocused ? "Exit Focus" : "Spotlight Camera"}
          >
            {isFocused ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>

      {/* Main Video Viewport */}
      <div className="relative w-full h-full min-h-0 flex-1 flex items-center justify-center overflow-hidden bg-black">
        {streamError || camera.status !== "ONLINE" ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-500 font-mono text-sm z-0">
            <Radio className="w-10 h-10 mb-2 opacity-50 animate-pulse" />
            <span className="tracking-widest">AWAITING FEED</span>
            <span className="text-[10px] text-slate-600">{camera.status} · use Start / Probe</span>
          </div>
        ) : (
          <div
            className="absolute inset-0 w-full h-full transition-transform duration-300 ease-out origin-center"
            style={{ transform: `scale(${zoomLevel})` }}
          >
            <img
              src={
                camera.stream_url && (camera.stream_url.startsWith("http://") || camera.stream_url.startsWith("https://"))
                  ? camera.stream_url
                  : `${API_BASE}/streams/${camera.id}/live.mjpeg`
              }
              alt={camera.name}
              onError={(e) => {
                // Keep each tile bound to its own camera. Never show another camera's
                // image under this camera's name when its feed is unavailable.
                setStreamError(true);
              }}
              onLoad={() => setStreamError(false)}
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
          </div>
        )}

        {/* Tactical Corner Reticle Brackets (Game Mode) */}
        {gameMode && (
          <div className="absolute inset-2 pointer-events-none z-20 flex flex-col justify-between">
            <div className="flex justify-between">
              <span className="w-3.5 h-3.5 border-t-2 border-l-2 border-cyan-400/70" />
              <span className="w-3.5 h-3.5 border-t-2 border-r-2 border-cyan-400/70" />
            </div>
            <div className="flex justify-between">
              <span className="w-3.5 h-3.5 border-b-2 border-l-2 border-cyan-400/70" />
              <span className="w-3.5 h-3.5 border-b-2 border-r-2 border-cyan-400/70" />
            </div>
          </div>
        )}

        {/* Spectrum Active Indicator */}
        {spectrumMode !== "OPTICAL" && (
          <div className="absolute top-10 right-3 z-20 px-2 py-0.5 rounded bg-black/85 border border-amber-500/60 text-[10px] font-mono tracking-widest font-black uppercase text-amber-300 flex items-center gap-1.5 animate-pulse">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
            <span>
              {spectrumMode === "FLIR_WHITE" ? "FLIR THERMAL [8-14μm]" : "GEN-3+ NVG [540nm]"}
            </span>
          </div>
        )}

        {/* Game Mode Live Target Lock Indicator */}
        {gameMode && hasBreach && (
          <div className="absolute top-10 left-1/2 -translate-x-1/2 z-20 px-3 py-1 rounded bg-red-950/90 border border-red-500 text-red-300 text-[10px] font-mono font-black tracking-widest uppercase flex items-center gap-2 shadow-[0_0_15px_rgba(239,68,68,0.6)] animate-pulse">
            <Crosshair className="w-3.5 h-3.5 text-red-400 animate-spin" />
            <span>TARGET LOCK ACQUIRED // P0 INTRUDER</span>
          </div>
        )}

        {/* Real-time Overlay Canvas */}
        <canvas ref={canvasRef} className="absolute inset-0 w-full h-full pointer-events-none z-10" />
        
        {/* CRT Tactical Scanlines */}
        <div className="tactical-scanlines absolute inset-0 pointer-events-none opacity-20 z-20" />

        {/* Left Side Floating Operational Controls */}
        {!camera.demo_mode && <div className="absolute top-10 left-2 z-30 flex flex-col gap-1" onClick={(e) => e.stopPropagation()}>
          <button
            title="Start stream worker"
            disabled={busy}
            onClick={(e) => runAction(e, onStart)}
            className="p-1.5 rounded bg-ink-950/85 border border-emerald-500/40 text-emerald-300 hover:bg-emerald-950/60 hover:border-emerald-400 disabled:opacity-40 transition"
          >
            {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
          </button>
          <button
            title="Stop stream worker"
            disabled={busy}
            onClick={(e) => runAction(e, onStop)}
            className="p-1.5 rounded bg-ink-950/85 border border-rose-500/40 text-rose-300 hover:bg-rose-950/60 hover:border-rose-400 disabled:opacity-40 transition"
          >
            <Square className="w-3.5 h-3.5" />
          </button>
          <button
            title="Probe connection"
            disabled={busy}
            onClick={(e) => runAction(e, onProbe)}
            className="p-1.5 rounded bg-ink-950/85 border border-amber-500/40 text-amber-300 hover:bg-amber-950/60 hover:border-amber-400 disabled:opacity-40 transition"
          >
            <PlugZap className="w-3.5 h-3.5" />
          </button>
          <button
            title="Tamper check"
            disabled={busy}
            onClick={(e) => runAction(e, onTamperCheck)}
            className="p-1.5 rounded bg-ink-950/85 border border-cyan-500/40 text-cyan-300 hover:bg-cyan-950/60 hover:border-cyan-400 disabled:opacity-40 transition"
          >
            <ShieldAlert className="w-3.5 h-3.5" />
          </button>
        </div>}

        {/* Right Side Game Mode Camera Controls (Snapshot, Zoom, Reticle) */}
        <div className="absolute bottom-9 right-2 z-30 flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
          {/* Quick Snapshot */}
          <button
            onClick={handleSnapshot}
            className="p-1.5 rounded bg-ink-950/85 border border-cyan-500/40 hover:border-cyan-400 text-cyan-300 hover:text-white transition shadow-sm"
            title="Take Tactical Snapshot (with shutter audio)"
          >
            <CameraIcon className="w-3.5 h-3.5" />
          </button>

          {/* Cycle Zoom */}
          <button
            onClick={handleCycleZoom}
            className="px-2 py-1 rounded bg-ink-950/85 border border-cyan-500/40 hover:border-cyan-400 text-cyan-300 hover:text-white font-mono text-[10px] font-bold transition shadow-sm"
            title="Toggle Digital Zoom Level (1x / 2x / 3.5x)"
          >
            {zoomLevel === 1.0 ? "1X" : zoomLevel === 2.0 ? "2X" : "3.5X"}
          </button>

          {/* Center Crosshair Toggle */}
          {gameMode && (
            <button
              onClick={(e) => {
                e.stopPropagation();
                soundManager.playAck();
                setShowCenterCrosshair((prev) => !prev);
              }}
              className={`p-1.5 rounded border transition shadow-sm ${
                showCenterCrosshair
                  ? "bg-cyan-950/80 border-cyan-500 text-cyan-300"
                  : "bg-ink-950/85 border-ink-700 text-slate-500"
              }`}
              title="Toggle Center Crosshair Reticle"
            >
              <Crosshair className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Bottom Telemetry HUD Ribbon */}
      {toggles.hud && (
        <div className="absolute bottom-0 left-0 right-0 h-7 bg-gradient-to-t from-ink-950/95 via-ink-950/85 to-transparent px-3 py-1 flex items-center justify-between text-[11px] font-mono text-slate-300 z-20 border-t border-ink-800/40 select-none">
          <div className="flex items-center gap-3">
            <span className="flex items-center gap-1">
              <Activity className="w-3 h-3 text-cyan-400" />
              <span>{(telemetry.fps || 0).toFixed(1)} FPS</span>
            </span>
            <span className="flex items-center gap-1 text-cyan-300">
              <Users className="w-3 h-3 text-cyan-400" />
              <span>{telemetry.counts?.persons ?? telemetry.active_tracks ?? 0} PERS</span>
            </span>
            <span className="flex items-center gap-1 text-amber-300">
              <span>🚗</span>
              <span>{telemetry.counts?.vehicles ?? 0} VEH</span>
            </span>
            {telemetry.license_plates?.[0] && (
              <span className="text-cyan-200">PLATE {telemetry.license_plates[0].plate_number} ({Math.round(telemetry.license_plates[0].confidence * 100)}%)</span>
            )}
            {telemetry.detections?.find((d) => d.category === "VEHICLE" && d.vehicle_color)?.vehicle_color && (
              <span className="text-slate-300">COLOR~ {telemetry.detections.find((d) => d.category === "VEHICLE" && d.vehicle_color)?.vehicle_color}</span>
            )}
            {telemetry.model_capabilities?.license_plate.startsWith("unavailable") && (
              <span className="text-amber-400">PLATE MODEL OFF</span>
            )}
            {telemetry.detected_weapon ? (
              <span className="px-1.5 py-0.2 rounded bg-rose-600 text-white font-bold text-[9px] animate-pulse flex items-center gap-1">
                <span>⚔️</span> WEAPON
              </span>
            ) : (
              <span className="text-slate-500 text-[10px]">⚔️ 0</span>
            )}
            {typeof telemetry.frames_dropped === "number" && telemetry.frames_dropped > 0 && (
              <span className="text-amber-400">DROP {telemetry.frames_dropped}</span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-slate-400">
              LAT: <strong className="text-slate-200">{(telemetry.latency_ms || 0).toFixed(1)}ms</strong>
            </span>
            <span className="px-1.5 rounded bg-ink-800 text-[10px] text-cyan-300 border border-ink-700">
              {camera.id.toUpperCase()}
            </span>
          </div>
        </div>
      )}
    </div>
  );
};
