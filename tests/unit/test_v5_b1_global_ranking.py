"""B1 tests: publish-time global catalog, EXACT rational ranking, thresholds and coverage."""

from pathlib import Path

from fastapi.testclient import TestClient

from tokenscope.api.app import create_app
from tokenscope.domain import RunSubmission
from tokenscope.monitoring.service import MonitoringService
from tokenscope.user_monitoring.contracts import Submit
from tokenscope.user_monitoring.global_contracts import GlobalRankQuery, evaluate_long_low
from tokenscope.user_monitoring.service import UserRunService


def test_long_low_exact_integer_boundaries() -> None:
    # Exactly 10,000 mean -> False
    assert evaluate_long_low(1, 10000, 0)["recommended"] is False
    # 10,001 mean and < 50% hit -> True
    assert evaluate_long_low(1, 10001, 5000)["recommended"] is True
    # Exactly 50% hit (2*H == P) -> False
    assert evaluate_long_low(1, 20000, 10000)["recommended"] is False
    # 2*H == P - 1 -> True
    assert evaluate_long_low(1, 20000, 9999)["recommended"] is True
    # Zero denominators -> False
    assert evaluate_long_low(0, 0, 0)["recommended"] is False
    assert evaluate_long_low(5, 0, 0)["recommended"] is False
    # BigInt > 2^53 exact precision
    big_n = 2
    big_p = 9007199254740995  # 2^53 + 3
    big_h = 4503599627370497  # 2*H = 9007199254740994 < P
    rec = evaluate_long_low(big_n, big_p, big_h)
    assert rec["recommended"] is True
    assert rec["small_sample_notice"] is True
    # 2*H = 9007199254740996 > P -> False
    assert evaluate_long_low(big_n, big_p, big_h + 1)["recommended"] is False


