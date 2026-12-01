"""V5.1-B Red-Team Falsification, Scale Benchmark, and V5 (be1951b) State Compat Tests."""

from __future__ import annotations

import json
import random
import sqlite3
import time
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import pytest

from tokenscope.domain import DEFAULT_SETTINGS
from tokenscope.encoding.assets import AssetRegistry
from tokenscope.encoding.shards import TokenShardWriter
from tokenscope.kv_workbench.contracts import (
    AnalysisSubmit,
    AppidRetentionRule,
    ComparisonSubmit,
    MaRunFull2hSource,
    ScopePlanSubmit,
)
from tokenscope.kv_workbench.facts import ReplayRequestFact
from tokenscope.kv_workbench.layouts import get_layout_for_model
from tokenscope.kv_workbench.replay import (
    evaluate_comparison_point,
    expand_comparison_specs,
    replay_appid_priority,
    replay_basic_eviction,
    replay_freq_admit_lru,
    replay_hard_ttl_lru,
    replay_infinite_reference,
    replay_s3fifo_prefix,
)
from tokenscope.kv_workbench.service import KvWorkbenchService
from tokenscope.kv_workbench.storage import seal_artifact_dir
from tokenscope.monitoring.ma.contracts import Submit as MaSubmit
from tokenscope.monitoring.ma.ingest import connect as sqlite_connect
from tokenscope.monitoring.ma.ingest import initialize as ma_initialize
from tokenscope.monitoring.ma.pipeline import seal as seal_ma_run
from tokenscope.monitoring.pipeline import write_json
from tokenscope.monitoring.service import MonitoringService

ROOT = Path(__file__).resolve().parents[3]


def _naive_basic_eviction_reference(
    requests: list[ReplayRequestFact],
    parent_map: dict[int, int | None],
    *,
    cap_blocks: int,
    policy: Literal["lru_leaf_v1", "fifo_leaf_v1", "lfu_leaf_v1"],
    block_size: int,
    mtp: bool,
) -> tuple[int, int, int, dict[str, int]]:
    """Original O(R*L*C) naive linear scan oracle for bit-identity verification."""
    resident: dict[int, list[int]] = {}
    tick = 0
    total_hit = total_unadmitted = total_evicted = 0
    per_hit: Counter[str] = Counter()

    for req in requests:
        limit = max(req.local_input_tokens - 1, 0) // block_size
        matched = 0
        for b in req.block_ids[:limit]:
            if b in resident:
                matched += 1
            else:
                break
        hit = max(matched - int(mtp), 0) * block_size
        total_hit += hit
        per_hit[req.appid] += hit

        protected = set(req.block_ids[:matched])
        retained = list(req.block_ids[:matched])
        for b in req.block_ids[matched:]:
            if b in resident:
                protected.add(b)
                retained.append(b)
                continue
            if len(resident) >= cap_blocks:
                cc = {x: 0 for x in resident}
                for x in resident:
                    p = parent_map.get(x)
                    if p in cc:
                        cc[p] += 1
                cands = [x for x in resident if x not in protected and cc[x] == 0]
                if not cands:
                    total_unadmitted += len(req.block_ids) - len(retained)
                    break
                if policy == "lru_leaf_v1":
                    victim = min(cands, key=lambda x: (resident[x][0], x))
                elif policy == "fifo_leaf_v1":
                    victim = min(cands, key=lambda x: (resident[x][1], x))
                else:
                    victim = min(cands, key=lambda x: (resident[x][2], resident[x][0], x))
                del resident[victim]
                total_evicted += 1
            tick += 1
            resident[b] = [tick, tick, 0]
            protected.add(b)
            retained.append(b)

        for b in reversed(retained):
            tick += 1
            resident[b][0] = tick
            resident[b][2] += 1

    return total_hit, total_unadmitted, total_evicted, dict(per_hit)


def _make_fact(
    seq: int,
    appid: str,
    handle_ns: int,
    local_input_tokens: int,
    block_ids: tuple[int, ...],
) -> ReplayRequestFact:
    return ReplayRequestFact(
        seq=seq,
        source_role="pre",
        source_record_index=seq,
        appid=appid,
        handle_ns=handle_ns,
        local_input_tokens=local_input_tokens,
        block_ids=block_ids,
    )


