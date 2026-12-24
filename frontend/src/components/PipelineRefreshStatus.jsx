
import { useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  AlertCircle,
  Clock3,
  Database,
  RefreshCw,
  CalendarClock,
} from "lucide-react";

const API_URL = "http://localhost:8000/api/v1/pipeline/status";

function InfoCard({ icon: Icon, label, value, detail }) {
  return (
    <div className="rounded-lg border border-slate-700/50 bg-slate-900/40 p-3">
      <div className="flex items-center gap-1.5 text-slate-500">
        <Icon className="h-3.5 w-3.5" />
        <span className="text-[11px]">{label}</span>
      </div>

      <div className="mt-1 text-sm font-medium text-slate-100">
        {value}
      </div>

      {detail && (
        <div className="mt-1 text-[11px] text-slate-500">
          {detail}
        </div>
      )}
    </div>
  );
}

export default function PipelineRefreshStatus() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function fetchStatus() {
      try {
        const response = await fetch(API_URL);

        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }

        const result = await response.json();

        if (active) {
          setData(result);
          setError("");
        }
      } catch (err) {
        if (active) {
          setError(err.message);
        }
      }
    }

    fetchStatus();

    const interval = setInterval(fetchStatus, 30000);

    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);

  const status = data?.status ?? "UNKNOWN";
  const success = status === "SUCCESS";
  const failed = status === "FAILED";
  const running = status === "RUNNING";

  const StatusIcon = success
    ? CheckCircle2
    : failed
    ? AlertCircle
    : RefreshCw;

  const statusColor = success
    ? "text-accent-green"
    : failed
    ? "text-accent-red"
    : "text-accent-amber";

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-accent-green" />
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Automated Pipeline Execution
          </h3>
        </div>

        <span className={`flex items-center gap-1.5 text-xs font-medium ${statusColor}`}>
          <StatusIcon
            className={`h-3.5 w-3.5 ${running ? "animate-spin" : ""}`}
          />
          {status}
        </span>
      </div>

      {data ? (
        <>
          <div className="grid grid-cols-2 gap-3">
            <InfoCard
              icon={CalendarClock}
              label="Last execution"
              value={
                data.started_at_utc
                  ? new Date(data.started_at_utc).toLocaleDateString()
                  : "N/A"
              }
              detail={
                data.started_at_utc
                  ? new Date(data.started_at_utc).toLocaleTimeString()
                  : null
              }
            />

            <InfoCard
              icon={Clock3}
              label="Execution time"
              value={
                data.duration_seconds != null
                  ? `${data.duration_seconds.toFixed(2)}s`
                  : running
                  ? "In progress"
                  : "N/A"
              }
            />

            <InfoCard
              icon={Activity}
              label="Pipeline stage"
              value={data.stage || "Unknown"}
            />

            <InfoCard
              icon={RefreshCw}
              label="World Bank ETL"
              value={data.skip_etl ? "Skipped" : "Included"}
            />
          </div>

          <div className="rounded-lg border border-slate-700/50 bg-slate-900/40 p-3">
            <div className="flex items-center gap-2 text-slate-500">
              <Database className="h-3.5 w-3.5" />
              <span className="text-[11px]">Published database version</span>
            </div>

            <p className="mt-2 break-all font-mono text-[11px] text-slate-300">
              {data.active_database || "Not available"}
            </p>
          </div>

          {data.error && (
            <div className="rounded-lg border border-accent-red/30 bg-accent-red/5 p-3">
              <div className="flex items-start gap-2 text-xs text-accent-red">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span className="break-words">{data.error}</span>
              </div>
            </div>
          )}
        </>
      ) : (
        <p className="text-xs text-slate-500">
          {error ? `Unable to load execution status: ${error}` : "Loading execution status..."}
        </p>
      )}

      {error && data && (
        <p className="text-[11px] text-accent-amber">
          Latest status check failed: {error}
        </p>
      )}
    </div>
  );
}
