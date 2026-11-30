"""Two-level (L1 effective body + L2 rendered prompt) selective shared encoding cache (B2a)."""

import hashlib
import importlib.metadata
import inspect
import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from tokenscope.encoding.batch import (
    EncodedRequest,
    EncodingBatchService,
    EncodingFailure,
    ids_digest,
    utf8_ranges,
)
from tokenscope.encoding.models import ModelEncoder, RenderedInput
from tokenscope.encoding.shards import TokenShardWriter, TokenSlice, read_slice
from tokenscope.errors import TokenScopeError
from tokenscope.ingestion.csv_reader import InvalidRow
from tokenscope.ingestion.normalizer import NORMALIZER_RULE_VERSION


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _pkg_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _recipe_digest(encoder: ModelEncoder) -> str | None:
    if encoder.recipe is None:
        return None
    try:
        src_file = inspect.getsourcefile(encoder.recipe)
        if src_file:
            return hashlib.sha256(Path(src_file).read_bytes()).hexdigest()
    except OSError:
        pass
    ver = _pkg_version("deepseek_recipe") or getattr(encoder.recipe, "__version__", "unknown")
    return hashlib.sha256(f"deepseek_recipe:{ver}".encode()).hexdigest()


def encoder_partition_key(encoder: ModelEncoder) -> tuple[str, dict[str, Any], str | None]:
    runtime_versions = {
        "tokenizers": _pkg_version("tokenizers") or "unknown",
        "transformers": _pkg_version("transformers") if encoder.hf is not None else None,
        "normalizer_rule_version": NORMALIZER_RULE_VERSION,
    }
    recipe_sha = _recipe_digest(encoder)
    part = hashlib.sha256(
        _canonical(
            {
                "schema": 1,
                "encoder_identity": encoder.identity,
                "recipe_digest": recipe_sha,
                "runtime_versions": runtime_versions,
            }
        ).encode()
    ).hexdigest()
    return part, runtime_versions, recipe_sha


def l1_cache_key(effective_raw_sha256: str, partition: str) -> str:
    return hashlib.sha256(
        _canonical(
            {
                "schema": 1,
                "level": "L1",
                "effective_raw_sha256": effective_raw_sha256,
                "encoder_partition": partition,
            }
        ).encode()
    ).hexdigest()


def l2_cache_key(rendered_sha256: str, special_ranges_sha256: str, partition: str) -> str:
    return hashlib.sha256(
        _canonical(
            {
                "schema": 1,
                "level": "L2",
                "rendered_sha256": rendered_sha256,
                "special_ranges_sha256": special_ranges_sha256,
                "encoder_partition": partition,
            }
        ).encode()
    ).hexdigest()


def _special_ranges_digest(item: RenderedInput) -> str:
    return hashlib.sha256(_canonical(list(item.special_ranges)).encode()).hexdigest()


def new_cache_stats(mode: str = "auto") -> dict[str, Any]:
    return {
        "mode": mode,
        "empty_partition_short_circuit": False,
        "candidates": 0,
        "l1_hits": 0,
        "l1_hits_backfilled_json_tokens": 0,
        "l2_hits": 0,
        "intra_run_dedup_hits": 0,
        "misses": 0,
        "corrupt_fallbacks": 0,
        "json_tokens_skipped_for_ma": 0,
        "probe_elapsed_ms": 0,
    }


def finalize_cache_stats(stats: dict[str, Any]) -> dict[str, Any]:
    return {
        "mode": str(stats["mode"]),
        "empty_partition_short_circuit": bool(stats["empty_partition_short_circuit"]),
        "candidates": str(stats["candidates"]),
        "l1_hits": str(stats["l1_hits"]),
        "l1_hits_backfilled_json_tokens": str(stats["l1_hits_backfilled_json_tokens"]),
        "l2_hits": str(stats["l2_hits"]),
        "intra_run_dedup_hits": str(stats["intra_run_dedup_hits"]),
        "misses": str(stats["misses"]),
        "corrupt_fallbacks": str(stats["corrupt_fallbacks"]),
        "json_tokens_skipped_for_ma": str(stats["json_tokens_skipped_for_ma"]),
        "probe_elapsed_ms": str(int(round(stats["probe_elapsed_ms"]))),
    }


