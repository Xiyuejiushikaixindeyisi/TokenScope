"""Golden fixture verification for B3 basic eviction and B4 3-mode retention replay."""

import json
from pathlib import Path

import pytest

from tokenscope.errors import TokenScopeError
from tokenscope.kv_workbench.contracts import (
    AppidRetentionRule,
    ComparisonSubmit,
    TierBudgetSpec,
)
from tokenscope.kv_workbench.facts import ReplayRequestFact
from tokenscope.kv_workbench.layouts import get_layout_for_model
from tokenscope.kv_workbench.replay import (
    derive_online_appid_rules,
    expand_comparison_specs,
    replay_appid_priority,
    replay_basic_eviction,
    replay_freq_admit_lru,
    replay_hard_ttl_lru,
    replay_s3fifo_prefix,
    slice_requests_for_validation,
)

ROOT = Path(__file__).resolve().parents[3]
GOLDEN_PATH = ROOT / "docs/contracts/kv-workbench/golden-fixtures-1.0.0.json"


def _to_facts(raw_requests: list[dict]) -> tuple[list[ReplayRequestFact], dict[int, int | None]]:
    name_to_id: dict[str, int] = {}
    parent_map: dict[int, int | None] = {}
    facts: list[ReplayRequestFact] = []
    for r in raw_requests:
        bids: list[int] = []
        prev: int | None = None
        for bname in r["blocks"]:
            bid = name_to_id.get(bname)
            if bid is None:
                bid = len(name_to_id) + 1
                name_to_id[bname] = bid
                parent_map[bid] = prev
            bids.append(bid)
            prev = bid
        facts.append(
            ReplayRequestFact(
                seq=r["seq"],
                source_role="single",
                source_record_index=r["seq"],
                appid=r["appid"],
                handle_ns=r["handle_ns"],
                local_input_tokens=r["L"],
                block_ids=tuple(bids),
            )
        )
    return facts, parent_map


def test_golden_g02_g03_g04_basic_eviction() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in golden["cases"]}
    B = golden["block_size"]

    # G02: RX, RX at cap=2 and cap=1
    reqs2, pm2 = _to_facts(by_id["G02_basic_eviction_rx_cap2_and_cap1"]["requests"])
    r2_c2 = replay_basic_eviction(
        reqs2, pm2, cap_blocks=2, policy="lru_leaf_v1", block_size=B, mtp=False
    )
    assert (r2_c2.input_tokens, r2_c2.hit_tokens) == (18, 8)
    r2_c1 = replay_basic_eviction(
        reqs2, pm2, cap_blocks=1, policy="lru_leaf_v1", block_size=B, mtp=False
    )
    assert (r2_c1.input_tokens, r2_c1.hit_tokens, r2_c1.unadmitted_blocks) == (18, 4, 2)

    # G03: RX, RY, RX, RZ, RX cap=3
    reqs3, pm3 = _to_facts(by_id["G03_lru_lfu_fifo_divergence_cap3"]["requests"])
    for pol, exp_hit in [("lru_leaf_v1", 24), ("lfu_leaf_v1", 24), ("fifo_leaf_v1", 20)]:
        out = replay_basic_eviction(reqs3, pm3, cap_blocks=3, policy=pol, block_size=B, mtp=False)  # type: ignore[arg-type]
        assert out.input_tokens == 45
        assert out.hit_tokens == exp_hit

    # G04: exact block multiple L=8 + MTP deduction
    reqs4, pm4 = _to_facts(by_id["G04_last_token_and_mtp_deduction"]["requests"])
    out_nomtp = replay_basic_eviction(
        reqs4, pm4, cap_blocks=2, policy="lru_leaf_v1", block_size=B, mtp=False
    )
    out_mtp = replay_basic_eviction(
        reqs4, pm4, cap_blocks=2, policy="lru_leaf_v1", block_size=B, mtp=True
    )
    assert out_nomtp.hit_tokens == 4
    assert out_mtp.hit_tokens == 0


def test_golden_g05_s3fifo_and_freq_admit_scan_resistance() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    g5 = next(c for c in golden["cases"] if c["id"] == "G05_s3fifo_scan_resistance_vs_lru")
    reqs, pm = _to_facts(g5["requests"])

    lru = replay_basic_eviction(
        reqs, pm, cap_blocks=5, policy="lru_leaf_v1", block_size=4, mtp=False
    )
    s3 = replay_s3fifo_prefix(reqs, pm, cap_blocks=5, block_size=4, mtp=False, small_ratio=0.20)
    freq = replay_freq_admit_lru(reqs, pm, cap_blocks=5, block_size=4, mtp=False, trial_ratio=0.20)

    assert lru.hit_tokens == 8
    assert s3.hit_tokens == 16
    assert freq.hit_tokens == 16


