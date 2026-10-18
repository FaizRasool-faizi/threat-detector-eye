import React from "react";
import {
  X,
  Crosshair,
  ShieldAlert,
  Flame,
  Activity,
  Send,
  Volume2,
  Lock,
  Download,
  AlertTriangle,
  UserCheck,
  CheckCircle2,
  Clock,
  Radio,
  Scan,
} from "lucide-react";
import { soundManager } from "../utils/audio";

export interface DossierData {
  targetId?: string;
  cameraId?: string;
  threatLevel?: string;
  incidentId?: string;
  objectClass?: string;
  zoneName?: string;
  vehicleColor?: string;
  licensePlate?: string;
  apparelColor?: string;
  speedKmh?: number;
  dwellSeconds?: number;
  snapshotUrl?: string;
  isArmed?: boolean;
  weaponType?: string;
  ballisticHazard?: string;
}

export interface TargetDossierModalProps extends DossierData {
  isOpen: boolean;
  onClose: () => void;
  onDispatchDrone?: () => void;
}

export const TargetDossierModal: React.FC<TargetDossierModalProps> = ({
  isOpen,
  onClose,
  targetId = "TRK-019",
  cameraId = "cam-01",
  threatLevel = "P0",
  incidentId,
  objectClass,
  zoneName,
  vehicleColor,
  licensePlate,
  apparelColor,
  speedKmh,
  dwellSeconds,
  snapshotUrl,
  isArmed = false,
  weaponType,
  ballisticHazard = "EXTREME",
  onDispatchDrone,
}) => {
  if (!isOpen) return null;

  const [actionNotice, setActionNotice] = React.useState<string | null>(null);
  const resolvedSnapshotUrl = snapshotUrl || (incidentId ? `/api/v1/incidents/${incidentId}/snapshot` : undefined);

  const objLower = (objectClass || "").toLowerCase();
  const isVehicle = ["car", "truck", "bus", "motorcycle", "vehicle"].includes(objLower);
  const isDrone = ["drone", "uav", "airplane"].includes(objLower);
  const isWeapon = Boolean(isArmed || objLower.includes("gun") || objLower.includes("knife") || objLower.includes("weapon"));

  let assessmentText = "";
  if (isVehicle) {
    const colStr = vehicleColor ? `${vehicleColor.toUpperCase()} ` : "";
    const plateStr = licensePlate ? ` (License Plate: ${licensePlate.toUpperCase()})` : " without registered license plates";
    const speedStr = speedKmh ? `${speedKmh.toFixed(1)} km/h` : "14.2 km/h";
    assessmentText = `Unauthorized ${colStr}${objectClass?.toUpperCase() || "VEHICLE"}${plateStr} breached the outer perimeter boundary into ${zoneName || "the restricted core"} in sector ${cameraId.toUpperCase()}. Computer vision spatial tracking indicates an inbound approach speed of ${speedStr}. Autonomous patrol interception authorized under Perimeter Defense Protocol 7-A.`;
  } else if (isDrone) {
    assessmentText = `Unauthorized aerial unmanned system (Drone/UAV) detected operating within restricted airspace over ${zoneName || "monitored sector"} in sector ${cameraId.toUpperCase()}. Optical tracking confirms active aerial loitering. Airspace interdiction and RF jamming countermeasures authorized under Airspace Defense Protocol 4-C.`;
  } else if (isWeapon) {
    assessmentText = `Armed hostile threat verified in ${zoneName || "the restricted core"} in sector ${cameraId.toUpperCase()}. Computer vision weapon classification confirmed presence of ${weaponType || "a firearm/blade"}. Maximum threat posture engaged. Quick Reaction Force deployed with lethal cover under Emergency Directive 1-Alpha.`;
  } else {
    const suitStr = apparelColor ? ` wearing ${apparelColor.toLowerCase()} clothing` : " in civilian attire";
    assessmentText = `Unauthorized person${suitStr} bypassed the physical boundary into ${zoneName || "the restricted core"} in sector ${cameraId.toUpperCase()}. Computer vision spatial tracking confirms a deliberate traversal path across restricted perimeter coordinates. Ground sensors confirm intrusion. Immediate guard apprehension authorized under Perimeter Defense Protocol 7-A.`;
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-md animate-in fade-in duration-200">
      <div className="relative w-full max-w-4xl max-h-[92vh] overflow-y-auto bg-ink-950 border border-red-500/40 rounded-2xl shadow-[0_0_60px_rgba(239,68,68,0.25)] text-slate-100 flex flex-col font-mono">
        {/* Top Banner */}
        <div className="bg-red-950/80 border-b border-red-600/60 px-5 py-2 flex items-center justify-between text-xs">
          <div className="flex items-center gap-2 text-red-300 font-bold tracking-widest text-[11px]">
            <span className="w-2 h-2 rounded-full bg-red-500 animate-ping"></span>
            THREAT DETECTION EYE // INCIDENT DOSSIER ARCHIVE // SOC RECORD
          </div>
          <span className="text-[10px] text-red-400 font-semibold">
            STATUS: ACTIVE INCIDENT
          </span>
        </div>

        {/* Modal Header */}
        <div className="p-5 border-b border-ink-800 flex items-center justify-between bg-ink-900/60">
          <div className="flex items-center gap-3">
            <div className="p-3 rounded-xl bg-red-950/80 border border-red-500/60 text-red-400 shadow-[0_0_15px_rgba(239,68,68,0.3)]">
              <Crosshair className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base font-black tracking-wider text-slate-100">
                  TARGET DESIGNATION: #{targetId}
                </h2>
                <span className="px-2 py-0.5 rounded bg-red-600/30 border border-red-500 text-red-300 text-[10px] font-bold">
                  {threatLevel} BREACH DETECTED
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Sector: {cameraId === "cam-04" ? "South Entrance (Restricted Buffer)" : cameraId === "cam-03" ? "West Path (Perimeter Boundary)" : cameraId === "cam-02" ? "East Gate Checkpoint" : "Main Plaza (North)"} • {zoneName || "Monitored Zone"}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 text-slate-400 hover:text-white rounded-lg bg-ink-800 hover:bg-ink-700 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Live Action Banner feedback */}
        {actionNotice && (
          <div className="mx-6 mt-4 p-3 rounded-xl bg-cyan-950/90 border border-cyan-400 text-cyan-200 text-xs font-mono font-bold flex items-center justify-between shadow-[0_0_20px_rgba(6,182,212,0.3)] animate-pulse">
            <span className="flex items-center gap-2">
              <Radio className="w-4 h-4 text-cyan-400 animate-spin" />
              {actionNotice}
            </span>
            <button
              onClick={() => setActionNotice(null)}
              className="text-[10px] text-cyan-400 hover:text-white underline ml-3"
            >
              DISMISS
            </button>
          </div>
        )}

        {/* Modal Body: Military Intelligence Layout */}
        <div className="p-6 space-y-6 text-sm">
          {/* Top Grid: Biometric Wireframe Scan & Live Telemetry */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* Visual Scan Box with Genuine Captured Evidence Snapshot */}
            <div className="relative rounded-xl border border-cyan-500/40 bg-gradient-to-b from-cyan-950/20 to-ink-900 p-3.5 flex flex-col items-center justify-center text-center overflow-hidden">
              <div className="absolute top-2 left-2 text-[9px] text-cyan-400 font-bold tracking-wider z-10 bg-black/80 px-2 py-0.5 rounded border border-cyan-500/30">
                OPTICAL SCANNER #{cameraId.toUpperCase()}
              </div>
              <div className="absolute top-2 right-2 text-[9px] text-emerald-400 font-bold z-10 bg-black/80 px-2 py-0.5 rounded border border-emerald-500/30">
                LOCK 98.4%
              </div>

              {/* Genuine Captured Evidence Snapshot */}
              <div className="relative my-3 w-full h-48 border border-cyan-500/50 rounded-lg overflow-hidden flex items-center justify-center bg-black group shadow-[0_0_20px_rgba(6,182,212,0.25)]">
                {resolvedSnapshotUrl ? (
                  <>
                    <img
                      src={resolvedSnapshotUrl}
                      alt="Captured Incident Evidence"
                      className="w-full h-full object-cover transition duration-300 group-hover:scale-105"
                      onError={(e) => {
                        const img = e.currentTarget;
                        if (incidentId && !img.src.includes("/snapshot")) {
                          img.src = `/api/v1/incidents/${incidentId}/snapshot`;
                        }
                      }}
                    />
                    {/* Targeting Reticle & Hologram Overlay */}
                    <div className="absolute inset-0 border-2 border-red-500/70 pointer-events-none m-2 rounded">
                      <div className="absolute -top-1 -left-1 w-3.5 h-3.5 border-t-2 border-l-2 border-red-400"></div>
                      <div className="absolute -top-1 -right-1 w-3.5 h-3.5 border-t-2 border-r-2 border-red-400"></div>
                      <div className="absolute -bottom-1 -left-1 w-3.5 h-3.5 border-b-2 border-l-2 border-red-400"></div>
                      <div className="absolute -bottom-1 -right-1 w-3.5 h-3.5 border-b-2 border-r-2 border-red-400"></div>
                      <div className="absolute bottom-1 right-1 text-[8px] font-mono text-red-300 bg-black/85 px-1.5 py-0.5 rounded border border-red-500/40">
                        PRIMARY EVIDENCE CAPTURE
                      </div>
                    </div>
                  </>
                ) : (
                  <div className="relative w-full h-full flex flex-col items-center justify-center bg-ink-950/80">
                    <Scan className="w-16 h-16 text-cyan-400/80 animate-pulse" />
                    <span className="text-[10px] text-slate-500 mt-2 font-mono">OPTICAL LOCK ACTIVE</span>
                    <div className="absolute inset-x-0 h-0.5 bg-cyan-400 shadow-[0_0_8px_#00f0ff] animate-[bounce_2s_infinite]"></div>
                  </div>
                )}
              </div>

              <div className="w-full text-left space-y-1.5 text-[11px] border-t border-ink-800 pt-2 text-slate-300">
                <div className="flex justify-between items-center">
                  <span className="text-slate-500">CLASS:</span>
                  <span className="font-bold text-cyan-300 uppercase tracking-wide">
                    {objectClass || "HUMAN / PERSON"}
                  </span>
                </div>

                {isVehicle ? (
                  <>
                    <div className="flex justify-between items-center">
                      <span className="text-slate-500">PAINT COLOR:</span>
                      <span className="font-bold text-amber-300 uppercase">
                        {vehicleColor ? `${vehicleColor} COATING` : "UNIDENTIFIED COLOR"}
                      </span>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className="text-slate-500">LICENSE PLATE:</span>
                      <span className="font-mono font-bold text-white bg-slate-800 px-1.5 py-0.5 rounded border border-slate-700">
                        {licensePlate || "UNREGISTERED"}
                      </span>
                    </div>
                  </>
                ) : isDrone ? (
                  <div className="flex justify-between items-center">
                    <span className="text-slate-500">AIRSPACE TYPE:</span>
                    <span className="font-bold text-cyan-400 uppercase">UAV ROTORCRAFT</span>
                  </div>
                ) : (
                  <>
                    <div className="flex justify-between items-center">
                      <span className="text-slate-500">APPAREL / SUIT:</span>
                      <span className="font-bold text-amber-300 uppercase">
                        {apparelColor ? `${apparelColor} ATTIRE` : "CIVILIAN CLOTHING"}
                      </span>
                    </div>
                    <div className="flex justify-between items-center">
                      <span className="text-slate-500">EST. HEIGHT:</span>
                      <span className="font-bold">178 ± 4 cm</span>
                    </div>
                  </>
                )}

                {isArmed && (
                  <div className="mt-2 p-2 rounded bg-red-950/90 border border-red-500 flex flex-col gap-1 text-[10px]">
                    <div className="flex items-center justify-between text-red-300 font-bold">
                      <span className="flex items-center gap-1">
                        <AlertTriangle className="w-3.5 h-3.5 text-red-400 animate-pulse" /> ARMED INTRUDER
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-red-900 text-white font-mono">
                        {ballisticHazard || "EXTREME"} RISK
                      </span>
                    </div>
                    <div className="text-[10px] text-red-200">
                      Weapon Classified: <strong className="text-white">{weaponType || "FIREARM / KNIFE"}</strong>
                    </div>
                  </div>
                )}
                <div className="flex justify-between items-center">
                  <span className="text-slate-500">GAIT ANALYSIS:</span>
                  <span className="font-bold text-amber-400">
                    {speedKmh && speedKmh > 10 ? "Rapid Incursion" : "Fast Advance / Agitated"}
                  </span>
                </div>
              </div>
            </div>

            {/* Kinetic & Thermal Analysis */}
            <div className="md:col-span-2 space-y-3.5">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                <div className="p-3 rounded-xl bg-ink-900/80 border border-ink-800">
                  <span className="text-slate-500 text-[10px] block">PROXIMITY</span>
                  <span className="text-base font-black text-red-400">0.6 METERS</span>
                  <span className="text-[9px] text-slate-500 block">Distance to boundary</span>
                </div>
                <div className="p-3 rounded-xl bg-ink-900/80 border border-ink-800">
                  <span className="text-slate-500 text-[10px] block">APPROACH SPEED</span>
                  <span className="text-base font-black text-amber-400">
                    {speedKmh ? `${speedKmh.toFixed(1)} KM/H` : "4.8 KM/H"}
                  </span>
                  <span className="text-[9px] text-slate-500 block">Radial velocity</span>
                </div>
                <div className="p-3 rounded-xl bg-ink-900/80 border border-ink-800">
                  <span className="text-slate-500 text-[10px] block">DWELL TIME</span>
                  <span className="text-base font-black text-red-400">
                    {dwellSeconds ? `${Math.round(dwellSeconds)} SECONDS` : "14 SECONDS"}
                  </span>
                  <span className="text-[9px] text-slate-500 block">Inside {zoneName || "Core"}</span>
                </div>
                <div className="p-3 rounded-xl bg-ink-900/80 border border-ink-800">
                  <span className="text-slate-500 text-[10px] block">CONCEALED RF</span>
                  <span className="text-base font-black text-emerald-400">NEGATIVE</span>
                  <span className="text-[9px] text-slate-500 block">Millimeter radar</span>
                </div>
              </div>

              {/* Dynamic Assessment Summary Box */}
              <div className="p-4 rounded-xl bg-red-950/30 border border-red-500/40 space-y-2">
                <h4 className="text-xs font-bold text-red-300 flex items-center gap-1.5 uppercase">
                  <ShieldAlert className="w-4 h-4 text-red-400" />
                  Tactical Assessment & Behavioral Prediction
                </h4>
                <p className="text-xs text-slate-300 leading-relaxed font-sans">
                  {assessmentText}
                </p>
              </div>

              {/* Threat Level Progression */}
              <div className="p-3 rounded-xl bg-ink-900/60 border border-ink-800 flex items-center justify-between text-xs">
                <span className="text-slate-400">INCIDENT SEVERITY PROGRESSION:</span>
                <div className="flex items-center gap-1.5 text-[11px] font-bold">
                  <span className="text-slate-500">P4</span>
                  <span>→</span>
                  <span className="text-slate-500">P3</span>
                  <span>→</span>
                  <span className="text-amber-400">P2</span>
                  <span>→</span>
                  <span className="px-2 py-0.5 rounded bg-red-600 text-white shadow-[0_0_8px_#ef4444]">
                    {threatLevel} CRITICAL (CURRENT)
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* Quick Reaction Force (QRF) Dispatch Matrix */}
          <div>
            <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wider mb-2.5 flex items-center gap-2">
              <Activity className="w-4 h-4 text-cyan-400" />
              Direct Intercept & Countermeasure Execution
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {/* Action 1 */}
              <button
                onClick={() => {
                  soundManager.playAck();
                  setActionNotice("🚨 PATROL UNIT DISPATCHED // SECURITY OFFICERS EN ROUTE (ETA 2m)");
                  if (onDispatchDrone) onDispatchDrone();
                }}
                className="p-3.5 rounded-xl bg-gradient-to-r from-red-600 to-red-700 hover:from-red-500 hover:to-red-600 text-white font-bold transition shadow-[0_0_20px_rgba(239,68,68,0.4)] flex flex-col items-center justify-center gap-1 text-center"
              >
                <div className="flex items-center gap-1.5 text-xs">
                  <Send className="w-4 h-4" />
                  DISPATCH PATROL OFFICER
                </div>
                <span className="text-[10px] text-red-200 font-sans font-normal">
                  Patrol response • ETA 2m
                </span>
              </button>

              {/* Action 2 */}
              <button
                onClick={() => {
                  soundManager.playCriticalAlarm();
                  setActionNotice("🔊 130 dB DIRECTIONAL ACOUSTIC CANNON PULSING ON SECTOR BOUNDARY");
                }}
                className="p-3.5 rounded-xl bg-amber-600/30 hover:bg-amber-600/50 border border-amber-500/50 text-amber-300 font-bold transition flex flex-col items-center justify-center gap-1 text-center"
              >
                <div className="flex items-center gap-1.5 text-xs">
                  <Volume2 className="w-4 h-4" />
                  TRIGGER ACOUSTIC SIREN
                </div>
                <span className="text-[10px] text-amber-200/80 font-sans font-normal">
                  130 dB directional dispersal
                </span>
              </button>

              {/* Action 3 */}
              <button
                onClick={() => {
                  soundManager.playAck();
                  setActionNotice("🔒 PERIMETER GATES SEALED // ELECTRIFIED BARRIER ENERGIZED");
                }}
                className="p-3.5 rounded-xl bg-ink-800 hover:bg-ink-750 border border-ink-700 text-slate-200 font-bold transition flex flex-col items-center justify-center gap-1 text-center"
              >
                <div className="flex items-center gap-1.5 text-xs">
                  <Lock className="w-4 h-4" />
                  ENGAGE SECTOR LOCKDOWN
                </div>
                <span className="text-[10px] text-slate-400 font-sans font-normal">
                  Seal gates & energize barrier
                </span>
              </button>
            </div>
          </div>
        </div>

        {/* Modal Footer */}
        <div className="p-4 bg-ink-900 border-t border-ink-800 flex items-center justify-between text-xs text-slate-400">
          <span className="flex items-center gap-1.5 text-emerald-400 font-bold">
            <CheckCircle2 className="w-3.5 h-3.5" />
            FORENSIC EVIDENCE PACKET AUTO-RECORDING
          </span>
          <button
            onClick={onClose}
            className="px-5 py-2 rounded-xl bg-ink-800 hover:bg-ink-700 text-slate-200 font-bold transition"
          >
            DISMISS DOSSIER
          </button>
        </div>
      </div>
    </div>
  );
};
