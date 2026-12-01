"""Streaming offline CSV preprocessor and 1-page Data Reality Card generator (V5.1-C).

Design invariants (per AI_COLLABORATION_PROTOCOL.md):
- Strictly streaming O(1) row memory (< 512 MiB even on 20 GB+ CSVs).
- Zero silent column guessing or timezone guessing; missing columns fail fast with
  the detected source headers listed explicitly.
- Reuses V5.1-A accelerated `normalizer.py` (`leading-zero-v1`).
- Emits dual SHA256 (input & every output CSV), row-level lineage (`row_lineage.csv`),
  and a concise 1-page `data_reality_card.json` + `data_reality_card.md`.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import resource
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any, BinaryIO, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tokenscope.domain import DEFAULT_SETTINGS, ModelSettings, check_model_mismatch_probe
from tokenscope.errors import TokenScopeError
from tokenscope.ingestion.csv_reader import EPOCH, TIME_PATTERN
from tokenscope.ingestion.normalizer import (
    NORMALIZER_RULE_VERSION,
    normalize_and_parse_leading_zero_json,
)

PrepareMode = Literal["user", "ma_single", "ma_pair"]
EmptyCompletionPolicy = Literal["zero", "drop", "keep"]

USER_REQUIRED_COLUMNS = (
    "hash_id",
    "appid",
    "model_handle_start_time",
    "completion_tokens",
    "request_input",
)
USER_OPTIONAL_COLUMNS = ("common_name",)

MA_REQUIRED_COLUMNS = (
    "instance_uuid",
    "hash_id",
    "appid",
    "request_time",
    "model_handle_start_time",
    "prompt_tokens",
    "cached_tokens",
    "completion_tokens",
    "request_input",
)
MA_OPTIONAL_COLUMNS = ("model_standard_name",)

FIXED_OFFSET_RE = re.compile(r"^([+-])(\d{2}):(\d{2})$")
DAY_FIRST_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4}) (\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?)$")
MAX_CARDINALITY_TRACK = 100_000
MAX_REJECTION_SAMPLES = 20


@dataclass(frozen=True)
class PrepareConfig:
    input_path: Path
    output_dir: Path
    mode: PrepareMode
    model_id: str | None = None
    column_map: dict[str, str] | None = None
    timezone_name: str = "UTC"
    split_window_seconds: int | None = None
    empty_completion_policy: EmptyCompletionPolicy = "keep"
    extra_aliases: tuple[str, ...] = ()


class _HashingBinaryReader(io.RawIOBase):
    """Streaming SHA256 wrapper over a binary file object (zero extra pass)."""

    def __init__(self, stream: BinaryIO) -> None:
        self._stream = stream
        self._hasher = hashlib.sha256()
        self.total_bytes = 0

    def readable(self) -> bool:
        return True

    def readinto(self, b: bytearray | memoryview) -> int:  # type: ignore[override]
        chunk = self._stream.read(len(b))
        if not chunk:
            return 0
        n = len(chunk)
        b[:n] = chunk
        self._hasher.update(chunk)
        self.total_bytes += n
        return n

    @property
    def hexdigest(self) -> str:
        return self._hasher.hexdigest()


class _HashingCsvSink:
    """Streaming UTF-8 CSV writer that tracks exact output bytes, rows and SHA256."""

    def __init__(self, path: Path, columns: tuple[str, ...]) -> None:
        self.path = path
        self.columns = columns
        self._raw = path.open("wb")
        self._hasher = hashlib.sha256()
        self.total_bytes = 0
        self.rows_written = 0
        self._buf = io.StringIO()
        self._writer = csv.writer(self._buf, lineterminator="\n")
        self._write_row(list(columns))

    def _flush_buf(self) -> None:
        data = self._buf.getvalue().encode("utf-8")
        self._buf.seek(0)
        self._buf.truncate(0)
        if data:
            self._raw.write(data)
            self._hasher.update(data)
            self.total_bytes += len(data)

    def _write_row(self, row: list[str]) -> None:
        self._writer.writerow(row)
        self._flush_buf()

    def write_record(self, row: list[str]) -> int:
        self._write_row(row)
        self.rows_written += 1
        return self.rows_written

    def close(self) -> None:
        self._flush_buf()
        self._raw.flush()
        self._raw.close()

    @property
    def hexdigest(self) -> str:
        return self._hasher.hexdigest()


def resolve_timezone(name: str) -> tzinfo:
    """Resolve an explicit timezone declaration; never guess local OS timezone."""
    cleaned = name.strip()
    if cleaned in ("UTC", "Z", "utc"):
        return UTC
    m = FIXED_OFFSET_RE.fullmatch(cleaned)
    if m:
        sign, hh, mm = m.groups()
        hours, minutes = int(hh), int(mm)
        if hours > 23 or minutes > 59:
            raise TokenScopeError("INVALID_TIMEZONE", f"Invalid UTC offset: {name}", 422)
        delta = timedelta(hours=hours, minutes=minutes)
        return timezone(delta if sign == "+" else -delta)
    try:
        return ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as exc:
        raise TokenScopeError(
            "INVALID_TIMEZONE",
            f"Unsupported timezone '{name}'. Supply 'UTC', '+HH:MM', or a valid IANA name.",
            422,
        ) from exc


def parse_column_map(spec: str | None) -> dict[str, str]:
    """Parse explicit --column-map JSON string, JSON file path, or 'identity' preset."""
    if spec is None or not spec.strip() or spec.strip() == "identity":
        return {}
    raw = spec.strip()
    candidate_path = Path(raw)
    if candidate_path.is_file():
        text = candidate_path.read_text(encoding="utf-8")
    else:
        text = raw
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        raise TokenScopeError(
            "INVALID_COLUMN_MAP",
            "Column map must be valid JSON object or path to a JSON file",
            422,
        ) from exc
    if not isinstance(parsed, dict) or not all(
        isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip()
        for k, v in parsed.items()
    ):
        raise TokenScopeError(
            "INVALID_COLUMN_MAP",
            "Column map must be a JSON object mapping standard_column -> source_column",
            422,
        )
    return dict(parsed)


def parse_timestamp_to_utc(value: str, default_tz: tzinfo) -> tuple[int, str] | None:
    """Parse timestamp string using explicit timezone for naive values; return (ns, utc_iso)."""
    normalized = value.strip()
    if not normalized:
        return None
    day_first = DAY_FIRST_RE.fullmatch(normalized)
    if day_first:
        day, month, year, clock_text = day_first.groups()
        normalized = f"{year}-{month}-{day} {clock_text}"
    matched = TIME_PATTERN.fullmatch(normalized)
    if matched is None:
        return None
    date_part, clock_part, fraction, offset = matched.groups()
    try:
        naive = datetime.fromisoformat(f"{date_part}T{clock_part}")
        if offset:
            if offset == "Z":
                dt = naive.replace(tzinfo=UTC)
            else:
                hours, minutes = int(offset[1:3]), int(offset[4:6])
                if hours > 23 or minutes > 59:
                    return None
                delta = timedelta(hours=hours, minutes=minutes)
                dt = naive.replace(tzinfo=timezone(delta if offset[0] == "+" else -delta))
            utc_dt = dt.astimezone(UTC)
        else:
            utc_dt = naive.replace(tzinfo=default_tz).astimezone(UTC)
        elapsed = utc_dt - EPOCH
        nanos = int((fraction or "").ljust(9, "0"))
        ns = (elapsed.days * 86400 + elapsed.seconds) * 1_000_000_000 + nanos
        if not -(2**63) <= ns <= 2**63 - 1:
            return None
    except (ValueError, OverflowError):
        return None
    return ns, utc_dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{nanos:09d}Z"


def _ns_to_utc_iso(ns: int) -> str:
    sec, rem = divmod(ns, 1_000_000_000)
    dt = EPOCH + timedelta(seconds=sec)
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{rem:09d}Z"


def _ns_to_hour_bucket(ns: int) -> str:
    sec = ns // 1_000_000_000
    dt = (EPOCH + timedelta(seconds=sec)).replace(minute=0, second=0, microsecond=0)
    return dt.strftime("%Y-%m-%dT%H:00:00Z")


def _resolve_header_indices(
    header: list[str] | None,
    mode: PrepareMode,
    column_map: dict[str, str],
) -> tuple[dict[str, int], tuple[str, ...]]:
    if not header:
        raise TokenScopeError("EMPTY_CSV", "Input CSV has no header row", 422)
    if len(set(header)) != len(header):
        dups = sorted(k for k, v in Counter(header).items() if v > 1)
        raise TokenScopeError(
            "DUPLICATE_CSV_COLUMNS",
            f"Duplicate columns in input CSV header: {dups}",
            422,
        )
    header_idx = {name: idx for idx, name in enumerate(header)}
    required = USER_REQUIRED_COLUMNS if mode == "user" else MA_REQUIRED_COLUMNS
    optional = USER_OPTIONAL_COLUMNS if mode == "user" else MA_OPTIONAL_COLUMNS

    missing: list[str] = []
    col_indices: dict[str, int] = {}
    out_cols: list[str] = []
    for std_col in required:
        src_col = column_map.get(std_col, std_col)
        if src_col not in header_idx:
            missing.append(f"{std_col} (mapped from '{src_col}')")
        else:
            col_indices[std_col] = header_idx[src_col]
            out_cols.append(std_col)
    if missing:
        raise TokenScopeError(
            "MISSING_REQUIRED_COLUMNS",
            f"Missing required columns for mode={mode}: {missing}. "
            f"Detected source CSV headers: {header}. "
            "Supply explicit --column-map JSON to map non-standard headers.",
            422,
        )
    for opt_col in optional:
        src_col = column_map.get(opt_col, opt_col)
        if src_col in header_idx:
            col_indices[opt_col] = header_idx[src_col]
            out_cols.append(opt_col)
    return col_indices, tuple(out_cols)


def _find_min_request_time_ns(
    input_path: Path, req_idx: int, default_tz: tzinfo
) -> int | None:
    """Lightweight O(1)-memory pass to locate earliest valid request_time for ma_pair."""
    csv.field_size_limit(2**31 - 1)
    min_ns: int | None = None
    with input_path.open("rb") as raw_f:
        wrapper = io.TextIOWrapper(raw_f, encoding="utf-8-sig", newline="", errors="strict")
        reader = csv.reader(wrapper, strict=True)
        next(reader, None)  # skip header
        for cells in reader:
            if req_idx >= len(cells):
                continue
            parsed = parse_timestamp_to_utc(cells[req_idx], default_tz)
            if parsed is not None:
                ns = parsed[0]
                if min_ns is None or ns < min_ns:
                    min_ns = ns
    return min_ns


def _render_reality_card_md(card: dict[str, Any]) -> str:
    """Render concise 1-page Markdown Data Reality Card."""
    outputs_md = "\n".join(
        f"| `{o['path']}` | {o['rows']:,} | {o['bytes']:,} B | `{o['sha256']}` |"
        for o in card["outputs"]
    )
    models_top = ", ".join(
        f"`{k}` ({v:,})" for k, v in list(card["model_names_observed"].items())[:6]
    ) or "—"
    rej_md = ", ".join(
        f"`{k}`: {v:,}" for k, v in card["rejection_reason_counts"].items()
    ) or "None"
    warn_block = ""
    if card["early_warnings"]:
        warn_lines = "\n".join(f"- **{w['code']}**: {w['message']}" for w in card["early_warnings"])
        warn_block = f"\n## Early Warnings\n{warn_lines}\n"
    match_rate = (
        f"{card['model_alias_match_rate']:.2%}"
        if card["model_alias_match_rate"] is not None
        else "N/A (no --model specified)"
    )
    extra_aliases_md = (
        ", ".join(f"`{a}`" for a in card["extra_aliases"]) if card.get("extra_aliases") else "None"
    )
    unmatched_md = (
        ", ".join(f"`{m}`" for m in card["unmatched_observed_models"])
        if card.get("unmatched_observed_models")
        else "None"
    )
    remediation_row = ""
    if card.get("unmatched_observed_models") and card.get("remediation_endpoint"):
        remediation_row = (
            f"| Alias remediation (`{card['remediation_endpoint']}`) | "
            f"{card['remediation_hint']} |\n"
        )
    return (
        f"# Data Reality Card (`tokenscope ingest-prepare`)\n\n"
        f"- **Mode**: `{card['mode']}` · **Model**: `{card['model_id'] or 'unspecified'}` · "
        f"**Extra aliases**: {extra_aliases_md} · "
        f"**Timezone**: `{card['timezone']}` · **Empty completion policy**: `{card['empty_completion_policy']}`\n"
        f"- **Input**: `{card['input_path']}` ({card['input_bytes']:,} B) · "
        f"**Input SHA256**: `{card['input_sha256']}`\n"
        f"- **Rows**: read `{card['total_rows_read']:,}` | written `{card['written_rows']:,}` | "
        f"dropped `{card['dropped_rows']:,}` | peak RSS `{card['peak_rss_bytes']:,}` B | "
        f"elapsed `{card['elapsed_seconds']:.2f}s`\n"
        f"{warn_block}\n"
        f"## Output Artifacts (Dual SHA256)\n\n"
        f"| File | Rows | Bytes | SHA256 |\n"
        f"| --- | ---: | ---: | --- |\n"
        f"{outputs_md}\n\n"
        f"## Quality, Normalization & Time Profile\n\n"
        f"| Dimension | Observed Value |\n"
        f"| --- | --- |\n"
        f"| Observed `request_input.model` | {models_top} |\n"
        f"| Alias match rate | {match_rate} |\n"
        f"| Unmatched `request_input.model` | {unmatched_md} |\n"
        f"{remediation_row}"
        f"| `leading-zero-v1` repaired | {card['normalization']['repaired_rows']:,} "
        f"({card['normalization']['repair_rate']:.2%}) |\n"
        f"| Empty `completion_tokens` | {card['empty_field_counts'].get('completion_tokens', 0):,} "
        f"(filled_zero={card['empty_completion_actions']['filled_zero']:,}, "
        f"dropped={card['empty_completion_actions']['dropped']:,}, "
        f"kept={card['empty_completion_actions']['kept']:,}) |\n"
        f"| Time span (UTC) | `{card['time_span_utc']['min'] or '—'}` → "
        f"`{card['time_span_utc']['max'] or '—'}` ({len(card['hourly_buckets_utc'])} hour buckets) |\n"
        f"| Handle-time monotonicity violations | {card['handle_time_monotonic_violations']:,} |\n"
        f"| Unique `appid` / `instance_uuid` | {card['unique_appids_count']:,} / "
        f"{card['unique_instance_uuids_count']:,} |\n"
        f"| Rejection reasons | {rej_md} |\n"
        f"| Lineage trace | `{card['row_lineage_file']}` |\n"
    )


def prepare_csv(config: PrepareConfig) -> dict[str, Any]:
    """Stream-preprocess a raw CSV into normalized TokenScope CSV(s) + Data Reality Card."""
    started = time.monotonic()
    input_path = config.input_path.resolve()
    if not input_path.is_file():
        raise TokenScopeError("INPUT_NOT_FOUND", f"Input CSV not found: {input_path}", 404)
    if config.mode not in ("user", "ma_single", "ma_pair"):
        raise TokenScopeError("INVALID_MODE", f"Unsupported mode: {config.mode}", 422)
    if config.empty_completion_policy not in ("zero", "drop", "keep"):
        raise TokenScopeError(
            "INVALID_EMPTY_COMPLETION_POLICY",
            f"Unsupported empty_completion_policy: {config.empty_completion_policy}",
            422,
        )
    cleaned_extra_aliases: list[str] = []
    for raw_alias in config.extra_aliases:
        alias = raw_alias.strip()
        if not alias:
            raise TokenScopeError(
                "INVALID_EXTRA_ALIAS",
                "--extra-alias values must be non-empty exact model names",
                422,
            )
        if alias not in cleaned_extra_aliases:
            cleaned_extra_aliases.append(alias)
    extra_aliases_tuple = tuple(cleaned_extra_aliases)

    settings: ModelSettings | None = None
    allowed_models: set[str] | None = None
    allowed_aliases_ordered: list[str] | None = None
    if config.model_id is not None:
        if config.model_id not in DEFAULT_SETTINGS:
            raise TokenScopeError(
                "MODEL_NOT_FOUND",
                f"Unknown model_id '{config.model_id}'. Valid: {sorted(DEFAULT_SETTINGS)}",
                422,
            )
        settings = DEFAULT_SETTINGS[config.model_id]
        allowed_aliases_ordered = list(
            dict.fromkeys([settings.model_id, *settings.model_aliases, *extra_aliases_tuple])
        )
        allowed_models = set(allowed_aliases_ordered)
    elif extra_aliases_tuple:
        raise TokenScopeError(
            "INVALID_REQUEST",
            "--extra-alias requires --model to be specified",
            422,
        )

    default_tz = resolve_timezone(config.timezone_name)
    col_map = dict(config.column_map or {})
    split_seconds = config.split_window_seconds
    if config.mode == "ma_pair":
        if split_seconds is None:
            split_seconds = 3600
        if split_seconds <= 0:
            raise TokenScopeError("INVALID_SPLIT_WINDOW", "split_window_seconds must be > 0", 422)

    out_dir = config.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    csv.field_size_limit(2**31 - 1)

    # Peek header first so missing columns fail fast before creating any output files.
    with input_path.open("rb") as peek_f:
        peek_wrapper = io.TextIOWrapper(peek_f, encoding="utf-8-sig", newline="", errors="strict")
        try:
            header = next(csv.reader(peek_wrapper, strict=True), None)
        except (csv.Error, UnicodeError) as exc:
            raise TokenScopeError("MALFORMED_CSV", f"Unable to read CSV header: {exc}", 422) from exc
    col_indices, out_cols = _resolve_header_indices(header, config.mode, col_map)

    split_bounds: tuple[int, int, int] | None = None
    window_overlap_check: dict[str, Any] | None = None
    if config.mode == "ma_pair":
        assert split_seconds is not None
        min_req_ns = _find_min_request_time_ns(input_path, col_indices["request_time"], default_tz)
        if min_req_ns is not None:
            w_ns = split_seconds * 1_000_000_000
            t0 = (min_req_ns // w_ns) * w_ns
            t1 = t0 + w_ns
            t2 = t1 + w_ns
            split_bounds = (t0, t1, t2)
            window_overlap_check = {
                "disjoint": True,
                "split_window_seconds": split_seconds,
                "pre_window_utc": [_ns_to_utc_iso(t0), _ns_to_utc_iso(t1)],
                "now_window_utc": [_ns_to_utc_iso(t1), _ns_to_utc_iso(t2)],
            }

    sinks: dict[str, _HashingCsvSink] = {}
    if config.mode == "user":
        sinks["main"] = _HashingCsvSink(out_dir / "prepared_user.csv", out_cols)
    elif config.mode == "ma_single":
        sinks["main"] = _HashingCsvSink(out_dir / "prepared_ma.csv", out_cols)
    else:
        sinks["pre"] = _HashingCsvSink(out_dir / "prepared_ma_pre.csv", out_cols)
        sinks["now"] = _HashingCsvSink(out_dir / "prepared_ma_now.csv", out_cols)

    lineage_path = out_dir / "row_lineage.csv"
    lineage_f = lineage_path.open("w", encoding="utf-8", newline="")
    lineage_writer = csv.writer(lineage_f, lineterminator="\n")
    lineage_writer.writerow(
        [
            "output_file",
            "output_row_index",
            "source_record_index",
            "source_line_start",
            "source_line_end",
            "status",
            "repaired",
            "reason_code",
        ]
    )

    total_rows_read = 0
    written_rows = 0
    dropped_rows = 0
    repaired_rows = 0
    repaired_fields_counts: Counter[str] = Counter()
    model_names_observed: Counter[str] = Counter()
    model_match_count = 0
    model_checked_count = 0
    empty_field_counts: Counter[str] = Counter()
    empty_completion_actions = {"filled_zero": 0, "dropped": 0, "kept": 0}
    rejection_reason_counts: Counter[str] = Counter()
    rejection_samples: list[dict[str, Any]] = []
    hourly_buckets: Counter[str] = Counter()
    appid_counts: Counter[str] = Counter()
    uuid_counts: Counter[str] = Counter()
    min_time_ns: int | None = None
    max_time_ns: int | None = None
    prev_handle_ns: int | None = None
    handle_monotonic_violations = 0
    probe_limit = 1000
    probe_mismatches = 0
    probe_observed: Counter[str] = Counter()
    early_warnings: list[dict[str, Any]] = []
    probe_checked = False

    def record_rejection(
        idx: int, line_start: int, line_end: int, code: str, repaired: bool
    ) -> None:
        nonlocal dropped_rows
        dropped_rows += 1
        rejection_reason_counts[code] += 1
        if len(rejection_samples) < MAX_REJECTION_SAMPLES:
            rejection_samples.append(
                {
                    "source_record_index": idx,
                    "source_line_start": line_start,
                    "source_line_end": line_end,
                    "reason_code": code,
                }
            )
        lineage_writer.writerow(
            ["", "", idx, line_start, line_end, "dropped", int(repaired), code]
        )

    try:
        with input_path.open("rb") as raw_f:
            hash_reader = _HashingBinaryReader(raw_f)
            buffered = io.BufferedReader(hash_reader, buffer_size=1024 * 1024)
            text_stream = io.TextIOWrapper(buffered, encoding="utf-8-sig", newline="", errors="strict")
            reader = csv.reader(text_stream, strict=True)
            try:
                next(reader, None)  # skip header already validated
                while True:
                    line_start = reader.line_num + 1
                    cells = next(reader, None)
                    if cells is None:
                        break
                    total_rows_read += 1
                    line_end = reader.line_num
                    if len(cells) != len(header):  # type: ignore[arg-type]
                        record_rejection(total_rows_read, line_start, line_end, "COLUMN_COUNT", False)
                        continue

                    row_map: dict[str, str] = {}
                    for std_col, src_idx in col_indices.items():
                        val = cells[src_idx]
                        row_map[std_col] = val
                        if not val.strip():
                            empty_field_counts[std_col] += 1

                    appid_val = row_map.get("appid", "").strip()
                    if appid_val and (
                        appid_val in appid_counts or len(appid_counts) < MAX_CARDINALITY_TRACK
                    ):
                        appid_counts[appid_val] += 1
                    uuid_val = row_map.get("instance_uuid", "").strip()
                    if uuid_val and (
                        uuid_val in uuid_counts or len(uuid_counts) < MAX_CARDINALITY_TRACK
                    ):
                        uuid_counts[uuid_val] += 1

                    # Empty completion_tokens policy
                    if not row_map["completion_tokens"].strip():
                        if config.empty_completion_policy == "zero":
                            row_map["completion_tokens"] = "0"
                            empty_completion_actions["filled_zero"] += 1
                        elif config.empty_completion_policy == "drop":
                            empty_completion_actions["dropped"] += 1
                            record_rejection(
                                total_rows_read,
                                line_start,
                                line_end,
                                "EMPTY_COMPLETION_TOKENS",
                                False,
                            )
                            continue
                        else:
                            empty_completion_actions["kept"] += 1

                    # Timestamps (explicit timezone conversion to canonical UTC)
                    handle_parsed = parse_timestamp_to_utc(
                        row_map["model_handle_start_time"], default_tz
                    )
                    if handle_parsed is not None:
                        h_ns, h_iso = handle_parsed
                        row_map["model_handle_start_time"] = h_iso
                        if prev_handle_ns is not None and h_ns < prev_handle_ns:
                            handle_monotonic_violations += 1
                        prev_handle_ns = h_ns
                    else:
                        h_ns = None

                    req_ns: int | None = None
                    if "request_time" in row_map:
                        req_parsed = parse_timestamp_to_utc(row_map["request_time"], default_tz)
                        if req_parsed is not None:
                            req_ns, req_iso = req_parsed
                            row_map["request_time"] = req_iso

                    primary_ns = req_ns if req_ns is not None else h_ns
                    if primary_ns is not None:
                        if min_time_ns is None or primary_ns < min_time_ns:
                            min_time_ns = primary_ns
                        if max_time_ns is None or primary_ns > max_time_ns:
                            max_time_ns = primary_ns
                        hourly_buckets[_ns_to_hour_bucket(primary_ns)] += 1

                    # Accelerated leading-zero normalization + model inspection
                    raw_body = row_map["request_input"]
                    norm, parsed_obj = normalize_and_parse_leading_zero_json(raw_body)
                    if norm.repaired:
                        repaired_rows += 1
                        for patch in norm.patches:
                            repaired_fields_counts[patch.field_path] += 1
                        row_map["request_input"] = norm.effective_body

                    if isinstance(parsed_obj, dict) and "model" in parsed_obj:
                        obs = str(parsed_obj["model"])[:128]
                        model_names_observed[obs] += 1
                        if allowed_models is not None:
                            model_checked_count += 1
                            if parsed_obj["model"] in allowed_models:
                                model_match_count += 1
                            elif total_rows_read <= probe_limit:
                                probe_mismatches += 1
                                probe_observed[obs] += 1
                    elif allowed_models is not None and parsed_obj is not None:
                        model_checked_count += 1
                        model_match_count += 1

                    if settings is not None and not probe_checked and total_rows_read == probe_limit:
                        probe_checked = True
                        warn = check_model_mismatch_probe(
                            probe_limit,
                            probe_mismatches,
                            dict(probe_observed),
                            settings,
                            extra_aliases=extra_aliases_tuple,
                        )
                        if warn is not None:
                            early_warnings.append(warn)

                    # Route to sink(s)
                    sink_key = "main"
                    if config.mode == "ma_pair":
                        if split_bounds is None or req_ns is None:
                            record_rejection(
                                total_rows_read,
                                line_start,
                                line_end,
                                "UNPARSEABLE_REQUEST_TIME",
                                norm.repaired,
                            )
                            continue
                        t0, t1, t2 = split_bounds
                        if t0 <= req_ns < t1:
                            sink_key = "pre"
                        elif t1 <= req_ns < t2:
                            sink_key = "now"
                        else:
                            record_rejection(
                                total_rows_read,
                                line_start,
                                line_end,
                                "OUTSIDE_SPLIT_WINDOW",
                                norm.repaired,
                            )
                            continue

                    sink = sinks[sink_key]
                    out_idx = sink.write_record([row_map[c] for c in out_cols])
                    written_rows += 1
                    lineage_writer.writerow(
                        [
                            sink.path.name,
                            out_idx,
                            total_rows_read,
                            line_start,
                            line_end,
                            "written",
                            int(norm.repaired),
                            "",
                        ]
                    )
            except (csv.Error, UnicodeError) as exc:
                raise TokenScopeError("MALFORMED_CSV", f"CSV stream error: {exc}", 422) from exc
            finally:
                # Drain any remaining trailing bytes (e.g. final newline) for exact input SHA256.
                while buffered.read(1024 * 1024):
                    pass
    finally:
        for sink in sinks.values():
            sink.close()
        lineage_f.close()

    if settings is not None and not probe_checked and total_rows_read > 0:
        warn = check_model_mismatch_probe(
            total_rows_read,
            probe_mismatches,
            dict(probe_observed),
            settings,
            extra_aliases=extra_aliases_tuple,
        )
        if warn is not None:
            early_warnings.append(warn)

    peak_rss_bytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    observed_top = dict(model_names_observed.most_common(20))
    unmatched_observed_models = (
        [name for name in observed_top if name not in allowed_models]
        if allowed_models is not None
        else []
    )
    remediation_endpoint = (
        f"PUT /monitoring/models/{settings.model_id}/settings" if settings is not None else None
    )
    remediation_hint = (
        f"若确认同模型规格，请先 GET /monitoring/models/{settings.model_id}/settings "
        f"读取当前 revision 与已有 model_aliases，合并追加新别名后再 {remediation_endpoint}"
        "（避免全量覆盖误删旧别名）。"
        if settings is not None and unmatched_observed_models
        else None
    )
    outputs = [
        {
            "key": k,
            "path": s.path.name,
            "bytes": s.total_bytes,
            "rows": s.rows_written,
            "sha256": s.hexdigest,
        }
        for k, s in sinks.items()
    ]
    card: dict[str, Any] = {
        "schema_version": "data-reality-card-1",
        "mode": config.mode,
        "model_id": config.model_id,
        "extra_aliases": list(extra_aliases_tuple),
        "allowed_model_aliases": allowed_aliases_ordered,
        "timezone": config.timezone_name,
        "empty_completion_policy": config.empty_completion_policy,
        "column_map": col_map,
        "output_columns": list(out_cols),
        "input_path": str(input_path),
        "input_bytes": hash_reader.total_bytes,
        "input_sha256": hash_reader.hexdigest,
        "outputs": outputs,
        "row_lineage_file": lineage_path.name,
        "total_rows_read": total_rows_read,
        "written_rows": written_rows,
        "dropped_rows": dropped_rows,
        "model_names_observed": observed_top,
        "unmatched_observed_models": unmatched_observed_models,
        "remediation_endpoint": remediation_endpoint,
        "remediation_hint": remediation_hint,
        "model_alias_match_count": model_match_count if allowed_models is not None else None,
        "model_alias_checked_count": model_checked_count if allowed_models is not None else None,
        "model_alias_match_rate": (
            round(model_match_count / model_checked_count, 6)
            if allowed_models is not None and model_checked_count > 0
            else None
        ),
        "early_warnings": early_warnings,
        "empty_field_counts": dict(empty_field_counts),
        "empty_completion_actions": empty_completion_actions,
        "normalization": {
            "rule_version": NORMALIZER_RULE_VERSION,
            "repaired_rows": repaired_rows,
            "repair_rate": round(repaired_rows / total_rows_read, 6) if total_rows_read else 0.0,
            "repaired_fields_counts": dict(repaired_fields_counts),
        },
        "time_span_utc": {
            "min": _ns_to_utc_iso(min_time_ns) if min_time_ns is not None else None,
            "max": _ns_to_utc_iso(max_time_ns) if max_time_ns is not None else None,
        },
        "hourly_buckets_utc": dict(sorted(hourly_buckets.items())),
        "handle_time_monotonic_violations": handle_monotonic_violations,
        "window_overlap_check": window_overlap_check,
        "unique_appids_count": len(appid_counts),
        "top_appids": dict(appid_counts.most_common(10)),
        "unique_instance_uuids_count": len(uuid_counts),
        "top_instance_uuids": dict(uuid_counts.most_common(10)),
        "rejection_reason_counts": dict(rejection_reason_counts),
        "rejection_samples": rejection_samples,
        "elapsed_seconds": round(time.monotonic() - started, 4),
        "peak_rss_bytes": peak_rss_bytes,
    }
    (out_dir / "data_reality_card.json").write_text(
        json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "data_reality_card.md").write_text(
        _render_reality_card_md(card), encoding="utf-8"
    )
    return card
