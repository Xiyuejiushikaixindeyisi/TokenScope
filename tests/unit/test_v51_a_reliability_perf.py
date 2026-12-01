"""V5.1-A tests: Q38 alias & V5 state compat, early mismatch probe, B2b rejected rows, SQLITE_TMPDIR, fast normalizer."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from tokenscope.domain import (
    DEFAULT_SETTINGS,
    ModelSettings,
    Quality,
    RunSubmission,
    check_model_mismatch_probe,
)
from tokenscope.ingestion.csv_reader import validate_and_normalize_request
from tokenscope.ingestion.normalizer import (
    NORMALIZER_RULE_VERSION,
    measure_json_complexity,
    normalize_leading_zero_json,
)
from tokenscope.monitoring.ma.contracts import Submit
from tokenscope.monitoring.ma.ingest import connect as ma_connect
from tokenscope.monitoring.ma.ingest import ingest as ma_ingest
from tokenscope.monitoring.ma.ingest import initialize as ma_initialize
from tokenscope.monitoring.ma.single_source import ingest_single_source
from tokenscope.monitoring.service import MonitoringService
from tokenscope.monitoring.storage import ControlStore
from tokenscope.storage.content_store import IndexedBodyChunkResolver


def _ref_measure_complexity(raw: str) -> tuple[int, int]:
    """Original character-by-character reference implementation for equivalence verification."""
    depth = max_depth = nodes = 0
    quoted = escaped = scalar = False
    for character in raw:
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
            continue
        if character == '"':
            quoted, scalar = True, False
            nodes += 1
        elif character in "[{":
            depth += 1
            if depth > max_depth:
                max_depth = depth
            nodes += 1
            scalar = False
        elif character in "]}":
            depth -= 1
            scalar = False
        elif character in ",: \t\r\n":
            scalar = False
        elif not scalar:
            scalar = True
            nodes += 1
    return nodes, max_depth


def test_q38_alias_and_v5_state_upgrade_compatibility(tmp_path: Path) -> None:
    q38 = DEFAULT_SETTINGS["Qwen3.8-27B"]
    assert "Qwen-V3.8-27B-Core-200K" in q38.model_aliases
    body = '{"model":"Qwen-V3.8-27B-Core-200K","top_p":.8,"messages":[{"role":"user","content":"hi"}]}'
    norm, nodes, depth = validate_and_normalize_request(body, q38)
    assert norm.repaired is True
    assert nodes > 0 and depth >= 3

    # Simulate an existing V5 (be1951b) control.sqlite3 with old untouched revision=1 Q38 aliases
    db_path = tmp_path / "v5_control.sqlite3"
    store1 = ControlStore(db_path)
    old_q38 = ModelSettings(
        model_id="Qwen3.8-27B",
        revision=1,
        mtp=False,
        block_size=896,
        cache_mode="full_block_approximation",
        model_aliases=("qwen3.8-27b", "Qwen-V3.8-27B"),
    )
    with store1.connect() as db:
        db.execute(
            "UPDATE model_settings SET settings_json=? WHERE model_id='Qwen3.8-27B' AND revision=1",
            (old_q38.model_dump_json(),),
        )
    # Re-open with V5.1 ControlStore -> appends revision=2 while preserving immutable revision=1!
    store2 = ControlStore(db_path)
    upgraded = store2.settings("Qwen3.8-27B")
    assert upgraded.revision == 2
    assert "Qwen-V3.8-27B-Core-200K" in upgraded.model_aliases
    with store2.connect() as db:
        rev1 = ModelSettings.model_validate_json(
            db.execute(
                "SELECT settings_json FROM model_settings WHERE model_id='Qwen3.8-27B' AND revision=1"
            ).fetchone()[0]
        )
        assert rev1.model_aliases == ("qwen3.8-27b", "Qwen-V3.8-27B")


def test_high_model_mismatch_early_warning_in_user_and_ma(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    bad_body = '{"model":"Wrong-Service-Alias-200K","messages":[{"role":"user","content":"hi"}]}'.replace(
        '"', '""'
    )
    rows = ["hash_id,appid,model_handle_start_time,completion_tokens,request_input"]
    for i in range(1050):
        rows.append(f'h{i},app1,2026-12-01T08:00:{i % 60:02d}Z,5,"{bad_body}"')
    (inputs / "wrong_user.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")

    svc = MonitoringService(inputs, state)
    with caplog.at_level(logging.WARNING):
        res = svc.validate_input(RunSubmission(file_ref="wrong_user.csv", model_id="GLM-5.2"))
    assert res["quality"]["records_read"] == 1050
    assert res["quality"]["valid_requests"] == 0
    assert len(res["early_warnings"]) == 1
    warn = res["early_warnings"][0]
    assert warn["code"] == "HIGH_MODEL_MISMATCH_RATIO"
    assert warn["probe_rows"] == 1000
    assert warn["mismatch_count"] == 1000
    assert warn["observed_models"]["Wrong-Service-Alias-200K"] == 1000
    assert warn["unmatched_observed_models"] == ["Wrong-Service-Alias-200K"]
    assert warn["remediation_endpoint"] == "PUT /monitoring/models/GLM-5.2/settings"
    assert "GET /monitoring/models/GLM-5.2/settings" in warn["message"]
    assert "revision" in warn["message"]
    assert "model_aliases" in warn["message"]
    assert "Wrong-Service-Alias-200K" in caplog.text


def test_quality_conserve_validator_and_probe_unmatched_filtering() -> None:
    with pytest.raises(ValidationError):
        Quality(records_read=10, valid_requests=5, skipped_rows=1)
    with pytest.raises(ValidationError):
        Quality(records_read=10, valid_requests=5, skipped_rows=5, duplicate_hash_id_rows=6)
    ok = Quality(records_read=10, valid_requests=8, skipped_rows=2, duplicate_hash_id_rows=1)
    assert ok.records_read == 10

    q38 = DEFAULT_SETTINGS["Qwen3.8-27B"]
    warn = check_model_mismatch_probe(
        100,
        95,
        {
            "Qwen-V3.8-27B-64K": 60,
            "Qwen-V3.8-27B-128K": 35,
            "Qwen-V3.8-27B-Core-200K": 5,
        },
        q38,
    )
    assert warn is not None
    assert warn["unmatched_observed_models"] == ["Qwen-V3.8-27B-64K", "Qwen-V3.8-27B-128K"]
    assert warn["remediation_endpoint"] == "PUT /monitoring/models/Qwen3.8-27B/settings"
    assert "GET" in warn["remediation_hint"] and "PUT" in warn["remediation_hint"]


def test_b2b_rejected_ma_rows_never_inline_large_bodies_and_keep_v5_compat(tmp_path: Path) -> None:
    big_filler = "x" * 50_000
    rejected_body = json.dumps(
        {
            "model": "UNKNOWN-MISMATCH-MODEL",
            "messages": [{"role": "user", "content": big_filler}],
        }
    ).replace('"', '""')
    valid_body = json.dumps(
        {"model": "Qwen-V3.8-27B-Core-200K", "messages": [{"role": "user", "content": "ok"}]}
    ).replace('"', '""')
    header = (
        "instance_uuid,hash_id,appid,request_time,model_handle_start_time,"
        "prompt_tokens,cached_tokens,completion_tokens,request_input\n"
    )
    # 80 rejected rows * 50 KB = ~4 MB raw bodies + 2 valid rows
    lines = [header]
    lines.append(
        f'uuid-1,hv1,app1,2026-12-01T08:10:00Z,2026-12-01T08:10:01Z,10,0,5,"{valid_body}"\n'
    )
    for i in range(80):
        lines.append(
            f'uuid-1,hr{i},app1,2026-12-01T09:10:00Z,2026-12-01T09:10:01Z,10,0,5,"{rejected_body}"\n'
        )
    lines.append(
        f'uuid-1,hv2,app1,2026-12-01T09:20:00Z,2026-12-01T09:20:01Z,10,0,5,"{valid_body}"\n'
    )
    src = tmp_path / "ma_single.csv"
    src.write_text("".join(lines), encoding="utf-8")

    # 1. Single-source MA ingest
    db1 = tmp_path / "single" / "requests.sqlite3"
    db1.parent.mkdir()
    ma_initialize(db1)
    ingest_single_source(
        db1,
        src,
        model_standard_name="Qwen-V3.8-27B-Core-200K",
        settings=DEFAULT_SETTINGS["Qwen3.8-27B"],
        pre_start_utc="2026-12-01T08:00:00Z",
        now_start_utc="2026-12-01T09:00:00Z",
        now_end_utc="2026-12-01T10:00:00Z",
    )
    # SQLite DB must stay tiny (< 256 KB), NOT 4+ MB!
    assert db1.stat().st_size < 256 * 1024
    with ma_connect(db1, readonly=True) as con:
        rej = list(con.execute("SELECT request_input, body_layout, body_length_bytes FROM records WHERE candidate=0"))
        assert len(rej) == 80
        assert all(r["request_input"] is None and r["body_layout"] == "rejected_omitted_v1" for r in rej)
        assert all(r["body_length_bytes"] >= 50_000 for r in rej)
        ok = list(con.execute("SELECT body_layout, body_chunk_file, body_offset_bytes, body_length_bytes, request_input FROM records WHERE candidate=1"))
        assert len(ok) == 2
        assert all(r["body_layout"] == "indexed_body_chunks_v1" for r in ok)
        assert IndexedBodyChunkResolver.read_from_row(db1.parent / "bodies", dict(ok[0])) == json.dumps(
            {"model": "Qwen-V3.8-27B-Core-200K", "messages": [{"role": "user", "content": "ok"}]}
        )

    # 2. Dual-file MA ingest
    now_csv = tmp_path / "now_only.csv"
    now_csv.write_text(
        header
        + "".join(
            f'uuid-1,hr{i},app1,2026-12-01T09:10:00Z,2026-12-01T09:10:01Z,10,0,5,"{rejected_body}"\n'
            for i in range(40)
        ),
        encoding="utf-8",
    )
    db2 = tmp_path / "dual" / "requests.sqlite3"
    db2.parent.mkdir()
    ma_initialize(db2)
    binding = Submit(
        submission_key="k1",
        pre_file_ref="pre.csv",
        now_file_ref="now.csv",
        pre_start="2026-12-01T08:00:00Z",
        now_start="2026-12-01T09:00:00Z",
        now_end="2026-12-01T10:00:00Z",
        model_standard_name="Qwen-V3.8-27B-Core-200K",
        model_id="Qwen3.8-27B",
    )
    ma_ingest(db2, now_csv, "now", binding, DEFAULT_SETTINGS["Qwen3.8-27B"])
    assert db2.stat().st_size < 256 * 1024

    # 3. V5 legacy inline SQLite compatibility: old rows with body_layout='legacy_sqlite_inline' remain readable
    legacy_row = {
        "body_layout": "legacy_sqlite_inline",
        "request_input": '{"model":"GLM-5.2","messages":[{"role":"user","content":"legacy"}]}',
    }
    assert IndexedBodyChunkResolver.read_from_row(db1.parent / "bodies", legacy_row) == legacy_row["request_input"]


def test_compose_yaml_and_service_sqlite_tmpdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    compose = Path(__file__).resolve().parents[2] / "deploy/monitoring/compose.yaml"
    text = compose.read_text(encoding="utf-8")
    assert "SQLITE_TMPDIR: /state/.sqlite_tmp" in text

    target_tmp = tmp_path / "custom_sqlite_tmp"
    monkeypatch.setenv("SQLITE_TMPDIR", str(target_tmp))
    inputs = tmp_path / "in"
    state = tmp_path / "st"
    inputs.mkdir()
    MonitoringService(inputs, state)
    assert target_tmp.is_dir()

    # Without env var, defaults to <state_root>/.sqlite_tmp
    monkeypatch.delenv("SQLITE_TMPDIR", raising=False)
    state2 = tmp_path / "st2"
    MonitoringService(inputs, state2)
    assert os.environ["SQLITE_TMPDIR"] == str(state2.resolve() / ".sqlite_tmp")
    assert (state2 / ".sqlite_tmp").is_dir()


def test_fast_normalizer_adversarial_edge_cases_and_complexity_equivalence() -> None:
    cases = [
        # Root temperature & top_p with string literal traps & escaped quotes/backslashes
        (
            '{"model":"Qwen-V3.8-27B-Core-200K","messages":[{"role":"user","content":"\\"temperature\\":.1 \\\\ \\"top_p\\":.8"}],'
            '"tools":[{"type":"function","function":{"name":"f","parameters":{"temperature":0.9}}}],'
            '"temperature":.1,"top_p": .8}',
            True,
            ["/temperature", "/top_p"],
        ),
        # Root valid repairable + nested unrepairable `.9` -> must reject overall (never repair nested)
        (
            '{"model":"Qwen-V3.8-27B-Core-200K","tools":[{"type":"function","function":{"name":"f","parameters":{"temperature":.9}}}],'
            '"temperature":.1,"messages":[{"role":"user","content":"ok"}]}',
            False,
            [],
        ),
        # Unicode escaped root key "\u0074emperature"
        (
            '{"model":"GLM-5.2","\\u0074emperature":.25,"messages":[{"role":"user","content":"ok"}]}',
            True,
            ["/temperature"],
        ),
        # Nested only -> MUST NOT repair
        (
            '{"model":"GLM-5.2","extra":{"temperature":.1},"messages":[{"role":"user","content":"ok"}]}',
            False,
            [],
        ),
        # String literal only (already valid JSON!) -> MUST NOT repair
        (
            '{"model":"GLM-5.2","messages":[{"role":"user","content":"\\"temperature\\":.1"}]}',
            False,
            [],
        ),
        # Negative leading-zero -> MUST NOT repair
        (
            '{"model":"GLM-5.2","temperature":-.1,"messages":[{"role":"user","content":"ok"}]}',
            False,
            [],
        ),
        # Unclosed string -> MUST NOT repair or hang
        (
            '{"model":"GLM-5.2","temperature":.1,"messages":[{"role":"user","content":"unterminated',
            False,
            [],
        ),
        # Non-whitelisted root field -> MUST NOT repair
        (
            '{"model":"GLM-5.2","frequency_penalty":.5,"messages":[{"role":"user","content":"ok"}]}',
            False,
            [],
        ),
        # Scientific notation .5e-1
        (
            '{"model":"GLM-5.2","top_p":.5e-1,"messages":[{"role":"user","content":"ok"}]}',
            True,
            ["/top_p"],
        ),
    ]
    for raw, expect_repaired, expect_paths in cases:
        res = normalize_leading_zero_json(raw)
        assert res.repaired is expect_repaired, raw
        assert [p.field_path for p in res.patches] == expect_paths
        if expect_repaired:
            assert res.rule_version == NORMALIZER_RULE_VERSION
            parsed = json.loads(res.effective_body)
            assert isinstance(parsed, dict)
        assert measure_json_complexity(res.effective_body) == _ref_measure_complexity(
            res.effective_body
        )
