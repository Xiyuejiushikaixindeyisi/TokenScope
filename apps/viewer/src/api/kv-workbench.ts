import { ApiError, apiPath } from './client';

export type Precision = 'fp16' | 'fp8' | 'int8' | 'int4';
export type LayoutStatus = 'verified_payload' | 'conditional_estimate' | 'unavailable';
export type ComparisonKind = 'eviction' | 'retention_auto' | 'retention_appid_priority' | 'retention_hard_ttl';
export type PolicyId =
  | 'lru_leaf_v1'
  | 'fifo_leaf_v1'
  | 'lfu_leaf_v1'
  | 's3fifo_prefix_v1'
  | 'freq_admit_lru_v1'
  | 'retention_appid_priority_v1'
  | 'hard_ttl_lru_v1';
export type ValidationMode = 'full_2h_offline' | 'split_h1_to_h2_online';

export interface LayoutComponent {
  name: string;
  scope:
    | 'per_token'
    | 'per_token_optional_conditional'
    | 'per_token_conditional'
    | 'per_checkpoint_block'
    | 'per_checkpoint_block_optional_conditional';
  layers: number;
  quantizable: boolean;
  elements_per_token_per_layer: number | null;
  bytes_per_checkpoint_fixed: number | null;
  fixed_dtype: string | null;
  formula: string;
  note: string | null;
}

export interface KvLayoutSpec {
  model_id: string;
  layout_id: string;
  status: LayoutStatus;
  reason_code: string | null;
  default_block_size: number;
  model_revision: string | null;
  config_path: string | null;
  config_sha256: string | null;
  architecture: string | null;
  layout_kind: string | null;
  components: LayoutComponent[];
  include_draft_components: boolean;
  first_batch_target: boolean;
  caveat: string | null;
}

export interface LayoutMatrixResponse {
  schema_version: string;
  service_instance_id: string;
  capacity_unit: 'decimal_gb_1e9_bytes';
  charge_scope: 'single_logical_instance_reusable_payload';
  layouts: KvLayoutSpec[];
}

export interface ScopePlanReceipt {
  schema_version: string;
  service_instance_id: string;
  plan_id: string;
  submission_key: string;
  plan_manifest_sha256: string | null;
  reused: boolean;
  state: 'queued' | 'running' | 'completed' | 'failed' | 'interrupted';
  window_coverage: 'full_2h' | 'partial_1h' | 'custom';
  window_start_utc: string;
  window_end_utc: string;
  window_seconds: string;
  cohort_identity: {
    model_id: string;
    model_standard_name: string;
    spec_evidence: string;
  };
  outlier_status: 'none' | 'found' | 'insufficient_evidence';
  representative_uuid: string | null;
  outlier_uuids: string[];
  selected_uuids: string[];
  error_code: string | null;
  error_detail: string | null;
}

export interface AnalysisReceipt {
  schema_version: string;
  service_instance_id: string;
  analysis_id: string;
  submission_key: string;
  plan_id: string;
  reused: boolean;
  state: 'queued' | 'running' | 'completed' | 'failed' | 'interrupted';
  availability: 'available' | 'no_eligible_requests' | 'pending' | 'failed';
  facts_digest: string | null;
  manifest_sha256: string | null;
  catalog_revision: string | null;
  selected_uuids: string[];
  completed_units: string;
  total_units: string;
  error_code: string | null;
  error_detail: string | null;
}

export interface CatalogEntry {
  analysis_id: string;
  plan_id: string;
  model_id: string;
  model_standard_name: string;
  window_coverage: 'full_2h' | 'partial_1h' | 'custom';
  window_start_utc: string;
  window_end_utc: string;
  selected_uuids: string[];
  facts_digest: string;
  manifest_sha256: string;
}

export interface CatalogPage {
  schema_version: string;
  service_instance_id: string;
  catalog_revision: string;
  total: string;
  next_offset: string | null;
  entries: CatalogEntry[];
}

export interface CdfPoint {
  x_ns: string;
  cumulative_count: string;
  total_count: string;
  cumulative_ratio: number;
}

