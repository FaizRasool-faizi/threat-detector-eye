import React, { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Clock3, RefreshCw, ShieldCheck } from "lucide-react";
import {
  ApiIncident,
  ApiIncidentAudit,
  ApiIncidentEvent,
  dispatchGuard,
  fetchIncidentAudits,
  fetchIncidentEvents,
  fetchIncidents,
  resolveIncident,
  verifyIncident,
} from "../services/api";

type StatusFilter = "ALL" | "DETECTED" | "VERIFIED" | "GUARD_DISPATCHED" | "RESOLVED" | "FALSE_ALARM";

const STATUS_LABEL: Record<string, string> = {
  DETECTED: "Active",
  VERIFIED: "Acknowledged",
  GUARD_DISPATCHED: "Simulated dispatch",
  RESOLVED: "Resolved",
  FALSE_ALARM: "False Alarm",
};

const formatDateTime = (seconds?: number | null) =>
  seconds ? new Date(seconds * 1000).toLocaleString() : "—";

export const IncidentHistoryPage: React.FC = () => {
  const [incidents, setIncidents] = useState<ApiIncident[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [audits, setAudits] = useState<ApiIncidentAudit[]>([]);
  const [events, setEvents] = useState<ApiIncidentEvent[]>([]);
  const [status, setStatus] = useState<StatusFilter>("ALL");
  const [severity, setSeverity] = useState("ALL");
  const [camera, setCamera] = useState("ALL");
  const [zone, setZone] = useState("ALL");
  const [threatType, setThreatType] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setLoading(true);
    const result = await fetchIncidents(500);
    if (result.ok) {
      setIncidents(result.data);
      setError("");
      setSelectedId((current) => current && result.data.some((item) => item.id === current)
        ? current
        : result.data[0]?.id ?? null);
    } else {
      setError(result.error || "Could not load incident history.");
    }
    setLoading(false);
  };

  useEffect(() => { void load(); }, []);

  const filtered = useMemo(() => incidents.filter((incident) => {
    const time = incident.timestamp ? new Date(incident.timestamp * 1000) : null;
    const afterFrom = !fromDate || (time !== null && time >= new Date(`${fromDate}T00:00:00`));
    const beforeTo = !toDate || (time !== null && time <= new Date(`${toDate}T23:59:59.999`));
    const zoneName = incident.details?.zone_name || incident.zone_id || "Unassigned";
    return (status === "ALL" || incident.status === status)
      && (severity === "ALL" || incident.threat_level === severity)
      && (camera === "ALL" || incident.camera_id === camera)
      && (zone === "ALL" || zoneName === zone)
      && (!threatType || incident.event_type.toLowerCase().includes(threatType.toLowerCase()))
      && afterFrom && beforeTo;
  }), [incidents, status, severity, camera, zone, threatType, fromDate, toDate]);

  const selected = incidents.find((incident) => incident.id === selectedId) || null;

  useEffect(() => {
    if (!selected) {
      setAudits([]);
      setEvents([]);
      return;
    }
    let cancelled = false;
    void Promise.all([fetchIncidentAudits(selected.id), fetchIncidentEvents(selected.id)]).then(([auditResult, eventResult]) => {
      if (cancelled) return;
      setAudits(auditResult.ok ? auditResult.data : []);
      setEvents(eventResult.ok ? eventResult.data : []);
    });
    return () => { cancelled = true; };
  }, [selectedId]);

  const updateStatus = async (action: "acknowledge" | "dispatch" | "resolve") => {
    if (!selected || busy) return;
    setBusy(true);
    let ok = false;
    if (action === "acknowledge") ok = await verifyIncident(selected.id);
    if (action === "dispatch") ok = await dispatchGuard(selected.id, "PATROL-01", selected.zone_id || "PERIMETER");
    if (action === "resolve") ok = await resolveIncident(selected.id);
    setBusy(false);
    if (ok) await load();
    else setError(`Could not ${action} incident ${selected.id}. Refresh and check its current status.`);
  };

  const cameras = Array.from(new Set(incidents.map((item) => item.camera_id).filter(Boolean))) as string[];
  const zones = Array.from(new Set(incidents.map((item) => item.details?.zone_name || item.zone_id).filter(Boolean))) as string[];
  const dispatch = selected?.details?.guard_dispatch;
  const timeline = [
    ...events.map((event) => ({
      key: `event-${event.id}`,
      time: event.first_seen_at,
      label: event.event_type.replace(/_/g, " "),
      detail: `${event.occurrence_count} observation${event.occurrence_count === 1 ? "" : "s"}${event.object_id ? ` · Track ${event.object_id}` : ""}`,
      kind: "event",
    })),
    ...audits.map((audit) => ({
      key: `audit-${audit.id}`,
      time: new Date(audit.timestamp).getTime() / 1000,
      label: `${STATUS_LABEL[audit.new_status] || audit.new_status}`,
      detail: `${audit.operator_id} · ${audit.notes}`,
      kind: "status",
    })),
  ].sort((a, b) => a.time - b.time);

  return (
    <section className="flex-1 min-h-0 overflow-y-auto bg-[#060a14] p-4 sm:p-6 text-slate-100">
      <div className="mx-auto max-w-[1700px] space-y-4">
        <header className="flex items-center justify-between gap-4">
          <div>
            <p className="text-[10px] font-bold uppercase tracking-[0.25em] text-cyan-400">Operations archive</p>
            <h1 className="mt-1 text-xl font-bold">Incident History</h1>
            <p className="mt-1 text-xs text-slate-400">Database records, lifecycle status, dispatch details, and correlated AI events.</p>
          </div>
          <button onClick={() => void load()} className="flex items-center gap-2 rounded-lg border border-[#203553] bg-[#0b1423] px-3 py-2 text-xs text-slate-300 hover:text-white" title="Refresh incident history">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </button>
        </header>

        <div className="grid grid-cols-2 gap-2 rounded-xl border border-[#172844] bg-[#091222] p-3 md:grid-cols-4 xl:grid-cols-7">
          <select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value as StatusFilter)} className="filter-select">
            <option value="ALL">All statuses</option><option value="DETECTED">Active</option><option value="VERIFIED">Acknowledged</option><option value="GUARD_DISPATCHED">Simulated dispatch</option><option value="RESOLVED">Resolved</option><option value="FALSE_ALARM">False alarm</option>
          </select>
          <select aria-label="Filter by severity" value={severity} onChange={(e) => setSeverity(e.target.value)} className="filter-select">
            <option value="ALL">All severity</option>{["P0", "P1", "P2", "P3", "P4"].map((level) => <option key={level}>{level}</option>)}
          </select>
          <select aria-label="Filter by camera" value={camera} onChange={(e) => setCamera(e.target.value)} className="filter-select">
            <option value="ALL">All cameras</option>{cameras.map((item) => <option key={item}>{item}</option>)}
          </select>
          <select aria-label="Filter by zone" value={zone} onChange={(e) => setZone(e.target.value)} className="filter-select">
            <option value="ALL">All zones</option>{zones.map((item) => <option key={item}>{item}</option>)}
          </select>
          <input aria-label="Filter by threat type" value={threatType} onChange={(e) => setThreatType(e.target.value)} placeholder="Threat type" className="filter-select" />
          <input aria-label="From date" type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} className="filter-select" />
          <input aria-label="To date" type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} className="filter-select" />
        </div>
        <style>{`.filter-select{min-width:0;border:1px solid #203553;border-radius:.55rem;background:#0b1423;padding:.5rem .65rem;color:#cbd5e1;font-size:.72rem;outline:none}.filter-select:focus{border-color:#0891b2}`}</style>

        {error && <div role="alert" className="rounded-lg border border-amber-500/40 bg-amber-950/30 px-3 py-2 text-xs text-amber-200">{error}</div>}

        <div className="grid min-h-[520px] grid-cols-1 gap-4 xl:grid-cols-12">
          <div className="overflow-hidden rounded-xl border border-[#172844] bg-[#091222] xl:col-span-7">
            <div className="flex items-center justify-between border-b border-[#172844] px-4 py-3">
              <h2 className="text-sm font-semibold">Recorded incidents</h2><span className="font-mono text-[10px] text-slate-500">{filtered.length} shown · {incidents.length} stored</span>
            </div>
            {loading ? <div className="p-8 text-center text-xs text-slate-500">Loading database records…</div>
              : filtered.length === 0 ? <div className="p-8 text-center text-xs text-slate-500">No incidents match these filters.</div>
                : <div className="max-h-[70vh] overflow-auto">
                  <table className="w-full min-w-[760px] text-left text-xs">
                    <thead className="sticky top-0 bg-[#0b1628] text-[10px] uppercase tracking-wider text-slate-500"><tr>{["Incident / Date", "Camera / Zone", "Threat / Object", "Severity", "Status", "Dispatch / Guard"].map((name) => <th key={name} className="px-3 py-2.5 font-semibold">{name}</th>)}</tr></thead>
                    <tbody>{filtered.map((incident) => {
                      const selectedRow = incident.id === selectedId;
                      const guard = incident.details?.guard_dispatch;
                      return <tr key={incident.id} onClick={() => setSelectedId(incident.id)} className={`cursor-pointer border-t border-[#14243a] transition hover:bg-cyan-950/20 ${selectedRow ? "bg-cyan-950/25" : ""}`}>
                        <td className="px-3 py-3"><span className="block font-mono font-bold text-cyan-200">{incident.id}</span><span className="mt-1 block text-[10px] text-slate-500">{formatDateTime(incident.timestamp)}</span></td>
                        <td className="px-3 py-3"><span className="block text-slate-200">{incident.camera_id || "—"}</span><span className="mt-1 block max-w-40 truncate text-[10px] text-slate-500">{incident.details?.zone_name || incident.zone_id || "—"}</span></td>
                        <td className="px-3 py-3"><span className="block text-slate-200">{incident.event_type.replace(/_/g, " ")}</span><span className="mt-1 block text-[10px] text-slate-500">{incident.object_class}{incident.track_id != null ? ` · track ${incident.track_id}` : ""}</span></td>
                        <td className="px-3 py-3"><span className="rounded border border-rose-500/30 bg-rose-950/40 px-2 py-1 font-mono text-[10px] text-rose-300">{incident.threat_level}</span></td>
                        <td className="px-3 py-3"><span className="text-[10px] text-slate-300">{STATUS_LABEL[incident.status] || incident.status}</span></td>
                        <td className="px-3 py-3"><span className="block text-[10px] text-slate-300">{guard?.guard_callsign || "—"}</span><span className="mt-1 block text-[10px] text-slate-500">{guard?.guard_name || "No patrol assigned"}</span></td>
                      </tr>;
                    })}</tbody>
                  </table>
                </div>}
          </div>

          <aside className="space-y-4 rounded-xl border border-[#172844] bg-[#091222] p-4 xl:col-span-5">
            {!selected ? <div className="grid h-full place-items-center text-xs text-slate-500">Select an incident to inspect its timeline.</div> : <>
              <div className="flex items-start justify-between gap-3">
                <div><p className="font-mono text-[10px] text-cyan-300">{selected.id}</p><h2 className="mt-1 text-sm font-bold">{selected.event_type.replace(/_/g, " ")}</h2><p className="mt-1 text-[11px] text-slate-400">{selected.camera_id || "Unknown camera"} · {selected.details?.zone_name || selected.zone_id || "Unassigned zone"}</p></div>
                <span className="rounded border border-slate-600 px-2 py-1 text-[10px] text-slate-200">{STATUS_LABEL[selected.status] || selected.status}</span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-[10px]">
                <div className="rounded-lg border border-[#172844] bg-[#070e1a] p-2"><span className="text-slate-500">First detected</span><p className="mt-1 text-slate-200">{formatDateTime(selected.first_detected_at ?? selected.timestamp)}</p></div>
                <div className="rounded-lg border border-[#172844] bg-[#070e1a] p-2"><span className="text-slate-500">Last detected</span><p className="mt-1 text-slate-200">{formatDateTime(selected.last_detected_at ?? selected.timestamp)}</p></div>
                <div className="rounded-lg border border-[#172844] bg-[#070e1a] p-2"><span className="text-slate-500">Created / Updated</span><p className="mt-1 text-slate-200">{new Date(selected.created_at).toLocaleString()}<br />{new Date(selected.updated_at).toLocaleString()}</p></div>
                <div className="rounded-lg border border-[#172844] bg-[#070e1a] p-2"><span className="text-slate-500">Resolved</span><p className="mt-1 text-slate-200">{selected.resolved_at ? new Date(selected.resolved_at).toLocaleString() : "—"}</p></div>
                <div className="rounded-lg border border-[#172844] bg-[#070e1a] p-2"><span className="text-slate-500">Severity / object</span><p className="mt-1 text-slate-200">{selected.threat_level} · {selected.object_class}</p></div>
                <div className="rounded-lg border border-[#172844] bg-[#070e1a] p-2"><span className="text-slate-500">Dispatch / assigned patrol</span><p className="mt-1 text-slate-200">{dispatch?.dispatch_time ? new Date(dispatch.dispatch_time).toLocaleString() : "—"} · {dispatch?.guard_callsign || "Unassigned"}{dispatch?.guard_name ? ` (${dispatch.guard_name})` : ""}</p></div>
              </div>
              <div className="flex flex-wrap gap-2">
                {selected.status === "DETECTED" && <button disabled={busy} onClick={() => void updateStatus("acknowledge")} className="rounded-lg border border-cyan-500/40 bg-cyan-950/40 px-3 py-2 text-[10px] font-bold text-cyan-200 disabled:opacity-50">Acknowledge</button>}
                {["DETECTED", "VERIFIED"].includes(selected.status) && <button disabled={busy} onClick={() => void updateStatus("dispatch")} className="rounded-lg border border-red-500/50 bg-red-900/70 px-3 py-2 text-[10px] font-bold text-white disabled:opacity-50">Dispatch guard patrol</button>}
                {["DETECTED", "VERIFIED", "GUARD_DISPATCHED"].includes(selected.status) && <button disabled={busy} onClick={() => void updateStatus("resolve")} className="rounded-lg border border-emerald-500/40 bg-emerald-950/40 px-3 py-2 text-[10px] font-bold text-emerald-200 disabled:opacity-50">Resolve</button>}
              </div>

              <div className="space-y-2">
                <h3 className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-slate-300"><Clock3 className="h-3.5 w-3.5 text-cyan-400" /> Timeline</h3>
                <div className="max-h-64 space-y-2 overflow-auto border-l border-[#203553] pl-3">
                  {timeline.length === 0 ? <p className="text-[10px] text-slate-500">No event or status history is recorded yet.</p> : timeline.map((item) => <div key={item.key} className="relative rounded-lg border border-[#172844] bg-[#070e1a] p-2">
                    <span className={`absolute -left-[19px] top-3 h-2 w-2 rounded-full ${item.kind === "status" ? "bg-amber-400" : "bg-cyan-400"}`} />
                    <p className="flex items-center gap-1.5 text-[10px] font-semibold text-slate-100">{item.kind === "status" ? <ShieldCheck className="h-3 w-3 text-amber-300" /> : <AlertTriangle className="h-3 w-3 text-cyan-300" />}{item.label}</p>
                    <p className="mt-1 text-[9px] text-slate-500">{formatDateTime(item.time)} · {item.detail}</p>
                  </div>) }
                </div>
              </div>
            </>}
          </aside>
        </div>
      </div>
    </section>
  );
};
