import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { api } from "../lib/api";
import type {
  FieldFilter,
  FieldOption,
  ModuleKey,
  ModuleMeta,
  QueryRequest,
  QueryResponse,
  RegistrationCategory,
  SavedFilterResponse,
} from "../types";
import { useDebouncedValue } from "./useDebouncedValue";

const DEFAULT_PAGE_SIZE = 20;

function defaultFilterFields(meta: ModuleMeta | null): FieldFilter[] {
  if (!meta) return [];
  return meta.fixed_filters.map((filter) => ({
    field: filter.field,
    values: [],
  }));
}

function normalizeFilterFields(
  meta: ModuleMeta | null,
  fields: FieldFilter[],
): FieldFilter[] {
  const fieldNames = new Set(meta?.fields.map((field) => field.name) ?? []);
  const fixedFields = meta?.fixed_filters.map((filter) => filter.field) ?? [];
  const requested = new Map<string, string[]>();
  for (const item of fields) {
    if (!fieldNames.has(item.field)) continue;
    requested.set(
      item.field,
      Array.from(
        new Set(item.values.map((value) => String(value)).filter(Boolean)),
      ),
    );
  }
  const order = [
    ...fixedFields,
    ...fields.map((item) => item.field).filter(
      (field) => !fixedFields.includes(field) && fieldNames.has(field),
    ),
  ];
  return Array.from(new Set(order)).map((field) => ({
    field,
    values: requested.get(field) ?? [],
  }));
}

function parseBatchAccounts(input: string): string[] {
  return Array.from(
    new Set(
      input
        .split(/[\s,，;；]+/)
        .map((value) => value.trim())
        .filter(Boolean),
    ),
  );
}

