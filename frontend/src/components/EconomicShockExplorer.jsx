import { useMemo, useState } from "react";
import { AlertTriangle, Search, RefreshCw } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { InfoTip } from "./ui.jsx";

const PAGE_SIZE = 10;

const format = (value, digits = 2) =>
  Number.isFinite(value) ? value.toFixed(digits) : "—";

function classify(row) {
  if (row.direction) return row.direction;
  if (row.z === null || !Number.isFinite(row.z)) return "UNSCORABLE";
  return row.z > 0 ? "POSITIVE_SHOCK" : "NEGATIVE_SHOCK";
}

function ShockWaveTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const neg = payload.find((p) => p.dataKey === "negative")?.value ?? 0;
  const pos = payload.find((p) => p.dataKey === "positive")?.value ?? 0;
  return (
    <div className="glass-strong rounded-lg px-3 py-2 text-xs">
      <div className="tabular mb-1 font-medium text-slate-200">{label}</div>
      <div className="flex items-center justify-between gap-4 text-red-400">
        <span>Negative shocks</span>
        <span className="tabular">{neg}</span>
      </div>
      <div className="flex items-center justify-between gap-4 text-emerald-400">
        <span>Positive shocks</span>
        <span className="tabular">{pos}</span>
      </div>
      <div className="mt-1 border-t border-slate-700/60 pt-1 text-[10px] text-slate-400">
        Click bar to filter table to {label}
      </div>
    </div>
  );
}

