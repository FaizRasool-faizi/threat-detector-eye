import React, { useState } from "react";
import {
  Search,
  Radio,
  Server,
  Camera,
  CheckCircle2,
  X,
  Compass,
  MapPin,
  Shield,
  Layers,
  Sparkles,
  Zap,
  Globe,
  Sliders,
  Check,
} from "lucide-react";
import {
  DiscoveredCameraDTO,
  discoverCctvCameras,
  adoptCctvCamerasBatch,
} from "../services/api";
import { soundManager } from "../utils/audio";

interface CCTVDiscoveryModalProps {
  isOpen: boolean;
  onClose: () => void;
  onCamerasAdopted: () => void;
}

export const CCTVDiscoveryModal: React.FC<CCTVDiscoveryModalProps> = ({
  isOpen,
  onClose,
  onCamerasAdopted,
}) => {
  const [mode, setMode] = useState<"all" | "nvr" | "onvif" | "usb">("nvr");
  const [nvrIp, setNvrIp] = useState<string>("192.168.1.100");
  const [nvrPort, setNvrPort] = useState<number>(554);
  const [channelCount, setChannelCount] = useState<number>(40);
  const [brand, setBrand] = useState<string>("HIKVISION");
  const [username, setUsername] = useState<string>("admin");
  const [password, setPassword] = useState<string>("admin123");
  const [baseLat, setBaseLat] = useState<number>(33.6844);
  const [baseLon, setBaseLon] = useState<number>(73.0479);

  const [isScanning, setIsScanning] = useState<boolean>(false);
  const [isAdopting, setIsAdopting] = useState<boolean>(false);
  const [discoveredCameras, setDiscoveredCameras] = useState<DiscoveredCameraDTO[]>([]);
  const [selectedCamIds, setSelectedCamIds] = useState<Set<string>>(new Set());
  const [adoptionMessage, setAdoptionMessage] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleScan = async () => {
    soundManager.playAck();
    setIsScanning(true);
    setAdoptionMessage(null);

    const result = await discoverCctvCameras({
      mode,
      nvr_ip: nvrIp,
      nvr_port: nvrPort,
      channel_count: channelCount,
      brand,
      username,
      password,
      base_lat: baseLat,
      base_lon: baseLon,
    });

    setIsScanning(false);
    if (result && result.cameras) {
      setDiscoveredCameras(result.cameras);
      setSelectedCamIds(new Set(result.cameras.map((c) => c.id)));
      soundManager.playTargetLock();
    }
  };

  const handleToggleSelectAll = () => {
    if (selectedCamIds.size === discoveredCameras.length) {
      setSelectedCamIds(new Set());
    } else {
      setSelectedCamIds(new Set(discoveredCameras.map((c) => c.id)));
    }
  };

  const handleToggleSelectOne = (id: string) => {
    const next = new Set(selectedCamIds);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelectedCamIds(next);
  };

  const handleAdoptSelected = async () => {
    soundManager.playAck();
    setIsAdopting(true);
    const toAdopt = discoveredCameras.filter((c) => selectedCamIds.has(c.id));

    const result = await adoptCctvCamerasBatch({
      cameras: toAdopt,
      autostart: true,
    });

    setIsAdopting(false);
    if (result && result.total_adopted > 0) {
      soundManager.playTargetLock();
      setAdoptionMessage(
        `✅ SUCCESS: Successfully adopted ${result.total_adopted} cameras into live TAC-OPS neural grid!`
      );
      setTimeout(() => {
        onCamerasAdopted();
        onClose();
      }, 1500);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4 animate-fade-in font-mono">
      <div className="relative w-full max-w-5xl bg-ink-950/95 border border-cyan-500/50 rounded-2xl shadow-[0_0_50px_rgba(6,182,212,0.3)] flex flex-col max-h-[90vh] overflow-hidden text-slate-100">
        
        {/* Header Bar */}
        <div className="px-6 py-4 border-b border-ink-800 bg-ink-900/90 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-cyan-950/80 border border-cyan-500/50 text-cyan-400 shadow-[0_0_15px_rgba(6,182,212,0.3)]">
              <Radio className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base font-black tracking-widest text-slate-100 uppercase">
                  ZERO-TOUCH CCTV AUTO-DISCOVERY & BULK INGEST
                </h2>
                <span className="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40 text-[10px] font-bold">
                  MIL-STD-188 // LGITE 40+ READY
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Scan local ONVIF/RTSP streams or bulk-adopt 40+ enterprise NVR camera arrays with live GPS coordinates.
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-ink-800 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Configuration Bar */}
        <div className="p-5 border-b border-ink-800 bg-ink-900/40 space-y-4">
          {/* Mode Selector Tabs */}
          <div className="flex items-center gap-2">
            <button
              onClick={() => setMode("nvr")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-bold border transition flex items-center gap-2 ${
                mode === "nvr"
                  ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/80 shadow-[0_0_12px_rgba(6,182,212,0.3)]"
                  : "bg-ink-900 border-ink-700 text-slate-400 hover:text-white"
              }`}
            >
              <Server className="w-4 h-4" />
              LGITE Enterprise NVR Array (1 to 40+ Channels)
            </button>

            <button
              onClick={() => setMode("all")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-bold border transition flex items-center gap-2 ${
                mode === "all"
                  ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/80 shadow-[0_0_12px_rgba(6,182,212,0.3)]"
                  : "bg-ink-900 border-ink-700 text-slate-400 hover:text-white"
              }`}
            >
              <Globe className="w-4 h-4" />
              All-Source Auto Scan (ONVIF + USB + NVR)
            </button>

            <button
              onClick={() => setMode("usb")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-bold border transition flex items-center gap-2 ${
                mode === "usb"
                  ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/80 shadow-[0_0_12px_rgba(6,182,212,0.3)]"
                  : "bg-ink-900 border-ink-700 text-slate-400 hover:text-white"
              }`}
            >
              <Camera className="w-4 h-4" />
              Direct USB / Hardware Webcams
            </button>
          </div>

          {/* Parameters Grid */}
          <div className="grid grid-cols-2 md:grid-cols-6 gap-3 text-xs">
            <div>
              <label className="block text-slate-400 text-[10px] uppercase font-bold mb-1">
                NVR / Device IP
              </label>
              <input
                type="text"
                value={nvrIp}
                onChange={(e) => setNvrIp(e.target.value)}
                placeholder="192.168.1.100"
                className="w-full bg-ink-950 border border-ink-700 rounded-lg px-2.5 py-1.5 text-cyan-300 font-mono focus:border-cyan-400 outline-none"
              />
            </div>

            <div>
              <label className="block text-slate-400 text-[10px] uppercase font-bold mb-1">
                RTSP Port
              </label>
              <input
                type="number"
                value={nvrPort}
                onChange={(e) => setNvrPort(Number(e.target.value))}
                className="w-full bg-ink-950 border border-ink-700 rounded-lg px-2.5 py-1.5 text-slate-200 font-mono focus:border-cyan-400 outline-none"
              />
            </div>

            <div>
              <label className="block text-slate-400 text-[10px] uppercase font-bold mb-1">
                Channels Count
              </label>
              <input
                type="number"
                value={channelCount}
                onChange={(e) => setChannelCount(Number(e.target.value))}
                min={1}
                max={64}
                className="w-full bg-ink-950 border border-ink-700 rounded-lg px-2.5 py-1.5 text-amber-300 font-bold font-mono focus:border-cyan-400 outline-none"
              />
            </div>

            <div>
              <label className="block text-slate-400 text-[10px] uppercase font-bold mb-1">
                Manufacturer Brand
              </label>
              <select
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
                className="w-full bg-ink-950 border border-ink-700 rounded-lg px-2.5 py-1.5 text-slate-200 font-mono focus:border-cyan-400 outline-none"
              >
                <option value="HIKVISION">Hikvision</option>
                <option value="DAHUA">Dahua</option>
                <option value="UNIVIEW">Uniview</option>
                <option value="GENERIC">Generic ONVIF</option>
              </select>
            </div>

            <div>
              <label className="block text-slate-400 text-[10px] uppercase font-bold mb-1">
                Base GPS Latitude
              </label>
              <input
                type="number"
                step="0.0001"
                value={baseLat}
                onChange={(e) => setBaseLat(Number(e.target.value))}
                className="w-full bg-ink-950 border border-ink-700 rounded-lg px-2.5 py-1.5 text-emerald-300 font-mono focus:border-cyan-400 outline-none"
              />
            </div>

            <div>
              <label className="block text-slate-400 text-[10px] uppercase font-bold mb-1">
                Base GPS Longitude
              </label>
              <input
                type="number"
                step="0.0001"
                value={baseLon}
                onChange={(e) => setBaseLon(Number(e.target.value))}
                className="w-full bg-ink-950 border border-ink-700 rounded-lg px-2.5 py-1.5 text-emerald-300 font-mono focus:border-cyan-400 outline-none"
              />
            </div>
          </div>

          <div className="flex items-center justify-between pt-1">
            <div className="flex items-center gap-2 text-xs text-slate-400">
              <span>Credentials:</span>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="admin"
                className="w-20 bg-ink-950 border border-ink-700 rounded px-2 py-0.5 text-slate-200 text-xs"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="password"
                className="w-24 bg-ink-950 border border-ink-700 rounded px-2 py-0.5 text-slate-200 text-xs"
              />
            </div>

            <button
              onClick={handleScan}
              disabled={isScanning}
              className="px-5 py-2 rounded-xl bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white font-bold text-xs flex items-center gap-2 shadow-[0_0_20px_rgba(6,182,212,0.4)] transition active:scale-95 disabled:opacity-50"
            >
              <Search className={`w-4 h-4 ${isScanning ? "animate-spin" : ""}`} />
              {isScanning ? "SCANNING LOCAL NETWORK..." : "EXECUTE DISCOVERY & CHANNEL GEN"}
            </button>
          </div>
        </div>

        {/* Results Area */}
        <div className="flex-1 overflow-y-auto p-5 custom-scrollbar">
          {adoptionMessage && (
            <div className="mb-4 p-3 rounded-xl bg-emerald-950/80 border border-emerald-500 text-emerald-200 text-xs flex items-center gap-2 shadow-[0_0_20px_rgba(16,185,129,0.3)] animate-pulse">
              <CheckCircle2 className="w-5 h-5 text-emerald-400 flex-shrink-0" />
              <span>{adoptionMessage}</span>
            </div>
          )}

          {discoveredCameras.length === 0 ? (
            <div className="h-64 grid place-items-center text-center text-slate-400">
              <div>
                <Radio className="w-12 h-12 text-slate-600 mx-auto mb-3 animate-pulse" />
                <p className="text-sm font-bold text-slate-300">NO CAMERAS DISCOVERED YET</p>
                <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto">
                  Click "EXECUTE DISCOVERY & CHANNEL GEN" above to probe local ONVIF streams or generate the 40-channel LGITE tactical array.
                </p>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between text-xs text-slate-400 pb-2 border-b border-ink-800">
                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={selectedCamIds.size === discoveredCameras.length && discoveredCameras.length > 0}
                    onChange={handleToggleSelectAll}
                    className="rounded border-ink-700 bg-ink-900 text-cyan-500 focus:ring-0 cursor-pointer"
                  />
                  <span className="font-bold text-slate-200">
                    DISCOVERED CCTV CAMERAS ({discoveredCameras.length})
                  </span>
                  <span className="text-[10px] text-cyan-400">
                    ({selectedCamIds.size} Selected for Instant Adoption)
                  </span>
                </div>
                <div className="flex items-center gap-3 text-[10px]">
                  <span>Protocol: ONVIF/RTSP</span>
                  <span>Grid: 360° Perimeter Covered</span>
                </div>
              </div>

              {/* Table of Discovered Streams */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {discoveredCameras.map((cam) => {
                  const isSelected = selectedCamIds.has(cam.id);
                  return (
                    <div
                      key={cam.id}
                      onClick={() => handleToggleSelectOne(cam.id)}
                      className={`p-3 rounded-xl border transition-all cursor-pointer flex items-start gap-3 ${
                        isSelected
                          ? "bg-cyan-950/30 border-cyan-500/60 shadow-[0_0_12px_rgba(6,182,212,0.15)]"
                          : "bg-ink-900/50 border-ink-800 hover:border-ink-700 opacity-70"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => handleToggleSelectOne(cam.id)}
                        className="mt-1 rounded border-ink-700 bg-ink-900 text-cyan-500 focus:ring-0 cursor-pointer"
                      />

                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-xs text-slate-100 truncate">
                            {cam.name}
                          </span>
                          <span className="px-1.5 py-0.2 rounded bg-cyan-950 text-cyan-400 border border-cyan-700 text-[9px] font-bold">
                            {cam.brand}
                          </span>
                        </div>

                        <p className="text-[11px] text-slate-400 truncate mt-0.5 font-mono">
                          {cam.stream_url}
                        </p>

                        <div className="mt-2 flex items-center justify-between text-[10px] text-slate-400 pt-1 border-t border-ink-800/80">
                          <div className="flex items-center gap-1.5 text-emerald-400">
                            <MapPin className="w-3 h-3" />
                            <span>
                              {cam.gps_latitude.toFixed(4)}°N, {cam.gps_longitude.toFixed(4)}°E
                            </span>
                          </div>
                          <div className="flex items-center gap-2 text-cyan-400">
                            <Compass className="w-3 h-3" />
                            <span>{cam.azimuth_deg}° Azimuth</span>
                            <span className="text-slate-500">•</span>
                            <span>{cam.range_meters}m Range</span>
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Footer Actions */}
        <div className="px-6 py-4 border-t border-ink-800 bg-ink-900/90 flex items-center justify-between">
          <div className="text-xs text-slate-400">
            {selectedCamIds.size > 0 ? (
              <span className="text-cyan-300 font-bold">
                Ready to ingest {selectedCamIds.size} high-definition channels into YOLOv11 Multi-Camera Coordinator.
              </span>
            ) : (
              <span>Select cameras above to adopt them.</span>
            )}
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={onClose}
              className="px-4 py-2 rounded-xl border border-slate-700 text-slate-300 hover:bg-slate-800 text-xs font-bold transition"
            >
              CANCEL
            </button>

            <button
              onClick={handleAdoptSelected}
              disabled={selectedCamIds.size === 0 || isAdopting}
              className="px-6 py-2 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white font-bold text-xs flex items-center gap-2 shadow-[0_0_20px_rgba(16,185,129,0.4)] transition active:scale-95 disabled:opacity-50"
            >
              <Zap className="w-4 h-4" />
              {isAdopting
                ? "ADOPTING & INITIALIZING GRID..."
                : `ADOPT ALL SELECTED (${selectedCamIds.size}) CAMERAS`}
            </button>
          </div>
        </div>

      </div>
    </div>
  );
};