def _build_random_branching_trace(
    seed: int = 20261201, num_reqs: int = 160
) -> tuple[list[ReplayRequestFact], dict[int, int | None]]:
    rng = random.Random(seed)
    parent_map: dict[int, int | None] = {}
    node_of: dict[tuple[int | None, int], int] = {}
    next_id = 1

    def intern_chain(labels: list[int]) -> tuple[int, ...]:
        nonlocal next_id
        parent: int | None = None
        ids: list[int] = []
        for lbl in labels:
            key = (parent, lbl)
            bid = node_of.get(key)
            if bid is None:
                bid = next_id
                next_id += 1
                node_of[key] = bid
                parent_map[bid] = parent
            ids.append(bid)
            parent = bid
        return tuple(ids)

    reqs: list[ReplayRequestFact] = []
    t0 = 1_763_978_400_000_000_000
    for i in range(num_reqs):
        kind = rng.choice(["hot_a", "hot_b", "cold"])
        if kind == "hot_a":
            chain = intern_chain([1, 2, 3, rng.randint(10, 14), rng.randint(100, 120)])
            appid = "agent-a"
        elif kind == "hot_b":
            chain = intern_chain([1, 2, 4, 5, rng.randint(20, 26)])
            appid = "agent-b"
        else:
            chain = intern_chain([9000 + i, 19000 + i, 29000 + i])
            appid = "scan-cold"
        reqs.append(
            _make_fact(
                seq=i + 1,
                appid=appid,
                handle_ns=t0 + i * 15_000_000_000,
                local_input_tokens=len(chain) * 128 + 32,
                block_ids=chain,
            )
        )
    return reqs, parent_map


def test_o_rl_log_c_matches_naive_oracle_bit_for_bit() -> None:
    reqs, parent_map = _build_random_branching_trace()
    for policy in ("lru_leaf_v1", "fifo_leaf_v1", "lfu_leaf_v1"):
        for cap in (3, 6, 12, 24, 60):
            expected_hit, expected_unadmitted, expected_evicted, expected_per_hit = (
                _naive_basic_eviction_reference(
                    reqs,
                    parent_map,
                    cap_blocks=cap,
                    policy=policy,
                    block_size=128,
                    mtp=False,
                )
            )
            got = replay_basic_eviction(
                reqs,
                parent_map,
                cap_blocks=cap,
                policy=policy,
                block_size=128,
                mtp=False,
            )
            assert got.hit_tokens == expected_hit, (policy, cap)
            assert got.unadmitted_blocks == expected_unadmitted, (policy, cap)
            assert got.evicted_blocks == expected_evicted, (policy, cap)
            assert got.per_appid_hit == expected_per_hit, (policy, cap)


def test_redteam_scale_benchmark_r20000_l100_c100000_under_5s() -> None:
    """Mandatory V5.1 red-team benchmark: R=20,000, L=100, C=100,000 must finish < 5s."""
    num_reqs = 20_000
    chain_len = 100
    cap_blocks = 100_000

    # Build 200 shared 80-block prefixes (=16,000 shared blocks) + unique 20-block tails
    # Total unique blocks = 16,000 + 20,000*20 = 416,000 > C=100,000 -> forces heavy evictions!
    parent_map: dict[int, int | None] = {}
    prefixes: list[list[int]] = []
    next_id = 1
    for _ in range(200):
        chain: list[int] = []
        p: int | None = None
        for _d in range(80):
            bid = next_id
            next_id += 1
            parent_map[bid] = p
            chain.append(bid)
            p = bid
        prefixes.append(chain)

    reqs: list[ReplayRequestFact] = []
    t0 = 1_763_978_400_000_000_000
    for i in range(num_reqs):
        base = prefixes[i % 200]
        tail: list[int] = []
        p = base[-1]
        for _d in range(chain_len - 80):
            bid = next_id
            next_id += 1
            parent_map[bid] = p
            tail.append(bid)
            p = bid
        reqs.append(
            _make_fact(
                seq=i + 1,
                appid="bench-app",
                handle_ns=t0 + i * 300_000_000,
                local_input_tokens=chain_len * 128 + 16,
                block_ids=tuple(base + tail),
            )
        )

    t_start = time.monotonic()
    outcome = replay_basic_eviction(
        reqs,
        parent_map,
        cap_blocks=cap_blocks,
        policy="lru_leaf_v1",
        block_size=128,
        mtp=False,
    )
    elapsed = time.monotonic() - t_start
    print(
        f"\n[REDTEAM_BENCH] R={num_reqs}, L={chain_len}, C={cap_blocks}: "
        f"elapsed={elapsed:.3f}s, hit_rate={outcome.hit_tokens / outcome.input_tokens:.4f}, "
        f"evicted={outcome.evicted_blocks}, peak={outcome.peak_resident_blocks}"
    )
    assert elapsed < 5.0, f"Replay took {elapsed:.3f}s (limit < 5.0s)"
    assert outcome.hit_tokens > 0
    assert outcome.evicted_blocks > 200_000
    assert outcome.peak_resident_blocks == cap_blocks


