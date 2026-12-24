import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2 } from "lucide-react";

const style = {
  HEALTHY: "text-accent-green",
  WARNING: "text-accent-amber",
  CRITICAL: "text-accent-red",
  UNKNOWN: "text-slate-400",
};

export default function MonitoringPanel({
  apiBase = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1",
  intervalMs = 30000,
}) {
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    const load = async () => {
      try {
        const response = await fetch(`${apiBase.replace(/\/$/, "")}/monitoring/health`, {
          signal: controller.signal,
        });
        if (!response.ok) throw new Error(`Monitoring endpoint: HTTP ${response.status}`);
        const payload = await response.json();
        if (mounted) {
          setSnapshot(payload);
          setError("");
        }
      } catch (e) {
        if (mounted && e.name !== "AbortError") setError("Monitoring temporarily unavailable");
      }
    };
    load();
    const id = setInterval(load, intervalMs);
    return () => {
      mounted = false;
      clearInterval(id);
      controller.abort();
    };
  }, [apiBase, intervalMs]);

  if (!snapshot && !error) {
    return <p className="text-xs text-slate-500">Loading operational checks...</p>;
  }

  return (
    <div className="space-y-2.5 text-xs">
      {error && (
        <p role="alert" className="text-accent-amber">
          {error}
        </p>
      )}
      <ul className="space-y-2">
        {snapshot?.checks?.map((c) => (
          <li key={c.id} className="flex items-start gap-2 rounded-lg bg-slate-900/40 px-3 py-2">
            <span className={`mt-0.5 shrink-0 ${style[c.status] || style.UNKNOWN}`}>
              {c.status === "HEALTHY" ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
            </span>
            <span>
              <strong className="capitalize text-slate-200">{c.id}:</strong>{" "}
              <span className="text-slate-400">{c.message}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}