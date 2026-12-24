import { AlertOctagon, BarChart3, TrendingUp, Waves } from "lucide-react";
import { fmtNum, fmtPct, median } from "../utils/format.js";
import { InfoTip } from "./ui.jsx";

function Card({ icon: Icon, label, value, hint, tooltip, accent, loading }) {
  return (
    <div className="glass rounded-xl p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-xs text-slate-400">
          <span>{label}</span>
          <InfoTip text={tooltip} />
        </span>
        <Icon className={`h-4 w-4 shrink-0 ${accent}`} aria-hidden="true" />
      </div>
      <div className={`tabular mt-2 text-2xl font-semibold ${loading ? "animate-pulse text-slate-600" : "text-slate-50"}`}>
        {loading ? "···" : value}
      </div>
      <p className="mt-1 truncate text-xs text-slate-500">{hint}</p>
    </div>
  );
}

export default function MetricCards({ clustering, anomalies, cagrData, selected = [] }) {
  const countries = clustering.data?.countries ?? [];
  const activeSet = new Set(selected);

  const latestByCountry = new Map();
  for (const row of cagrData?.data ?? []) {
    if (activeSet.size && !activeSet.has(row.code)) continue;
    if (
      row.cagr !== null &&
      Number.isFinite(row.cagr) &&
      (!latestByCountry.has(row.code) || row.year > latestByCountry.get(row.code).year)
    ) {
      latestByCountry.set(row.code, row);
    }
  }

  const count = latestByCountry.size;
  const cagr = median([...latestByCountry.values()].map((row) => row.cagr));
  const vol = median(countries.map((c) => c.volatility));
  const growth = median(countries.map((c) => c.growth));
  const top = anomalies.data?.items?.[0];
  const modeledCount = countries.length || 214;

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <Card
        icon={TrendingUp}
        label="Selected 5-year CAGR"
        value={fmtPct(cagr)}
        hint={
          cagrData?.error
            ? "CAGR data unavailable"
            : `Median across ${count} selected ${count === 1 ? "country" : "countries"}`
        }
        tooltip="The smoothed yearly GDP growth rate over the last 5 years for the countries you picked. Taking the median avoids one outlier skewing the group."
        accent="text-accent-green"
        loading={cagrData?.loading && !cagrData?.data}
      />
      <Card
        icon={Waves}
        label="Global volatility (median σ)"
        value={fmtNum(vol)}
        hint={`10Y YoY std. dev. across ${modeledCount} countries`}
        tooltip={`How sharply GDP growth bounces up and down from year to year. Lower means steadier growth. Only the ${modeledCount} of 214 economies with complete 10-year data are included.`}
        accent="text-accent-amber"
        loading={clustering.loading && !clustering.data}
      />
      <Card
        icon={BarChart3}
        label="Global 10-year avg. growth"
        value={fmtPct(growth)}
        hint={`Cross-country median (${modeledCount} economies)`}
        tooltip={`The typical yearly GDP growth rate over the past decade. Uses the ${modeledCount} of 214 economies with complete data so missing records don't distort the baseline.`}
        accent="text-accent-cyan"
        loading={clustering.loading && !clustering.data}
      />
      <Card
        icon={AlertOctagon}
        label="Global macro shocks"
        value={anomalies.error ? "—" : anomalies.data ? String(anomalies.data.count ?? 0) : "—"}
        hint={
          anomalies.error
            ? "Anomaly endpoint unavailable"
            : top
              ? `Largest: ${top.code}${top.year ? ` ${top.year}` : ""}, z = ${fmtNum(top.z)}`
              : "No Z-score outliers detected"
        }
        tooltip="Count of extreme boom or crash years where a country's GDP growth jumped more than 2.5 standard deviations (|Z| > 2.5) from its own 10-year trend."
        accent="text-accent-red"
        loading={anomalies.loading && !anomalies.data}
      />
    </div>
  );
}