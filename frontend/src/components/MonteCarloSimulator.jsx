import { useEffect, useMemo, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Dices, RotateCcw } from "lucide-react";
import { runMonteCarlo } from "../services/api.js";
import { useApi } from "../hooks/useApi.js";
import { fmtUSD } from "../utils/format.js";
import { EmptyState, ErrorState, InfoTip, Panel, Spinner } from "./ui.jsx";

const DEFAULTS = { horizon: 10, tariff: 0, rate: 0 };

function Slider({ id, label, tooltip, value, min, max, step, unit, onChange }) {
  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="flex items-center gap-1.5 text-xs text-slate-300">
          <span>{label}</span>
          {tooltip && <InfoTip text={tooltip} />}
        </label>
        <span className="tabular text-xs text-accent-cyan">
          {value > 0 && unit === "%" ? "+" : ""}
          {value}
          {unit === "%" ? "%" : ` ${unit}`}
        </span>
      </div>
      <input
        id={id}
        type="range"
        className="slider"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      <div className="tabular mt-1 flex justify-between text-[11px] text-slate-500">
        <span>{min}</span>
        <span>{max}</span>
      </div>
    </div>
  );
}

function FanTooltip({ active, payload, showBaseline }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  const rows = [
    ["95th pct (upside)", d.p95, "#10B981"],
    ["80th pct (strong)", d.p80, "#67E8F9"],
    ["Median (base case)", d.p50, "#F59E0B"],
    ["10th pct (downside)", d.p10, "#94A3B8"],
  ];
  if (showBaseline && Number.isFinite(d.baseline)) {
    rows.push(["Baseline (0% shock)", d.baseline, "#E2E8F0"]);
  }
  return (
    <div className="glass-strong rounded-lg px-3 py-2 text-xs">
      <div className="tabular mb-1 text-slate-300">{d.year}</div>
      {rows.map(([label, v, color]) => (
        <div key={label} className="flex justify-between gap-5">
          <span className="flex items-center gap-1.5 text-slate-300">
            <span className="h-2 w-2 rounded-full" style={{ background: color }} />
            {label}
          </span>
          <span className="tabular text-slate-100">{fmtUSD(v)}</span>
        </div>
      ))}
    </div>
  );
}

