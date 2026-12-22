const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ||
  "https://dash.dckonnect.cloud";

export type ApiUser = {
  id: number | string;
  name: string;
  username: string;
  email: string;
};

export type AuthResponse = {
  user: ApiUser;
  token: string;
};

export type BusinessProfile = {
  id: number;
  company_name: string;
  website_url: string;
  company_description: string;
  business_natures: string[];
  country: string;
  city: string;
  currency: string;
  business_size: string;
  employee_count: number | null;
  additional_info: string;
  ai_business_context: Record<string, unknown>;
  industry_suggestions: string[];
  created_at: string;
  updated_at: string;
};

export type UploadedFileItem = {
  id: number;
  original_filename: string;
  file_type: string;
  file_size: number;
  upload_status: string;
  processing_status: string;
  inspection_result: {
    sheets?: Array<{
      sheet_name: string;
      row_count: number;
      column_count: number;
      columns: Array<{ original_name: string; inferred_type: string }>;
    }>;
  };
  processing_error: string;
  created_at: string;
  updated_at: string;
};

export type DatasetListItem = {
  id: number;
  name: string;
  domain: string;
  description: string;
  source_sheet: string;
  source_filename: string;
  row_count: number;
  column_count: number;
  discovery_status: string;
  confidence: number;
  filename_conflict: boolean;
  updated_at: string;
};

export type DatasetColumn = {
  id: number;
  original_name: string;
  normalized_name: string;
  display_name?: string;
  resolved_display_name?: string;
  inferred_type: string;
  semantic_type: string;
  description: string;
  is_dimension: boolean;
  is_measure: boolean;
  confidence: number;
  user_override: Record<string, unknown>;
  position: number;
};

export type DatasetDetail = {
  id: number;
  name: string;
  domain: string;
  description: string;
  source_sheet: string;
  source_filename: string;
  schema_definition: Record<string, unknown>;
  row_count: number;
  discovery_status: string;
  confidence: number;
  filename_conflict: boolean;
  quality_warnings: string[];
  suggested_metrics: Array<{
    name: string;
    description?: string;
    formula?: string;
    format?: string;
  }>;
  columns: DatasetColumn[];
  created_at: string;
  updated_at: string;
};

export type RelationshipColumnPair = {
  source_column: string;
  target_column: string;
};

export type RelationshipValidationDetails = {
  name?: {
    exact_name_match?: boolean;
    normalized_name_match?: boolean;
  };
  types?: {
    source_type?: string;
    target_type?: string;
    compatible?: boolean;
  };
  source?: {
    distinct_count?: number;
    unique_ratio?: number;
    is_unique?: boolean;
    duplicate_count?: number;
    null_count?: number;
    non_null_count?: number;
  };
  target?: {
    distinct_count?: number;
    unique_ratio?: number;
    is_unique?: boolean;
    duplicate_count?: number;
    null_count?: number;
    non_null_count?: number;
  };
  matching_values?: number;
  value_overlap?: number;
  referential_coverage?: number;
  reverse_coverage?: number;
  integrity_coverage?: number;
  warnings?: string[];
  semantics?: Record<string, unknown>;
};

export type DatasetRelationship = {
  id: number;
  source_dataset: number;
  source_dataset_name: string;
  source_column: string;
  target_dataset: number;
  target_dataset_name: string;
  target_column: string;
  column_pairs: RelationshipColumnPair[];
  relationship_type: string;
  cardinality: string;
  join_type: string;
  confidence: number;
  ai_confidence: number;
  discovery_method: string;
  discovery_evidence: Record<string, unknown>;
  validation_status: string;
  validation_method: string;
  validation_score: number;
  validation_details: RelationshipValidationDetails;
  validation_timestamp: string | null;
  auto_confirmed: boolean;
  confirmation_source: string;
  review_reason: string;
  enabled: boolean;
  manually_modified: boolean;
  created_at: string;
  updated_at: string;
};

export type RelationshipTestResult = {
  relationship_id?: number;
  join_type: string;
  source_row_count: number;
  target_row_count: number;
  matched_source_rows: number;
  coverage: number;
  extra_multiplied_rows: number;
  warnings: string[];
  preview: Array<{
    source: Record<string, unknown> | null;
    target: Record<string, unknown> | null;
  }>;
};

export type MetricDefinition = {
  id: number;
  name: string;
  description: string;
  formula: string;
  source_datasets: number[];
  source_column: string;
  aggregation: string;
  available_dimensions: string[];
  confidence: number;
  format: string;
  created_by: string;
  metadata: Record<string, unknown>;
  source_dataset_name?: string | null;
  created_at: string;
  updated_at?: string;
};

