import React, { useState, useEffect } from "react";
import {
  FileText,
  X,
  CheckCircle2,
  AlertTriangle,
  ShieldAlert,
  ShieldCheck,
  Send,
  Loader2,
  Hash,
  Download,
  Sparkles,
} from "lucide-react";
import {
  WirelessDispatch,
  AfterActionReport,
  submitGuardDebrief,
} from "../services/api";
import { soundManager } from "../utils/audio";

interface GuardDebriefModalProps {
  isOpen: boolean;
  onClose: () => void;
  dispatch: WirelessDispatch | null;
  onDebriefSubmitted?: (report: AfterActionReport) => void;
}

export const GuardDebriefModal: React.FC<GuardDebriefModalProps> = ({
  isOpen,
  onClose,
  dispatch,
  onDebriefSubmitted,
}) => {
  const [resolution, setResolution] = useState<
    "TARGET_APPREHENDED" | "FALSE_ALARM_VERIFIED" | "SUSPECT_FLED" | "ESCALATION_REQUIRED"
  >("TARGET_APPREHENDED");
  const [guardNotes, setGuardNotes] = useState<string>("");
  const [actionTaken, setActionTaken] = useState<string>(
    "Field interdiction squad deployed; perimeter boundary locked down; subject neutralized."
  );
  const [officerName, setOfficerName] = useState<string>("");
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [completedReport, setCompletedReport] = useState<AfterActionReport | null>(null);

  useEffect(() => {
    if (dispatch) {
      setOfficerName(dispatch.recipient_officer || "Sgt. Tariq Khan");
      setGuardNotes(
        `Field squad ${dispatch.recipient_callsign} intercepted sector ${dispatch.sector}. Threat ${dispatch.threat_class} confirmed and contained.`
      );
      setCompletedReport(null);
    }
  }, [dispatch, isOpen]);

  if (!isOpen || !dispatch) return null;

  const handlePreset = (
    res: typeof resolution,
    note: string,
    action: string
  ) => {
    soundManager.playAck();
    setResolution(res);
    setGuardNotes(note);
    setActionTaken(action);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    soundManager.playAck();

    const report = await submitGuardDebrief({
      dispatch_id: dispatch.dispatch_id,
      resolution,
      guard_notes: guardNotes,
      action_taken: actionTaken,
      officer_name: officerName,
      incident_id: dispatch.incident_id,
    });

    setIsSubmitting(false);

    if (report) {
      setCompletedReport(report);
      onDebriefSubmitted?.(report);
      soundManager.playAck();
    }
  };

  const handleDownloadReport = () => {
    if (!completedReport) return;
    const blob = new Blob([JSON.stringify(completedReport, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `AAR_${completedReport.report_id}_${completedReport.dispatch_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fade-in">
      <div className="relative w-full max-w-2xl bg-ink-950 border border-ink-700/80 rounded-2xl shadow-[0_0_50px_rgba(0,0,0,0.8)] overflow-hidden flex flex-col font-mono text-slate-100 max-h-[90vh]">
        {/* Header */}
        <div className="px-6 py-4 bg-gradient-to-r from-ink-900 to-ink-950 border-b border-ink-800 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-cyan-950/80 border border-cyan-500/40 text-cyan-400 shadow-[0_0_15px_rgba(6,182,212,0.3)]">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-black tracking-widest text-slate-100 uppercase">
                Field Guard Incident Debriefing & AAR
              </h2>
              <p className="text-[11px] text-slate-400 font-sans">
                Post-interception report for {dispatch.dispatch_id} // Unit: {dispatch.recipient_callsign}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-ink-800 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5 custom-scrollbar">
          {completedReport ? (
            /* After-Action Report (AAR) Result View */
            <div className="space-y-4">
              <div className="p-4 rounded-xl bg-emerald-950/40 border border-emerald-500/50 flex items-start gap-3">
                <CheckCircle2 className="w-6 h-6 text-emerald-400 shrink-0 mt-0.5" />
                <div>
                  <h3 className="text-sm font-bold text-emerald-300">
                    After-Action Report {completedReport.report_id} Compiled Successfully
                  </h3>
                  <p className="text-xs text-slate-300 mt-1">
                    The incident has been concluded and officially audited into the facility security record.
                  </p>
                </div>
              </div>

              {/* AAR Summary Dossier Box */}
              <div className="p-4 rounded-xl bg-ink-900 border border-ink-800 space-y-3 text-xs">
                <div className="flex items-center justify-between pb-2 border-b border-ink-800 text-[11px] text-slate-400">
                  <span>DISPATCH: {completedReport.dispatch_id}</span>
                  <span>TIME: {completedReport.iso_time}</span>
                  <span className="text-cyan-400 font-bold">SECTOR: {completedReport.sector}</span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <span className="text-slate-500 block text-[10px]">RESOLVED BY:</span>
                    <span className="text-slate-200 font-bold">{completedReport.responding_team}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[10px]">LEAD OFFICER:</span>
                    <span className="text-slate-200 font-bold">{completedReport.lead_officer}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[10px]">FINAL RESOLUTION:</span>
                    <span className="text-emerald-400 font-bold">{completedReport.resolution}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[10px]">AUDIT HASH:</span>
                    <span className="text-slate-300 font-mono flex items-center gap-1">
                      <Hash className="w-3 h-3 text-cyan-400" />
                      {completedReport.audit_hash}
                    </span>
                  </div>
                </div>

                <div className="pt-2 border-t border-ink-800">
                  <span className="text-slate-500 block text-[10px] mb-1">AAR EXECUTIVE SUMMARY:</span>
                  <p className="p-2.5 rounded bg-ink-950 border border-ink-800 text-[11px] text-slate-200 leading-relaxed">
                    {completedReport.aar_summary}
                  </p>
                </div>
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  onClick={handleDownloadReport}
                  className="px-4 py-2 rounded-xl bg-ink-800 hover:bg-ink-700 text-cyan-300 hover:text-white text-xs font-bold flex items-center gap-2 border border-ink-700 transition"
                >
                  <Download className="w-4 h-4" />
                  Download AAR Dossier (JSON)
                </button>
                <button
                  onClick={onClose}
                  className="px-5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-black text-xs font-bold transition"
                >
                  Close & Return to Console
                </button>
              </div>
            </div>
          ) : (
            /* Debrief Submission Form */
            <form onSubmit={handleSubmit} className="space-y-4">
              {/* Dispatch Context Strip */}
              <div className="p-3 rounded-xl bg-ink-900/80 border border-ink-800 flex items-center justify-between text-xs">
                <div>
                  <span className="text-slate-500 text-[10px] block">DISPATCH TARGET:</span>
                  <span className="text-cyan-400 font-bold">
                    {dispatch.recipient_callsign} ({dispatch.recipient_officer})
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 text-[10px] block">RADIO CHANNEL:</span>
                  <span className="text-slate-200 font-bold">{dispatch.radio_channel}</span>
                </div>
                <div>
                  <span className="text-slate-500 text-[10px] block">THREAT:</span>
                  <span className="text-red-400 font-bold">
                    {dispatch.threat_level} // {dispatch.threat_class}
                  </span>
                </div>
              </div>

              {/* Quick Presets */}
              <div>
                <label className="text-[11px] text-slate-400 block mb-1.5 uppercase font-bold">
                  Quick Tactical Debrief Presets:
                </label>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <button
                    type="button"
                    onClick={() =>
                      handlePreset(
                        "TARGET_APPREHENDED",
                        "Intruder intercepted and apprehended in Sector 1. Subject placed in tactical custody. Perimeter fence line undamaged.",
                        "Direct tactical interdiction executed; subject searched and detained."
                      )
                    }
                    className="p-2 rounded-lg bg-emerald-950/40 hover:bg-emerald-900/50 border border-emerald-500/40 text-emerald-300 text-left transition flex items-center gap-2"
                  >
                    <ShieldCheck className="w-4 h-4 shrink-0 text-emerald-400" />
                    <span>Target Apprehended</span>
                  </button>

                  <button
                    type="button"
                    onClick={() =>
                      handlePreset(
                        "FALSE_ALARM_VERIFIED",
                        "Sector verified clear. Sensor trigger caused by stray canine wildlife near boundary line.",
                        "Physical perimeter sweep completed; no breach or hostile intent observed."
                      )
                    }
                    className="p-2 rounded-lg bg-amber-950/40 hover:bg-amber-900/50 border border-amber-500/40 text-amber-300 text-left transition flex items-center gap-2"
                  >
                    <AlertTriangle className="w-4 h-4 shrink-0 text-amber-400" />
                    <span>False Alarm (Wildlife/Staff)</span>
                  </button>

                  <button
                    type="button"
                    onClick={() =>
                      handlePreset(
                        "SUSPECT_FLED",
                        "Suspect fled facility boundary outward into northern woodline upon patrol approach. Perimeter secure.",
                        "Rapid response squad cordoned sector boundary and confirmed zero unauthorized interior presence."
                      )
                    }
                    className="p-2 rounded-lg bg-indigo-950/40 hover:bg-indigo-900/50 border border-indigo-500/40 text-indigo-300 text-left transition flex items-center gap-2"
                  >
                    <ShieldAlert className="w-4 h-4 shrink-0 text-indigo-400" />
                    <span>Suspect Fled Facility</span>
                  </button>

                  <button
                    type="button"
                    onClick={() =>
                      handlePreset(
                        "ESCALATION_REQUIRED",
                        "Multiple armed subjects identified; ongoing evasion in courtyard depot. Reinforcement squad requested.",
                        "Alpha QRF holding perimeter cordon; secondary patrol dispatched."
                      )
                    }
                    className="p-2 rounded-lg bg-red-950/40 hover:bg-red-900/50 border border-red-500/40 text-red-300 text-left transition flex items-center gap-2"
                  >
                    <AlertTriangle className="w-4 h-4 shrink-0 text-red-400" />
                    <span>Escalation Required</span>
                  </button>
                </div>
              </div>

              {/* Resolution Dropdown */}
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">
                  Official Interdiction Resolution:
                </label>
                <select
                  value={resolution}
                  onChange={(e) => setResolution(e.target.value as any)}
                  className="w-full bg-ink-900 border border-ink-700 rounded-xl px-3 py-2 text-xs text-slate-100 font-mono"
                >
                  <option value="TARGET_APPREHENDED">TARGET APPREHENDED (Neutralized / Detained)</option>
                  <option value="FALSE_ALARM_VERIFIED">FALSE ALARM VERIFIED (Harmless Event / Wildlife)</option>
                  <option value="SUSPECT_FLED">SUSPECT FLED (Perimeter Boundary Intact)</option>
                  <option value="ESCALATION_REQUIRED">ESCALATION REQUIRED (Reinforcements Dispatched)</option>
                </select>
              </div>

              {/* Field Findings & Notes */}
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">
                  Guard Field Observations & Report:
                </label>
                <textarea
                  rows={3}
                  value={guardNotes}
                  onChange={(e) => setGuardNotes(e.target.value)}
                  className="w-full bg-ink-900 border border-ink-700 rounded-xl p-3 text-xs text-slate-200 font-mono placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
                  placeholder="Detail physical inspection findings, suspect disposition, and boundary status..."
                  required
                />
              </div>

              {/* Tactical Action Taken */}
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">
                  Tactical Action Taken:
                </label>
                <input
                  type="text"
                  value={actionTaken}
                  onChange={(e) => setActionTaken(e.target.value)}
                  className="w-full bg-ink-900 border border-ink-700 rounded-xl px-3 py-2 text-xs text-slate-200 font-mono"
                  placeholder="e.g. Standard physical sweep, warning issued, perimeter secured"
                  required
                />
              </div>

              {/* Reporting Officer */}
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">
                  Reporting Officer Callout:
                </label>
                <input
                  type="text"
                  value={officerName}
                  onChange={(e) => setOfficerName(e.target.value)}
                  className="w-full bg-ink-900 border border-ink-700 rounded-xl px-3 py-2 text-xs text-slate-200 font-mono"
                  placeholder="Officer full name or callsign"
                  required
                />
              </div>

              {/* Submit Buttons */}
              <div className="flex items-center justify-end gap-3 pt-3 border-t border-ink-800">
                <button
                  type="button"
                  onClick={onClose}
                  className="px-4 py-2 rounded-xl text-xs text-slate-400 hover:text-white transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-600 to-cyan-700 hover:from-cyan-500 hover:to-cyan-600 text-black font-mono font-bold text-xs flex items-center gap-2 shadow-[0_0_20px_rgba(6,182,212,0.4)] transition disabled:opacity-50"
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      COMPILING AAR...
                    </>
                  ) : (
                    <>
                      <Send className="w-4 h-4" />
                      SUBMIT DEBRIEF & COMPILE AAR
                    </>
                  )}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
