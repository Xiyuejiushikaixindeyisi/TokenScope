"""MA single-source internal 2-hour windowing adapter (B4 / D1 P7, no frontend UI)."""

import csv
import io
import logging
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tokenscope.domain import ModelId, ModelSettings, check_model_mismatch_probe
from tokenscope.errors import TokenScopeError
from tokenscope.ingestion.csv_reader import (
    InvalidRow,
    parse_utc,
    validate_and_normalize_request,
)
from tokenscope.monitoring.ma.ingest import COLUMNS, connect, token_cell

logger = logging.getLogger(__name__)

HOUR_NS = 3600_000_000_000
Text = str


class WindowOverride(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    pre_start: str = Field(min_length=1, max_length=512)
    now_start: str = Field(min_length=1, max_length=512)
    now_end: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def check_consecutive_hours(self) -> Self:
        s, m, e = [parse_utc(v)[0] for v in (self.pre_start, self.now_start, self.now_end)]
        if m - s != HOUR_NS or e - m != HOUR_NS:
            raise ValueError("pre and now must each span exactly one consecutive hour")
        return self


class MaSingleSourceSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    submission_key: str = Field(min_length=1, max_length=512)
    file_ref: str = Field(min_length=1, max_length=512)
    model_standard_name: str = Field(min_length=1, max_length=512)
    model_id: ModelId
    source_timezone: Literal["UTC"] = "UTC"
    window_override: WindowOverride | None = None
    outside_window_policy: Literal["reject", "record_and_exclude"] = "reject"

    @model_validator(mode="after")
    def check_policy(self) -> Self:
        if self.window_override is None and self.outside_window_policy != "reject":
            raise ValueError(
                "outside_window_policy must be 'reject' when window_override is omitted"
            )
        return self


class AmbiguousMultiHourError(TokenScopeError):
    def __init__(self, details: dict[str, Any]) -> None:
        self.details = details
        super().__init__(
            "AMBIGUOUS_MULTI_HOUR_FILE",
            "Single MA file spans outside the inferred 2-hour UTC window; supply explicit window_override",
            422,
        )

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}


def _ns_to_utc(ns: int) -> str:
    sec, rem = divmod(ns, 1_000_000_000)
    dt = datetime.fromtimestamp(sec, tz=UTC)
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{rem:09d}Z"


