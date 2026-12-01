"""End-to-end B1-B4 tests: 2h dual sources, facts/hotspots, retention, HTTP router & recovery."""

import csv
import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from tokenscope.domain import DEFAULT_SETTINGS, ModelSettings
from tokenscope.encoding.batch import EncodedRequest, EncodingFailure, ids_digest
from tokenscope.encoding.shards import TokenShardWriter
from tokenscope.errors import TokenScopeError
from tokenscope.kv_workbench.contracts import (
    AnalysisSubmit,
    AppidRetentionRule,
    ComparisonSubmit,
    MaFile2hSource,
    MaRunFull2hSource,
    ScopePlanSubmit,
)
from tokenscope.kv_workbench.router import router as kv_router
from tokenscope.kv_workbench.service import KvWorkbenchService
from tokenscope.monitoring.ma.contracts import Submit as MaSubmit
from tokenscope.monitoring.ma.ingest import connect, initialize
from tokenscope.monitoring.ma.pipeline import seal as seal_ma_run
from tokenscope.monitoring.pipeline import write_json
from tokenscope.monitoring.service import MonitoringService


class FakeBatchEncoder:
    """Deterministic lightweight encoder for isolated KV workbench tests (no HF weights)."""

    def __init__(self, block_size: int = 128) -> None:
        self.block_size = block_size

    def encode_batch(
        self,
        raw_inputs: list[str],
        *,
        compute_json_tokens: bool = True,
        compact_evidence: bool = False,
    ) -> list[EncodedRequest | EncodingFailure]:
        out: list[EncodedRequest | EncodingFailure] = []
        for raw in raw_inputs:
            obj = json.loads(raw)
            msg = obj["messages"][0]["content"]
            # Map prefix tag to deterministic repeating blocks + unique suffix tokens
            parts = msg.split("|")
            prefix_tag = parts[0]
            suffix_tag = parts[1] if len(parts) > 1 else "0"
            prefix_seed = sum(ord(c) for c in prefix_tag) % 900 + 100
            suffix_seed = sum(ord(c) for c in suffix_tag) % 900 + 1000
            # 2 full blocks of shared prefix + 1 full block of suffix + 5 tail tokens
            ids = (
                [prefix_seed] * self.block_size
                + [prefix_seed + 1] * self.block_size
                + [suffix_seed] * self.block_size
                + [9999] * 5
            )
            out.append(
                EncodedRequest(
                    json_tokens=len(ids) if compute_json_tokens else None,
                    prompt_ids=ids,
                    prompt_digest=ids_digest(ids),
                    encoder_identity="fake-test-encoder-v1",
                    light_evidence={"fake": True},
                )
            )
        return out


def _make_app(kv_service: KvWorkbenchService) -> FastAPI:
    app = FastAPI()

    @app.exception_handler(TokenScopeError)
    async def domain_error(_request: Request, exc: TokenScopeError) -> JSONResponse:
        return JSONResponse({"error": exc.as_dict()}, status_code=exc.http_status)

    app.include_router(kv_router(kv_service))
    return app


def _drain_processor(kv_service: KvWorkbenchService, max_steps: int = 50) -> int:
    steps = 0
    while steps < max_steps:
        res = kv_service.processor.process_next()
        if res is None:
            break
        steps += 1
    return steps


