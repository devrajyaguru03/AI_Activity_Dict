import { useEffect, useState } from "react";
import { api } from "./api";

export function usePoll<T>(path: string, delay: number) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let timer: number;
    async function poll() {
      try {
        const result = await api<T>(path, "GET", undefined, controller.signal);
        if (!controller.signal.aborted) {
          setData(result);
          setError("");
        }
      } catch {
        if (!controller.signal.aborted)
          setError("Cannot refresh data. Check the local backend.");
      }
      if (!controller.signal.aborted) timer = window.setTimeout(poll, delay);
    }
    poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, delay, version]);
  return { data, error, refresh: () => setVersion((v) => v + 1) };
}
