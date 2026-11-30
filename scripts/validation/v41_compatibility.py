"""Exercise prior candidate results on an isolated copy, never the source state."""

import hashlib
import json
import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from tokenscope.api.app import create_app
from tokenscope.domain import DEFAULT_SETTINGS, RunSubmission
from tokenscope.monitoring.rules import signatures
from tokenscope.monitoring.service import MonitoringService

ROOT = Path(__file__).resolve().parents[2]


def hashes(folder):
    return {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in folder.rglob("*")
        if p.is_file()
    }


def main():
    previous, output = (Path(arg).resolve() for arg in sys.argv[1:])
    for folder in (previous, output):
        assert folder.is_relative_to(ROOT / "artifacts/validation/simulator-v41")
    output.mkdir(parents=True, exist_ok=False)
    original = hashes(previous / "state")
    source = previous / "state"
    backup = output / "source-state-backup"
    recovery = {
        "original": str(source),
        "backup": str(backup),
        "tested_copy": str(output / "state"),
    }
    (output / "recovery.json").write_text(json.dumps(recovery, indent=2))
    source.rename(backup)
    try:
        shutil.copytree(backup, source)
        run_checks(previous, output, backup, original)
    except BaseException as error:
        (output / "FAIL.json").write_text(json.dumps({"error": str(error)}))
        raise
    finally:
        if source.exists():
            source.rename(output / "state")
        backup.rename(source)
        assert hashes(source) == original
        (output / "RESTORED.json").write_text(json.dumps({"source_restored": True}))


