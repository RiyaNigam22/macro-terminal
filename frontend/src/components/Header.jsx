import { Activity, Database, Globe2, Layers, ShieldAlert, TrendingUp } from "lucide-react";
import { METRICS } from "../utils/constants.js";
import { fmtPct } from "../utils/format.js";

const STATUS = {
  healthy: { label: "Systems nominal", dot: "bg-accent-green", text: "text-accent-green" },
  degraded: { label: "Degraded", dot: "bg-accent-amber", text: "text-accent-amber" },
  down: { label: "Backend down", dot: "bg-accent-red", text: "text-accent-red" },
  unknown: { label: "Status unknown", dot: "bg-slate-500", text: "text-slate-400" },
  offline: { label: "API unreachable", dot: "bg-accent-red", text: "text-accent-red" },
};

export const WORKSPACE_TABS = [
  { id: "overview", label: "Macro Overview", icon: TrendingUp },
  { id: "regimes", label: "Risk & Regimes", icon: Layers },
  { id: "stress", label: "Stress Test & Shocks", icon: ShieldAlert },
];

function Ticker({ items }) {
  if (!items.length) return null;
  const row = items.map((it) => (
    <span key={it.code} className="tabular flex items-center gap-2 whitespace-nowrap px-5 text-xs">
      <span className="text-slate-300">{it.code}</span>
      <span className={it.growth >= 0 ? "text-accent-green" : "text-accent-red"}>{fmtPct(it.growth, 2)}</span>
    </span>
  ));
  return (
    <div className="ticker overflow-hidden border-t border-slate-700/40 bg-black/20" aria-label="10-year average GDP growth by country">
      <div className="ticker-track py-1.5">
        <div className="flex">{row}</div>
        <div className="flex" aria-hidden="true">{row}</div>
      </div>
    </div>
  );
}

export default function Header({
  health,
  healthError,
  countriesLoaded,
  activeTab,
  onTabChange,
  metric,
  onMetricChange,
  onOpenPipeline,
  tickerItems,
}) {
  const statusKey = healthError ? "offline" : health?.status || "unknown";
  const status = STATUS[statusKey] ?? STATUS.unknown;
  const total = health?.countriesLoaded ?? countriesLoaded;

  return (
    <header className="sticky top-0 z-30 border-b border-slate-700/40 bg-terminal/85 backdrop-blur-xl">
      <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="glow-cyan flex h-9 w-9 items-center justify-center rounded-lg bg-accent-cyan/10">
            <Activity className="h-5 w-5 text-accent-cyan" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-base font-semibold leading-tight text-slate-50">Macro Terminal</h1>
            <p className="text-xs text-slate-400">Global growth, regime clustering &amp; tail-risk intelligence</p>
          </div>
        </div>

        <nav aria-label="Workspace views" className="flex rounded-xl border border-slate-700/60 bg-slate-900/70 p-1">
          {WORKSPACE_TABS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                aria-current={active ? "page" : undefined}
                onClick={() => onTabChange(id)}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  active ? "seg-active shadow-sm" : "text-slate-400 hover:text-slate-100"
                }`}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {label}
              </button>
            );
          })}
        </nav>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
          {activeTab === "overview" && (
            <div role="group" aria-label="Chart metric" className="flex rounded-lg border border-slate-700/60 bg-slate-900/60 p-0.5">
              {METRICS.map((m) => (
                <button
                  key={m.key}
                  type="button"
                  aria-pressed={metric === m.key}
                  onClick={() => onMetricChange(m.key)}
                  className={`rounded-md px-2.5 py-1 text-xs transition-colors ${
                    metric === m.key ? "seg-active" : "text-slate-400 hover:text-slate-100"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          )}

          <div className="hidden items-center gap-1.5 text-slate-400 xl:flex">
            <Globe2 className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
            <span className="tabular text-slate-200">{total ?? "—"}</span> economies
          </div>

          <button type="button" className="btn" onClick={onOpenPipeline} title="Inspect pipeline health & lineage">
            <span className={`pulse-dot h-2 w-2 rounded-full ${status.dot}`} />
            <Database className="h-3.5 w-3.5 text-accent-cyan" aria-hidden="true" />
            <span>Data health</span>
          </button>
        </div>
      </div>
      <Ticker items={tickerItems} />
    </header>
  );
}