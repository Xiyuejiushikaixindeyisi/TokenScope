"""Prefix facts persistence, exact CDFs, per-APPID profiles, and Radix-tree hotspots (B2)."""

import hashlib
import json
import sqlite3
import struct
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from tokenscope.domain import ModelSettings
from tokenscope.encoding.batch import ids_bytes
from tokenscope.kv_workbench.contracts import (
    AnalysisDataView,
    AppidProfilePage,
    AppidProfileRow,
    CdfDistribution,
    CdfPoint,
    HotspotDetail,
    HotspotPage,
    HotspotRow,
    HotspotTrendBin,
    QualitySummary,
    TrafficArchetype,
)
from tokenscope.kv_workbench.layouts import compute_working_set_bytes, get_layout_for_model
from tokenscope.kv_workbench.sources import EncodedKvRecord

MAX_EXCERPT_BYTES = 256 * 1024
MAX_CDF_DISPLAY_POINTS = 256
TREND_BIN_COUNT = 12


@dataclass(frozen=True)
class ReplayRequestFact:
    seq: int
    source_role: Literal["pre", "now", "single"]
    source_record_index: int
    appid: str
    handle_ns: int
    local_input_tokens: int
    block_ids: tuple[int, ...]


def prefix_chain_blocks(
    settings: ModelSettings,
    asset_identity: str,
    model_standard_name: str,
    instance_uuid: str,
    token_ids: list[int],
) -> list[bytes]:
    """Exact same SHA256 chain identity as monitoring/simulation.py + ma/replay.py."""
    size = settings.effective_block_size
    scope = json.dumps(
        ["ma-v1", model_standard_name, instance_uuid], ensure_ascii=False, separators=(",", ":")
    )
    parent = hashlib.sha256(
        json.dumps(
            [
                "chain-sha256-uint32le-v1",
                settings.model_id,
                asset_identity,
                scope,
                size,
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
    ).digest()
    keys: list[bytes] = []
    for start in range(0, len(token_ids) - size + 1, size):
        parent = hashlib.sha256(parent + ids_bytes(token_ids[start : start + size])).digest()
        keys.append(parent)
    return keys


def _nearest_rank_quantile(sorted_values: list[int], q: float) -> int | None:
    n = len(sorted_values)
    if n == 0:
        return None
    idx = max(0, min(n - 1, int((q * n + 0.999999999) - 1)))
    return sorted_values[idx]


def build_exact_cdf(
    values: list[int],
    kind: Literal["reuse_interval", "active_span"],
    *,
    one_shot_excluded: int = 0,
    max_points: int = MAX_CDF_DISPLAY_POINTS,
) -> CdfDistribution:
    total = len(values)
    if total == 0:
        return CdfDistribution(
            kind=kind,
            total_count="0",
            zero_count="0",
            one_shot_excluded_count=str(one_shot_excluded),
            p50_ns=None,
            p90_ns=None,
            p95_ns=None,
            display_downsampled=False,
            points=[],
        )
    ordered = sorted(values)
    counts = Counter(ordered)
    unique_x = sorted(counts.keys())
    zero_count = counts.get(0, 0)

    all_points: list[CdfPoint] = []
    cum = 0
    for x in unique_x:
        cum += counts[x]
        all_points.append(
            CdfPoint(
                x_ns=str(x),
                cumulative_count=str(cum),
                total_count=str(total),
                cumulative_ratio=cum / total,
            )
        )

    downsampled = len(all_points) > max_points
    if downsampled:
        # Always retain first point (including 0 if present) and final point (100%)
        selected_indices = {0, len(all_points) - 1}
        step = (len(all_points) - 1) / (max_points - 1)
        for i in range(1, max_points - 1):
            selected_indices.add(round(i * step))
        display_points = [all_points[i] for i in sorted(selected_indices)]
    else:
        display_points = all_points

    p50 = _nearest_rank_quantile(ordered, 0.50)
    p90 = _nearest_rank_quantile(ordered, 0.90)
    p95 = _nearest_rank_quantile(ordered, 0.95)
    return CdfDistribution(
        kind=kind,
        total_count=str(total),
        zero_count=str(zero_count),
        one_shot_excluded_count=str(one_shot_excluded),
        p50_ns=str(p50) if p50 is not None else None,
        p90_ns=str(p90) if p90 is not None else None,
        p95_ns=str(p95) if p95 is not None else None,
        display_downsampled=downsampled,
        points=display_points,
    )


def _classify_archetype(
    *,
    one_shot_ratio: float | None,
    ideal_hit_rate: float | None,
    reuse_p50_ns: int | None,
    span_p90_ns: int | None,
    mean_input: float,
    window_ns: int,
) -> TrafficArchetype:
    if (
        one_shot_ratio is not None
        and one_shot_ratio >= 0.60
        and (ideal_hit_rate is None or ideal_hit_rate < 0.25)
    ):
        return "high_one_shot_cold"
    if (
        span_p90_ns is not None
        and window_ns > 0
        and span_p90_ns >= int(window_ns * 0.75)
        and (reuse_p50_ns is not None and reuse_p50_ns <= 120_000_000_000)
    ):
        return "long_span_template"
    if reuse_p50_ns is not None and reuse_p50_ns <= 180_000_000_000:
        return "high_freq_short_interval"
    if mean_input >= 8000:
        return "long_context_workflow"
    if reuse_p50_ns is not None:
        return "medium_long_multi_turn"
    return "unclassified"


def _truncate_utf8(text: str, max_bytes: int = MAX_EXCERPT_BYTES) -> tuple[str, bool]:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text, False
    return encoded[:max_bytes].decode("utf-8", errors="ignore"), True


def _extract_label(raw_json: str, prefix_tokens: int) -> str:
    try:
        obj = json.loads(raw_json)
        msgs = obj.get("messages")
        if isinstance(msgs, list) and msgs:
            first = msgs[0]
            content = first.get("content") if isinstance(first, dict) else None
            if isinstance(content, str) and content.strip():
                snippet = " ".join(content.strip().splitlines())[:48]
                return f"{snippet}…" if len(content.strip()) > 48 else snippet
    except (ValueError, TypeError):
        pass
    return f"共享前缀链（{prefix_tokens} Token）"


def build_and_persist_scope_facts(
    *,
    scope_dir: Path,
    service_instance_id: str,
    analysis_id: str,
    instance_uuid: str,
    model_standard_name: str,
    settings: ModelSettings,
    asset_identity: str,
    window_coverage: Literal["full_2h", "partial_1h", "custom"],
    window_start_utc: str,
    window_end_utc: str,
    window_start_ns: int,
    window_end_ns: int,
    window_seconds: int,
    records: list[EncodedKvRecord],
    quality: QualitySummary,
) -> tuple[str, AnalysisDataView, AppidProfilePage, list[HotspotDetail]]:
    """Build prefix facts, CDFs, APPID profiles, Radix hotspots, and seal to scope_dir."""
    scope_dir.mkdir(parents=True, exist_ok=True)
    block_size = settings.effective_block_size
    mtp = settings.mtp
    prefix_enabled = settings.prefix_cache_enabled

    digest_to_id: dict[bytes, int] = {}
    block_parent: dict[int, int | None] = {}
    block_depth: dict[int, int] = {}
    block_digest_hex: dict[int, str] = {}
    block_first_ns: dict[int, int] = {}
    block_last_ns: dict[int, int] = {}
    block_access_count: dict[int, int] = {}
    block_credited_tokens: dict[int, int] = {}
    block_example_seq: dict[int, int] = {}
    block_reuse_intervals: dict[int, list[int]] = defaultdict(list)
    block_appid_counts: dict[int, Counter[str]] = defaultdict(Counter)
    block_access_times: dict[int, list[int]] = defaultdict(list)

    all_reuse_intervals: list[int] = []
    appid_req_count: Counter[str] = Counter()
    appid_input_tokens: Counter[str] = Counter()
    appid_ideal_hit_tokens: Counter[str] = Counter()
    appid_block_seen: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))

    total_local_input = 0
    total_output_tokens = 0
    total_ideal_hit = 0
    real_hit_tokens = 0
    real_input_tokens = 0
    paired_real_hit = 0
    paired_real_input = 0
    paired_ideal_hit = 0
    paired_local_input = 0

    req_rows_db: list[tuple[Any, ...]] = []
    block_bin_path = scope_dir / "request_blocks.bin"
    req_raw_map: dict[int, tuple[str, str, str, int]] = {}
    seq_hasher = hashlib.sha256()

    with block_bin_path.open("wb") as bstream:
        for seq, rec in enumerate(records, 1):
            digests = prefix_chain_blocks(
                settings, asset_identity, model_standard_name, instance_uuid, rec.token_ids
            )
            limit = max(rec.local_input_tokens - 1, 0) // block_size
            matched = 0
            if prefix_enabled:
                for d in digests[:limit]:
                    if d in digest_to_id:
                        matched += 1
                    else:
                        break
            credited_blocks = max(matched - int(mtp), 0) if prefix_enabled else 0
            ideal_hit = credited_blocks * block_size

            block_ids: list[int] = []
            prev_bid: int | None = None
            for depth, d in enumerate(digests, 1):
                bid = digest_to_id.get(d)
                if bid is None:
                    bid = len(digest_to_id) + 1
                    digest_to_id[d] = bid
                    block_parent[bid] = prev_bid
                    block_depth[bid] = depth
                    block_digest_hex[bid] = d.hex()
                    block_first_ns[bid] = rec.handle_ns
                    block_last_ns[bid] = rec.handle_ns
                    block_access_count[bid] = 1
                    block_credited_tokens[bid] = 0
                    block_example_seq[bid] = seq
                else:
                    interval = max(0, rec.handle_ns - block_last_ns[bid])
                    all_reuse_intervals.append(interval)
                    block_reuse_intervals[bid].append(interval)
                    block_last_ns[bid] = rec.handle_ns
                    block_access_count[bid] += 1
                block_appid_counts[bid][rec.appid] += 1
                block_access_times[bid].append(rec.handle_ns)
                appid_block_seen[rec.appid][bid].append(rec.handle_ns)
                block_ids.append(bid)
                prev_bid = bid

            for bid in block_ids[:credited_blocks]:
                block_credited_tokens[bid] += block_size

            total_local_input += rec.local_input_tokens
            if rec.completion_tokens is not None:
                total_output_tokens += rec.completion_tokens
            total_ideal_hit += ideal_hit
            appid_req_count[rec.appid] += 1
            appid_input_tokens[rec.appid] += rec.local_input_tokens
            appid_ideal_hit_tokens[rec.appid] += ideal_hit

            if rec.prompt_tokens is not None and rec.cached_tokens is not None:
                real_input_tokens += rec.prompt_tokens
                real_hit_tokens += rec.cached_tokens
                paired_real_input += rec.prompt_tokens
                paired_real_hit += rec.cached_tokens
                paired_local_input += rec.local_input_tokens
                paired_ideal_hit += ideal_hit

            packed = struct.pack(f"<{len(block_ids)}I", *block_ids) if block_ids else b""
            offset = bstream.tell()
            bstream.write(packed)
            seq_hasher.update(
                f"{rec.source_role}:{rec.source_record_index}:{rec.handle_ns}:{rec.local_input_tokens}:".encode()
            )
            seq_hasher.update(packed)
            req_rows_db.append(
                (
                    seq,
                    rec.source_role,
                    rec.source_record_index,
                    rec.appid,
                    rec.hash_id,
                    rec.request_ns,
                    rec.handle_ns,
                    rec.local_input_tokens,
                    rec.prompt_tokens,
                    rec.cached_tokens,
                    rec.completion_tokens,
                    ideal_hit,
                    offset,
                    len(block_ids),
                )
            )
            req_raw_map[seq] = (
                rec.raw_request_input,
                rec.source_role,
                rec.hash_id,
                rec.source_record_index,
            )

    facts_digest = hashlib.sha256(
        json.dumps(
            {
                "schema": "kv-facts-1",
                "model_id": settings.model_id,
                "asset_identity": asset_identity,
                "effective_block_size": block_size,
                "mtp": mtp,
                "prefix_cache_enabled": prefix_enabled,
                "instance_uuid": instance_uuid,
                "window_start_ns": window_start_ns,
                "window_end_ns": window_end_ns,
                "sequence_sha256": seq_hasher.hexdigest(),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()

    # Exact conservation assertion
    assert sum(block_credited_tokens.values()) == total_ideal_hit

    # Active spans across all U unique blocks
    unique_count = len(digest_to_id)
    spans = [block_last_ns[b] - block_first_ns[b] for b in range(1, unique_count + 1)]
    one_shot_blocks = sum(1 for b in range(1, unique_count + 1) if block_access_count[b] == 1)

    reuse_cdf = build_exact_cdf(
        all_reuse_intervals, "reuse_interval", one_shot_excluded=one_shot_blocks
    )
    life_cdf = build_exact_cdf(spans, "active_span", one_shot_excluded=0)

    # Radix-tree path compression over reused blocks (access_count >= 2)
    reused_children: dict[int | None, list[int]] = defaultdict(list)
    for b in range(1, unique_count + 1):
        if block_access_count[b] >= 2:
            reused_children[block_parent[b]].append(b)

    window_span_ns = max(1, window_end_ns - window_start_ns)
    hotspot_details: list[HotspotDetail] = []
    appid_hotspot_count: Counter[str] = Counter()
    appid_hotspot_blocks: dict[str, set[int]] = defaultdict(set)
    visited_reused: set[int] = set()

    for b in range(1, unique_count + 1):
        if block_access_count[b] < 2 or b in visited_reused:
            continue
        p = block_parent[b]
        is_chain_start = (
            p is None
            or block_access_count.get(p, 0) != block_access_count[b]
            or len(reused_children[p]) > 1
        )
        if not is_chain_start:
            continue

        segment = [b]
        visited_reused.add(b)
        curr = b
        while (
            len(reused_children[curr]) == 1
            and block_access_count[reused_children[curr][0]] == block_access_count[curr]
        ):
            nxt = reused_children[curr][0]
            segment.append(nxt)
            visited_reused.add(nxt)
            curr = nxt

        end_node = segment[-1]
        credited = sum(block_credited_tokens[node] for node in segment)
        counts = block_appid_counts[end_node]
        primary_appid = min(counts.keys(), key=lambda a: (-counts[a], a))
        appid_hotspot_count[primary_appid] += 1
        for node in segment:
            appid_hotspot_blocks[primary_appid].add(node)

        ex_seq = block_example_seq[end_node]
        ex_raw, ex_role, ex_hash, ex_rec_idx = req_raw_map[ex_seq]
        raw_excerpt, raw_trunc = _truncate_utf8(ex_raw)
        end_intervals = sorted(block_reuse_intervals[end_node])
        p90_end = _nearest_rank_quantile(end_intervals, 0.90)

        # 12-bin handle-time trend across full window
        bin_access = [0] * TREND_BIN_COUNT
        bin_reuse = [0] * TREND_BIN_COUNT
        for idx_t, t_ns in enumerate(block_access_times[end_node]):
            rel = t_ns - window_start_ns
            bidx = max(0, min(TREND_BIN_COUNT - 1, (rel * TREND_BIN_COUNT) // window_span_ns))
            bin_access[bidx] += 1
            if idx_t > 0:
                bin_reuse[bidx] += 1
        trend_bins = [
            HotspotTrendBin(
                bin_index=i,
                start_ns=str(window_start_ns + (window_span_ns * i) // TREND_BIN_COUNT),
                end_ns=str(window_start_ns + (window_span_ns * (i + 1)) // TREND_BIN_COUNT),
                access_count=str(bin_access[i]),
                reuse_count=str(bin_reuse[i]),
            )
            for i in range(TREND_BIN_COUNT)
        ]

        role_lit: Literal["pre", "now", "single"] = (
            "pre" if ex_role == "pre" else "now" if ex_role == "now" else "single"
        )
        hotspot_id = f"hs-{block_digest_hex[end_node][:16]}"
        row = HotspotRow(
            hotspot_id=hotspot_id,
            prefix_digest=block_digest_hex[end_node],
            primary_appid=primary_appid,
            appid_counts={k: str(v) for k, v in sorted(counts.items())},
            full_prefix_blocks=str(block_depth[end_node]),
            full_prefix_tokens=str(block_depth[end_node] * block_size),
            incremental_blocks=str(len(segment)),
            request_access_count=str(block_access_count[end_node]),
            reuse_count=str(block_access_count[end_node] - 1),
            ideal_credited_tokens=str(credited),
            reuse_interval_p90_ns=str(p90_end) if p90_end is not None else None,
            label=_extract_label(ex_raw, block_depth[end_node] * block_size),
            example_source_role=role_lit,
            example_source_record_index=str(ex_rec_idx),
            example_hash_id=ex_hash,
        )
        hotspot_details.append(
            HotspotDetail(
                service_instance_id=service_instance_id,
                analysis_id=analysis_id,
                instance_uuid=instance_uuid,
                hotspot=row,
                raw_request_excerpt=raw_excerpt,
                raw_request_truncated=raw_trunc,
                trend_bins=trend_bins,
            )
        )

    assert sum(int(d.hotspot.ideal_credited_tokens) for d in hotspot_details) == total_ideal_hit

    # Per-APPID traffic profiles
    total_reqs = len(records)
    appid_rows: list[AppidProfileRow] = []
    for appid in sorted(appid_req_count, key=lambda a: (-appid_input_tokens[a], a)):
        rc = appid_req_count[appid]
        inp = appid_input_tokens[appid]
        hit = appid_ideal_hit_tokens[appid]
        seen_map = appid_block_seen[appid]
        u_app = len(seen_map)
        one_app = sum(1 for ts in seen_map.values() if len(ts) == 1)
        one_ratio = (one_app / u_app) if u_app > 0 else None

        app_intervals: list[int] = []
        app_spans: list[int] = []
        for ts in seen_map.values():
            app_spans.append(ts[-1] - ts[0])
            for i in range(1, len(ts)):
                app_intervals.append(max(0, ts[i] - ts[i - 1]))
        app_intervals.sort()
        app_spans.sort()
        rp50 = _nearest_rank_quantile(app_intervals, 0.50)
        rp90 = _nearest_rank_quantile(app_intervals, 0.90)
        sp50 = _nearest_rank_quantile(app_spans, 0.50)
        sp90 = _nearest_rank_quantile(app_spans, 0.90)

        ideal_rate = (hit / inp) if inp > 0 else None
        archetype = _classify_archetype(
            one_shot_ratio=one_ratio,
            ideal_hit_rate=ideal_rate,
            reuse_p50_ns=rp50,
            span_p90_ns=sp90,
            mean_input=(inp / rc) if rc > 0 else 0.0,
            window_ns=window_span_ns,
        )
        appid_rows.append(
            AppidProfileRow(
                appid=appid,
                request_count=str(rc),
                request_share=(rc / total_reqs) if total_reqs > 0 else None,
                input_tokens=str(inp),
                ideal_hit_tokens=str(hit),
                ideal_hit_rate=(hit / inp) if inp > 0 else None,
                unique_block_count=str(u_app),
                one_shot_block_count=str(one_app),
                one_shot_block_ratio=one_ratio,
                hotspot_chain_count=str(appid_hotspot_count[appid]),
                hotspot_working_set_blocks=str(len(appid_hotspot_blocks[appid])),
                reuse_interval_p50_ns=str(rp50) if rp50 is not None else None,
                reuse_interval_p90_ns=str(rp90) if rp90 is not None else None,
                active_span_p50_ns=str(sp50) if sp50 is not None else None,
                active_span_p90_ns=str(sp90) if sp90 is not None else None,
                traffic_archetype=archetype,
            )
        )

    layout = get_layout_for_model(settings.model_id)
    reused_count = max(0, unique_count - one_shot_blocks)
    ws_hot_bytes: str | None = None
    ws_full_bytes: str | None = None
    ws_hot_gb: str | None = None
    ws_full_gb: str | None = None
    if layout.status != "unavailable":
        hb, hgb = compute_working_set_bytes(layout, "fp16", reused_count, block_size)
        fb, fgb = compute_working_set_bytes(layout, "fp16", unique_count, block_size)
        ws_hot_bytes, ws_hot_gb = str(hb), hgb
        ws_full_bytes, ws_full_gb = str(fb), fgb

    data_view = AnalysisDataView(
        service_instance_id=service_instance_id,
        analysis_id=analysis_id,
        facts_digest=facts_digest,
        instance_uuid=instance_uuid,
        model_id=settings.model_id,
        model_standard_name=model_standard_name,
        window_coverage=window_coverage,
        window_start_utc=window_start_utc,
        window_end_utc=window_end_utc,
        window_seconds=str(window_seconds),
        effective_block_size=str(block_size),
        mtp=mtp,
        layout_id=layout.layout_id,
        layout_status=layout.status,
        request_count_e=str(total_reqs),
        total_local_input_tokens=str(total_local_input),
        total_output_tokens=str(total_output_tokens),
        mean_local_input_tokens=(total_local_input / total_reqs) if total_reqs > 0 else None,
        ideal_hit_tokens=str(total_ideal_hit),
        ideal_hit_rate=(total_ideal_hit / total_local_input) if total_local_input > 0 else None,
        real_hit_tokens=str(real_hit_tokens),
        real_input_tokens=str(real_input_tokens),
        real_hit_rate=(real_hit_tokens / real_input_tokens) if real_input_tokens > 0 else None,
        paired_real_hit_rate=(
            (paired_real_hit / paired_real_input) if paired_real_input > 0 else None
        ),
        paired_ideal_hit_rate=(
            (paired_ideal_hit / paired_local_input) if paired_local_input > 0 else None
        ),
        unique_block_count=str(unique_count),
        one_shot_block_count=str(one_shot_blocks),
        one_shot_block_ratio=(one_shot_blocks / unique_count) if unique_count > 0 else None,
        reused_block_count=str(reused_count),
        working_set_bytes_hot=ws_hot_bytes,
        working_set_bytes_full=ws_full_bytes,
        working_set_gb_hot=ws_hot_gb,
        working_set_gb_full=ws_full_gb,
        reuse_interval_cdf=reuse_cdf,
        active_span_cdf=life_cdf,
        quality=quality,
    )
    appid_page = AppidProfilePage(
        service_instance_id=service_instance_id,
        analysis_id=analysis_id,
        instance_uuid=instance_uuid,
        total_requests=str(total_reqs),
        total_input_tokens=str(total_local_input),
        rows=appid_rows,
    )

    # Persist SQLite facts & projections
    facts_db = scope_dir / "facts.sqlite3"
    with sqlite3.connect(facts_db) as db:
        db.executescript("""
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE requests (
            seq INTEGER PRIMARY KEY,
            source_role TEXT NOT NULL,
            source_record_index INTEGER NOT NULL,
            appid TEXT NOT NULL,
            hash_id TEXT NOT NULL,
            request_ns INTEGER NOT NULL,
            handle_ns INTEGER NOT NULL,
            local_input_tokens INTEGER NOT NULL,
            prompt_tokens INTEGER,
            cached_tokens INTEGER,
            completion_tokens INTEGER,
            ideal_hit_tokens INTEGER NOT NULL,
            block_offset_bytes INTEGER NOT NULL,
            block_count INTEGER NOT NULL
        );
        CREATE TABLE blocks (
            block_id INTEGER PRIMARY KEY,
            parent_id INTEGER,
            depth INTEGER NOT NULL,
            digest_hex TEXT NOT NULL UNIQUE,
            first_handle_ns INTEGER NOT NULL,
            last_handle_ns INTEGER NOT NULL,
            access_count INTEGER NOT NULL,
            ideal_credited_tokens INTEGER NOT NULL,
            example_seq INTEGER NOT NULL
        );
        CREATE TABLE hotspots (
            hotspot_id TEXT PRIMARY KEY,
            primary_appid TEXT NOT NULL,
            reuse_count INTEGER NOT NULL,
            full_prefix_tokens INTEGER NOT NULL,
            ideal_credited_tokens INTEGER NOT NULL,
            prefix_digest TEXT NOT NULL,
            detail_json TEXT NOT NULL
        );
        CREATE INDEX idx_hotspots_appid ON hotspots(primary_appid);
        """)
        db.executemany(
            "INSERT INTO meta VALUES (?,?)",
            [
                ("facts_digest", facts_digest),
                ("effective_block_size", str(block_size)),
                ("mtp", "1" if mtp else "0"),
                ("prefix_cache_enabled", "1" if prefix_enabled else "0"),
                ("window_start_ns", str(window_start_ns)),
                ("window_end_ns", str(window_end_ns)),
                ("data_view_json", data_view.model_dump_json()),
                ("appid_profiles_json", appid_page.model_dump_json()),
                ("total_credited_tokens", str(total_ideal_hit)),
            ],
        )
        db.executemany(
            "INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            req_rows_db,
        )
        db.executemany(
            "INSERT INTO blocks VALUES (?,?,?,?,?,?,?,?,?)",
            [
                (
                    b,
                    block_parent[b],
                    block_depth[b],
                    block_digest_hex[b],
                    block_first_ns[b],
                    block_last_ns[b],
                    block_access_count[b],
                    block_credited_tokens[b],
                    block_example_seq[b],
                )
                for b in range(1, unique_count + 1)
            ],
        )
        db.executemany(
            "INSERT INTO hotspots VALUES (?,?,?,?,?,?,?)",
            [
                (
                    d.hotspot.hotspot_id,
                    d.hotspot.primary_appid,
                    int(d.hotspot.reuse_count),
                    int(d.hotspot.full_prefix_tokens),
                    int(d.hotspot.ideal_credited_tokens),
                    d.hotspot.prefix_digest,
                    d.model_dump_json(),
                )
                for d in hotspot_details
            ],
        )

    return facts_digest, data_view, appid_page, hotspot_details


def load_replay_facts(
    scope_dir: Path,
) -> tuple[dict[str, str], dict[int, int | None], list[ReplayRequestFact]]:
    """Read immutable replay facts (parent map + ordered request block-id sequences)."""
    facts_db = scope_dir / "facts.sqlite3"
    block_bin = scope_dir / "request_blocks.bin"
    with sqlite3.connect(facts_db.as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        meta = {r["key"]: r["value"] for r in db.execute("SELECT key, value FROM meta")}
        parent_map: dict[int, int | None] = {
            int(r["block_id"]): (int(r["parent_id"]) if r["parent_id"] is not None else None)
            for r in db.execute("SELECT block_id, parent_id FROM blocks")
        }
        reqs: list[ReplayRequestFact] = []
        with block_bin.open("rb") as bstream:
            for r in db.execute(
                """SELECT seq, source_role, source_record_index, appid, handle_ns,
                          local_input_tokens, block_offset_bytes, block_count
                   FROM requests ORDER BY seq ASC"""
            ):
                cnt = int(r["block_count"])
                if cnt > 0:
                    bstream.seek(int(r["block_offset_bytes"]))
                    raw = bstream.read(cnt * 4)
                    bids = struct.unpack(f"<{cnt}I", raw)
                else:
                    bids = ()
                role_lit: Literal["pre", "now", "single"] = (
                    "pre"
                    if r["source_role"] == "pre"
                    else "now"
                    if r["source_role"] == "now"
                    else "single"
                )
                reqs.append(
                    ReplayRequestFact(
                        seq=int(r["seq"]),
                        source_role=role_lit,
                        source_record_index=int(r["source_record_index"]),
                        appid=str(r["appid"]),
                        handle_ns=int(r["handle_ns"]),
                        local_input_tokens=int(r["local_input_tokens"]),
                        block_ids=bids,
                    )
                )
    return meta, parent_map, reqs


def query_hotspots_page(
    scope_dir: Path,
    *,
    service_instance_id: str,
    analysis_id: str,
    instance_uuid: str,
    appid: str | None = None,
    sort: Literal["reuse", "tokens", "credited_tokens"] = "reuse",
    offset: int = 0,
    limit: int = 100,
) -> HotspotPage:
    facts_db = scope_dir / "facts.sqlite3"
    order_col = {
        "reuse": "reuse_count DESC, prefix_digest ASC",
        "tokens": "full_prefix_tokens DESC, prefix_digest ASC",
        "credited_tokens": "ideal_credited_tokens DESC, prefix_digest ASC",
    }[sort]
    with sqlite3.connect(facts_db.as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        total_credited = db.execute(
            "SELECT value FROM meta WHERE key='total_credited_tokens'"
        ).fetchone()["value"]
        where = "WHERE (? IS NULL OR primary_appid=?)"
        total = int(
            db.execute(f"SELECT count(*) FROM hotspots {where}", (appid, appid)).fetchone()[0]
        )
        rows = [
            HotspotDetail.model_validate_json(r["detail_json"]).hotspot
            for r in db.execute(
                f"SELECT detail_json FROM hotspots {where} ORDER BY {order_col} LIMIT ? OFFSET ?",
                (appid, appid, limit, offset),
            )
        ]
    return HotspotPage(
        service_instance_id=service_instance_id,
        analysis_id=analysis_id,
        instance_uuid=instance_uuid,
        appid_filter=appid,
        sort=sort,
        total=str(total),
        next_offset=str(offset + limit) if offset + limit < total else None,
        total_credited_tokens_all_chains=total_credited,
        rows=rows,
    )


def read_hotspot_detail(scope_dir: Path, hotspot_id: str) -> HotspotDetail | None:
    facts_db = scope_dir / "facts.sqlite3"
    with sqlite3.connect(facts_db.as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute(
            "SELECT detail_json FROM hotspots WHERE hotspot_id=?", (hotspot_id,)
        ).fetchone()
    return HotspotDetail.model_validate_json(row[0]) if row else None