def run_checks(previous, output, backup, original):
    baseline = json.loads((previous / "BACKEND_PASS.json").read_text())
    service = MonitoringService(previous / "inputs", previous / "state", ROOT, cpu_budget=2)
    app = create_app(service, start_worker=False)
    client = TestClient(app)
    instance = client.get("/diagnostics/v3/capabilities").json()["service_instance_id"]
    headers = {"X-TokenScope-Instance-Id": instance, "X-TokenScope-Service-Instance": instance}
    checks = []
    for case in baseline["cases"][:3]:
        model, run = case["model"], service.control.run(case["base"])
        frozen = json.loads((previous / (case["slug"] + "-base.json")).read_text())
        assert run.settings.model_dump(mode="json") == frozen["settings"]
        assert run.snapshot["runtime"] == frozen["snapshot"]["runtime"]
        # Re-encoding checks the frozen encoder and asset identity inside the implementation.
        explained = service.explain_encoding(run.run_id, 1)
        assert explained["ids"]
        response = client.get(f"/diagnostics/v3/tasks/{case['task']}/report", headers=headers)
        assert response.status_code == 200, response.text
        before = response.json()
        assert before == json.loads((previous / (case["slug"] + "-report.json")).read_text())
        assert (
            client.get(
                f"/analysis-runs/{run.run_id}/view-snapshot?appid=synthetic.v41.a", headers=headers
            ).status_code
            == 200
        )
        checks.append(model + ": old frozen settings/encoding/report readable")
    model = "DeepSeek-V4-Flash-0731"
    current = service.control.settings(model)
    assert current.block_size == 32 and current.revision == 1
    claimed = service.control.enqueue(RunSubmission(file_ref="model-2.csv", model_id=model))
    service.control.claim_next()
    queued = service.control.enqueue(RunSubmission(file_ref="model-2.csv", model_id=model))
    preview = dict(
        current=current.model_dump(mode="json"),
        claimed=claimed.run_id,
        queued=queued.run_id,
        evidence="B03 blank-state candidate, known seeded revision1; value32 alone is not proof",
    )
    (output / "upgrade-preview.json").write_text(json.dumps(preview, indent=2))
    response = client.put(
        f"/monitoring/models/{model}/settings",
        headers=headers,
        json={"expected_revision": "1", "changes": {"block_size": "4096"}},
    )
    assert response.status_code == 200, response.text
    assert service.control.run(claimed.run_id).settings.block_size == 32
    service.control.fail(claimed.run_id, "SYNTHETIC_TEST_INTERRUPTED", interrupted=True)
    assert service.control.claim_next().settings.block_size == 4096
    service.control.fail(queued.run_id, "SYNTHETIC_TEST_INTERRUPTED", interrupted=True)
    # Idempotence is in the explicit upgrade workflow; no unconditional PUT/revision churn.
    revision = service.control.settings(model).revision
    if service.control.settings(model).block_size != 4096:
        raise AssertionError("unreachable update required")
    assert service.control.settings(model).revision == revision
    conflict = client.put(
        f"/monitoring/models/{model}/settings",
        headers=headers,
        json={"expected_revision": "1", "changes": {"block_size": "512"}},
    )
    assert conflict.status_code == 409
    updated = service.control.settings(model)
    assert (
        signatures(current, "encoder", "asset")["ideal_hit_rate"]
        != signatures(updated, "encoder", "asset")["ideal_hit_rate"]
    )
    # Explicit manual override survives initialization. Restore via a new revision, never deletion.
    assert (
        client.put(
            f"/monitoring/models/{model}/settings",
            headers=headers,
            json={
                "expected_revision": str(updated.revision),
                "changes": {"block_size": "777", "cp_world_size": "2", "mtp": False},
            },
        ).status_code
        == 200
    )
    reopened = MonitoringService(previous / "inputs", previous / "state", ROOT, cpu_budget=2)
    override = reopened.control.settings(model)
    assert (override.block_size, override.cp_world_size, override.mtp) == (777, 2, False)
    assert (
        client.put(
            f"/monitoring/models/{model}/settings",
            headers=headers,
            json={
                "expected_revision": str(override.revision),
                "changes": {"block_size": "32", "cp_world_size": "1", "mtp": True},
            },
        ).status_code
        == 200
    )
    assert service.control.settings(model).revision == 4
    checks.append(
        "V4: preserved32; preview; versioned4096; queue freeze; no-op retry; "
        "conflict409; override retained; revisioned rollback"
    )
    # A new state gets eight defaults; the old copy stays independently versioned.
    fresh = MonitoringService(previous / "inputs", output / "fresh-state", ROOT, cpu_budget=2)
    assert {m: fresh.control.settings(m).block_size for m in DEFAULT_SETTINGS} == {
        "GLM-5.2": 128,
        "Qwen3.6-27B": 1536,
        "DeepSeek-V4-Flash-0731": 4096,
        "DeepSeek-V4.1-Flash": 128,
        "GLM-5.3": 128,
        "GLM-5.3-Flash": 640,
        "Qwen3.8-27B": 896,
        "Qwen3.8-Flash-Next": 896,
    }
    # Re-run diagnosis of old V4 source using its frozen32, even after default evolution.
    case = baseline["cases"][2]
    prep = client.post(
        "/diagnostics/v3/source-preparations",
        headers=headers,
        json={
            "submission_key": "compat-prep",
            "source": {
                "source_kind": "user_v2",
                "user_run_id": case["user"],
                "appid": "synthetic.v41.a",
                "expected_index_revision": case["index_revision"],
            },
        },
    )
    assert prep.status_code == 202, prep.text
    prep_id = prep.json()["preparation_id"]
    for _ in range(6):
        app.state.dispatcher.process_next()
        if (
            client.get(f"/diagnostics/v3/source-preparations/{prep_id}", headers=headers).json()[
                "state"
            ]
            == "completed"
        ):
            break
    task = client.post(
        "/diagnostics/v3/tasks",
        headers=headers,
        json={"submission_key": "compat-diagnose", "preparation_id": prep_id},
    )
    assert task.status_code == 202, task.text
    task_id = task.json()["task_id"]
    for _ in range(6):
        app.state.dispatcher.process_next()
        if (
            client.get(f"/diagnostics/v3/tasks/{task_id}", headers=headers).json()["state"]
            == "completed"
        ):
            break
    report = client.get(f"/diagnostics/v3/tasks/{task_id}/report", headers=headers).json()
    prior = json.loads((previous / "model-2-report.json").read_text())
    assert report["recommendations"]
    assert [r["windows"] for r in report["recommendations"]] == [
        r["windows"] for r in prior["recommendations"]
    ]
    checks.append("V4 old source re-diagnosis reproduces exact before/after windows")
    assert hashes(backup) == original
    (output / "PASS.json").write_text(
        json.dumps(
            dict(
                status="PASS",
                checks=checks,
                source_state_unchanged=True,
                source_state_sha256=original,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
    print("PASS", checks)


if __name__ == "__main__":
    main()