export function useModuleWorkspace(module: ModuleKey) {
  const [meta, setMeta] = useState<ModuleMeta | null>(null);
  const [savedFilter, setSavedFilter] = useState<SavedFilterResponse | null>(null);
  const [data, setData] = useState<QueryResponse | null>(null);
  const [metaError, setMetaError] = useState<string | null>(null);
  const [queryError, setQueryError] = useState<string | null>(null);
  const [isMetaLoading, setIsMetaLoading] = useState(true);
  const [isQueryLoading, setIsQueryLoading] = useState(true);
  const [isFilterLoading, setIsFilterLoading] = useState(true);
  const [isSavingFilter, setIsSavingFilter] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [filterReady, setFilterReady] = useState(false);
  const [refreshToken, setRefreshToken] = useState(0);
  const [fieldOptions, setFieldOptions] = useState<Record<string, FieldOption[]>>({});
  const [loadingOptions, setLoadingOptions] = useState<Record<string, boolean>>({});

  // Applied filter fields (what the current list was queried with).
  const [appliedFilters, setAppliedFilters] = useState<FieldFilter[]>([]);
  const [registrationCategory, setRegistrationCategoryState] =
    useState<RegistrationCategory | null>(null);
  const [batchAccounts, setBatchAccounts] = useState<string[]>([]);
  const [search, setSearchState] = useState("");
  const [page, setPageState] = useState(1);
  const [pageSize, setPageSizeState] = useState(DEFAULT_PAGE_SIZE);
  const [sortField, setSortField] = useState<string | null>(null);
  const [sortDirection, setSortDirection] = useState<"asc" | "desc">("asc");

  const debouncedSearch = useDebouncedValue(search, 280);
  const requestSequence = useRef(0);
  const optionRequests = useRef<Set<string>>(new Set());

  const statusField = meta?.fixed_filters.find((filter) =>
    ["审核状态2", "审核状态"].includes(filter.field),
  )?.field;

  const fieldFiltersForRequest = useMemo(
    () =>
      appliedFilters
        .filter((item) => item.values.length > 0)
        .map((item) => ({ field: item.field, values: item.values })),
    [appliedFilters],
  );

  const request = useMemo<QueryRequest>(
    () => ({
      months: [],
      progress: [],
      statuses: [],
      registration_category:
        module === "registration" ? registrationCategory : null,
      field_filters: fieldFiltersForRequest,
      batch_accounts: batchAccounts,
      q: debouncedSearch.trim(),
      filters: [],
      logic: "and",
      page,
      page_size: pageSize,
      sort_field: sortField,
      sort_direction: sortDirection,
    }),
    [
      module,
      registrationCategory,
      fieldFiltersForRequest,
      batchAccounts,
      debouncedSearch,
      page,
      pageSize,
      sortField,
      sortDirection,
    ],
  );
  const requestKey = JSON.stringify(request);

  // Initial metadata + global saved filter preset.
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setIsMetaLoading(true);
    setIsFilterLoading(true);
    setFilterReady(false);
    setAppliedFilters([]);
    setSavedFilter(null);
    setFieldOptions({});
    optionRequests.current.clear();

    Promise.allSettled([
      api.getMeta(module, controller.signal),
      api.getSavedFilter(module, controller.signal),
    ])
      .then(([metaResult, filterResult]) => {
        if (!active) return;
        let loadedMeta: ModuleMeta | null = null;
        if (metaResult.status === "fulfilled") {
          loadedMeta = metaResult.value;
          setMeta(loadedMeta);
          setMetaError(null);
        } else if (metaResult.reason?.name !== "AbortError") {
          setMetaError((metaResult.reason as Error).message || "模块信息加载失败");
        }

        if (filterResult.status === "fulfilled") {
          setSavedFilter(filterResult.value);
          setAppliedFilters(
            normalizeFilterFields(loadedMeta, filterResult.value.config.fields),
          );
        } else {
          if (filterResult.reason?.name !== "AbortError") {
            toast.error("筛选方案加载失败", {
              description: (filterResult.reason as Error).message,
            });
          }
          setAppliedFilters(defaultFilterFields(loadedMeta));
        }
      })
      .finally(() => {
        if (!active) return;
        setIsMetaLoading(false);
        setIsFilterLoading(false);
        setFilterReady(true);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [module]);

  // Refresh metadata after a Feishu sync without resetting transient filters.
  useEffect(() => {
    if (refreshToken === 0) return;
    const controller = new AbortController();
    api
      .getMeta(module, controller.signal)
      .then((response) => {
        setMeta(response);
        setMetaError(null);
        setAppliedFilters((previous) =>
          normalizeFilterFields(response, previous),
        );
        setFieldOptions({});
        optionRequests.current.clear();
      })
      .catch((error: Error) => {
        if (error.name !== "AbortError") setMetaError(error.message);
      });
    return () => controller.abort();
  }, [module, refreshToken]);

  useEffect(() => {
    if (!filterReady) return;
    const controller = new AbortController();
    const sequence = ++requestSequence.current;
    setIsQueryLoading(true);
    api
      .queryModule(module, request, controller.signal)
      .then((response) => {
        if (sequence !== requestSequence.current) return;
        setData(response);
        setQueryError(null);
      })
      .catch((error: Error) => {
        if (error.name !== "AbortError" && sequence === requestSequence.current) {
          setQueryError(error.message);
        }
      })
      .finally(() => {
        if (sequence === requestSequence.current) setIsQueryLoading(false);
      });
    return () => controller.abort();
  }, [module, requestKey, refreshToken, filterReady]); // eslint-disable-line react-hooks/exhaustive-deps

  const loadFieldOptions = useCallback(
    async (field: string) => {
      if (fieldOptions[field] || optionRequests.current.has(field)) return;
      optionRequests.current.add(field);
      setLoadingOptions((previous) => ({ ...previous, [field]: true }));
      try {
        const response = await api.getFieldOptions(module, field, "", 1000);
        setFieldOptions((previous) => ({
          ...previous,
          [field]: response.items,
        }));
      } catch (error) {
        toast.error("筛选项加载失败", {
          description: (error as Error).message,
        });
        optionRequests.current.delete(field);
      } finally {
        setLoadingOptions((previous) => ({ ...previous, [field]: false }));
      }
    },
    [fieldOptions, module],
  );

  const applyFilters = useCallback((fields: FieldFilter[]) => {
    setAppliedFilters(normalizeFilterFields(meta, fields));
    setBatchAccounts([]);
    setPageState(1);
  }, [meta]);

  const saveFilters = useCallback(
    async (fields: FieldFilter[]) => {
      if (isSavingFilter) return;
      const normalized = normalizeFilterFields(meta, fields);
      setIsSavingFilter(true);
      try {
        const response = await api.saveFilter(module, { fields: normalized });
        setSavedFilter(response);
        setAppliedFilters(normalized);
        setBatchAccounts([]);
        setPageState(1);
        toast.success("筛选方案已保存", {
          description: "当前模块的筛选字段与值已设为全局默认方案。",
        });
      } catch (error) {
        toast.error("保存筛选失败", {
          description: (error as Error).message,
        });
      } finally {
        setIsSavingFilter(false);
      }
    },
    [isSavingFilter, meta, module],
  );

  const temporaryResetFilters = useCallback(() => {
    setAppliedFilters((previous) =>
      (previous.length ? previous : defaultFilterFields(meta)).map((item) => ({
        field: item.field,
        values: [],
      })),
    );
    setRegistrationCategoryState(null);
    setBatchAccounts([]);
    setSearchState("");
    setPageState(1);
  }, [meta]);

  const restoreSavedFilters = useCallback(async () => {
    try {
      const response = await api.getSavedFilter(module);
      setSavedFilter(response);
      setAppliedFilters(normalizeFilterFields(meta, response.config.fields));
      setRegistrationCategoryState(null);
      setBatchAccounts([]);
      setSearchState("");
      setPageState(1);
      if (!response.saved) {
        toast.info("尚未保存筛选方案，已恢复默认筛选");
      }
    } catch (error) {
      toast.error("恢复筛选失败", {
        description: (error as Error).message,
      });
    }
  }, [meta, module]);

  const toggleRegistrationCategory = useCallback(
    (category: RegistrationCategory) => {
      setRegistrationCategoryState((previous) =>
        previous === category ? null : category,
      );
      setBatchAccounts([]);
      setPageState(1);
    },
    [],
  );

  const setRegistrationCategory = useCallback(
    (category: RegistrationCategory | null) => {
      setRegistrationCategoryState(category);
      setBatchAccounts([]);
      setPageState(1);
    },
    [],
  );

  const toggleStatus = useCallback(
    (status: string) => {
      if (!statusField) return;
      setAppliedFilters((previous) => {
        const existing = previous.find((item) => item.field === statusField);
        const current = existing?.values ?? [];
        const nextValues =
          current.length === 1 && current[0] === status ? [] : [status];
        if (existing) {
          return previous.map((item) =>
            item.field === statusField ? { ...item, values: nextValues } : item,
          );
        }
        return [...previous, { field: statusField, values: nextValues }];
      });
      setBatchAccounts([]);
      setPageState(1);
    },
    [statusField],
  );

  const setSearch = useCallback((value: string) => {
    setSearchState(value);
    setBatchAccounts([]);
    setPageState(1);
  }, []);

  const runBatchQuery = useCallback((input: string) => {
    const accounts = parseBatchAccounts(input);
    setBatchAccounts(accounts);
    setPageState(1);
  }, []);

  const clearBatchQuery = useCallback(() => {
    setBatchAccounts([]);
    setPageState(1);
  }, []);

  const setPage = useCallback((value: number) => {
    setPageState(Math.max(1, value));
  }, []);

  const setPageSize = useCallback((value: number) => {
    setPageSizeState(value);
    setPageState(1);
  }, []);

  const changeSort = useCallback(
    (field: string) => {
      if (sortField === field) {
        setSortDirection((previous) => (previous === "asc" ? "desc" : "asc"));
      } else {
        setSortField(field);
        setSortDirection("asc");
      }
      setPageState(1);
    },
    [sortField],
  );

  const resetFilters = useCallback(() => {
    temporaryResetFilters();
  }, [temporaryResetFilters]);

  const refresh = useCallback(() => {
    setRefreshToken((token) => token + 1);
  }, []);

  const sync = useCallback(async () => {
    if (isSyncing) return;
    setIsSyncing(true);
    try {
      const result = await api.syncModule(module);
      toast.success("飞书数据已同步", {
        description: result.message,
      });
      setRefreshToken((token) => token + 1);
      window.dispatchEvent(new CustomEvent("atlas:data-synced"));
    } catch (error) {
      toast.error("同步未完成", {
        description: (error as Error).message,
      });
    } finally {
      setIsSyncing(false);
    }
  }, [isSyncing, module]);

  const activeFilterCount =
    appliedFilters.filter((item) => item.values.length > 0).length +
    (registrationCategory ? 1 : 0);
  const selectedStatuses =
    appliedFilters.find((item) => item.field === statusField)?.values ?? [];

  return {
    meta,
    data,
    savedFilter,
    metaError,
    queryError,
    isMetaLoading,
    isQueryLoading,
    isFilterLoading,
    isSavingFilter,
    isSyncing,
    filterReady,
    appliedFilters,
    fieldOptions,
    loadingOptions,
    loadFieldOptions,
    search,
    setSearch,
    page,
    setPage,
    pageSize,
    setPageSize,
    sortField,
    sortDirection,
    changeSort,
    registrationCategory,
    setRegistrationCategory,
    toggleRegistrationCategory,
    selectedStatuses,
    toggleStatus,
    batchAccounts,
    runBatchQuery,
    clearBatchQuery,
    applyFilters,
    saveFilters,
    temporaryResetFilters,
    restoreSavedFilters,
    resetFilters,
    activeFilterCount,
    refresh,
    sync,
  };
}

export type ModuleWorkspaceState = ReturnType<typeof useModuleWorkspace>;
