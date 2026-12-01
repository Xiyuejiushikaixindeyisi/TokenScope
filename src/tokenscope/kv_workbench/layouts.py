"""Independent KV layout specs, exact Decimal GB-to-block conversion, and 8-model matrix."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from tokenscope.errors import TokenScopeError
from tokenscope.kv_workbench.contracts import KvLayoutSpec, LayoutComponent, Precision

DECIMAL_GB_BYTES = Decimal("1000000000")

PRECISION_NUMERATOR_DENOMINATOR: dict[Precision, tuple[int, int]] = {
    "fp16": (2, 1),
    "fp8": (1, 1),
    "int8": (1, 1),
    "int4": (1, 2),
}


@dataclass(frozen=True)
class BlockCapacityCalculation:
    layout_id: str
    precision: Precision
    capacity_gb: str
    capacity_bytes: int
    quantizable_bytes_per_block: int
    fixed_state_bytes_per_block: int
    charge_bytes_per_block: int
    charged_block_capacity: int
    estimated_token_capacity: int


def _build_default_layouts() -> tuple[KvLayoutSpec, ...]:
    return (
        KvLayoutSpec(
            model_id="GLM-5.3",
            layout_id="glm-5.3-mla-core-v1",
            status="verified_payload",
            default_block_size=128,
            model_revision="ba32f8c19c8738e2c57c71798c601d477a7bf844",
            config_path="models/glm53/ba32f8c19c8738e2c57c71798c601d477a7bf844/config.json",
            config_sha256="3ac72612095574542f7fff847ada8e59d9199dd8af44bdf625d7e02615572e69",
            architecture="GlmMoeDsaForCausalLM",
            layout_kind="mla_dsa",
            components=[
                LayoutComponent(
                    name="mla_kv_latent_and_rope",
                    scope="per_token",
                    layers=78,
                    quantizable=True,
                    elements_per_token_per_layer=576,
                    formula="78 * (kv_lora_rank=512 + qk_rope_head_dim=64) * bytes_per_element",
                ),
                LayoutComponent(
                    name="dsa_indexer_full_layers",
                    scope="per_token_optional_conditional",
                    layers=21,
                    quantizable=True,
                    elements_per_token_per_layer=128,
                    formula="21_full_indexer_layers * index_head_dim=128 * bytes_per_element",
                    note="57 remaining layers marked indexer_types=shared; excluded from core MLA.",
                ),
            ],
            first_batch_target=True,
        ),
        KvLayoutSpec(
            model_id="Qwen3.8-27B",
            layout_id="qwen3.8-27b-hybrid-v1",
            status="conditional_estimate",
            default_block_size=896,
            model_revision="37561816e66b5b9153b1b64c10968c18c1e6f4a0",
            config_path="models/qwen38-27b/37561816e66b5b9153b1b64c10968c18c1e6f4a0/config.json",
            config_sha256="191e0af232104ed8b65258cf3fb2b842e288008baca7633c11b82a1ac7203aab",
            architecture="Qwen3_5ForConditionalGeneration",
            layout_kind="hybrid_gqa_and_linear_ssm",
            components=[
                LayoutComponent(
                    name="full_attention_gqa_kv",
                    scope="per_token",
                    layers=16,
                    quantizable=True,
                    elements_per_token_per_layer=2048,
                    formula="16 * 2 * num_key_value_heads=4 * head_dim=256 * bytes_per_element",
                ),
                LayoutComponent(
                    name="linear_attention_ssm_state",
                    scope="per_checkpoint_block",
                    layers=48,
                    quantizable=False,
                    bytes_per_checkpoint_fixed=150_994_944,
                    fixed_dtype="float32",
                    formula="48 * 48 * 128 * 128 * 4",
                ),
                LayoutComponent(
                    name="linear_attention_conv_state",
                    scope="per_checkpoint_block",
                    layers=48,
                    quantizable=False,
                    bytes_per_checkpoint_fixed=2_949_120,
                    fixed_dtype="bfloat16",
                    formula="48 * 3 * (2*16*128 + 48*128) * 2",
                ),
            ],
            first_batch_target=True,
            caveat="B=896 confirmed from logs; linear FP32 state never scales with KV precision.",
        ),
        KvLayoutSpec(
            model_id="Qwen3.8-Flash-Next",
            layout_id="qwen3.8-flash-next-hybrid-v1",
            status="conditional_estimate",
            default_block_size=896,
            model_revision="812d96e10a0dd82b69d749e68693698cf6c36daa",
            config_path=(
                "models/qwen38-flash-next/812d96e10a0dd82b69d749e68693698cf6c36daa/config.json"
            ),
            config_sha256="889658f2508e8c61d409b02e70e0d78d8d4452ec65aaafbe129805d213d2e74b",
            architecture="Qwen4ExpForConditionalGeneration",
            layout_kind="hybrid_gqa_indexer_and_linear_ssm",
            components=[
                LayoutComponent(
                    name="full_attention_gqa_kv",
                    scope="per_token",
                    layers=12,
                    quantizable=True,
                    elements_per_token_per_layer=1024,
                    formula="12 * 2 * num_key_value_heads=2 * head_dim=256 * bytes_per_element",
                ),
                LayoutComponent(
                    name="linear_attention_ssm_state",
                    scope="per_checkpoint_block",
                    layers=36,
                    quantizable=False,
                    bytes_per_checkpoint_fixed=113_246_208,
                    fixed_dtype="float32",
                    formula="36 * 48 * 128 * 128 * 4",
                ),
            ],
            first_batch_target=False,
            caveat=(
                "Deployed service name and B=896 provisional; "
                "linear FP32 state non-quantizable."
            ),
        ),
        KvLayoutSpec(
            model_id="GLM-5.3-Flash",
            layout_id="glm-5.3-flash-hybrid-v1",
            status="conditional_estimate",
            default_block_size=640,
            model_revision="46a050bec13002ad29ee795c16e61cf4fa3c4a9c",
            config_path="models/glm53-flash/46a050bec13002ad29ee795c16e61cf4fa3c4a9c/config.json",
            config_sha256="bb8f01c42cb92a52ca72e65afb4d5bd8d11aef083cd210e8de25dfb904f23e9f",
            architecture="Glm5NextForConditionalGeneration",
            layout_kind="hybrid_mla_dsa_and_kda_linear",
            components=[
                LayoutComponent(
                    name="dsa_mla_kv_latent",
                    scope="per_token",
                    layers=11,
                    quantizable=True,
                    elements_per_token_per_layer=512,
                    formula="11 * kv_lora_rank=512 * bytes_per_element",
                ),
                LayoutComponent(
                    name="kda_linear_state",
                    scope="per_checkpoint_block",
                    layers=34,
                    quantizable=False,
                    bytes_per_checkpoint_fixed=142_606_336,
                    fixed_dtype="float32",
                    formula="34 * 64 * 128 * 128 * 4",
                ),
            ],
            first_batch_target=False,
            caveat="B=640 provisional; KDA FP32 state non-quantizable.",
        ),
        KvLayoutSpec(
            model_id="GLM-5.2",
            layout_id="glm-5.2-mla-core-v1",
            status="verified_payload",
            default_block_size=128,
            model_revision="cf457fa734ab149ffef225f80893eb38c6ff5cdc",
            config_path="models/glm52/cf457fa734ab149ffef225f80893eb38c6ff5cdc/config.json",
            config_sha256="185f93ee6d12548e16a847e279dc0c3c90b1524c970b0866b42fb545747d859a",
            architecture="GlmMoeDsaForCausalLM",
            layout_kind="mla_dsa",
            components=[
                LayoutComponent(
                    name="mla_kv_latent_and_rope",
                    scope="per_token",
                    layers=78,
                    quantizable=True,
                    elements_per_token_per_layer=576,
                    formula="78 * (kv_lora_rank=512 + qk_rope_head_dim=64) * bytes_per_element",
                ),
                LayoutComponent(
                    name="dsa_indexer_full_layers",
                    scope="per_token_optional_conditional",
                    layers=21,
                    quantizable=True,
                    elements_per_token_per_layer=128,
                    formula="21_full_indexer_layers * index_head_dim=128 * bytes_per_element",
                    note="57 remaining layers marked indexer_types=shared; excluded from core MLA.",
                ),
            ],
            first_batch_target=False,
        ),
        KvLayoutSpec(
            model_id="Qwen3.6-27B",
            layout_id="qwen3.6-27b-hybrid-v1",
            status="conditional_estimate",
            default_block_size=1536,
            model_revision="6a9e13bd6fc8f0983b9b99948120bc37f49c13e9",
            config_path="models/qwen36-27b/6a9e13bd6fc8f0983b9b99948120bc37f49c13e9/config.json",
            config_sha256="69db4eb7196bc8190813231b3018ca05d8c2e3abc7b1af19d55c157af44a9d9c",
            architecture="Qwen3_5ForConditionalGeneration",
            layout_kind="hybrid_gqa_and_linear_ssm",
            components=[
                LayoutComponent(
                    name="full_attention_gqa_kv",
                    scope="per_token",
                    layers=16,
                    quantizable=True,
                    elements_per_token_per_layer=2048,
                    formula="16 * 2 * num_key_value_heads=4 * head_dim=256 * bytes_per_element",
                ),
                LayoutComponent(
                    name="linear_attention_ssm_state",
                    scope="per_checkpoint_block",
                    layers=48,
                    quantizable=False,
                    bytes_per_checkpoint_fixed=150_994_944,
                    fixed_dtype="float32",
                    formula="48 * 48 * 128 * 128 * 4",
                ),
                LayoutComponent(
                    name="linear_attention_conv_state",
                    scope="per_checkpoint_block",
                    layers=48,
                    quantizable=False,
                    bytes_per_checkpoint_fixed=2_949_120,
                    fixed_dtype="bfloat16",
                    formula="48 * 3 * (2*16*128 + 48*128) * 2",
                ),
            ],
            first_batch_target=False,
            caveat="Architecture matches Qwen3.8-27B with B=1536; linear FP32 state never scales with KV precision.",
        ),
        KvLayoutSpec(
            model_id="DeepSeek-V4-Flash-0731",
            layout_id="deepseek-v4-flash-0731-compressed-v1",
            status="conditional_estimate",
            default_block_size=4096,
            model_revision="7872f01b1d1fe23eabc4c98b48bffcef5a386062",
            config_path=(
                "models/deepseek-v4-flash-0731/"
                "7872f01b1d1fe23eabc4c98b48bffcef5a386062/config.json"
            ),
            config_sha256="6c8f3d2d3b48707541b88f32f22ef3f0f8a6b57d8523281e2b8d3cdb0ae9a023",
            architecture="DeepseekV4ForCausalLM",
            layout_kind="compressed_sparse_and_swa",
            components=[
                LayoutComponent(
                    name="compress_kv_cache_r4",
                    scope="per_token",
                    layers=21,
                    quantizable=True,
                    elements_per_token_per_layer=128,
                    formula="21 * (head_dim=512 / r=4) * bytes_per_element",
                ),
                LayoutComponent(
                    name="compress_kv_cache_r128",
                    scope="per_token",
                    layers=20,
                    quantizable=True,
                    elements_per_token_per_layer=4,
                    formula="20 * (head_dim=512 / r=128) * bytes_per_element",
                ),
                LayoutComponent(
                    name="indexer_kv_cache",
                    scope="per_token",
                    layers=21,
                    quantizable=True,
                    elements_per_token_per_layer=32,
                    formula="21 * (index_head_dim=128 / r=4) * bytes_per_element",
                ),
                LayoutComponent(
                    name="sliding_window_kv_checkpoint",
                    scope="per_checkpoint_block_optional_conditional",
                    layers=43,
                    quantizable=False,
                    bytes_per_checkpoint_fixed=2_818_048,
                    fixed_dtype="float8",
                    formula="43 * sliding_window=128 * head_dim=512 * 1 (FP8)",
                    note="Optional per-block SWA checkpoint; omitted if serving engine recomputes last 128 tokens on prefix hit.",
                ),
            ],
            first_batch_target=False,
            caveat=(
                "Verified from official inference/model.py (43 layers, no cross-layer sharing): "
                "3,440 elems/tok growth payload; optional 2.82 MB FP8 SWA checkpoint excluded by default."
            ),
        ),
        KvLayoutSpec(
            model_id="DeepSeek-V4.1-Flash",
            layout_id="deepseek-v4.1-flash-shared-compressed-v1",
            status="conditional_estimate",
            default_block_size=128,
            model_revision="314113f8a7dadb388215396ba5fbee2c610a04d6",
            config_path=(
                "models/deepseek-v41-flash/"
                "314113f8a7dadb388215396ba5fbee2c610a04d6/config.json"
            ),
            config_sha256="8be45ce0476004a3f529fd896115a4a2e800a129ad2d3ec05b16050f52e21879",
            architecture="DeepseekV41ForCausalLM",
            layout_kind="cross_layer_shared_compressed_and_swa",
            components=[
                LayoutComponent(
                    name="compress_kv_cache_shared_sources",
                    scope="per_token",
                    layers=4,
                    quantizable=True,
                    elements_per_token_per_layer=320,
                    formula="(3 * 512/2 + 1 * 512/1) = 1,280 elems/tok across kv_source_layer_ids=[2,8,14,20]",
                ),
                LayoutComponent(
                    name="index_k_cache_shared_sources",
                    scope="per_token",
                    layers=4,
                    quantizable=True,
                    elements_per_token_per_layer=80,
                    formula="(3 * 128/2 + 1 * 128/1) = 320 elems/tok across kv_source_layer_ids=[2,8,14,20]",
                ),
                LayoutComponent(
                    name="sliding_window_kv_checkpoint",
                    scope="per_checkpoint_block_optional_conditional",
                    layers=40,
                    quantizable=False,
                    bytes_per_checkpoint_fixed=2_621_440,
                    fixed_dtype="float8",
                    formula="40 * sliding_window=128 * head_dim=512 * 1 (FP8)",
                    note="Optional per-block SWA checkpoint; included only if engine persists 40-layer SWA per prefix block.",
                ),
            ],
            first_batch_target=True,
            caveat=(
                "Verified from official inference/model.py (kv_source_layer_ids=[2,8,14,20], ratios [2,2,2,1]): "
                "不含每块 SWA 为 0.41 MB/blk (FP16) / 0.20 MB/blk (FP8)；"
                "若引擎每块持久化 FP8 SWA 则为 2.83–3.03 MB/blk。"
            ),
        ),
    )


DEFAULT_LAYOUTS: tuple[KvLayoutSpec, ...] = _build_default_layouts()
LAYOUT_BY_ID: dict[str, KvLayoutSpec] = {spec.layout_id: spec for spec in DEFAULT_LAYOUTS}
LAYOUT_BY_MODEL: dict[str, KvLayoutSpec] = {spec.model_id: spec for spec in DEFAULT_LAYOUTS}
LEGACY_LAYOUT_ID_ALIASES: dict[str, str] = {
    "glm-5.2-unavailable": "glm-5.2-mla-core-v1",
    "qwen3.6-27b-unavailable": "qwen3.6-27b-hybrid-v1",
    "deepseek-v4-flash-0731-unavailable": "deepseek-v4-flash-0731-compressed-v1",
    "deepseek-v4.1-flash-unavailable": "deepseek-v4.1-flash-shared-compressed-v1",
}


def list_layouts() -> list[KvLayoutSpec]:
    return list(DEFAULT_LAYOUTS)


def get_layout_for_model(model_id: str) -> KvLayoutSpec:
    spec = LAYOUT_BY_MODEL.get(model_id)
    if spec is None:
        raise TokenScopeError("INVALID_ARGUMENT", f"Unknown model layout: {model_id}", 422)
    return spec


def get_layout_by_id(
    layout_id: str,
    *,
    extra_layouts: dict[str, KvLayoutSpec] | None = None,
) -> KvLayoutSpec:
    if extra_layouts and layout_id in extra_layouts:
        return extra_layouts[layout_id]
    canonical_id = LEGACY_LAYOUT_ID_ALIASES.get(layout_id, layout_id)
    spec = LAYOUT_BY_ID.get(canonical_id)
    if spec is None:
        raise TokenScopeError("INVALID_ARGUMENT", f"Unknown layout_id: {layout_id}", 422)
    return spec


def compute_block_charge_bytes(
    layout: KvLayoutSpec,
    precision: Precision,
    effective_block_size: int,
    *,
    include_optional: bool = False,
) -> tuple[int, int, int]:
    """Return (quantizable_bytes_per_block, fixed_state_bytes_per_block, total_charge_bytes)."""
    if layout.status == "unavailable":
        reason = layout.reason_code or "MODEL_CONFIG_MISSING"
        raise TokenScopeError(
            "LAYOUT_UNAVAILABLE",
            f"Layout {layout.layout_id} unavailable ({reason}); GB curve cannot borrow DEMO GQA",
            422,
        )
    if effective_block_size <= 0:
        raise TokenScopeError("INVALID_ARGUMENT", "effective_block_size must be positive", 422)

    num, den = PRECISION_NUMERATOR_DENOMINATOR[precision]
    quantizable_elems_per_token = 0
    fixed_state_bytes_per_block = 0

    for comp in layout.components:
        if (
            comp.scope
            in ("per_token_optional_conditional", "per_checkpoint_block_optional_conditional")
            and not include_optional
        ):
            continue
        if comp.scope in ("per_token", "per_token_optional_conditional", "per_token_conditional"):
            elems = (comp.elements_per_token_per_layer or 0) * comp.layers
            if comp.quantizable:
                quantizable_elems_per_token += elems
            else:
                # Non-quantizable per-token component uses FP16/BF16 (2 bytes) unless specified
                fixed_state_bytes_per_block += elems * 2 * effective_block_size
        elif comp.scope in ("per_checkpoint_block", "per_checkpoint_block_optional_conditional"):
            fixed_state_bytes_per_block += comp.bytes_per_checkpoint_fixed or 0

    # Exact integer ceiling for packed INT4 elements inside a logical block
    total_quant_elems_per_block = quantizable_elems_per_token * effective_block_size
    quantizable_bytes_per_block = (total_quant_elems_per_block * num + den - 1) // den
    charge_bytes_per_block = quantizable_bytes_per_block + fixed_state_bytes_per_block
    if charge_bytes_per_block <= 0:
        raise TokenScopeError(
            "LAYOUT_UNAVAILABLE", f"Layout {layout.layout_id} has zero charge per block", 422
        )
    return quantizable_bytes_per_block, fixed_state_bytes_per_block, charge_bytes_per_block


def bytes_to_decimal_gb_text(num_bytes: int) -> str:
    """Format exact integer bytes as decimal GB string (1e9 bytes = 1 GB)."""
    gb = Decimal(num_bytes) / DECIMAL_GB_BYTES
    rounded = gb.quantize(Decimal("0.01"))
    if rounded == 0 and num_bytes > 0:
        rounded = gb.quantize(Decimal("0.0001"))
    text = format(rounded, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def compute_working_set_bytes(
    layout: KvLayoutSpec,
    precision: Precision,
    block_count: int,
    effective_block_size: int,
    *,
    include_optional: bool = False,
) -> tuple[int, str]:
    """Compute exact working set bytes and decimal GB string for `block_count` blocks."""
    _, _, charge_per_block = compute_block_charge_bytes(
        layout, precision, effective_block_size, include_optional=include_optional
    )
    total_bytes = max(0, block_count) * charge_per_block
    return total_bytes, bytes_to_decimal_gb_text(total_bytes)


def compute_block_capacity(
    layout: KvLayoutSpec,
    precision: Precision,
    capacity_gb: str,
    effective_block_size: int,
    *,
    include_optional: bool = False,
) -> BlockCapacityCalculation:
    quantizable_bytes_per_block, fixed_state_bytes_per_block, charge_bytes_per_block = (
        compute_block_charge_bytes(
            layout, precision, effective_block_size, include_optional=include_optional
        )
    )
    try:
        gb_dec = Decimal(capacity_gb)
    except InvalidOperation as exc:
        raise TokenScopeError("INVALID_ARGUMENT", "Invalid decimal capacity_gb", 422) from exc
    if gb_dec < 0:
        raise TokenScopeError("INVALID_ARGUMENT", "capacity_gb must be non-negative", 422)

    capacity_bytes = int(gb_dec * DECIMAL_GB_BYTES)
    charged_blocks = capacity_bytes // charge_bytes_per_block
    return BlockCapacityCalculation(
        layout_id=layout.layout_id,
        precision=precision,
        capacity_gb=capacity_gb,
        capacity_bytes=capacity_bytes,
        quantizable_bytes_per_block=quantizable_bytes_per_block,
        fixed_state_bytes_per_block=fixed_state_bytes_per_block,
        charge_bytes_per_block=charge_bytes_per_block,
        charged_block_capacity=charged_blocks,
        estimated_token_capacity=charged_blocks * effective_block_size,
    )
