"""Bounded encoding stage; successful facts and rejected rows share an auditable input DB."""

import json
from pathlib import Path
from typing import Any

from tokenscope.domain import Quality
from tokenscope.encoding.batch import EncodingBatchService, EncodingFailure
from tokenscope.encoding.shards import TokenShardWriter
from tokenscope.ingestion.csv_reader import RequestRecord
from tokenscope.ingestion.normalizer import NORMALIZER_RULE_VERSION
from tokenscope.monitoring.storage import RawRequestStore


def encode_input(
    store: RawRequestStore,
    encoder: EncodingBatchService,
    directory: Path,
    *,
    batch_rows: int = 256,
    batch_bytes: int = 16 * 1024 * 1024,
    cache: Any | None = None,
    cache_stats: dict[str, Any] | None = None,
) -> Quality:
    if batch_rows <= 0 or batch_bytes <= 0:
        raise ValueError("Batch limits must be positive")
    with store.connect() as db:
        db.execute("""CREATE TABLE encoded_requests (
            source_record_index INTEGER PRIMARY KEY REFERENCES request_records,
            json_tokens INTEGER NOT NULL, prompt_tokens INTEGER NOT NULL,
            token_slice_json TEXT NOT NULL, encoder_identity TEXT NOT NULL,
            evidence_json TEXT NOT NULL, ideal_cached_input_tokens INTEGER,
            ideal_compute_input_tokens INTEGER, cache_status TEXT, events_json TEXT)""")
        db.execute(
            "CREATE TABLE encoding_status (complete INTEGER, quality_json TEXT, provenance_json TEXT)"
        )
        db.execute("INSERT INTO encoding_status VALUES (0,NULL,NULL)")
    writer = TokenShardWriter(directory)
    encoding_rejected = 0
    repaired_and_encoded = 0
    repaired_then_rejected_encoding = 0

    def flush(records: list[RequestRecord]) -> None:
        nonlocal encoding_rejected, repaired_and_encoded, repaired_then_rejected_encoding
        raws = [r.request_input for r in records]
        if cache is not None:
            results = cache.encode_batch_with_cache(
                encoder,
                raws,
                effective_sha256s=[r.effective_sha256 or None for r in records],
                compute_json_tokens=True,
                compact_evidence=True,
                stats=cache_stats,
            )
        else:
            results = encoder.encode_batch(raws, compute_json_tokens=True, compact_evidence=True)
        with store.connect() as db:
            for record, result in zip(records, results, strict=True):
                was_repaired = record.normalization_json is not None
                if isinstance(result, EncodingFailure):
                    encoding_rejected += 1
                    if was_repaired:
                        repaired_then_rejected_encoding += 1
                    db.execute(
                        """INSERT INTO row_errors
                        (source_record_index,physical_line_start,physical_line_end,
                         code,field,stage,repaired) VALUES (?,?,?,?,?,?,?)""",
                        (
                            record.source_record_index,
                            record.physical_line_start,
                            record.physical_line_end,
                            result.code,
                            result.field,
                            "encoding",
                            int(was_repaired),
                        ),
                    )
                    continue
                if was_repaired:
                    repaired_and_encoded += 1
                ref = writer.append(result.prompt_ids)
                evidence = dict(result.light_evidence)
                if record.normalization_json is not None:
                    evidence["original_raw_sha256"] = record.raw_sha256
                    evidence["normalizer_rule_version"] = NORMALIZER_RULE_VERSION
                assert result.json_tokens is not None
                db.execute(
                    "INSERT INTO encoded_requests VALUES (?,?,?,?,?,?,NULL,NULL,NULL,NULL)",
                    (
                        record.source_record_index,
                        result.json_tokens,
                        result.prompt_tokens,
                        ref.model_dump_json(),
                        result.encoder_identity,
                        json.dumps(evidence, ensure_ascii=False),
                    ),
                )

    try:
        records: list[RequestRecord] = []
        size = 0
        for record in store.replay_records():
            length = len(record.request_input.encode())
            if records and (len(records) >= batch_rows or size + length > batch_bytes):
                flush(records)
                records, size = [], 0
            records.append(record)
            size += length
        if records:
            flush(records)
    finally:
        writer.close()
    with store.connect() as db:
        status_row = db.execute("SELECT quality_json,provenance_json FROM input_status").fetchone()
        original = Quality.model_validate_json(status_row[0])
        ingest_prov = json.loads(status_row[1]) if status_row[1] else {}
        valid = db.execute("SELECT count(*) FROM encoded_requests").fetchone()[0]
        # Duplicates are a property of the final valid set, not rejected predecessors.
        distinct = db.execute("""SELECT count(DISTINCT hash_id) FROM request_records
            JOIN encoded_requests USING(source_record_index)""").fetchone()[0]
        quality = Quality(
            records_read=original.records_read,
            valid_requests=valid,
            skipped_rows=original.records_read - valid,
            duplicate_hash_id_rows=valid - distinct,
        )
        stages = dict(ingest_prov.get("rejected_by_stage", {"csv": 0, "syntax": 0, "schema": 0}))
        stages["encoding"] = encoding_rejected
        rep_schema = int(ingest_prov.get("repaired_then_rejected_schema", 0))
        syntax_repaired = repaired_and_encoded + rep_schema + repaired_then_rejected_encoding
        provenance = {
            "provenance_version": "quality-provenance-2",
            "records_read": str(original.records_read),
            "encoded_valid": str(valid),
            "skipped_rows": str(original.records_read - valid),
            "duplicate_hash_id_rows": str(valid - distinct),
            "rejected_by_stage": {k: str(v) for k, v in stages.items()},
            "normalization": {
                "rule_version": NORMALIZER_RULE_VERSION,
                "repaired_fields": ["temperature", "top_p"],
                "syntax_repaired_leading_zero": str(syntax_repaired),
                "repaired_and_encoded": str(repaired_and_encoded),
                "repaired_then_rejected_schema": str(rep_schema),
                "repaired_then_rejected_encoding": str(repaired_then_rejected_encoding),
            },
        }
        db.execute(
            "UPDATE encoding_status SET complete=1,quality_json=?,provenance_json=?",
            (quality.model_dump_json(), json.dumps(provenance)),
        )
    return quality