export type MetricComputeResult = {
  metric_id: number;
  name: string;
  description?: string;
  source_dataset?: string | null;
  source_column?: string | null;
  aggregation?: string;
  available_dimensions?: string[];
  confidence?: number;
  available: boolean;
  reason?: string;
  value: number | null;
  format?: string;
};

export type MetricsListResponse = {
  metrics: MetricDefinition[];
  datasets_inspected: number;
  missing_domains: string[];
  message?: string | null;
};

export type MetricsComputeResponse = {
  metrics: MetricComputeResult[];
  missing_domains: string[];
  datasets_inspected: number;
};

type ApiErrorBody = {
  detail?: string | string[];
  non_field_errors?: string[];
  [key: string]: unknown;
};

function firstMessage(value: unknown): string | null {
  if (typeof value === "string" && value.trim()) return value;
  if (Array.isArray(value)) {
    for (const item of value) {
      const message = firstMessage(item);
      if (message) return message;
    }
  }
  if (value && typeof value === "object") {
    for (const nested of Object.values(value as Record<string, unknown>)) {
      const message = firstMessage(nested);
      if (message) return message;
    }
  }
  return null;
}

export function getApiErrorMessage(body: unknown, fallback: string): string {
  if (!body || typeof body !== "object") return fallback;
  const data = body as ApiErrorBody;
  return (
    firstMessage(data.non_field_errors) ||
    firstMessage(data.detail) ||
    firstMessage(data) ||
    fallback
  );
}

