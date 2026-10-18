import React, { useState, useEffect } from "react";
import {
  X,
  BarChart3,
  ShieldAlert,
  Flame,
  Clock,
  UserCheck,
  Download,
  AlertTriangle,
  RefreshCw,
  TrendingUp,
  MapPin,
  CheckCircle2,
  BellOff,
  Crosshair,
  Compass,
} from "lucide-react";
import { fetchTacticalSummary, TacticalSummary, API_BASE } from "../services/api";
import { RemoteDataNotice } from "./RemoteDataNotice";
import { remoteDataValue, settleRemoteData, RemoteDataState } from "../utils/remoteData";

interface TacticalAnalyticsModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const TacticalAnalyticsModal: React.FC<TacticalAnalyticsModalProps> = ({
  isOpen,
  onClose,
}) => {
  const [analyticsState, setAnalyticsState] = useState<RemoteDataState<TacticalSummary>>({ status: "loading" });
  const [loading, setLoading] = useState<boolean>(false);
  const data = remoteDataValue(analyticsState);
  const [activeTab, setActiveTab] = useState<"sectors" | "temporal" | "guards" | "false_alarms" | "targets">("sectors");

  const loadData = async () => {
    setLoading(true);
    const outcome = await fetchTacticalSummary();
    setAnalyticsState((previous) => settleRemoteData(previous, outcome));
    setLoading(false);
  };

  useEffect(() => {
    if (isOpen) {
      loadData();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleExportCsv = () => {
    window.open(`${API_BASE}/analytics/export?format=csv`, "_blank");
  };

  const handleExportJson = () => {
    window.open(`${API_BASE}/analytics/export?format=json`, "_blank");
  };

  const getRiskBadge = (level: string) => {
    switch (level) {
      case "CRITICAL":
        return "bg-red-950/80 border-red-600 text-red-400 animate-pulse";
      case "HIGH":
        return "bg-amber-950/80 border-amber-600 text-amber-400";
      case "ELEVATED":
        return "bg-yellow-950/80 border-yellow-600 text-yellow-300";
      case "GUARDED":
        return "bg-cyan-950/80 border-cyan-600 text-cyan-400";
      default:
        return "bg-emerald-950/80 border-emerald-600 text-emerald-400";
    }
  };

  const defenseScore = data?.facility_defense_index ?? 100;
  const defenseColor =
    defenseScore >= 80 ? "text-emerald-400" : defenseScore >= 50 ? "text-yellow-400" : "text-red-400";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6 bg-black/85 backdrop-blur-md animate-fade-in font-mono">
      <div className="relative w-full max-w-6xl max-h-[92vh] flex flex-col bg-ink-950 border border-cyan-500/40 rounded-xl shadow-[0_0_50px_rgba(6,182,212,0.25)] text-ink-100 overflow-hidden">
        {/* Tactical HUD Header */}
        <div className="flex items-center justify-between px-6 py-4 bg-gradient-to-r from-ink-900 via-cyan-950/30 to-ink-900 border-b border-cyan-500/30">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-cyan-500/10 border border-cyan-500/40 text-cyan-400">
              <BarChart3 className="w-5 h-5 animate-pulse" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base sm:text-lg font-bold tracking-wider text-cyan-200">
                  TACTICAL PERIMETER DEFENSE ANALYTICS & VULNERABILITY MATRIX
                </h2>
                <span className="px-2 py-0.5 text-[10px] font-bold rounded bg-cyan-950 border border-cyan-500/50 text-cyan-400">
                  DEFCON INTELLIGENCE
                </span>
              </div>
              <p className="text-xs text-ink-400">
                Facility Threat Density, Peak Hour Heatmaps, Guard SLA Velocity & Sensor Diagnostics
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Facility Defense Index Gauge */}
            <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-ink-900/80 border border-ink-700">
              <span className="text-xs text-ink-400">DEFENSE HEALTH:</span>
              <span className={`text-sm font-black tracking-widest ${defenseColor}`}>
                {defenseScore.toFixed(1)} / 100
              </span>
            </div>

            <button
              onClick={loadData}
              disabled={loading}
              className="p-2 rounded-lg border border-cyan-500/30 bg-cyan-950/40 text-cyan-400 hover:bg-cyan-900/60 transition-all"
              title="Refresh Telemetry"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            </button>

            <button
              onClick={onClose}
              className="p-2 rounded-lg border border-ink-700 text-ink-400 hover:text-white hover:bg-ink-800 transition-all"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {data && <RemoteDataNotice
          state={analyticsState}
          emptyMessage="No analytics summary is available."
          onRetry={() => void loadData()}
          className="mx-4 mt-3"
        />}
        {data ? (
          <>
        {/* Executive KPI Summary Bar */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 p-4 bg-ink-900/40 border-b border-ink-800">
          <div className="p-2.5 rounded-lg bg-ink-900/60 border border-cyan-500/20">
            <div className="text-[10px] text-ink-400 flex items-center gap-1">
              <TrendingUp className="w-3 h-3 text-cyan-400" /> DEFENSE SCORE
            </div>
            <div className={`text-lg font-black mt-0.5 ${defenseColor}`}>
              {defenseScore.toFixed(1)}%
            </div>
          </div>

          <div className="p-2.5 rounded-lg bg-ink-900/60 border border-ink-700">
            <div className="text-[10px] text-ink-400 flex items-center gap-1">
              <Crosshair className="w-3 h-3 text-amber-400" /> TOTAL BREACHES
            </div>
            <div className="text-lg font-black text-amber-300 mt-0.5">
              {data?.total_incidents ?? 0}
            </div>
          </div>

          <div className="p-2.5 rounded-lg bg-ink-900/60 border border-ink-700">
            <div className="text-[10px] text-ink-400 flex items-center gap-1">
              <Flame className="w-3 h-3 text-red-500" /> ACTIVE THREATS
            </div>
            <div className="text-lg font-black text-red-400 mt-0.5">
              {data?.active_threats ?? 0}
            </div>
          </div>

          <div className="p-2.5 rounded-lg bg-ink-900/60 border border-ink-700">
            <div className="text-[10px] text-ink-400 flex items-center gap-1">
              <ShieldAlert className="w-3 h-3 text-red-400" /> P0 CRITICAL
            </div>
            <div className="text-lg font-black text-red-300 mt-0.5">
              {data?.critical_p0_count ?? 0}
            </div>
          </div>

          <div className="p-2.5 rounded-lg bg-ink-900/60 border border-ink-700">
            <div className="text-[10px] text-ink-400 flex items-center gap-1">
              <Clock className="w-3 h-3 text-cyan-400" /> GUARD SLA (MEAN)
            </div>
            <div className="text-lg font-black text-cyan-300 mt-0.5">
              {data?.guard_performance?.mean_dispatch_latency_seconds?.toFixed(1) ?? 0}s
            </div>
          </div>

          <div className="p-2.5 rounded-lg bg-ink-900/60 border border-ink-700">
            <div className="text-[10px] text-ink-400 flex items-center gap-1">
              <BellOff className="w-3 h-3 text-emerald-400" /> FALSE ALARM RATE
            </div>
            <div className="text-lg font-black text-emerald-300 mt-0.5">
              {data?.false_alarm_reduction?.false_alarm_rate_pct?.toFixed(1) ?? 0}%
            </div>
          </div>
        </div>

        {/* Priority Tactical Advisory Banner */}
        {data && data.top_vulnerable_sectors && data.top_vulnerable_sectors.length > 0 && data.top_vulnerable_sectors[0].risk_score > 0 && (
          <div className="mx-4 mt-4 p-3 rounded-lg bg-red-950/40 border border-red-500/50 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <AlertTriangle className="w-5 h-5 text-red-400 animate-pulse shrink-0" />
              <div className="text-xs">
                <span className="text-red-400 font-bold uppercase tracking-wider">
                  HIGHEST-RISK SECTOR: {data.top_vulnerable_sectors[0].sector_name}
                </span>
                <p className="text-ink-300 mt-0.5 text-[11px]">
                  Vulnerability Score: <strong className="text-red-300">{data.top_vulnerable_sectors[0].risk_score}/100</strong> ({data.top_vulnerable_sectors[0].risk_level}) —{" "}
                  {data.top_vulnerable_sectors[0].total_breaches} breaches recorded ({data.top_vulnerable_sectors[0].p0_count} P0 Critical).
                </p>
              </div>
            </div>
            <div className="hidden sm:block">
              <span className="px-2 py-1 text-[10px] font-bold rounded bg-red-900/80 border border-red-500 text-white">
                PATROL RECOMMENDED
              </span>
            </div>
          </div>
        )}

        {/* Navigation Tabs */}
        <div className="flex items-center gap-1 px-4 pt-3 border-b border-ink-800 text-xs">
          <button
            onClick={() => setActiveTab("sectors")}
            className={`flex items-center gap-1.5 px-3 py-2 rounded-t border-t border-x transition-all ${
              activeTab === "sectors"
                ? "bg-ink-900 border-cyan-500/50 text-cyan-300 font-bold"
                : "border-transparent text-ink-400 hover:text-ink-200"
            }`}
          >
            <Compass className="w-3.5 h-3.5" /> Sector Vulnerability Matrix
          </button>

          <button
            onClick={() => setActiveTab("temporal")}
            className={`flex items-center gap-1.5 px-3 py-2 rounded-t border-t border-x transition-all ${
              activeTab === "temporal"
                ? "bg-ink-900 border-cyan-500/50 text-cyan-300 font-bold"
                : "border-transparent text-ink-400 hover:text-ink-200"
            }`}
          >
            <Clock className="w-3.5 h-3.5" /> 24H Temporal Profile
          </button>

          <button
            onClick={() => setActiveTab("guards")}
            className={`flex items-center gap-1.5 px-3 py-2 rounded-t border-t border-x transition-all ${
              activeTab === "guards"
                ? "bg-ink-900 border-cyan-500/50 text-cyan-300 font-bold"
                : "border-transparent text-ink-400 hover:text-ink-200"
            }`}
          >
            <UserCheck className="w-3.5 h-3.5" /> Guard SLA & Dispatch
          </button>

          <button
            onClick={() => setActiveTab("false_alarms")}
            className={`flex items-center gap-1.5 px-3 py-2 rounded-t border-t border-x transition-all ${
              activeTab === "false_alarms"
                ? "bg-ink-900 border-cyan-500/50 text-cyan-300 font-bold"
                : "border-transparent text-ink-400 hover:text-ink-200"
            }`}
          >
            <BellOff className="w-3.5 h-3.5" /> False Alarm Reduction
          </button>

          <button
            onClick={() => setActiveTab("targets")}
            className={`flex items-center gap-1.5 px-3 py-2 rounded-t border-t border-x transition-all ${
              activeTab === "targets"
                ? "bg-ink-900 border-cyan-500/50 text-cyan-300 font-bold"
                : "border-transparent text-ink-400 hover:text-ink-200"
            }`}
          >
            <Crosshair className="w-3.5 h-3.5" /> Target Classification
          </button>
        </div>

        {/* Tab Content Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {activeTab === "sectors" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase text-ink-300">
                  Perimeter Sector Risk Index & Breach Frequency
                </span>
                <span className="text-[11px] text-ink-500">
                  Formula: P0×40 + P1×25 + P2×12 + P3×4 + Unresolved Multiplier
                </span>
              </div>

              <div className="space-y-2">
                {data?.all_sectors?.map((sector) => (
                  <div
                    key={sector.sector_id}
                    className="p-3.5 rounded-lg bg-ink-900/60 border border-ink-800 hover:border-cyan-500/40 transition-all"
                  >
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <MapPin className="w-4 h-4 text-cyan-400 shrink-0" />
                        <div>
                          <div className="font-bold text-xs sm:text-sm text-ink-100 flex items-center gap-2">
                            {sector.sector_name}
                            <span className="text-[10px] text-ink-500 font-mono">
                              [{sector.primary_camera_id}]
                            </span>
                          </div>
                          <div className="text-[11px] text-ink-400 flex items-center gap-3 mt-0.5">
                            <span>Total Breaches: <strong className="text-ink-200">{sector.total_breaches}</strong></span>
                            <span>P0: <strong className="text-red-400">{sector.p0_count}</strong></span>
                            <span>P1: <strong className="text-amber-400">{sector.p1_count}</strong></span>
                            <span>P2: <strong className="text-yellow-400">{sector.p2_count}</strong></span>
                            <span>Unresolved: <strong className="text-rose-400">{sector.unresolved_count}</strong></span>
                            <span>Target: <strong className="text-cyan-400 capitalize">{sector.top_object_class}</strong></span>
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-3 shrink-0">
                        {/* Progress Bar */}
                        <div className="w-32 bg-ink-800 h-2 rounded-full overflow-hidden hidden md:block">
                          <div
                            className={`h-full rounded-full ${
                              sector.risk_score >= 75
                                ? "bg-red-500"
                                : sector.risk_score >= 50
                                ? "bg-amber-500"
                                : sector.risk_score >= 25
                                ? "bg-yellow-500"
                                : "bg-emerald-500"
                            }`}
                            style={{ width: `${Math.min(100, sector.risk_score)}%` }}
                          />
                        </div>

                        <div className="text-right">
                          <div className="text-xs font-black text-ink-200">
                            SCORE: {sector.risk_score.toFixed(1)}
                          </div>
                          <span
                            className={`inline-block mt-0.5 px-2 py-0.5 text-[9px] font-bold rounded border ${getRiskBadge(
                              sector.risk_level
                            )}`}
                          >
                            {sector.risk_level}
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeTab === "temporal" && (
            <div className="space-y-4">
              <div className="p-3 rounded-lg bg-cyan-950/30 border border-cyan-500/30 flex items-center justify-between">
                <div>
                  <div className="text-xs font-bold text-cyan-300">
                    PEAK BREACH WINDOW: {data?.temporal_summary?.peak_window_label}
                  </div>
                  <div className="text-[11px] text-ink-400 mt-0.5">
                    Nocturnal Incursions: {data?.temporal_summary?.nocturnal_breaches} ({data?.temporal_summary?.nocturnal_ratio_pct.toFixed(1)}%) vs Diurnal: {data?.temporal_summary?.diurnal_breaches}
                  </div>
                </div>
                <div className="text-right">
                  <span className="text-xs text-ink-400">Peak Hour Load:</span>
                  <div className="text-base font-bold text-amber-400">
                    {data?.temporal_summary?.peak_hour_count} breaches/hr
                  </div>
                </div>
              </div>

              {/* Hourly 24H Bar Chart */}
              <div className="p-4 rounded-lg bg-ink-900/60 border border-ink-800">
                <span className="text-xs font-bold text-ink-300 block mb-3">
                  24-Hour Intrusion Distribution (00:00 to 23:00 UTC)
                </span>
                <div className="grid grid-cols-12 sm:grid-cols-24 gap-1 items-end h-40 pt-6">
                  {data?.temporal_summary?.hourly_counts?.map((count, hour) => {
                    const maxVal = Math.max(...(data?.temporal_summary?.hourly_counts ?? [1]), 1);
                    const pct = (count / maxVal) * 100;
                    const isPeak = data?.temporal_summary?.peak_hours?.includes(hour);
                    return (
                      <div key={hour} className="flex flex-col items-center h-full justify-end group">
                        <span className="text-[9px] text-ink-500 mb-1 group-hover:text-cyan-400 font-mono">
                          {count > 0 ? count : ""}
                        </span>
                        <div
                          className={`w-full rounded-t transition-all ${
                            isPeak
                              ? "bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.5)]"
                              : count > 0
                              ? "bg-cyan-500/70 hover:bg-cyan-400"
                              : "bg-ink-800"
                          }`}
                          style={{ height: `${Math.max(pct, 4)}%` }}
                        />
                        <span className="text-[8px] text-ink-500 mt-1 font-mono">
                          {hour}h
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {activeTab === "guards" && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3 rounded-lg bg-ink-900/60 border border-ink-800">
                  <div className="text-[10px] text-ink-400">TOTAL DISPATCHES</div>
                  <div className="text-lg font-black text-cyan-300 mt-1">
                    {data?.guard_performance?.total_dispatches ?? 0}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-ink-900/60 border border-ink-800">
                  <div className="text-[10px] text-ink-400">MEDIAN LATENCY</div>
                  <div className="text-lg font-black text-emerald-400 mt-1">
                    {data?.guard_performance?.median_dispatch_latency_seconds?.toFixed(1) ?? 0}s
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-ink-900/60 border border-ink-800">
                  <div className="text-[10px] text-ink-400">95TH PERCENTILE</div>
                  <div className="text-lg font-black text-yellow-400 mt-1">
                    {data?.guard_performance?.p95_dispatch_latency_seconds?.toFixed(1) ?? 0}s
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-ink-900/60 border border-ink-800">
                  <div className="text-[10px] text-ink-400">SLA COMPLIANCE (&lt;120s)</div>
                  <div className="text-lg font-black text-emerald-400 mt-1">
                    {data?.guard_performance?.sla_compliance_rate_pct?.toFixed(1) ?? 100}%
                  </div>
                </div>
              </div>

              <div className="p-4 rounded-lg bg-ink-900/60 border border-ink-800 space-y-2">
                <span className="text-xs font-bold text-ink-300">Patrol Intercept Performance Analysis</span>
                <p className="text-xs text-ink-400">
                  Target dispatch SLA is fixed at 120 seconds. The security response team is maintaining a{" "}
                  <strong className="text-emerald-400">
                    {data?.guard_performance?.sla_compliance_rate_pct?.toFixed(1) ?? 100}%
                  </strong>{" "}
                  compliance threshold. Mean resolution time across on-site investigations is{" "}
                  <strong className="text-cyan-300">
                    {data?.guard_performance?.mean_resolution_seconds?.toFixed(1) ?? 0}s
                  </strong>.
                </p>
              </div>
            </div>
          )}

          {activeTab === "false_alarms" && (
            <div className="space-y-4">
              <div className="p-4 rounded-lg bg-ink-900/60 border border-ink-800 space-y-3">
                <span className="text-xs font-bold text-ink-300">False Alarm Root Cause Taxonomy</span>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {Object.entries(data?.false_alarm_reduction?.taxonomy_breakdown ?? {}).map(
                    ([cause, count]) => (
                      <div
                        key={cause}
                        className="p-2.5 rounded bg-ink-950/70 border border-ink-800 flex justify-between items-center"
                      >
                        <span className="text-[11px] text-ink-400 capitalize">
                          {cause.replace("_", " ").toLowerCase()}
                        </span>
                        <span className="text-xs font-bold text-cyan-400">{count}</span>
                      </div>
                    )
                  )}
                </div>
              </div>

              {data?.false_alarm_reduction?.noisy_cameras && data.false_alarm_reduction.noisy_cameras.length > 0 && (
                <div className="p-4 rounded-lg bg-ink-900/60 border border-amber-500/30 space-y-2">
                  <span className="text-xs font-bold text-amber-400 flex items-center gap-1.5">
                    <AlertTriangle className="w-4 h-4" /> Cameras Requiring Sensitivity Tuning
                  </span>
                  <div className="space-y-1.5">
                    {data.false_alarm_reduction.noisy_cameras.map((nc) => (
                      <div
                        key={nc.camera_id}
                        className="p-2 rounded bg-ink-950/80 border border-ink-800 text-xs flex flex-col sm:flex-row justify-between gap-1"
                      >
                        <div>
                          <strong className="text-cyan-400">{nc.camera_id}</strong>: False alarm rate {nc.false_alarm_rate_pct.toFixed(1)}% ({nc.false_alarms}/{nc.total_alarms}) — Trigger: {nc.primary_cause}
                        </div>
                        <div className="text-[11px] text-amber-300 font-mono">
                          {nc.recommendation}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {activeTab === "targets" && (
            <div className="space-y-4">
              <span className="text-xs font-bold text-ink-300 block">
                Classified Intruder Breakdown
              </span>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {Object.entries(data?.target_classification?.breakdown ?? {}).map(
                  ([targetClass, count]) => {
                    const pct = data?.target_classification?.percentages?.[targetClass] ?? 0;
                    return (
                      <div
                        key={targetClass}
                        className="p-3 rounded-lg bg-ink-900/60 border border-ink-800 space-y-1"
                      >
                        <div className="text-[11px] text-ink-400 capitalize">
                          {targetClass.replace("_", " ")}
                        </div>
                        <div className="text-lg font-black text-cyan-300">{count}</div>
                        <div className="text-[10px] text-ink-500">{pct.toFixed(1)}% of total</div>
                      </div>
                    );
                  }
                )}
              </div>
            </div>
          )}

          {/* Commander Directives Callout */}
          <div className="p-3.5 rounded-lg bg-cyan-950/20 border border-cyan-500/20 space-y-1.5">
            <span className="text-xs font-bold text-cyan-300 flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-cyan-400" /> Commander's Actionable Directives
            </span>
            <ul className="text-xs text-ink-300 space-y-1 list-disc list-inside">
              {data?.tactical_recommendations?.map((rec, idx) => (
                <li key={idx}>{rec}</li>
              ))}
            </ul>
          </div>
        </div>

          </>
        ) : (
          <RemoteDataNotice
            state={analyticsState}
            emptyMessage="No analytics summary is available."
            onRetry={() => void loadData()}
            className="m-6"
          />
        )}

        {/* Modal Footer Controls */}
        <div className="flex flex-col sm:flex-row items-center justify-between gap-3 px-6 py-3 bg-ink-900/90 border-t border-ink-800">
          <div className="text-[11px] text-ink-500">
            Audit Ready • RFC-4180 Compliant • Updated: {data?.generated_at?.slice(0, 19).replace("T", " ")} UTC
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleExportCsv}
              disabled={!data}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-950 border border-cyan-500/50 hover:bg-cyan-900 text-cyan-300 text-xs font-bold transition-all shadow-[0_0_10px_rgba(6,182,212,0.2)]"
            >
              <Download className="w-3.5 h-3.5" /> Export CSV Report
            </button>

            <button
              onClick={handleExportJson}
              disabled={!data}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-ink-800 border border-ink-700 hover:bg-ink-700 text-ink-200 text-xs font-bold transition-all"
            >
              <Download className="w-3.5 h-3.5" /> Export JSON
            </button>

            <button
              onClick={onClose}
              className="px-4 py-1.5 rounded-lg bg-ink-800 hover:bg-ink-700 text-ink-300 text-xs font-bold transition-all"
            >
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
