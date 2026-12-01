"""Full 2-hour dual-source adapters: ma_run_full_2h (1.0.0 & 1.1.0) and ma_file_2h."""

import csv
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from tokenscope.domain import ModelSettings, capability
from tokenscope.encoding.batch import EncodingBatchService, EncodingFailure
from tokenscope.encoding.cache import EncodingCacheStore, finalize_cache_stats, new_cache_stats
from tokenscope.encoding.models import ModelEncoder
from tokenscope.encoding.shards import TokenShardWriter, TokenSlice, read_slice
from tokenscope.errors import TokenScopeError
from tokenscope.ingestion.csv_reader import InvalidRow, parse_utc, validate_and_normalize_request
from tokenscope.kv_workbench.contracts import (
    CohortIdentity,
    MaFile2hSource,
    MaRunFull2hSource,
    QualitySummary,
    SourceSpec,
    UuidTrafficSummary,
)
from tokenscope.monitoring.ma.ingest import COLUMNS as MA_REQUIRED_COLUMNS
from tokenscope.monitoring.ma.ingest import connect as sqlite_connect
from tokenscope.monitoring.ma.ingest import token_cell
from tokenscope.monitoring.ma.pipeline import verify as verify_ma_run
from tokenscope.monitoring.pipeline import file_digest, profile_for
from tokenscope.monitoring.service import MonitoringService
from tokenscope.storage.content_store import IndexedBodyChunkResolver, InputContentStore

MAX_SINGLE_RECORD_BYTES = 32 * 1024 * 1024
MAX_SINGLE_RECORD_TOKENS = 524_288


def _role_order(role: str) -> int:
    return 0 if role in ("pre", "single") else 1


@dataclass(frozen=True)
class ResolvedSourceMeta:
    source_kind: Literal["ma_run_full_2h", "ma_file_2h"]
    source_digest: str
    window_coverage: Literal["full_2h", "partial_1h", "custom"]
    window_start_utc: str
    window_end_utc: str
    window_start_ns: int
    window_end_ns: int
    window_seconds: int
    cohort_identity: CohortIdentity
    settings: ModelSettings
    asset_identity: str
    source_roles: tuple[str, ...]
    ma_run_dir: Path | None = None
    snapshot_csv_path: Path | None = None


@dataclass(frozen=True)
class EncodedKvRecord:
    source_role: Literal["pre", "now", "single"]
    source_record_index: int
    instance_uuid: str
    appid: str
    hash_id: str
    request_ns: int
    handle_ns: int
    local_input_tokens: int
    prompt_tokens: int | None
    cached_tokens: int | None
    completion_tokens: int | None
    token_ids: list[int]
    raw_request_input: str


def _window_coverage_label(seconds: int) -> Literal["full_2h", "partial_1h", "custom"]:
    if seconds == 7200:
        return "full_2h"
    if seconds == 3600:
        return "partial_1h"
    return "custom"


def _build_uuid_summaries(
    per_uuid: dict[str, dict[str, int]],
    window_seconds: int,
) -> list[UuidTrafficSummary]:
    out: list[UuidTrafficSummary] = []
    for uuid in sorted(per_uuid):
        st = per_uuid[uuid]
        assigned = st["assigned"]
        p_valid = st["prompt_valid"]
        r_valid = st["real_valid"]
        cand = st["candidate"]
        p_sum = st["prompt_sum"]
        c_sum = st["completion_sum"]
        c_valid = st["completion_valid"]
        out.append(
            UuidTrafficSummary(
                instance_uuid=uuid,
                assigned_requests=str(assigned),
                prompt_valid_requests=str(p_valid),
                real_valid_requests=str(r_valid),
                candidate_requests=str(cand),
                requests_per_second=assigned / window_seconds,
                input_tokens_per_second=(p_sum / window_seconds) if p_valid > 0 else None,
                output_tokens_per_second=(c_sum / window_seconds) if c_valid > 0 else None,
                mean_prompt_tokens=(p_sum / p_valid) if p_valid > 0 else None,
            )
        )
    return out