def test_b1_global_ranking_multi_service_history_exact_sort_and_api(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()

    # Service A run 1 (two appids: app_short, app_long)
    long_text = "word " * 120
    (inputs / "svc_a_1.csv").write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        f'h1,app_short,2026-11-25T08:00:00Z,5,"{{""model"":""GLM-5.2"",""messages"":[{{""role"":""user"",""content"":""hi""}}]}}"\n'
        f'h2,app_long,2026-11-25T08:01:00Z,5,"{{""model"":""GLM-5.2"",""messages"":[{{""role"":""user"",""content"":""{long_text}""}}]}}"\n',
        encoding="utf-8",
    )
    # Service A run 2 (newer registration for app_short -> becomes default, history_run_count=2)
    (inputs / "svc_a_2.csv").write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        'h3,app_short,2026-11-25T09:00:00Z,5,"{""model"":""GLM-5.2"",""top_p"":.8,""messages"":[{""role"":""user"",""content"":""hello updated""}]}"\n',
        encoding="utf-8",
    )
    # Unbound base run (must show in coverage.unbound_base_runs_count)
    (inputs / "unbound.csv").write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        'hb1,app_unbound,2026-11-25T07:00:00Z,5,"{""model"":""GLM-5.2"",""messages"":[{""role"":""user"",""content"":""base only""}]}"\n',
        encoding="utf-8",
    )

    base = MonitoringService(inputs, state)
    user = UserRunService(base)

    # Run unbound base run
    base.submit(RunSubmission(file_ref="unbound.csv", model_id="GLM-5.2"))
    assert base.processor.process_next().status == "completed"

    # Submit two user runs for service "GLM-5.2"
    r1 = user.submit(
        Submit(
            submission_key="k1",
            file_ref="svc_a_1.csv",
            common_name="GLM-5.2",
            model_id="GLM-5.2",
        )
    )
    r2 = user.submit(
        Submit(
            submission_key="k2",
            file_ref="svc_a_2.csv",
            common_name="GLM-5.2",
            model_id="GLM-5.2",
        )
    )
    # Drive worker loop to completion
    for _ in range(10):
        did_base = base.processor.process_next()
        did_user = user.process_next()
        if did_base is None and did_user is None:
            break

    assert user.receipt(r1.user_run_id).state.value == "ready"
    assert user.receipt(r2.user_run_id).state.value == "ready"

    page = user.global_catalog.query(GlobalRankQuery(sort="mean_input_tokens", direction="desc"))
    assert page.contract_version == "2.2.0"
    assert page.total == "2"
    assert page.coverage.published_user_runs == "2"
    assert page.coverage.default_group_count == "2"
    assert page.coverage.unbound_base_runs_count == "1"
    # app_long has larger mean input than app_short
    assert [r.appid for r in page.rows] == ["app_long", "app_short"]
    # app_short default must come from r2 (newer registration) with history_run_count == "2"
    short_row = page.rows[1]
    assert short_row.source.user_run_id == r2.user_run_id
    assert short_row.history_run_count == "2"

    # Ascending sort reverses primary key
    page_asc = user.global_catalog.query(GlobalRankQuery(sort="mean_input_tokens", direction="asc"))
    assert [r.appid for r in page_asc.rows] == ["app_short", "app_long"]

    # Pagination requires catalog_revision and rejects stale revision with 409
    app = create_app(base)
    with TestClient(app) as client:
        headers = {"X-TokenScope-Instance-Id": user.service_id}
        resp = client.get("/monitoring/user-v2/global-rankings", headers=headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == "2"
        rev = body["catalog_revision"]

        resp_p2 = client.get(
            "/monitoring/user-v2/global-rankings",
            params={"offset": "1", "limit": "1", "catalog_revision": rev},
            headers=headers,
        )
        assert resp_p2.status_code == 200
        assert len(resp_p2.json()["rows"]) == 1

        resp_stale = client.get(
            "/monitoring/user-v2/global-rankings",
            params={"offset": "1", "limit": "1", "catalog_revision": "99999"},
            headers=headers,
        )
        assert resp_stale.status_code == 409
        assert resp_stale.json()["error"]["code"] == "CATALOG_REVISION_CONFLICT"

        # Quality provenance via user-v2 2.2.0 endpoint
        resp_prov = client.get(
            f"/monitoring/user-v2/runs/{r2.user_run_id}/quality-provenance",
            params={"scope": "file"},
            headers=headers,
        )
        assert resp_prov.status_code == 200
        prov = resp_prov.json()
        assert prov["provenance_version"] == "quality-provenance-2"
        assert prov["normalization"]["syntax_repaired_leading_zero"] == "1"
        assert prov["normalization"]["repaired_and_encoded"] == "1"


def test_b1_tie_break_not_reversed_by_direction(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    (inputs / "tie.csv").write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        'h1,app_b,2026-11-25T08:00:00Z,5,"{""model"":""GLM-5.2"",""messages"":[{""role"":""user"",""content"":""same""}]}"\n'
        'h2,app_a,2026-11-25T08:00:00Z,5,"{""model"":""GLM-5.2"",""messages"":[{""role"":""user"",""content"":""same""}]}"\n',
        encoding="utf-8",
    )
    base = MonitoringService(inputs, state)
    user = UserRunService(base)
    user.submit(
        Submit(submission_key="t1", file_ref="tie.csv", common_name="GLM-5.2", model_id="GLM-5.2")
    )
    for _ in range(6):
        if base.processor.process_next() is None and user.process_next() is None:
            break
    desc_rows = user.global_catalog.query(
        GlobalRankQuery(sort="mean_input_tokens", direction="desc")
    ).rows
    asc_rows = user.global_catalog.query(
        GlobalRankQuery(sort="mean_input_tokens", direction="asc")
    ).rows
    # Tie-break on appid is ALWAYS ascending regardless of primary sort direction!
    assert [r.appid for r in desc_rows] == ["app_a", "app_b"]
    assert [r.appid for r in asc_rows] == ["app_a", "app_b"]
