import { useEffect, useState } from "react";
import { Activity, CheckCircle2, Filter, Radio, XCircle } from "lucide-react";
import { getAuditSummary, listAuditEvents, type AuditEvent, type AuditSummary } from "../../api/client";
import { readableError } from "../../utils/errors";

export function AuditDesk({ token }: { token: string }) {
  const [summary, setSummary] = useState<AuditSummary | null>(null);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [result, setResult] = useState<"all" | "success" | "failed">("all");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      getAuditSummary(token),
      listAuditEvents(token, result === "all" ? {} : { result }),
    ]).then(([nextSummary, nextEvents]) => {
      if (!cancelled) { setSummary(nextSummary); setEvents(nextEvents); setError(null); }
    }).catch((caught) => { if (!cancelled) setError(readableError(caught)); });
    return () => { cancelled = true; };
  }, [token, result]);

  const peak = Math.max(...(summary?.daily_counts ?? [1]), 1);
  return (
    <section className="admin-section audit-desk">
      <div className="section-heading">
        <div><p className="eyebrow text-mint">Operational trail</p><h1>Audit desk</h1><p>One view for access signals, session changes, and the people behind each decision.</p></div>
        <div className="audit-live"><Radio size={15} /> Local record · 7 days</div>
      </div>
      {error && <div className="admin-error" role="alert"><XCircle size={18} /><span>{error}</span></div>}
      <div className="audit-metrics">
        <article><span>Total events</span><strong>{summary?.total_events ?? 0}</strong><small>in the selected window</small></article>
        <article><span>Successful signals</span><strong className="audit-success-text">{summary?.successful_events ?? 0}</strong><small>access and admin actions</small></article>
        <article><span>Failed signals</span><strong className="audit-fail-text">{summary?.failed_events ?? 0}</strong><small>review when patterns change</small></article>
        <article><span>Active members</span><strong>{summary?.active_members ?? 0}</strong><small>currently eligible</small></article>
      </div>
      <div className="audit-grid">
        <article className="audit-chart-card">
          <div className="card-heading"><div><p className="eyebrow">Pulse</p><h2>Event volume</h2></div><Activity size={19} /></div>
          <div className="audit-bars" aria-label="Audit events by day">
            {(summary?.daily_counts ?? Array(7).fill(0)).map((count, index) => <div className="audit-bar-wrap" key={`${index}-${count}`}><span style={{ height: `${Math.max(count ? (count / peak) * 100 : 4, 4)}%` }} className="audit-bar" title={`${count} events`} /><small>{index === 6 ? "Today" : `-${6 - index}`}</small></div>)}
          </div>
        </article>
        <article className="audit-events-card">
          <div className="card-heading"><div><p className="eyebrow">Trace log</p><h2>Recent events</h2></div><Filter size={17} /></div>
          <div className="audit-filters" role="group" aria-label="Event result filter">
            {(["all", "success", "failed"] as const).map((option) => <button key={option} type="button" className={result === option ? "active" : ""} onClick={() => setResult(option)}>{option}</button>)}
          </div>
          {events.length ? <ol className="audit-event-list">{events.map((event) => <li key={event.id}><span className={event.result === "success" ? "audit-event-icon success" : "audit-event-icon failed"}>{event.result === "success" ? <CheckCircle2 size={16} /> : <XCircle size={16} />}</span><div><strong>{event.member_name || (event.actor_role === "admin" ? "Administrator" : "Unknown member")}</strong><small>{event.event_type.split("_").join(" ")}{event.failure_code ? ` · ${event.failure_code}` : ""}</small></div><time>{new Date(event.occurred_at).toLocaleString()}</time></li>)}</ol> : <div className="activity-empty"><Activity size={26} /><strong>No events match this filter</strong><p>New access signals will appear here.</p></div>}
        </article>
      </div>
    </section>
  );
}