export interface CdfDistribution {
  kind: 'reuse_interval' | 'active_span';
  total_count: string;
  zero_count: string;
  one_shot_excluded_count: string;
  p50_ns: string | null;
  p90_ns: string | null;
  p95_ns: string | null;
  display_downsampled: boolean;
  points: CdfPoint[];
}

export interface AnalysisDataView {
  schema_version: string;
  service_instance_id: string;
  analysis_id: string;
  facts_digest: string;
  instance_uuid: string;
  model_id: string;
  model_standard_name: string;
  window_coverage: 'full_2h' | 'partial_1h' | 'custom';
  window_start_utc: string;
  window_end_utc: string;
  window_seconds: string;
  effective_block_size: string;
  mtp: boolean;
  layout_id: string;
  layout_status: LayoutStatus;
  request_count_e: string;
  total_local_input_tokens: string;
  total_output_tokens: string;
  mean_local_input_tokens: number | null;
  ideal_hit_tokens: string;
  ideal_hit_rate: number | null;
  real_hit_tokens: string;
  real_input_tokens: string;
  real_hit_rate: number | null;
  paired_real_hit_rate: number | null;
  paired_ideal_hit_rate: number | null;
  unique_block_count: string;
  one_shot_block_count: string;
  one_shot_block_ratio: number | null;
  reused_block_count?: string | null;
  working_set_bytes_hot?: string | null;
  working_set_bytes_full?: string | null;
  working_set_gb_hot?: string | null;
  working_set_gb_full?: string | null;
  reuse_interval_cdf: CdfDistribution;
  active_span_cdf: CdfDistribution;
}

export interface AppidProfileRow {
  appid: string;
  request_count: string;
  request_share: number | null;
  input_tokens: string;
  ideal_hit_tokens: string;
  ideal_hit_rate: number | null;
  unique_block_count: string;
  one_shot_block_count: string;
  one_shot_block_ratio: number | null;
  hotspot_chain_count: string;
  hotspot_working_set_blocks: string;
  reuse_interval_p50_ns: string | null;
  reuse_interval_p90_ns: string | null;
  active_span_p50_ns: string | null;
  active_span_p90_ns: string | null;
  traffic_archetype: string;
}

export interface AppidProfilePage {
  schema_version: string;
  service_instance_id: string;
  analysis_id: string;
  instance_uuid: string;
  total_requests: string;
  total_input_tokens: string;
  rows: AppidProfileRow[];
}

export interface HotspotRow {
  hotspot_id: string;
  prefix_digest: string;
  primary_appid: string;
  appid_counts: Record<string, string>;
  full_prefix_blocks: string;
  full_prefix_tokens: string;
  incremental_blocks: string;
  request_access_count: string;
  reuse_count: string;
  ideal_credited_tokens: string;
  reuse_interval_p90_ns: string | null;
  label: string;
  example_source_role: 'pre' | 'now' | 'single';
  example_source_record_index: string;
  example_hash_id: string;
}

export interface HotspotPage {
  schema_version: string;
  service_instance_id: string;
  analysis_id: string;
  instance_uuid: string;
  appid_filter: string | null;
  sort: 'reuse' | 'tokens' | 'credited_tokens';
  total: string;
  next_offset: string | null;
  total_credited_tokens_all_chains: string;
  rows: HotspotRow[];
}

export interface HotspotTrendBin {
  bin_index: number;
  start_ns: string;
  end_ns: string;
  access_count: string;
  reuse_count: string;
}

export interface HotspotDetail {
  schema_version: string;
  service_instance_id: string;
  analysis_id: string;
  instance_uuid: string;
  hotspot: HotspotRow;
  raw_request_excerpt: string;
  raw_request_truncated: boolean;
  rendered_prefix_excerpt: string | null;
  rendered_prefix_truncated: boolean;
  trend_bins: HotspotTrendBin[];
}

export interface AppidRetentionRule {
  appid: string;
  tier: 'high' | 'normal' | 'bypass';
  protection_duration_ns: string;
  refresh_mode?: 'sliding' | 'fixed';
}

export interface ComparisonReceipt {
  schema_version: string;
  service_instance_id: string;
  comparison_id: string;
  submission_key: string;
  analysis_id: string;
  instance_uuid: string;
  comparison_kind: ComparisonKind;
  reused: boolean;
  state: 'queued' | 'running' | 'completed' | 'failed' | 'interrupted';
  completed_points: string;
  total_points: string;
  manifest_sha256: string | null;
  error_code: string | null;
  error_detail: string | null;
}

