"""B3 tests: JSON_NODE_LIMIT diagnostics & admission, scoped seal verification, coordinated reuse."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tokenscope.analysis_common.contracts import SourceSelection
from tokenscope.analysis_common.runtime_v3 import TaskStopped, guard_json
from tokenscope.analysis_common.sampling_v3 import SampleLimits
from tokenscope.analysis_common.source import SourceResolver
from tokenscope.analysis_common.source_preparation import PreparationIO, prepare_snapshot
from tokenscope.api.app import create_app
from tokenscope.domain import RunSubmission
from tokenscope.errors import TokenScopeError
from tokenscope.monitoring.service import MonitoringService
from tokenscope.user_monitoring.contracts import Submit
from tokenscope.user_monitoring.service import UserRunService


def _limits() -> SampleLimits:
    return SampleLimits(
        max_requests=50,
        max_raw_bytes=8 * 1024 * 1024,
        max_prompt_tokens=200_000,
        max_record_bytes=4 * 1024 * 1024,
        max_record_tokens=100_000,
        max_metadata_bytes=4 * 1024 * 1024,
        max_snapshot_bytes=16 * 1024 * 1024,
        max_exclusion_examples=16,
        review_requested=False,
    )


def test_b3_json_node_limit_excludes_single_bad_record_and_succeeds(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    # Record 1: normal; Record 2: high node count (~600 nodes); Record 3: normal
    many_tools = [
        {"type": "function", "function": {"name": f"fn_{i}", "parameters": {"type": "object"}}}
        for i in range(80)
    ]
    big_req = json.dumps(
        {"model": "GLM-5.2", "tools": many_tools, "messages": [{"role": "user", "content": "big"}]}
    ).replace('"', '""')
    small_req = '{"model":"GLM-5.2","messages":[{"role":"user","content":"small"}]}'.replace(
        '"', '""'
    )
    (inputs / "mixed.csv").write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        f'h1,app773,2026-11-25T08:00:00Z,5,"{small_req}"\n'
        f'h2,app773,2026-11-25T08:01:00Z,5,"{big_req}"\n'
        f'h3,app773,2026-11-25T08:02:00Z,5,"{small_req}"\n',
        encoding="utf-8",
    )
    svc = MonitoringService(inputs, state)
    run = svc.submit(RunSubmission(file_ref="mixed.csv", model_id="GLM-5.2"))
    assert svc.processor.process_next().status == "completed"

    resolver = SourceResolver(svc)
    sel = SourceSelection(source_kind="base", base_run_id=run.run_id, appid="app773")
    # Limit to 80 nodes -> record 2 (~700 nodes) is excluded, record 1 succeeds!
    io = PreparationIO(
        4 * 1024 * 1024,
        guard=lambda raw, target_kind="unknown", source_record_index=None: guard_json(
            raw,
            max_bytes=4 * 1024 * 1024,
            max_depth=128,
            max_nodes=80 if target_kind == "request_input" else 200000,
            target_kind=target_kind,
            source_record_index=source_record_index,
            phase="snapshot",
        ),
    )
    snap_dir = tmp_path / "snap1"
    manifest = prepare_snapshot(
        resolver,
        sel,
        _limits(),
        snap_dir,
        io=io,
        max_record_json_nodes=80,
        max_record_json_depth=128,
    )
    meta = json.loads((snap_dir / "verification_meta.json").read_text(encoding="utf-8"))
    assert meta["verification_mode"] == "scoped_member_and_manifest_seal"
    assert manifest.decision.exclusion_counts.get("RECORD_JSON_NODE_LIMIT") == 1
    assert manifest.decision.admitted_count == 2
    assert len(manifest.decision.windows) == 1
    assert [m.key.source_record_index for m in manifest.decision.windows[0].members] == [1]

    # When ALL records exceed node limit (legacy path without pre-stored limit in SampleLimits) ->
    # stops with NO_ADMISSIBLE_SAMPLE and structured stop_diagnostics (no raw body!)
    io_tiny = PreparationIO(
        4 * 1024 * 1024,
        guard=lambda raw, target_kind="unknown", source_record_index=None: guard_json(
            raw,
            max_bytes=4 * 1024 * 1024,
            max_depth=128,
            max_nodes=5 if target_kind == "request_input" else 200000,
            target_kind=target_kind,
            source_record_index=source_record_index,
            phase="snapshot",
        ),
    )
    with pytest.raises(TaskStopped) as exc_info:
        prepare_snapshot(resolver, sel, _limits(), tmp_path / "snap2", io=io_tiny)
    assert exc_info.value.code == "NO_ADMISSIBLE_SAMPLE"
    assert exc_info.value.diagnostics is not None
    assert exc_info.value.diagnostics["target_kind"] == "request_input"
    assert exc_info.value.diagnostics["admissible_count_remaining"] == "0"
    assert "small" not in json.dumps(exc_info.value.diagnostics)


def test_b3_scoped_seal_avoids_full_directory_hashing_and_detects_tamper(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    filler = "x" * 200_000
    rows = ["hash_id,appid,model_handle_start_time,completion_tokens,request_input"]
    for i in range(5):
        body = json.dumps(
            {"model": "GLM-5.2", "messages": [{"role": "user", "content": f"{i} {filler}"}]}
        ).replace('"', '""')
        rows.append(f'hb{i},big_app,2026-11-25T08:0{i}:00Z,5,"{body}"')
    small = '{"model":"GLM-5.2","messages":[{"role":"user","content":"tiny aidevenv"}]}'.replace(
        '"', '""'
    )
    rows.append(f'hs1,aidevenv,2026-11-25T08:10:00Z,5,"{small}"')
    rows.append(f'hs2,aidevenv,2026-11-25T08:11:00Z,5,"{small}"')
    (inputs / "large.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")

    svc = MonitoringService(inputs, state)
    run = svc.submit(RunSubmission(file_ref="large.csv", model_id="GLM-5.2"))
    assert svc.processor.process_next().status == "completed"

    run_dir = state / "runs" / run.run_id
    total_run_bytes = sum(p.stat().st_size for p in run_dir.rglob("*") if p.is_file())
    resolver = SourceResolver(svc)
    sel = SourceSelection(source_kind="base", base_run_id=run.run_id, appid="aidevenv")

    manifest_scoped = prepare_snapshot(
        resolver,
        sel,
        _limits(),
        tmp_path / "snap_scoped",
        verification_mode="scoped_member_and_manifest_seal",
    )
    # Scoped verification reads ONLY manifest+summary (< 5% of total run dir size!)
    assert manifest_scoped.verification_bytes < total_run_bytes // 10

    # Tampering byte 0 (inside aidevenv's own token slice, since 'aidevenv' < 'big_app') MUST be caught!
    for shard in (run_dir / "tokens").glob("tokens-*.bin"):
        data = bytearray(shard.read_bytes())
        data[0] ^= 0xFF
        shard.write_bytes(bytes(data))
    with pytest.raises(TokenScopeError) as tamper_exc:
        prepare_snapshot(
            resolver,
            sel,
            _limits(),
            tmp_path / "snap_tamper",
            verification_mode="scoped_member_and_manifest_seal",
        )
    assert tamper_exc.value.code == "TOKEN_SHARD_DIGEST_MISMATCH"


def test_b3_coordinated_launch_transactional_reuse_and_explicit_retry(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    (inputs / "u.csv").write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        'h1,aidevenv,2026-11-25T08:00:00Z,5,"{""model"":""GLM-5.2"",""messages"":[{""role"":""user"",""content"":""hello""}]}"\n',
        encoding="utf-8",
    )
    svc = MonitoringService(inputs, state)
    user = UserRunService(svc)
    u_rec = user.submit(
        Submit(submission_key="u1", file_ref="u.csv", common_name="GLM-5.2", model_id="GLM-5.2")
    )
    for _ in range(6):
        if svc.processor.process_next() is None and user.process_next() is None:
            break
    ready = user.receipt(u_rec.user_run_id)
    assert ready.state.value == "ready" and ready.index_revision is not None

    app = create_app(svc, start_worker=False)
    headers = {"X-TokenScope-Service-Instance": user.service_id}
    with TestClient(app) as client:
        # Capabilities advertises coordinated launch
        caps = client.get("/diagnostics/v3/capabilities").json()
        assert caps["coordinated_launch_enabled"] is True

        # Missing expected_index_revision -> 422
        bad_resp = client.post(
            "/diagnostics/v3/coordinated-launches",
            headers=headers,
            json={
                "submission_key": "cl-bad",
                "source": {
                    "source_kind": "user_v2",
                    "user_run_id": ready.user_run_id,
                    "appid": "aidevenv",
                    "window": None,
                    "expected_index_revision": None,
                },
                "direction": "low_hit",
                "discovery_mode": "automatic",
                "mode": "reuse_or_create",
                "previous_attempt_id": None,
            },
        )
        assert bad_resp.status_code == 422

        # First valid launch -> 202 created
        req_body = {
            "submission_key": "cl-click-1",
            "source": {
                "source_kind": "user_v2",
                "user_run_id": ready.user_run_id,
                "appid": "aidevenv",
                "window": None,
                "expected_index_revision": ready.index_revision,
            },
            "direction": "low_hit",
            "discovery_mode": "automatic",
            "mode": "reuse_or_create",
            "previous_attempt_id": None,
        }
        r1 = client.post("/diagnostics/v3/coordinated-launches", headers=headers, json=req_body)
        assert r1.status_code == 202
        d1 = r1.json()
        assert d1["launch_status"] == "created"
        assert d1["attempt_number"] == "1"

        # Double-click / second tab with DIFFERENT submission_key -> 200 reused_active (same prep!)
        req_body_2 = {**req_body, "submission_key": "cl-click-2"}
        r2 = client.post("/diagnostics/v3/coordinated-launches", headers=headers, json=req_body_2)
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["launch_status"] == "reused_active"
        assert d2["launch_id"] == d1["launch_id"]
        assert d2["preparation_id"] == d1["preparation_id"]

        # Read-only lookup by reuse_key works without creating a new task
        r_get = client.get(
            "/diagnostics/v3/coordinated-launches",
            params={"reuse_key": d1["reuse_key"]},
            headers=headers,
        )
        assert r_get.status_code == 200
        assert r_get.json()["launch_id"] == d1["launch_id"]

        # Cancel preparation -> terminal -> reuse_or_create reports existing_terminal; explicit retry -> attempt 2
        client.post(f"/diagnostics/v3/source-preparations/{d1['preparation_id']}/cancel", headers=headers)
        r3 = client.post(
            "/diagnostics/v3/coordinated-launches",
            headers=headers,
            json={**req_body, "submission_key": "cl-click-3"},
        )
        assert r3.status_code == 200
        assert r3.json()["launch_status"] == "existing_terminal"
        assert r3.json()["retry_allowed"] is True

        r_retry = client.post(
            "/diagnostics/v3/coordinated-launches",
            headers=headers,
            json={
                **req_body,
                "submission_key": "cl-retry-1",
                "mode": "retry",
                "previous_attempt_id": d1["launch_id"],
            },
        )
        assert r_retry.status_code == 202
        d_retry = r_retry.json()
        assert d_retry["launch_status"] == "created"
        assert d_retry["attempt_number"] == "2"
        assert d_retry["parent_attempt_id"] == d1["launch_id"]
        assert d_retry["preparation_id"] != d1["preparation_id"]
