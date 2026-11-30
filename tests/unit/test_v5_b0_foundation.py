"""B0 unit & integration tests: normalizer, staged quality, cgroup v1/v2, slim facts/evidence."""

import io
import json
from pathlib import Path

from tokenscope.domain import DEFAULT_SETTINGS
from tokenscope.ingestion.csv_reader import CsvBatchReader, RequestRecord, RowIssue
from tokenscope.ingestion.normalizer import (
    NORMALIZER_RULE_VERSION,
    measure_json_complexity,
    normalize_leading_zero_json,
)
from tokenscope.monitoring.service import MonitoringService
from tokenscope.resources import (
    CGROUP_V1_UNLIMITED_THRESHOLD,
    available_memory,
    read_cgroup_memory,
)


def test_normalizer_repairs_root_temperature_and_top_p_only() -> None:
    raw = (
        '{"model":"GLM-5.2","temperature":.1,"top_p": .8,'
        '"messages":[{"role":"user","content":"keep \\"temperature\\":.1 and top_p:.8 untouched"}]}'
    )
    res = normalize_leading_zero_json(raw)
    assert res.repaired is True
    assert res.rule_version == NORMALIZER_RULE_VERSION
    assert res.raw_sha256 != res.effective_sha256
    assert len(res.patches) == 2
    assert [p.field_path for p in res.patches] == ["/temperature", "/top_p"]
    parsed = json.loads(res.effective_body)
    assert parsed["temperature"] == 0.1
    assert parsed["top_p"] == 0.8
    assert parsed["messages"][0]["content"] == 'keep "temperature":.1 and top_p:.8 untouched'


def test_normalizer_rejects_non_whitelisted_and_negative_and_nested() -> None:
    # Nested temperature inside tools/messages must NOT be repaired
    nested = '{"model":"GLM-5.2","extra":{"temperature":.1},"messages":[{"role":"user","content":"hi"}]}'
    assert normalize_leading_zero_json(nested).repaired is False

    # Other root field must NOT be repaired
    other_field = '{"model":"GLM-5.2","presence_penalty":.5,"messages":[{"role":"user","content":"hi"}]}'
    assert normalize_leading_zero_json(other_field).repaired is False

    # Negative leading-zero decimal must NOT be repaired
    negative = '{"model":"GLM-5.2","temperature":-.1,"messages":[{"role":"user","content":"hi"}]}'
    assert normalize_leading_zero_json(negative).repaired is False

    # Valid JSON passes untouched without repair flag
    valid = '{"model":"GLM-5.2","temperature":0.1,"messages":[{"role":"user","content":"hi"}]}'
    res = normalize_leading_zero_json(valid)
    assert res.repaired is False
    assert res.raw_sha256 == res.effective_sha256
    assert res.effective_body == valid


def test_normalizer_exponent_and_complexity_measurement() -> None:
    raw = '{"model":"GLM-5.2","temperature":.7e0,"messages":[{"role":"user","content":"ok"}]}'
    res = normalize_leading_zero_json(raw)
    assert res.repaired is True
    assert json.loads(res.effective_body)["temperature"] == 0.7
    nodes, depth = measure_json_complexity(res.effective_body)
    assert nodes > 5
    assert depth == 3


def test_csv_reader_staged_quality_and_repaired_then_schema_rejected() -> None:
    settings = DEFAULT_SETTINGS["GLM-5.2"]
    csv_text = (
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        'h1,app1,2026-11-25T08:00:00Z,10,"{""model"":""GLM-5.2"",""top_p"":.8,""messages"":[{""role"":""user"",""content"":""hi""}]}"\n'
        'h2,app1,2026-11-25T08:01:00Z,10,"{""model"":""WRONG-MODEL"",""temperature"":.1,""messages"":[{""role"":""user"",""content"":""hi""}]}"\n'
        'h3,app1,2026-11-25T08:02:00Z,10,"{not json"\n'
        'h4,app1,bad-time,10,"{}"\n'
    )
    items = list(CsvBatchReader(settings).records(io.BytesIO(csv_text.encode("utf-8"))))
    assert isinstance(items[0], RequestRecord)
    assert items[0].normalization_json is not None
    assert items[0].raw_sha256 != items[0].effective_sha256
    assert items[0].json_nodes is not None and items[0].json_nodes > 0

    assert isinstance(items[1], RowIssue)
    assert items[1].code == "MODEL_MISMATCH"
    assert items[1].stage == "schema"
    assert items[1].repaired is True

    assert isinstance(items[2], RowIssue)
    assert items[2].code == "INVALID_JSON"
    assert items[2].stage == "syntax"
    assert items[2].repaired is False

    assert isinstance(items[3], RowIssue)
    assert items[3].code == "INVALID_TIMESTAMP"
    assert items[3].stage == "csv"


