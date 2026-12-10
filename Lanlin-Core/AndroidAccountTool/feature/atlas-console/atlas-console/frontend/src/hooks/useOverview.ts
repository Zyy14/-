import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { OverviewData } from "../types";

export function useOverview() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    try {
      const response = await api.getOverview(signal);
      setData(response);
    } catch (error) {
      if ((error as Error).name !== "AbortError") {
        console.error(error);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    const handleRefresh = () => void refresh();
    window.addEventListener("atlas:data-synced", handleRefresh);
    return () => {
      controller.abort();
      window.removeEventListener("atlas:data-synced", handleRefresh);
    };
  }, [refresh]);

  return { data, loading, refresh };
}
