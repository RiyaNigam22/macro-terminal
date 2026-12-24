import { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";

/**
 * Runs an async fetcher `(signal) => Promise<T>` with cancellation, stale-response protection,
 * optional polling and a manual `reload`.
 */
export function useApi(fetcher, deps = [], { enabled = true, intervalMs = 0 } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: enabled });
  const [tick, setTick] = useState(0);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  useEffect(() => {
    if (!enabled) {
      setState((s) => ({ ...s, loading: false }));
      return undefined;
    }
    const controller = new AbortController();
    let alive = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    fetcherRef
      .current(controller.signal)
      .then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((err) => {
        if (!alive || axios.isCancel(err)) return;
        setState((s) => ({ ...s, error: err, loading: false }));
      });
    return () => {
      alive = false;
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, tick, ...deps]);

  useEffect(() => {
    if (!intervalMs || !enabled) return undefined;
    const id = setInterval(() => setTick((t) => t + 1), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs, enabled]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { ...state, reload };
}
