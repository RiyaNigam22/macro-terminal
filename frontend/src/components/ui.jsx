import { AlertTriangle, Inbox, Info, Loader2, RefreshCw } from "lucide-react";

export function InfoTip({ text }) {
  if (!text) return null;
  return (
    <span className="group relative inline-flex items-center align-middle">
      <button
        type="button"
        aria-label={text}
        className="inline-flex h-4 w-4 items-center justify-center rounded-full text-slate-500 transition-colors hover:text-accent-cyan focus:text-accent-cyan focus:outline-none"
      >
        <Info className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      <span
        role="tooltip"
        className="pointer-events-none absolute left-1/2 top-full z-50 mt-2 w-60 -translate-x-1/2 rounded-lg border border-slate-700/80 bg-slate-950/95 px-3 py-2 text-[11px] font-normal leading-relaxed text-slate-200 opacity-0 shadow-xl backdrop-blur-md transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100"
      >
        {text}
      </span>
    </span>
  );
}

export function Panel({ title, subtitle, tooltip, icon: Icon, actions, children, className = "" }) {
  return (
    <section className={`glass rounded-xl p-4 sm:p-5 ${className}`}>
      {(title || actions) && (
        <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-2.5">
            {Icon && <Icon className="mt-0.5 h-4 w-4 shrink-0 text-accent-cyan" aria-hidden="true" />}
            <div>
              <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
                <span>{title}</span>
                {tooltip && <InfoTip text={tooltip} />}
              </h2>
              {subtitle && <p className="mt-0.5 max-w-prose text-xs text-slate-400">{subtitle}</p>}
            </div>
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Spinner({ label = "Loading" }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-10 text-xs text-slate-400">
      <Loader2 className="h-4 w-4 animate-spin text-accent-cyan" aria-hidden="true" />
      {label}…
    </div>
  );
}

export function ErrorState({ error, onRetry, title = "Could not load data" }) {
  return (
    <div role="alert" className="flex flex-col items-start gap-2 rounded-lg border border-accent-red/30 bg-accent-red/5 p-4">
      <div className="flex items-center gap-2 text-sm font-medium text-accent-red">
        <AlertTriangle className="h-4 w-4" aria-hidden="true" />
        {title}
      </div>
      <p className="text-xs leading-relaxed text-slate-300">{error?.message || "An unexpected error occurred."}</p>
      {onRetry && (
        <button type="button" className="btn" onClick={onRetry}>
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, hint }) {
  return (
    <div className="flex flex-col items-center gap-1.5 py-10 text-center">
      <Inbox className="h-5 w-5 text-slate-500" aria-hidden="true" />
      <p className="text-sm text-slate-300">{title}</p>
      {hint && <p className="max-w-sm text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function ChartTooltip({ active, payload, label, valueFormatter, labelPrefix = "" }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="glass-strong rounded-lg px-3 py-2 text-xs">
      <div className="tabular mb-1 text-slate-300">
        {labelPrefix}
        {label}
      </div>
      {payload.map((p) => (
        <div key={p.dataKey ?? p.name} className="flex items-center justify-between gap-4">
          <span className="flex items-center gap-1.5 text-slate-300">
            <span className="h-2 w-2 rounded-full" style={{ background: p.color || p.stroke }} />
            {p.name}
          </span>
          <span className="tabular text-slate-100">{valueFormatter ? valueFormatter(p.value) : p.value}</span>
        </div>
      ))}
    </div>
  );
}