async function parseBody(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { token?: string | null } = {},
): Promise<{ ok: true; data: T } | { ok: false; error: string; status: number }> {
  const { token, headers, ...rest } = options;

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...rest,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Token ${token}` } : {}),
        ...headers,
      },
    });

    const body = await parseBody(response);
    if (!response.ok) {
      return {
        ok: false,
        status: response.status,
        error: getApiErrorMessage(body, "Request failed. Please try again."),
      };
    }
    return { ok: true, data: body as T };
  } catch {
    return {
      ok: false,
      status: 0,
      error: "Cannot reach the server. Is the Django API running?",
    };
  }
}

export type WidgetLayout = {
  x?: number;
  y?: number;
  w?: number;
  h?: number;
};

export type DashboardWidget = {
  id: number;
  dashboard_id: number;
  title: string;
  description: string;
  widget_type: string;
  visualization: string;
  data_source_config: Record<string, unknown>;
  query_config: Record<string, unknown>;
  display_config: Record<string, unknown>;
  layout: WidgetLayout;
  refresh_config: Record<string, unknown>;
  cached_data: {
    ok?: boolean;
    kind?: string;
    value?: number | null;
    labels?: string[];
    series?: { name: string; data: Array<number | null> }[];
    rows?: Record<string, unknown>[];
    error?: string;
    attribution?: Record<string, unknown> | string;
    title?: string;
    severity?: string;
    explanation?: string;
    measure?: string;
    measure_display_name?: string;
    column_display_names?: Record<string, string>;
  };
  last_refreshed_at: string | null;
  generation_method?: string;
  source_metadata?: Record<string, unknown>;
  section?: string;
  fingerprint?: string;
  manually_modified?: boolean;
  created_at: string;
  updated_at: string;
};

export type DashboardFilter = {
  type?: string;
  filter_type?: string;
  id?: string;
  dataset_id: number;
  dataset_name?: string;
  dataset_display_name?: string;
  column: string;
  column_display_name?: string;
  label: string;
  full_label?: string;
  primary?: boolean;
  priority?: number;
  distinct_count?: number;
  high_cardinality?: boolean;
  operators?: string[];
  presets?: Array<{ key: string; label: string }>;
  available_start?: string | null;
  available_end?: string | null;
  stats?: {
    min_num?: number | null;
    max_num?: number | null;
    min_date?: string | null;
    max_date?: string | null;
  };
  related_dataset_ids?: number[];
};

export type ActiveDashboardFilter = {
  filter_id: string;
  dataset_id: number;
  column: string;
  filter_type: string;
  label?: string;
  op?: string;
  value?: unknown;
  values?: unknown[];
  min?: number | string;
  max?: number | string;
  start?: string;
  end?: string;
  preset?: string;
};

export type DashboardPayload = {
  id: number;
  name: string;
  description: string;
  is_default: boolean;
  configuration: Record<string, unknown>;
  template_id?: string;
  appearance?: Record<string, unknown>;
  generation_status?: string;
  generated_from_data_version?: string;
  generation_error?: string;
  last_generated_at?: string | null;
  widgets: DashboardWidget[];
  updated_at: string;
  created_at: string;
  filters?: DashboardFilter[];
  filter_definitions?: DashboardFilter[];
  active_filters?: ActiveDashboardFilter[];
  sections?: Array<{ id: string; widget_count: number }>;
  stats?: {
    dataset_count: number;
    metric_count: number;
    widget_count: number;
  };
  suggestions?: string[];
};

export type DashboardAIResponse = {
  ok: boolean;
  explanation: string;
  actions: Array<{
    name: string;
    arguments?: Record<string, unknown>;
    result?: Record<string, unknown>;
  }>;
  dashboard: DashboardPayload;
  conversation_id: number;
  messages: Array<{
    role: string;
    content: string;
    actions?: Array<{ name: string; ok?: boolean }>;
  }>;
  suggestions: string[];
  stats: {
    dataset_count: number;
    metric_count: number;
    widget_count: number;
  };
  error?: string;
};

export type AnalystReportListItem = {
  id: number;
  title: string;
  report_type: string;
  description?: string;
  status: string;
  version: number;
  parent_report_id?: number | null;
  report_period_start?: string | null;
  report_period_end?: string | null;
  generated_at: string;
  updated_at?: string;
};

export type AnalystReportDetail = AnalystReportListItem & {
  report_content: Record<string, unknown>;
  report_configuration?: Record<string, unknown>;
  generated_by_model?: string;
  conversation_id?: number | null;
  investigation_id?: number | null;
  sections: Array<{
    id: number;
    title: string;
    section_type: string;
    content: Record<string, unknown>;
    display_order: number;
  }>;
  evidence: Array<{
    id: number;
    dataset_id?: number | null;
    metric_definition?: string;
    applied_filters?: unknown[];
    query_summary?: string;
    calculated_result?: Record<string, unknown>;
    source_type: string;
    external_source_url?: string;
    external_source_title?: string;
    publication_date?: string | null;
    retrieval_timestamp?: string | null;
  }>;
  versions?: Array<{
    id: number;
    version: number;
    title: string;
    status: string;
    generated_at: string;
  }>;
};

export type AnalystWorkspace = {
  ok: boolean;
  suggestions: string[];
  context_panel: {
    business_profile?: Record<string, unknown>;
    datasets?: Array<{
      id: number;
      name: string;
      display_name?: string;
      row_count?: number;
      date_coverage?: { start?: string; end?: string; column?: string } | null;
    }>;
    metrics?: Array<{ id: number; name: string; display_name?: string }>;
  };
  conversations: Array<{
    id: number;
    title: string;
    updated_at: string;
    message_count: number;
    last_investigation_id?: number | null;
  }>;
  investigations: Array<{
    id: number;
    user_question: string;
    execution_status: string;
    conversation_id?: number | null;
    created_at: string;
    completed_at?: string | null;
  }>;
  reports: AnalystReportListItem[];
};

export type AnalystInvestigateResponse = {
  ok: boolean;
  conversation_id: number;
  investigation_id: number;
  answer: string;
  explanation: string;
  messages: Array<{
    role: string;
    content: string;
    investigation_id?: number;
    tool_steps?: Array<{ name: string; ok?: boolean }>;
    charts?: Array<{
      title?: string;
      labels?: string[];
      series?: Array<{ name?: string; data?: Array<number | null> }>;
    }>;
    tables?: Array<{ title?: string; rows?: Record<string, unknown>[] }>;
    report_ids?: number[];
  }>;
  tool_calls: Array<{
    name: string;
    arguments?: Record<string, unknown>;
    result_summary?: string;
  }>;
  charts?: Array<{
    title?: string;
    labels?: string[];
    series?: Array<{ name?: string; data?: Array<number | null> }>;
  }>;
  tables?: Array<{ title?: string; rows?: Record<string, unknown>[] }>;
  reports?: AnalystReportDetail[];
  suggestions?: string[];
  context_panel?: AnalystWorkspace["context_panel"] & { investigation_id?: number };
};

export function reportExportUrl(reportId: number, format: "pdf" | "xlsx" | "csv") {
  return `${API_BASE}/analytics/reports/${reportId}/export/?export_format=${format}`;
}

export async function apiUpload<T>(
  path: string,
  formData: FormData,
  token?: string | null,
): Promise<{ ok: true; data: T } | { ok: false; error: string; status: number }> {
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: {
        ...(token ? { Authorization: `Token ${token}` } : {}),
      },
      body: formData,
    });
    const body = await parseBody(response);
    if (!response.ok) {
      return {
        ok: false,
        status: response.status,
        error: getApiErrorMessage(body, "Upload failed. Please try again."),
      };
    }
    return { ok: true, data: body as T };
  } catch {
    return {
      ok: false,
      status: 0,
      error: "Cannot reach the server. Is the Django API running?",
    };
  }
}
