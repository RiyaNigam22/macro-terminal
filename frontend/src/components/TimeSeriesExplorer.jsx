import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { LineChart as LineIcon } from "lucide-react";
import { getComparison } from "../services/api.js";
import { useApi } from "../hooks/useApi.js";
import { RANGES } from "../utils/constants.js";
import { fmtPct, fmtUSD, pivotMetric } from "../utils/format.js";
import CountrySelect from "./CountrySelect.jsx";
import { EmptyState, ErrorState, InfoTip, Panel, Spinner } from "./ui.jsx";

const CHARTS = {
  gdp: {
    title: "Absolute GDP (USD)",
    fmt: fmtUSD,
    tip: "Total dollar size of each economy per year. An upward curve means the economy grew in size. When comparing a giant economy (like the US) with a smaller one, switch to Log scale so smaller curves don't look flat.",
  },
  yoy: {
    title: "YoY growth (%)",
    fmt: (v) => fmtPct(v),
    tip: "Year-over-year speed of growth. Above 0% means the economy expanded; below 0% (a dip under zero) means it shrank—often during a recession or crisis. Percentages let you compare small and large countries fairly.",
  },
  cagr: {
    title: "Rolling 5-year CAGR (%)",
    fmt: (v) => fmtPct(v),
    tip: "The smoothed average yearly growth rate over the past 5 years. Unlike YoY growth, this line ignores single-year noise so you can see whether a country's long-term momentum is speeding up or slowing down.",
  },
};

function describeCurveMove(metric, currentRow, prevRow, codes) {
  if (!currentRow || !prevRow) return null;

  const moves = [];
  for (const code of codes) {
    const curr = currentRow[code];
    const prev = prevRow[code];
    if (!Number.isFinite(curr) || !Number.isFinite(prev)) continue;

    if (metric === "yoy") {
      const diff = curr - prev;
      if (curr < 0 && prev >= 0) {
        moves.push(`${code} slipped into contraction (${fmtPct(curr)}).`);
      } else if (prev < 0 && curr > 0) {
        moves.push(`${code} bounced back to growth (${fmtPct(curr)}).`);
      } else if (diff <= -3) {
        moves.push(`${code} slowed sharply (${diff.toFixed(1)} pts vs prior year).`);
      } else if (diff >= 3) {
        moves.push(`${code} accelerated strongly (+${diff.toFixed(1)} pts vs prior year).`);
      }
    } else if (metric === "gdp" && prev > 0) {
      const pctChange = ((curr - prev) / prev) * 100;
      if (pctChange <= -5) {
        moves.push(`${code}'s dollar GDP fell ${Math.abs(pctChange).toFixed(1)}% vs prior year.`);
      } else if (pctChange >= 12) {
        moves.push(`${code}'s dollar GDP jumped +${pctChange.toFixed(1)}% vs prior year.`);
      }
    } else if (metric === "cagr") {
      const diff = curr - prev;
      if (diff <= -1.5) {
        moves.push(`${code}'s 5-year pace cooled noticeably.`);
      } else if (diff >= 1.5) {
        moves.push(`${code}'s 5-year pace picked up.`);
      }
    }
  }

  return moves.length > 0 ? moves.slice(0, 2) : null;
}

