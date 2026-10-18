import React, { useEffect, useRef } from "react";
import { Activity, Radio, AlertOctagon, ShieldAlert, Cpu } from "lucide-react";

interface SeismicSensorBarProps {
  hasActiveBreach: boolean;
  breachCameraId: string | null;
}

export const SeismicSensorBar: React.FC<SeismicSensorBarProps> = ({
  hasActiveBreach,
  breachCameraId,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animationFrameId: number;
    let phase = 0;

    const render = () => {
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      const sectors = [
        { id: "cam-01", name: "SEC-01 (NORTH)", normalAmp: 4, normalFreq: 0.05 },
        { id: "cam-02", name: "SEC-02 (EAST)", normalAmp: 3, normalFreq: 0.04 },
        { id: "cam-03", name: "SEC-03 (SOUTH)", normalAmp: 5, normalFreq: 0.06 },
        { id: "cam-04", name: "SEC-04 (WEST)", normalAmp: 3, normalFreq: 0.04 },
      ];

      const segmentWidth = w / sectors.length;

      sectors.forEach((sec, idx) => {
        const startX = idx * segmentWidth;
        const endX = startX + segmentWidth;
        // The waveform is illustrative only and is not sourced from sensor telemetry.
        const isSpike = false;

        // Draw sector divider
        if (idx > 0) {
          ctx.strokeStyle = "rgba(30, 41, 59, 0.8)";
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(startX, 0);
          ctx.lineTo(startX, h);
          ctx.stroke();
        }

        // Draw waveform
        ctx.beginPath();
        ctx.lineWidth = isSpike ? 2.5 : 1.5;
        ctx.strokeStyle = isSpike
          ? "rgba(239, 68, 68, 0.95)"
          : "rgba(6, 182, 212, 0.75)";

        // Glow effect
        ctx.shadowBlur = isSpike ? 10 : 4;
        ctx.shadowColor = isSpike ? "#ef4444" : "#06b6d4";

        const midY = h / 2;
        const amp = isSpike ? 16 + Math.sin(phase * 0.3) * 6 : sec.normalAmp;
        const freq = isSpike ? 0.2 : sec.normalFreq;

        for (let x = startX; x <= endX; x++) {
          const relX = x - startX;
          // Noise injection for realism
          const noise = isSpike ? (Math.random() - 0.5) * 6 : (Math.random() - 0.5) * 1.5;
          const y = midY + Math.sin(relX * freq + phase) * amp + noise;

          if (x === startX) {
            ctx.moveTo(x, y);
          } else {
            ctx.lineTo(x, y);
          }
        }
        ctx.stroke();
        ctx.shadowBlur = 0; // reset
      });

      phase += 0.15;
      animationFrameId = requestAnimationFrame(render);
    };

    render();

    return () => {
      cancelAnimationFrame(animationFrameId);
    };
  }, [hasActiveBreach, breachCameraId]);

  return (
    <div className="mx-4 lg:mx-5 mb-2.5 px-4 py-2 rounded-xl bg-ink-900/90 border border-ink-700/80 backdrop-blur-md flex items-center justify-between gap-4 select-none shadow-sm">
      {/* Title & Status */}
      <div className="flex items-center gap-2.5 shrink-0">
        <div className="p-1.5 rounded-lg border flex items-center justify-center bg-amber-950/50 border-amber-500/50 text-amber-300">
          <Activity className="w-4 h-4" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono font-black text-slate-100 uppercase tracking-wider">
              Sensor Signal Preview
            </span>
            <span
              className={`text-[9px] font-mono font-bold px-1.5 py-0.5 rounded border ${
                "bg-amber-500/20 text-amber-300 border-amber-500/50"
              }`}
            >
              SIMULATION ONLY
            </span>
          </div>
          <p className="text-[10px] font-mono text-slate-400">Illustrative waveform only. No seismic sensor telemetry is connected.</p>
        </div>
      </div>

      {/* Real-time Oscilloscope Canvas */}
      <div className="flex-1 h-9 max-w-xl mx-2 bg-ink-950/90 rounded-lg border border-ink-800 p-1 flex items-center overflow-hidden relative shadow-inner">
        <canvas
          ref={canvasRef}
          width={560}
          height={32}
          className="w-full h-full block"
        />
        {/* Subtle grid lines over oscilloscope */}
        <div className="absolute inset-0 pointer-events-none bg-[linear-gradient(to_right,rgba(255,255,255,0.03)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.03)_1px,transparent_1px)] bg-[size:20px_10px]"></div>
      </div>

      <div className="hidden lg:flex items-center gap-4 text-[10px] font-mono text-amber-300 shrink-0">
        DEMO SIGNAL · NO LIVE SENSOR DATA
      </div>
    </div>
  );
};