export default function EconomicShockExplorer({ anomalies, countries = [] }) {
  const [search, setSearch] = useState("");
  const [direction, setDirection] = useState("ALL");
  const [year, setYear] = useState("ALL");
  const [page, setPage] = useState(1);

  const items = anomalies.data?.items ?? [];

  const countryMeta = useMemo(
    () => new Map(countries.map((country) => [country.code, country])),
    [countries]
  );

  const years = useMemo(
    () =>
      [...new Set(items.map((row) => row.year).filter(Number.isFinite))]
        .sort((a, b) => b - a),
    [items]
  );

  const byYear = useMemo(() => {
    const map = new Map();
    for (const row of items) {
      if (!Number.isFinite(row.year)) continue;
      if (!map.has(row.year)) {
        map.set(row.year, { year: row.year, positive: 0, negative: 0 });
      }
      const bucket = map.get(row.year);
      const status = classify(row);
      if (status === "POSITIVE_SHOCK") bucket.positive += 1;
      else if (status === "NEGATIVE_SHOCK") bucket.negative += 1;
    }
    return [...map.values()].sort((a, b) => a.year - b.year);
  }, [items]);

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();

    return items.filter((row) => {
      const name = row.name || countryMeta.get(row.code)?.name || row.code;
      const matchesSearch =
        !query ||
        row.code.toLowerCase().includes(query) ||
        name.toLowerCase().includes(query);

      const matchesDirection =
        direction === "ALL" || classify(row) === direction;

      const matchesYear =
        year === "ALL" || String(row.year) === year;

      return matchesSearch && matchesDirection && matchesYear;
    });
  }, [items, countryMeta, search, direction, year]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const visible = filtered.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE
  );

  const updateFilters = (setter, value) => {
    setter(value);
    setPage(1);
  };

  return (
    <section className="glass rounded-xl p-5">
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-amber-400" />
            <h2 className="text-lg font-semibold text-slate-100">
              Economic Shock Explorer
            </h2>
            <InfoTip text="Flags rare boom or crash years where a country's GDP growth moved far outside its own 10-year historical average." />
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Explore unusual GDP growth observations using historical Z-scores.
          </p>
        </div>

        <button
          type="button"
          onClick={anomalies.reload}
          className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {byYear.length > 0 && (
        <div className="mb-5 rounded-lg border border-slate-800 bg-slate-900/40 p-3">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
            <span className="flex items-center gap-1.5 font-medium text-slate-300">
              Global shock waves by year
              <InfoTip text="Tall spikes mark synchronized global crises (like 1998, 2009, or 2020) when many countries experienced extreme GDP swings at once." />
            </span>
            {year !== "ALL" && (
              <button
                type="button"
                onClick={() => updateFilters(setYear, "ALL")}
                className="text-accent-cyan hover:underline"
              >
                Clear year filter ({year})
              </button>
            )}
          </div>
          <ResponsiveContainer width="100%" height={140}>
            <BarChart
              data={byYear}
              margin={{ top: 4, right: 8, left: -16, bottom: 0 }}
              onClick={(state) => {
                if (state?.activeLabel != null) {
                  const clicked = String(state.activeLabel);
                  updateFilters(setYear, year === clicked ? "ALL" : clicked);
                }
              }}
            >
              <CartesianGrid stroke="rgba(148,163,184,0.08)" vertical={false} />
              <XAxis
                dataKey="year"
                tick={{ fill: "#94a3b8", fontSize: 10 }}
                stroke="rgba(148,163,184,0.2)"
                minTickGap={20}
              />
              <YAxis
                tick={{ fill: "#94a3b8", fontSize: 10 }}
                stroke="rgba(148,163,184,0.2)"
                allowDecimals={false}
              />
              <Tooltip
                content={<ShockWaveTooltip />}
                cursor={{ fill: "rgba(148,163,184,0.08)" }}
              />
              <Bar
                dataKey="negative"
                stackId="shocks"
                fill="#EF4444"
                fillOpacity={0.8}
                className="cursor-pointer"
                isAnimationActive={false}
              />
              <Bar
                dataKey="positive"
                stackId="shocks"
                fill="#10B981"
                fillOpacity={0.8}
                radius={[2, 2, 0, 0]}
                className="cursor-pointer"
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      <div className="mb-5 grid gap-3 md:grid-cols-3">
        <label className="relative">
          <Search className="absolute left-3 top-3 h-4 w-4 text-slate-500" />
          <input
            value={search}
            onChange={(event) => updateFilters(setSearch, event.target.value)}
            placeholder="Search country..."
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 pl-9 text-sm text-slate-100"
          />
        </label>

        <select
          value={direction}
          onChange={(event) => updateFilters(setDirection, event.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
        >
          <option value="ALL">All shock directions</option>
          <option value="POSITIVE_SHOCK">Positive shocks</option>
          <option value="NEGATIVE_SHOCK">Negative shocks</option>
          <option value="UNSCORABLE">Unscorable</option>
        </select>

        <select
          value={year}
          onChange={(event) => updateFilters(setYear, event.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
        >
          <option value="ALL">All available years</option>
          {years.map((value) => (
            <option key={value} value={String(value)}>
              {value}
            </option>
          ))}
        </select>
      </div>

      <div className="mb-3 flex flex-wrap justify-between gap-2 text-xs text-slate-400">
        <span>
          Showing {filtered.length} matching records from {items.length} loaded
        </span>
        <span>
          API-reported anomalies: {anomalies.data?.count ?? "—"}
        </span>
      </div>

      {anomalies.loading && !anomalies.data ? (
        <p className="py-8 text-center text-slate-400">Loading anomalies...</p>
      ) : anomalies.error ? (
        <p className="py-8 text-center text-red-400">
          {anomalies.error.message || "Unable to load anomalies."}
        </p>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-700 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-3 py-3">Country</th>
                  <th className="px-3 py-3">Year</th>
                  <th className="px-3 py-3 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      GDP growth
                      <InfoTip text="Real year-over-year percentage change in GDP for that year." />
                    </span>
                  </th>
                  <th className="px-3 py-3 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      Z-score
                      <InfoTip text="How many standard deviations this year sits from the country's own 10-year average. Values past +2.5 or -2.5 are extreme outliers." />
                    </span>
                  </th>
                  <th className="px-3 py-3">
                    <span className="inline-flex items-center gap-1">
                      Classification
                      <InfoTip text="Positive shock = unusual surge; Negative shock = unusual crash; Unscorable = not enough history to score." />
                    </span>
                  </th>
                  <th className="px-3 py-3">
                    <span className="inline-flex items-center gap-1">
                      Historical Context
                      <InfoTip text="Links the statistical outlier to a known global/regional crisis (like COVID-19) when one matches that year." />
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {visible.map((row, index) => {
                  const status = classify(row);
                  const positive = status === "POSITIVE_SHOCK";
                  const meta = countryMeta.get(row.code);

                  const rawLabel = row.contextLabel || "Idiosyncratic / unattributed shock";
                  const isMisleadingPositive =
                    status === "POSITIVE_SHOCK" &&
                    /pandemic|financial crisis|recession|shock|crash/i.test(rawLabel);

                  const primaryLabel = isMisleadingPositive
                    ? "Positive country-specific outlier"
                    : rawLabel;

                  const extraEvents = (row.context ?? [])
                    .map((event) => event.name)
                    .filter((name) => name && name.toLowerCase() !== rawLabel.toLowerCase());

                  const subLabel = isMisleadingPositive
                    ? `Same year as: ${rawLabel}`
                    : extraEvents.length > 0
                      ? extraEvents.join(", ")
                      : row.region || meta?.region || null;

                  return (
                    <tr
                      key={`${row.code}-${row.year}-${index}`}
                      className="border-b border-slate-800 text-slate-200"
                    >
                      <td className="px-3 py-3">
                        <div className="font-medium">
                          {row.name || meta?.name || row.code}
                        </div>
                        <div className="text-xs text-slate-500">{row.code}</div>
                      </td>
                      <td className="px-3 py-3">{row.year ?? "—"}</td>
                      <td className="px-3 py-3 text-right">
                        {format(row.value)}%
                      </td>
                      <td className="px-3 py-3 text-right font-mono">
                        {format(row.z)}
                      </td>
                      <td className="px-3 py-3">
                        <span
                          className={`rounded-full px-2 py-1 text-xs ${
                            status === "UNSCORABLE"
                              ? "bg-slate-700 text-slate-300"
                              : positive
                                ? "bg-emerald-500/10 text-emerald-400"
                                : "bg-red-500/10 text-red-400"
                          }`}
                        >
                          {status.replaceAll("_", " ")}
                        </span>
                      </td>
                      <td className="px-3 py-3">
                        <div className="text-slate-200">{primaryLabel}</div>
                        {subLabel && (
                          <div className="mt-0.5 text-xs text-slate-500">
                            {subLabel}
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {!visible.length && (
            <p className="py-8 text-center text-slate-400">
              No records match the selected filters.
            </p>
          )}

          <div className="mt-4 flex items-center justify-between text-sm text-slate-400">
            <span>Page {currentPage} of {totalPages}</span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={currentPage === 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-lg border border-slate-700 px-3 py-1.5 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={currentPage === totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="rounded-lg border border-slate-700 px-3 py-1.5 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </section>
  );
}