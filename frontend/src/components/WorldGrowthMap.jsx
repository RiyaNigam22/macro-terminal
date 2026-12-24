import { useMemo, useState } from "react";
import { ComposableMap, Geographies, Geography, ZoomableGroup } from "react-simple-maps";
import { scaleLinear } from "d3-scale";
import { Globe, Minus, Plus, RotateCcw } from "lucide-react";
import worldAtlas from "world-atlas/countries-110m.json";
import { fmtNum, fmtPct, fmtUSD } from "../utils/format.js";
import { Panel } from "./ui.jsx";

const METRICS = {
  growth: {
    label: "10Y Avg Growth",
    domain: [-2, 2.5, 7],
    colors: ["#EF4444", "#F59E0B", "#10B981"],
    format: fmtPct,
  },
  cagr: {
    label: "5Y CAGR",
    domain: [-2, 3, 8],
    colors: ["#EF4444", "#F59E0B", "#06B6D4"],
    format: fmtPct,
  },
  volatility: {
    label: "Volatility (σ)",
    domain: [1, 4, 10],
    colors: ["#10B981", "#F59E0B", "#EF4444"],
    format: (v) => fmtNum(v),
  },
};

// Maps common Natural Earth names in world-atlas to World Bank / ISO-3 codes.
const NAME_TO_CODE = {
  "united states of america": "USA",
  "united states": "USA",
  "russia": "RUS",
  "russian federation": "RUS",
  "iran": "IRN",
  "syria": "SYR",
  "venezuela": "VEN",
  "bolivia": "BOL",
  "tanzania": "TZA",
  "vietnam": "VNM",
  "south korea": "KOR",
  "north korea": "PRK",
  "laos": "LAO",
  "moldova": "MDA",
  "turkey": "TUR",
  "türkiye": "TUR",
  "egypt": "EGY",
  "slovakia": "SVK",
  "czechia": "CZE",
  "czech republic": "CZE",
  "democratic republic of the congo": "COD",
  "republic of the congo": "COG",
  "ivory coast": "CIV",
  "côte d'ivoire": "CIV",
  "myanmar": "MMR",
  "brunei": "BRN",
  "yemen": "YEM",
  "kyrgyzstan": "KGZ",
  "slovak republic": "SVK",
  "bahamas": "BHS",
  "gambia": "GMB",
  "united kingdom": "GBR",
  "bosnia and herz.": "BIH",
  "central african rep.": "CAF",
  "dominican rep.": "DOM",
  "eq. guinea": "GNQ",
  "s. sudan": "SSD",
  "solomon is.": "SLB",
  "eswatini": "SWZ",
  "macedonia": "MKD",
  "north macedonia": "MKD",
};

function normName(s) {
  return String(s || "").trim().toLowerCase();
}

