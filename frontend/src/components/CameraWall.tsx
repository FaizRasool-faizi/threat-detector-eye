import React, { useState, useEffect, useMemo } from "react";
import { motion } from "framer-motion";
import { ChevronLeft, ChevronRight, RotateCw, Radio } from "lucide-react";
import { Camera, CameraTelemetry, GridViewMode, OverlayToggles, SpectrumMode } from "../types";
import { CameraCard } from "./CameraCard";
import { soundManager } from "../utils/audio";

interface CameraWallProps {
  cameras: Camera[];
  telemetries: Record<string, CameraTelemetry>;
  toggles: OverlayToggles;
  viewMode: GridViewMode;
  focusedCameraId: string | null;
  onFocusCamera: (cameraId: string) => void;
  onUnfocusCamera: () => void;
  spectrumMode?: SpectrumMode;
  onStartCamera?: (cameraId: string) => Promise<void> | void;
  onStopCamera?: (cameraId: string) => Promise<void> | void;
  onProbeCamera?: (cameraId: string) => Promise<void> | void;
  onTamperCheck?: (cameraId: string) => Promise<void> | void;
  actionBusyId?: string | null;
  gameMode?: boolean;
}

const fallbackTelem = (partial?: Partial<CameraTelemetry>): CameraTelemetry => ({
  fps: 0,
  latency_ms: 0,
  active_tracks: 0,
  highest_threat: null,
  breach_active: false,
  ...partial,
});