def _build_synthetic_ma_run(
    state_root: Path,
    run_id: str,
    *,
    schema_version: str = "1.1.0",
    settings: ModelSettings | None = None,
) -> tuple[Path, str]:
    """Create a realistic sealed MA run (1.0.0 or 1.1.0) with pre+now & cross-boundary handle_ns."""
    settings = settings or DEFAULT_SETTINGS["GLM-5.3"]
    run_dir = state_root / "ma" / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    db_path = run_dir / "requests.sqlite3"
    initialize(db_path)
    tok_dir = run_dir / "tokens"
    writer = TokenShardWriter(tok_dir)

    bsize = settings.effective_block_size
    hot_ids = [10] * bsize + [11] * bsize + [99]
    hot2_ids = [10] * bsize + [11] * bsize + [20] * bsize + [99]

    def cold_ids(k: int) -> list[int]:
        return [500 + k] * bsize + [600 + k] * bsize + [99]

    t0 = 1_763_978_400_000_000_000  # 2025-11-24T10:00:00Z
    rows_spec: list[tuple[str, int, str, str, int, int, list[int], str]] = [
        # pre hour (10:00-11:00)
        (
            "pre",
            1,
            "u-rep",
            "agent-hot",
            t0 + 10_000_000_000,
            t0 + 10_000_000_000,
            hot_ids,
            '{"messages":[{"role":"system","content":"HOT_AGENT_TOOLS"}]}',
        ),
        (
            "pre",
            2,
            "u-rep",
            "agent-hot",
            t0 + 40_000_000_000,
            t0 + 40_000_000_000,
            hot2_ids,
            '{"messages":[{"role":"system","content":"HOT_AGENT_TOOLS_EXT"}]}',
        ),
        # Late pre request whose handle_ns crosses into now (old MA warmup_order_conflict case)
        (
            "pre",
            3,
            "u-rep",
            "agent-hot",
            t0 + 3599_000_000_000,
            t0 + 3605_000_000_000,
            hot_ids,
            '{"messages":[{"role":"system","content":"HOT_AGENT_TOOLS"}]}',
        ),
        (
            "pre",
            4,
            "u-rep",
            "cold-one",
            t0 + 120_000_000_000,
            t0 + 120_000_000_000,
            cold_ids(1),
            '{"messages":[{"role":"user","content":"COLD_1"}]}',
        ),
        # now hour (11:00-12:00) - note source_record_index resets to 1!
        (
            "now",
            1,
            "u-rep",
            "agent-hot",
            t0 + 3601_000_000_000,
            t0 + 3602_000_000_000,
            hot_ids,
            '{"messages":[{"role":"system","content":"HOT_AGENT_TOOLS"}]}',
        ),
        (
            "now",
            2,
            "u-rep",
            "cold-one",
            t0 + 3660_000_000_000,
            t0 + 3660_000_000_000,
            cold_ids(2),
            '{"messages":[{"role":"user","content":"COLD_2"}]}',
        ),
        (
            "now",
            3,
            "u-rep",
            "cold-one",
            t0 + 3700_000_000_000,
            t0 + 3700_000_000_000,
            cold_ids(3),
            '{"messages":[{"role":"user","content":"COLD_3"}]}',
        ),
        (
            "now",
            4,
            "u-rep",
            "agent-hot",
            t0 + 3800_000_000_000,
            t0 + 3800_000_000_000,
            hot2_ids,
            '{"messages":[{"role":"system","content":"HOT_AGENT_TOOLS_EXT"}]}',
        ),
    ]

    with connect(db_path) as db:
        for role, idx, uuid, appid, rns, hns, ids, raw in rows_spec:
            ref = writer.append(ids)
            # Leave ideal_hit=NULL to prove KV workbench does not rely on old MA ideal_hit
            db.execute(
                """INSERT INTO records(role,source_record_index,line_start,line_end,
                   instance_uuid,hash_id,appid,request_ns,handle_ns,request_input,
                   prompt_tokens,cached_tokens,completion_tokens,assigned,candidate,
                   local_prompt,ideal_hit,token_slice,evidence)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, ?,NULL,?,?)""",
                (
                    role,
                    idx,
                    idx + 1,
                    idx + 1,
                    uuid,
                    f"h-{role}-{idx}",
                    appid,
                    rns,
                    hns,
                    raw,
                    len(ids),
                    bsize if idx > 1 else 0,
                    32,
                    1,
                    1,
                    len(ids),
                    ref.model_dump_json(),
                    "{}",
                ),
            )
    writer.close()

    if schema_version == "1.1.0":
        (run_dir / "source.csv").write_text("dummy\n", encoding="utf-8")
        write_json(run_dir / "window_manifest.json", {"schema_version": "1.1.0"})
    else:
        (run_dir / "pre.csv").write_text("dummy\n", encoding="utf-8")
        (run_dir / "now.csv").write_text("dummy\n", encoding="utf-8")

    binding = MaSubmit(
        submission_key=f"ma-{run_id}",
        pre_file_ref="pre.csv",
        now_file_ref="now.csv",
        model_standard_name="GLM-V5.3-MA",
        model_id=settings.model_id,
        pre_start="2025-11-24T10:00:00Z",
        now_start="2025-11-24T11:00:00Z",
        now_end="2025-11-24T12:00:00Z",
    )
    write_json(
        run_dir / "summary.json",
        {
            "ma_run_id": run_id,
            "binding": binding.model_dump(mode="json"),
            "runtime": {
                "settings": settings.model_dump(mode="json"),
                "asset_identity": "fake-glm53-asset-v1",
            },
            "instance_uuids": ["u-rep"],
            "empty_scope_reason": None,
        },
    )
    seal_ma_run(run_dir, run_id, schema_version=schema_version)
    from tokenscope.monitoring.pipeline import file_digest

    return run_dir, file_digest(run_dir / "manifest.json")


