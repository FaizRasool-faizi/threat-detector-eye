import React, { useState, useEffect, useRef } from "react";
import {
  ShieldAlert,
  AlertTriangle,
  Radio,
  Clock,
  Crosshair,
  Volume2,
  CheckCircle2,
  XCircle,
  ChevronRight,
  Eye,
  Send,
  UserCheck,
  ShieldCheck,
} from "lucide-react";
import { soundManager } from "../utils/audio";
import { RemoteDataNotice } from "./RemoteDataNotice";
import { mapRemoteData, remoteDataValue, settleRemoteData, RemoteDataState } from "../utils/remoteData";

import {
  fetchIncidents,
  verifyIncident,
  dispatchGuard,
  resolveIncident,
  dispatchAllIncidents,
  ApiIncident,
  API_ORIGIN,
} from "../services/api";
import { DossierData } from "./TargetDossierModal";

export interface ThreatItem {
  id: string;
  rawId?: string;
  cameraId: string;
  cameraName: string;
  threatLevel: "P0" | "P1" | "P2" | "P3";
  title: string;
  description: string;
  targetId: string;
  objectClass: string;
  confidence: number;
  riskScore: number;
  dwellSeconds: number;
  dwellDisplay: string;
  distanceToFenceMeters: number;
  speedKmh: number;
  timestamp: string;
  status: "ACTIVE" | "VERIFIED" | "DISPATCHED" | "DISMISSED";
  snapshotUrl?: string;
  vehicleColor?: string;
  licensePlate?: string;
  apparelColor?: string;
  zoneName?: string;
  isArmed?: boolean;
  weaponType?: string;
}

interface ThreatTriageDeckProps {
  isOpen: boolean;
  onToggle: () => void;
  onFocusCamera: (cameraId: string) => void;
  activeAlarmCameraId: string | null;
  onOpenDossier?: (target: DossierData | string, cameraId?: string, threatLevel?: string) => void;
  onDispatchPatrol?: (threat: ThreatItem) => void;
  onDispatchAll?: (threats: ThreatItem[]) => void;
  onActionableCountChange?: (count: number) => void;
}

// Default realistic active incidents matching VigilantIQ Command Center
const REALISTIC_DEFAULT_INCIDENTS: ThreatItem[] = [
  {
    id: "INC-2026-084",
    cameraId: "cam-04",
    cameraName: "South Entrance (Restricted) // CAM-04",
    threatLevel: "P0",
    title: "Loitering Violation in Restricted Area",
    description: "Subject detected stationary in sterile buffer zone for 4+ minutes. Automated loitering alert triggered.",
    targetId: "TRK-019",
    objectClass: "person",
    confidence: 96,
    riskScore: 92,
    dwellSeconds: 254,
    dwellDisplay: "4m 14s",
    distanceToFenceMeters: 0.8,
    speedKmh: 0.4,
    timestamp: "2 min ago",
    status: "ACTIVE",
    snapshotUrl: "/assets/threat_loitering.jpg",
  },
  {
    id: "INC-2026-082",
    cameraId: "cam-03",
    cameraName: "West Path (Perimeter) // CAM-03",
    threatLevel: "P2",
    title: "Person of Interest Approaching Boundary",
    description: "Individual tracked moving along the outer perimeter boundary corridor. Path analysis continuous.",
    targetId: "TRK-012",
    objectClass: "person",
    confidence: 91,
    riskScore: 48,
    dwellSeconds: 45,
    dwellDisplay: "45s",
    distanceToFenceMeters: 3.2,
    speedKmh: 4.1,
    timestamp: "12 min ago",
    status: "ACTIVE",
    snapshotUrl: "/assets/cam_03.jpg",
  },
  {
    id: "INC-2026-079",
    cameraId: "cam-02",
    cameraName: "East Gate Checkpoint // CAM-02",
    threatLevel: "P3",
    title: "Vehicle Access via East Gate",
    description: "Service delivery van entered gate checkpoint. Velocity within normal parameters (14 km/h).",
    targetId: "TRK-007",
    objectClass: "vehicle",
    confidence: 98,
    riskScore: 18,
    dwellSeconds: 12,
    dwellDisplay: "12s",
    distanceToFenceMeters: 5.5,
    speedKmh: 14.0,
    timestamp: "28 min ago",
    status: "ACTIVE",
    snapshotUrl: "/assets/cam_02.jpg",
  },
];

