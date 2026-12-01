"""Unit tests for KV-S0 8-model layout matrix, GB math, and conservative outlier selection."""

import hashlib
import json
from pathlib import Path

import pytest

from tokenscope.errors import TokenScopeError
from tokenscope.kv_workbench.contracts import KvLayoutSpec, UuidTrafficSummary
from tokenscope.kv_workbench.layouts import (
    DEFAULT_LAYOUTS,
    compute_block_capacity,
    compute_working_set_bytes,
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


def test_all_eight_models_unlocked_with_exact_v51_formulas_and_lockfile_sha256() -> None:
    lock = json.loads((ROOT / "env/encoding-assets.lock.json").read_text(encoding="utf-8"))
    lock_by_model = {item["model_id"]: item for item in lock["kv_layout_configs"]["files"]}
    assert len(lock_by_model) == 8

    for spec in DEFAULT_LAYOUTS:
        assert spec.status in ("verified_payload", "conditional_estimate")
        assert spec.config_path is not None
        assert spec.config_sha256 is not None
        cfg_file = ROOT / spec.config_path
        assert cfg_file.is_file()
        actual_sha = hashlib.sha256(cfg_file.read_bytes()).hexdigest()
        assert actual_sha == spec.config_sha256
        assert lock_by_model[spec.model_id]["sha256"] == spec.config_sha256
        assert lock_by_model[spec.model_id]["path"] == spec.config_path
        for prec in ("fp16", "fp8", "int8", "int4"):
            calc = compute_block_capacity(spec, prec, "256", spec.default_block_size)
            assert calc.charge_bytes_per_block > 0
            assert calc.charged_block_capacity > 0

    # DeepSeek-V4.1-Flash official inference/model.py formula & Huawei DS41 2h Data Reality Card
    ds41 = get_layout_for_model("DeepSeek-V4.1-Flash")
    assert ds41.status == "conditional_estimate"
    assert compute_block_capacity(ds41, "fp16", "64", 128).charge_bytes_per_block == 409_600
    assert compute_block_capacity(ds41, "fp8", "64", 128).charge_bytes_per_block == 204_800
    assert compute_block_capacity(ds41, "int4", "64", 128).charge_bytes_per_block == 102_400
    # Optional per-block 40-layer FP8 SWA checkpoint: 204,800 + 2,621,440 = 2,826,240 B
    assert (
        compute_block_capacity(ds41, "fp8", "512", 128, include_optional=True).charge_bytes_per_block
        == 2_826_240
    )
    _, hot_fp16 = compute_working_set_bytes(ds41, "fp16", 128_583, 128)
    _, full_fp16 = compute_working_set_bytes(ds41, "fp16", 173_730, 128)
    assert hot_fp16 == "52.67"
    assert full_fp16 == "71.16"
    _, hot_fp8 = compute_working_set_bytes(ds41, "fp8", 128_583, 128)
    _, full_fp8 = compute_working_set_bytes(ds41, "fp8", 173_730, 128)
    assert hot_fp8 == "26.33"
    assert full_fp8 == "35.58"
    _, hot_swa = compute_working_set_bytes(ds41, "fp8", 128_583, 128, include_optional=True)
    _, full_swa = compute_working_set_bytes(ds41, "fp8", 173_730, 128, include_optional=True)
    assert hot_swa == "363.41"
    assert full_swa == "491"

    # DeepSeek-V4-Flash-0731: 3,440 elems/tok * 4096 * 2 = 28,180,480 B (FP16)
    ds40 = get_layout_for_model("DeepSeek-V4-Flash-0731")
    assert compute_block_capacity(ds40, "fp16", "256", 4096).charge_bytes_per_block == 28_180_480
    # GLM-5.2 matches GLM-5.3 MLA core: 11,501,568 B/blk (FP16)
    glm52 = get_layout_for_model("GLM-5.2")
    assert glm52.status == "verified_payload"
    assert compute_block_capacity(glm52, "fp16", "64", 128).charge_bytes_per_block == 11_501_568
    # Qwen3.6-27B matches Qwen3.8-27B at B=1536: 100,663,296 + 153,944,064 = 254,607,360 B/blk
    q36 = get_layout_for_model("Qwen3.6-27B")
    assert compute_block_capacity(q36, "fp16", "512", 1536).charge_bytes_per_block == 254_607_360


def test_explicit_unavailable_layout_still_rejected_422() -> None:
    unavail = KvLayoutSpec(
        model_id="Synthetic-Missing",
        layout_id="synthetic-missing-unavailable",
        status="unavailable",
        reason_code="MODEL_CONFIG_MISSING",
        default_block_size=128,
    )
    with pytest.raises(TokenScopeError) as exc:
        compute_block_capacity(unavail, "fp16", "32", 128)
    assert exc.value.code == "LAYOUT_UNAVAILABLE"
    assert exc.value.http_status == 422


def test_selection_zero_division_guard_and_medoid_representative() -> None:
    # Edge case: mad == 0, med > 0, x == 0 previously triggered ZeroDivisionError at selection.py:101
    summaries = [
        UuidTrafficSummary(
            instance_uuid=f"uuid-{i:02d}",
            assigned_requests=str(0 if i == 5 else 7200),
            prompt_valid_requests=str(0 if i == 5 else 7200),
            real_valid_requests=str(0 if i == 5 else 7200),
            candidate_requests=str(0 if i == 5 else 7200),
            requests_per_second=0.0 if i == 5 else 1.0,
            input_tokens_per_second=0.0 if i == 5 else 2000.0,
            output_tokens_per_second=None,
            mean_prompt_tokens=0.0 if i == 5 else 2000.0,
        )
        for i in range(6)
    ]
    out = select_instances(summaries, selection_seed="zero-guard-seed")
    assert out.outlier_status == "found"
    assert "uuid-05" in out.outlier_uuids
    assert out.representative_uuid != "uuid-05"

    # Medoid selection: picks non-outlier instance closest to multi-dimensional median
    medoid_summaries = [
        UuidTrafficSummary(
            instance_uuid=uid,
            assigned_requests="1000",
            prompt_valid_requests="1000",
            real_valid_requests="1000",
            candidate_requests="1000",
            requests_per_second=rps,
            input_tokens_per_second=tps,
            output_tokens_per_second=None,
            mean_prompt_tokens=mpt,
        )
        for uid, rps, tps, mpt in [
            ("u-low", 1.0, 2000.0, 2000.0),
            ("u-mid-a", 1.2, 2400.0, 2000.0),
            ("u-center", 1.3, 2600.0, 2000.0),
            ("u-mid-b", 1.4, 2800.0, 2000.0),
            ("u-high", 1.6, 3200.0, 2000.0),
            ("u-outlier", 25.0, 90000.0, 12000.0),
        ]
    ]
    m_out = select_instances(medoid_summaries, selection_seed="any-seed")
    assert m_out.outlier_uuids == ["u-outlier"]
    assert m_out.representative_uuid == "u-center"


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