def test_split_h1_to_h2_warmup_and_root_to_leaf_promotion_and_saturation() -> None:
    # 1. H1 warmup -> H2 online evaluation eliminates H2 cold-start bias
    parent_map: dict[int, int | None] = {1: None, 2: 1, 3: 2, 4: 3, 10: None, 11: 10, 12: 11}
    t0 = 1_763_978_400_000_000_000
    h1 = [
        _make_fact(
            seq=1, appid="hot", handle_ns=t0 + 10_000_000_000, local_input_tokens=600, block_ids=(1, 2, 3, 4)
        ),
    ]
    h2 = [
        _make_fact(
            seq=2,
            appid="hot",
            handle_ns=t0 + 3610_000_000_000,
            local_input_tokens=600,
            block_ids=(1, 2, 3, 4),
        ),
    ]
    inf_warm = replay_infinite_reference(h2, block_size=128, mtp=False, warmup_requests=h1)
    lru_warm = replay_basic_eviction(
        h2, parent_map, cap_blocks=10, policy="lru_leaf_v1", block_size=128, mtp=False, warmup_requests=h1
    )
    assert inf_warm.hit_tokens == 4 * 128
    assert lru_warm.hit_tokens == 4 * 128

    # 2. Root-to-leaf promotion: with high_cap=2 on 4-block chain (1->2->3->4),
    # roots (1, 2) MUST be protected while leaves (3, 4) stay normal and can be evicted
    # by normal traffic without losing shared root prefix (1, 2)!
    rules = [
        AppidRetentionRule(
            appid="vip", tier="high", protection_duration_ns="3600000000000", refresh_mode="sliding"
        )
    ]
    reqs_r2l = [
        # VIP inserts 4-block chain 1->2->3->4; cap=4, high_cap=2 (0.5) -> blocks 1 & 2 get high!
        _make_fact(seq=1, appid="vip", handle_ns=t0, local_input_tokens=600, block_ids=(1, 2, 3, 4)),
        # Normal inserts 2 blocks (10->11), forcing 2 evictions -> evicts normal leaves 4 then 3, preserving high 1 & 2!
        _make_fact(
            seq=2, appid="norm", handle_ns=t0 + 10_000_000_000, local_input_tokens=300, block_ids=(10, 11)
        ),
        # VIP returns with shared prefix (1, 2): MUST hit both blocks (256 tokens)!
        _make_fact(
            seq=3, appid="vip", handle_ns=t0 + 20_000_000_000, local_input_tokens=300, block_ids=(1, 2)
        ),
    ]
    r2l_out = replay_appid_priority(
        reqs_r2l,
        parent_map,
        cap_blocks=4,
        rules=rules,
        protection_cap_ratio=0.5,
        block_size=128,
        mtp=False,
    )
    assert r2l_out.per_appid_hit["vip"] == 2 * 128

    # 3. Saturation short-circuit: C >= U_total sets saturated_at_capacity=True and evicted_blocks="0"
    layout = get_layout_for_model("DeepSeek-V4.1-Flash")
    sub = ComparisonSubmit(
        submission_key="sat-test",
        analysis_id="kva-test",
        facts_digest="0" * 64,
        instance_uuid="u-1",
        comparison_kind="eviction",
        layout_id=layout.layout_id,
        precisions=["fp16"],
        capacities_gb=["32", "512", "2048"],
        policies=["lru_leaf_v1"],
    )
    specs = expand_comparison_specs(sub, layout, 128)
    inf_all = replay_infinite_reference(reqs_r2l, block_size=128, mtp=False)
    memo: dict[tuple[Any, ...], Any] = {}
    bcache: dict[int, Any] = {}
    for sp in specs:
        pt = evaluate_comparison_point(
            spec=sp,
            scope_id="kva-test:u-1",
            facts_digest="0" * 64,
            layout_id=layout.layout_id,
            validation_mode="full_2h_offline",
            eval_requests=reqs_r2l,
            parent_map=parent_map,
            block_size=128,
            mtp=False,
            prefix_cache_enabled=True,
            appid_rules=[],
            protection_cap_ratio=0.4,
            baseline_cache=bcache,
            memo=memo,
            total_unique_blocks=6,
            infinite_ref=inf_all,
        )
        assert pt.saturated_at_capacity is True
        assert pt.evicted_blocks == "0"
        assert pt.evictions_per_request == 0.0
        assert pt.hit_tokens == str(inf_all.hit_tokens)

    # 4. Also sanity-check S3-FIFO, Freq-Admit, Hard-TTL eviction counts work cleanly
    for fn_out in (
        replay_s3fifo_prefix(reqs_r2l, parent_map, cap_blocks=4, block_size=128, mtp=False),
        replay_freq_admit_lru(reqs_r2l, parent_map, cap_blocks=4, block_size=128, mtp=False),
        replay_hard_ttl_lru(
            reqs_r2l,
            parent_map,
            cap_blocks=4,
            ttl_ns=5_000_000_000,
            mode="fixed",
            block_size=128,
            mtp=False,
        ),
    ):
        assert fn_out.evicted_blocks >= 0
        assert fn_out.peak_resident_blocks <= 4