def test_cgroup_v1_and_v2_memory_detection(tmp_path: Path) -> None:
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:       524288000 kB\nMemAvailable:   400000000 kB\n")

    # cgroup v1 32 GiB container with 30 GiB usage (2 GiB RSS + 28 GiB inactive_file cache)
    cg_v1 = tmp_path / "cg_v1"
    mem_dir = cg_v1 / "memory"
    mem_dir.mkdir(parents=True)
    limit_32g = 32 * 1024**3
    usage_30g = 30 * 1024**3
    inactive_28g = 28 * 1024**3
    (mem_dir / "memory.limit_in_bytes").write_text(str(limit_32g))
    (mem_dir / "memory.usage_in_bytes").write_text(str(usage_30g))
    (mem_dir / "memory.max_usage_in_bytes").write_text(str(31 * 1024**3))
    (mem_dir / "memory.failcnt").write_text("0")
    (mem_dir / "memory.stat").write_text(
        f"total_rss {2 * 1024**3}\ntotal_cache {28 * 1024**3}\ntotal_inactive_file {inactive_28g}\n"
    )
    (mem_dir / "memory.oom_control").write_text("oom_kill_disable 0\nunder_oom 0\noom_kill 0\n")

    info = read_cgroup_memory(cg_v1)
    assert info["version"] == "v1"
    assert info["limit_bytes"] == str(limit_32g)
    assert info["rss_bytes"] == str(2 * 1024**3)
    assert info["file_cache_bytes"] == str(28 * 1024**3)
    assert info["oom_killed_observed"] is False
    # Available must be capped by container limit (32G - 2G effective = 30G), NOT host 400G!
    avail = available_memory(cgroup_root=cg_v1, meminfo_path=meminfo)
    assert avail == 30 * 1024**3

    # Sentinel unlimited value in cgroup v1 falls back cleanly to host MemAvailable
    (mem_dir / "memory.limit_in_bytes").write_text(str(CGROUP_V1_UNLIMITED_THRESHOLD + 4096))
    info_unlim = read_cgroup_memory(cg_v1)
    assert info_unlim["limit_bytes"] is None
    assert available_memory(cgroup_root=cg_v1, meminfo_path=meminfo) == 400000000 * 1024

    # cgroup v2 container
    cg_v2 = tmp_path / "cg_v2"
    cg_v2.mkdir()
    (cg_v2 / "memory.max").write_text(str(16 * 1024**3))
    (cg_v2 / "memory.current").write_text(str(4 * 1024**3))
    (cg_v2 / "memory.stat").write_text(f"anon {2 * 1024**3}\nfile {2 * 1024**3}\ninactive_file {1024**3}\n")
    assert available_memory(cgroup_root=cg_v2, meminfo_path=meminfo) == 13 * 1024**3


def test_b0_end_to_end_repaired_csv_slim_facts_evidence_and_provenance(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    state = tmp_path / "state"
    inputs.mkdir()
    (inputs / "sample.csv").write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        'h1,appA,2026-11-25T08:00:00Z,10,"{""model"":""GLM-5.2"",""temperature"":.1,""top_p"":.8,""messages"":[{""role"":""user"",""content"":""hello prefix cache world""}]}"\n'
        'h2,appA,2026-11-25T08:01:00Z,10,"{""model"":""GLM-5.2"",""temperature"":0.1,""top_p"":0.8,""messages"":[{""role"":""user"",""content"":""hello prefix cache world""}]}"\n'
        'h3,appA,2026-11-25T08:02:00Z,10,"{bad"\n',
        encoding="utf-8",
    )
    service = MonitoringService(inputs, state)
    from tokenscope.domain import RunSubmission

    run = service.submit(RunSubmission(file_ref="sample.csv", model_id="GLM-5.2"))
    done = service.processor.process_next()
    assert done is not None and done.status == "completed"

    # Verify facts table has NO redundant evidence_json / events_json columns
    with service.result_db(run.run_id) as db:
        cols = {row[1] for row in db.execute("PRAGMA table_info(facts)")}
        assert "evidence_json" not in cols
        assert "events_json" not in cols
        ev_raw = json.loads(
            db.execute("SELECT evidence_json FROM encoded_requests WHERE source_record_index=1").fetchone()[0]
        )
        assert ev_raw["evidence_schema_version"] == 2
        assert "source_fields" not in ev_raw
        assert "special_ranges" in ev_raw

    # Verify on-demand /evidence derivation still serves both sections identically
    for section in ("source_fields", "special_ranges"):
        page = service.views.evidence(run.run_id, "appA", 1, section, 0, 50)
        assert int(page["total"]) > 0
        assert len(page["items"]) > 0
        assert "evidence_schema_version" not in page["summary"]

    # Verify QualityProvenanceV2 file & appid scopes
    file_prov = service.views.quality_provenance(run.run_id, scope="file")
    assert file_prov["provenance_version"] == "quality-provenance-2"
    assert file_prov["records_read"] == "3"
    assert file_prov["encoded_valid"] == "2"
    assert file_prov["skipped_rows"] == "1"
    assert file_prov["rejected_by_stage"] == {"csv": "0", "syntax": "1", "schema": "0", "encoding": "0"}
    assert file_prov["normalization"]["syntax_repaired_leading_zero"] == "1"
    assert file_prov["normalization"]["repaired_and_encoded"] == "1"

    app_prov = service.views.quality_provenance(run.run_id, scope="appid", appid="appA")
    assert app_prov["unattributed_file_skips_in_file_scope"] is True
    assert app_prov["encoded_valid"] == "2"
    assert app_prov["normalization"]["repaired_and_encoded"] == "1"

    # Verify ResourceTelemetry v1 is attached to summary
    res = service.control.result(run.run_id)
    assert res["resource_telemetry"]["schema_version"] == "resource-telemetry-1"
