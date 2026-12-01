"""V5.1-C tests: offline `tokenscope ingest-prepare` CLI, Data Reality Card, lineage & memory."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from tokenscope.cli import main as cli_main
from tokenscope.errors import TokenScopeError
from tokenscope.ingest_prepare import PrepareConfig, parse_column_map, prepare_csv


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def test_ingest_prepare_fails_fast_on_missing_columns_and_never_guesses(tmp_path: Path) -> None:
    raw_csv = tmp_path / "dirty.csv"
    raw_csv.write_text(
        "req_id,tenant,ts_utc,out_toks,payload_json\n"
        'r1,appA,2026-12-01 16:00:00,10,"{""model"":""Qwen-V3.8-27B-Core-200K"",""top_p"":.8,""messages"":[{""role"":""user"",""content"":""hi""}]}"\n',
        encoding="utf-8",
    )
    out_dir = tmp_path / "out_fail"
    with pytest.raises(TokenScopeError) as exc_info:
        prepare_csv(PrepareConfig(input_path=raw_csv, output_dir=out_dir, mode="user"))
    assert exc_info.value.code == "MISSING_REQUIRED_COLUMNS"
    # Error MUST list detected headers explicitly so operator can pass --column-map
    assert "req_id" in exc_info.value.message
    assert "payload_json" in exc_info.value.message

    # Explicit --column-map + explicit --timezone +08:00 succeeds!
    col_map = parse_column_map(
        json.dumps(
            {
                "hash_id": "req_id",
                "appid": "tenant",
                "model_handle_start_time": "ts_utc",
                "completion_tokens": "out_toks",
                "request_input": "payload_json",
            }
        )
    )
    out_ok = tmp_path / "out_ok"
    card = prepare_csv(
        PrepareConfig(
            input_path=raw_csv,
            output_dir=out_ok,
            mode="user",
            model_id="Qwen3.8-27B",
            column_map=col_map,
            timezone_name="+08:00",
        )
    )
    assert card["total_rows_read"] == 1
    assert card["written_rows"] == 1
    assert card["normalization"]["repaired_rows"] == 1
    assert card["model_alias_match_rate"] == 1.0
    assert card["input_sha256"] == _sha256_file(raw_csv)
    out_csv = out_ok / card["outputs"][0]["path"]
    assert card["outputs"][0]["sha256"] == _sha256_file(out_csv)

    # Naive 16:00:00 in +08:00 MUST convert to 08:00:00.000000000Z!
    with out_csv.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["model_handle_start_time"] == "2026-12-01T08:00:00.000000000Z"
    assert json.loads(rows[0]["request_input"])["top_p"] == 0.8


def test_ingest_prepare_empty_completion_policies_and_lineage_and_mismatch_warning(
    tmp_path: Path,
) -> None:
    raw_csv = tmp_path / "user_empty_comp.csv"
    body1 = '{"model":"Wrong-Model-X","temperature":.1,"messages":[{"role":"user","content":"hi"}]}'.replace(
        '"', '""'
    )
    raw_csv.write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        f'h1,app1,2026-12-01T08:00:00Z,,"{body1}"\n'
        f'h2,app1,2026-12-01T08:01:00Z,12,"{body1}"\n',
        encoding="utf-8",
    )

    # policy=zero
    c_zero = prepare_csv(
        PrepareConfig(
            input_path=raw_csv,
            output_dir=tmp_path / "out_zero",
            mode="user",
            model_id="GLM-5.2",
            empty_completion_policy="zero",
        )
    )
    assert c_zero["empty_completion_actions"]["filled_zero"] == 1
    assert c_zero["written_rows"] == 2
    assert len(c_zero["early_warnings"]) == 1
    assert c_zero["early_warnings"][0]["code"] == "HIGH_MODEL_MISMATCH_RATIO"
    with (tmp_path / "out_zero" / "prepared_user.csv").open(encoding="utf-8", newline="") as f:
        rows_zero = list(csv.DictReader(f))
    assert rows_zero[0]["completion_tokens"] == "0"

    # policy=drop
    c_drop = prepare_csv(
        PrepareConfig(
            input_path=raw_csv,
            output_dir=tmp_path / "out_drop",
            mode="user",
            empty_completion_policy="drop",
        )
    )
    assert c_drop["empty_completion_actions"]["dropped"] == 1
    assert c_drop["written_rows"] == 1
    assert c_drop["dropped_rows"] == 1
    assert c_drop["rejection_reason_counts"]["EMPTY_COMPLETION_TOKENS"] == 1
    # Verify lineage maps exact source lines!
    with (tmp_path / "out_drop" / "row_lineage.csv").open(encoding="utf-8", newline="") as f:
        lineage = list(csv.DictReader(f))
    assert lineage[0]["status"] == "dropped" and lineage[0]["source_line_start"] == "2"
    assert lineage[1]["status"] == "written" and lineage[1]["source_line_start"] == "3"
    assert (tmp_path / "out_drop" / "data_reality_card.md").is_file()
    assert (tmp_path / "out_drop" / "data_reality_card.json").is_file()


def test_ingest_prepare_cli_ma_pair_split_and_invalid_timezone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = '{"model":"Qwen-V3.8-27B-Core-200K","top_p":.8,"messages":[{"role":"user","content":"ma"}]}'.replace(
        '"', '""'
    )
    raw_csv = tmp_path / "ma_2h.csv"
    raw_csv.write_text(
        "instance_uuid,hash_id,appid,request_time,model_handle_start_time,prompt_tokens,cached_tokens,completion_tokens,request_input\n"
        f'u1,m1,a1,2026-12-01T08:15:00Z,2026-12-01T08:15:02Z,100,0,5,"{body}"\n'
        f'u1,m2,a1,2026-12-01T09:15:00Z,2026-12-01T09:15:01Z,100,50,5,"{body}"\n'
        f'u2,m3,a1,2026-12-01T09:10:00Z,2026-12-01T09:10:01Z,100,20,5,"{body}"\n'
        f'u1,m4,a1,2026-12-01T10:05:00Z,2026-12-01T10:05:01Z,100,0,5,"{body}"\n',
        encoding="utf-8",
    )
    out_dir = tmp_path / "ma_out"
    # CLI works WITHOUT --input-root / --state-root!
    rc = cli_main(
        [
            "ingest-prepare",
            "--input",
            str(raw_csv),
            "--output-dir",
            str(out_dir),
            "--mode",
            "ma_pair",
            "--model",
            "Qwen3.8-27B",
            "--split-window-seconds",
            "3600",
        ]
    )
    assert rc == 0
    card = json.loads(capsys.readouterr().out)
    assert card["written_rows"] == 3
    assert card["dropped_rows"] == 1
    assert card["rejection_reason_counts"]["OUTSIDE_SPLIT_WINDOW"] == 1
    assert card["handle_time_monotonic_violations"] == 1
    assert card["window_overlap_check"]["disjoint"] is True
    assert card["unique_instance_uuids_count"] == 2
    by_key = {o["key"]: o for o in card["outputs"]}
    assert by_key["pre"]["rows"] == 1
    assert by_key["now"]["rows"] == 2
    assert by_key["pre"]["sha256"] == _sha256_file(out_dir / "prepared_ma_pre.csv")
    assert by_key["now"]["sha256"] == _sha256_file(out_dir / "prepared_ma_now.csv")

    # Invalid timezone must fail explicitly
    rc_bad = cli_main(
        [
            "ingest-prepare",
            "--input",
            str(raw_csv),
            "--output-dir",
            str(tmp_path / "bad_tz"),
            "--mode",
            "ma_single",
            "--timezone",
            "Mars/Olympus",
        ]
    )
    assert rc_bad == 2
    err = json.loads(capsys.readouterr().out)
    assert err["error"]["code"] == "INVALID_TIMEZONE"


def test_ingest_prepare_extra_alias_exact_match_and_remediation_guidance(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body_64k = '{"model":"Qwen-V3.8-27B-64K","messages":[{"role":"user","content":"a"}]}'.replace('"', '""')
    body_128k = '{"model":"Qwen-V3.8-27B-128K","messages":[{"role":"user","content":"b"}]}'.replace('"', '""')
    raw_csv = tmp_path / "q38_multi_suffix.csv"
    raw_csv.write_text(
        "hash_id,appid,model_handle_start_time,completion_tokens,request_input\n"
        f'h1,app1,2026-12-01T08:00:00Z,5,"{body_64k}"\n'
        f'h2,app1,2026-12-01T08:01:00Z,6,"{body_128k}"\n',
        encoding="utf-8",
    )

    # 1. Without --extra-alias: emits unmatched_observed_models & GET-merge-PUT remediation
    out_unmatched = tmp_path / "out_unmatched"
    card_unmatched = prepare_csv(
        PrepareConfig(
            input_path=raw_csv,
            output_dir=out_unmatched,
            mode="user",
            model_id="Qwen3.8-27B",
        )
    )
    assert card_unmatched["model_alias_match_rate"] == 0.0
    assert set(card_unmatched["unmatched_observed_models"]) == {
        "Qwen-V3.8-27B-64K",
        "Qwen-V3.8-27B-128K",
    }
    assert card_unmatched["remediation_endpoint"] == "PUT /monitoring/models/Qwen3.8-27B/settings"
    assert "GET" in card_unmatched["remediation_hint"]
    assert "revision" in card_unmatched["remediation_hint"]
    md_text = (out_unmatched / "data_reality_card.md").read_text(encoding="utf-8")
    assert "PUT /monitoring/models/Qwen3.8-27B/settings" in md_text
    assert "Qwen-V3.8-27B-64K" in md_text

    # 2. Wildcard string passed as --extra-alias MUST NOT fuzzy-match (exact equality only)
    card_wild = prepare_csv(
        PrepareConfig(
            input_path=raw_csv,
            output_dir=tmp_path / "out_wild",
            mode="user",
            model_id="Qwen3.8-27B",
            extra_aliases=("Qwen-V3.8-27B-*",),
        )
    )
    assert card_wild["model_alias_match_rate"] == 0.0
    assert len(card_wild["unmatched_observed_models"]) == 2

    # 3. CLI repeatable --extra-alias merges exact aliases and records them in data_reality_card.json
    out_exact = tmp_path / "out_exact"
    rc = cli_main(
        [
            "ingest-prepare",
            "--input",
            str(raw_csv),
            "--output-dir",
            str(out_exact),
            "--mode",
            "user",
            "--model",
            "Qwen3.8-27B",
            "--extra-alias",
            "Qwen-V3.8-27B-64K",
            "--extra-alias",
            "Qwen-V3.8-27B-128K",
        ]
    )
    assert rc == 0
    card_exact = json.loads(capsys.readouterr().out)
    assert card_exact["model_alias_match_rate"] == 1.0
    assert card_exact["extra_aliases"] == ["Qwen-V3.8-27B-64K", "Qwen-V3.8-27B-128K"]
    assert "Qwen-V3.8-27B-64K" in card_exact["allowed_model_aliases"]
    assert "Qwen-V3.8-27B-Core-200K" in card_exact["allowed_model_aliases"]
    assert card_exact["unmatched_observed_models"] == []
    assert card_exact["early_warnings"] == []

    # 4. --extra-alias without --model fails fast
    with pytest.raises(TokenScopeError) as exc_info:
        prepare_csv(
            PrepareConfig(
                input_path=raw_csv,
                output_dir=tmp_path / "out_no_model",
                mode="user",
                extra_aliases=("Qwen-V3.8-27B-64K",),
            )
        )
    assert exc_info.value.code == "INVALID_REQUEST"