def test_golden_g06_g07_appid_priority_demotion_vs_hard_ttl() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in golden["cases"]}

    # G06: Demotion keeps block hittable, hard TTL deletes it
    reqs6, pm6 = _to_facts(by_id["G06_appid_priority_demotion_vs_hard_ttl"]["requests"])
    demote = replay_appid_priority(
        reqs6,
        pm6,
        cap_blocks=4,
        rules=[
            AppidRetentionRule(
                appid="agent", tier="high", protection_duration_ns="100", refresh_mode="sliding"
            )
        ],
        protection_cap_ratio=0.5,
        block_size=4,
        mtp=False,
    )
    hard = replay_hard_ttl_lru(
        reqs6, pm6, cap_blocks=4, ttl_ns=100, mode="sliding", block_size=4, mtp=False
    )
    assert demote.hit_tokens == 8
    assert hard.hit_tokens == 0

    # G07: bypass + high protection + exact per-APPID conservation
    reqs7, pm7 = _to_facts(by_id["G05_s3fifo_scan_resistance_vs_lru"]["requests"])
    g7 = by_id["G07_appid_priority_bypass_and_breakdown_conservation"]
    rules7 = [
        AppidRetentionRule(
            appid=r["appid"],
            tier=r["tier"],
            protection_duration_ns=str(r["protection_duration_ns"]),
            refresh_mode=r["refresh_mode"],
        )
        for r in g7["rules"]
    ]
    out7 = replay_appid_priority(
        reqs7,
        pm7,
        cap_blocks=5,
        rules=rules7,
        protection_cap_ratio=0.5,
        block_size=4,
        mtp=False,
    )
    assert out7.input_tokens == 54
    assert out7.hit_tokens == 16
    assert out7.per_appid_input == {"hot": 27, "cold": 27}
    assert out7.per_appid_hit == {"hot": 16, "cold": 0}


def test_hard_ttl_fixed_mode_cascades_parent_expiry_to_descendants() -> None:
    # Request 1 writes R at t=0 (expires t=100); Request 2 extends R->X at t=60 (X expires t=160).
    # At t=120, fixed-TTL expires R (120 >= 100), so X cascades to preserve prefix closure!
    reqs, pm = _to_facts(
        [
            {"seq": 1, "appid": "a", "handle_ns": 0, "L": 5, "blocks": ["R"]},
            {"seq": 2, "appid": "a", "handle_ns": 60, "L": 9, "blocks": ["R", "RX"]},
            {"seq": 3, "appid": "a", "handle_ns": 120, "L": 9, "blocks": ["R", "RX"]},
        ]
    )
    out = replay_hard_ttl_lru(
        reqs, pm, cap_blocks=4, ttl_ns=100, mode="fixed", block_size=4, mtp=False
    )
    # Req 2 hits R (4 tokens); Req 3 hits 0 because R expired at 100 and RX cascaded!
    assert out.hit_tokens == 4


def test_online_h1_to_h2_split_has_zero_future_leakage() -> None:
    win_start = 0
    win_end = 7200 * 1_000_000_000
    h1_reqs = [
        {
            "seq": 1,
            "appid": "hot",
            "handle_ns": 100 * 1_000_000_000,
            "L": 9,
            "blocks": ["H1", "H2"],
        },
        {
            "seq": 2,
            "appid": "hot",
            "handle_ns": 150 * 1_000_000_000,
            "L": 9,
            "blocks": ["H1", "H2"],
        },
        {
            "seq": 3,
            "appid": "cold",
            "handle_ns": 200 * 1_000_000_000,
            "L": 9,
            "blocks": ["C1", "C2"],
        },
    ]
    h2_a = [
        {
            "seq": 4,
            "appid": "cold",
            "handle_ns": 4000 * 1_000_000_000,
            "L": 9,
            "blocks": ["C1", "C2"],
        }
    ]
    h2_b = [
        {
            "seq": 4,
            "appid": "cold",
            "handle_ns": 4000 * 1_000_000_000,
            "L": 9,
            "blocks": ["X1", "X2"],
        }
    ]

    facts_a, _ = _to_facts(h1_reqs + h2_a)
    facts_b, _ = _to_facts(h1_reqs + h2_b)
    disc_a, eval_a = slice_requests_for_validation(
        facts_a, "split_h1_to_h2_online", win_start, win_end
    )
    disc_b, eval_b = slice_requests_for_validation(
        facts_b, "split_h1_to_h2_online", win_start, win_end
    )

    rules_a = derive_online_appid_rules(disc_a)
    rules_b = derive_online_appid_rules(disc_b)
    assert rules_a == rules_b
    assert {r.appid: r.tier for r in rules_a} == {"hot": "high", "cold": "bypass"}
    assert len(eval_a) == 1 and len(eval_b) == 1


def test_v6_multi_tier_rejected_and_128_combo_cap_enforced() -> None:
    layout = get_layout_for_model("GLM-5.3")
    submit_v6 = ComparisonSubmit(
        submission_key="k-v6",
        analysis_id="kva-1",
        facts_digest="0" * 64,
        instance_uuid="u-1",
        comparison_kind="eviction",
        layout_id=layout.layout_id,
        precisions=["fp16"],
        capacities_gb=["32"],
        tier_budgets=[
            TierBudgetSpec(tier="L1_HBM", capacity_gb="32", precision="fp16"),
            TierBudgetSpec(tier="L2_DRAM", capacity_gb="128", precision="fp16"),
        ],
    )
    with pytest.raises(TokenScopeError) as exc:
        expand_comparison_specs(submit_v6, layout, 128)
    assert exc.value.code == "V6_TIERED_NOT_ENABLED"
    assert exc.value.http_status == 422

    # 4 precisions * 12 capacities * 3 policies = 144 > 128 -> rejected
    submit_big = ComparisonSubmit(
        submission_key="k-big",
        analysis_id="kva-1",
        facts_digest="0" * 64,
        instance_uuid="u-1",
        comparison_kind="eviction",
        layout_id=layout.layout_id,
        precisions=["fp16", "fp8", "int8", "int4"],
        capacities_gb=[str(2**i) for i in range(12)],
    )
    with pytest.raises(TokenScopeError) as exc2:
        expand_comparison_specs(submit_big, layout, 128)
    assert exc2.value.code == "INVALID_ARGUMENT"
    assert exc2.value.http_status == 422