function ExplorerTooltip({ active, payload, label, metric, valueFormatter, events, chartData, codes }) {
  if (!active || !payload?.length) return null;

  const year = Number(label);
  const idx = chartData.findIndex((d) => d.year === year);
  const currentRow = idx >= 0 ? chartData[idx] : null;
  const prevRow = idx > 0 ? chartData[idx - 1] : null;

  const matchingEvents = (events ?? [])
    .filter((ev) => {
      if (year < ev.start_year || year > ev.end_year) return false;
      if (ev.scope === "global") return true;
      if (ev.scope === "country" && Array.isArray(ev.countries)) {
        return ev.countries.some((c) => codes.includes(c));
      }
      return false;
    })
    .slice(0, 2);

  const curveNotes = describeCurveMove(metric, currentRow, prevRow, codes);

  return (
    <div className="glass-strong max-w-xs rounded-lg border border-slate-700/70 px-3 py-2.5 text-xs shadow-xl">
      <div className="tabular mb-1.5 font-medium text-slate-200">{label}</div>

      <div className="space-y-0.5">
        {payload.map((p) => (
          <div key={p.dataKey ?? p.name} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-slate-300">
              <span className="h-2 w-2 rounded-full" style={{ background: p.color || p.stroke }} />
              {p.name}
            </span>
            <span className="tabular text-slate-100">
              {valueFormatter ? valueFormatter(p.value) : p.value}
            </span>
          </div>
        ))}
      </div>

      {(matchingEvents.length > 0 || curveNotes) && (
        <div className="mt-2 border-t border-slate-700/60 pt-2">
          <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-accent-cyan">
            Why the curve moved
          </div>
          {matchingEvents.map((ev) => (
            <div key={ev.id} className="mb-1 text-[11px] leading-snug text-slate-300">
              <span className="font-medium text-slate-100">{ev.name}:</span>{" "}
              {ev.description}
            </div>
          ))}
          {curveNotes && (
            <ul className="space-y-0.5 text-[11px] leading-snug text-slate-400">
              {curveNotes.map((note, i) => (
                <li key={i}>• {note}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

function SeriesChart({ metric, data, codes, colorFor, height, showXAxis, logScale, events }) {
  const { title, fmt, tip } = CHARTS[metric];
  const useLog = metric === "gdp" && logScale;

  // Recharts log scale requires strictly positive values (> 0).
  const chartData = useMemo(() => {
    if (!useLog) return data;
    return data.map((row) => {
      const next = { year: row.year };
      for (const code of codes) {
        const val = row[code];
        next[code] = typeof val === "number" && val > 0 ? val : null;
      }
      return next;
    });
  }, [data, codes, useLog]);

  const markerYears = useMemo(() => {
    if (!chartData.length || !events?.length) return [];
    const minY = chartData[0].year;
    const maxY = chartData[chartData.length - 1].year;
    const seen = new Set();
    const out = [];
    for (const ev of events) {
      if (ev.scope !== "global") continue;
      if (ev.start_year < minY || ev.start_year > maxY) continue;
      if (seen.has(ev.start_year)) continue;
      seen.add(ev.start_year);
      out.push({ year: ev.start_year, name: ev.name });
    }
    return out;
  }, [chartData, events]);

  return (
    <figure aria-label={useLog ? `${title} (Log scale)` : title}>
      <figcaption className="mb-1 flex items-center gap-1.5 text-xs text-slate-400">
        <span>
          {title}
          {useLog ? " · Log scale" : ""}
        </span>
        <InfoTip text={tip} />
      </figcaption>
      {chartData.length === 0 ? (
        <p className="py-8 text-center text-xs text-slate-500">
          No {title.toLowerCase()} data for this selection.
        </p>
      ) : (
        <ResponsiveContainer width="100%" height={height}>
          <LineChart data={chartData} syncId="macro-explorer" margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
            <CartesianGrid stroke="rgba(148,163,184,0.1)" vertical={false} />
            {metric === "yoy" && (
              <ReferenceLine y={0} stroke="rgba(148,163,184,0.35)" strokeDasharray="3 3" />
            )}
            {markerYears.map((m) => (
              <ReferenceLine
                key={m.year}
                x={m.year}
                stroke="rgba(245,158,11,0.3)"
                strokeDasharray="3 3"
              />
            ))}
            <XAxis
              dataKey="year"
              tick={{ fill: "#94a3b8", fontSize: 11 }}
              stroke="rgba(148,163,184,0.25)"
              hide={!showXAxis}
              minTickGap={24}
            />
            <YAxis
              scale={useLog ? "log" : "auto"}
              domain={useLog ? ["auto", "auto"] : ["auto", "auto"]}
              allowDataOverflow={false}
              tick={{ fill: "#94a3b8", fontSize: 11 }}
              stroke="rgba(148,163,184,0.25)"
              tickFormatter={(v) => fmt(v).replace("+", "")}
              width={64}
            />
            <Tooltip
              content={
                <ExplorerTooltip
                  metric={metric}
                  valueFormatter={fmt}
                  events={events}
                  chartData={chartData}
                  codes={codes}
                />
              }
              cursor={{ stroke: "#06B6D4", strokeOpacity: 0.4 }}
            />
            {codes.map((code) => (
              <Line
                key={code}
                type="monotone"
                dataKey={code}
                name={code}
                stroke={colorFor(code)}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4 }}
                connectNulls
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      )}
    </figure>
  );
}

export default function TimeSeriesExplorer({
  countries,
  countriesError,
  countriesLoading,
  onRetryCountries,
  selected,
  onSelectedChange,
  metric,
  colorFor,
}) {
  const [range, setRange] = useState(RANGES[1]);
  const [logGdp, setLogGdp] = useState(false);
  const [events, setEvents] = useState([]);
  const startYear = range.years ? new Date().getFullYear() - range.years : undefined;

  useEffect(() => {
    let cancelled = false;
    const base = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/v1";
    fetch(`${base.replace(/\/$/, "")}/analytics/events`)
      .then((res) => (res.ok ? res.json() : []))
      .then((data) => {
        if (!cancelled && Array.isArray(data)) setEvents(data);
      })
      .catch(() => {
        // Optional context overlay; chart continues to work cleanly without it.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const comparison = useApi(
    (signal) => getComparison(selected, { startYear, signal }),
    [selected.join(","), startYear],
    { enabled: selected.length > 0 },
  );

  const rows = comparison.data ?? [];
  const wide = useMemo(
    () => ({
      gdp: pivotMetric(rows, "gdp", selected),
      yoy: pivotMetric(rows, "yoy", selected),
      cagr: pivotMetric(rows, "cagr", selected),
    }),
    [rows, selected],
  );
  const visible = metric === "all" ? ["gdp", "yoy", "cagr"] : [metric];
  const showScaleToggle = metric === "all" || metric === "gdp";

  return (
    <Panel
      title="Multi-country time-series explorer"
      subtitle="Charts share a synchronized cursor. Hover any year to compare values and see why the curve moved."
      tooltip="Dashed vertical lines mark major global economic events. Hover over any year—especially sharp dips or rebounds—for a plain-English explanation."
      icon={LineIcon}
      actions={
        <div className="flex items-center gap-2">
          {showScaleToggle && (
            <div role="group" aria-label="GDP Y-axis scale" className="flex rounded-lg border border-slate-700/60 bg-slate-900/60 p-0.5">
              <button
                type="button"
                aria-pressed={!logGdp}
                onClick={() => setLogGdp(false)}
                className={`rounded-md px-2.5 py-1 text-xs ${!logGdp ? "seg-active" : "text-slate-400 hover:text-slate-100"}`}
              >
                Linear
              </button>
              <button
                type="button"
                aria-pressed={logGdp}
                onClick={() => setLogGdp(true)}
                className={`rounded-md px-2.5 py-1 text-xs ${logGdp ? "seg-active" : "text-slate-400 hover:text-slate-100"}`}
              >
                Log
              </button>
            </div>
          )}
          <div role="group" aria-label="Time range" className="flex rounded-lg border border-slate-700/60 bg-slate-900/60 p-0.5">
            {RANGES.map((r) => (
              <button
                key={r.label}
                type="button"
                aria-pressed={range.label === r.label}
                onClick={() => setRange(r)}
                className={`rounded-md px-2.5 py-1 text-xs ${range.label === r.label ? "seg-active" : "text-slate-400 hover:text-slate-100"}`}
              >
                {r.label}
              </button>
            ))}
          </div>
        </div>
      }
    >
      <div className="mb-4">
        {countriesError ? (
          <ErrorState error={countriesError} onRetry={onRetryCountries} title="Could not load countries" />
        ) : countriesLoading && !countries.length ? (
          <Spinner label="Loading countries" />
        ) : (
          <CountrySelect countries={countries} selected={selected} onChange={onSelectedChange} colorFor={colorFor} />
        )}
      </div>

      {!selected.length ? (
        <EmptyState title="No countries selected" hint="Pick up to six countries to compare GDP, growth and CAGR." />
      ) : comparison.error ? (
        <ErrorState error={comparison.error} onRetry={comparison.reload} title="Could not load comparison data" />
      ) : comparison.loading && !comparison.data ? (
        <Spinner label="Loading time series" />
      ) : !rows.length ? (
        <EmptyState title="No data returned" hint="The API returned no rows for this country and range selection." />
      ) : (
        <div className={`space-y-4 transition-opacity ${comparison.loading ? "opacity-60" : "opacity-100"}`}>
          {visible.map((m, i) => (
            <SeriesChart
              key={m}
              metric={m}
              data={wide[m]}
              codes={selected}
              colorFor={colorFor}
              height={metric === "all" ? 190 : 380}
              showXAxis={i === visible.length - 1}
              logScale={logGdp}
              events={events}
            />
          ))}
        </div>
      )}
    </Panel>
  );
}