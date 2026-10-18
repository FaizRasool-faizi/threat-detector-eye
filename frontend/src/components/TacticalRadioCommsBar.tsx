import React, { useState, useEffect } from "react";
import {
  Radio,
  Volume2,
  VolumeX,
  Users,
  Shield,
  Send,
  AlertOctagon,
  CheckCircle2,
  Clock,
  Mic,
  Activity,
  FileText,
  ChevronRight,
  ChevronLeft,
  X,
  Sparkles,
} from "lucide-react";
import {
  DutyTeam,
  WirelessDispatch,
  fetchDutyRoster,
  fetchDispatches,
  triggerManualDispatch,
} from "../services/api";
import { soundManager } from "../utils/audio";
import { RemoteDataNotice } from "./RemoteDataNotice";
import { remoteDataValue, settleRemoteData, RemoteDataState } from "../utils/remoteData";

interface TacticalRadioCommsBarProps {
  isOpen: boolean;
  onToggle: () => void;
  onOpenDebrief: (dispatch: WirelessDispatch) => void;
  latestDispatch?: WirelessDispatch | null;
}

export const TacticalRadioCommsBar: React.FC<TacticalRadioCommsBarProps> = ({
  isOpen,
  onToggle,
  onOpenDebrief,
  latestDispatch,
}) => {
  const [rosterState, setRosterState] = useState<RemoteDataState<DutyTeam[]>>({ status: "loading" });
  const [dispatchState, setDispatchState] = useState<RemoteDataState<WirelessDispatch[]>>({ status: "loading" });
  const dutyRoster = remoteDataValue(rosterState) ?? [];
  const dispatches = remoteDataValue(dispatchState) ?? [];
  const [isSpeaking, setIsSpeaking] = useState<boolean>(false);
  const [selectedTeam, setSelectedTeam] = useState<DutyTeam | null>(null);
  const [drillSector, setDrillSector] = useState<string>("cam-01");
  const [drillThreatClass, setDrillThreatClass] = useState<string>("WEAPON");
  const [drillBusy, setDrillBusy] = useState<boolean>(false);

  // Load initial roster and dispatches
  useEffect(() => {
    loadRoster();
    loadDispatches();
    const interval = setInterval(() => {
      loadRoster();
      loadDispatches();
    }, 5000);
    return () => clearInterval(interval);
  }, []);

  // When a new live dispatch arrives, play audio dispatch
  useEffect(() => {
    if (!latestDispatch) return;
    setDispatchState((previous) => {
      const current = remoteDataValue(previous) ?? [];
      if (current.some((dispatch) => dispatch.dispatch_id === latestDispatch.dispatch_id)) return previous;
      return {
        status: "success",
        data: [latestDispatch, ...current],
        updatedAt: Date.now(),
      };
    });

    // Auto-speak new dispatch
    soundManager.speakRadioTransmission(
      latestDispatch.radio_transmission_text,
      () => setIsSpeaking(true),
      () => setIsSpeaking(false)
    );
  }, [latestDispatch]);

  const loadRoster = async () => {
    const result = await fetchDutyRoster();
    setRosterState((previous) => settleRemoteData(previous, result, (teams) => teams.length === 0));
  };

  const loadDispatches = async () => {
    const result = await fetchDispatches(30);
    setDispatchState((previous) => settleRemoteData(previous, result, (items) => items.length === 0));
  };

  const handleManualDrill = async () => {
    setDrillBusy(true);
    soundManager.playAck();
    const record = await triggerManualDispatch({
      camera_id: drillSector,
      threat_class: drillThreatClass,
      severity: drillThreatClass === "WEAPON" ? "P0" : "P1",
    });
    setDrillBusy(false);
    if (record) {
      setDispatchState((previous) => {
        const current = remoteDataValue(previous);
        const items = current ? [record, ...current.filter((item) => item.dispatch_id !== record.dispatch_id)] : [record];
        return { status: "success", data: items, updatedAt: Date.now() };
      });
      soundManager.speakRadioTransmission(
        record.radio_transmission_text,
        () => setIsSpeaking(true),
        () => setIsSpeaking(false)
      );
    }
  };

  const handleReplayDispatch = (dispatch: WirelessDispatch) => {
    soundManager.speakRadioTransmission(
      dispatch.radio_transmission_text,
      () => setIsSpeaking(true),
      () => setIsSpeaking(false)
    );
  };

  const getTeamStatusBadge = (status: DutyTeam["status"]) => {
    switch (status) {
      case "RESPONDING":
        return "bg-red-500/20 text-red-400 border-red-500/60 animate-pulse";
      case "ENGAGED":
        return "bg-amber-500/20 text-amber-400 border-amber-500/60";
      case "ON_PATROL":
        return "bg-emerald-500/20 text-emerald-400 border-emerald-500/50";
      default:
        return "bg-slate-700/40 text-slate-400 border-slate-600";
    }
  };

  return (
    <>
      {/* Slide-out Radio Comms Drawer */}
      <aside
        className={`fixed top-16 left-48 lg:left-52 bottom-0 z-50 w-[420px] bg-[#070c18]/95 border-r border-[#142642] backdrop-blur-xl flex flex-col shadow-[10px_0_40px_rgba(0,0,0,0.8)] transition-all duration-300 ${
          isOpen
            ? "translate-x-0 opacity-100 pointer-events-auto"
            : "-translate-x-[500px] opacity-0 pointer-events-none"
        }`}
      >
        {/* Drawer Header */}
        <div className="p-4 border-b border-ink-700/80 flex items-center justify-between bg-ink-950/70">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-cyan-950/60 border border-cyan-500/50 text-cyan-400 shadow-[0_0_12px_rgba(6,182,212,0.3)]">
              <Radio className="w-5 h-5 animate-pulse" />
            </div>
            <div>
              <h2 className="text-xs font-black tracking-widest font-mono text-slate-100 flex items-center gap-1.5 uppercase">
                Tactical Wireless Comms
                <span className="px-1.5 py-0.5 rounded bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 text-[9px] font-bold">
                  GUARDIAN-7 AI
                </span>
              </h2>
              <p className="text-[10px] font-mono text-slate-400">
                Encrypted VHF/UHF Field Radio Gateway
              </p>
            </div>
          </div>
          <button
            onClick={onToggle}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-ink-800 transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Radio Spectrum & Active Audio Waveform HUD */}
        <div className="p-3.5 bg-ink-950/90 border-b border-ink-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="flex h-2 w-2 relative">
              <span className={`animate-ping absolute inline-flex h-full w-full rounded-full ${isSpeaking ? "bg-cyan-400" : "bg-emerald-400"} opacity-75`}></span>
              <span className={`relative inline-flex rounded-full h-2 w-2 ${isSpeaking ? "bg-cyan-500" : "bg-emerald-500"}`}></span>
            </span>
            <span className="text-[11px] font-mono font-bold text-slate-200">
              VHF CH-04: 154.250 MHz
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            {/* Waveform visualizer bars */}
            <div className="flex items-end gap-1 h-4">
              {[40, 75, 55, 90, 60, 85, 45].map((h, i) => (
                <div
                  key={i}
                  className={`w-1 rounded-full transition-all duration-150 ${
                    isSpeaking
                      ? "bg-cyan-400 animate-pulse"
                      : "bg-slate-700"
                  }`}
                  style={{ height: isSpeaking ? `${h}%` : "20%" }}
                />
              ))}
            </div>
            <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-ink-800 text-slate-400">
              {isSpeaking ? "TRANSMITTING" : "MONITORING"}
            </span>
          </div>
        </div>

        {/* Main Content Area */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4 custom-scrollbar">
          {/* Active Field Patrol Roster */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-mono uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                <Users className="w-3.5 h-3.5 text-cyan-400" />
                Active Field Duty Roster ({dutyRoster.length})
              </span>
              <span className="text-[9px] font-mono text-emerald-400">MIL-STD-188</span>
            </div>

            <div className="space-y-2">
              <RemoteDataNotice
                state={rosterState}
                emptyMessage="No duty teams are currently returned by the roster service."
                onRetry={() => void loadRoster()}
                className="mb-2"
              />
              {dutyRoster.map((team) => (
                <div
                  key={team.team_id}
                  onClick={() => setSelectedTeam(team)}
                  className={`p-2.5 rounded-lg border text-xs font-mono transition cursor-pointer ${
                    team.status === "RESPONDING"
                      ? "bg-red-950/30 border-red-500/60 shadow-[0_0_12px_rgba(239,68,68,0.2)]"
                      : "bg-ink-800/40 border-ink-700/60 hover:border-cyan-500/40"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-100 flex items-center gap-1.5">
                      <Shield className="w-3.5 h-3.5 text-cyan-400" />
                      {team.callsign}
                    </span>
                    <span
                      className={`text-[9px] px-2 py-0.5 rounded-full border font-bold ${getTeamStatusBadge(
                        team.status
                      )}`}
                    >
                      {team.status}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[10px] text-slate-400">
                    <span>Lead: {team.lead_officer}</span>
                    <span className="text-cyan-400">{team.radio_channel}</span>
                  </div>
                  <div className="mt-1 text-[9px] text-slate-500">
                    Sectors: {team.assigned_sectors.join(", ").toUpperCase()} • {team.members_count} Officers
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Manual Wireless Drill Generator */}
          <div className="p-3 rounded-lg bg-ink-950/80 border border-ink-800 space-y-2.5">
            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
              <Mic className="w-3.5 h-3.5 text-amber-400" />
              Manual Tactical Radio Drill
            </span>
            <div className="grid grid-cols-2 gap-2 text-[10px] font-mono">
              <div>
                <label className="text-slate-400 block mb-1">Target Sector:</label>
                <select
                  value={drillSector}
                  onChange={(e) => setDrillSector(e.target.value)}
                  className="w-full bg-ink-900 border border-ink-700 rounded px-2 py-1 text-slate-200"
                >
                  <option value="cam-01">Sector North (CAM-01)</option>
                  <option value="cam-02">Sector East (CAM-02)</option>
                  <option value="cam-03">Sector South (CAM-03)</option>
                  <option value="cam-04">Sector West (CAM-04)</option>
                </select>
              </div>
              <div>
                <label className="text-slate-400 block mb-1">Threat Class:</label>
                <select
                  value={drillThreatClass}
                  onChange={(e) => setDrillThreatClass(e.target.value)}
                  className="w-full bg-ink-900 border border-ink-700 rounded px-2 py-1 text-slate-200"
                >
                  <option value="WEAPON">Weapon / Armed</option>
                  <option value="TRIPWIRE_BREACH">Laser Tripwire Cut</option>
                  <option value="RESTRICTED_ZONE">Red Box Sterile Area</option>
                  <option value="VEHICLE">Unauthorized Vehicle</option>
                </select>
              </div>
            </div>

            <button
              onClick={handleManualDrill}
              disabled={drillBusy}
              className="w-full py-1.5 rounded-lg bg-gradient-to-r from-amber-600 to-amber-700 hover:from-amber-500 hover:to-amber-600 text-black font-mono font-bold text-xs flex items-center justify-center gap-1.5 shadow transition disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" />
              {drillBusy ? "TRANSMITTING..." : "KEY MIC & TRANSMIT DRILL DISPATCH"}
            </button>
          </div>

          {/* Rolling Radio Transmission Log */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-mono uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-cyan-400" />
                Radio Dispatch Transcripts ({dispatches.length})
              </span>
            </div>

            <div className="space-y-2.5">
              <RemoteDataNotice
                state={dispatchState}
                emptyMessage="No dispatches are currently recorded."
                onRetry={() => void loadDispatches()}
                className="mb-2"
              />
              {dispatches.length > 0 && (
                dispatches.map((disp) => (
                  <div
                    key={disp.dispatch_id}
                    className="p-3 rounded-lg bg-ink-950/70 border border-ink-800 text-xs font-mono space-y-2 hover:border-ink-700 transition"
                  >
                    <div className="flex items-center justify-between text-[10px]">
                      <div className="flex items-center gap-1.5">
                        <span className="px-1.5 py-0.5 rounded bg-cyan-950/80 text-cyan-400 border border-cyan-800 font-bold">
                          {disp.dispatch_id}
                        </span>
                        <span className="text-slate-400">{disp.iso_time}</span>
                      </div>
                      <span
                        className={`px-1.5 py-0.2 rounded font-bold text-[9px] ${
                          disp.threat_level === "P0"
                            ? "bg-red-500/20 text-red-400 border border-red-500/50"
                            : "bg-amber-500/20 text-amber-400 border border-amber-500/50"
                        }`}
                      >
                        {disp.threat_level} // {disp.threat_class}
                      </span>
                    </div>

                    <p className="text-[11px] text-slate-300 leading-relaxed bg-ink-900/60 p-2 rounded border border-ink-800/80 font-mono">
                      {disp.radio_transmission_text}
                    </p>

                    <div className="flex items-center justify-between text-[10px] text-slate-400 pt-1">
                      <span>Target: {disp.recipient_callsign}</span>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => handleReplayDispatch(disp)}
                          className="px-2 py-0.5 rounded bg-ink-800 hover:bg-ink-700 text-cyan-300 hover:text-white transition flex items-center gap-1"
                          title="Replay Audio Voice Dispatch"
                        >
                          <Volume2 className="w-3 h-3" />
                          Replay
                        </button>
                        <button
                          onClick={() => onOpenDebrief(disp)}
                          className="px-2 py-0.5 rounded bg-emerald-950/80 border border-emerald-500/50 hover:bg-emerald-900 text-emerald-300 hover:text-white transition flex items-center gap-1"
                          title="Open Post-Incident Guard Debrief"
                        >
                          <FileText className="w-3 h-3" />
                          Debrief
                        </button>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </aside>
    </>
  );
};
