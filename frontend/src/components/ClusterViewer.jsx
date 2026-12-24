import { useMemo } from "react";
import { Network } from "lucide-react";
import { CLUSTER_COLORS } from "../utils/constants.js";
import { fmtNum, fmtPct, median } from "../utils/format.js";
import { EmptyState, ErrorState, InfoTip, Panel, Spinner } from "./ui.jsx";

/** Fallback label from cluster averages vs. the global medians when the API sends none. */
function describe(cluster, globalGrowth, globalVol) {
  const avg = (key) => {
    const v = cluster.countries.map((c) => c[key]).filter((x) => Number.isFinite(x));
    return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
  };
  const g = avg("growth");
  const v = avg("volatility");
  if (g === null || v === null || globalGrowth === null || globalVol === null) return `Cluster ${cluster.id}`;
  return `${g >= globalGrowth ? "High" : "Low"} growth / ${v >= globalVol ? "high" : "low"} volatility`;
}

function silhouetteLabel(score) {
  if (!Number.isFinite(score)) return null;
  if (score >= 0.5) return "Strong";
  if (score >= 0.35) return "Moderate";
  return "Weak";
}

export default function ClusterViewer({ clustering, onPickCountry }) {
  const silhouette = clustering.data?.metrics?.silhouette;
  const sepText = silhouetteLabel(silhouette);

  const cards = useMemo(() => {
    const clusters = clustering.data?.clusters ?? [];
    const all = clustering.data?.countries ?? [];
    const gMed = median(all.map((c) => c.growth));
    const vMed = median(all.map((c) => c.volatility));
    return clusters.map((cl, i) => {
      const mean = (k) => {
        const v = cl.countries.map((c) => c[k]).filter((x) => Number.isFinite(x));
        return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
      };
      return {
        ...cl,
        color: CLUSTER_COLORS[i % CLUSTER_COLORS.length],
        title: cl.label || describe(cl, gMed, vMed),
        growth: cl.centroid?.growth ?? mean("growth"),
        volatility: cl.centroid?.volatility ?? mean("volatility"),
        inflation: cl.centroid?.inflation ?? mean("inflation"),
      };
    });
  }, [clustering.data]);

  return (
    <Panel
      title="K-Means macro clusters"
      subtitle="Countries grouped by growth, volatility and inflation. Select a country to add it to the explorer."
      tooltip="Uses K-Means clustering on standardized 10-year average growth, growth volatility, and average inflation to group economies with similar behavior. Only countries with complete data are included."
      icon={Network}
      actions={
        sepText && (
          <div className="flex items-center gap-1.5 rounded-lg border border-slate-700/60 bg-slate-900/60 px-2.5 py-1 text-xs text-slate-300">
            <span>Cluster separation:</span>
            <span className="tabular font-medium text-accent-cyan">{silhouette.toFixed(2)}</span>
            <span className="text-slate-400">({sepText})</span>
            <InfoTip text="Silhouette score measures how cleanly separated the groups are (from -1 to 1). Higher values mean countries sit closer to their own group than to neighboring groups." />
          </div>
        )
      }
    >
      {clustering.error ? (
        <ErrorState error={clustering.error} onRetry={clustering.reload} />
      ) : clustering.loading && !clustering.data ? (
        <Spinner label="Loading clusters" />
      ) : !cards.length ? (
        <EmptyState title="No clusters available" hint="Run the clustering job on the backend, then reload." />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {cards.map((cl) => (
            <article key={cl.id} className="rounded-xl border bg-slate-900/40 p-4" style={{ borderColor: `${cl.color}55` }}>
              <header className="mb-3 flex items-start justify-between gap-3">
                <h3 className="text-sm font-medium text-slate-100">{cl.title}</h3>
                <span className="tabular rounded-md px-2 py-0.5 text-xs" style={{ background: `${cl.color}22`, color: cl.color }}>
                  {cl.countries.length}
                </span>
              </header>
              <dl className="mb-3 flex flex-wrap gap-5 text-xs">
                <div>
                  <dt className="text-slate-500">Avg growth</dt>
                  <dd className="tabular text-slate-200">{fmtPct(cl.growth)}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Volatility σ</dt>
                  <dd className="tabular text-slate-200">{fmtNum(cl.volatility)}</dd>
                </div>
                {Number.isFinite(cl.inflation) && (
                  <div>
                    <dt className="text-slate-500">Avg inflation</dt>
                    <dd className="tabular text-slate-200">{fmtPct(cl.inflation)}</dd>
                  </div>
                )}
              </dl>
              <ul className="scroll-thin flex max-h-28 flex-wrap gap-1.5 overflow-y-auto">
                {cl.countries.map((c) => (
                  <li key={c.code}>
                    <button
                      type="button"
                      title={`${c.name} — add to explorer`}
                      onClick={() => onPickCountry(c.code)}
                      className="tabular rounded-md border border-slate-700/70 bg-slate-800/60 px-2 py-0.5 text-xs text-slate-300 hover:border-accent-cyan/60 hover:text-white"
                    >
                      {c.code}
                    </button>
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      )}
    </Panel>
  );
}