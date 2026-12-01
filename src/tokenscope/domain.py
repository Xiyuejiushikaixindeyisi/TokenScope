"""Versioned API/domain types. All token counts are input tokens unless named otherwise."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

PositiveInt = Annotated[int, Field(strict=True, gt=0)]
NonnegativeInt = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
ModelId = Literal[
    "GLM-5.2",
    "Qwen3.6-27B",
    "DeepSeek-V4-Flash-0731",
    "DeepSeek-V4.1-Flash",
    "GLM-5.3",
    "GLM-5.3-Flash",
    "Qwen3.8-27B",
    "Qwen3.8-Flash-Next",
]
DEEPSEEK_MODELS = frozenset({"DeepSeek-V4-Flash-0731", "DeepSeek-V4.1-Flash"})
CacheMode = Literal["full_block", "full_block_approximation", "qwen_hybrid", "deepseek_hybrid"]
RunStatus = Literal["queued", "running", "completed", "no_valid_rows", "failed", "interrupted"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ModelSettings(StrictModel):
    model_id: ModelId
    revision: PositiveInt = 1
    block_size: PositiveInt
    block_size_unit: Literal["simulation_input_tokens"] = "simulation_input_tokens"
    cp_world_size: PositiveInt = 1
    # Legacy payloads may omit mtp. Product defaults are explicit in DEFAULT_SETTINGS.
    mtp: Annotated[bool, Field(strict=True)] = True
    prefix_cache_enabled: Annotated[bool, Field(strict=True)] = True
    hybrid_enabled: Annotated[bool, Field(strict=True)] = False
    cache_mode: CacheMode
    model_aliases: tuple[str, ...] = ()
    encoding_profile: str = "default"

    @model_validator(mode="after")
    def check_mode_and_aliases(self) -> "ModelSettings":
        allowed = {
            "GLM-5.2": {"full_block"},
            "Qwen3.6-27B": {"full_block_approximation", "qwen_hybrid"},
            "DeepSeek-V4-Flash-0731": {"full_block_approximation", "deepseek_hybrid"},
            "DeepSeek-V4.1-Flash": {"full_block_approximation", "deepseek_hybrid"},
            "GLM-5.3": {"full_block"},
            "GLM-5.3-Flash": {"full_block_approximation"},
            "Qwen3.8-27B": {"full_block_approximation", "qwen_hybrid"},
            "Qwen3.8-Flash-Next": {"full_block_approximation", "qwen_hybrid"},
        }
        if self.cache_mode not in allowed[self.model_id]:
            raise ValueError("cache_mode does not belong to this model")
        if (
            self.model_id in {"GLM-5.3", "GLM-5.3-Flash"}
            and self.encoding_profile == "thinking_disabled"
        ):
            raise ValueError("This fixed GLM template does not support disabling thinking")
        if not self.encoding_profile.strip() or any(not a.strip() for a in self.model_aliases):
            raise ValueError("encoding profile and aliases must be nonempty")
        if len(set(self.model_aliases)) != len(self.model_aliases):
            raise ValueError("model aliases must be unique")
        return self

    @property
    def effective_block_size(self) -> int:
        return self.block_size * self.cp_world_size


class SettingsChanges(StrictModel):
    block_size: PositiveInt | None = None
    cp_world_size: PositiveInt | None = None
    mtp: Annotated[bool, Field(strict=True)] | None = None
    prefix_cache_enabled: Annotated[bool, Field(strict=True)] | None = None
    hybrid_enabled: Annotated[bool, Field(strict=True)] | None = None
    cache_mode: CacheMode | None = None
    model_aliases: tuple[str, ...] | None = None
    encoding_profile: str | None = None


class SettingsUpdate(StrictModel):
    expected_revision: PositiveInt
    changes: SettingsChanges


class Capability(StrictModel):
    executable: bool
    status: Literal["available", "disabled", "not_supported"]
    strategy: str
    simulation_semantics: Literal["full_block_rule", "chained_approximation"]


class ModelView(StrictModel):
    settings: ModelSettings
    capability: Capability


def capability(settings: ModelSettings) -> Capability:
    semantics: Literal["full_block_rule", "chained_approximation"] = (
        "full_block_rule"
        if settings.model_id in {"GLM-5.2", "GLM-5.3"}
        else "chained_approximation"
    )
    enhanced = settings.hybrid_enabled or settings.cache_mode.endswith("_hybrid")
    return Capability(
        executable=not enhanced,
        status="not_supported"
        if enhanced
        else ("available" if settings.prefix_cache_enabled else "disabled"),
        strategy=(
            "reserved_hybrid"
            if enhanced
            else ("full-block-mtp-v1" if settings.prefix_cache_enabled else "no-cache-v1")
        ),
        simulation_semantics=semantics,
    )


DEFAULT_SETTINGS: dict[str, ModelSettings] = {
    "GLM-5.2": ModelSettings(
        model_id="GLM-5.2",
        mtp=False,
        block_size=128,
        cache_mode="full_block",
        model_aliases=("glm-5.2", "GLM-V5.2", "GLM-V5.2-32K", "GLM-V5.2-64K", "GLM-V5.2-128K"),
    ),
    "Qwen3.6-27B": ModelSettings(
        model_id="Qwen3.6-27B",
        mtp=False,
        block_size=1536,
        cache_mode="full_block_approximation",
        model_aliases=(
            "Qwen3.6-27B",
            "Qwen-V3.6-27B",
            "Qwen-V3.6-27B-32K",
            "Qwen-V3.6-27B-64K",
            "Qwen-V3.6-27B-128K",
        ),
    ),
    "DeepSeek-V4-Flash-0731": ModelSettings(
        model_id="DeepSeek-V4-Flash-0731",
        mtp=False,
        block_size=4096,
        cache_mode="full_block_approximation",
        model_aliases=(
            "deepseek-v4-flash-0731",
            "DeepSeek-V4-Flash",
            "DeepSeek-V4-Flash-8K",
            "DeepSeek-V4-Flash-32K",
            "DeepSeek-V4-Flash-64K",
            "DeepSeek-V4-Flash-128K",
        ),
        encoding_profile="thinking_disabled",
    ),
    "DeepSeek-V4.1-Flash": ModelSettings(
        model_id="DeepSeek-V4.1-Flash",
        mtp=False,
        block_size=128,
        cache_mode="full_block_approximation",
        model_aliases=("deepseek-v4.1-flash", "DeepSeek-V4.1-Flash-1017-Core-200K"),
        encoding_profile="thinking_enabled",
    ),
    "GLM-5.3": ModelSettings(
        model_id="GLM-5.3",
        mtp=False,
        block_size=128,
        cache_mode="full_block",
        model_aliases=("glm-5.3", "GLM-V5.3"),
    ),
    "GLM-5.3-Flash": ModelSettings(
        model_id="GLM-5.3-Flash",
        mtp=False,
        block_size=640,
        cache_mode="full_block_approximation",
        model_aliases=("glm-5.3-flash", "GLM-V5.3-Flash"),
    ),
    "Qwen3.8-27B": ModelSettings(
        model_id="Qwen3.8-27B",
        mtp=False,
        block_size=896,
        cache_mode="full_block_approximation",
        model_aliases=("qwen3.8-27b", "Qwen-V3.8-27B", "Qwen-V3.8-27B-Core-200K"),
    ),
    "Qwen3.8-Flash-Next": ModelSettings(
        model_id="Qwen3.8-Flash-Next",
        mtp=False,
        block_size=896,
        cache_mode="full_block_approximation",
        model_aliases=("qwen3.8-flash-next", "Qwen-Flash-Next"),
    ),
}


class RunSubmission(StrictModel):
    submission_key: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{1,128}$")
    file_ref: str = Field(min_length=1)
    model_id: ModelId


def parameter_source(settings: ModelSettings) -> dict[str, Any] | None:
    """Lightweight provenance for new models; never retrofit historical results."""
    references = {
        "DeepSeek-V4-Flash-0731": (
            4096,
            "user-selected V4.1 default; historical 32 retained",
            False,
        ),
        "DeepSeek-V4.1-Flash": (128, "original_input_token_span; no compression multiplier", False),
        "GLM-5.3": (128, "ordinary path; CP1", False),
        "GLM-5.3-Flash": (640, "TP8; BF16 KV; FP32 state; reference layout without MTP", True),
        "Qwen3.8-27B": (
            896,
            "B896 confirmed by user from deployment logs on 2026-11-24; TP4; MTP off; "
            "full encoding/cache behavior not verified",
            False,
        ),
        "Qwen3.8-Flash-Next": (
            896,
            "TP4; BF16 KV/conv; FP32 state; reference layout without MTP; "
            "deployed service name unverified",
            True,
        ),
    }
    if settings.model_id not in references:
        return None
    block, condition, provisional = references[settings.model_id]
    return {
        "id": "v41-ds41-mtp-off-20261124"
        if settings.model_id == "DeepSeek-V4.1-Flash"
        else "v41-model-defaults-mtp-off-20261124",
        "reference_default_block_size": block,
        "condition": condition,
        "provisional": provisional,
        "applied_policy": "CP1 and MTP=false fresh-state defaults; optional one-block "
        "MTP deduction is an independent approximation",
        "deployment_verified": False,
        "block_size_overridden": settings.block_size != block,
        "cp_or_mtp_overridden": settings.cp_world_size != 1 or settings.mtp,
        "semantics": "single_block_chained_approximation",
    }


class Quality(StrictModel):
    records_read: NonnegativeInt = 0
    valid_requests: NonnegativeInt = 0
    skipped_rows: NonnegativeInt = 0
    duplicate_hash_id_rows: NonnegativeInt = 0

    @model_validator(mode="after")
    def conserve(self) -> "Quality":
        if self.records_read != self.valid_requests + self.skipped_rows:
            raise ValueError("quality counts do not conserve records")
        if self.duplicate_hash_id_rows > self.valid_requests:
            raise ValueError("duplicate rows are a subset of valid requests")
        return self


def check_model_mismatch_probe(
    probe_rows: int,
    mismatch_count: int,
    observed_models: dict[str, int],
    settings: ModelSettings,
    *,
    extra_aliases: tuple[str, ...] = (),
    threshold: float = 0.90,
) -> dict[str, Any] | None:
    """Return a structured early warning when >threshold of probed rows hit MODEL_MISMATCH."""
    if probe_rows <= 0:
        return None
    ratio = mismatch_count / probe_rows
    if ratio <= threshold:
        return None
    expected_aliases = list(dict.fromkeys([settings.model_id, *settings.model_aliases, *extra_aliases]))
    allowed = set(expected_aliases)
    top_observed = dict(
        sorted(observed_models.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    )
    unmatched_observed = [name for name in top_observed if name not in allowed]
    observed_summary = ", ".join(unmatched_observed[:5] or list(top_observed)[:5]) or "<unknown>"
    remediation_endpoint = f"PUT /monitoring/models/{settings.model_id}/settings"
    remediation_hint = (
        f"若确认同模型规格，请先 GET /monitoring/models/{settings.model_id}/settings "
        f"读取当前 revision 与已有 model_aliases，合并追加新别名后再 {remediation_endpoint}"
        "（避免全量覆盖误删旧别名）。"
    )
    return {
        "code": "HIGH_MODEL_MISMATCH_RATIO",
        "model_id": settings.model_id,
        "expected_aliases": expected_aliases,
        "probe_rows": probe_rows,
        "mismatch_count": mismatch_count,
        "mismatch_ratio": round(ratio, 6),
        "observed_models": top_observed,
        "unmatched_observed_models": unmatched_observed,
        "remediation_endpoint": remediation_endpoint,
        "remediation_hint": remediation_hint,
        "message": (
            f"High MODEL_MISMATCH ratio ({mismatch_count}/{probe_rows} = {ratio:.1%}) "
            f"for model_id={settings.model_id}; unmatched observed model names: {observed_summary}. "
            f"{remediation_hint}"
        ),
    }


class RunState(StrictModel):
    run_id: str
    file_ref: str
    model_id: ModelId
    status: RunStatus
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    settings: ModelSettings | None = None
    error_code: str | None = None
    snapshot: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
