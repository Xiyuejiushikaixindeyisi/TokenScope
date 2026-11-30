"""User monitoring 2.2.0 additive global ranking & quality provenance DTOs (D1 frozen)."""

from fractions import Fraction as PyFraction
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from tokenscope.user_monitoring.contracts import (
    DTO,
    DecimalText,
    Fraction,
    ModeBin,
    ModelId,
    PositiveIntText,
    Ratio,
    Text,
    UInt,
    Width,
)
from tokenscope.user_monitoring.discovery_contracts import Digest, Revision, TraceSource

Unsigned = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)$", max_length=20)]
Count = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)$", max_length=128)]

GLOBAL_SORT_FIELDS = (
    "mean_input_tokens",
    "request_count",
    "ideal_hit_rate",
    "total_ideal_compute_tokens",
    "typical_ideal_compute_tokens",
)
GlobalSort = Literal[
    "mean_input_tokens",
    "request_count",
    "ideal_hit_rate",
    "total_ideal_compute_tokens",
    "typical_ideal_compute_tokens",
]

LONG_LOW_SMALL_SAMPLE_NOTICE_THRESHOLD = 30


def evaluate_long_low(n: int, p: int, h: int) -> dict[str, Any]:
    """Exact integer recommendation check: N>0 && P>0 && P>10000*N && 2*H<P."""
    mean_gt_10000 = n > 0 and p > 10000 * n
    hit_lt_50pct = p > 0 and 2 * h < p
    return {
        "recommended": bool(n > 0 and p > 0 and mean_gt_10000 and hit_lt_50pct),
        "rule_version": "long-low-v1",
        "mean_gt_10000": mean_gt_10000,
        "hit_lt_50pct": hit_lt_50pct,
        "sample_count": str(n),
        "small_sample_notice": n < LONG_LOW_SMALL_SAMPLE_NOTICE_THRESHOLD,
    }


class GlobalRankQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    catalog_revision: Revision | None = None
    bin_width: Width = 5000
    appid_contains: Text | None = None
    common_name: Text | None = None
    model_id: ModelId | None = None
    long_low_recommended_only: bool = False
    sort: GlobalSort = "mean_input_tokens"
    direction: Literal["asc", "desc"] = "desc"
    mean_input_tokens_min: DecimalText | None = None
    mean_input_tokens_max: DecimalText | None = None
    request_count_min: Count | None = None
    request_count_max: Count | None = None
    ideal_hit_rate_min: DecimalText | None = None
    ideal_hit_rate_max: DecimalText | None = None
    total_ideal_compute_tokens_min: Count | None = None
    total_ideal_compute_tokens_max: Count | None = None
    typical_ideal_compute_tokens_min: DecimalText | None = None
    typical_ideal_compute_tokens_max: DecimalText | None = None
    offset: Unsigned = "0"
    limit: int = Field(default=20, ge=1, le=1000)

    @field_validator("bin_width", mode="before")
    @classmethod
    def parse_width(cls, value: Any) -> Any:
        return int(value) if value in ("1000", "2000", "5000") else value

    @model_validator(mode="after")
    def validate_bounds(self) -> Self:
        if int(self.offset) > 2**63 - 1:
            raise ValueError("Offset outside SQLite range")
        for name in GLOBAL_SORT_FIELDS:
            lo = getattr(self, name + "_min")
            hi = getattr(self, name + "_max")
            if lo is not None and hi is not None and PyFraction(lo) > PyFraction(hi):
                raise ValueError("Inverted range")
            if name == "ideal_hit_rate" and any(
                PyFraction(v) > 1 for v in (lo, hi) if v is not None
            ):
                raise ValueError("Ratio outside 0..1")
        return self


class LongLowRecommendation(DTO):
    recommended: bool
    rule_version: Literal["long-low-v1"] = "long-low-v1"
    mean_gt_10000: bool
    hit_lt_50pct: bool
    sample_count: UInt
    small_sample_notice: bool


