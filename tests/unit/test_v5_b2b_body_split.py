"""B2b cold/hot body separation tests: BodyChunkWriter, BodyResolver, all 5 consumers & legacy compat."""

import csv
import json
import re
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tokenscope.api.app import create_app
from tokenscope.domain import RunSubmission
from tokenscope.errors import TokenScopeError
from tokenscope.kv_workbench.contracts import AnalysisSubmit, MaRunFull2hSource, ScopePlanSubmit
from tokenscope.kv_workbench.service import KvWorkbenchService
from tokenscope.monitoring.ma.service import MaService
from tokenscope.monitoring.ma.single_source import MaSingleSourceSubmit, WindowOverride
from tokenscope.monitoring.pipeline import verify_seal
from tokenscope.monitoring.service import MonitoringService
from tokenscope.storage.content_store import BodyChunkWriter, open_body_resolver
from tokenscope.user_monitoring.contracts import Submit as UserSubmit
from tokenscope.user_monitoring.service import UserRunService


def _write_user_csv(path: Path, model_name: str = "GLM-V5.2") -> None:
    rows = [
        (
            "u-1",
            "app_b2b",
            "2025-11-24T10:00:00Z",
            120,
            json.dumps(
                {
                    "model": model_name,
                    "messages": [
                        {"role": "system", "content": "Shared B2b system prompt " * 30},
                        {"role": "user", "content": "Question one about KV cache"},
                    ],
                }
            ),
        ),
        (
            "u-2",
            "app_b2b",
            "2025-11-24T10:02:00Z",
            90,
            '{"model":"'
            + model_name
            + '","temperature":.1,"top_p":.8,"messages":[{"role":"system","content":"'
            + ("Shared B2b system prompt " * 30)
            + '"},{"role":"user","content":"Question two with leading-zero repair"}]}',
        ),
    ]
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["hash_id", "appid", "model_handle_start_time", "completion_tokens", "request_input"]
        )
        writer.writerows(rows)


def _write_ma_2h_csv(path: Path, spec: str = "GLM-V5.3-MA", model_id: str = "GLM-5.3") -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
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
        shared = "Shared MA B2b template instructions " * 40
        for idx, (ts, appid, suffix) in enumerate(
            [
                ("2025-11-24T10:15:00Z", "agent-hot", "turn-1"),
                ("2025-11-24T10:45:00Z", "agent-hot", "turn-2"),
                ("2025-11-24T11:10:00Z", "agent-hot", "turn-3"),
                ("2025-11-24T11:40:00Z", "scan-cold", "one-shot"),
            ],
            1,
        ):
            body = json.dumps(
                {
                    "model": model_id,
                    "messages": [
                        {"role": "system", "content": shared if appid == "agent-hot" else f"cold-{idx}"},
                        {"role": "user", "content": suffix},
                    ],
                }
            )
            writer.writerow([spec, "uuid-b2b-1", f"mh-{idx}", appid, ts, ts, "500", "256", "32", body])