def test_ma_run_full_2h_both_seal_versions_and_all_4_comparison_modes(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    state.mkdir()
    base = MonitoringService(inputs, state)

    # Test both 1.1.0 (single-source MA seal) and 1.0.0 (legacy dual-file MA seal)
    for seal_ver, rid in [("1.1.0", "ma-run-v11"), ("1.0.0", "ma-run-v10")]:
        _, manifest_sha = _build_synthetic_ma_run(state, rid, schema_version=seal_ver)
        kv = KvWorkbenchService(base, quantum_seconds=0.0)
        app = _make_app(kv)
        client = TestClient(app)
        hdr = {"X-TokenScope-Instance-Id": kv.service_id}

        # Guard check
        bad = client.get(
            "/monitoring/kv-workbench/layouts", headers={"X-TokenScope-Instance-Id": "wrong"}
        )
        assert bad.status_code == 409

        # Layouts endpoint
        lay = client.get("/monitoring/kv-workbench/layouts", headers=hdr)
        assert lay.status_code == 200
        assert lay.headers["cache-control"] == "no-store"
        assert len(lay.json()["layouts"]) == 8

        # Submit scope plan (202 -> idempotent 200 -> conflict 409)
        plan_req = ScopePlanSubmit(
            submission_key=f"plan-{rid}",
            source=MaRunFull2hSource(ma_run_id=rid, expected_manifest_sha256=manifest_sha),
            selection_seed="seed-1",
        )
        r1 = client.post(
            "/monitoring/kv-workbench/scope-plans",
            json=plan_req.model_dump(mode="json"),
            headers=hdr,
        )
        assert r1.status_code == 202
        plan_id = r1.json()["plan_id"]
        r1_dup = client.post(
            "/monitoring/kv-workbench/scope-plans",
            json=plan_req.model_dump(mode="json"),
            headers=hdr,
        )
        assert r1_dup.status_code == 200 and r1_dup.json()["reused"] is True
        r1_conf = client.post(
            "/monitoring/kv-workbench/scope-plans",
            json=plan_req.model_copy(update={"selection_seed": "different"}).model_dump(
                mode="json"
            ),
            headers=hdr,
        )
        assert (
            r1_conf.status_code == 409 and r1_conf.json()["error"]["code"] == "SUBMISSION_CONFLICT"
        )

        assert _drain_processor(kv) >= 1
        plan = client.get(f"/monitoring/kv-workbench/scope-plans/{plan_id}", headers=hdr).json()
        assert plan["state"] == "completed"
        assert plan["window_coverage"] == "full_2h"
        assert plan["window_seconds"] == "7200"
        assert plan["selected_uuids"] == ["u-rep"]

        # Submit analysis
        an_req = AnalysisSubmit(
            submission_key=f"an-{rid}",
            plan_id=plan_id,
            plan_manifest_sha256=plan["plan_manifest_sha256"],
        )
        ra = client.post(
            "/monitoring/kv-workbench/analyses", json=an_req.model_dump(mode="json"), headers=hdr
        )
        assert ra.status_code == 202
        aid = ra.json()["analysis_id"]
        assert _drain_processor(kv) >= 1

        an_done = client.get(f"/monitoring/kv-workbench/analyses/{aid}", headers=hdr).json()
        assert an_done["state"] == "completed"
        assert an_done["availability"] == "available"

        # Catalog check
        cat = client.get("/monitoring/kv-workbench/catalog", headers=hdr).json()
        assert int(cat["total"]) >= 1

        # Data page check: merged all 8 pre+now records despite cross-boundary handle_ns
        data_view = client.get(
            f"/monitoring/kv-workbench/analyses/{aid}/instances/u-rep/data", headers=hdr
        ).json()
        assert data_view["request_count_e"] == "8"
        assert data_view["window_coverage"] == "full_2h"
        assert int(data_view["ideal_hit_tokens"]) > 0
        assert int(data_view["reuse_interval_cdf"]["total_count"]) > 0
        assert int(data_view["active_span_cdf"]["total_count"]) == int(
            data_view["unique_block_count"]
        )

        # APPID profiles conservation
        appids_page = client.get(
            f"/monitoring/kv-workbench/analyses/{aid}/instances/u-rep/appids", headers=hdr
        ).json()
        assert sum(int(r["request_count"]) for r in appids_page["rows"]) == 8
        assert sum(int(r["input_tokens"]) for r in appids_page["rows"]) == int(
            data_view["total_local_input_tokens"]
        )
        assert sum(int(r["ideal_hit_tokens"]) for r in appids_page["rows"]) == int(
            data_view["ideal_hit_tokens"]
        )

        # Hotspots conservation + APPID filter + detail
        hs_all = client.get(
            f"/monitoring/kv-workbench/analyses/{aid}/instances/u-rep/hotspots", headers=hdr
        ).json()
        assert sum(int(r["ideal_credited_tokens"]) for r in hs_all["rows"]) == int(
            data_view["ideal_hit_tokens"]
        )
        hs_filt = client.get(
            f"/monitoring/kv-workbench/analyses/{aid}/instances/u-rep/hotspots?appid=agent-hot",
            headers=hdr,
        ).json()
        assert all(r["primary_appid"] == "agent-hot" for r in hs_filt["rows"])
        first_hs_id = hs_filt["rows"][0]["hotspot_id"]
        hs_detail = client.get(
            f"/monitoring/kv-workbench/analyses/{aid}/instances/u-rep/hotspots/{first_hs_id}",
            headers=hdr,
        ).json()
        assert len(hs_detail["trend_bins"]) == 12
        assert "HOT_AGENT_TOOLS" in hs_detail["raw_request_excerpt"]

        # Only run all 4 comparison modes on first loop iteration to keep test brisk
        if seal_ver == "1.1.0":
            facts_digest = data_view["facts_digest"]
            # 1) Eviction (GLM-5.3 verified MLA core, FP16 & FP8 & INT8)
            c_ev = ComparisonSubmit(
                submission_key="cmp-ev-1",
                analysis_id=aid,
                facts_digest=facts_digest,
                instance_uuid="u-rep",
                comparison_kind="eviction",
                layout_id="glm-5.3-mla-core-v1",
                precisions=["fp16", "fp8", "int8"],
                capacities_gb=["0.05", "1"],
            )
            rc = client.post(
                "/monitoring/kv-workbench/comparisons",
                json=c_ev.model_dump(mode="json"),
                headers=hdr,
            )
            assert rc.status_code == 202
            cid = rc.json()["comparison_id"]
            # Quantum=0.0 forces multiple quantum steps before completion!
            steps = _drain_processor(kv, max_steps=100)
            assert steps >= 2
            res_ev = client.get(
                f"/monitoring/kv-workbench/comparisons/{cid}/results", headers=hdr
            ).json()
            assert len(res_ev["points"]) == 3 * 2 * 3

            # 2) Retention Mode 1: Auto anti-scan
            c_auto = ComparisonSubmit(
                submission_key="cmp-auto-1",
                analysis_id=aid,
                facts_digest=facts_digest,
                instance_uuid="u-rep",
                comparison_kind="retention_auto",
                layout_id="glm-5.3-mla-core-v1",
                precisions=["fp16"],
                capacities_gb=["0.05"],
            )
            cid_auto = client.post(
                "/monitoring/kv-workbench/comparisons",
                json=c_auto.model_dump(mode="json"),
                headers=hdr,
            ).json()["comparison_id"]
            _drain_processor(kv, max_steps=50)
            res_auto = client.get(
                f"/monitoring/kv-workbench/comparisons/{cid_auto}/results", headers=hdr
            ).json()
            assert {p["policy_id"] for p in res_auto["points"]} == {
                "lru_leaf_v1",
                "s3fifo_prefix_v1",
                "freq_admit_lru_v1",
            }

            # 3) Retention Mode 2: Per-APPID differentiated protection (online H1->H2 split!)
            c_app = ComparisonSubmit(
                submission_key="cmp-appid-1",
                analysis_id=aid,
                facts_digest=facts_digest,
                instance_uuid="u-rep",
                comparison_kind="retention_appid_priority",
                layout_id="glm-5.3-mla-core-v1",
                precisions=["fp16"],
                capacities_gb=["0.05"],
                validation_mode="split_h1_to_h2_online",
                protection_cap_ratio=0.5,
                appid_rules=[
                    AppidRetentionRule(
                        appid="agent-hot",
                        tier="high",
                        protection_duration_ns="600000000000",
                        refresh_mode="sliding",
                    ),
                    AppidRetentionRule(
                        appid="cold-one",
                        tier="bypass",
                        protection_duration_ns="0",
                        refresh_mode="sliding",
                    ),
                ],
            )
            cid_app = client.post(
                "/monitoring/kv-workbench/comparisons",
                json=c_app.model_dump(mode="json"),
                headers=hdr,
            ).json()["comparison_id"]
            _drain_processor(kv, max_steps=50)
            res_app = client.get(
                f"/monitoring/kv-workbench/comparisons/{cid_app}/results", headers=hdr
            ).json()
            prio_pt = next(
                p for p in res_app["points"] if p["policy_id"] == "retention_appid_priority_v1"
            )
            assert prio_pt["validation_mode"] == "split_h1_to_h2_online"
            assert prio_pt["appid_breakdown"] is not None
            assert sum(int(r["input_tokens"]) for r in prio_pt["appid_breakdown"]) == int(
                prio_pt["input_tokens"]
            )
            assert sum(int(r["candidate_hit_tokens"]) for r in prio_pt["appid_breakdown"]) == int(
                prio_pt["hit_tokens"]
            )

            # 4) Retention Mode 3: Hard TTL cost comparison + streaming export
            c_ttl = ComparisonSubmit(
                submission_key="cmp-ttl-1",
                analysis_id=aid,
                facts_digest=facts_digest,
                instance_uuid="u-rep",
                comparison_kind="retention_hard_ttl",
                layout_id="glm-5.3-mla-core-v1",
                precisions=["fp16"],
                capacities_gb=["1"],
                hard_ttl_durations_ns=["30000000000", "600000000000"],
                hard_ttl_mode="sliding",
            )
            cid_ttl = client.post(
                "/monitoring/kv-workbench/comparisons",
                json=c_ttl.model_dump(mode="json"),
                headers=hdr,
            ).json()["comparison_id"]
            _drain_processor(kv, max_steps=50)
            res_ttl = client.get(
                f"/monitoring/kv-workbench/comparisons/{cid_ttl}/results", headers=hdr
            ).json()
            assert len(res_ttl["points"]) == 3
            exp = client.get(f"/monitoring/kv-workbench/comparisons/{cid_ttl}/export", headers=hdr)
            assert exp.status_code == 200
            assert json.loads(exp.content)["comparison_id"] == cid_ttl


def test_ma_file_2h_leading_zero_repair_outlier_selection_and_crash_recovery(
    tmp_path: Path,
) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    state.mkdir()

    # Write 2h CSV: 6 UUIDs (uuid-05 clear outlier), leading-zero .1/.8 JSON, 1 out-of-window row
    csv_path = inputs / "ma_2h.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "model_standard_name",
                "instance_uuid",
                "hash_id",
                "appid",
                "request_time",
                "model_handle_start_time",
                "prompt_tokens",
                "cached_tokens",
                "completion_tokens",
                "request_input",
            ]
        )
        for u_idx in range(6):
            uuid = f"uuid-{u_idx:02d}"
            # Make uuid-05 a clear outlier: 4000 reqs / 7200s = 0.556 req/s (> 2*0.25 abs floor)
            count = 15 if u_idx < 5 else 4000
            for k in range(count):
                sec = (k * 2) % 7000
                hh = 10 + sec // 3600
                mm = (sec % 3600) // 60
                ss = sec % 60
                ts = f"2025-11-24T{hh:02d}:{mm:02d}:{ss:02d}Z"
                # Include leading-zero .1 / .8 JSON on first row of each UUID
                body = (
                    f'{{"messages":[{{"role":"system","content":"HOT_TPL|{k % 3}"}}],'
                    '"temperature":.1,"top_p":.8}'
                    if k == 0
                    else f'{{"messages":[{{"role":"system","content":"HOT_TPL|{k % 3}"}}]}}'
                )
                w.writerow(
                    [
                        "GLM-V5.3-MA",
                        uuid,
                        f"h-{u_idx}-{k}",
                        "app-a" if k % 2 == 0 else "app-b",
                        ts,
                        ts,
                        "389",
                        "128",
                        "10",
                        body,
                    ]
                )
        # Out-of-window row should be counted in outside_selection, not fail batch
        w.writerow(
            [
                "GLM-V5.3-MA",
                "uuid-05",
                "h-out",
                "app-a",
                "2025-11-24T13:00:00Z",
                "2025-11-24T13:00:00Z",
                "389",
                "0",
                "10",
                '{"messages":[{"role":"user","content":"OUT"}]}',
            ]
        )

    base = MonitoringService(inputs, state)
    kv = KvWorkbenchService(base, encoder_override=FakeBatchEncoder(128))  # type: ignore[arg-type]

    plan_rec = kv.submit_scope_plan(
        ScopePlanSubmit(
            submission_key="file-plan-1",
            source=MaFile2hSource(
                file_ref="ma_2h.csv",
                model_id="GLM-5.3",
                model_standard_name="GLM-V5.3-MA",
                window_start_utc="2025-11-24T10:00:00Z",
                window_end_utc="2025-11-24T12:00:00Z",
            ),
            selection_seed="seed-outlier",
        )
    )
    _drain_processor(kv)
    plan_done = kv.get_scope_plan(plan_rec.plan_id)
    assert plan_done.state == "completed"
    assert plan_done.outlier_status == "found"
    assert "uuid-05" in plan_done.selected_uuids
    assert len(plan_done.selected_uuids) <= 2  # only representative + outlier, NOT all 6!

    # Run analysis -> encodes ONLY selected UUIDs and repairs .1/.8 JSON!
    an_rec = kv.submit_analysis(
        AnalysisSubmit(
            submission_key="file-an-1",
            plan_id=plan_done.plan_id,
            plan_manifest_sha256=plan_done.plan_manifest_sha256 or "",
        )
    )
    _drain_processor(kv)
    an_done = kv.get_analysis(an_rec.analysis_id)
    assert an_done.state == "completed"

    dv = kv.get_analysis_data(an_done.analysis_id, "uuid-05")
    assert dv.request_count_e == "4000"
    assert dv.quality.outside_selection_count == "1"

    # Simulate crash recovery: set state back to 'running' while final sealed dir already exists
    with connect(kv.store.path) as db:
        db.execute(
            "UPDATE analyses SET state='running' WHERE analysis_id=?", (an_done.analysis_id,)
        )
    kv.processor.recover()
    assert kv.get_analysis(an_done.analysis_id).state == "completed"

    # Tampered seal detection
    manifest_file = kv.store.analyses_dir / an_done.analysis_id / "summary.json"
    manifest_file.write_text('{"tampered": true}', encoding="utf-8")
    from tokenscope.kv_workbench.storage import verify_artifact_dir

    try:
        verify_artifact_dir(
            kv.store.analyses_dir / an_done.analysis_id, "analysis", an_done.analysis_id
        )
        raise AssertionError("Expected tampered artifact verification failure")
    except TokenScopeError as exc:
        assert exc.code == "RESULT_SEAL_INVALID"
        assert exc.http_status == 409