def scan_source_for_scope_plan(
    base: MonitoringService,
    ma_runs_root: Path,
    source: SourceSpec,
    *,
    work_dir: Path,
) -> tuple[ResolvedSourceMeta, list[UuidTrafficSummary]]:
    """Lightweight all-UUID scan without encoding all instances."""
    if isinstance(source, MaRunFull2hSource):
        return _scan_ma_run_full_2h(ma_runs_root, source)
    return _scan_ma_file_2h(base, source, work_dir=work_dir)


def _scan_ma_run_full_2h(
    ma_runs_root: Path,
    source: MaRunFull2hSource,
) -> tuple[ResolvedSourceMeta, list[UuidTrafficSummary]]:
    run_dir = ma_runs_root / source.ma_run_id
    if not run_dir.is_dir() or not (run_dir / "manifest.json").is_file():
        raise TokenScopeError("SOURCE_UNAVAILABLE", f"MA run not found: {source.ma_run_id}", 409)
    manifest_sha = file_digest(run_dir / "manifest.json")
    if source.expected_manifest_sha256 and manifest_sha != source.expected_manifest_sha256:
        raise TokenScopeError(
            "SOURCE_UNAVAILABLE", "MA run manifest digest does not match expected value", 409
        )
    # Supports both 1.0.0 (pre.csv/now.csv) and 1.1.0 (source.csv/window_manifest.json)
    summary = verify_ma_run(run_dir, source.ma_run_id)
    binding = summary["binding"]
    runtime = summary["runtime"]
    settings = ModelSettings.model_validate(runtime["settings"])
    if not capability(settings).executable:
        raise TokenScopeError("UNSUPPORTED_CACHE_MODE", "Hybrid simulation is reserved", 422)

    pre_start_ns, pre_start_utc = parse_utc(binding["pre_start"])
    now_end_ns, now_end_utc = parse_utc(binding["now_end"])
    window_seconds = max(1, (now_end_ns - pre_start_ns) // 1_000_000_000)

    db_path = run_dir / "requests.sqlite3"
    per_uuid: dict[str, dict[str, int]] = {}
    roles_seen: set[str] = set()
    with sqlite_connect(db_path, readonly=True) as db:
        for row in db.execute(
            """SELECT role, instance_uuid, assigned, candidate, prompt_tokens,
                      cached_tokens, completion_tokens
               FROM records
               WHERE assigned=1 AND role IN ('pre', 'now')"""
        ):
            roles_seen.add(row["role"])
            uuid = row["instance_uuid"]
            st = per_uuid.setdefault(
                uuid,
                {
                    "assigned": 0,
                    "prompt_valid": 0,
                    "real_valid": 0,
                    "candidate": 0,
                    "prompt_sum": 0,
                    "completion_valid": 0,
                    "completion_sum": 0,
                },
            )
            st["assigned"] += 1
            if row["candidate"]:
                st["candidate"] += 1
            p_tok = row["prompt_tokens"]
            h_tok = row["cached_tokens"]
            c_tok = row["completion_tokens"]
            if p_tok is not None:
                st["prompt_valid"] += 1
                st["prompt_sum"] += int(p_tok)
                if h_tok is not None and int(h_tok) <= int(p_tok):
                    st["real_valid"] += 1
            if c_tok is not None:
                st["completion_valid"] += 1
                st["completion_sum"] += int(c_tok)

    coverage = _window_coverage_label(window_seconds)
    if roles_seen == {"now"} or roles_seen == {"pre"}:
        coverage = "partial_1h"

    meta = ResolvedSourceMeta(
        source_kind="ma_run_full_2h",
        source_digest=manifest_sha,
        window_coverage=coverage,
        window_start_utc=pre_start_utc,
        window_end_utc=now_end_utc,
        window_start_ns=pre_start_ns,
        window_end_ns=now_end_ns,
        window_seconds=window_seconds,
        cohort_identity=CohortIdentity(
            model_id=settings.model_id,
            model_standard_name=binding["model_standard_name"],
            spec_evidence="reported_spec_only",
        ),
        settings=settings,
        asset_identity=runtime["asset_identity"],
        source_roles=tuple(sorted(roles_seen, key=_role_order)) or ("pre", "now"),
        ma_run_dir=run_dir,
    )
    return meta, _build_uuid_summaries(per_uuid, window_seconds)


def _scan_ma_file_2h(
    base: MonitoringService,
    source: MaFile2hSource,
    *,
    work_dir: Path,
) -> tuple[ResolvedSourceMeta, list[UuidTrafficSummary]]:
    settings = base.control.settings(source.model_id)
    if not capability(settings).executable:
        raise TokenScopeError("UNSUPPORTED_CACHE_MODE", "Hybrid simulation is reserved", 422)
    start_ns, start_utc = parse_utc(source.window_start_utc)
    end_ns, end_utc = parse_utc(source.window_end_utc)
    if end_ns <= start_ns:
        raise TokenScopeError(
            "INVALID_ARGUMENT", "window_end_utc must exceed window_start_utc", 422
        )
    window_seconds = max(1, (end_ns - start_ns) // 1_000_000_000)

    work_dir.mkdir(parents=True, exist_ok=True)
    snap_path = work_dir / "source.csv"
    content_store = InputContentStore(base.state_root)
    if not snap_path.exists():
        checksum, _ = content_store.snapshot_dedup(
            base.inputs,
            source.file_ref,
            snap_path,
            consumer_kind="kv_workbench",
            consumer_id=f"plan:{work_dir.name}",
        )
    else:
        checksum = file_digest(snap_path)

    assets = base.assets.load(settings.model_id)
    per_uuid: dict[str, dict[str, int]] = {}
    csv.field_size_limit(2**31 - 1)
    with snap_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = next(reader, None)
            if (
                not header
                or len(set(header)) != len(header)
                or not set(MA_REQUIRED_COLUMNS) <= set(header)
            ):
                raise TokenScopeError("MISSING_COLUMNS", "Missing or duplicate MA CSV columns", 422)
            for index, cells in enumerate(reader, 1):
                if len(cells) != len(header):
                    continue
                values = dict(zip(header, cells, strict=True))
                if "model_standard_name" in values:
                    spec = values["model_standard_name"].strip()
                    if spec and spec != source.model_standard_name:
                        raise TokenScopeError(
                            "MIXED_SPEC", f"Mixed specification at single:{index}", 422
                        )
                    if not spec:
                        continue
                uuid = values.get("instance_uuid", "")
                if not uuid.strip() or "\x00" in uuid or len(uuid) > 512:
                    continue
                try:
                    req_ns = parse_utc(values.get("request_time", ""))[0]
                except InvalidRow:
                    continue
                if not (start_ns <= req_ns < end_ns):
                    continue
                st = per_uuid.setdefault(
                    uuid,
                    {
                        "assigned": 0,
                        "prompt_valid": 0,
                        "real_valid": 0,
                        "candidate": 0,
                        "prompt_sum": 0,
                        "completion_valid": 0,
                        "completion_sum": 0,
                    },
                )
                st["assigned"] += 1
                try:
                    p_tok = token_cell(values.get("prompt_tokens", ""))
                except ValueError:
                    p_tok = None
                try:
                    h_tok = token_cell(values.get("cached_tokens", ""))
                except ValueError:
                    h_tok = None
                try:
                    c_tok = token_cell(values.get("completion_tokens", ""))
                except ValueError:
                    c_tok = None
                if p_tok is not None:
                    st["prompt_valid"] += 1
                    st["prompt_sum"] += p_tok
                    if h_tok is not None and h_tok <= p_tok:
                        st["real_valid"] += 1
                if c_tok is not None:
                    st["completion_valid"] += 1
                    st["completion_sum"] += c_tok
                try:
                    h_ns = parse_utc(values.get("model_handle_start_time", ""))[0]
                except InvalidRow:
                    h_ns = None
                if (
                    h_ns is not None
                    and values.get("hash_id", "").strip()
                    and values.get("appid", "").strip()
                    and values.get("request_input", "").strip()
                ):
                    st["candidate"] += 1
        except (csv.Error, UnicodeError) as exc:
            raise TokenScopeError(
                "MALFORMED_CSV", "MA CSV encoding or quoting invalid", 422
            ) from exc

    meta = ResolvedSourceMeta(
        source_kind="ma_file_2h",
        source_digest=checksum,
        window_coverage=_window_coverage_label(window_seconds),
        window_start_utc=start_utc,
        window_end_utc=end_utc,
        window_start_ns=start_ns,
        window_end_ns=end_ns,
        window_seconds=window_seconds,
        cohort_identity=CohortIdentity(
            model_id=settings.model_id,
            model_standard_name=source.model_standard_name,
            spec_evidence="reported_spec_only",
        ),
        settings=settings,
        asset_identity=assets.identity,
        source_roles=("single",),
        snapshot_csv_path=snap_path,
    )
    return meta, _build_uuid_summaries(per_uuid, window_seconds)


def load_encoded_records_for_uuid(
    base: MonitoringService | None,
    meta: ResolvedSourceMeta,
    instance_uuid: str,
    *,
    token_work_dir: Path | None = None,
    encoder_override: EncodingBatchService | None = None,
) -> tuple[list[EncodedKvRecord], QualitySummary, dict[str, Any]]:
    """Load strictly ordered encoded 2h records for one selected UUID."""
    if meta.source_kind == "ma_run_full_2h":
        assert meta.ma_run_dir is not None
        return _load_from_ma_run_full_2h(meta, instance_uuid)
    assert meta.snapshot_csv_path is not None
    return _load_from_ma_file_2h(
        base,
        meta,
        instance_uuid,
        token_work_dir=token_work_dir,
        encoder_override=encoder_override,
    )


def _load_from_ma_run_full_2h(
    meta: ResolvedSourceMeta,
    instance_uuid: str,
) -> tuple[list[EncodedKvRecord], QualitySummary, dict[str, Any]]:
    run_dir = meta.ma_run_dir
    assert run_dir is not None
    db_path = run_dir / "requests.sqlite3"
    tok_dir = run_dir / "tokens"
    if not db_path.is_file():
        raise TokenScopeError("SOURCE_UNAVAILABLE", "MA requests.sqlite3 missing", 409)

    records_read = 0
    outside_handle = 0
    set_a = set_p = set_r = set_e = set_q = 0
    seen_hashes: set[str] = set()
    dup_hashes = 0
    reasons: dict[str, int] = {}
    encoded_rows: list[EncodedKvRecord] = []

    with sqlite_connect(db_path, readonly=True) as db:
        cols = {r[1] for r in db.execute("PRAGMA table_info(records)")}
        has_body_cols = {
            "body_layout",
            "body_chunk_file",
            "body_offset_bytes",
            "body_length_bytes",
        } <= cols
        body_cols = (
            ", body_layout, body_chunk_file, body_offset_bytes, body_length_bytes"
            if has_body_cols
            else ""
        )
        # V5.1: NEVER pull `request_input` into an SQLite ORDER BY (avoids /tmp tmpfs overflow).
        # Fetch lightweight metadata columns only, sort in Python on the exact KV-S0 replay key,
        # and read bodies lazily only for encoded candidate rows.
        light_rows = db.execute(
            f"""SELECT rowid AS _rowid, role, source_record_index, instance_uuid, hash_id, appid,
                       request_ns, handle_ns, prompt_tokens, cached_tokens,
                       completion_tokens, assigned, candidate, local_prompt, token_slice{body_cols}
                FROM records
                WHERE instance_uuid=? AND role IN ('pre', 'now')""",
            (instance_uuid,),
        ).fetchall()
        light_rows.sort(
            key=lambda r: (
                1 if r["handle_ns"] is None else 0,
                int(r["handle_ns"]) if r["handle_ns"] is not None else 0,
                0 if r["role"] == "pre" else 1,
                int(r["source_record_index"]),
            )
        )
        for row in light_rows:
            records_read += 1
            if not row["assigned"]:
                reasons["UNASSIGNED"] = reasons.get("UNASSIGNED", 0) + 1
                continue
            set_a += 1
            p_tok = row["prompt_tokens"]
            h_tok = row["cached_tokens"]
            c_tok = row["completion_tokens"]
            p_ok = p_tok is not None
            r_ok = p_ok and h_tok is not None and int(h_tok) <= int(p_tok)
            if p_ok:
                set_p += 1
            if r_ok:
                set_r += 1
            h_ns = row["handle_ns"]
            if h_ns is not None and not (meta.window_start_ns <= int(h_ns) < meta.window_end_ns):
                outside_handle += 1

            tok_slice_raw = row["token_slice"]
            if (
                not row["candidate"]
                or not tok_slice_raw
                or h_ns is None
                or row["local_prompt"] is None
            ):
                reasons["NOT_ENCODED"] = reasons.get("NOT_ENCODED", 0) + 1
                continue

            slice_ref = TokenSlice.model_validate_json(tok_slice_raw)
            if slice_ref.token_count > MAX_SINGLE_RECORD_TOKENS:
                reasons["RECORD_TOKEN_LIMIT"] = reasons.get("RECORD_TOKEN_LIMIT", 0) + 1
                continue
            try:
                ids = read_slice(tok_dir, slice_ref)
            except (OSError, TokenScopeError) as exc:
                raise TokenScopeError(
                    "SOURCE_UNAVAILABLE", "MA token shard missing or digest mismatch", 409
                ) from exc

            set_e += 1
            if r_ok:
                set_q += 1
            hash_id = str(row["hash_id"] or "")
            if hash_id in seen_hashes:
                dup_hashes += 1
            else:
                seen_hashes.add(hash_id)

            if has_body_cols and row["body_layout"] == "indexed_body_chunks_v1":
                raw_input = IndexedBodyChunkResolver.read_from_row(run_dir / "bodies", row)
            else:
                inline_row = db.execute(
                    "SELECT request_input FROM records WHERE rowid=?", (row["_rowid"],)
                ).fetchone()
                raw_input = str(inline_row[0] or "") if inline_row is not None else ""

            role_val: Literal["pre", "now", "single"] = "pre" if row["role"] == "pre" else "now"
            encoded_rows.append(
                EncodedKvRecord(
                    source_role=role_val,
                    source_record_index=int(row["source_record_index"]),
                    instance_uuid=instance_uuid,
                    appid=str(row["appid"] or ""),
                    hash_id=hash_id,
                    request_ns=int(row["request_ns"]),
                    handle_ns=int(h_ns),
                    local_input_tokens=len(ids),
                    prompt_tokens=int(p_tok) if p_ok else None,
                    cached_tokens=int(h_tok) if r_ok else None,
                    completion_tokens=int(c_tok) if c_tok is not None else None,
                    token_ids=ids,
                    raw_request_input=raw_input,
                )
            )

    quality = QualitySummary(
        records_read=str(records_read),
        outside_selection_count="0",
        outside_handle_count=str(outside_handle),
        set_a_assigned=str(set_a),
        set_p_prompt_valid=str(set_p),
        set_r_real_valid=str(set_r),
        set_e_encoded=str(set_e),
        set_q_paired=str(set_q),
        duplicate_hash_rows=str(dup_hashes),
        reasons={k: str(v) for k, v in sorted(reasons.items())},
    )
    return encoded_rows, quality, {"reused_ma_token_shards": True}


def _load_from_ma_file_2h(
    base: MonitoringService | None,
    meta: ResolvedSourceMeta,
    instance_uuid: str,
    *,
    token_work_dir: Path | None = None,
    encoder_override: EncodingBatchService | None = None,
) -> tuple[list[EncodedKvRecord], QualitySummary, dict[str, Any]]:
    csv_path = meta.snapshot_csv_path
    assert csv_path is not None
    if not csv_path.is_file():
        raise TokenScopeError("SOURCE_UNAVAILABLE", "Snapshot MA CSV missing", 409)

    encoder = encoder_override
    enc_cache: EncodingCacheStore | None = None
    cache_stats: dict[str, Any] | None = None
    if encoder is None:
        if base is None:
            raise TokenScopeError("INTERNAL_ERROR", "MonitoringService required for encoding", 500)
        assets = base.assets.load(meta.settings.model_id)
        profile = profile_for(meta.settings, base.cpu_budget)
        encoder = EncodingBatchService(ModelEncoder(assets, meta.settings, profile))
        cache_mode = os.environ.get("TOKENSCOPE_ENCODING_CACHE_MODE", "auto")
        enc_cache = EncodingCacheStore(base.state_root, mode=cache_mode)
        cache_stats = new_cache_stats(cache_mode)

    records_read = 0
    outside_selection = 0
    outside_handle = 0
    set_a = set_p = set_r = set_e = set_q = 0
    seen_hashes: set[str] = set()
    dup_hashes = 0
    reasons: dict[str, int] = {}

    candidates: list[dict[str, Any]] = []
    csv.field_size_limit(2**31 - 1)
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, None)
        if not header or not set(MA_REQUIRED_COLUMNS) <= set(header):
            raise TokenScopeError("MISSING_COLUMNS", "Missing required MA CSV columns", 422)
        for index, cells in enumerate(reader, 1):
            if len(cells) != len(header):
                continue
            values = dict(zip(header, cells, strict=True))
            if values.get("instance_uuid", "") != instance_uuid:
                continue
            records_read += 1
            if "model_standard_name" in values:
                spec = values["model_standard_name"].strip()
                if not spec or spec != meta.cohort_identity.model_standard_name:
                    reasons["INVALID_SPEC"] = reasons.get("INVALID_SPEC", 0) + 1
                    continue
            try:
                req_ns = parse_utc(values.get("request_time", ""))[0]
            except InvalidRow:
                reasons["INVALID_REQUEST_TIME"] = reasons.get("INVALID_REQUEST_TIME", 0) + 1
                continue
            if not (meta.window_start_ns <= req_ns < meta.window_end_ns):
                outside_selection += 1
                continue

            set_a += 1
            try:
                p_tok = token_cell(values.get("prompt_tokens", ""))
            except ValueError:
                p_tok = None
            try:
                h_tok = token_cell(values.get("cached_tokens", ""))
            except ValueError:
                h_tok = None
            try:
                c_tok = token_cell(values.get("completion_tokens", ""))
            except ValueError:
                c_tok = None
            p_ok = p_tok is not None
            r_ok = p_tok is not None and h_tok is not None and h_tok <= p_tok
            if p_ok:
                set_p += 1
            if r_ok:
                set_r += 1

            try:
                h_ns = parse_utc(values.get("model_handle_start_time", ""))[0]
            except InvalidRow:
                reasons["INVALID_HANDLE_TIME"] = reasons.get("INVALID_HANDLE_TIME", 0) + 1
                continue
            if not (meta.window_start_ns <= h_ns < meta.window_end_ns):
                outside_handle += 1

            hash_id = values.get("hash_id", "").strip()
            appid = values.get("appid", "").strip()
            if not hash_id or not appid:
                reasons["INVALID_ID"] = reasons.get("INVALID_ID", 0) + 1
                continue

            raw = values.get("request_input", "")
            if len(raw.encode("utf-8")) > MAX_SINGLE_RECORD_BYTES:
                reasons["RECORD_BYTE_LIMIT"] = reasons.get("RECORD_BYTE_LIMIT", 0) + 1
                continue
            try:
                norm, _, _ = validate_and_normalize_request(raw, meta.settings)
                effective_raw = norm.effective_body
            except InvalidRow as exc:
                reasons[exc.code] = reasons.get(exc.code, 0) + 1
                continue

            candidates.append(
                {
                    "index": index,
                    "appid": appid,
                    "hash_id": hash_id,
                    "request_ns": req_ns,
                    "handle_ns": h_ns,
                    "prompt_tokens": p_tok if p_ok else None,
                    "cached_tokens": h_tok if r_ok else None,
                    "completion_tokens": c_tok,
                    "r_ok": r_ok,
                    "raw": effective_raw,
                }
            )

    # Bounded batch encoding (256 rows / 16 MiB), compute_json_tokens=False
    writer = TokenShardWriter(token_work_dir) if token_work_dir is not None else None
    encoded_rows: list[EncodedKvRecord] = []
    try:
        pos = 0
        while pos < len(candidates):
            batch: list[dict[str, Any]] = []
            batch_bytes = 0
            while pos < len(candidates):
                item = candidates[pos]
                sz = len(item["raw"].encode("utf-8"))
                if batch and (len(batch) >= 256 or batch_bytes + sz > 16 * 1024 * 1024):
                    break
                batch.append(item)
                batch_bytes += sz
                pos += 1
            raws = [b["raw"] for b in batch]
            if enc_cache is not None:
                results = enc_cache.encode_batch_with_cache(
                    encoder,
                    raws,
                    compute_json_tokens=False,
                    compact_evidence=True,
                    stats=cache_stats,
                )
            else:
                results = encoder.encode_batch(
                    raws, compute_json_tokens=False, compact_evidence=True
                )
            for item, res in zip(batch, results, strict=True):
                if isinstance(res, EncodingFailure):
                    reasons[res.code] = reasons.get(res.code, 0) + 1
                    continue
                if len(res.prompt_ids) > MAX_SINGLE_RECORD_TOKENS:
                    reasons["RECORD_TOKEN_LIMIT"] = reasons.get("RECORD_TOKEN_LIMIT", 0) + 1
                    continue
                if writer is not None:
                    writer.append(res.prompt_ids)
                set_e += 1
                if item["r_ok"]:
                    set_q += 1
                if item["hash_id"] in seen_hashes:
                    dup_hashes += 1
                else:
                    seen_hashes.add(item["hash_id"])
                encoded_rows.append(
                    EncodedKvRecord(
                        source_role="single",
                        source_record_index=item["index"],
                        instance_uuid=instance_uuid,
                        appid=item["appid"],
                        hash_id=item["hash_id"],
                        request_ns=item["request_ns"],
                        handle_ns=item["handle_ns"],
                        local_input_tokens=len(res.prompt_ids),
                        prompt_tokens=item["prompt_tokens"],
                        cached_tokens=item["cached_tokens"],
                        completion_tokens=item["completion_tokens"],
                        token_ids=list(res.prompt_ids),
                        raw_request_input=item["raw"],
                    )
                )
    finally:
        if writer is not None:
            writer.close()

    encoded_rows.sort(
        key=lambda r: (r.handle_ns, _role_order(r.source_role), r.source_record_index)
    )
    quality = QualitySummary(
        records_read=str(records_read),
        outside_selection_count=str(outside_selection),
        outside_handle_count=str(outside_handle),
        set_a_assigned=str(set_a),
        set_p_prompt_valid=str(set_p),
        set_r_real_valid=str(set_r),
        set_e_encoded=str(set_e),
        set_q_paired=str(set_q),
        duplicate_hash_rows=str(dup_hashes),
        reasons={k: str(v) for k, v in sorted(reasons.items())},
    )
    meta_stats = (
        {"encoding_cache": finalize_cache_stats(cache_stats)}
        if cache_stats is not None
        else {"encoding_cache": None}
    )
    return encoded_rows, quality, meta_stats


def compute_source_identity_digest(meta: ResolvedSourceMeta, selected_uuids: list[str]) -> str:
    payload = {
        "source_kind": meta.source_kind,
        "source_digest": meta.source_digest,
        "source_roles": list(meta.source_roles),
        "window_start_ns": meta.window_start_ns,
        "window_end_ns": meta.window_end_ns,
        "model_id": meta.settings.model_id,
        "model_standard_name": meta.cohort_identity.model_standard_name,
        "asset_identity": meta.asset_identity,
        "settings": meta.settings.model_dump(mode="json"),
        "selected_uuids": selected_uuids,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