class EncodingCacheStore:
    """Persistent L1 (effective body) + L2 (rendered prompt) exact token cache."""

    def __init__(self, state_root: Path, *, mode: str = "auto") -> None:
        if mode not in ("auto", "read_only", "write_only", "disabled"):
            raise ValueError("Invalid encoding cache mode")
        self.mode = mode
        self.root = state_root.resolve() / "encoding-cache" / "v1"
        self.tokens_dir = self.root / "tokens"
        self.db_path = self.root / "cache.sqlite3"
        self._partition_nonempty: dict[str, bool] = {}
        if mode != "disabled":
            self.root.mkdir(parents=True, exist_ok=True)
            self.tokens_dir.mkdir(parents=True, exist_ok=True)
            with self._connect() as db:
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS l1_entries (
                        cache_key TEXT PRIMARY KEY,
                        encoder_partition TEXT NOT NULL,
                        effective_raw_sha256 TEXT NOT NULL,
                        rendered_sha256 TEXT NOT NULL,
                        special_ranges_sha256 TEXT NOT NULL,
                        rendered_characters INTEGER NOT NULL,
                        rendered_utf8_bytes INTEGER NOT NULL,
                        special_ranges_json TEXT NOT NULL,
                        special_ranges_count INTEGER NOT NULL,
                        source_fields_count INTEGER,
                        special_ranges_semantics TEXT NOT NULL,
                        effective_options_json TEXT NOT NULL,
                        json_tokens INTEGER,
                        prompt_tokens INTEGER NOT NULL,
                        prompt_digest TEXT NOT NULL,
                        token_slice_json TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_l1_part ON l1_entries(encoder_partition);
                    CREATE TABLE IF NOT EXISTS l2_entries (
                        cache_key TEXT PRIMARY KEY,
                        encoder_partition TEXT NOT NULL,
                        rendered_sha256 TEXT NOT NULL,
                        special_ranges_sha256 TEXT NOT NULL,
                        prompt_tokens INTEGER NOT NULL,
                        prompt_digest TEXT NOT NULL,
                        token_slice_json TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_l2_part ON l2_entries(encoder_partition);
                """)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.db_path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def _next_shard_writer(self) -> TokenShardWriter:
        existing = sorted(self.tokens_dir.glob("tokens-*.bin"))
        writer = TokenShardWriter(self.tokens_dir)
        if existing:
            last_num = int(existing[-1].stem.split("-")[1])
            writer.number = last_num
        return writer

    def _partition_has_entries(self, partition: str) -> bool:
        if partition in self._partition_nonempty:
            return self._partition_nonempty[partition]
        with self._connect() as db:
            has_l1 = (
                db.execute(
                    "SELECT 1 FROM l1_entries WHERE encoder_partition=? LIMIT 1", (partition,)
                ).fetchone()
                is not None
            )
            has_l2 = has_l1 or (
                db.execute(
                    "SELECT 1 FROM l2_entries WHERE encoder_partition=? LIMIT 1", (partition,)
                ).fetchone()
                is not None
            )
        self._partition_nonempty[partition] = has_l2
        return has_l2

    def _read_verified_ids(self, slice_json: str, expected_digest: str) -> list[int] | None:
        try:
            ref = TokenSlice.model_validate_json(slice_json)
            ids = read_slice(self.tokens_dir, ref)
            if ids_digest(ids) != expected_digest:
                return None
            return ids
        except (OSError, ValueError, TokenScopeError):
            return None

    def encode_batch_with_cache(
        self,
        batch_service: EncodingBatchService,
        raw_requests: list[str],
        *,
        effective_sha256s: list[str | None] | None = None,
        compute_json_tokens: bool = True,
        compact_evidence: bool = True,
        stats: dict[str, Any] | None = None,
    ) -> list[EncodedRequest | EncodingFailure]:
        """Per-record selective check-then-split: L1 body -> intra-batch dedup -> render -> L2 -> BPE."""
        if not raw_requests:
            return []
        st = stats if stats is not None else new_cache_stats(self.mode)
        st["candidates"] += len(raw_requests)

        if self.mode == "disabled":
            st["misses"] += len(raw_requests)
            if not compute_json_tokens:
                st["json_tokens_skipped_for_ma"] += len(raw_requests)
            return batch_service.encode_batch(
                raw_requests,
                compute_json_tokens=compute_json_tokens,
                compact_evidence=compact_evidence,
            )

        encoder = batch_service.encoder
        partition, _, _ = encoder_partition_key(encoder)
        can_read = self.mode in ("auto", "read_only")
        can_write = self.mode in ("auto", "write_only")

        raw_digests = [
            (effective_sha256s[i] if effective_sha256s and effective_sha256s[i] else None)
            or hashlib.sha256(raw.encode("utf-8")).hexdigest()
            for i, raw in enumerate(raw_requests)
        ]
        l1_keys = [l1_cache_key(d, partition) for d in raw_digests]

        output: list[EncodedRequest | EncodingFailure | None] = [None] * len(raw_requests)
        l1_miss_indices: list[int] = []

        # Step 1: L1 batch probe (empty-partition short-circuit avoids disk query on cold cache)
        if can_read and self._partition_has_entries(partition):
            t0 = time.monotonic()
            unique_l1 = list(dict.fromkeys(l1_keys))
            placeholders = ",".join("?" for _ in unique_l1)
            with self._connect() as db:
                found_l1 = {
                    row["cache_key"]: dict(row)
                    for row in db.execute(
                        f"SELECT * FROM l1_entries WHERE cache_key IN ({placeholders})",
                        unique_l1,
                    )
                }
            st["probe_elapsed_ms"] += (time.monotonic() - t0) * 1000.0
            backfill_indices: list[tuple[int, str, dict[str, Any], list[int]]] = []
            verified_cache: dict[str, list[int] | None] = {}
            for idx, key in enumerate(l1_keys):
                row = found_l1.get(key)
                if row is None:
                    l1_miss_indices.append(idx)
                    continue
                if key not in verified_cache:
                    verified_cache[key] = self._read_verified_ids(
                        row["token_slice_json"], row["prompt_digest"]
                    )
                ids = verified_cache[key]
                if ids is None:
                    st["corrupt_fallbacks"] += 1
                    l1_miss_indices.append(idx)
                    continue
                if compute_json_tokens and row["json_tokens"] is None:
                    backfill_indices.append((idx, key, row, ids))
                else:
                    if not compute_json_tokens:
                        st["json_tokens_skipped_for_ma"] += 1
                    output[idx] = self._encoded_from_l1_row(
                        raw_requests[idx], row, ids, encoder.identity, compact_evidence, row["json_tokens"]
                    )
                    st["l1_hits"] += 1
            if backfill_indices:
                # L1 hit populated earlier by MA (json_tokens=NULL): compute only raw json_tokens!
                unique_bf_keys: list[str] = []
                unique_bf_raws: list[str] = []
                seen_bf: set[str] = set()
                for idx, key, _, _ in backfill_indices:
                    if key not in seen_bf:
                        seen_bf.add(key)
                        unique_bf_keys.append(key)
                        unique_bf_raws.append(raw_requests[idx])
                bf_counts = dict(
                    zip(unique_bf_keys, batch_service.encode_json_tokens(unique_bf_raws), strict=True)
                )
                if can_write:
                    with self._connect() as db:
                        for key, jt in bf_counts.items():
                            db.execute(
                                "UPDATE l1_entries SET json_tokens=? WHERE cache_key=? AND json_tokens IS NULL",
                                (jt, key),
                            )
                for idx, key, row, ids in backfill_indices:
                    jt = bf_counts[key]
                    output[idx] = self._encoded_from_l1_row(
                        raw_requests[idx], row, ids, encoder.identity, compact_evidence, jt
                    )
                    st["l1_hits"] += 1
                    st["l1_hits_backfilled_json_tokens"] += 1
        else:
            if can_read and not self._partition_has_entries(partition):
                st["empty_partition_short_circuit"] = True
            l1_miss_indices = list(range(len(raw_requests)))

        if not l1_miss_indices:
            return [item for item in output if item is not None]

        # Step 2: Deduplicate L1 misses within the batch by l1_key, then render unique misses
        miss_groups: dict[str, list[int]] = {}
        for idx in l1_miss_indices:
            miss_groups.setdefault(l1_keys[idx], []).append(idx)

        unique_keys = list(miss_groups.keys())
        rendered_by_key: dict[str, RenderedInput] = {}
        l2_keys_by_l1: dict[str, str] = {}
        rendered_sha_by_l1: dict[str, str] = {}
        special_sha_by_l1: dict[str, str] = {}
        failed_by_key: dict[str, EncodingFailure] = {}

        for key in unique_keys:
            first_idx = miss_groups[key][0]
            try:
                rend = encoder.render(
                    raw_requests[first_idx], collect_source_fields=not compact_evidence
                )
                rendered_by_key[key] = rend
                rsha = hashlib.sha256(rend.text.encode()).hexdigest()
                ssha = _special_ranges_digest(rend)
                rendered_sha_by_l1[key] = rsha
                special_sha_by_l1[key] = ssha
                l2_keys_by_l1[key] = l2_cache_key(rsha, ssha, partition)
            except InvalidRow as exc:
                failed_by_key[key] = EncodingFailure(exc.code, exc.field)

        for key, fail in failed_by_key.items():
            for idx in miss_groups[key]:
                output[idx] = fail

        valid_unique_keys = [k for k in unique_keys if k in rendered_by_key]
        if not valid_unique_keys:
            return [item for item in output if item is not None]

        # Step 2b: L2 batch probe on rendered_sha256 + special_ranges_sha256
        found_l2: dict[str, dict[str, Any]] = {}
        if can_read and self._partition_has_entries(partition):
            t0 = time.monotonic()
            unique_l2 = list(dict.fromkeys(l2_keys_by_l1[k] for k in valid_unique_keys))
            placeholders = ",".join("?" for _ in unique_l2)
            with self._connect() as db:
                found_l2 = {
                    row["cache_key"]: dict(row)
                    for row in db.execute(
                        f"SELECT * FROM l2_entries WHERE cache_key IN ({placeholders})",
                        unique_l2,
                    )
                }
            st["probe_elapsed_ms"] += (time.monotonic() - t0) * 1000.0

        l2_hit_keys: list[str] = []
        l2_hit_ids: dict[str, list[int]] = {}
        true_miss_keys: list[str] = []
        l2_verified: dict[str, list[int] | None] = {}

        for key in valid_unique_keys:
            l2k = l2_keys_by_l1[key]
            row = found_l2.get(l2k)
            if row is not None:
                if l2k not in l2_verified:
                    l2_verified[l2k] = self._read_verified_ids(
                        row["token_slice_json"], row["prompt_digest"]
                    )
                ids = l2_verified[l2k]
                if ids is not None:
                    l2_hit_keys.append(key)
                    l2_hit_ids[key] = ids
                    continue
                st["corrupt_fallbacks"] += 1
            true_miss_keys.append(key)

        # Deduplicate true misses by l2_key too (identical rendered text within same batch!)
        miss_by_l2: dict[str, list[str]] = {}
        for key in true_miss_keys:
            miss_by_l2.setdefault(l2_keys_by_l1[key], []).append(key)

        # Step 3: Run Rust BPE ONLY on truly unique L1+L2 misses
        bpe_keys = [keys[0] for keys in miss_by_l2.values()]
        bpe_ids_list = batch_service.tokenize_rendered([rendered_by_key[k] for k in bpe_keys])
        ids_by_l2: dict[str, list[int]] = {
            l2_keys_by_l1[k]: ids for k, ids in zip(bpe_keys, bpe_ids_list, strict=True)
        }

        # Compute json_tokens ONLY when requested (User monitoring=True, MA=False!)
        json_tokens_by_l1: dict[str, int | None] = {}
        if compute_json_tokens:
            jt_list = batch_service.encode_json_tokens(
                [raw_requests[miss_groups[k][0]] for k in valid_unique_keys]
            )
            json_tokens_by_l1 = dict(zip(valid_unique_keys, jt_list, strict=True))
        else:
            for k in valid_unique_keys:
                json_tokens_by_l1[k] = None
                st["json_tokens_skipped_for_ma"] += len(miss_groups[k])

        # Write newly encoded entries atomically to persistent cache
        slice_by_l2: dict[str, tuple[TokenSlice, str]] = {}
        if can_write and true_miss_keys:
            writer = self._next_shard_writer()
            try:
                for l2k in miss_by_l2:
                    ids = ids_by_l2[l2k]
                    ref = writer.append(ids)
                    slice_by_l2[l2k] = (ref, ids_digest(ids))
            finally:
                writer.close()

        if can_write and (true_miss_keys or l2_hit_keys):
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                for l2k, (ref, pdigest) in slice_by_l2.items():
                    rep_l1 = miss_by_l2[l2k][0]
                    db.execute(
                        "INSERT OR IGNORE INTO l2_entries VALUES (?,?,?,?,?,?,?)",
                        (
                            l2k,
                            partition,
                            rendered_sha_by_l1[rep_l1],
                            special_sha_by_l1[rep_l1],
                            ref.token_count,
                            pdigest,
                            ref.model_dump_json(),
                        ),
                    )
                for key in valid_unique_keys:
                    l2k = l2_keys_by_l1[key]
                    rend = rendered_by_key[key]
                    if l2k in slice_by_l2:
                        slice_json = slice_by_l2[l2k][0].model_dump_json()
                        pdigest = slice_by_l2[l2k][1]
                        ptokens = slice_by_l2[l2k][0].token_count
                    else:
                        row2 = found_l2[l2k]
                        slice_json = row2["token_slice_json"]
                        pdigest = row2["prompt_digest"]
                        ptokens = row2["prompt_tokens"]
                    first_idx = miss_groups[key][0]
                    db.execute(
                        """INSERT OR IGNORE INTO l1_entries VALUES
                        (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            key,
                            partition,
                            raw_digests[first_idx],
                            rendered_sha_by_l1[key],
                            special_sha_by_l1[key],
                            len(rend.text),
                            len(rend.text.encode()),
                            _canonical(utf8_ranges(rend.text, rend.special_ranges)),
                            len(rend.special_ranges),
                            rend.total_source_fields,
                            rend.special_ranges_semantics,
                            _canonical(rend.effective_options),
                            json_tokens_by_l1[key],
                            ptokens,
                            pdigest,
                            slice_json,
                        ),
                    )
            self._partition_nonempty[partition] = True

        # Assemble final batch outputs & exact telemetry counts
        l2_hit_set = set(l2_hit_keys)
        bpe_primary_set = set(bpe_keys)
        for key in valid_unique_keys:
            l2k = l2_keys_by_l1[key]
            ids = l2_hit_ids[key] if key in l2_hit_set else ids_by_l2[l2k]
            pdigest = ids_digest(ids)
            rend = rendered_by_key[key]
            jt = json_tokens_by_l1[key]
            indices = miss_groups[key]
            for pos_in_group, idx in enumerate(indices):
                light = batch_service.build_light_evidence(
                    raw_requests[idx],
                    rend,
                    compact=compact_evidence,
                    raw_sha256=raw_digests[idx],
                )
                output[idx] = EncodedRequest(jt, ids, pdigest, encoder.identity, light)
                if key in l2_hit_set:
                    st["l2_hits"] += 1
                elif pos_in_group == 0 and key in bpe_primary_set:
                    st["misses"] += 1
                else:
                    st["intra_run_dedup_hits"] += 1

        return [item for item in output if item is not None]

    @staticmethod
    def _encoded_from_l1_row(
        raw_text: str,
        row: dict[str, Any],
        ids: list[int],
        encoder_identity: str,
        compact_evidence: bool,
        json_tokens: int | None,
    ) -> EncodedRequest:
        light: dict[str, Any] = {
            "raw_json_sha256": row["effective_raw_sha256"],
            "rendered_sha256": row["rendered_sha256"],
            "rendered_characters": row["rendered_characters"],
            "rendered_utf8_bytes": row["rendered_utf8_bytes"],
            "special_ranges_unit": "utf8_bytes_half_open",
            "special_ranges_semantics": row["special_ranges_semantics"],
            "effective_options": json.loads(row["effective_options_json"]),
            "source_attribution": "references_only_not_additive_token_contributions",
            "source_attribution_status": "partial",
            "evidence_schema_version": 2,
            "special_ranges": json.loads(row["special_ranges_json"]),
            "special_ranges_count": row["special_ranges_count"],
            "source_fields_count": row["source_fields_count"] or 0,
        }
        return EncodedRequest(
            json_tokens,
            ids,
            row["prompt_digest"],
            encoder_identity,
            light,
        )
