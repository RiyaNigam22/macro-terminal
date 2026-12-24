import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  getAnomalies,
  getClustering,
  getCountries,
  getHealth,
  getComparison,
} from "./services/api.js";
import { useApi } from "./hooks/useApi.js";
import { HEALTH_POLL_MS, MAX_COMPARE, SERIES_COLORS } from "./utils/constants.js";
import Header from "./components/Header.jsx";
import MetricCards from "./components/MetricCards.jsx";
import TimeSeriesExplorer from "./components/TimeSeriesExplorer.jsx";
import MonteCarloSimulator from "./components/MonteCarloSimulator.jsx";
import RiskReturnScatter from "./components/RiskReturnScatter.jsx";
import ClusterViewer from "./components/ClusterViewer.jsx";
import EconomicShockExplorer from "./components/EconomicShockExplorer.jsx";
import PipelineDrawer from "./components/PipelineDrawer.jsx";
import WorldGrowthMap from "./components/WorldGrowthMap.jsx";
const PREFERRED_DEFAULTS = ["USA", "CHN", "IND"];

export default function App() {
  const [activeTab, setActiveTab] = useState("overview");
  const [metric, setMetric] = useState("all");
  const [selected, setSelected] = useState([]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const seeded = useRef(false);

  const countries = useApi((signal) => getCountries({ signal }), []);
  const health = useApi((signal) => getHealth({ signal }), [], { intervalMs: HEALTH_POLL_MS });
  const clustering = useApi((signal) => getClustering({ signal }), []);
  const anomalies = useApi((signal) => getAnomalies({ signal }), []);

  const activeCodes = selected.length ? selected : PREFERRED_DEFAULTS;
  const selectionKey = activeCodes.join(",");

  const cagrData = useApi(
    (signal) =>
      getComparison(activeCodes, {
        startYear: 2015,
        signal,
      }),
    [selectionKey],
  );

  const countryList = countries.data ?? [];

  useEffect(() => {
    if (seeded.current || !countryList.length) return;
    seeded.current = true;
    const available = new Set(countryList.map((c) => c.code));
    const preferred = PREFERRED_DEFAULTS.filter((c) => available.has(c));
    setSelected(preferred.length ? preferred : countryList.slice(0, 3).map((c) => c.code));
  }, [countryList]);

  const colorFor = useCallback(
    (code) => SERIES_COLORS[Math.max(0, selected.indexOf(code)) % SERIES_COLORS.length],
    [selected],
  );

  const pickFromCluster = useCallback((code) => {
    setSelected((prev) => (prev.includes(code) || prev.length >= MAX_COMPARE ? prev : [...prev, code]));
    setActiveTab("overview");
  }, []);

  const tickerItems = useMemo(
    () =>
      (clustering.data?.countries ?? [])
        .filter((c) => c.growth !== null)
        .sort((a, b) => (b.gdp ?? 0) - (a.gdp ?? 0))
        .slice(0, 24)
        .map((c) => ({ code: c.code, growth: c.growth })),
    [clustering.data],
  );

  return (
    <div className="min-h-screen">
      <Header
        health={health.data}
        healthError={health.error}
        countriesLoaded={countryList.length || null}
        activeTab={activeTab}
        onTabChange={setActiveTab}
        metric={metric}
        onMetricChange={setMetric}
        onOpenPipeline={() => setDrawerOpen(true)}
        tickerItems={tickerItems}
      />

      <main className="mx-auto max-w-[1600px] space-y-5 px-4 py-5 sm:px-6">
        <MetricCards
          clustering={clustering}
          anomalies={anomalies}
          cagrData={cagrData}
          selected={selected}
        />

        {activeTab === "overview" && (
          <div className="space-y-5">
            <WorldGrowthMap
              clustering={clustering}
              selected={selected}
              onPickCountry={pickFromCluster}
            />
            <TimeSeriesExplorer
              countries={countryList}
              countriesError={countries.error}
              countriesLoading={countries.loading}
              onRetryCountries={countries.reload}
              selected={selected}
              onSelectedChange={setSelected}
              metric={metric}
              colorFor={colorFor}
            />
          </div>
        )}

        {activeTab === "regimes" && (
          <div className="space-y-5">
            <RiskReturnScatter clustering={clustering} selected={selected} />
            <ClusterViewer clustering={clustering} onPickCountry={pickFromCluster} />
          </div>
        )}

        {activeTab === "stress" && (
          <div className="space-y-5">
            <MonteCarloSimulator countries={countryList} defaultCode={selected[0]} />
            <EconomicShockExplorer anomalies={anomalies} countries={countryList} />
          </div>
        )}
      </main>

      <PipelineDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        health={health.data}
        loading={health.loading}
        error={health.error}
        onReload={health.reload}
      />
    </div>
  );
}