def test_sources_zero_temp_btree_sort_under_large_rejected_inline_bodies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify sources.py never puts request_input into SQLite ORDER BY (no /tmp tmpfs blowup)."""
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    sqlite_tmp = tmp_path / "sqlite_tmp"
    inputs.mkdir()
    state.mkdir()
    sqlite_tmp.mkdir()
    monkeypatch.setenv("SQLITE_TMPDIR", str(sqlite_tmp))

    settings = DEFAULT_SETTINGS["DeepSeek-V4.1-Flash"]
    run_dir = state / "ma" / "runs" / "ma-large-rejected"
    run_dir.mkdir(parents=True)
    db_path = run_dir / "requests.sqlite3"
    ma_initialize(db_path)
    tok_writer = TokenShardWriter(run_dir / "tokens")

    t0 = 1_763_978_400_000_000_000
    huge_rejected_body = '{"messages":[{"role":"user","content":"' + ("X" * 200_000) + '"}]}'
    valid_ids = [42] * 128 + [43] * 128 + [99]
    sref = tok_writer.append(valid_ids)
    tok_writer.close()

    with sqlite_connect(db_path) as db:
        # Insert 30 rejected rows with 200KB inline bodies (6 MB) + 2 valid out-of-order candidate rows
        for i in range(1, 31):
            db.execute(
                "INSERT INTO records(role,source_record_index,line_start,line_end,instance_uuid,hash_id,appid,"
                "request_ns,handle_ns,request_input,assigned,candidate) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                ("pre", i, i + 1, i + 1, "u-1", f"rej-{i}", "cold", t0 + i, t0 + i, huge_rejected_body, 1, 0),
            )
        # Valid rows inserted in reverse handle_ns order to prove Python sort restores exact order
        for idx, (role, rec_idx, h_ns, body) in enumerate(
            [
                ("now", 1, t0 + 3605_000_000_000, '{"messages":[{"role":"user","content":"SECOND"}]}'),
                ("pre", 31, t0 + 5_000_000_000, '{"messages":[{"role":"user","content":"FIRST"}]}'),
            ]
        ):
            db.execute(
                "INSERT INTO records(role,source_record_index,line_start,line_end,instance_uuid,hash_id,appid,"
                "request_ns,handle_ns,request_input,prompt_tokens,cached_tokens,completion_tokens,"
                "assigned,candidate,local_prompt,token_slice) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    role,
                    rec_idx,
                    rec_idx + 1,
                    rec_idx + 1,
                    "u-1",
                    f"ok-{idx}",
                    "hot",
                    h_ns,
                    h_ns,
                    body,
                    len(valid_ids),
                    0,
                    10,
                    1,
                    1,
                    len(valid_ids),
                    sref.model_dump_json(),
                ),
            )
        # Confirm query plan for our scan has ZERO TEMP B-TREE
        plan_rows = db.execute(
            "EXPLAIN QUERY PLAN SELECT rowid AS _rowid, role, source_record_index, instance_uuid "
            "FROM records WHERE instance_uuid=? AND role IN ('pre', 'now')",
            ("u-1",),
        ).fetchall()
        plan_text = " ".join(str(tuple(r)) for r in plan_rows).upper()
        assert "TEMP B-TREE" not in plan_text

    (run_dir / "source.csv").write_text("dummy\n", encoding="utf-8")
    write_json(run_dir / "window_manifest.json", {"schema_version": "1.1.0"})
    write_json(
        run_dir / "summary.json",
        {
            "ma_run_id": "ma-large-rejected",
            "binding": MaSubmit(
                submission_key="sub-large",
                model_id=settings.model_id,
                model_standard_name="DS41-MA",
                pre_file_ref="pre.csv",
                now_file_ref="now.csv",
                pre_start="2025-11-24T10:00:00Z",
                now_start="2025-11-24T11:00:00Z",
                now_end="2025-11-24T12:00:00Z",
            ).model_dump(mode="json"),
            "runtime": {
                "settings": settings.model_dump(mode="json"),
                "asset_identity": "a" * 64,
            },
            "instance_uuids": ["u-1"],
            "empty_scope_reason": None,
        },
    )
    seal_ma_run(run_dir, "ma-large-rejected", schema_version="1.1.0")

    base = MonitoringService(inputs, state)
    kv = KvWorkbenchService(base)
    plan = kv.submit_scope_plan(
        ScopePlanSubmit(
            submission_key="p-large",
            source=MaRunFull2hSource(ma_run_id="ma-large-rejected"),
            selection_seed="s1",
        )
    )
    while kv.processor.process_next() is not None:
        pass
    plan_done = kv.get_scope_plan(plan.plan_id)
    an = kv.submit_analysis(
        AnalysisSubmit(
            submission_key="a-large",
            plan_id=plan_done.plan_id,
            plan_manifest_sha256=plan_done.plan_manifest_sha256 or "",
        )
    )
    while kv.processor.process_next() is not None:
        pass
    assert kv.get_analysis(an.analysis_id).state == "completed"
    assert list(sqlite_tmp.iterdir()) == []  # ZERO SQLite temp files created!
    dv = kv.get_analysis_data(an.analysis_id, "u-1")
    assert dv.request_count_e == "2"
    assert dv.layout_id == "deepseek-v4.1-flash-shared-compressed-v1"
    assert dv.layout_status == "conditional_estimate"


def test_v5_be1951b_sealed_state_upgrades_readonly_in_v51_zero_reencoding(tmp_path: Path) -> None:
    """Mount an exact V5 (be1951b) DS41 sealed state (unavailable layout, no V5.1 fields,
    0.5-8 GB legacy comparison) into V5.1 -> must read cleanly, unlock Page 2/3 32-2048 GB
    with ZERO re-encoding, and keep V5 encoding asset_identity bit-identical."""
    # 1. Verify encoding asset_identity is untouched by env/encoding-assets.lock.json kv_layout_configs
    reg = AssetRegistry(ROOT)
    ds41_assets = reg.load("DeepSeek-V4.1-Flash")
    assert all(f.role != "config.json" for f in ds41_assets.spec.files)
    assert len(ds41_assets.identity) == 64

    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    state.mkdir()

    # Build a normal DS41 MA run + KV analysis, then downgrade its sealed JSON artifacts
    # to the EXACT V5 (be1951b) schema (unavailable layout, omitting all V5.1 fields).
    settings = DEFAULT_SETTINGS["DeepSeek-V4.1-Flash"]
    run_dir = state / "ma" / "runs" / "ma-ds41-v5"
    run_dir.mkdir(parents=True)
    db_path = run_dir / "requests.sqlite3"
    ma_initialize(db_path)
    tok_writer = TokenShardWriter(run_dir / "tokens")
    t0 = 1_763_978_400_000_000_000
    hot_ids = [10] * 128 + [11] * 128 + [99]
    s_hot = tok_writer.append(hot_ids)
    tok_writer.close()

    with sqlite_connect(db_path) as db:
        for i in range(1, 5):
            h_ns = t0 + i * 30_000_000_000
            db.execute(
                "INSERT INTO records(role,source_record_index,line_start,line_end,instance_uuid,hash_id,appid,"
                "request_ns,handle_ns,request_input,prompt_tokens,cached_tokens,completion_tokens,"
                "assigned,candidate,local_prompt,token_slice) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "pre" if i <= 2 else "now",
                    i,
                    i + 1,
                    i + 1,
                    "f72a4427",
                    f"ds-{i}",
                    "agent-ds41",
                    h_ns,
                    h_ns,
                    '{"messages":[{"role":"system","content":"DS41_V5_STATE"}]}',
                    len(hot_ids),
                    256 if i > 1 else 0,
                    32,
                    1,
                    1,
                    len(hot_ids),
                    s_hot.model_dump_json(),
                ),
            )
    (run_dir / "source.csv").write_text("dummy\n", encoding="utf-8")
    write_json(run_dir / "window_manifest.json", {"schema_version": "1.1.0"})
    write_json(
        run_dir / "summary.json",
        {
            "ma_run_id": "ma-ds41-v5",
            "binding": MaSubmit(
                submission_key="sub-ds41-v5",
                model_id="DeepSeek-V4.1-Flash",
                model_standard_name="DS41-PROD",
                pre_file_ref="pre.csv",
                now_file_ref="now.csv",
                pre_start="2025-11-24T10:00:00Z",
                now_start="2025-11-24T11:00:00Z",
                now_end="2025-11-24T12:00:00Z",
            ).model_dump(mode="json"),
            "runtime": {
                "settings": settings.model_dump(mode="json"),
                "asset_identity": ds41_assets.identity,
            },
            "instance_uuids": ["f72a4427"],
            "empty_scope_reason": None,
        },
    )
    seal_ma_run(run_dir, "ma-ds41-v5", schema_version="1.1.0")

    base = MonitoringService(inputs, state)
    kv = KvWorkbenchService(base)
    plan = kv.submit_scope_plan(
        ScopePlanSubmit(
            submission_key="v5-plan",
            source=MaRunFull2hSource(ma_run_id="ma-ds41-v5"),
            selection_seed="s1",
        )
    )
    while kv.processor.process_next() is not None:
        pass
    plan_done = kv.get_scope_plan(plan.plan_id)
    an = kv.submit_analysis(
        AnalysisSubmit(
            submission_key="v5-an",
            plan_id=plan_done.plan_id,
            plan_manifest_sha256=plan_done.plan_manifest_sha256 or "",
        )
    )
    while kv.processor.process_next() is not None:
        pass
    aid = an.analysis_id

    # Simulate exact V5 (be1951b) on-disk sealed artifacts:
    # 1) data_view_json has unavailable layout & strips all V5.1 fields
    an_dir = kv.store.analyses_dir / aid
    scope_db = next((an_dir / "scopes").glob("*/facts.sqlite3"))
    with sqlite3.connect(scope_db) as db:
        raw_dv = json.loads(
            db.execute("SELECT value FROM meta WHERE key='data_view_json'").fetchone()[0]
        )
        raw_dv["layout_id"] = "deepseek-v4.1-flash-unavailable"
        raw_dv["layout_status"] = "unavailable"
        for k in (
            "reused_block_count",
            "working_set_bytes_hot",
            "working_set_bytes_full",
            "working_set_gb_hot",
            "working_set_gb_full",
        ):
            raw_dv.pop(k, None)
        db.execute(
            "UPDATE meta SET value=? WHERE key='data_view_json'",
            (json.dumps(raw_dv, ensure_ascii=False),),
        )
    # Re-seal analysis dir so manifest matches the simulated V5 snapshot
    (an_dir / "manifest.json").unlink()
    new_sha = seal_artifact_dir(an_dir, "analysis", aid)
    with sqlite3.connect(kv.store.path) as db:
        db.execute("UPDATE analyses SET manifest_sha256=? WHERE analysis_id=?", (new_sha, aid))

    # 2) Also simulate a legacy V5 0.5-8 GB comparison JSON lacking all V5.1 fields
    legacy_cid = "kvc-legacyv5000001"
    legacy_dir = kv.store.comparisons_dir / legacy_cid
    legacy_dir.mkdir(parents=True)
    an_rec = kv.get_analysis(aid)
    legacy_res = {
        "schema_version": "kv-workbench-1.0.0",
        "service_instance_id": kv.service_id,
        "comparison_id": legacy_cid,
        "analysis_id": aid,
        "facts_digest": an_rec.facts_digest,
        "instance_uuid": "f72a4427",
        "comparison_kind": "eviction",
        "validation_mode": "full_2h_offline",
        "layout_id": "glm-5.3-mla-core-v1",
        "infinite_reference_hit_tokens": "768",
        "infinite_reference_input_tokens": "1420",
        "infinite_reference_hit_rate": 768 / 1420,
        "points": [
            {
                "scope_id": f"{aid}:f72a4427",
                "facts_digest": an_rec.facts_digest,
                "policy_id": "lru_leaf_v1",
                "policy_version": "kv-replay-1.0.0",
                "validation_mode": "full_2h_offline",
                "layout_id": "glm-5.3-mla-core-v1",
                "precision": "fp16",
                "capacity_gb": "0.5",
                "capacity_bytes": "500000000",
                "charged_block_capacity": "43",
                "input_tokens": "1420",
                "hit_tokens": "768",
                "hit_rate": 768 / 1420,
                "request_count": "4",
                "unadmitted_blocks": "0",
                "status": "computed",
            }
        ],
    }
    write_json(legacy_dir / "results.json", legacy_res)
    leg_sha = seal_artifact_dir(legacy_dir, "comparison", legacy_cid)
    with sqlite3.connect(kv.store.path) as db:
        db.execute(
            "INSERT INTO comparisons(comparison_id, submission_key, analysis_id, instance_uuid, "
            "comparison_kind, request_json, state, completed_points, total_points, manifest_sha256) "
            "VALUES (?, ?, ?, ?, ?, ?, 'completed', 1, 1, ?)",
            (legacy_cid, "legacy-v5-sub", aid, "f72a4427", "eviction", "{}", leg_sha),
        )

    # Re-open fresh V5.1 KvWorkbenchService over the untouched V5 state!
    kv_v51 = KvWorkbenchService(MonitoringService(inputs, state))

    # A) Page 1 dynamically upgrades DS41 unavailable -> conditional_estimate + computes C_hot/C_full
    dv_up = kv_v51.get_analysis_data(aid, "f72a4427")
    assert dv_up.layout_id == "deepseek-v4.1-flash-shared-compressed-v1"
    assert dv_up.layout_status == "conditional_estimate"
    assert dv_up.reused_block_count == "2"
    assert dv_up.working_set_bytes_hot == str(2 * 409_600)
    assert dv_up.working_set_bytes_full == str(2 * 409_600)

    # B) Legacy V5 0.5 GB comparison reads cleanly without error
    leg_loaded = kv_v51.get_comparison_results(legacy_cid)
    assert leg_loaded.points[0].capacity_gb == "0.5"
    assert leg_loaded.points[0].evicted_blocks is None
    assert leg_loaded.points[0].saturated_at_capacity is False

    # C) New V5.1 32-2048 GB comparison runs directly against V5 sealed DS41 facts (ZERO re-encoding!)
    cmp_rec = kv_v51.submit_comparison(
        ComparisonSubmit(
            submission_key="v51-over-v5-ds41",
            analysis_id=aid,
            facts_digest=dv_up.facts_digest,
            instance_uuid="f72a4427",
            comparison_kind="eviction",
            layout_id="deepseek-v4.1-flash-unavailable",  # even legacy layout_id works via alias!
            precisions=["fp16"],
            capacities_gb=["32", "64", "128", "512", "2048"],
            policies=["lru_leaf_v1"],
        )
    )
    while kv_v51.processor.process_next() is not None:
        pass
    v51_res = kv_v51.get_comparison_results(cmp_rec.comparison_id)
    assert v51_res.layout_id == "deepseek-v4.1-flash-shared-compressed-v1"
    assert len(v51_res.points) == 5
    assert all(p.saturated_at_capacity for p in v51_res.points)
    assert all(p.evicted_blocks == "0" for p in v51_res.points)
    assert v51_res.working_set_bytes_hot == str(2 * 409_600)
