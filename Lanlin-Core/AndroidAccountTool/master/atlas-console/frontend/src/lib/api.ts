import type {
  FieldOptionsResponse,
  ModuleKey,
  ModuleMeta,
  OverviewData,
  PortalSettings,
  QueryRequest,
  QueryResponse,
  RecordItem,
  SavedFilterConfig,
  SavedFilterResponse,
  SyncResult,
} from "../types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "/api";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers ?? {}),
    },
    ...options,
  });

  if (!response.ok) {
    let message = `请求失败（${response.status}）`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload.detail) message = payload.detail;
    } catch {
      // Keep the HTTP fallback message.
    }
    throw new ApiError(message, response.status);
  }

  return (await response.json()) as T;
}

export const api = {
  getOverview(signal?: AbortSignal) {
    return request<OverviewData>("/overview", { signal });
  },
  getMeta(module: ModuleKey, signal?: AbortSignal) {
    return request<ModuleMeta>(`/modules/${module}/meta`, { signal });
  },
  queryModule(module: ModuleKey, body: QueryRequest, signal?: AbortSignal) {
    return request<QueryResponse>(`/modules/${module}/query`, {
      method: "POST",
      body: JSON.stringify(body),
      signal,
    });
  },
  getPortalSettings(portalId: string, signal?: AbortSignal) {
    return request<PortalSettings>(`/portals/${portalId}/settings`, { signal });
  },
  savePortalSettings(portalId: string, baseUrl: string) {
    return request<PortalSettings>(`/portals/${portalId}/settings`, {
      method: "PUT",
      body: JSON.stringify({ base_url: baseUrl }),
    });
  },
  getSavedFilter(module: ModuleKey, signal?: AbortSignal) {
    return request<SavedFilterResponse>(`/modules/${module}/filters`, { signal });
  },
  saveFilter(module: ModuleKey, config: SavedFilterConfig) {
    return request<SavedFilterResponse>(`/modules/${module}/filters`, {
      method: "POST",
      body: JSON.stringify(config),
    });
  },
  getFieldOptions(
    module: ModuleKey,
    field: string,
    q = "",
    limit = 1000,
    signal?: AbortSignal,
  ) {
    const params = new URLSearchParams({
      field,
      q,
      limit: String(limit),
    });
    return request<FieldOptionsResponse>(
      `/modules/${module}/field-options?${params.toString()}`,
      { signal },
    );
  },
  getRecord(module: ModuleKey, recordId: string, signal?: AbortSignal) {
    return request<RecordItem>(`/modules/${module}/records/${recordId}`, {
      signal,
    });
  },
  syncModule(module: ModuleKey) {
    return request<SyncResult>(`/modules/${module}/sync`, { method: "POST" });
  },
};
