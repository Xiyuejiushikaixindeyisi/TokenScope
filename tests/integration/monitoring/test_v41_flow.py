"""Model additions use normal user/MA/diagnostic dispatch and strict contracts."""

import csv
import json
from pathlib import Path

import pytest
from conftest import csv_bytes, valid_row
from fastapi.testclient import TestClient

from tokenscope.api.app import create_app
from tokenscope.domain import DEFAULT_SETTINGS
from tokenscope.monitoring.ma.ingest import COLUMNS

ROOT = Path(__file__).resolve().parents[3]
MODEL = "DeepSeek-V4.1-Flash"
SERVICE = "DeepSeek-V4.1-Flash-1017-Core-200K"
NEW_MODELS = (MODEL, "GLM-5.3", "GLM-5.3-Flash", "Qwen3.8-27B", "Qwen3.8-Flash-Next")


def dispatch_until(app, client, path, headers, field="state"):
    for _ in range(12):
        response = client.get(path, headers=headers)
        assert response.status_code == 200, response.text
        value = response.json()
        if value[field] not in {"accepted", "base_pending", "indexing", "queued", "running"}:
            return value
        app.state.dispatcher.process_next()
    raise AssertionError("test dispatcher did not finish")


@pytest.mark.parametrize("model", NEW_MODELS)
def test_user_diagnosis_settings_and_contract(service, model):
    common = DEFAULT_SETTINGS[model].model_aliases[-1]
    rows = []
    for appid in ("synthetic.v41.a", "synthetic.v41.b"):
        for i in range(8):
            body = {
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": f"当前时间：2026/11/24 09:00:{i:02d}\n"
                        + "稳定工作规则。" * max(200, DEFAULT_SETTINGS[model].block_size),
                    },
                    {"role": "user", "content": "请回答问题"},
                ],
            }
            rows.append(
                valid_row(
                    hash_id=f"{appid}-{i}",
                    appid=appid,
                    request_input=json.dumps(body),
                    model_handle_start_time=f"2026-11-24T01:00:{i:02d}Z",
                )
            )
    (service.inputs.root / "users.csv").write_bytes(csv_bytes(rows))
    app = create_app(service, start_worker=False)
    client = TestClient(app)
    instance = client.get("/diagnostics/v3/capabilities").json()["service_instance_id"]
    headers = {"X-TokenScope-Instance-Id": instance, "X-TokenScope-Service-Instance": instance}
    payload = dict(submission_key="ds41", file_ref="users.csv", common_name=common, model_id=model)
    response = client.post("/monitoring/user-v2/runs", json=payload, headers=headers)
    assert response.status_code == 202, response.text
    run_id = response.json()["user_run_id"]
    ready = dispatch_until(app, client, "/monitoring/user-v2/runs/" + run_id, headers)
    assert ready["state"] == "ready", ready
    base = ready["base_run_id"]
    snapshot_url = f"/analysis-runs/{base}/view-snapshot?appid=synthetic.v41.a"
    snapshot = client.get(snapshot_url, headers=headers).json()
    assert snapshot["identity"]["model_id"] == model
    (service.state_root / "v41-view-response.json").write_text(json.dumps(snapshot))
    setting = snapshot["provenance"]["settings"]
    assert (
        setting["block_size"] == str(DEFAULT_SETTINGS[model].block_size) and setting["mtp"] is False
    )
    updated = client.put(
        f"/monitoring/models/{model}/settings",
        headers=headers,
        json={"expected_revision": "1", "changes": {"block_size": "256"}},
    )
    assert updated.status_code == 200, updated.text
    assert client.get(snapshot_url, headers=headers).json() == snapshot
    assert (
        client.put(
            f"/monitoring/models/{model}/settings",
            headers=headers,
            json={"expected_revision": "1", "changes": {"block_size": "512"}},
        ).status_code
        == 409
    )
    prep = client.post(
        "/diagnostics/v3/source-preparations",
        headers=headers,
        json={
            "submission_key": "prep",
            "source": {
                "source_kind": "user_v2",
                "user_run_id": run_id,
                "appid": "synthetic.v41.a",
                "expected_index_revision": ready["index_revision"],
            },
        },
    )
    assert prep.status_code == 202, prep.text
    prep_id = prep.json()["preparation_id"]
    assert (
        dispatch_until(app, client, f"/diagnostics/v3/source-preparations/{prep_id}", headers)[
            "state"
        ]
        == "completed"
    )
    task = client.post(
        "/diagnostics/v3/tasks",
        headers=headers,
        json={"submission_key": "diagnose", "preparation_id": prep_id},
    )
    assert task.status_code == 202, task.text
    task_id = task.json()["task_id"]
    assert (
        dispatch_until(app, client, f"/diagnostics/v3/tasks/{task_id}", headers)["state"]
        == "completed"
    )
    report = client.get(f"/diagnostics/v3/tasks/{task_id}/report", headers=headers).json()
    assert report["recommendations"], report
    for recommendation in report["recommendations"]:
        window = recommendation["windows"][0]
        assert window["complete"] and int(window["modified"]) > 0
        for side in ("before", "after"):
            p, h, c = (int(window[side][key]) for key in ("p", "h", "c"))
            assert p == h + c
    # Current product policy is preserved: Token execution dormant, old reads retained.
    assert client.get("/diagnostics/v2/capabilities").json()["execution_enabled"] is False
    assert client.post("/diagnostics/v2/tasks", headers=headers, json={}).status_code == 409
    assert (
        client.post(
            "/monitoring/user-v2/runs", headers=headers, json={**payload, "model_id": "unknown"}
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/monitoring/user-v2/runs/" + run_id, headers={"X-TokenScope-Instance-Id": "wrong"}
        ).status_code
        == 409
    )
    assert app.state.dispatcher.process_next() is None


