import React, { useEffect, useState } from "react";
import {
  User,
  Car,
  AlertTriangle,
  HeartPulse,
  Play,
  Maximize2,
  MoreHorizontal,
  ShieldAlert,
} from "lucide-react";
import { soundManager } from "../utils/audio";
import { ApiIncident, fetchIncidents } from "../services/api";
import { DossierData } from "./TargetDossierModal";

interface ActivityItem {
  id: string;
  time: string;
  icon: React.ElementType;
  iconColor: string;
  dotColor: string;
  title: string;
  location: string;
  badge: string;
  badgeVariant: "normal" | "healthy" | "high";
  thumbnail?: string;
  category: "people" | "vehicles" | "events";
  cameraId: string;
  targetId: string;
  threatLevel: string;
  objectClass: string;
  vehicleColor?: string;
  licensePlate?: string;
  apparelColor?: string;
  speedKmh?: number;
  dwellSeconds?: number;
  isArmed?: boolean;
  weaponType?: string;
}

interface AegisActivityFeedProps {
  onOpenDossier?: (target: DossierData | string, cameraId?: string, threatLevel?: string) => void;
  onOpenGISMap?: () => void;
  onViewCamera?: (cameraId: string) => void;
  incidentCount?: number;
}

export const AegisActivityFeed: React.FC<AegisActivityFeedProps> = ({
  onOpenDossier,
  onOpenGISMap,
  onViewCamera,
}) => {
  const [selectedFilter, setSelectedFilter] = useState<"All" | "People" | "Vehicles" | "Events">("All");
  const [incidents, setIncidents] = useState<ApiIncident[]>([]);
  const [feedStatus, setFeedStatus] = useState<"checking" | "live" | "stale">("checking");
  const [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let inFlight = false;
    const load = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const result = await fetchIncidents();
        if (!cancelled) {
          if (result.ok && result.data) {
            setIncidents(result.data);
            setFeedStatus("live");
          } else {
            setFeedStatus("stale");
          }
        }
      } catch {
        if (!cancelled) setFeedStatus("stale");
      } finally {
        inFlight = false;
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), 6000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  // Home operator queue includes DETECTED, VERIFIED, and GUARD_DISPATCHED incidents.
  // If no incidents are currently active, show recent incidents so snapshot evidence remains visible.
  const activeQueue = incidents.filter(
    (incident) =>
      incident.status === "DETECTED" ||
      incident.status === "VERIFIED" ||
      incident.status === "GUARD_DISPATCHED"
  );
  const homeIncidents = (activeQueue.length > 0 ? activeQueue : incidents).slice(0, 8);
  const activities: ActivityItem[] = homeIncidents.map((incident) => {
    const objectClass = (incident.object_class || "").toLowerCase();
    const isVehicle = ["car", "truck", "bus", "motorcycle", "vehicle"].includes(objectClass);
    const isResolved = incident.status === "RESOLVED" || incident.status === "FALSE_ALARM";
    const isDispatched = incident.status === "GUARD_DISPATCHED";
    const isVerified = incident.status === "VERIFIED";
    const cameraId = incident.camera_id || "cam-01";
    const targetId = incident.track_id != null
      ? `TRK-${String(incident.track_id).padStart(3, "0")}`
      : incident.id;
    const rawPath = incident.thumbnail_path || incident.snapshot_path || "";
    let thumbnail: string | undefined = undefined;
    if (rawPath) {
      const p = rawPath.replace(/\\/g, "/");
      if (/^https?:\/\//i.test(p)) {
        thumbnail = p;
      } else if (p.startsWith("/")) {
        thumbnail = p;
      } else if (p.includes("outputs/snapshots/")) {
        thumbnail = `/outputs/snapshots/${p.split("outputs/snapshots/")[1]}`;
      } else {
        thumbnail = `/api/v1/incidents/${incident.id}/thumbnail`;
      }
    } else {
      thumbnail = `/api/v1/incidents/${incident.id}/thumbnail`;
    }
    const highPriority = incident.threat_level === "P0" || incident.threat_level === "P1";
    const details = incident.details || {};
    const vehicleColor = details.vehicle_color;
    const licensePlate = details.license_plate;
    const apparelColor = details.apparel_color;
    const speedKmh = details.speed_kmh;
    const dwellSeconds = details.dwell_duration_seconds;
    const isArmed = Boolean(details.is_armed || (objectClass && ["gun", "knife", "weapon"].includes(objectClass)));
    const weaponType = details.weapon_type;

    return {
      id: incident.id,
      time: incident.timestamp ? new Date(incident.timestamp * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "Recent",
      icon: isResolved ? HeartPulse : isDispatched ? ShieldAlert : isVehicle ? Car : objectClass === "person" ? User : AlertTriangle,
      iconColor: isResolved ? "text-emerald-400" : isDispatched ? "text-amber-400" : isVehicle ? "text-blue-400" : "text-cyan-400",
      dotColor: isResolved ? "bg-emerald-400" : isDispatched ? "bg-amber-400 animate-pulse" : highPriority ? "bg-red-400 animate-pulse" : "bg-cyan-400",
      title: incident.details?.message || (incident.event_type || "Incident reported").replace(/_/g, " "),
      location: incident.details?.zone_name || incident.zone_id || cameraId.toUpperCase(),
      badge: isResolved ? incident.status.replace("_", " ") : isDispatched ? "DISPATCHED" : isVerified ? "VERIFIED" : incident.threat_level,
      badgeVariant: isResolved ? "healthy" : (highPriority || isDispatched) ? "high" : "normal",
      thumbnail,
      category: isVehicle ? "vehicles" : objectClass === "person" ? "people" : "events",
      cameraId,
      targetId,
      threatLevel: incident.threat_level || "P3",
      objectClass: incident.object_class || "person",
      vehicleColor,
      licensePlate,
      apparelColor,
      speedKmh,
      dwellSeconds,
      isArmed,
      weaponType,
    };
  });

  const spotlight = activities.find((item) => item.id === selectedIncidentId) || activities[0];

  const openDossierFor = (item?: ActivityItem) => {
    if (!onOpenDossier || !item) return;
    onOpenDossier({
      targetId: item.targetId,
      cameraId: item.cameraId,
      threatLevel: item.threatLevel,
      incidentId: item.id,
      objectClass: item.objectClass,
      zoneName: item.location,
      vehicleColor: item.vehicleColor,
      licensePlate: item.licensePlate,
      apparelColor: item.apparelColor,
      speedKmh: item.speedKmh,
      dwellSeconds: item.dwellSeconds,
      snapshotUrl: item.thumbnail,
      isArmed: item.isArmed,
      weaponType: item.weaponType,
    });
  };

  const filtered = activities.filter((item) => {
    if (selectedFilter === "All") return true;
    if (selectedFilter === "People") return item.category === "people";
    if (selectedFilter === "Vehicles") return item.category === "vehicles";
    if (selectedFilter === "Events") return item.category === "events";
    return true;
  });

  return (
    <div className="flex flex-col h-full bg-[#070c18] border border-[#142642] rounded-3xl overflow-hidden shadow-[0_4px_28px_rgba(0,0,0,0.6)]">
      {/* Top Header & Filter Pills */}
      <div className="px-5 py-3 border-b border-[#142642] flex items-center justify-between gap-3 bg-[#091222]/80">
        <div className="flex items-center gap-4">
          <h2 className="text-sm font-bold text-white tracking-wide font-sans">Active Incidents</h2>

          {/* Filter Pills */}
          <div className="flex items-center gap-1.5">
            {(["All", "People", "Vehicles", "Events"] as const).map((filter) => {
              const isActive = selectedFilter === filter;
              return (
                <button
                  key={filter}
                  onClick={() => {
                    soundManager.playAck();
                    setSelectedFilter(filter);
                  }}
                  className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                    isActive
                      ? "bg-gradient-to-r from-cyan-600/30 to-blue-600/30 text-cyan-300 border border-cyan-500/60 shadow-[0_0_12px_rgba(6,182,212,0.3)]"
                      : "bg-[#091426] text-slate-400 border border-[#172947] hover:text-white"
                  }`}
                >
                  {filter}
                </button>
              );
            })}
          </div>
        </div>

        {/* Live Status indicator */}
        <div className={`flex items-center gap-1.5 text-xs font-medium ${feedStatus === "live" ? "text-emerald-400" : "text-amber-400"}`} role="status">
          <span className={`w-2 h-2 rounded-full ${feedStatus === "live" ? "bg-emerald-400 animate-pulse" : "bg-amber-400"}`} />
          <span>{feedStatus === "live" ? "Live" : feedStatus === "checking" ? "Checking" : "Stale"}</span>
        </div>
      </div>

      {/* Main Content: Timeline List (Left) + Spotlight Card (Right) */}
      <div className="p-4 grid grid-cols-1 lg:grid-cols-12 gap-4 flex-1 items-stretch min-h-0 bg-[#060a14]">
        {/* Left Column: 4 Timeline items */}
        <div className="lg:col-span-7 flex flex-col justify-between gap-2.5">
          {filtered.map((item) => {
            const Icon = item.icon;
            const isHigh = item.badgeVariant === "high";
            const isDispatched = item.badge === "DISPATCHED";
            const isSelected = spotlight?.id === item.id;

            return (
              <div
                key={item.id}
                onClick={() => {
                  soundManager.playAck();
                  setSelectedIncidentId(item.id);
                }}
                onDoubleClick={() => {
                  soundManager.playAck();
                  openDossierFor(item);
                }}
                className={`p-2.5 rounded-2xl bg-[#091222]/90 border ${
                  isSelected
                    ? "border-cyan-500/80 bg-[#0c1a30] shadow-[0_0_15px_rgba(6,182,212,0.2)]"
                    : "border-[#142642] hover:border-cyan-500/40"
                } flex items-center justify-between gap-3 cursor-pointer transition group`}
              >
                <div className="flex items-center gap-3">
                  {/* Timestamp & Dot */}
                  <div className="flex items-center gap-2">
                    <span className={`w-2 h-2 rounded-full ${item.dotColor} shrink-0`} />
                    <span className="text-[11px] font-mono text-slate-400 font-semibold">
                      {item.time}
                    </span>
                  </div>

                  {/* Icon Circle */}
                  <div className="w-8 h-8 rounded-full bg-[#101c33] border border-[#1a2e4e] flex items-center justify-center shrink-0">
                    <Icon className={`w-4 h-4 ${item.iconColor}`} />
                  </div>

                  {/* Title & Location */}
                  <div className="flex flex-col text-left leading-tight">
                    <span className="text-xs font-bold text-slate-100 group-hover:text-cyan-300 transition">
                      {item.title}
                    </span>
                    <span className="text-[10px] text-slate-400">
                      {item.location}
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  {/* Status Badge */}
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border ${
                      isDispatched
                        ? "bg-amber-950/70 border-amber-500/70 text-amber-300 animate-pulse shadow-[0_0_8px_rgba(245,158,11,0.25)]"
                        : isHigh
                        ? "bg-red-950/60 border-red-500/60 text-red-400 animate-pulse"
                        : item.badgeVariant === "healthy"
                        ? "bg-emerald-950/60 border-emerald-500/60 text-emerald-400"
                        : "bg-teal-950/60 border-teal-500/40 text-teal-300"
                    }`}
                  >
                    {item.badge}
                  </span>

                  {/* Mini Snapshot Thumbnail */}
                  <div className="w-12 h-8 rounded-lg overflow-hidden border border-[#172b49] shrink-0 bg-black">
                    {item.thumbnail ? (
                      <img
                        src={item.thumbnail}
                        alt="Incident evidence"
                        className="w-full h-full object-cover"
                        onError={(e) => {
                          const img = e.currentTarget;
                          if (!img.src.includes("/snapshot")) {
                            img.src = `/api/v1/incidents/${item.id}/snapshot`;
                          } else {
                            img.style.display = "none";
                          }
                        }}
                      />
                    ) : (
                      <div className="w-full h-full grid place-items-center text-[9px] text-slate-600">NO IMAGE</div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
          {filtered.length === 0 && <div className="flex-1 grid place-items-center text-xs text-slate-500">No active incidents require attention.</div>}
        </div>

        {/* Right Column: Featured Event Spotlight Card */}
        <div className="lg:col-span-5 flex flex-col rounded-2xl bg-[#091222]/90 border border-[#142642] overflow-hidden p-3 gap-2.5 shadow-md">
          {spotlight ? <>
          {/* Spotlight Snapshot with Red Bounding Box */}
          <div className="relative w-full h-36 rounded-xl overflow-hidden bg-black border border-[#172b49] group">
            {spotlight.thumbnail ? (
              <img
                src={spotlight.thumbnail}
                alt="Latest incident evidence"
                className="w-full h-full object-cover"
                onError={(e) => {
                  const img = e.currentTarget;
                  if (!img.src.includes("/snapshot")) {
                    img.src = `/api/v1/incidents/${spotlight.id}/snapshot`;
                  } else {
                    img.style.display = "none";
                  }
                }}
              />
            ) : (
              <div className="w-full h-full grid place-items-center text-xs text-slate-500">No incident image available</div>
            )}

            {/* Maximize Icon */}
            <button
              onClick={() => {
                soundManager.playAck();
                openDossierFor(spotlight);
              }}
              className="absolute top-2 right-2 p-1 rounded-lg bg-black/60 hover:bg-slate-800 text-slate-300 hover:text-white transition"
            >
              <Maximize2 className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Details & Actions */}
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center gap-2"><span className="px-2 py-0.5 rounded bg-cyan-700/80 text-white text-[10px] font-bold uppercase tracking-wider">{spotlight.threatLevel}</span></div>

            <div className="flex flex-col text-left leading-tight">
              <h3 className="text-xs font-bold text-white">
                {spotlight.title}
              </h3>
              <span className="text-[11px] text-slate-400 mt-0.5">
                {spotlight.location} · {spotlight.time} · {spotlight.badge}
              </span>
            </div>

            {/* Action Buttons Row */}
            <div className="flex items-center gap-2 pt-1">
              <button
                onClick={() => {
                  soundManager.playAck();
                  onViewCamera?.(spotlight.cameraId);
                }}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-gradient-to-r from-cyan-600/30 to-blue-600/30 border border-cyan-500/60 text-cyan-300 hover:bg-cyan-950/60 text-xs font-semibold shadow-[0_0_12px_rgba(6,182,212,0.25)] transition flex-1 justify-center"
              >
                <Play className="w-3 h-3 fill-current" />
                <span>View Camera</span>
              </button>

              <button
                onClick={() => {
                  soundManager.playAck();
                  onOpenGISMap?.();
                }}
                className="p-1.5 rounded-lg bg-[#0c192e] border border-[#172b49] text-slate-400 hover:text-white transition"
                title="More Options"
              >
                <MoreHorizontal className="w-4 h-4" />
              </button>
            </div>
          </div></> : <div className="flex-1 grid place-items-center text-center text-xs text-slate-500">No incident reports available.</div>}
        </div>
      </div>
    </div>
  );
};