export default function MonteCarloSimulator({ countries, defaultCode }) {
  const [code, setCode] = useState(defaultCode || "");
  const [horizon, setHorizon] = useState(DEFAULTS.horizon);
  const [tariff, setTariff] = useState(DEFAULTS.tariff);
  const [rate, setRate] = useState(DEFAULTS.rate);
  const [committed, setCommitted] = useState({ horizon, tariff, rate });
  const [runId, setRunId] = useState(0);

  useEffect(() => {
    if (!code && (defaultCode || countries[0])) setCode(defaultCode || countries[0].code);
  }, [code, defaultCode, countries]);

  // Debounce slider drags so only a settled value hits the API.
  useEffect(() => {
    const id = setTimeout(() => setCommitted({ horizon, tariff, rate }), 450);
    return () => clearTimeout(id);
  }, [horizon, tariff, rate]);

  const sim = useApi(
    (signal) =>
      runMonteCarlo(
        {
          countryCode: code,
          horizonYears: committed.horizon,
          tariffShockPct: committed.tariff,
          interestRateAdjPct: committed.rate,
        },
        { signal },
      ),
    [code, committed.horizon, committed.tariff, committed.rate, runId],
    { enabled: Boolean(code) },
  );

  const chartData = useMemo(
    () => (sim.data?.rows ?? []).map((r) => ({ ...r, outer: [r.p10, r.p95], inner: [r.p50, r.p80] })),
    [sim.data],
  );
  const last = sim.data?.rows?.[sim.data.rows.length - 1];
  const isShocked = committed.tariff !== 0 || committed.rate !== 0;
  const hasBaseline = chartData.some((r) => Number.isFinite(r.baseline));
  const showBaseline = isShocked && hasBaseline;

  const terminalImpactPct = Number.isFinite(
    sim.data?.summary?.scenario_impact_on_median_terminal_gdp_pct,
  )
    ? sim.data.summary.scenario_impact_on_median_terminal_gdp_pct
    : showBaseline && Number.isFinite(last?.baseline) && last.baseline > 0
      ? ((last.p50 - last.baseline) / last.baseline) * 100
      : null;

  const terminalImpactUsd =
    showBaseline && Number.isFinite(last?.baseline)
      ? last.p50 - last.baseline
      : null;

  const dirty = committed.horizon !== horizon || committed.tariff !== tariff || committed.rate !== rate;

  const reset = () => {
    setHorizon(DEFAULTS.horizon);
    setTariff(DEFAULTS.tariff);
    setRate(DEFAULTS.rate);
  };

  return (
    <Panel
      title="Monte Carlo what-if simulator"
      subtitle="Stochastic GDP paths under a tariff shock and an interest-rate change. Bands show the spread of simulated outcomes."
      tooltip="Runs thousands of randomized GDP growth paths based on a country's historical trend and volatility. Wider bands mean more uncertainty about where the economy lands."
      icon={Dices}
      actions={
        <button type="button" className="btn" onClick={reset}>
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" /> Reset
        </button>
      }
    >
      <div className="grid gap-6 lg:grid-cols-[17rem_1fr]">
        <div className="space-y-5">
          <div>
            <label htmlFor="mc-country" className="mb-1.5 block text-xs text-slate-300">Country</label>
            <select
              id="mc-country"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900/80 px-2.5 py-2 text-xs text-slate-100"
            >
              {countries.map((c) => (
                <option key={c.code} value={c.code}>{c.name} ({c.code})</option>
              ))}
            </select>
          </div>
          <Slider
            id="mc-horizon"
            label="Forecast horizon"
            tooltip="How many years into the future to simulate GDP."
            value={horizon}
            min={1}
            max={30}
            step={1}
            unit="yrs"
            onChange={setHorizon}
          />
          <Slider
            id="mc-tariff"
            label="Tariff shock impact"
            tooltip="Persistent shift in yearly GDP growth (percentage points). Negative values simulate a drag on trade and output. Backend range: -10% to +10%."
            value={tariff}
            min={-10}
            max={10}
            step={0.5}
            unit="%"
            onChange={setTariff}
          />
          <Slider
            id="mc-rate"
            label="Interest rate adjustment"
            tooltip="Central bank policy-rate shock (percentage points). Rate hikes temporarily slow growth and fade gradually over time."
            value={rate}
            min={-5}
            max={5}
            step={0.25}
            unit="%"
            onChange={setRate}
          />
          <button
            type="button"
            className="btn w-full justify-center"
            onClick={() => setRunId((n) => n + 1)}
            disabled={!code || sim.loading}
          >
            <Dices className="h-3.5 w-3.5 text-accent-cyan" aria-hidden="true" />
            {sim.loading ? "Simulating…" : dirty ? "Updating…" : "Re-run simulation"}
          </button>
        </div>

        <div className="min-w-0">
          {!code ? (
            <EmptyState title="Choose a country to simulate" />
          ) : sim.error ? (
            <ErrorState error={sim.error} onRetry={sim.reload} title="Simulation failed" />
          ) : sim.loading && !sim.data ? (
            <Spinner label="Running simulations" />
          ) : (
            <div className={sim.loading ? "opacity-60 transition-opacity" : "transition-opacity"}>
              <ResponsiveContainer width="100%" height={330}>
                <ComposedChart data={chartData} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(148,163,184,0.1)" vertical={false} />
                  <XAxis
                    dataKey="year"
                    tick={{ fill: "#94a3b8", fontSize: 11 }}
                    stroke="rgba(148,163,184,0.25)"
                    minTickGap={24}
                  />
                  <YAxis
                    domain={[
                      (dataMin) => Math.floor(dataMin * 0.95),
                      (dataMax) => Math.ceil(dataMax * 1.05),
                    ]}
                    tick={{ fill: "#94a3b8", fontSize: 11 }}
                    stroke="rgba(148,163,184,0.25)"
                    tickFormatter={fmtUSD}
                    width={64}
                  />
                  <Tooltip
                    content={<FanTooltip showBaseline={showBaseline} />}
                    cursor={{ stroke: "#F59E0B", strokeOpacity: 0.4 }}
                  />
                  <Area type="monotone" dataKey="outer" name="10th–95th" stroke="none" fill="#06B6D4" fillOpacity={0.14} isAnimationActive={false} />
                  <Area type="monotone" dataKey="inner" name="50th–80th" stroke="none" fill="#06B6D4" fillOpacity={0.32} isAnimationActive={false} />
                  <Line type="monotone" dataKey="p95" name="95th" stroke="#10B981" strokeWidth={1} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
                  <Line type="monotone" dataKey="p50" name="Median" stroke="#F59E0B" strokeWidth={2.5} dot={false} isAnimationActive={false} />
                  <Line type="monotone" dataKey="p10" name="10th" stroke="#94A3B8" strokeWidth={1} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
                  {showBaseline && (
                    <Line
                      type="monotone"
                      dataKey="baseline"
                      name="Baseline (0% shock)"
                      stroke="#E2E8F0"
                      strokeWidth={1.5}
                      strokeDasharray="6 4"
                      dot={false}
                      isAnimationActive={false}
                    />
                  )}
                </ComposedChart>
              </ResponsiveContainer>

              <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-400">
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-4 rounded-sm bg-accent-cyan/20" /> 10th–95th percentile
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-4 rounded-sm bg-accent-cyan/50" /> 50th–80th percentile
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-4 bg-accent-amber" /> Median path
                </span>
                {showBaseline && (
                  <span className="flex items-center gap-1.5 text-slate-200">
                    <span className="h-0.5 w-4 border-t border-dashed border-slate-200" />
                    Baseline (0% shock)
                  </span>
                )}
              </div>

              {last && (
                <div className="mt-4 rounded-lg border border-cyan-500/20 bg-cyan-500/5 px-3.5 py-2.5 text-xs leading-relaxed text-slate-300">
                  <span className="font-semibold text-accent-cyan">In plain English: </span>
                  {!isShocked ? (
                    <>
                      With no extra shocks, the US-style middle forecast (orange line) reaches{" "}
                      <strong className="text-slate-100">{fmtUSD(last.p50)}</strong> by {last.year}.
                      Depending on random ups and downs, it realistically lands between{" "}
                      <strong className="text-slate-100">{fmtUSD(last.p10)}</strong> (downside) and{" "}
                      <strong className="text-slate-100">{fmtUSD(last.p95)}</strong> (upside).
                      Move the sliders on the left to test a trade or interest-rate shock.
                    </>
                  ) : (
                    <>
                      Under this scenario, the typical outcome in {last.year} drops to{" "}
                      <strong className="text-slate-100">{fmtUSD(last.p50)}</strong> (orange line),
                      compared to{" "}
                      <strong className="text-slate-100">
                        {Number.isFinite(last.baseline) ? fmtUSD(last.baseline) : "the baseline"}
                      </strong>{" "}
                      with no shock (white dashed line). The shaded band shows the realistic range from{" "}
                      <strong className="text-slate-100">{fmtUSD(last.p10)}</strong> (worst-case 10%) to{" "}
                      <strong className="text-slate-100">{fmtUSD(last.p95)}</strong> (best-case 5%).
                    </>
                  )}
                </div>
              )}

              {last && (
                <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    ["Median " + last.year, last.p50, "text-accent-amber", "Half of simulations end above this GDP and half below."],
                    ["80th pct", last.p80, "text-cyan-300", "Strong outcome: better than 80% of simulated runs."],
                    ["95th pct", last.p95, "text-accent-green", "Optimistic upside: only 5% of runs beat this level."],
                    ["10th pct", last.p10, "text-slate-300", "Downside tail risk: 10% of runs end at or below this."],
                  ].map(([k, v, c, tip]) => (
                    <div key={k} className="rounded-lg border border-slate-700/50 bg-slate-900/40 px-3 py-2">
                      <dt className="flex items-center gap-1 text-[11px] text-slate-500">
                        <span>{k}</span>
                        <InfoTip text={tip} />
                      </dt>
                      <dd className={`tabular text-sm font-medium ${c}`}>{fmtUSD(v)}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>
          )}
        </div>
      </div>
    </Panel>
  );
}