@pytest.mark.parametrize("model", NEW_MODELS)
def test_new_model_ma_real_pipeline(service, model):
    raw = json.dumps(
        {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": "repeat prefix " * (DEFAULT_SETTINGS[model].block_size * 3),
                }
            ],
        }
    )
    for role, hour in (("pre", "00"), ("now", "01")):
        with (service.inputs.root / f"{role}.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            for i in range(2):
                writer.writerow(
                    dict(
                        instance_uuid="synthetic-instance",
                        hash_id=f"{role}-{i}",
                        appid="synthetic.v41.ma",
                        request_time=f"2026-11-24T{hour}:00:0{i}Z",
                        model_handle_start_time=f"2026-11-24T{hour}:00:0{i}Z",
                        prompt_tokens="100",
                        cached_tokens="25",
                        completion_tokens="5",
                        request_input=raw,
                    )
                )
    app = create_app(service, start_worker=False)
    client = TestClient(app)
    instance = client.get("/diagnostics/v3/capabilities").json()["service_instance_id"]
    headers = {"X-TokenScope-Instance-Id": instance}
    response = client.post(
        "/monitoring/ma/runs",
        headers=headers,
        json=dict(
            submission_key="ma",
            pre_file_ref="pre.csv",
            now_file_ref="now.csv",
            model_standard_name=DEFAULT_SETTINGS[model].model_aliases[-1],
            model_id=model,
            pre_start="2026-11-24T00:00:00Z",
            now_start="2026-11-24T01:00:00Z",
            now_end="2026-11-24T02:00:00Z",
        ),
    )
    assert response.status_code == 202, response.text
    run_id = response.json()["ma_run_id"]
    result = dispatch_until(app, client, f"/monitoring/ma/runs/{run_id}", headers)
    assert result["state"] == "completed", result
    snapshot = client.get(
        f"/monitoring/ma/runs/{run_id}/instances/synthetic-instance", headers=headers
    ).json()
    assert snapshot["runtime"]["settings"]["model_id"] == model
    assert (
        snapshot["runtime"]["parameter_source"]["reference_default_block_size"]
        == DEFAULT_SETTINGS[model].block_size
    )
    assert int(snapshot["instance"]["ideal"]["totals"]["cached_tokens"]) > 0