def test_body_chunk_writer_rotation_and_d1_locator_schema(tmp_path: Path) -> None:
    bodies_dir = tmp_path / "bodies"
    writer = BodyChunkWriter(bodies_dir, max_chunk_bytes=64)
    c1, o1, l1 = writer.append("A" * 40)
    c2, o2, l2 = writer.append("B" * 40)
    writer.close()

    assert c1 == "bodies-000001.bin"
    assert o1 == 0 and l1 == 40
    assert c2 == "bodies-000002.bin"
    assert o2 == 0 and l2 == 40

    # Re-opening writer continues sequence without overwriting existing chunk files
    writer2 = BodyChunkWriter(bodies_dir, max_chunk_bytes=64)
    c3, o3, l3 = writer2.append("C" * 20)
    writer2.close()
    assert c3 == "bodies-000003.bin"
    assert o3 == 0 and l3 == 20

    # Validate BodyLocator against frozen D1 schema
    schema_path = Path(
        "/home/zhangxiyue/TokenScope/docs/tasks/product-v5/product-optimization/contracts-d1/encoding-storage-1.0.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    db_path = tmp_path / "requests.sqlite3"
    with sqlite3.connect(db_path) as db:
        db.execute(
            """CREATE TABLE request_records (
            source_record_index INTEGER PRIMARY KEY, request_input TEXT NOT NULL,
            raw_sha256 TEXT, effective_sha256 TEXT, json_nodes INTEGER, json_depth INTEGER,
            body_layout TEXT NOT NULL, body_chunk_file TEXT, body_offset_bytes INTEGER,
            body_length_bytes INTEGER)"""
        )
        db.execute(
            "INSERT INTO request_records VALUES (1,'',NULL,NULL,5,2,'indexed_body_chunks_v1',?,?,?)",
            (c1, o1, l1),
        )
    resolver = open_body_resolver(db_path)
    locator = resolver.resolve_locator(1)
    wire = locator.to_wire_dict()
    locator_schema = schema["$defs"]["BodyLocator"]
    assert set(wire.keys()) == set(locator_schema["required"])
    assert wire["layout"] == "indexed_body_chunks_v1"
    assert re.fullmatch(r"^bodies-[0-9]{6,}\.bin$", wire["chunk_file"])
    assert re.fullmatch(r"^[0-9a-f]{64}$", wire["effective_sha256"])
    assert wire["chunk_offset_bytes"] == "0"
    assert wire["chunk_length_bytes"] == "40"
    assert resolver.read_effective_body(1, 1024) == "A" * 40


def test_b2b_end_to_end_all_consumers_and_legacy_inline_compat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    state.mkdir()
    _write_user_csv(inputs / "user_b2b.csv")

    svc = MonitoringService(inputs, state)
    user_svc = UserRunService(svc)

    # 1) Run with B2b indexed_body_chunks_v1 (default)
    monkeypatch.setenv("TOKENSCOPE_BODY_STORAGE_MODE", "indexed_body_chunks_v1")
    rec = user_svc.submit(
        UserSubmit(
            submission_key="b2b-u1",
            common_name="GLM-V5.2",
            model_id="GLM-5.2",
            file_ref="user_b2b.csv",
        )
    )
    for _ in range(10):
        d1 = svc.processor.process_next()
        d2 = user_svc.process_next()
        if d1 is None and d2 is None:
            break
    ready = user_svc.receipt(rec.user_run_id)
    assert ready.state.value == "ready"
    run_id = ready.base_run_id
    assert run_id is not None

    run_dir = state / "runs" / run_id
    bodies_file = run_dir / "bodies" / "bodies-000001.bin"
    assert bodies_file.is_file() and bodies_file.stat().st_size > 1000

    # Verify SQLite hot table has ZERO inline request_input payload!
    with sqlite3.connect(run_dir / "requests.sqlite3") as db:
        rows = db.execute(
            "SELECT request_input, body_layout, body_chunk_file, body_length_bytes FROM request_records"
        ).fetchall()
    assert len(rows) == 2
    assert all(
        r[0] == ""
        and r[1] == "indexed_body_chunks_v1"
        and r[2] == "bodies-000001.bin"
        and r[3] > 500
        for r in rows
    )

    # Verify seal & resource_telemetry
    sealed = verify_seal(run_dir, run_id)
    disk = sealed["summary"]["resource_telemetry"]["disk"]
    assert disk["body_storage_mode"] == "indexed_body_chunks_v1"
    assert int(disk["body_chunks_bytes"]) == bodies_file.stat().st_size

    # Consumer 1: views detail, body streaming, and slim evidence source_fields derivation
    detail = svc.views.detail(run_id, "app_b2b", 1)
    assert "Shared B2b system prompt" in detail["body_preview"]["text"]
    streamed = b"".join(svc.views.body(run_id, 1)).decode("utf-8")
    assert "Question one about KV cache" in streamed
    ev = svc.views.evidence(run_id, "app_b2b", 1, "source_fields", 0, 20)
    assert len(ev["items"]) > 0

    # Consumer 2: explain_encoding reads from BodyResolver
    explained = svc.explain_encoding(run_id, 2)
    assert len(explained["ids"]) > 0

    # Consumer 3 & 4: B3 coordinated launch & preparation over B2b chunked run
    app = create_app(svc, start_worker=False)
    headers = {"X-TokenScope-Service-Instance": user_svc.service_id}
    with TestClient(app) as client:
        resp = client.post(
            "/diagnostics/v3/coordinated-launches",
            headers=headers,
            json={
                "submission_key": "b2b-coord-1",
                "source": {
                    "source_kind": "user_v2",
                    "user_run_id": ready.user_run_id,
                    "appid": "app_b2b",
                    "window": None,
                    "expected_index_revision": ready.index_revision,
                },
                "direction": "low_hit",
            },
        )
        assert resp.status_code == 202
        launch_id = resp.json()["launch_id"]
        for _ in range(20):
            if app.state.preparation.process_next() is None:
                break
        launch_done = client.get(
            f"/diagnostics/v3/coordinated-launches/{launch_id}", headers=headers
        ).json()
        assert launch_done["preparation_state"] == "completed"
        assert launch_done["diagnosis_state"] == "completed"

    # Corruption & missing-chunk safety checks on a cloned copy
    clone_dir = tmp_path / "clone_run"
    clone_dir.mkdir()
    (clone_dir / "bodies").mkdir()
    (clone_dir / "requests.sqlite3").write_bytes((run_dir / "requests.sqlite3").read_bytes())
    (clone_dir / "bodies" / "bodies-000001.bin").write_bytes(bodies_file.read_bytes())

    # Corrupt 1 byte -> BODY_DIGEST_MISMATCH
    corrupt_bytes = bytearray((clone_dir / "bodies" / "bodies-000001.bin").read_bytes())
    corrupt_bytes[5] ^= 0xFF
    (clone_dir / "bodies" / "bodies-000001.bin").write_bytes(bytes(corrupt_bytes))
    with pytest.raises(TokenScopeError) as exc_corrupt:
        open_body_resolver(clone_dir / "requests.sqlite3").read_effective_body(1, 10_000_000)
    assert exc_corrupt.value.code == "BODY_DIGEST_MISMATCH"

    # Remove chunk file -> BODY_CHUNK_MISSING
    (clone_dir / "bodies" / "bodies-000001.bin").unlink()
    with pytest.raises(TokenScopeError) as exc_missing:
        open_body_resolver(clone_dir / "requests.sqlite3").read_effective_body(1, 10_000_000)
    assert exc_missing.value.code == "BODY_CHUNK_MISSING"

    # 2) Legacy inline compatibility check
    monkeypatch.setenv("TOKENSCOPE_BODY_STORAGE_MODE", "legacy_sqlite_inline")
    legacy_run = svc.submit(
        RunSubmission(submission_key="b2b-legacy-1", model_id="GLM-5.2", file_ref="user_b2b.csv")
    )
    while svc.processor.process_next() is not None:
        pass
    legacy_dir = state / "runs" / legacy_run.run_id
    assert not (legacy_dir / "bodies").exists()
    legacy_detail = svc.views.detail(legacy_run.run_id, "app_b2b", 1)
    assert "Shared B2b system prompt" in legacy_detail["body_preview"]["text"]
    assert len(svc.explain_encoding(legacy_run.run_id, 1)["ids"]) > 0


def test_b2b_ma_and_kv_workbench_consumer_5(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    state.mkdir()
    _write_ma_2h_csv(inputs / "ma_2h_b2b.csv")

    monkeypatch.setenv("TOKENSCOPE_BODY_STORAGE_MODE", "indexed_body_chunks_v1")
    base = MonitoringService(inputs, state)
    ma = MaService(base)
    kv = KvWorkbenchService(base)

    ma_rec = ma.submit_single_source(
        MaSingleSourceSubmit(
            submission_key="ma-b2b-1",
            model_id="GLM-5.3",
            model_standard_name="GLM-V5.3-MA",
            file_ref="ma_2h_b2b.csv",
            window_override=WindowOverride(
                pre_start="2025-11-24T10:00:00Z",
                now_start="2025-11-24T11:00:00Z",
                now_end="2025-11-24T12:00:00Z",
            ),
            outside_window_policy="record_and_exclude",
        )
    )
    ma_done = ma.processor.process_next()
    assert ma_done is not None and ma_done.state == "completed"

    ma_dir = state / "ma" / "runs" / ma_rec.ma_run_id
    assert (ma_dir / "bodies" / "bodies-000001.bin").is_file()
    with sqlite3.connect(ma_dir / "requests.sqlite3") as db:
        inline_lens = [
            len(r[0] or "")
            for r in db.execute("SELECT request_input FROM records WHERE candidate=1").fetchall()
        ]
    assert inline_lens and all(n == 0 for n in inline_lens)

    # Consumer 5: KV Workbench reads hotspot excerpt from B2b chunked MA run seamlessly!
    plan = kv.submit_scope_plan(
        ScopePlanSubmit(
            submission_key="kv-b2b-plan",
            source=MaRunFull2hSource(ma_run_id=ma_rec.ma_run_id),
            selection_seed="seed-b2b",
        )
    )
    while kv.processor.process_next() is not None:
        pass
    plan_done = kv.get_scope_plan(plan.plan_id)
    assert plan_done.state == "completed"

    an = kv.submit_analysis(
        AnalysisSubmit(
            submission_key="kv-b2b-an",
            plan_id=plan_done.plan_id,
            plan_manifest_sha256=plan_done.plan_manifest_sha256 or "",
        )
    )
    while kv.processor.process_next() is not None:
        pass
    an_done = kv.get_analysis(an.analysis_id)
    assert an_done.state == "completed"

    hs = kv.get_hotspots(an_done.analysis_id, "uuid-b2b-1")
    assert len(hs.rows) >= 1
    det = kv.get_hotspot_detail(an_done.analysis_id, "uuid-b2b-1", hs.rows[0].hotspot_id)
    assert "Shared MA B2b template instructions" in det.raw_request_excerpt
