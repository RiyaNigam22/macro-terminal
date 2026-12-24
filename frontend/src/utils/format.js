const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 2 });
const isNum = (v) => typeof v === "number" && Number.isFinite(v);

export const fmtUSD = (v) => (isNum(v) ? usd.format(v) : "—");
export const fmtPct = (v, digits = 2, signed = true) =>
  isNum(v) ? `${signed && v > 0 ? "+" : ""}${v.toFixed(digits)}%` : "—";
export const fmtNum = (v, digits = 2) => (isNum(v) ? v.toFixed(digits) : "—");

export function median(values) {
  const v = values.filter(isNum).sort((a, b) => a - b);
  if (!v.length) return null;
  const mid = Math.floor(v.length / 2);
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
}

export function timeAgo(iso) {
  if (!iso) return "unknown";
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return String(iso);
  const s = Math.max(0, Math.floor((Date.now() - t) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export function ageInDays(iso) {
  const t = new Date(iso).getTime();
  return Number.isNaN(t) ? null : (Date.now() - t) / 86_400_000;
}

/** Wide-format rows for Recharts: [{ year, USA: 1.2, CHN: 3.4 }, ...] */
export function pivotMetric(rows, metric, codes) {
  const byYear = new Map();
  for (const r of rows) {
    if (!codes.includes(r.code) || r[metric] === null || r[metric] === undefined) continue;
    if (!byYear.has(r.year)) byYear.set(r.year, { year: r.year });
    byYear.get(r.year)[r.code] = r[metric];
  }
  return [...byYear.values()].sort((a, b) => a.year - b.year);
}