def _ns_to_hour_iso(hour_ns: int) -> str:
    dt = datetime.fromtimestamp(hour_ns // 1_000_000_000, tz=UTC)
    return dt.strftime("%Y-%m-%dT%H:00:00Z")


def scan_and_resolve_single_source_windows(
    stream: Any,
    request: MaSingleSourceSubmit,
    *,
    source_file_sha256: str | None = None,
) -> tuple[str, str, str, dict[str, Any]]:
    """Stream single MA CSV once to resolve pre/now UTC windows and enforce multi-hour guard."""
    csv.field_size_limit(2**31 - 1)
    wrapper = io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")
    reader = csv.reader(wrapper, strict=True)
    try:
        header = next(reader, None)
        if not header or len(set(header)) != len(header) or not set(COLUMNS) <= set(header):
            raise TokenScopeError("MISSING_COLUMNS", "Missing or duplicate MA CSV columns", 422)
        rt_idx = header.index("request_time")
        min_ns: int | None = None
        max_ns: int | None = None
        hourly: Counter[int] = Counter()
        total_rows = 0
        unparseable = 0
        valid_times: list[int] = []
        for cells in reader:
            total_rows += 1
            if len(cells) != len(header):
                unparseable += 1
                continue
            try:
                ns = parse_utc(cells[rt_idx])[0]
            except InvalidRow:
                unparseable += 1
                continue
            if min_ns is None or ns < min_ns:
                min_ns = ns
            if max_ns is None or ns > max_ns:
                max_ns = ns
            hour_bucket = (ns // HOUR_NS) * HOUR_NS
            hourly[hour_bucket] += 1
            valid_times.append(ns)
    except (csv.Error, UnicodeError) as exc:
        raise TokenScopeError("MALFORMED_CSV", "MA CSV encoding or quoting invalid", 422) from exc
    finally:
        wrapper.detach()

    if request.window_override is not None:
        pre_ns, pre_utc = parse_utc(request.window_override.pre_start)
        now_ns, now_utc = parse_utc(request.window_override.now_start)
        end_ns, end_utc = parse_utc(request.window_override.now_end)
        resolution = "explicit_override"
    else:
        if min_ns is None:
            raise TokenScopeError(
                "INVALID_ARGUMENT", "Single MA file has no valid request_time to infer window", 422
            )
        pre_ns = (min_ns // HOUR_NS) * HOUR_NS
        now_ns = pre_ns + HOUR_NS
        end_ns = now_ns + HOUR_NS
        pre_utc, now_utc, end_utc = _ns_to_utc(pre_ns), _ns_to_utc(now_ns), _ns_to_utc(end_ns)
        resolution = "auto_first_utc_hour"

    pre_count = sum(1 for t in valid_times if pre_ns <= t < now_ns)
    now_count = sum(1 for t in valid_times if now_ns <= t < end_ns)
    outside_count = len(valid_times) - pre_count - now_count

    if outside_count > 0 and request.outside_window_policy == "reject":
        sorted_hours = sorted(hourly.items())
        buckets = [
            {"hour_start_utc": _ns_to_hour_iso(h), "count": str(c)} for h, c in sorted_hours[:72]
        ]
        overflow = max(0, len(sorted_hours) - 72)
        raise AmbiguousMultiHourError(
            {
                "code": "AMBIGUOUS_MULTI_HOUR_FILE",
                "observed_min_request_time_utc": _ns_to_utc(min_ns) if min_ns is not None else "",
                "observed_max_request_time_utc": _ns_to_utc(max_ns) if max_ns is not None else "",
                "inferred_t0_utc": pre_utc,
                "outside_window_count": str(outside_count),
                "hourly_buckets": buckets,
                "hourly_buckets_overflow_count": str(overflow),
            }
        )

    manifest = {
        "schema_version": "1.1.0",
        "source_mode": "single_file_windowed",
        "source_file_sha256": source_file_sha256 or ("0" * 64),
        "window_resolution": resolution,
        "pre_start": pre_utc,
        "now_start": now_utc,
        "now_end": end_utc,
        "outside_window_policy": request.outside_window_policy,
        "records_read": str(total_rows),
        "pre_count": str(pre_count),
        "now_count": str(now_count),
        "outside_window_count": str(outside_count),
        "unparseable_time_count": str(unparseable),
    }
    return pre_utc, now_utc, end_utc, manifest


def ingest_single_source(
    path: Path,
    source: Path,
    *,
    pre_start_utc: str,
    now_start_utc: str,
    now_end_utc: str,
    model_standard_name: str,
    settings: ModelSettings,
    outside_window_policy: str = "reject",
) -> dict[str, int]:
    """Stream one MA CSV and partition into pre/now rows inside standard MA records table."""
    pre_ns = parse_utc(pre_start_utc)[0]
    now_ns = parse_utc(now_start_utc)[0]
    end_ns = parse_utc(now_end_utc)[0]
    csv.field_size_limit(2**31 - 1)
    counts = {"pre": 0, "now": 0, "outside": 0, "unparseable": 0, "read": 0}
    role_index = {"pre": 0, "now": 0}
    probe_limit = 1000
    probe_rows = 0
    probe_mismatches = 0
    probe_observed: Counter[str] = Counter()
    probe_checked = False
    from tokenscope.storage.content_store import BodyChunkWriter, body_storage_mode

    mode = body_storage_mode()
    chunk_writer = BodyChunkWriter(path.parent / "bodies") if mode == "indexed_body_chunks_v1" else None
    try:
        with connect(path) as db, source.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            try:
                header = next(reader, None)
                if not header or len(set(header)) != len(header) or not set(COLUMNS) <= set(header):
                    raise TokenScopeError("MISSING_COLUMNS", "Missing or duplicate MA CSV columns", 422)
                while True:
                    line_start = reader.line_num + 1
                    cells = next(reader, None)
                    if cells is None:
                        break
                    counts["read"] += 1
                    errors: list[tuple[str, str]] = []
                    values = dict(zip(header, cells, strict=True)) if len(cells) == len(header) else {}
                    if not values:
                        errors.append(("csv", "COLUMN_COUNT"))
                    times: dict[str, int | None] = {}
                    for field in ("request_time", "model_handle_start_time"):
                        try:
                            times[field] = parse_utc(values.get(field, ""))[0]
                        except InvalidRow as exc:
                            times[field] = None
                            errors.append((field, exc.code))
                    req_ns = times["request_time"]
                    if req_ns is None:
                        counts["unparseable"] += 1
                        role = "now"
                    elif pre_ns <= req_ns < now_ns:
                        counts["pre"] += 1
                        role = "pre"
                    elif now_ns <= req_ns < end_ns:
                        counts["now"] += 1
                        role = "now"
                    else:
                        counts["outside"] += 1
                        if outside_window_policy == "record_and_exclude":
                            continue
                        raise TokenScopeError(
                            "OUTSIDE_WINDOW", f"Window violation at row {counts['read']}", 422
                        )
                    role_index[role] += 1
                    index = role_index[role]

                    uuid = values.get("instance_uuid", "")
                    valid_uuid = bool(uuid.strip()) and "\x00" not in uuid and len(uuid) <= 512
                    if not valid_uuid:
                        errors.append(("instance_uuid", "INVALID_ID"))
                    spec_ok = True
                    if "model_standard_name" in values:
                        spec = values["model_standard_name"]
                        if spec and spec != model_standard_name:
                            raise TokenScopeError(
                                "MIXED_SPEC", f"Mixed specification at {role}:{index}", 422
                            )
                        if not spec:
                            spec_ok = False
                            errors.append(("model_standard_name", "MISSING_SPEC"))
                    tokens: dict[str, int | None] = {}
                    for field in ("prompt_tokens", "cached_tokens", "completion_tokens"):
                        try:
                            tokens[field] = token_cell(values.get(field, ""))
                        except ValueError as exc:
                            tokens[field] = None
                            errors.append((field, str(exc)))
                    p, h = tokens["prompt_tokens"], tokens["cached_tokens"]
                    if p is not None and h is not None and h > p:
                        tokens["cached_tokens"] = None
                        errors.append(("cached_tokens", "CACHE_EXCEEDS_INPUT"))
                    ids_ok = True
                    for field in ("hash_id", "appid"):
                        if not values.get(field, "").strip() or "\x00" in values.get(field, ""):
                            ids_ok = False
                            errors.append((field, "INVALID_ID"))
                    raw = values.get("request_input", "")
                    raw_ok = True
                    probe_rows += 1
                    try:
                        norm, _, _ = validate_and_normalize_request(raw, settings)
                        raw = norm.effective_body
                    except InvalidRow as exc:
                        raw_ok = False
                        errors.append((exc.field, exc.code))
                        if probe_rows <= probe_limit and exc.code == "MODEL_MISMATCH":
                            probe_mismatches += 1
                            if exc.observed_value:
                                probe_observed[exc.observed_value] += 1
                    if not probe_checked and probe_rows == probe_limit:
                        probe_checked = True
                        warn = check_model_mismatch_probe(
                            probe_limit, probe_mismatches, dict(probe_observed), settings
                        )
                        if warn is not None:
                            logger.warning("%s", warn["message"])
                    assigned = valid_uuid and spec_ok and req_ns is not None
                    candidate = (
                        assigned and ids_ok and raw_ok and times["model_handle_start_time"] is not None
                    )
                    if not candidate:
                        # Rejected rows never inline GB-scale request_input into SQLite.
                        c_file, c_off, c_len = (
                            None,
                            None,
                            len(raw.encode("utf-8", errors="surrogatepass")),
                        )
                        inline_raw: str | None = None
                        b_layout = "rejected_omitted_v1"
                    elif chunk_writer is not None:
                        c_file, c_off, c_len = chunk_writer.append(raw)
                        inline_raw = ""
                        b_layout = "indexed_body_chunks_v1"
                    else:
                        c_file, c_off, c_len = (
                            None,
                            None,
                            len(raw.encode("utf-8", errors="surrogatepass")),
                        )
                        inline_raw = raw
                        b_layout = "legacy_sqlite_inline"
                    db.execute(
                        """INSERT INTO records(role,source_record_index,line_start,line_end,
                        instance_uuid,hash_id,appid,request_ns,handle_ns,request_input,prompt_tokens,
                        cached_tokens,completion_tokens,assigned,candidate,
                        body_layout,body_chunk_file,body_offset_bytes,body_length_bytes)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            role,
                            index,
                            line_start,
                            reader.line_num,
                            uuid,
                            values.get("hash_id"),
                            values.get("appid"),
                            req_ns,
                            times["model_handle_start_time"],
                            inline_raw,
                            tokens["prompt_tokens"],
                            tokens["cached_tokens"],
                            tokens["completion_tokens"],
                            int(assigned),
                            int(candidate),
                            b_layout,
                            c_file,
                            c_off,
                            c_len,
                        ),
                    )
                    db.executemany(
                        "INSERT INTO issues VALUES (?,?,?,?,?,?)",
                        [
                            (role, index, line_start, reader.line_num, field, code)
                            for field, code in errors
                        ],
                    )
                    if counts["read"] % 256 == 0:
                        db.commit()
                if not probe_checked and probe_rows > 0:
                    warn = check_model_mismatch_probe(
                        probe_rows, probe_mismatches, dict(probe_observed), settings
                    )
                    if warn is not None:
                        logger.warning("%s", warn["message"])
            except (csv.Error, UnicodeError) as exc:
                raise TokenScopeError(
                    "MALFORMED_CSV", "MA CSV encoding or quoting invalid", 422
                ) from exc
    finally:
        if chunk_writer is not None:
            chunk_writer.close()
    return counts