export default function WorldGrowthMap({ clustering, selected = [], onPickCountry }) {
  const [metric, setMetric] = useState("growth");
  const [position, setPosition] = useState({ coordinates: [0, 15], zoom: 1 });
  const [hovered, setHovered] = useState(null);

  const selectedSet = useMemo(() => new Set(selected), [selected]);

  const { byCode, byName } = useMemo(() => {
    const codeMap = new Map();
    const nameMap = new Map();
    for (const c of clustering?.data?.countries ?? []) {
      codeMap.set(c.code, c);
      nameMap.set(normName(c.name), c);
    }
    return { byCode: codeMap, byName: nameMap };
  }, [clustering?.data?.countries]);

  const cfg = METRICS[metric];
  const colorScale = useMemo(
    () => scaleLinear().domain(cfg.domain).range(cfg.colors).clamp(true),
    [cfg],
  );

  const resolveCountry = (geo) => {
    const rawName = geo.properties?.name || "";
    const normalized = normName(rawName);
    const aliasCode = NAME_TO_CODE[normalized];
    if (aliasCode && byCode.has(aliasCode)) return byCode.get(aliasCode);
    if (byName.has(normalized)) return byName.get(normalized);
    return null;
  };

  const zoomIn = () => setPosition((p) => ({ ...p, zoom: Math.min(p.zoom * 1.5, 6) }));
  const zoomOut = () => setPosition((p) => ({ ...p, zoom: Math.max(p.zoom / 1.5, 1) }));
  const resetZoom = () => setPosition({ coordinates: [0, 15], zoom: 1 });

  return (
    <Panel
      title="Global macroeconomic map"
      subtitle="Scroll or use buttons to zoom. Hover any country to inspect metrics; click to add it to the explorer."
      tooltip="Colors show each country's historical performance across the selected indicator. Gray areas indicate missing or incomplete World Bank series."
      icon={Globe}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-slate-700/60 bg-slate-900/60 p-0.5">
            {Object.entries(METRICS).map(([key, item]) => (
              <button
                key={key}
                type="button"
                onClick={() => setMetric(key)}
                className={`rounded-md px-2.5 py-1 text-xs ${
                  metric === key ? "seg-active" : "text-slate-400 hover:text-slate-100"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-1 rounded-lg border border-slate-700/60 bg-slate-900/60 p-0.5">
            <button type="button" onClick={zoomIn} title="Zoom in" className="rounded p-1 text-slate-300 hover:bg-slate-800 hover:text-white">
              <Plus className="h-3.5 w-3.5" />
            </button>
            <button type="button" onClick={zoomOut} title="Zoom out" className="rounded p-1 text-slate-300 hover:bg-slate-800 hover:text-white">
              <Minus className="h-3.5 w-3.5" />
            </button>
            <button type="button" onClick={resetZoom} title="Reset view" className="rounded p-1 text-slate-300 hover:bg-slate-800 hover:text-white">
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      }
    >
      <div className="relative overflow-hidden rounded-xl border border-slate-800/80 bg-slate-950/60">
        <ComposableMap
          projection="geoNaturalEarth1"
          projectionConfig={{ scale: 155 }}
          style={{ width: "100%", height: "380px" }}
        >
          <ZoomableGroup
            zoom={position.zoom}
            center={position.coordinates}
            minZoom={1}
            maxZoom={6}
            onMoveEnd={(pos) => setPosition(pos)}
          >
            <Geographies geography={worldAtlas}>
              {({ geographies }) =>
                geographies.map((geo) => {
                  const match = resolveCountry(geo);
                  const val = match?.[metric];
                  const isSelected = match && selectedSet.has(match.code);
                  const fill = Number.isFinite(val) ? colorScale(val) : "#1E293B";

                  return (
                    <Geography
                      key={geo.rsmKey}
                      geography={geo}
                      fill={fill}
                      fillOpacity={match ? (isSelected ? 1 : 0.78) : 0.45}
                      stroke={isSelected ? "#F8FAFC" : "#0F172A"}
                      strokeWidth={isSelected ? 1.4 / position.zoom : 0.5 / position.zoom}
                      style={{
                        default: { outline: "none", transition: "fill-opacity 150ms" },
                        hover: {
                          outline: "none",
                          fillOpacity: 1,
                          stroke: "#06B6D4",
                          strokeWidth: 1.2 / position.zoom,
                          cursor: match ? "pointer" : "default",
                        },
                        pressed: { outline: "none" },
                      }}
                      onMouseEnter={() =>
                        setHovered({
                          name: match?.name || geo.properties?.name || "Unknown",
                          code: match?.code || null,
                          data: match,
                        })
                      }
                      onMouseLeave={() => setHovered(null)}
                      onClick={() => {
                        if (match && onPickCountry) onPickCountry(match.code);
                      }}
                    />
                  );
                })
              }
            </Geographies>
          </ZoomableGroup>
        </ComposableMap>

        {hovered && (
          <div className="glass-strong pointer-events-none absolute left-3 top-3 rounded-lg border border-slate-700/70 px-3 py-2 text-xs shadow-xl">
            <div className="font-medium text-slate-100">
              {hovered.name}{" "}
              {hovered.code && <span className="tabular text-slate-400">{hovered.code}</span>}
            </div>
            {hovered.data ? (
              <div className="mt-1 space-y-0.5 text-slate-300">
                <div className="flex justify-between gap-4">
                  <span className="text-slate-400">{cfg.label}</span>
                  <span className="tabular font-medium text-slate-100">
                    {Number.isFinite(hovered.data[metric]) ? cfg.format(hovered.data[metric]) : "—"}
                  </span>
                </div>
                {Number.isFinite(hovered.data.inflation) && (
                  <div className="flex justify-between gap-4">
                    <span className="text-slate-400">Avg inflation</span>
                    <span className="tabular">{fmtPct(hovered.data.inflation)}</span>
                  </div>
                )}
                {Number.isFinite(hovered.data.gdp) && (
                  <div className="flex justify-between gap-4">
                    <span className="text-slate-400">Latest GDP</span>
                    <span className="tabular">{fmtUSD(hovered.data.gdp)}</span>
                  </div>
                )}
                <div className="pt-0.5 text-[10px] text-accent-cyan">
                  Click to add/compare in explorer
                </div>
              </div>
            ) : (
              <div className="mt-0.5 text-[11px] text-slate-500">No complete cluster data</div>
            )}
          </div>
        )}

        <div className="pointer-events-none absolute bottom-3 right-3 flex items-center gap-2 rounded-md border border-slate-700/60 bg-slate-900/80 px-2.5 py-1 text-[10px] text-slate-300">
          <span>{metric === "volatility" ? "Steady" : "Low / Contracting"}</span>
          <span
            className="h-2 w-20 rounded-sm"
            style={{
              background: `linear-gradient(to right, ${cfg.colors[0]}, ${cfg.colors[1]}, ${cfg.colors[2]})`,
            }}
          />
          <span>{metric === "volatility" ? "Volatile" : "High growth"}</span>
        </div>
      </div>
    </Panel>
  );
}