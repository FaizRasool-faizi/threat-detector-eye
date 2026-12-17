import React, { useState } from "react";
import {
  X,
  Smartphone,
  Video,
  Camera as CamIcon,
  Wifi,
  Save,
  Loader2,
  CheckCircle2,
  AlertTriangle,
  PlugZap,
} from "lucide-react";
import { Camera } from "../types";
import {
  buildAuthenticatedUrl,
  probeStreamUrl,
  saveCamera,
  ProbeResult,
} from "../services/api";

interface SourceConfigModalProps {
  isOpen: boolean;
  onClose: () => void;
  cameras: Camera[];
  onUpdateCamera: (updatedCam: Camera) => void;
}

type SourceKind = "rtsp" | "file" | "webcam";

function inferSourceKind(cam?: Camera): SourceKind {
  const t = (cam?.source_type || "").toLowerCase();
  const url = (cam?.source_url || "").toLowerCase();
  if (t === "webcam" || t === "file" || t === "recorded") {
    return t === "recorded" ? "file" : (t as SourceKind);
  }
  if (url.endsWith(".mp4") || url.includes("recordings/")) return "file";
  if (/^\d+$/.test(url.trim())) return "webcam";
  return "rtsp";
}

export const SourceConfigModal: React.FC<SourceConfigModalProps> = ({
  isOpen,
  onClose,
  cameras,
  onUpdateCamera,
}) => {
  const [selectedCamId, setSelectedCamId] = useState<string>(cameras[0]?.id || "cam-01");
  const currentCam = cameras.find((c) => c.id === selectedCamId) || cameras[0];

  const [camName, setCamName] = useState(currentCam?.name || "");
  const [locationName, setLocationName] = useState(currentCam?.location || "");
  const [sourceType, setSourceType] = useState<SourceKind>("rtsp");
  const [streamUrl, setStreamUrl] = useState("rtsp://192.168.100.42:8554/live/0");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [zonePreset, setZonePreset] = useState(
    "Restricted Fence Boundary (Red) + Transit Corridor (Green)"
  );
  const [busy, setBusy] = useState<"idle" | "probe" | "save">("idle");
  const [statusMsg, setStatusMsg] = useState<string>("");
  const [statusOk, setStatusOk] = useState<boolean | null>(null);
  const [lastProbe, setLastProbe] = useState<ProbeResult | null>(null);

  React.useEffect(() => {
    if (!currentCam) return;
    setCamName(currentCam.name);
    setLocationName(currentCam.location);
    const kind = inferSourceKind(currentCam);
    setSourceType(kind);
    setStreamUrl(
      currentCam.source_url ||
        (kind === "file"
          ? "recordings/input/sample_perimeter.mp4"
          : kind === "webcam"
          ? "0"
          : "rtsp://192.168.100.42:8554/live/0")
    );
    setStatusMsg("");
    setStatusOk(null);
    setLastProbe(null);
    setUsername("");
    setPassword("");
  }, [selectedCamId, isOpen]);

  if (!isOpen) return null;

  const resolveSourceUrl = (): string => {
    if (sourceType === "file") return streamUrl.trim() || "recordings/input/sample_perimeter.mp4";
    if (sourceType === "webcam") return streamUrl.trim() || "0";
    return buildAuthenticatedUrl(streamUrl, username, password);
  };

  const backendSourceType = (): string => {
    if (sourceType === "file") return "file";
    if (sourceType === "webcam") return "webcam";
    return "rtsp";
  };

  const handleProbe = async () => {
    const url = resolveSourceUrl();
    if (!url) {
      setStatusOk(false);
      setStatusMsg("Stream URL is required.");
      return;
    }
    setBusy("probe");
    setStatusMsg("Probing stream...");
    setStatusOk(null);
    try {
      const result = await probeStreamUrl(url);
      setLastProbe(result);
      if (result.is_online) {
        setStatusOk(true);
        setStatusMsg(
          `ONLINE — ${result.width}x${result.height} @ ${result.native_fps.toFixed(1)} FPS (${result.latency_ms} ms)`
        );
      } else {
        setStatusOk(false);
        setStatusMsg(result.error_message || "Probe failed — stream unreachable.");
      }
    } catch (err: any) {
      setStatusOk(false);
      setStatusMsg(err?.message || "Probe request failed.");
    } finally {
      setBusy("idle");
    }
  };

  const handleSave = async () => {
    if (!currentCam) return;
    const url = resolveSourceUrl();
    if (!url) {
      setStatusOk(false);
      setStatusMsg("Stream URL is required.");
      return;
    }
    setBusy("save");
    setStatusMsg("Saving camera to backend...");
    setStatusOk(null);
    try {
      const saved = await saveCamera({
        id: currentCam.id,
        name: camName.trim() || currentCam.id,
        location: locationName.trim(),
        stream_url: url,
        source_type: backendSourceType(),
        fps_target: currentCam.fps_target || 25,
        is_enabled: true,
      });
      onUpdateCamera({
        ...saved,
        source_url: url,
        name: camName.trim() || saved.name,
        location: locationName.trim() || saved.location,
      });
      setStatusOk(true);
      setStatusMsg(`Saved & connected — ${currentCam.id} is live on the camera wall.`);
      setTimeout(() => onClose(), 600);
    } catch (err: any) {
      setStatusOk(false);
      setStatusMsg(err?.message || "Save failed.");
    } finally {
      setBusy("idle");
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-ink-900 border border-ink-700 rounded-xl w-full max-w-3xl overflow-hidden shadow-2xl flex flex-col max-h-[90vh]">
        <div className="px-5 py-4 border-b border-ink-700 flex items-center justify-between bg-ink-850">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-cyan-950/60 border border-cyan-500/60 text-cyan-400">
              <CamIcon className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-100 font-mono">
                CAMERA STREAM CONFIGURATION
              </h2>
              <p className="text-xs text-slate-400 font-mono">
                Manually add RTSP / IP / file / webcam — Test, then Save to backend
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-ink-700 transition-all"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-5 text-xs font-mono">
          <div className="bg-cyan-950/20 border border-cyan-500/30 rounded-lg p-3 text-cyan-300 space-y-2">
            <div className="flex items-center gap-2 font-bold text-cyan-200">
              <Smartphone className="w-4 h-4 text-cyan-400" />
              <span>MANUAL CONNECT GUIDE</span>
            </div>
            <ol className="list-decimal list-inside space-y-1 text-slate-300 text-[11px] leading-relaxed">
              <li>Phone + PC same Wi-Fi. IP Camera app Start Server (RTSP port 8554 typical).</li>
              <li>Select a camera slot below, paste RTSP/HTTP URL, add username/password if needed.</li>
              <li>
                Click <strong>Test Connection</strong>, then <strong>Save &amp; Apply</strong> — stream binds to FastAPI and appears on the wall.
              </li>
            </ol>
          </div>

          <div>
            <label className="block text-slate-400 font-semibold mb-2">
              SELECT CAMERA SLOT:
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {cameras.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setSelectedCamId(c.id)}
                  className={`p-2.5 rounded-lg border text-left transition-all ${
                    selectedCamId === c.id
                      ? "bg-cyan-950/70 border-cyan-500 text-cyan-300 shadow-[0_0_10px_rgba(6,182,212,0.2)]"
                      : "bg-ink-800 border-ink-700 text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <div className="font-bold text-xs">{c.id.toUpperCase()}</div>
                  <div className="text-[10px] text-slate-400 truncate">{c.name}</div>
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <label className="block text-slate-400 font-semibold">INPUT SOURCE TYPE:</label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <button
                type="button"
                onClick={() => {
                  setSourceType("rtsp");
                  setStreamUrl("rtsp://192.168.100.42:8554/live/0");
                }}
                className={`p-3 rounded-lg border flex items-center gap-2.5 transition-all ${
                  sourceType === "rtsp"
                    ? "bg-cyan-950/60 border-cyan-500 text-cyan-300"
                    : "bg-ink-800 border-ink-700 text-slate-400"
                }`}
              >
                <Smartphone className="w-5 h-5 text-cyan-400" />
                <div className="text-left">
                  <div className="font-bold text-xs">Mobile / IP Camera</div>
                  <div className="text-[10px] text-slate-400">RTSP / HTTP URL</div>
                </div>
              </button>

              <button
                type="button"
                onClick={() => {
                  setSourceType("file");
                  setStreamUrl("recordings/input/sample_perimeter.mp4");
                }}
                className={`p-3 rounded-lg border flex items-center gap-2.5 transition-all ${
                  sourceType === "file"
                    ? "bg-amber-950/60 border-amber-500 text-amber-300"
                    : "bg-ink-800 border-ink-700 text-slate-400"
                }`}
              >
                <Video className="w-5 h-5 text-amber-400" />
                <div className="text-left">
                  <div className="font-bold text-xs">Pre-Recorded MP4</div>
                  <div className="text-[10px] text-slate-400">sample_perimeter.mp4</div>
                </div>
              </button>

              <button
                type="button"
                onClick={() => {
                  setSourceType("webcam");
                  setStreamUrl("0");
                }}
                className={`p-3 rounded-lg border flex items-center gap-2.5 transition-all ${
                  sourceType === "webcam"
                    ? "bg-emerald-950/60 border-emerald-500 text-emerald-300"
                    : "bg-ink-800 border-ink-700 text-slate-400"
                }`}
              >
                <CamIcon className="w-5 h-5 text-emerald-400" />
                <div className="text-left">
                  <div className="font-bold text-xs">Built-in / USB Cam</div>
                  <div className="text-[10px] text-slate-400">Device Index #0 / #1</div>
                </div>
              </button>
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="block text-slate-300 font-semibold">
              {sourceType === "file"
                ? "VIDEO FILE PATH:"
                : sourceType === "webcam"
                ? "HARDWARE CAMERA DEVICE INDEX:"
                : "STREAM URL (RTSP / HTTP):"}
            </label>
            <input
              type="text"
              value={streamUrl}
              onChange={(e) => setStreamUrl(e.target.value)}
              className="w-full bg-ink-950 border border-ink-600 rounded-lg px-3 py-2 text-slate-100 font-mono text-xs focus:outline-none focus:border-cyan-500"
              placeholder={
                sourceType === "file"
                  ? "recordings/input/sample_perimeter.mp4"
                  : sourceType === "webcam"
                  ? "0"
                  : "rtsp://192.168.100.42:8554/live/0"
              }
            />
          </div>

          {sourceType === "rtsp" && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label className="block text-slate-300 font-semibold">USERNAME:</label>
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full bg-ink-950 border border-ink-600 rounded-lg px-3 py-2 text-slate-100 font-mono text-xs focus:outline-none focus:border-cyan-500"
                  placeholder="Optional"
                  autoComplete="off"
                />
              </div>
              <div className="space-y-1.5">
                <label className="block text-slate-300 font-semibold">PASSWORD:</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full bg-ink-950 border border-ink-600 rounded-lg px-3 py-2 text-slate-100 font-mono text-xs focus:outline-none focus:border-cyan-500"
                  placeholder="Enter camera password"
                  autoComplete="off"
                />
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <label className="block text-slate-300 font-semibold">CAMERA SECTOR NAME:</label>
              <input
                type="text"
                value={camName}
                onChange={(e) => setCamName(e.target.value)}
                className="w-full bg-ink-950 border border-ink-600 rounded-lg px-3 py-2 text-slate-100 font-mono text-xs focus:outline-none focus:border-cyan-500"
                placeholder="Sector East - Restricted Facility Wall"
              />
            </div>
            <div className="space-y-1.5">
              <label className="block text-slate-300 font-semibold">MONITORED LOCATION:</label>
              <input
                type="text"
                value={locationName}
                onChange={(e) => setLocationName(e.target.value)}
                className="w-full bg-ink-950 border border-ink-600 rounded-lg px-3 py-2 text-slate-100 font-mono text-xs focus:outline-none focus:border-cyan-500"
                placeholder="East Fence Line"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="block text-slate-300 font-semibold">
              ZONE PRESET (display label):
            </label>
            <select
              value={zonePreset}
              onChange={(e) => setZonePreset(e.target.value)}
              className="w-full bg-ink-950 border border-ink-600 rounded-lg px-3 py-2 text-slate-100 font-mono text-xs focus:outline-none focus:border-cyan-500"
            >
              <option value="Restricted Fence Boundary (Red) + Transit Corridor (Green)">
                Outdoor Facility: Restricted Fence + Transit Corridor
              </option>
              <option value="Room / Office Workspace Perimeter">
                Indoor Space: Secure Desk/Doorway + Office Transit
              </option>
              <option value="Full Wide-Angle Perimeter Guard">
                Full Field-of-View Wide Angle Perimeter Guard
              </option>
            </select>
          </div>

          {statusMsg && (
            <div
              className={`flex items-start gap-2 rounded-lg border px-3 py-2 ${
                statusOk === true
                  ? "border-emerald-500/50 bg-emerald-950/30 text-emerald-300"
                  : statusOk === false
                  ? "border-rose-500/50 bg-rose-950/30 text-rose-300"
                  : "border-ink-600 bg-ink-850 text-slate-300"
              }`}
            >
              {statusOk === true ? (
                <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0" />
              ) : statusOk === false ? (
                <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
              ) : (
                <Loader2 className="w-4 h-4 mt-0.5 shrink-0 animate-spin" />
              )}
              <div>
                <div>{statusMsg}</div>
                {lastProbe?.is_online && (
                  <div className="text-[10px] text-slate-400 mt-1">
                    codec={lastProbe.codec || "n/a"} · latency={lastProbe.latency_ms}ms
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="px-5 py-3 border-t border-ink-700 bg-ink-850 flex items-center justify-between gap-3 flex-wrap">
          <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
            <Wifi className="w-3.5 h-3.5 text-emerald-400" />
            <span>
              FastAPI Gateway: <strong className="text-slate-200">PORT 8001</strong>
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={onClose}
              disabled={busy !== "idle"}
              className="px-3.5 py-1.5 rounded-lg border border-ink-600 text-slate-300 hover:bg-ink-700 text-xs font-mono transition-all disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              onClick={handleProbe}
              disabled={busy !== "idle"}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg border border-amber-500/60 text-amber-200 hover:bg-amber-950/40 text-xs font-mono transition-all disabled:opacity-50"
            >
              {busy === "probe" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <PlugZap className="w-3.5 h-3.5" />
              )}
              TEST CONNECTION
            </button>
            <button
              onClick={handleSave}
              disabled={busy !== "idle"}
              className="flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-mono font-bold shadow-[0_0_12px_rgba(6,182,212,0.4)] transition-all disabled:opacity-50"
            >
              {busy === "save" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Save className="w-3.5 h-3.5" />
              )}
              SAVE &amp; APPLY STREAM
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
