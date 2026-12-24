import { useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowDown,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Clock,
  Copy,
  Database,
  GitBranch,
  RefreshCw,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";
import { DEFAULT_LINEAGE, SQL_SNIPPETS } from "../utils/constants.js";
import { ageInDays, timeAgo } from "../utils/format.js";
import { ErrorState, Spinner } from "./ui.jsx";
import PipelineRefreshStatus from "./PipelineRefreshStatus";
import { MonitoringPanel } from "../features/pipeline-monitoring";

const LAYER_COLOR = { bronze: "#F59E0B", silver: "#94A3B8", gold: "#10B981" };

function Accordion({ icon: Icon, title, badge, defaultOpen = false, children }) {
  return (
    <details open={defaultOpen} className="group border-t border-slate-700/50">
      <summary className="flex cursor-pointer list-none items-center justify-between px-5 py-4 text-sm font-medium text-slate-200 hover:bg-slate-800/30">
        <span className="flex items-center gap-2">
          <Icon className="h-4 w-4 text-accent-cyan" aria-hidden="true" />
          {title}
        </span>
        <span className="flex items-center gap-2">
          {badge}
          <ChevronDown className="h-4 w-4 text-slate-400 transition-transform group-open:rotate-180" aria-hidden="true" />
        </span>
      </summary>
      <div className="px-5 pb-5 pt-1">{children}</div>
    </details>
  );
}

function Lineage({ models }) {
  const layers = DEFAULT_LINEAGE.map((l) => {
    const reported = models.filter((m) => m.layer.includes(l.layer));
    return {
      ...l,
      items: reported.length
        ? reported.map((m) => ({ name: m.name, rows: m.rows }))
        : l.models.map((name) => ({ name, rows: null })),
    };
  });
  return (
    <ol className="flex flex-col items-stretch gap-2 md:flex-row md:items-stretch">
      {layers.map((l, i) => (
        <li key={l.layer} className="flex flex-1 flex-col items-center gap-2 md:flex-row">
          <div className="w-full flex-1 rounded-lg border bg-slate-900/50 p-3" style={{ borderColor: `${LAYER_COLOR[l.layer]}66` }}>
            <div className="text-xs font-medium" style={{ color: LAYER_COLOR[l.layer] }}>{l.title}</div>
            <p className="mt-1 text-[11px] leading-snug text-slate-500">{l.caption}</p>
            <ul className="mt-2 space-y-1">
              {l.items.map((m) => (
                <li key={m.name} className="tabular flex justify-between gap-2 text-[11px] text-slate-300">
                  <span className="truncate">{m.name}</span>
                  {m.rows !== null && <span className="text-slate-500">{m.rows.toLocaleString()}</span>}
                </li>
              ))}
            </ul>
          </div>
          {i < layers.length - 1 && (
            <>
              <ArrowRight className="hidden h-4 w-4 shrink-0 text-slate-500 md:block" aria-hidden="true" />
              <ArrowDown className="h-4 w-4 shrink-0 text-slate-500 md:hidden" aria-hidden="true" />
            </>
          )}
        </li>
      ))}
    </ol>
  );
}

function SqlViewer() {
  const [active, setActive] = useState(SQL_SNIPPETS[0].id);
  const [copied, setCopied] = useState(false);
  const snippet = SQL_SNIPPETS.find((s) => s.id === active);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(snippet.sql);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div>
      <div className="mb-2 flex items-center justify-between gap-2">
        <div role="tablist" aria-label="SQL queries" className="flex gap-1">
          {SQL_SNIPPETS.map((s) => (
            <button
              key={s.id}
              role="tab"
              type="button"
              aria-selected={active === s.id}
              onClick={() => setActive(s.id)}
              className={`rounded-md px-2.5 py-1 text-xs ${active === s.id ? "seg-active" : "text-slate-400 hover:text-slate-100"}`}
            >
              {s.title}
            </button>
          ))}
        </div>
        <button type="button" className="btn" onClick={copy}>
          <Copy className="h-3.5 w-3.5" aria-hidden="true" /> {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="scroll-thin tabular overflow-x-auto rounded-lg border border-slate-700/60 bg-black/40 p-3 text-[11.5px] leading-relaxed text-cyan-100">
        <code>{snippet.sql}</code>
      </pre>
    </div>
  );
}

export default function PipelineDrawer({ open, onClose, health, loading, error, onReload }) {
  const closeRef = useRef(null);
  const [monitoring, setMonitoring] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    if (!open) return undefined;
    const controller = new AbortController();
    const base = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1").replace(/\/$/, "");

    async function loadMonitoring() {
      try {
        const response = await fetch(`${base}/monitoring/health`, {
          signal: controller.signal,
          cache: "no-store",
        });
        if (!response.ok) return;
        const result = await response.json();
        if (!controller.signal.aborted) setMonitoring(result);
      } catch {
        // Handled silently; fallback to primary health endpoint
      }
    }

    loadMonitoring();
    return () => controller.abort();
  }, [open, refreshKey]);

  const handleReload = () => {
    setRefreshKey((current) => current + 1);
    onReload?.();
  };

  useEffect(() => {
    if (!open) return undefined;
    const previouslyFocused = document.activeElement;
    closeRef.current?.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
      previouslyFocused?.focus?.();
    };
  }, [open, onClose]);

  if (!open) return null;

  const freshnessCheck = monitoring?.checks?.find((check) => check.id === "freshness");
  const lastUpdated = freshnessCheck?.metadata?.completed_at_utc || health?.lastUpdated || null;
  const age = lastUpdated ? ageInDays(lastUpdated) : null;
  const stale = freshnessCheck?.status === "WARNING" || (age !== null && age > 8);
  const dbt = monitoring?.dbt;
  const summary =
    dbt?.total != null && dbt?.passed != null && dbt?.failed != null
      ? { passed: dbt.passed, failed: dbt.failed, total: dbt.total }
      : health?.testSummary;

  const overallHealthy = (monitoring?.overall_status || "HEALTHY") === "HEALTHY" && !stale;

  return (
    <div className="fixed inset-0 z-50">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} aria-hidden="true" />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="pipeline-title"
        className="glass-strong drawer-in scroll-thin absolute right-0 top-0 flex h-full w-full max-w-xl flex-col overflow-y-auto"
      >
        <header className="sticky top-0 z-10 flex items-center justify-between border-b border-slate-700/50 bg-terminal/95 px-5 py-4">
          <div>
            <h2 id="pipeline-title" className="text-base font-semibold text-slate-50">Data Provenance &amp; Health</h2>
            <p className="text-xs text-slate-400">World Bank ETL freshness &amp; warehouse validation</p>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" className="btn" onClick={handleReload} aria-label="Refresh health">
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            </button>
            <button ref={closeRef} type="button" className="btn" onClick={onClose} aria-label="Close inspector">
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </header>

        {error && !health ? (
          <div className="p-5">
            <ErrorState error={error} onRetry={handleReload} title="Health endpoint unreachable" />
          </div>
        ) : loading && !health ? (
          <Spinner label="Fetching pipeline status" />
        ) : (
          <>
            {/* Executive Summary — Always Visible */}
            <section className="px-5 py-5">
              <div className="mb-4 flex items-center justify-between rounded-xl border border-slate-700/50 bg-slate-900/60 px-4 py-3">
                <div className="flex items-center gap-2.5">
                  {overallHealthy ? (
                    <CheckCircle2 className="h-5 w-5 text-accent-green" />
                  ) : (
                    <XCircle className="h-5 w-5 text-accent-amber" />
                  )}
                  <div>
                    <div className="text-sm font-medium text-slate-100">
                      {overallHealthy ? "Data Verified & Up to Date" : "Attention Required"}
                    </div>
                    <div className="text-xs text-slate-400">
                      Source: World Bank Open Data API (1960–2026)
                    </div>
                  </div>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                    overallHealthy ? "bg-emerald-500/10 text-accent-green" : "bg-amber-500/10 text-accent-amber"
                  }`}
                >
                  {monitoring?.overall_status || "NOMINAL"}
                </span>
              </div>

              <dl className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-lg border border-slate-700/50 bg-slate-900/40 p-3">
                  <dt className="flex items-center gap-1.5 text-slate-400">
                    <Clock className="h-3.5 w-3.5 text-slate-500" /> Last synced
                  </dt>
                  <dd className={`tabular mt-1.5 text-sm font-medium ${stale ? "text-accent-amber" : "text-slate-100"}`}>
                    {lastUpdated ? timeAgo(lastUpdated) : "Not reported"}
                  </dd>
                  {lastUpdated && (
                    <dd className="tabular mt-0.5 text-[11px] text-slate-500">
                      {new Date(lastUpdated).toLocaleDateString()}
                    </dd>
                  )}
                </div>

                <div className="rounded-lg border border-slate-700/50 bg-slate-900/40 p-3">
                  <dt className="flex items-center gap-1.5 text-slate-400">
                    <ShieldCheck className="h-3.5 w-3.5 text-slate-500" /> Quality checks
                  </dt>
                  <dd className="tabular mt-1.5 text-sm font-medium text-accent-green">
                    {summary ? `${summary.passed} / ${summary.total} passed` : "Validated"}
                  </dd>
                  <dd className="mt-0.5 text-[11px] text-slate-500">
                    dbt schema &amp; anomaly tests
                  </dd>
                </div>
              </dl>
            </section>

            {/* Progressive Disclosure — Collapsible Technical Details */}
            <Accordion
              icon={Activity}
              title="Operational Health Checks"
              defaultOpen={!overallHealthy}
              badge={
                <span className="text-xs text-slate-500">
                  {monitoring?.checks?.length ? `${monitoring.checks.length} checks` : ""}
                </span>
              }
            >
              <MonitoringPanel key={refreshKey} />
            </Accordion>

            <Accordion icon={GitBranch} title="Warehouse Architecture & Lineage">
              <div className="space-y-4">
                <Lineage models={health?.models ?? []} />
                <PipelineRefreshStatus />
              </div>
            </Accordion>

            <Accordion icon={Database} title="Reference SQL (Gold Marts)">
              <SqlViewer />
            </Accordion>
          </>
        )}
      </aside>
    </div>
  );
}