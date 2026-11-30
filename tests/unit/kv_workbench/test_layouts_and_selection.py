"""Unit tests for KV-S0 8-model layout matrix, GB math, and conservative outlier selection."""

import hashlib
import json
from pathlib import Path

import pytest

from tokenscope.errors import TokenScopeError
from tokenscope.kv_workbench.contracts import UuidTrafficSummary
from tokenscope.kv_workbench.layouts import (
    DEFAULT_LAYOUTS,
    compute_block_capacity,
    get_layout_by_id,
    get_layout_for_model,
)
from tokenscope.kv_workbench.selection import select_instances

ROOT = Path(__file__).resolve().parents[3]
LAYOUT_CONTRACT = ROOT / "docs/contracts/kv-workbench/model-layouts-1.0.0.json"
GOLDEN_CONTRACT = ROOT / "docs/contracts/kv-workbench/golden-fixtures-1.0.0.json"


def test_eight_model_layouts_match_frozen_contract_and_local_configs() -> None:
    frozen = json.loads(LAYOUT_CONTRACT.read_text(encoding="utf-8"))
    assert len(DEFAULT_LAYOUTS) == 8
    frozen_by_model = {m["model_id"]: m for m in frozen["models"]}
    assert set(frozen_by_model) == {s.model_id for s in DEFAULT_LAYOUTS}

    for spec in DEFAULT_LAYOUTS:
        f = frozen_by_model[spec.model_id]
        assert spec.layout_id == f["layout_id"]
        assert spec.status == f["status"]
        assert spec.default_block_size == f["default_block_size"]
        if spec.config_path is not None:
            cfg_file = ROOT / spec.config_path
            assert cfg_file.is_file()
            assert hashlib.sha256(cfg_file.read_bytes()).hexdigest() == spec.config_sha256
            assert spec.config_sha256 == f["config_sha256"]


def test_glm53_mla_core_decimal_gb_and_precision_scaling() -> None:
    layout = get_layout_for_model("GLM-5.3")
    assert layout.status == "verified_payload"

    c_fp16 = compute_block_capacity(layout, "fp16", "32", 128)
    c_fp8 = compute_block_capacity(layout, "fp8", "32", 128)
    c_int8 = compute_block_capacity(layout, "int8", "32", 128)
    c_int4 = compute_block_capacity(layout, "int4", "32", 128)

    # 78 * (512 + 64) * 128 * 2 = 11,501,568 bytes/block
    assert c_fp16.charge_bytes_per_block == 11_501_568
    assert c_fp16.capacity_bytes == 32_000_000_000
    assert c_fp16.charged_block_capacity == 32_000_000_000 // 11_501_568
    assert c_fp8.charge_bytes_per_block == 5_750_784
    assert c_fp8.charged_block_capacity == c_int8.charged_block_capacity
    assert c_int4.charge_bytes_per_block == 2_875_392
    assert (
        c_int4.charged_block_capacity > c_fp8.charged_block_capacity > c_fp16.charged_block_capacity
    )


def test_qwen38_hybrid_fp32_state_does_not_scale_with_kv_precision() -> None:
    layout = get_layout_for_model("Qwen3.8-27B")
    assert layout.status == "conditional_estimate"

    c_fp16 = compute_block_capacity(layout, "fp16", "32", 896)
    c_int4 = compute_block_capacity(layout, "int4", "32", 896)

    # Full GQA scales by 4x (58,720,256 -> 14,680,064), fixed FP32+BF16 state stays 153,944,064
    assert c_fp16.quantizable_bytes_per_block == 58_720_256
    assert c_int4.quantizable_bytes_per_block == 14_680_064
    assert c_fp16.fixed_state_bytes_per_block == 150_994_944 + 2_949_120
    assert c_int4.fixed_state_bytes_per_block == c_fp16.fixed_state_bytes_per_block
    # Total charge is NOT 4x smaller because fixed FP32 SSM state dominates
    assert c_int4.charged_block_capacity < 2 * c_fp16.charged_block_capacity


@pytest.mark.parametrize(
    "model_id",
    ["GLM-5.2", "Qwen3.6-27B", "DeepSeek-V4-Flash-0731", "DeepSeek-V4.1-Flash"],
)
def test_unavailable_models_reject_gb_capacity_without_borrowing_demo_gqa(model_id: str) -> None:
    layout = get_layout_for_model(model_id)
    assert layout.status == "unavailable"
    assert layout.reason_code == "MODEL_CONFIG_MISSING"
    with pytest.raises(TokenScopeError) as exc:
        compute_block_capacity(layout, "fp16", "32", layout.default_block_size)
    assert exc.value.code == "LAYOUT_UNAVAILABLE"
    assert exc.value.http_status == 422


def test_unknown_layout_rejected() -> None:
    with pytest.raises(TokenScopeError) as exc:
        get_layout_by_id("nonexistent-layout")
    assert exc.value.code == "INVALID_ARGUMENT"


def test_conservative_outlier_golden_cases() -> None:
    golden = json.loads(GOLDEN_CONTRACT.read_text(encoding="utf-8"))
    g8 = next(c for c in golden["cases"] if c["id"] == "G08_conservative_outlier_policy_v1")

    for sub in g8["subcases"]:
        summaries = [
            UuidTrafficSummary(
                instance_uuid=f"uuid-{i:02d}",
                assigned_requests=str(int(rps * 7200)),
                prompt_valid_requests=str(int(rps * 7200)),
                real_valid_requests=str(int(rps * 7200)),
                candidate_requests=str(int(rps * 7200)),
                requests_per_second=rps,
                input_tokens_per_second=None,
                output_tokens_per_second=None,
                mean_prompt_tokens=None,
            )
            for i, rps in enumerate(sub["req_per_sec"])
        ]
        # Pick a seed that chooses uuid-00 so outlier detection on last index is cleanly observed
        out = select_instances(summaries, selection_seed="fixed-seed-v1")
        assert out.outlier_status == sub["expected_status"], sub["name"]
        expected_idxs = set(sub.get("expected_outliers_indices", sub.get("expected_outliers", [])))
        actual_flagged = {int(s.instance_uuid.split("-")[1]) for s in out.summaries if s.is_outlier}
        assert actual_flagged == expected_idxs, sub["name"]

        # Deterministic repeat draw must return exact same representative and selection
        out2 = select_instances(summaries, selection_seed="fixed-seed-v1")
        assert out2.representative_uuid == out.representative_uuid
        assert out2.selected_uuids == out.selected_uuids
