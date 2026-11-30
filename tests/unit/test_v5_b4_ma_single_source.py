"""B4 tests: MA single-source internal 2-hour windowing, multi-hour guard, and dual-file parity."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from tokenscope.api.app import create_app
from tokenscope.monitoring.ma.contracts import Submit as MaDualSubmit
from tokenscope.monitoring.ma.pipeline import verify
from tokenscope.monitoring.ma.service import MaService
from tokenscope.monitoring.ma.single_source import MaSingleSourceSubmit
from tokenscope.monitoring.service import MonitoringService


def test_b4_single_source_matches_equivalent_dual_file_run(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    header = "instance_uuid,hash_id,appid,request_time,model_handle_start_time,prompt_tokens,cached_tokens,completion_tokens,request_input\n"
    body1 = '{""model"":""GLM-5.2"",""top_p"":.8,""messages"":[{""role"":""user"",""content"":""shared system prefix repeated across requests for ma cache""}]}'
    body2 = '{""model"":""GLM-5.2"",""messages"":[{""role"":""user"",""content"":""shared system prefix repeated across requests for ma cache""}]}'
    pre_rows = (
        f'u1,h1,app1,2026-11-25T08:15:00Z,2026-11-25T08:15:01Z,25,0,5,"{body1}"\n'
        f'u1,h2,app1,2026-11-25T08:59:59Z,2026-11-25T08:59:59.5Z,25,10,5,"{body2}"\n'
    )
    # Boundary test: exact 09:00:00Z belongs to `now`!
    now_rows = (
        f'u1,h3,app1,2026-11-25T09:00:00Z,2026-11-25T09:00:01Z,25,20,5,"{body2}"\n'
        f'u1,h4,app1,2026-11-25T09:45:00Z,2026-11-25T09:45:01Z,25,20,5,"{body1}"\n'
    )
    (inputs / "pre.csv").write_text(header + pre_rows, encoding="utf-8")
    (inputs / "now.csv").write_text(header + now_rows, encoding="utf-8")
    (inputs / "combined_2h.csv").write_text(header + pre_rows + now_rows, encoding="utf-8")

    svc = MonitoringService(inputs, state)
    ma = MaService(svc)

    dual_rec = ma.submit(
        MaDualSubmit(
            submission_key="ma-dual-1",
            pre_file_ref="pre.csv",
            now_file_ref="now.csv",
            model_standard_name="GLM-5.2",
            model_id="GLM-5.2",
            pre_start="2026-11-25T08:00:00Z",
            now_start="2026-11-25T09:00:00Z",
            now_end="2026-11-25T10:00:00Z",
        )
    )
    assert ma.processor.process_next().state == "completed"

    single_rec = ma.submit_single_source(
        MaSingleSourceSubmit(
            submission_key="ma-single-1",
            file_ref="combined_2h.csv",
            model_standard_name="GLM-5.2",
            model_id="GLM-5.2",
        )
    )
    done_single = ma.processor.process_next()
    assert done_single is not None and done_single.state == "completed"

    # Verify schema_version 1.1.0 seal & window_manifest conservation
    single_dir = state / "ma" / "runs" / single_rec.ma_run_id
    verified = verify(single_dir, single_rec.ma_run_id)
    assert verified["ma_run_id"] == single_rec.ma_run_id
    wm = json.loads((single_dir / "window_manifest.json").read_text())
    assert wm["schema_version"] == "1.1.0"
    assert wm["pre_count"] == "2"
    assert wm["now_count"] == "2"
    assert wm["outside_window_count"] == "0"
    assert wm["records_read"] == "4"

    # Exact parity on UUIDs, coverage, real & ideal totals between single-file and dual-file!
    snap_dual = ma.snapshot(dual_rec.ma_run_id, "u1")
    snap_single = ma.snapshot(single_rec.ma_run_id, "u1")
    assert snap_single.instance.coverage == snap_dual.instance.coverage
    assert snap_single.instance.ideal == snap_dual.instance.ideal
    assert snap_single.instance.real == snap_dual.instance.real
    assert snap_single.instance.paired_ideal == snap_dual.instance.paired_ideal
    # Single-file run also hit B2a encoding cache populated by dual-file run!
    ec = snap_single.runtime["resource_telemetry"]["encoding_cache"]
    assert ec["l1_hits"] == "4"
    assert ec["misses"] == "0"


def test_b4_multi_hour_file_guard_and_explicit_override_api(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    header = "instance_uuid,hash_id,appid,request_time,model_handle_start_time,prompt_tokens,cached_tokens,completion_tokens,request_input\n"
    body = '{""model"":""GLM-5.2"",""messages"":[{""role"":""user"",""content"":""hi""}]}'
    # Spans 3 hours (08:xx, 09:xx, 10:00:00Z boundary is outside [08,10)!)
    rows = (
        f'u1,h1,app1,2026-11-25T08:10:00Z,2026-11-25T08:10:01Z,10,0,5,"{body}"\n'
        f'u1,h2,app1,2026-11-25T09:10:00Z,2026-11-25T09:10:01Z,10,0,5,"{body}"\n'
        f'u1,h3,app1,2026-11-25T10:00:00Z,2026-11-25T10:00:01Z,10,0,5,"{body}"\n'
    )
    (inputs / "long_3h.csv").write_text(header + rows, encoding="utf-8")

    svc = MonitoringService(inputs, state)
    app = create_app(svc, start_worker=False)
    headers = {"X-TokenScope-Instance-Id": app.state.user.service_id}

    with TestClient(app) as client:
        # Auto mode with outside-window row MUST reject with 422 AMBIGUOUS_MULTI_HOUR_FILE + details
        r_err = client.post(
            "/monitoring/ma/single-source-runs",
            headers=headers,
            json={
                "submission_key": "ma-long-auto",
                "file_ref": "long_3h.csv",
                "model_standard_name": "GLM-5.2",
                "model_id": "GLM-5.2",
                "source_timezone": "UTC",
                "window_override": None,
                "outside_window_policy": "reject",
            },
        )
        assert r_err.status_code == 422
        err = r_err.json()["error"]
        assert err["code"] == "AMBIGUOUS_MULTI_HOUR_FILE"
        assert err["details"]["outside_window_count"] == "1"
        assert len(err["details"]["hourly_buckets"]) == 3

        # Explicit window_override + record_and_exclude succeeds and records exact outside_window_count!
        r_ok = client.post(
            "/monitoring/ma/single-source-runs",
            headers=headers,
            json={
                "submission_key": "ma-long-explicit",
                "file_ref": "long_3h.csv",
                "model_standard_name": "GLM-5.2",
                "model_id": "GLM-5.2",
                "source_timezone": "UTC",
                "window_override": {
                    "pre_start": "2026-11-25T08:00:00Z",
                    "now_start": "2026-11-25T09:00:00Z",
                    "now_end": "2026-11-25T10:00:00Z",
                },
                "outside_window_policy": "record_and_exclude",
            },
        )
        assert r_ok.status_code == 202
        ma_run_id = r_ok.json()["ma_run_id"]
        assert app.state.ma.processor.process_next().state == "completed"
        wm = json.loads((state / "ma" / "runs" / ma_run_id / "window_manifest.json").read_text())
        assert wm["records_read"] == "3"
        assert wm["pre_count"] == "1"
        assert wm["now_count"] == "1"
        assert wm["outside_window_count"] == "1"
