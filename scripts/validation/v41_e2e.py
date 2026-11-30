"""Local real HTTP/worker acceptance, bounded synthetic inputs, exclusive state."""

import argparse
import csv
import hashlib
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from tokenscope.domain import DEFAULT_SETTINGS
from tokenscope.ingestion.csv_reader import REQUIRED_COLUMNS
from tokenscope.monitoring.ma.ingest import COLUMNS

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "http://127.0.0.1:18002"


def save(path, value):
    with path.open("x") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)


def request(path, instance=None, body=None, method=None):
    headers = {"Content-Type": "application/json"}
    if instance:
        headers.update(
            {"X-TokenScope-Instance-Id": instance, "X-TokenScope-Service-Instance": instance}
        )
    req = urllib.request.Request(
        ORIGIN + path,
        headers=headers,
        data=None if body is None else json.dumps(body).encode(),
        method=method,
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def wait(path, instance, field="state"):
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        value = request(path, instance)
        if value[field] not in {
            "accepted",
            "base_pending",
            "indexing",
            "queued",
            "running",
            "preparing",
        }:
            return value
        time.sleep(0.3)
    raise RuntimeError("Acceptance harness deadline; not a product timeout")


def generate(folder):
    folder.mkdir()
    cases = []
    for index, (model, settings) in enumerate(DEFAULT_SETTINGS.items()):
        slug = f"model-{index}"
        common = next((a for a in settings.model_aliases if a != model and not a.islower()), model)
        # Enough complete blocks for even the largest configured B; no target gain.
        repeats = max(200, settings.block_size)
        rows = []
        for appid in ("synthetic.v41.a", "synthetic.v41.b"):
            for i in range(8):
                body = {
                    "model": model,
                    "messages": [
                        {
                            "role": "system",
                            "content": f"当前时间：2026/11/24 09:00:{i:02d}\n"
                            + "稳定工作规则。" * repeats,
                        },
                        {"role": "user", "content": "请根据规则回答。"},
                    ],
                }
                rows.append(
                    [
                        f"{appid}-{i}",
                        appid,
                        f"2026-11-24T01:00:{i:02d}Z",
                        "5",
                        json.dumps(body, ensure_ascii=False),
                    ]
                )
        with (folder / (slug + ".csv")).open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(REQUIRED_COLUMNS)
            writer.writerows(rows)
        raw = rows[0][-1]
        for role, hour in (("pre", "00"), ("now", "01")):
            with (folder / (slug + "-" + role + ".csv")).open("w", newline="") as f:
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
        cases.append(dict(model=model, common=common, slug=slug, file=slug + ".csv"))
    return cases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("dist", type=Path)
    args = parser.parse_args()
    output, dist = args.output.resolve(), args.dist.resolve()
    assert output.is_relative_to(ROOT / "artifacts/validation/simulator-v41")
    assert (
        dist.is_relative_to(ROOT / "artifacts/validation/simulator-v41")
        and (dist / "index.html").is_file()
    )
    for port in (18002, 18141):
        with socket.socket() as sock:
            assert sock.connect_ex(("127.0.0.1", port)) != 0, f"Old service still on {port}"
    output.mkdir(parents=True, exist_ok=False)
    cases = generate(output / "inputs")
    command = [
        sys.executable,
        "-m",
        "tokenscope.cli",
        "--input-root",
        str(output / "inputs"),
        "--state-root",
        str(output / "state"),
        "--asset-root",
        str(ROOT),
        "--cpu-budget",
        "2",
        "serve",
        "--host",
        "127.0.0.1",
        "--port",
        "18002",
        "--viewer-root",
        str(dist),
    ]
    with (output / "server.log").open("x") as log:
        server = subprocess.Popen(
            command,
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    save(output / "server.json", dict(pid=server.pid, command=command, origin=ORIGIN))
    try:
        for _ in range(100):
            try:
                instance = request("/diagnostics/v3/capabilities")["service_instance_id"]
                break
            except OSError:
                assert server.poll() is None
                time.sleep(0.1)
        else:
            raise RuntimeError("Server failed to start")
        results = []
        for case in cases:
            slug = case["slug"]
            submitted = request(
                "/monitoring/user-v2/runs",
                instance,
                dict(
                    submission_key=slug,
                    file_ref=case["file"],
                    common_name=case["common"],
                    model_id=case["model"],
                ),
            )
            user_id = submitted["user_run_id"]
            ready = wait("/monitoring/user-v2/runs/" + user_id, instance)
            assert ready["state"] == "ready", ready
            base = request("/analysis-runs/" + ready["base_run_id"], instance)
            save(output / (slug + "-base.json"), base)
            ranking = request(f"/monitoring/user-v2/runs/{user_id}/rankings", instance)
            save(output / (slug + "-ranking.json"), ranking)
            assert len(ranking["rows"]) == 2
            snapshots = {}
            for row in ranking["rows"]:
                p, h, c = (
                    int(row[k])
                    for k in (
                        "total_prompt_tokens",
                        "total_ideal_cached_tokens",
                        "total_ideal_compute_tokens",
                    )
                )
                assert p == h + c
                snapshot = request(
                    f"/analysis-runs/{ready['base_run_id']}/view-snapshot?appid=" + row["appid"],
                    instance,
                )
                assert snapshot["identity"]["model_id"] == case["model"]
                snapshots[row["appid"]] = snapshot
            save(output / (slug + "-snapshots.json"), snapshots)
            prep = request(
                "/diagnostics/v3/source-preparations",
                instance,
                {
                    "submission_key": slug,
                    "source": {
                        "source_kind": "user_v2",
                        "user_run_id": user_id,
                        "appid": "synthetic.v41.a",
                        "expected_index_revision": ready["index_revision"],
                    },
                },
            )
            prep_id = prep["preparation_id"]
            assert (
                wait(f"/diagnostics/v3/source-preparations/{prep_id}", instance)["state"]
                == "completed"
            )
            task = request(
                "/diagnostics/v3/tasks", instance, dict(submission_key=slug, preparation_id=prep_id)
            )
            task_id = task["task_id"]
            execution = wait(f"/diagnostics/v3/tasks/{task_id}", instance)
            assert execution["state"] == "completed", execution
            report = request(f"/diagnostics/v3/tasks/{task_id}/report", instance)
            save(output / (slug + "-report.json"), report)
            assert report["recommendations"], report
            for recommendation in report["recommendations"]:
                for window in recommendation["windows"]:
                    assert window["complete"]
                    for side in ("before", "after"):
                        assert int(window[side]["p"]) == int(window[side]["h"]) + int(
                            window[side]["c"]
                        )
            ma = request(
                "/monitoring/ma/runs",
                instance,
                dict(
                    submission_key=slug,
                    pre_file_ref=slug + "-pre.csv",
                    now_file_ref=slug + "-now.csv",
                    model_standard_name=case["common"],
                    model_id=case["model"],
                    pre_start="2026-11-24T00:00:00Z",
                    now_start="2026-11-24T01:00:00Z",
                    now_end="2026-11-24T02:00:00Z",
                ),
            )
            ma_id = ma["ma_run_id"]
            assert wait(f"/monitoring/ma/runs/{ma_id}", instance)["state"] == "completed"
            ma_snapshot = request(
                f"/monitoring/ma/runs/{ma_id}/instances/synthetic-instance", instance
            )
            save(output / (slug + "-ma.json"), ma_snapshot)
            assert ma_snapshot["runtime"]["settings"]["model_id"] == case["model"]
            results.append(
                {
                    **case,
                    "user": user_id,
                    "base": ready["base_run_id"],
                    "task": task_id,
                    "ma": ma_id,
                    "index_revision": ready["index_revision"],
                }
            )
            print(case["model"], "user/diagnostic/MA PASS", flush=True)
        assert request("/diagnostics/v2/capabilities")["execution_enabled"] is False
        save(
            output / "BACKEND_PASS.json",
            dict(
                status="PASS",
                instance=instance,
                cases=results,
                browser="PENDING",
                scope="local_synthetic_not_deployment_evidence",
            ),
        )
        save(
            output / "candidate.json",
            {
                "version": request("/version"),
                "instance": instance,
                "source_sha256": {
                    str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for folder in (ROOT / "src", ROOT / "apps/viewer/src")
                    for p in folder.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts
                },
                "dist_sha256": {
                    str(p.relative_to(dist)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in dist.rglob("*")
                    if p.is_file()
                },
            },
        )
        print(output, flush=True)
    except BaseException as error:
        save(output / "FAIL.json", dict(error=str(error), server_pid=server.pid))
        raise


if __name__ == "__main__":
    main()
