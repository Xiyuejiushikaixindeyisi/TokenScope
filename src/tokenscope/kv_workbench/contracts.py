"""Strict KV-S0 1.0.0 domain and API contracts (extra='forbid', UInt strings)."""

from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tokenscope.domain import ModelId
from tokenscope.kv_workbench import KV_WORKBENCH_SCHEMA_VERSION, SELECTION_POLICY_VERSION

NonEmptyText = Annotated[str, Field(min_length=1, max_length=512)]
SubmissionKey = Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{1,128}$")]
UInt = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)$")]
PositiveIntText = Annotated[str, Field(pattern=r"^[1-9][0-9]*$")]
DecimalText = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)(\.[0-9]+)?$")]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
FiniteRate = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]

Precision = Literal["fp16", "fp8", "int8", "int4"]
JobState = Literal["queued", "running", "completed", "failed", "interrupted"]
OutlierStatus = Literal["none", "found", "insufficient_evidence"]
LayoutStatus = Literal["verified_payload", "conditional_estimate", "unavailable"]
ComparisonKind = Literal[
    "eviction", "retention_auto", "retention_appid_priority", "retention_hard_ttl"
]
PolicyId = Literal[
    "lru_leaf_v1",
    "fifo_leaf_v1",
    "lfu_leaf_v1",
    "s3fifo_prefix_v1",
    "freq_admit_lru_v1",
    "retention_appid_priority_v1",
    "hard_ttl_lru_v1",
]
ValidationMode = Literal["full_2h_offline", "split_h1_to_h2_online"]
TrafficArchetype = Literal[
    "high_freq_short_interval",
    "long_span_template",
    "medium_long_multi_turn",
    "long_context_workflow",
    "high_one_shot_cold",
    "unclassified",
]


class KvDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ErrorDetail(KvDTO):
    code: NonEmptyText
    message: NonEmptyText


class ErrorEnvelope(KvDTO):
    error: ErrorDetail


class MaRunFull2hSource(KvDTO):
    source_kind: Literal["ma_run_full_2h"] = "ma_run_full_2h"
    ma_run_id: NonEmptyText
    expected_manifest_sha256: Sha256 | None = None


class MaFile2hSource(KvDTO):
    source_kind: Literal["ma_file_2h"] = "ma_file_2h"
    file_ref: NonEmptyText
    model_id: ModelId
    model_standard_name: NonEmptyText
    window_start_utc: NonEmptyText
    window_end_utc: NonEmptyText


SourceSpec = Annotated[MaRunFull2hSource | MaFile2hSource, Field(discriminator="source_kind")]


class ScopePlanSubmit(KvDTO):
    submission_key: SubmissionKey
    source: SourceSpec
    selection_seed: NonEmptyText
    selection_policy_version: Literal["conservative-mad-v1"] = SELECTION_POLICY_VERSION


class CohortIdentity(KvDTO):
    model_id: ModelId
    model_standard_name: NonEmptyText
    spec_evidence: Literal["reported_spec_only", "deployment_verified"] = "reported_spec_only"


class UuidTrafficSummary(KvDTO):
    instance_uuid: NonEmptyText
    assigned_requests: UInt
    prompt_valid_requests: UInt
    real_valid_requests: UInt
    candidate_requests: UInt
    requests_per_second: Annotated[float, Field(ge=0.0, allow_inf_nan=False)]
    input_tokens_per_second: Annotated[float, Field(ge=0.0, allow_inf_nan=False)] | None
    output_tokens_per_second: Annotated[float, Field(ge=0.0, allow_inf_nan=False)] | None
    mean_prompt_tokens: Annotated[float, Field(ge=0.0, allow_inf_nan=False)] | None
    is_representative: bool = False
    is_outlier: bool = False
    outlier_reasons: list[str] = Field(default_factory=list)