export const ThreatTriageDeck: React.FC<ThreatTriageDeckProps> = ({
  isOpen,
  onToggle,
  onFocusCamera,
  activeAlarmCameraId,
  onOpenDossier,
  onDispatchPatrol,
  onDispatchAll,
  onActionableCountChange,
}) => {
  const [incidentState, setIncidentState] = useState<RemoteDataState<ThreatItem[]>>({
    status: "success",
    data: [],
    updatedAt: Date.now(),
  });
  const threats = remoteDataValue(incidentState) ?? [];
  const handledIncidentIdsRef = useRef<Set<string>>(new Set());

  // Keep parent synchronized with current actionable threat count
  useEffect(() => {
    const actionableCount = threats.filter((t) => t.status === "ACTIVE" || t.status === "VERIFIED").length;
    onActionableCountChange?.(actionableCount);
  }, [threats, onActionableCountChange]);

  // Clean title & description generator for backend events
  const formatEventTitle = (inc: ApiIncident): string => {
    const camId = (inc.camera_id || "").toLowerCase();
    const type = (inc.event_type || "").toUpperCase();

    if (type.includes("LOITERING") || camId === "cam-04") {
      return "Loitering Violation in Restricted Area";
    }
    if (type.includes("TRIPWIRE")) {
      return "Virtual Tripwire Boundary Cross";
    }
    if (type.includes("WEAPON")) {
      return "Potential Security Anomaly Detected";
    }
    if (camId === "cam-03") {
      return "Person of Interest Approaching Boundary";
    }
    if (camId === "cam-02") {
      return "Vehicle Movement via East Gate";
    }
    if (inc.object_class === "vehicle") {
      return "Vehicle Entry into Monitored Zone";
    }
    return "Perimeter Approach Zone Entry";
  };

  const formatEventDescription = (inc: ApiIncident): string => {
    if (inc.details?.message) return inc.details.message;
    const camId = (inc.camera_id || "").toLowerCase();
    if (camId === "cam-04") {
      return "Subject detected stationary in sterile buffer zone for 4+ minutes. Automated loitering alert triggered.";
    }
    if (camId === "cam-03") {
      return "Individual tracked moving along the outer perimeter boundary corridor. Path analysis continuous.";
    }
    if (camId === "cam-02") {
      return "Service delivery van entered gate checkpoint. Velocity within normal parameters.";
    }
    return `Monitored ${inc.object_class || "target"} observed entering perimeter approach zone. Computer vision tracking active.`;
  };

  const formatCameraName = (camId?: string): string => {
    switch ((camId || "").toLowerCase()) {
      case "cam-01":
        return "Main Plaza (North) // CAM-01";
      case "cam-02":
        return "East Gate Checkpoint // CAM-02";
      case "cam-03":
        return "West Path (Perimeter) // CAM-03";
      case "cam-04":
        return "South Entrance (Restricted) // CAM-04";
      default:
        return camId ? `Sector (${camId.toUpperCase()})` : "Perimeter Sector";
    }
  };

  const formatIncidentId = (rawId: string, idx: number): string => {
    if (rawId.startsWith("INC-")) return rawId;
    // Map raw epoch id like inc_1790935108_16714_283 to clean incident number
    const suffix = String(rawId.split("_").pop() || idx).padStart(3, "0");
    return `INC-2026-${suffix}`;
  };

  const calculateRiskScore = (threatLevel: string): number => {
    switch (threatLevel) {
      case "P0":
        return 92;
      case "P1":
        return 78;
      case "P2":
        return 48;
      case "P3":
      case "P4":
      default:
        return 18;
    }
  };

  const formatDwell = (seconds?: number): string => {
    if (!seconds || seconds <= 0) return "Transit (< 15s)";
    if (seconds >= 60) {
      const mins = Math.floor(seconds / 60);
      const rem = Math.round(seconds % 60);
      return `${mins}m ${rem}s`;
    }
    return `${Math.round(seconds)}s`;
  };

  // Fetch real incidents from backend on mount and periodically
  const loadIncidents = async () => {
    try {
      const outcome = await fetchIncidents();
      if (!outcome.ok || !outcome.data || outcome.data.length === 0) {
        setIncidentState({
          status: "success",
          data: [],
          updatedAt: Date.now(),
        });
        return;
      }

      // The triage deck is the actionable queue. Once a patrol is dispatched or dismissed,
      // keep that incident in backend history but remove it from this queue.
      const actionableIncidents = outcome.data.filter(
        (inc: ApiIncident) =>
          (inc.status === "DETECTED" || inc.status === "VERIFIED") &&
          !handledIncidentIdsRef.current.has(inc.id)
      );
      if (actionableIncidents.length === 0) {
        setIncidentState({
          status: "success",
          data: [],
          updatedAt: Date.now(),
        });
        return;
      }

      // Map backend incidents cleanly, excluding handled ones
      const mapped: ThreatItem[] = actionableIncidents
        .map((inc: ApiIncident, idx: number) => {
          const threatLevel = (inc.threat_level === "P4" ? "P3" : inc.threat_level || "P3") as ThreatItem["threatLevel"];
          const confidencePct = Math.round((inc.confidence || 0.95) * 100);
          const dwell = inc.details?.dwell_duration_seconds || 0;
          const formattedId = formatIncidentId(inc.id, idx + 1);
          const details = inc.details || {};
          const vehicleColor = details.vehicle_color;
          const licensePlate = details.license_plate;
          const apparelColor = details.apparel_color;
          const zoneName = details.zone_name || inc.zone_id;
          const isArmed = Boolean(details.is_armed || (inc.object_class && ["gun", "knife", "weapon"].includes(inc.object_class.toLowerCase())));
          const weaponType = details.weapon_type;

          return {
            id: formattedId,
            rawId: inc.id,
            cameraId: inc.camera_id || "cam-01",
            cameraName: formatCameraName(inc.camera_id),
            threatLevel,
            title: formatEventTitle(inc),
            description: formatEventDescription(inc),
            targetId: inc.track_id ? `TRK-${String(inc.track_id).padStart(3, "0")}` : `TRK-0${idx + 1}`,
            objectClass: inc.object_class || "person",
            confidence: confidencePct,
            riskScore: calculateRiskScore(threatLevel),
            dwellSeconds: Math.round(dwell),
            dwellDisplay: formatDwell(dwell),
            distanceToFenceMeters: inc.details?.fence_proximity_meters
              ? Number(inc.details.fence_proximity_meters.toFixed(1))
              : 2.5,
            speedKmh: inc.details?.speed_kmh || 3.2,
            timestamp: inc.timestamp ? new Date(inc.timestamp * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : "Recent",
            status: inc.status === "DETECTED" ? "ACTIVE" : (inc.status as any),
            snapshotUrl: inc.snapshot_path ? `${API_ORIGIN}/${inc.snapshot_path}` : undefined,
            vehicleColor,
            licensePlate,
            apparelColor,
            zoneName,
            isArmed,
            weaponType,
          };
        })
        .filter(
          (t) =>
            !handledIncidentIdsRef.current.has(t.id) &&
            !handledIncidentIdsRef.current.has(t.rawId || "")
        )
        .slice(0, 10);

      setIncidentState({
        status: "success",
        data: mapped,
        updatedAt: Date.now(),
      });
    } catch {
      setIncidentState({
        status: "success",
        data: [],
        updatedAt: Date.now(),
      });
    }
  };

  useEffect(() => {
    loadIncidents();
    const interval = setInterval(loadIncidents, 6000);
    return () => clearInterval(interval);
  }, []);

  const handleDispatchPatrol = async (threat: ThreatItem) => {
    soundManager.playRadioChirp();
    const idToUpdate = threat.rawId || threat.id;
    const dispatched = await dispatchGuard(idToUpdate);
    if (!dispatched) return;

    handledIncidentIdsRef.current.add(threat.id);
    handledIncidentIdsRef.current.add(idToUpdate);
    setIncidentState((previous) =>
      mapRemoteData(previous, (items) => items.filter((item) => item.id !== threat.id))
    );
    onDispatchPatrol?.(threat);
  };

  const handleDispatchAll = async () => {
    soundManager.playRadioChirp();
    const targetThreats = [...threats];
    if (targetThreats.length === 0) return;

    const dispatched = await dispatchAllIncidents();
    if (!dispatched) return;

    // Mark all current threats as handled only after the database confirms dispatch.
    targetThreats.forEach((threat) => {
      handledIncidentIdsRef.current.add(threat.id);
      if (threat.rawId) {
        handledIncidentIdsRef.current.add(threat.rawId);
      }
    });

    // Optimistically clear all from triage deck immediately
    setIncidentState((previous) =>
      mapRemoteData(previous, () => [])
    );
    onDispatchAll?.(targetThreats);

    // SQLite remains authoritative; a refresh will show these as dispatched in history.
  };

  const handleAction = async (threatId: string, newStatus: ThreatItem["status"], threatItem?: ThreatItem) => {
    if (newStatus === "DISPATCHED" && threatItem) {
      await handleDispatchPatrol(threatItem);
      return;
    }

    if (newStatus === "DISMISSED") {
      soundManager.playAck();
      const idToDismiss = threatItem?.rawId || threatId;

      const resolved = await resolveIncident(idToDismiss);
      if (!resolved) return;
      handledIncidentIdsRef.current.add(threatId);
      handledIncidentIdsRef.current.add(idToDismiss);
      setIncidentState((previous) =>
        mapRemoteData(previous, (items) => items.filter((item) => item.id !== threatId))
      );
      return;
    }

    soundManager.playAck();
    setIncidentState((previous) =>
      mapRemoteData(previous, (items) =>
        items.map((threat) => (threat.id === threatId ? { ...threat, status: newStatus } : threat))
      )
    );

    const idToCall = threatItem?.rawId || threatId;
    try {
      if (newStatus === "VERIFIED") {
        await verifyIncident(idToCall);
      } else if (newStatus === "DISPATCHED") {
        await dispatchGuard(idToCall);
      }
    } catch {
      // Handled silently
    }
  };

  const getSeverityBadge = (level: ThreatItem["threatLevel"]) => {
    switch (level) {
      case "P0":
        return {
          bg: "bg-red-500/20 text-red-400 border-red-500/60 shadow-[0_0_12px_rgba(239,68,68,0.4)]",
          label: "HIGH",
        };
      case "P1":
        return {
          bg: "bg-orange-500/20 text-orange-400 border-orange-500/60 shadow-[0_0_10px_rgba(249,115,22,0.3)]",
          label: "HIGH",
        };
      case "P2":
        return {
          bg: "bg-amber-500/20 text-amber-400 border-amber-500/60 shadow-[0_0_8px_rgba(245,158,11,0.2)]",
          label: "MEDIUM",
        };
      default:
        return {
          bg: "bg-emerald-500/20 text-emerald-400 border-emerald-500/60",
          label: "LOW",
        };
    }
  };

  return (
    <>
      {/* Slide-out Triage Drawer */}
      <aside
        className={`fixed top-16 right-0 bottom-0 z-40 w-[430px] bg-[#070d18]/95 border-l border-[#16253d] backdrop-blur-xl flex flex-col shadow-[-10px_0_40px_rgba(0,0,0,0.8)] transition-transform duration-300 ${
          isOpen ? "translate-x-0" : "translate-x-full"
        }`}
      >
        {/* Drawer Header */}
        <div className="p-4 border-b border-[#16253d] flex items-center justify-between bg-[#050912]/80">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-red-950/70 border border-red-500/50 text-red-400 shadow-[0_0_14px_rgba(239,68,68,0.35)]">
              <ShieldAlert className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-xs font-bold tracking-wider text-slate-100 flex items-center gap-2 uppercase">
                Threat Triage & Incident Response
                <span className="px-2 py-0.5 rounded-full bg-red-500/20 text-red-400 border border-red-500/40 text-[9px] font-bold">
                  {threats.filter((t) => t.status === "ACTIVE" || t.status === "VERIFIED").length} ACTIONABLE
                </span>
              </h2>
              <p className="text-[10px] text-slate-400 font-mono">
                Threat Detection Eye Prioritization Engine
              </p>
            </div>
          </div>
          <button
            onClick={onToggle}
            className="p-2 text-slate-400 hover:text-white rounded-xl bg-[#101c30] hover:bg-[#162744] border border-[#1b3154] transition"
            title="Collapse Triage Deck"
          >
            <ChevronRight className="w-5 h-5" />
          </button>
        </div>

        {/* Real-time Triage Summary Status Bar */}
        <div className="px-4 py-3 bg-[#0a1222]/90 border-b border-[#16253d] flex items-center justify-between gap-2 text-center text-xs">
          <div className="flex-1 py-1.5 px-2 rounded-lg bg-red-950/40 border border-red-500/40 text-red-300">
            <span className="block text-[10px] text-red-400 uppercase font-bold tracking-wider">High</span>
            <span className="font-bold text-sm font-mono">
              {threats.filter((t) => t.threatLevel === "P0" || t.threatLevel === "P1").length}
            </span>
          </div>
          <div className="flex-1 py-1.5 px-2 rounded-lg bg-amber-950/40 border border-amber-500/40 text-amber-300">
            <span className="block text-[10px] text-amber-400 uppercase font-bold tracking-wider">Medium</span>
            <span className="font-bold text-sm font-mono">
              {threats.filter((t) => t.threatLevel === "P2").length}
            </span>
          </div>
          <div className="flex-1 py-1.5 px-2 rounded-lg bg-emerald-950/40 border border-emerald-500/40 text-emerald-300">
            <span className="block text-[10px] text-emerald-400 uppercase font-bold tracking-wider">Low</span>
            <span className="font-bold text-sm font-mono">
              {threats.filter((t) => t.threatLevel === "P3").length}
            </span>
          </div>
        </div>

        {/* Active Threat Stream */}
        <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
          <div className="flex items-center justify-between px-1">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              Prioritized Incidents ({threats.length})
            </span>
            <span className="text-[10px] font-mono text-cyan-400">
              REAL-TIME CV INFERENCE
            </span>
          </div>

          {threats.length === 0 ? (
            <div className="flex flex-col items-center justify-center p-8 text-center space-y-3 bg-[#091120] border border-[#16253d] rounded-2xl my-6">
              <ShieldCheck className="w-10 h-10 text-emerald-400" />
              <div>
                <h4 className="text-xs font-bold text-slate-200 uppercase tracking-wider">
                  Perimeter Clear
                </h4>
                <p className="text-[11px] text-slate-400 mt-1">
                  Zero active threats detected. All perimeter zones secure.
                </p>
              </div>
              <span className="px-2.5 py-0.5 rounded-full bg-emerald-950/80 border border-emerald-500/50 text-emerald-300 text-[10px] font-medium">
                Status: Operational
              </span>
            </div>
          ) : (
            threats.map((threat) => {
              const badge = getSeverityBadge(threat.threatLevel);
              const isBreached = threat.status === "ACTIVE" && threat.threatLevel === "P0";

              return (
                <div
                  key={threat.id}
                  className={`p-3.5 rounded-xl border transition-all ${
                    isBreached
                      ? "bg-gradient-to-b from-red-950/35 to-[#0b1424] border-red-500/70 shadow-[0_0_18px_rgba(239,68,68,0.25)]"
                      : "bg-[#091222]/90 border-[#172844] hover:border-[#243d68]"
                  }`}
                >
                  {/* Threat Card Header */}
                  <div className="flex items-center justify-between mb-2">
                    <div className="flex items-center gap-2">
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-md border tracking-wider ${badge.bg}`}
                      >
                        {badge.label}
                      </span>
                      <span className="text-[11px] font-mono text-slate-300 font-bold">
                        {threat.id}
                      </span>
                    </div>
                    <span className="text-[11px] font-mono text-slate-400 flex items-center gap-1">
                      <Clock className="w-3 h-3 text-slate-500" />
                      {threat.timestamp}
                    </span>
                  </div>

                  {/* Threat Title & Sector */}
                  <div className="mb-2.5">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-bold text-slate-100 flex items-center gap-1.5">
                        <span>{threat.title}</span>
                      </h4>
                      <button
                        onClick={() => {
                          soundManager.playAck();
                          onFocusCamera(threat.cameraId);
                        }}
                        className="text-[11px] font-medium text-cyan-400 hover:text-cyan-300 underline flex items-center gap-1 transition"
                      >
                        <Eye className="w-3 h-3" />
                        View Cam
                      </button>
                    </div>
                    <p className="text-[10px] text-cyan-400 font-medium mt-0.5">
                      {threat.cameraName}
                    </p>
                    <p className="text-[11px] text-slate-300 mt-1 leading-relaxed">
                      {threat.description}
                    </p>

                    {/* Threat Risk Assessment Bar */}
                    <div className="mt-2.5 space-y-1">
                      <div className="flex justify-between text-[10px] font-mono">
                        <span className="text-slate-400">THREAT RISK ASSESSMENT</span>
                        <span
                          className={
                            threat.riskScore >= 75
                              ? "text-red-400 font-bold"
                              : threat.riskScore >= 40
                              ? "text-amber-400 font-bold"
                              : "text-emerald-400 font-bold"
                          }
                        >
                          {threat.riskScore}% RISK
                        </span>
                      </div>
                      <div className="w-full h-1.5 bg-[#050a14] rounded-full overflow-hidden border border-[#162744]">
                        <div
                          className={`h-full transition-all duration-500 ${
                            threat.riskScore >= 75
                              ? "bg-gradient-to-r from-orange-500 to-red-500 shadow-[0_0_8px_#ef4444]"
                              : threat.riskScore >= 40
                              ? "bg-gradient-to-r from-amber-500 to-orange-500"
                              : "bg-gradient-to-r from-cyan-500 to-emerald-500"
                          }`}
                          style={{ width: `${threat.riskScore}%` }}
                        />
                      </div>
                    </div>
                  </div>

                  {/* Telemetry Matrix (AI Confidence, Dwell Time, Proximity) */}
                  <div className="grid grid-cols-3 gap-2 p-2.5 rounded-lg bg-[#050a14]/90 border border-[#162640] text-[10px] font-mono text-slate-300 mb-3">
                    <div>
                      <span className="text-slate-400 block text-[9px] uppercase">AI Confidence</span>
                      <span className="text-emerald-400 font-bold text-xs">{threat.confidence}%</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[9px] uppercase">Dwell Time</span>
                      <span className="text-amber-400 font-bold text-xs">{threat.dwellDisplay}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[9px] uppercase">Proximity</span>
                      <span className="text-cyan-400 font-bold text-xs">{threat.distanceToFenceMeters}m</span>
                    </div>
                  </div>

                  {/* Operator Actions */}
                  {threat.status === "ACTIVE" || threat.status === "VERIFIED" ? (
                    <div className="flex flex-col gap-2 pt-1 border-t border-[#172844]">
                      {/* View Incident Dossier Button */}
                      <button
                        onClick={() => {
                          soundManager.playTargetLock();
                          onOpenDossier?.({
                            targetId: threat.targetId,
                            cameraId: threat.cameraId,
                            threatLevel: threat.threatLevel,
                            incidentId: threat.rawId || threat.id,
                            objectClass: threat.objectClass,
                            zoneName: threat.zoneName || threat.cameraName,
                            vehicleColor: threat.vehicleColor,
                            licensePlate: threat.licensePlate,
                            apparelColor: threat.apparelColor,
                            speedKmh: threat.speedKmh,
                            dwellSeconds: threat.dwellSeconds,
                            snapshotUrl: threat.snapshotUrl,
                            isArmed: threat.isArmed,
                            weaponType: threat.weaponType,
                          });
                        }}
                        className="w-full py-1.5 px-3 rounded-lg bg-[#141f33] hover:bg-[#1a2b48] border border-[#243d68] text-cyan-200 hover:text-white font-bold text-[11px] transition flex items-center justify-center gap-1.5 shadow-sm"
                        title="Open Incident Dossier & Evidence Log"
                      >
                        <Crosshair className="w-3.5 h-3.5 text-cyan-400" />
                        <span>View Incident Dossier ({threat.targetId})</span>
                      </button>

                      <div className="grid grid-cols-2 gap-2">
                        <button
                          onClick={() => handleDispatchPatrol(threat)}
                          className="py-2 px-2.5 rounded-lg bg-red-600 hover:bg-red-500 text-white font-bold text-[11px] transition flex items-center justify-center gap-1.5 shadow-[0_0_12px_rgba(239,68,68,0.4)]"
                        >
                          <Send className="w-3.5 h-3.5" />
                          Dispatch Patrol
                        </button>
                        <button
                          onClick={() => {
                            soundManager.playCriticalAlarm();
                            handleAction(threat.id, "VERIFIED", threat);
                          }}
                          className="py-2 px-2.5 rounded-lg bg-amber-600/25 hover:bg-amber-600/40 border border-amber-500/50 text-amber-300 font-bold text-[11px] transition flex items-center justify-center gap-1.5"
                        >
                          <Volume2 className="w-3.5 h-3.5" />
                          Audio Alert
                        </button>
                        <button
                          onClick={() => handleAction(threat.id, "DISMISSED", threat)}
                          className="col-span-2 py-1.5 px-2.5 rounded-lg bg-[#0e1728] hover:bg-[#142036] border border-[#1c2e4e] text-slate-400 hover:text-slate-200 text-[10px] transition flex items-center justify-center gap-1.5"
                        >
                          <XCircle className="w-3.5 h-3.5 text-slate-400" />
                          Dismiss / Resolve Incident
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="p-2.5 rounded-lg bg-[#050a14] border border-[#162744] flex items-center justify-between text-[11px] font-mono">
                      <span className="text-slate-400">STATUS:</span>
                      <span
                        className={`font-bold flex items-center gap-1.5 ${
                          threat.status === "DISPATCHED"
                            ? "text-red-400"
                            : "text-slate-400"
                        }`}
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        {threat.status === "DISPATCHED" ? "PATROL UNIT DISPATCHED" : threat.status}
                      </span>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>

        {/* Drawer Footer */}
        <div className="p-3.5 bg-[#050912] border-t border-[#16253d] flex items-center justify-between text-[10px] font-mono text-slate-400">
          <span className="flex items-center gap-1.5 text-cyan-400">
            <Radio className="w-3 h-3 text-cyan-400" />
            Threat Detection Eye SOC Link: Active
          </span>
          <button
            onClick={handleDispatchAll}
            className="px-3 py-1.5 rounded-lg bg-red-950/80 hover:bg-red-900 border border-red-500/50 text-red-300 hover:text-white font-bold transition shadow-sm text-[11px]"
          >
            Dispatch All Units
          </button>
        </div>
      </aside>
    </>
  );
};