def test_dispatcher_fairness_and_contract_error_guards(tmp_path: Path) -> None:
    """Verify Dispatcher round-robin interleaving, 422 guards, and 409 conflict/instance checks."""
    from pydantic import BaseModel

    from tokenscope.monitoring.dispatcher import Dispatcher

    inputs = tmp_path / "inputs"
    inputs.mkdir()
    state = tmp_path / "state"
    state.mkdir()

    # Build a GLM-5.2 MA run (config.json missing -> layout unavailable, Page 1 still works!)
    _build_synthetic_ma_run(
        state,
        "ma-glm52",
        schema_version="1.1.0",
        settings=DEFAULT_SETTINGS["GLM-5.2"],
    )
    base = MonitoringService(inputs, state)
    kv = KvWorkbenchService(base, quantum_seconds=0.0)
    app = _make_app(kv)
    client = TestClient(app)

    # Register KV processor with a peer processor on Dispatcher
    class _PeerItem(BaseModel):
        tag: str

    class _PeerProcessor:
        def __init__(self, remaining: int) -> None:
            self.remaining = remaining
            self.order: list[str] = []

        def process_next(self) -> BaseModel | None:
            if self.remaining <= 0:
                return None
            self.remaining -= 1
            self.order.append("peer")
            return _PeerItem(tag=f"peer-{self.remaining}")

    peer = _PeerProcessor(remaining=2)
    dispatcher = Dispatcher(kv.processor, peer, state_root=state)

    # Submit scope plan
    r_plan = client.post(
        "/monitoring/kv-workbench/scope-plans",
        json={
            "submission_key": "g52-plan-1",
            "source": {"source_kind": "ma_run_full_2h", "ma_run_id": "ma-glm52"},
            "selection_seed": "seed-52",
        },
    )
    assert r_plan.status_code == 202
    plan_id = r_plan.json()["plan_id"]

    # Conflict on same submission_key with different payload -> 409 SUBMISSION_CONFLICT
    r_conflict = client.post(
        "/monitoring/kv-workbench/scope-plans",
        json={
            "submission_key": "g52-plan-1",
            "source": {"source_kind": "ma_run_full_2h", "ma_run_id": "ma-glm52"},
            "selection_seed": "different-seed",
        },
    )
    assert r_conflict.status_code == 409
    assert r_conflict.json()["error"]["code"] == "SUBMISSION_CONFLICT"

    # Instance-Id mismatch header -> 409 SERVICE_INSTANCE_CHANGED
    r_inst = client.get(
        "/monitoring/kv-workbench/catalog",
        headers={"X-TokenScope-Instance-Id": "wrong-instance-id"},
    )
    assert r_inst.status_code == 409
    assert r_inst.json()["error"]["code"] == "SERVICE_INSTANCE_CHANGED"

    # Round-robin dispatch executes both kv and peer without starvation
    dispatched: list[str] = []
    for _ in range(10):
        item = dispatcher.process_next()
        if item is None:
            break
        dispatched.append(type(item).__name__)
    assert "_PeerItem" in dispatched
    assert "ScopePlanReceipt" in dispatched
    assert peer.remaining == 0

    plan_done = client.get(f"/monitoring/kv-workbench/scope-plans/{plan_id}").json()
    assert plan_done["state"] == "completed"

    # Page 1 analysis succeeds and GLM-5.2 is unlocked in V5.1 (verified_payload)
    r_an = client.post(
        "/monitoring/kv-workbench/analyses",
        json={
            "submission_key": "g52-an-1",
            "plan_id": plan_id,
            "plan_manifest_sha256": plan_done["plan_manifest_sha256"],
        },
    )
    assert r_an.status_code == 202
    an_id = r_an.json()["analysis_id"]
    _drain_processor(kv)
    an_done = client.get(f"/monitoring/kv-workbench/analyses/{an_id}").json()
    assert an_done["state"] == "completed"
    r_dv = client.get(f"/monitoring/kv-workbench/analyses/{an_id}/instances/u-rep/data")
    assert r_dv.status_code == 200
    dv_payload = r_dv.json()
    assert dv_payload["layout_status"] == "verified_payload"
    assert dv_payload["layout_id"] == "glm-5.2-mla-core-v1"
    assert dv_payload["working_set_gb_hot"] is not None
    assert dv_payload["working_set_gb_full"] is not None

    # Explicit unavailable extra_layout must still fail with 422 LAYOUT_UNAVAILABLE
    from tokenscope.kv_workbench.contracts import KvLayoutSpec

    kv.extra_layouts["synthetic-unavailable"] = KvLayoutSpec(
        model_id="Synthetic",
        layout_id="synthetic-unavailable",
        status="unavailable",
        reason_code="MODEL_CONFIG_MISSING",
        default_block_size=128,
    )
    r_gb = client.post(
        "/monitoring/kv-workbench/comparisons",
        json={
            "submission_key": "g52-cmp-gb",
            "analysis_id": an_id,
            "facts_digest": an_done["facts_digest"],
            "instance_uuid": "u-rep",
            "comparison_kind": "eviction",
            "layout_id": "synthetic-unavailable",
            "precisions": ["fp16"],
            "capacities_gb": ["32"],
            "policies": ["lru_leaf_v1"],
        },
    )
    assert r_gb.status_code == 422
    assert r_gb.json()["error"]["code"] == "LAYOUT_UNAVAILABLE"

    # Multi-tier V6 tier_budgets must fail with 422 V6_TIERED_NOT_ENABLED
    r_v6 = client.post(
        "/monitoring/kv-workbench/comparisons",
        json={
            "submission_key": "g52-cmp-v6",
            "analysis_id": an_id,
            "facts_digest": an_done["facts_digest"],
            "instance_uuid": "u-rep",
            "comparison_kind": "eviction",
            "layout_id": dv_payload["layout_id"],
            "precisions": ["fp16"],
            "capacities_gb": ["32"],
            "policies": ["lru_leaf_v1"],
            "tier_budgets": [
                {"tier": "L1_HBM", "capacity_gb": "32", "precision": "fp16"},
                {"tier": "L2_DRAM", "capacity_gb": "256", "precision": "fp16"},
            ],
        },
    )
    assert r_v6.status_code == 422
    assert r_v6.json()["error"]["code"] == "V6_TIERED_NOT_ENABLED"

    # GET /layouts returns all 8 unlocked models
    r_lay = client.get("/monitoring/kv-workbench/layouts")
    assert r_lay.status_code == 200
    layouts_data = r_lay.json()
    assert len(layouts_data["layouts"]) == 9  # 8 default + 1 synthetic extra_layout injected above
    by_model = {item["model_id"]: item for item in layouts_data["layouts"]}
    assert by_model["GLM-5.3"]["status"] == "verified_payload"
    assert by_model["GLM-5.2"]["status"] == "verified_payload"
    assert by_model["DeepSeek-V4.1-Flash"]["status"] == "conditional_estimate"
    assert by_model["Qwen3.6-27B"]["status"] == "conditional_estimate"
