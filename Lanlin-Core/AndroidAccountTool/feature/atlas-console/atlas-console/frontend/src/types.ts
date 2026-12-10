export type ModuleKey = "registration" | "materials";

export type RegistrationCategory = "success" | "failure" | "available";

export type FilterType = "select" | "text" | "date";

export interface FilterOption {
  value: string;
  label: string;
  count: number;
}

export interface FieldMeta {
  id: string;
  name: string;
  label: string;
  type: string;
  group: string;
  filter_type: FilterType;
  filter_options: FilterOption[];
  searchable: boolean;
  description?: string | null;
}

export interface FixedFilter {
  field: string;
  label: string;
  mode: "multi";
  type: FilterType;
  options: FilterOption[];
}

export interface StatusFilter {
  value: string;
  label: string;
  count: number;
}

export interface ModuleMeta {
  module: ModuleKey;
  title: string;
  subtitle: string;
  description: string;
  view_name: string;
  source_url: string;
  table_id: string;
  view_id: string;
  last_synced_at: string;
  source_rev: string;
  record_count: number;
  eligible_record_count: number;
  default_columns: string[];
  default_sort: string;
  fixed_filters: FixedFilter[];
  status_filters: StatusFilter[];
  fields: FieldMeta[];
  field_groups: string[];
}

export type RowValues = Record<string, unknown>;

export interface RecordItem {
  record_id: string;
  values: RowValues;
}

export interface RegistrationStats {
  total: number;
  registered_total: number;
  success: number;
  success_statuses: string[];
  success_status_counts: Record<string, number>;
  completed: number;
  in_progress: number;
  not_started: number;
  failure_status_counts: Record<string, number>;
  needs_attention: number;
  available: number;
  available_no_website: number;
  available_with_website: number;
  paused: number;
  progress_counts: Record<string, number>;
}

export interface MaterialStats {
  total_records: number;
  linked_total: number;
  eligible_total: number;
  missing_app_total: number;
  rejected_missing_app: number;
  submitted: number;
  approved: number;
  delisted: number;
  rejected: number;
  status_counts: Record<string, number>;
}

export type ModuleStats = RegistrationStats | MaterialStats;

export interface QueryResponse {
  module: ModuleKey;
  items: RecordItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  stats: ModuleStats;
  batch: BatchQueryResult;
  last_synced_at: string;
  source_rev: string;
}

export interface FilterCondition {
  field: string;
  operator: FilterOperator;
  values: string[];
}

export interface FieldFilter {
  field: string;
  values: string[];
}

export interface SavedFilterConfig {
  fields: FieldFilter[];
}

export interface SavedFilterResponse {
  module: ModuleKey;
  saved: boolean;
  updated_at: string | null;
  config: SavedFilterConfig;
}

export interface FieldOption {
  value: string;
  label: string;
  count: number;
}

export interface FieldOptionsResponse {
  module: ModuleKey;
  field: string;
  field_type: string;
  items: FieldOption[];
  total: number;
  has_more: boolean;
}

export interface BatchQueryResult {
  active: boolean;
  requested: number;
  matched_accounts: number;
  matched_records: number;
  missing_accounts: string[];
}

export type FilterOperator =
  | "is_any"
  | "is_none"
  | "contains"
  | "not_contains"
  | "is_empty"
  | "is_not_empty"
  | "before"
  | "after";

export interface QueryRequest {
  months: string[];
  progress: string[];
  statuses: string[];
  registration_category: RegistrationCategory | null;
  field_filters: FieldFilter[];
  batch_accounts: string[];
  q: string;
  filters: FilterCondition[];
  logic: "and" | "or";
  page: number;
  page_size: number;
  sort_field: string | null;
  sort_direction: "asc" | "desc";
}

export interface SyncResult {
  module: ModuleKey;
  status: string;
  record_count: number;
  synced_at: string;
  source_rev?: string | null;
  message: string;
}

export interface OverviewModule {
  module: ModuleKey;
  title: string;
  record_count: number;
  visible_record_count?: number;
  last_synced_at: string;
  last_sync_status?: string | null;
}

export interface SyncLog {
  id: number;
  module: ModuleKey;
  status: "running" | "success" | "error";
  started_at: string;
  finished_at?: string | null;
  record_count?: number | null;
  message?: string | null;
}

export interface OverviewData {
  modules: OverviewModule[];
  recent_syncs: SyncLog[];
}


export interface PortalSettings {
  module: string;
  base_url: string;
  saved_at: string | null;
  is_default: boolean;
}