class GlobalRankRow(DTO):
    source: TraceSource
    appid: Text
    registration_order: PositiveIntText
    is_default: Literal[True] = True
    history_run_count: PositiveIntText
    request_count: PositiveIntText
    total_prompt_tokens: UInt
    total_ideal_cached_tokens: UInt
    total_ideal_compute_tokens: UInt
    mean_input_tokens: Fraction | None
    ideal_hit_rate: Ratio | None
    ideal_hit_rate_exact: Fraction | None
    prompt_p90: UInt
    typical_compute_tokens: Fraction
    representative_bin: ModeBin
    tie_count: PositiveIntText
    long_low_recommendation: LongLowRecommendation

    @model_validator(mode="after")
    def validate_conservation(self) -> Self:
        n = int(self.request_count)
        p = int(self.total_prompt_tokens)
        h = int(self.total_ideal_cached_tokens)
        c = int(self.total_ideal_compute_tokens)
        if p != h + c:
            raise ValueError("P must equal H+C")
        if (p == 0) != (self.ideal_hit_rate is None):
            raise ValueError("zero denominator must be null")
        if (p == 0) != (self.ideal_hit_rate_exact is None):
            raise ValueError("zero exact denominator must be null")
        if self.mean_input_tokens is None:
            raise ValueError("positive request_count must have exact mean")
        if (
            self.mean_input_tokens.numerator != self.total_prompt_tokens
            or self.mean_input_tokens.denominator != self.request_count
        ):
            raise ValueError("mean_input_tokens must equal P/N")
        expected = evaluate_long_low(n, p, h)
        if self.long_low_recommendation.recommended != expected["recommended"]:
            raise ValueError("recommendation mismatch")
        return self


class ServiceCoverageSummary(DTO):
    common_name: Text
    model_id: ModelId
    default_group_count: UInt


class GlobalCatalogCoverage(DTO):
    status: Literal["complete", "partial_degraded"]
    published_user_runs: UInt
    default_group_count: UInt
    unbound_base_runs_count: UInt
    corrupted_or_pending_runs_count: UInt
    available_services: list[ServiceCoverageSummary]


class GlobalRankingPage(DTO):
    service_instance_id: Text
    contract_version: Literal["2.2.0"] = "2.2.0"
    catalog_revision: Revision
    default_policy: Literal["latest_registered_published_run_per_appid_model_service"] = (
        "latest_registered_published_run_per_appid_model_service"
    )
    bin_width: Width
    sort: GlobalSort
    direction: Literal["asc", "desc"]
    total: UInt
    next_offset: UInt | None
    coverage: GlobalCatalogCoverage
    rows: list[GlobalRankRow]


class RejectedByStage(DTO):
    csv: UInt | None
    syntax: UInt | None
    schema_stage: UInt | None = Field(alias="schema")
    encoding: UInt

    model_config = ConfigDict(extra="forbid", strict=True, populate_by_name=True)


class NormalizationProvenance(DTO):
    rule_version: Literal["leading-zero-v1"] | None
    repaired_fields: list[Literal["temperature", "top_p"]]
    syntax_repaired_leading_zero: UInt | None
    repaired_and_encoded: UInt | None
    repaired_then_rejected_schema: UInt | None
    repaired_then_rejected_encoding: UInt | None


class QualityProvenanceV2(DTO):
    service_instance_id: Text
    provenance_version: Literal["quality-provenance-2", "legacy_v1_compat"]
    scope: Literal["file", "appid"]
    base_run_id: Text
    user_run_id: Text | None
    index_revision: Digest | None
    appid: Text | None
    records_read: UInt | None
    encoded_valid: UInt
    skipped_rows: UInt | None
    duplicate_hash_id_rows: UInt
    unattributed_file_skips_in_file_scope: bool
    rejected_by_stage: RejectedByStage
    normalization: NormalizationProvenance