export interface AppidBreakdownRow {
  appid: string;
  tier: 'high' | 'normal' | 'bypass';
  protection_duration_ns: string;
  input_tokens: string;
  baseline_hit_tokens: string;
  candidate_hit_tokens: string;
  baseline_hit_rate: number | null;
  candidate_hit_rate: number | null;
  delta_pp: number | null;
  protected_blocks_peak: string;
}

export interface ComparisonPoint {
  scope_id: string;
  facts_digest: string;
  policy_id: string;
  policy_version: string;
  validation_mode: ValidationMode;
  layout_id: string;
  precision: Precision;
  capacity_gb: string;
  capacity_bytes: string;
  charged_block_capacity: string;
  input_tokens: string;
  hit_tokens: string;
  hit_rate: number | null;
  request_count: string;
  unadmitted_blocks: string;
  evicted_blocks?: string | null;
  evictions_per_request?: number | null;
  peak_resident_blocks?: string | null;
  saturated_at_capacity?: boolean;
  status: 'computed' | 'unavailable' | 'failed';
  reason: string | null;
  retention_parameters: Record<string, unknown> | null;
  appid_breakdown: AppidBreakdownRow[] | null;
}

export interface ComparisonResults {
  schema_version: string;
  service_instance_id: string;
  comparison_id: string;
  analysis_id: string;
  facts_digest: string;
  instance_uuid: string;
  comparison_kind: ComparisonKind;
  validation_mode: ValidationMode;
  layout_id: string;
  infinite_reference_hit_tokens: string;
  infinite_reference_input_tokens: string;
  infinite_reference_hit_rate: number | null;
  unique_block_count?: string | null;
  reused_block_count?: string | null;
  working_set_bytes_hot?: string | null;
  working_set_bytes_full?: string | null;
  working_set_gb_hot?: string | null;
  working_set_gb_full?: string | null;
  points: ComparisonPoint[];
}

export function fp16BytesPerBlock(layout: KvLayoutSpec): { blockBytes: number; fixedStateBytes: number } {
  let perTokenFp16 = 0;
  let fixedStateBytes = 0;
  for (const c of layout.components) {
    if (c.scope === 'per_token' && c.elements_per_token_per_layer !== null) {
      perTokenFp16 += c.layers * c.elements_per_token_per_layer * 2;
    } else if (c.scope === 'per_checkpoint_block' && c.bytes_per_checkpoint_fixed !== null) {
      fixedStateBytes += c.bytes_per_checkpoint_fixed;
    }
  }
  return {
    blockBytes: perTokenFp16 * layout.default_block_size,
    fixedStateBytes,
  };
}

export class KvWorkbenchClient {
  constructor(readonly instanceId: string, private readonly fetcher?: typeof fetch) {}