class ScopePlanReceipt(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    plan_id: NonEmptyText
    plan_manifest_sha256: Sha256 | None = None
    submission_key: NonEmptyText
    reused: bool = False
    state: JobState
    window_coverage: Literal["full_2h", "partial_1h", "custom"]
    window_start_utc: NonEmptyText
    window_end_utc: NonEmptyText
    window_seconds: PositiveIntText
    cohort_identity: CohortIdentity
    outlier_status: OutlierStatus
    representative_uuid: NonEmptyText | None = None
    outlier_uuids: list[NonEmptyText] = Field(default_factory=list, max_length=2)
    selected_uuids: list[NonEmptyText] = Field(default_factory=list, max_length=3)
    uuid_summaries: list[UuidTrafficSummary] = Field(default_factory=list)
    error_code: NonEmptyText | None = None
    error_detail: NonEmptyText | None = None


class AnalysisSubmit(KvDTO):
    submission_key: SubmissionKey
    plan_id: NonEmptyText
    plan_manifest_sha256: Sha256


class AnalysisReceipt(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    analysis_id: NonEmptyText
    submission_key: NonEmptyText
    plan_id: NonEmptyText
    reused: bool = False
    state: JobState
    availability: Literal["available", "no_eligible_requests", "pending", "failed"] = "pending"
    facts_digest: Sha256 | None = None
    manifest_sha256: Sha256 | None = None
    catalog_revision: UInt | None = None
    selected_uuids: list[NonEmptyText] = Field(default_factory=list)
    completed_units: UInt = "0"
    total_units: UInt = "0"
    error_code: NonEmptyText | None = None
    error_detail: NonEmptyText | None = None


class CatalogEntry(KvDTO):
    analysis_id: NonEmptyText
    plan_id: NonEmptyText
    model_id: ModelId
    model_standard_name: NonEmptyText
    window_coverage: Literal["full_2h", "partial_1h", "custom"]
    window_start_utc: NonEmptyText
    window_end_utc: NonEmptyText
    selected_uuids: list[NonEmptyText]
    facts_digest: Sha256
    manifest_sha256: Sha256


class CatalogPage(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    catalog_revision: UInt
    total: UInt
    next_offset: UInt | None = None
    entries: list[CatalogEntry]


class CdfPoint(KvDTO):
    x_ns: UInt
    cumulative_count: UInt
    total_count: UInt
    cumulative_ratio: FiniteRate


class CdfDistribution(KvDTO):
    kind: Literal["reuse_interval", "active_span"]
    total_count: UInt
    zero_count: UInt
    one_shot_excluded_count: UInt = "0"
    p50_ns: UInt | None = None
    p90_ns: UInt | None = None
    p95_ns: UInt | None = None
    display_downsampled: bool = False
    points: list[CdfPoint]


class QualitySummary(KvDTO):
    records_read: UInt
    outside_selection_count: UInt
    outside_handle_count: UInt
    set_a_assigned: UInt
    set_p_prompt_valid: UInt
    set_r_real_valid: UInt
    set_e_encoded: UInt
    set_q_paired: UInt
    duplicate_hash_rows: UInt
    reasons: dict[str, UInt]


class AnalysisDataView(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    analysis_id: NonEmptyText
    facts_digest: Sha256
    instance_uuid: NonEmptyText
    model_id: ModelId
    model_standard_name: NonEmptyText
    window_coverage: Literal["full_2h", "partial_1h", "custom"]
    window_start_utc: NonEmptyText
    window_end_utc: NonEmptyText
    window_seconds: PositiveIntText
    effective_block_size: PositiveIntText
    mtp: bool
    layout_id: NonEmptyText
    layout_status: LayoutStatus
    request_count_e: UInt
    total_local_input_tokens: UInt
    total_output_tokens: UInt
    mean_local_input_tokens: Annotated[float, Field(ge=0.0, allow_inf_nan=False)] | None
    ideal_hit_tokens: UInt
    ideal_hit_rate: FiniteRate | None
    real_hit_tokens: UInt
    real_input_tokens: UInt
    real_hit_rate: FiniteRate | None
    paired_real_hit_rate: FiniteRate | None
    paired_ideal_hit_rate: FiniteRate | None
    unique_block_count: UInt
    one_shot_block_count: UInt
    one_shot_block_ratio: FiniteRate | None
    reused_block_count: UInt | None = None
    working_set_bytes_hot: UInt | None = None
    working_set_bytes_full: UInt | None = None
    working_set_gb_hot: DecimalText | None = None
    working_set_gb_full: DecimalText | None = None
    reuse_interval_cdf: CdfDistribution
    active_span_cdf: CdfDistribution
    quality: QualitySummary


class AppidProfileRow(KvDTO):
    appid: NonEmptyText
    request_count: UInt
    request_share: FiniteRate | None
    input_tokens: UInt
    ideal_hit_tokens: UInt
    ideal_hit_rate: FiniteRate | None
    unique_block_count: UInt
    one_shot_block_count: UInt
    one_shot_block_ratio: FiniteRate | None
    hotspot_chain_count: UInt
    hotspot_working_set_blocks: UInt
    reuse_interval_p50_ns: UInt | None = None
    reuse_interval_p90_ns: UInt | None = None
    active_span_p50_ns: UInt | None = None
    active_span_p90_ns: UInt | None = None
    traffic_archetype: TrafficArchetype


class AppidProfilePage(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    analysis_id: NonEmptyText
    instance_uuid: NonEmptyText
    total_requests: UInt
    total_input_tokens: UInt
    rows: list[AppidProfileRow]


class HotspotRow(KvDTO):
    hotspot_id: NonEmptyText
    prefix_digest: Sha256
    primary_appid: NonEmptyText
    appid_counts: dict[str, UInt]
    full_prefix_blocks: PositiveIntText
    full_prefix_tokens: PositiveIntText
    incremental_blocks: PositiveIntText
    request_access_count: PositiveIntText
    reuse_count: PositiveIntText
    ideal_credited_tokens: UInt
    reuse_interval_p90_ns: UInt | None = None
    label: NonEmptyText
    example_source_role: Literal["pre", "now", "single"]
    example_source_record_index: PositiveIntText
    example_hash_id: NonEmptyText


class HotspotPage(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    analysis_id: NonEmptyText
    instance_uuid: NonEmptyText
    appid_filter: NonEmptyText | None = None
    sort: Literal["reuse", "tokens", "credited_tokens"]
    total: UInt
    next_offset: UInt | None = None
    total_credited_tokens_all_chains: UInt
    rows: list[HotspotRow]


class HotspotTrendBin(KvDTO):
    bin_index: Annotated[int, Field(ge=0, lt=24)]
    start_ns: UInt
    end_ns: UInt
    access_count: UInt
    reuse_count: UInt


class HotspotDetail(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    analysis_id: NonEmptyText
    instance_uuid: NonEmptyText
    hotspot: HotspotRow
    raw_request_excerpt: str
    raw_request_truncated: bool
    rendered_prefix_excerpt: str | None = None
    rendered_prefix_truncated: bool = False
    trend_bins: list[HotspotTrendBin]


class AppidRetentionRule(KvDTO):
    appid: NonEmptyText
    tier: Literal["high", "normal", "bypass"]
    protection_duration_ns: UInt = "0"
    refresh_mode: Literal["sliding", "fixed"] = "sliding"


class TierBudgetSpec(KvDTO):
    tier: Literal["L1_HBM", "L2_DRAM", "L3_SSD"]
    capacity_gb: DecimalText
    precision: Precision


class ComparisonSubmit(KvDTO):
    submission_key: SubmissionKey
    analysis_id: NonEmptyText
    facts_digest: Sha256
    instance_uuid: NonEmptyText
    comparison_kind: ComparisonKind
    layout_id: NonEmptyText
    precisions: list[Precision] = Field(min_length=1, max_length=4)
    capacities_gb: list[DecimalText] = Field(min_length=1, max_length=16)
    policies: list[PolicyId] | None = None
    validation_mode: ValidationMode = "full_2h_offline"
    protection_cap_ratio: Annotated[float, Field(ge=0.1, le=0.8, allow_inf_nan=False)] = 0.5
    appid_rules: list[AppidRetentionRule] = Field(default_factory=list)
    hard_ttl_durations_ns: list[PositiveIntText] = Field(default_factory=list)
    hard_ttl_mode: Literal["sliding", "fixed"] = "sliding"
    tier_budgets: list[TierBudgetSpec] | None = None
    write_policy: (
        Literal["write_through", "write_through_selective", "write_back", "creation_time_placement"]
        | None
    ) = None

    @model_validator(mode="after")
    def validate_combinations(self) -> Self:
        if len(set(self.precisions)) != len(self.precisions):
            raise ValueError("precisions must be unique")
        if self.comparison_kind == "retention_hard_ttl" and not self.hard_ttl_durations_ns:
            raise ValueError("hard_ttl_durations_ns required for retention_hard_ttl")
        return self


class ComparisonReceipt(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    comparison_id: NonEmptyText
    submission_key: NonEmptyText
    analysis_id: NonEmptyText
    instance_uuid: NonEmptyText
    comparison_kind: ComparisonKind
    reused: bool = False
    state: JobState
    completed_points: UInt = "0"
    total_points: UInt = "0"
    manifest_sha256: Sha256 | None = None
    error_code: NonEmptyText | None = None
    error_detail: NonEmptyText | None = None


class AppidBreakdownRow(KvDTO):
    appid: NonEmptyText
    tier: Literal["high", "normal", "bypass"]
    protection_duration_ns: UInt
    input_tokens: UInt
    baseline_hit_tokens: UInt
    candidate_hit_tokens: UInt
    baseline_hit_rate: FiniteRate | None
    candidate_hit_rate: FiniteRate | None
    delta_pp: Annotated[float, Field(allow_inf_nan=False)] | None
    protected_blocks_peak: UInt


class TieredTrafficStats(KvDTO):
    l1_hit_tokens: UInt
    l2_hit_tokens: UInt
    l3_hit_tokens: UInt
    l1_to_l2_evict_bytes: UInt
    l2_to_l3_write_bytes: UInt
    l3_to_l1_read_bytes: UInt


class ComparisonPoint(KvDTO):
    scope_id: NonEmptyText
    facts_digest: Sha256
    policy_id: NonEmptyText
    policy_version: NonEmptyText
    validation_mode: ValidationMode
    layout_id: NonEmptyText
    precision: Precision
    capacity_gb: DecimalText
    capacity_bytes: UInt
    charged_block_capacity: UInt
    input_tokens: UInt
    hit_tokens: UInt
    hit_rate: FiniteRate | None
    request_count: UInt
    unadmitted_blocks: UInt = "0"
    evicted_blocks: UInt | None = None
    evictions_per_request: Annotated[float, Field(ge=0.0, allow_inf_nan=False)] | None = None
    peak_resident_blocks: UInt | None = None
    saturated_at_capacity: bool = False
    status: Literal["computed", "unavailable", "failed"] = "computed"
    reason: NonEmptyText | None = None
    retention_parameters: dict[str, Any] | None = None
    appid_breakdown: list[AppidBreakdownRow] | None = None
    tiered_stats: TieredTrafficStats | None = None


class ComparisonResults(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    comparison_id: NonEmptyText
    analysis_id: NonEmptyText
    facts_digest: Sha256
    instance_uuid: NonEmptyText
    comparison_kind: ComparisonKind
    validation_mode: ValidationMode
    layout_id: NonEmptyText
    infinite_reference_hit_tokens: UInt
    infinite_reference_input_tokens: UInt
    infinite_reference_hit_rate: FiniteRate | None
    unique_block_count: UInt | None = None
    reused_block_count: UInt | None = None
    working_set_bytes_hot: UInt | None = None
    working_set_bytes_full: UInt | None = None
    working_set_gb_hot: DecimalText | None = None
    working_set_gb_full: DecimalText | None = None
    points: list[ComparisonPoint]


class LayoutComponent(KvDTO):
    name: NonEmptyText
    scope: Literal[
        "per_token",
        "per_token_optional_conditional",
        "per_token_conditional",
        "per_checkpoint_block",
        "per_checkpoint_block_optional_conditional",
    ]
    layers: int
    quantizable: bool
    elements_per_token_per_layer: int | None = None
    bytes_per_checkpoint_fixed: int | None = None
    fixed_dtype: str | None = None
    formula: str
    note: str | None = None


class KvLayoutSpec(KvDTO):
    model_id: str
    layout_id: NonEmptyText
    status: LayoutStatus
    reason_code: NonEmptyText | None = None
    default_block_size: int
    model_revision: str | None = None
    config_path: str | None = None
    config_sha256: Sha256 | None = None
    architecture: str | None = None
    layout_kind: str | None = None
    components: list[LayoutComponent] = Field(default_factory=list)
    include_draft_components: bool = False
    first_batch_target: bool = False
    caveat: str | None = None


class LayoutMatrixResponse(KvDTO):
    schema_version: Literal["kv-workbench-1.0.0"] = KV_WORKBENCH_SCHEMA_VERSION
    service_instance_id: NonEmptyText
    capacity_unit: Literal["decimal_gb_1e9_bytes"] = "decimal_gb_1e9_bytes"
    charge_scope: Literal["single_logical_instance_reusable_payload"] = (
        "single_logical_instance_reusable_payload"
    )
    layouts: list[KvLayoutSpec]