export const CameraWall: React.FC<CameraWallProps> = ({
  cameras,
  telemetries,
  toggles,
  viewMode,
  focusedCameraId,
  onFocusCamera,
  onUnfocusCamera,
  spectrumMode = "OPTICAL",
  onStartCamera,
  onStopCamera,
  onProbeCamera,
  onTamperCheck,
  actionBusyId = null,
  gameMode = true,
}) => {
  const cardProps = {
    toggles,
    spectrumMode,
    onFocusClick: onFocusCamera,
    onUnfocusClick: onUnfocusCamera,
    onStart: onStartCamera,
    onStop: onStopCamera,
    onProbe: onProbeCamera,
    onTamperCheck,
    actionBusyId,
    gameMode,
  };

  const pageSize = viewMode === "3x3" ? 9 : 4;
  const totalPages = Math.max(1, Math.ceil(cameras.length / pageSize));
  const [pageIndex, setPageIndex] = useState<number>(0);
  const [autoPatrol, setAutoPatrol] = useState<boolean>(false);

  // Auto-patrol cycling timer (cycles pages every 10 seconds)
  useEffect(() => {
    if (!autoPatrol || totalPages <= 1) return;
    const interval = setInterval(() => {
      setPageIndex((prev) => (prev + 1) % totalPages);
    }, 10000);
    return () => clearInterval(interval);
  }, [autoPatrol, totalPages]);

  // If focused camera changes, jump to that camera's bank
  useEffect(() => {
    if (!focusedCameraId) return;
    const idx = cameras.findIndex((c) => c.id === focusedCameraId);
    if (idx !== -1) {
      const targetPage = Math.floor(idx / pageSize);
      setPageIndex(targetPage);
    }
  }, [focusedCameraId, pageSize, cameras]);

  // Ensure pageIndex stays within bounds
  useEffect(() => {
    if (pageIndex >= totalPages) {
      setPageIndex(0);
    }
  }, [totalPages, pageIndex]);

  const pagedCameras = useMemo(() => {
    const start = pageIndex * pageSize;
    return cameras.slice(start, start + pageSize);
  }, [cameras, pageIndex, pageSize]);

  const activeFocusCam =
    cameras.find((c) => c.id === focusedCameraId) || cameras[0] || null;

  // 1-UP Full Focus Feed
  if (viewMode === "1-up" && activeFocusCam) {
    const telem = telemetries[activeFocusCam.id] || fallbackTelem();
    return (
      <div className="w-full h-full p-3">
        <motion.div
          layout
          key={activeFocusCam.id}
          className="w-full h-full"
          initial={{ opacity: 0.9, scale: 0.98 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.25, ease: "easeOut" }}
        >
          <CameraCard camera={activeFocusCam} telemetry={telem} isFocused={true} {...cardProps} />
        </motion.div>
      </div>
    );
  }

  // FOCUS-SIDE Spotlight Primary + Mini Sidebar
  if (viewMode === "focus-side" && activeFocusCam) {
    const otherCameras = cameras.filter((c) => c.id !== activeFocusCam.id).slice(0, 3);
    const mainTelem = telemetries[activeFocusCam.id] || fallbackTelem();

    return (
      <div className="w-full h-full p-2 flex flex-col min-h-0 overflow-hidden">
        {cameras.length > 4 && (
          <div className="mb-2 px-3 py-1.5 rounded-lg bg-ink-900/90 border border-ink-800 backdrop-blur-md flex items-center justify-between gap-3 text-xs font-mono select-none shrink-0">
            <div className="flex items-center gap-2">
              <span className="text-[10px] text-slate-400 font-bold uppercase flex items-center gap-1.5">
                <Radio className="w-3.5 h-3.5 text-cyan-400 animate-pulse" />
                <span>ARRAY BANK:</span>
              </span>
              <span className="px-2 py-0.5 rounded bg-cyan-950/80 border border-cyan-500/40 text-cyan-300 font-bold">
                {pageIndex + 1} / {totalPages}
              </span>
              <span className="text-[10px] text-slate-400">
                (CH {pageIndex * pageSize + 1} - {Math.min((pageIndex + 1) * pageSize, cameras.length)} OF {cameras.length})
              </span>
              <div className="flex items-center gap-1 ml-2">
                <button
                  onClick={() => {
                    soundManager.playAck();
                    setPageIndex((prev) => (prev > 0 ? prev - 1 : totalPages - 1));
                  }}
                  className="p-1 rounded bg-ink-800 hover:bg-ink-700 text-slate-300 hover:text-white transition"
                  title="Previous Bank"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => {
                    soundManager.playAck();
                    setPageIndex((prev) => (prev + 1) % totalPages);
                  }}
                  className="p-1 rounded bg-ink-800 hover:bg-ink-700 text-slate-300 hover:text-white transition"
                  title="Next Bank"
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  soundManager.playAck();
                  setAutoPatrol((prev) => !prev);
                }}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[10px] font-bold tracking-wider transition ${
                  autoPatrol
                    ? "bg-emerald-950 border border-emerald-500/80 text-emerald-300 shadow-[0_0_12px_rgba(16,185,129,0.4)]"
                    : "bg-ink-800 border border-slate-700 text-slate-400 hover:text-slate-200"
                }`}
              >
                <RotateCw className={`w-3 h-3 ${autoPatrol ? "animate-spin text-emerald-400" : ""}`} />
                <span>AUTO-PATROL {autoPatrol ? "ACTIVE" : "OFF"}</span>
              </button>
            </div>
          </div>
        )}

        <div className="flex-1 grid grid-cols-1 lg:grid-cols-4 gap-2 min-h-0 overflow-hidden">
          <div className="lg:col-span-3 h-full min-h-0 flex flex-col">
            <motion.div
              layout
              key={`main-${activeFocusCam.id}`}
              className="w-full h-full min-h-0 flex-1 overflow-hidden"
              initial={{ opacity: 0.9, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.25 }}
            >
              <CameraCard camera={activeFocusCam} telemetry={mainTelem} isFocused={true} {...cardProps} />
            </motion.div>
          </div>

          <div className="lg:col-span-1 h-full min-h-0 grid grid-rows-3 gap-2 overflow-hidden">
            {otherCameras.map((cam) => {
              const telem = telemetries[cam.id] || fallbackTelem();
              return (
                <motion.div
                  layout
                  key={cam.id}
                  className="w-full h-full min-h-0 overflow-hidden"
                  whileHover={{ scale: 1.01 }}
                  transition={{ duration: 0.15 }}
                >
                  <CameraCard camera={cam} telemetry={telem} isFocused={false} {...cardProps} />
                </motion.div>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  // 3x3: Full Sector Facility Overview (Up to 9 cameras per page)
  if (viewMode === "3x3") {
    return (
      <div className="w-full h-full p-2 flex flex-col min-h-0 overflow-hidden">
        {cameras.length > 9 && (
          <div className="mb-2 px-3 py-1.5 rounded-lg bg-ink-900/90 border border-ink-800 backdrop-blur-md flex items-center justify-between gap-3 text-xs font-mono select-none shrink-0">
            <div className="flex items-center gap-2">
              <span className="text-[10px] text-slate-400 font-bold uppercase flex items-center gap-1.5">
                <Radio className="w-3.5 h-3.5 text-cyan-400 animate-pulse" />
                <span>ARRAY BANK:</span>
              </span>
              <span className="px-2 py-0.5 rounded bg-cyan-950/80 border border-cyan-500/40 text-cyan-300 font-bold">
                {pageIndex + 1} / {totalPages}
              </span>
              <span className="text-[10px] text-slate-400">
                (CH {pageIndex * pageSize + 1} - {Math.min((pageIndex + 1) * pageSize, cameras.length)} OF {cameras.length})
              </span>
              <div className="flex items-center gap-1 ml-2">
                <button
                  onClick={() => {
                    soundManager.playAck();
                    setPageIndex((prev) => (prev > 0 ? prev - 1 : totalPages - 1));
                  }}
                  className="p-1 rounded bg-ink-800 hover:bg-ink-700 text-slate-300 hover:text-white transition"
                  title="Previous Bank"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => {
                    soundManager.playAck();
                    setPageIndex((prev) => (prev + 1) % totalPages);
                  }}
                  className="p-1 rounded bg-ink-800 hover:bg-ink-700 text-slate-300 hover:text-white transition"
                  title="Next Bank"
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div className="hidden sm:flex items-center gap-1.5">
              {Array.from({ length: Math.min(totalPages, 5) }).map((_, bIdx) => {
                const startCh = bIdx * pageSize + 1;
                const endCh = Math.min((bIdx + 1) * pageSize, cameras.length);
                const isActive = bIdx === pageIndex;
                return (
                  <button
                    key={bIdx}
                    onClick={() => {
                      soundManager.playAck();
                      setPageIndex(bIdx);
                    }}
                    className={`px-2 py-0.5 rounded text-[10px] font-bold transition ${
                      isActive
                        ? "bg-cyan-500 text-ink-950 shadow-[0_0_10px_rgba(6,182,212,0.5)]"
                        : "bg-ink-800/80 text-slate-400 hover:text-slate-200 hover:bg-ink-700"
                    }`}
                  >
                    CH {startCh}-{endCh}
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  soundManager.playAck();
                  setAutoPatrol((prev) => !prev);
                }}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[10px] font-bold tracking-wider transition ${
                  autoPatrol
                    ? "bg-emerald-950 border border-emerald-500/80 text-emerald-300 shadow-[0_0_12px_rgba(16,185,129,0.4)]"
                    : "bg-ink-800 border border-slate-700 text-slate-400 hover:text-slate-200"
                }`}
              >
                <RotateCw className={`w-3 h-3 ${autoPatrol ? "animate-spin text-emerald-400" : ""}`} />
                <span>AUTO-PATROL {autoPatrol ? "ACTIVE" : "OFF"}</span>
              </button>
            </div>
          </div>
        )}

        <div className="flex-1 grid grid-cols-2 md:grid-cols-3 grid-rows-2 md:grid-rows-3 gap-2 min-h-0 overflow-hidden">
          {pagedCameras.map((cam) => {
            const telem = telemetries[cam.id] || fallbackTelem();
            return (
              <motion.div
                layout
                key={cam.id}
                className="w-full h-full min-h-0 overflow-hidden"
                whileHover={{ scale: 1.01 }}
                transition={{ duration: 0.2 }}
              >
                <CameraCard
                  camera={cam}
                  telemetry={telem}
                  isFocused={cam.id === focusedCameraId}
                  {...cardProps}
                />
              </motion.div>
            );
          })}
        </div>
      </div>
    );
  }

  // 2x2: Quad Tactical Grid (Default 4 cameras per page)
  return (
    <div className="w-full h-full p-2 flex flex-col min-h-0 overflow-hidden">
      {cameras.length > 4 && (
        <div className="mb-2 px-3 py-1.5 rounded-lg bg-ink-900/90 border border-ink-800 backdrop-blur-md flex items-center justify-between gap-3 text-xs font-mono select-none shrink-0">
          <div className="flex items-center gap-2">
            <span className="text-[10px] text-slate-400 font-bold uppercase flex items-center gap-1.5">
              <Radio className="w-3.5 h-3.5 text-cyan-400 animate-pulse" />
              <span>ARRAY BANK:</span>
            </span>
            <span className="px-2 py-0.5 rounded bg-cyan-950/80 border border-cyan-500/40 text-cyan-300 font-bold">
              {pageIndex + 1} / {totalPages}
            </span>
            <span className="text-[10px] text-slate-400">
              (CH {pageIndex * pageSize + 1} - {Math.min((pageIndex + 1) * pageSize, cameras.length)} OF {cameras.length})
            </span>
            <div className="flex items-center gap-1 ml-2">
              <button
                onClick={() => {
                  soundManager.playAck();
                  setPageIndex((prev) => (prev > 0 ? prev - 1 : totalPages - 1));
                }}
                className="p-1 rounded bg-ink-800 hover:bg-ink-700 text-slate-300 hover:text-white transition"
                title="Previous Bank"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => {
                  soundManager.playAck();
                  setPageIndex((prev) => (prev + 1) % totalPages);
                }}
                className="p-1 rounded bg-ink-800 hover:bg-ink-700 text-slate-300 hover:text-white transition"
                title="Next Bank"
              >
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <div className="hidden sm:flex items-center gap-1.5">
            {Array.from({ length: Math.min(totalPages, 5) }).map((_, bIdx) => {
              const startCh = bIdx * pageSize + 1;
              const endCh = Math.min((bIdx + 1) * pageSize, cameras.length);
              const isActive = bIdx === pageIndex;
              return (
                <button
                  key={bIdx}
                  onClick={() => {
                    soundManager.playAck();
                    setPageIndex(bIdx);
                  }}
                  className={`px-2 py-0.5 rounded text-[10px] font-bold transition ${
                    isActive
                      ? "bg-cyan-500 text-ink-950 shadow-[0_0_10px_rgba(6,182,212,0.5)]"
                      : "bg-ink-800/80 text-slate-400 hover:text-slate-200 hover:bg-ink-700"
                  }`}
                >
                  CH {startCh}-{endCh}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                soundManager.playAck();
                setAutoPatrol((prev) => !prev);
              }}
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[10px] font-bold tracking-wider transition ${
                autoPatrol
                  ? "bg-emerald-950 border border-emerald-500/80 text-emerald-300 shadow-[0_0_12px_rgba(16,185,129,0.4)]"
                  : "bg-ink-800 border border-slate-700 text-slate-400 hover:text-slate-200"
              }`}
            >
              <RotateCw className={`w-3 h-3 ${autoPatrol ? "animate-spin text-emerald-400" : ""}`} />
              <span>AUTO-PATROL {autoPatrol ? "ACTIVE" : "OFF"}</span>
            </button>
          </div>
        </div>
      )}

      <div className="flex-1 grid grid-cols-2 grid-rows-2 gap-2 min-h-0 overflow-hidden">
        {pagedCameras.map((cam) => {
          const telem = telemetries[cam.id] || fallbackTelem();
          return (
            <motion.div
              layout
              key={cam.id}
              className="w-full h-full min-h-0 overflow-hidden"
              whileHover={{ scale: 1.01 }}
              transition={{ duration: 0.2 }}
            >
              <CameraCard
                camera={cam}
                telemetry={telem}
                isFocused={cam.id === focusedCameraId}
                {...cardProps}
              />
            </motion.div>
          );
        })}
      </div>
    </div>
  );
};