  private async req<T>(
    method: 'GET' | 'POST',
    subpath: string,
    options: { query?: Record<string, string | number | undefined>; body?: unknown; signal?: AbortSignal } = {},
  ): Promise<T> {
    const headers = new Headers({
      Accept: 'application/json',
      'X-TokenScope-Instance-Id': this.instanceId,
    });
    if (options.body !== undefined) headers.set('Content-Type', 'application/json');
    const url = apiPath(`/monitoring/kv-workbench${subpath}`, options.query);
    const init: RequestInit = {
      method,
      headers,
      credentials: 'same-origin',
      redirect: 'error',
      ...(options.body !== undefined ? { body: JSON.stringify(options.body) } : {}),
      ...(options.signal ? { signal: options.signal } : {}),
    };
    const resp = await (this.fetcher ? this.fetcher(url, init) : globalThis.fetch(url, init));
    const text = await resp.text();
    const payload = text ? (JSON.parse(text) as Record<string, unknown>) : {};
    if (!resp.ok) {
      const err = (payload.error ?? {}) as { code?: string; message?: string };
      const code = typeof err.code === 'string' ? err.code : 'REQUEST_FAILED';
      const msg = typeof err.message === 'string' ? err.message : `HTTP ${resp.status}`;
      if (resp.status === 409 && code === 'SERVICE_INSTANCE_CHANGED' && typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('tokenscope-instance-changed'));
      }
      throw new ApiError(resp.status, code, msg);
    }
    return payload as T;
  }

  layouts(signal?: AbortSignal) {
    return this.req<LayoutMatrixResponse>('GET', '/layouts', signal ? { signal } : {});
  }
  catalog(offset = 0, limit = 100, signal?: AbortSignal) {
    return this.req<CatalogPage>('GET', '/catalog', { query: { offset, limit }, ...(signal ? { signal } : {}) });
  }
  submitScopePlan(body: Record<string, unknown>) {
    return this.req<ScopePlanReceipt>('POST', '/scope-plans', { body });
  }
  getScopePlan(planId: string, signal?: AbortSignal) {
    return this.req<ScopePlanReceipt>('GET', `/scope-plans/${encodeURIComponent(planId)}`, signal ? { signal } : {});
  }
  submitAnalysis(body: Record<string, unknown>) {
    return this.req<AnalysisReceipt>('POST', '/analyses', { body });
  }
  getAnalysis(analysisId: string, signal?: AbortSignal) {
    return this.req<AnalysisReceipt>('GET', `/analyses/${encodeURIComponent(analysisId)}`, signal ? { signal } : {});
  }
  getAnalysisData(analysisId: string, instanceUuid: string, signal?: AbortSignal) {
    return this.req<AnalysisDataView>(
      'GET',
      `/analyses/${encodeURIComponent(analysisId)}/instances/${encodeURIComponent(instanceUuid)}/data`,
      signal ? { signal } : {},
    );
  }
  getAppidProfiles(analysisId: string, instanceUuid: string, signal?: AbortSignal) {
    return this.req<AppidProfilePage>(
      'GET',
      `/analyses/${encodeURIComponent(analysisId)}/instances/${encodeURIComponent(instanceUuid)}/appids`,
      signal ? { signal } : {},
    );
  }
  getHotspots(
    analysisId: string,
    instanceUuid: string,
    query: { appid?: string; sort?: 'reuse' | 'tokens' | 'credited_tokens'; offset?: number; limit?: number } = {},
    signal?: AbortSignal,
  ) {
    return this.req<HotspotPage>(
      'GET',
      `/analyses/${encodeURIComponent(analysisId)}/instances/${encodeURIComponent(instanceUuid)}/hotspots`,
      { query, ...(signal ? { signal } : {}) },
    );
  }
  getHotspotDetail(analysisId: string, instanceUuid: string, hotspotId: string, signal?: AbortSignal) {
    return this.req<HotspotDetail>(
      'GET',
      `/analyses/${encodeURIComponent(analysisId)}/instances/${encodeURIComponent(instanceUuid)}/hotspots/${encodeURIComponent(hotspotId)}`,
      signal ? { signal } : {},
    );
  }
  submitComparison(body: Record<string, unknown>) {
    return this.req<ComparisonReceipt>('POST', '/comparisons', { body });
  }
  getComparison(comparisonId: string, signal?: AbortSignal) {
    return this.req<ComparisonReceipt>(
      'GET',
      `/comparisons/${encodeURIComponent(comparisonId)}`,
      signal ? { signal } : {},
    );
  }
  getComparisonResults(comparisonId: string, signal?: AbortSignal) {
    return this.req<ComparisonResults>(
      'GET',
      `/comparisons/${encodeURIComponent(comparisonId)}/results`,
      signal ? { signal } : {},
    );
  }
  getLatestComparison(
    analysisId: string,
    instanceUuid: string,
    comparisonKind: ComparisonKind,
    signal?: AbortSignal,
  ) {
    return this.req<ComparisonResults>(
      'GET',
      `/analyses/${encodeURIComponent(analysisId)}/instances/${encodeURIComponent(instanceUuid)}/comparisons/latest`,
      { query: { comparison_kind: comparisonKind }, ...(signal ? { signal } : {}) },
    );
  }
  exportComparisonUrl(comparisonId: string) {
    return apiPath(`/monitoring/kv-workbench/comparisons/${encodeURIComponent(comparisonId)}/export`);
  }
}
