import { useMemo } from "react";
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { Crosshair } from "lucide-react";
import { CLUSTER_COLORS } from "../utils/constants.js";
import { fmtNum, fmtPct, fmtUSD } from "../utils/format.js";
import { EmptyState, ErrorState, Panel, Spinner } from "./ui.jsx";

function PointTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="glass-strong rounded-lg px-3 py-2 text-xs">
      <div className="mb-1 font-medium text-slate-100">
        {d.name} <span className="tabular text-slate-500">{d.code}</span>
      </div>
      {d.clusterLabel && (
        <div className="mb-1 text-[11px] text-slate-400">{d.clusterLabel}</div>
      )}
      <div className="tabular text-slate-300">Avg growth: {fmtPct(d.growth)}</div>
      <div className="tabular text-slate-300">Volatility σ: {fmtNum(d.volatility)}</div>
      {Number.isFinite(d.inflation) && (
        <div className="tabular text-slate-300">Avg inflation: {fmtPct(d.inflation)}</div>
      )}
      {Number.isFinite(d.gdp) && <div className="tabular text-slate-300">GDP: {fmtUSD(d.gdp)}</div>}
    </div>
  );
}

export default function RiskReturnScatter({ clustering, selected = [] }) {
  const { groups, highlighted, hasGdp, labels } = useMemo(() => {
    const selectedSet = new Set(selected);
    const labelMap = new Map(
      (clustering.data?.clusters ?? []).map((cl) => [cl.id, cl.label || `Cluster ${cl.id}`]),
    );
    const countries = (clustering.data?.countries ?? []).filter(
      (c) => c.growth !== null && c.volatility !== null,
    );
    const anyGdp = countries.some((c) => Number.isFinite(c.gdp) && c.gdp > 0);
    const byCluster = new Map();
    const picked = [];

    for (const c of countries) {
      const bubbleSize = Number.isFinite(c.gdp) && c.gdp > 0 ? Math.max(1, Math.log10(c.gdp) - 7) : 2;
      const point = {
        ...c,
        bubbleSize,
        clusterLabel: c.clusterLabel || labelMap.get(c.clusterId) || `Cluster ${c.clusterId}`,
      };
      if (!byCluster.has(c.clusterId)) byCluster.set(c.clusterId, []);
      byCluster.get(c.clusterId).push(point);
      if (selectedSet.has(c.code)) picked.push(point);
    }

    return { groups: [...byCluster.entries()], highlighted: picked, hasGdp: anyGdp, labels: labelMap };
  }, [clustering.data, selected]);

  return (
    <Panel
      title="Risk–return frontier"
      subtitle={
        hasGdp
          ? "10-year average growth against volatility (σ). Color marks the K-Means cluster; bubble size scales with log nominal GDP."
          : "10-year average growth against volatility (σ). Color marks the K-Means cluster."
      }
      tooltip="Right = faster average growth. Lower = steadier economy. Countries highlighted with a white ring are the ones you selected on Macro Overview."
      icon={Crosshair}
    >
      {clustering.error ? (
        <ErrorState error={clustering.error} onRetry={clustering.reload} />
      ) : clustering.loading && !clustering.data ? (
        <Spinner label="Loading risk–return data" />
      ) : !groups.length ? (
        <EmptyState title="No growth and volatility data" hint="The clustering endpoint returned no countries with both metrics." />
      ) : (
        <>
          <ResponsiveContainer width="100%" height={360}>
            <ScatterChart margin={{ top: 10, right: 16, left: 4, bottom: 18 }}>
              <CartesianGrid stroke="rgba(148,163,184,0.1)" />
              <XAxis
                type="number"
                dataKey="growth"
                name="Avg growth"
                tick={{ fill: "#94a3b8", fontSize: 11 }}
                stroke="rgba(148,163,184,0.25)"
                tickFormatter={(v) => `${v}%`}
                label={{ value: "10Y average growth (%)", position: "insideBottom", offset: -10, fill: "#64748b", fontSize: 11 }}
              />
              <YAxis
                type="number"
                dataKey="volatility"
                name="Volatility"
                tick={{ fill: "#94a3b8", fontSize: 11 }}
                stroke="rgba(148,163,184,0.25)"
                width={48}
                label={{ value: "Volatility σ", angle: -90, position: "insideLeft", fill: "#64748b", fontSize: 11 }}
              />
              <ZAxis type="number" dataKey="bubbleSize" range={hasGdp ? [45, 420] : [90, 90]} />
              <Tooltip content={<PointTooltip />} cursor={{ strokeDasharray: "3 3", stroke: "#06B6D4", strokeOpacity: 0.5 }} />
              {groups.map(([id, data], i) => (
                <Scatter
                  key={id}
                  name={labels.get(id) || `Cluster ${id}`}
                  data={data}
                  fill={CLUSTER_COLORS[i % CLUSTER_COLORS.length]}
                  fillOpacity={0.5}
                  stroke={CLUSTER_COLORS[i % CLUSTER_COLORS.length]}
                  isAnimationActive={false}
                />
              ))}
              {highlighted.length > 0 && (
                <Scatter
                  name="Selected countries"
                  data={highlighted}
                  fill="none"
                  stroke="#F8FAFC"
                  strokeWidth={2}
                  isAnimationActive={false}
                />
              )}
            </ScatterChart>
          </ResponsiveContainer>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
            {groups.map(([id], i) => (
              <span key={id} className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: CLUSTER_COLORS[i % CLUSTER_COLORS.length] }} />
                {labels.get(id) || `Cluster ${id}`}
              </span>
            ))}
            {highlighted.length > 0 && (
              <span className="flex items-center gap-1.5 text-slate-200">
                <span className="h-2.5 w-2.5 rounded-full border-2 border-slate-100" />
                Selected ({highlighted.map((c) => c.code).join(", ")})
              </span>
            )}
          </div>
        </>
      )}
    </Panel>
  );
}