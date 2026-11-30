"""Single-lock MA execution, immutable seal and recoverable publication."""

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from tokenscope import ALGORITHM_VERSION, __version__
from tokenscope.domain import capability, parameter_source
from tokenscope.encoding.batch import EncodingBatchService
from tokenscope.encoding.cache import EncodingCacheStore, finalize_cache_stats, new_cache_stats
from tokenscope.encoding.models import ModelEncoder
from tokenscope.errors import TokenScopeError
from tokenscope.monitoring.ma.contracts import Receipt
from tokenscope.monitoring.ma.ingest import connect, ingest, initialize
from tokenscope.monitoring.ma.replay import encode, replay
from tokenscope.monitoring.ma.single_source import (
    MaSingleSourceSubmit,
    ingest_single_source,
    scan_and_resolve_single_source_windows,
)
from tokenscope.monitoring.ma.statistics import aggregate, file_quality
from tokenscope.monitoring.ma.storage import Store
from tokenscope.monitoring.pipeline import file_digest, profile_for, sync_directory, write_json
from tokenscope.monitoring.service import MonitoringService
from tokenscope.resources import collect_resource_telemetry, state_free_bytes
from tokenscope.storage.content_store import InputContentStore


def seal(directory: Path, run_id: str, *, schema_version: str = "1.0.0") -> None:
    files = []
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            with path.open("rb") as stream:
                os.fsync(stream.fileno())
            files.append(
                dict(
                    path=str(path.relative_to(directory)),
                    sha256=file_digest(path),
                    bytes=path.stat().st_size,
                )
            )
    write_json(
        directory / "manifest.json",
        dict(schema_version=schema_version, ma_run_id=run_id, files=files),
    )
    for child in sorted((p for p in directory.rglob("*") if p.is_dir()), reverse=True):
        sync_directory(child)
    sync_directory(directory)


def verify(directory: Path, run_id: str) -> dict[str, Any]:
    try:
        manifest = json.loads((directory / "manifest.json").read_text())
        version = manifest["schema_version"]
        if manifest["ma_run_id"] != run_id or version not in ("1.0.0", "1.1.0"):
            raise ValueError("invalid manifest identity")
        names = [item["path"] for item in manifest["files"]]
        required = (
            {"source.csv", "window_manifest.json", "requests.sqlite3", "summary.json"}
            if version == "1.1.0"
            else {"pre.csv", "now.csv", "requests.sqlite3", "summary.json"}
        )
        if len(names) != len(set(names)) or not required <= set(names):
            raise ValueError("incomplete seal")
        for entry in manifest["files"]:
            path = (directory / entry["path"]).resolve(strict=True)
            if not path.is_relative_to(directory.resolve()) or file_digest(path) != entry["sha256"]:
                raise ValueError("digest mismatch")
        summary: dict[str, Any] = json.loads((directory / "summary.json").read_text())
        if summary["ma_run_id"] != run_id:
            raise ValueError("invalid result identity")
        return summary
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise TokenScopeError(
            "RESULT_SEAL_INVALID", "MA sealed result verification failed", 409
        ) from exc


class Processor:
    def __init__(self, base: MonitoringService, store: Store) -> None:
        self.base, self.store = base, store
        self.runs = store.root / "runs"
        self.runs.mkdir(exist_ok=True)

    def recover(self) -> None:
        with connect(self.store.path, readonly=True) as db:
            ids = [row[0] for row in db.execute("SELECT run_id FROM runs WHERE state='running'")]
        for run_id in ids:
            final = self.runs / run_id
            if not final.exists():
                self.store.fail(run_id, "WORKER_INTERRUPTED", interrupted=True)
                continue
            try:
                self.store.complete(run_id, verify(final, run_id))
            except TokenScopeError as exc:
                self.store.fail(run_id, exc.code, interrupted=True)

    def process_next(self) -> Receipt | None:
        import fcntl

        with (self.base.state_root / "worker.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return None
            self.recover()
            receipt = self.store.queued()
            if receipt is None:
                return None
            run_id = receipt.ma_run_id
            try:
                settings = self.base.control.settings(receipt.binding.model_id)
                self.store.claim(run_id, settings)
                self.execute(self.store.receipt(run_id))
            except TokenScopeError as exc:
                self.store.fail(run_id, exc.code, detail=str(exc)[:512] or None)
            except (OSError, sqlite3.Error):
                if not (self.runs / run_id).exists():
                    self.store.fail(run_id, "STORAGE_UNAVAILABLE")
            except Exception:
                self.store.fail(run_id, "INTERNAL_ERROR")
            return self.store.receipt(run_id)

    def execute(self, receipt: Receipt) -> None:
        started = time.monotonic()
        free_before = state_free_bytes(self.base.state_root)
        run_id, binding = receipt.ma_run_id, receipt.binding
        settings = self.store.settings(run_id)
        if not capability(settings).executable:
            raise TokenScopeError("UNSUPPORTED_CACHE_MODE", "Hybrid simulation is reserved", 422)
        directory = self.runs / (run_id + ".partial")
        directory.mkdir()
        timing: dict[str, float] = {}
        last = started

        def checkpoint(name: str) -> None:
            nonlocal last
            now = time.monotonic()
            timing[name], last = now - last, now

        assets = self.base.assets.load(settings.model_id)
        profile = profile_for(settings, self.base.cpu_budget)
        encoder = EncodingBatchService(ModelEncoder(assets, settings, profile))
        content_store = InputContentStore(self.base.state_root)
        single_spec = self.store.single_source_spec(run_id)
        sources: dict[str, Any] = {}
        snapshot_mode = "copy"
        seal_version = "1.0.0"
        window_manifest: dict[str, Any] | None = None
        if single_spec is not None:
            seal_version = "1.1.0"
            req = MaSingleSourceSubmit.model_validate(single_spec["request"])
            checksum, snapshot_mode = content_store.snapshot_dedup(
                self.base.inputs,
                req.file_ref,
                directory / "source.csv",
                consumer_kind="ma_run",
                consumer_id=f"{run_id}:source",
            )
            sources["source"] = dict(
                sha256=checksum, bytes=str((directory / "source.csv").stat().st_size)
            )
            with (directory / "source.csv").open("rb") as stream:
                _, _, _, window_manifest = scan_and_resolve_single_source_windows(
                    stream, req, source_file_sha256=checksum
                )
            write_json(directory / "window_manifest.json", window_manifest)
            checkpoint("assets_and_snapshots")
            facts = directory / "requests.sqlite3"
            initialize(facts)
            ingest_single_source(
                facts,
                directory / "source.csv",
                pre_start_utc=binding.pre_start,
                now_start_utc=binding.now_start,
                now_end_utc=binding.now_end,
                model_standard_name=binding.model_standard_name,
                settings=settings,
                outside_window_policy=req.outside_window_policy,
            )
        else:
            for role, ref in (("pre", binding.pre_file_ref), ("now", binding.now_file_ref)):
                checksum, mode = content_store.snapshot_dedup(
                    self.base.inputs,
                    ref,
                    directory / f"{role}.csv",
                    consumer_kind="ma_run",
                    consumer_id=f"{run_id}:{role}",
                )
                snapshot_mode = mode
                sources[role] = dict(
                    sha256=checksum, bytes=str((directory / f"{role}.csv").stat().st_size)
                )
            checkpoint("assets_and_snapshots")
            facts = directory / "requests.sqlite3"
            initialize(facts)
            for role in ("pre", "now"):
                ingest(facts, directory / f"{role}.csv", role, binding, settings)
        checkpoint("ingestion")
        cache_mode = os.environ.get("TOKENSCOPE_ENCODING_CACHE_MODE", "auto")
        enc_cache = EncodingCacheStore(self.base.state_root, mode=cache_mode)
        cache_stats = new_cache_stats(cache_mode)
        encode(
            facts,
            directory / "tokens",
            encoder,
            self.base.processor.batch_rows,
            self.base.processor.batch_bytes,
            cache=enc_cache,
            cache_stats=cache_stats,
        )
        checkpoint("encoding")
        replay(
            facts,
            directory / "tokens",
            settings,
            assets.identity,
            binding.model_standard_name,
            directory / "ledgers",
        )
        checkpoint("simulation")
        aggregate(facts, binding)
        quality = file_quality(facts)
        with connect(facts, readonly=True) as db:
            uuids = [
                row[0]
                for row in db.execute(
                    "SELECT instance_uuid FROM projections ORDER BY instance_uuid"
                )
            ]
        checkpoint("statistics")
        sqlite_bytes = facts.stat().st_size
        tok_dir = directory / "tokens"
        token_shards_bytes = (
            sum(p.stat().st_size for p in tok_dir.rglob("*") if p.is_file())
            if tok_dir.exists()
            else 0
        )
        bodies_dir = directory / "bodies"
        body_chunks_bytes = (
            sum(p.stat().st_size for p in bodies_dir.rglob("*") if p.is_file())
            if bodies_dir.exists()
            else 0
        )
        run_dir_bytes = sum(p.stat().st_size for p in directory.rglob("*") if p.is_file())
        from tokenscope.storage.content_store import body_storage_mode

        telemetry = collect_resource_telemetry(
            state_root_free_before=free_before,
            state_root_free_after=state_free_bytes(self.base.state_root),
            run_directory_bytes=run_dir_bytes,
            sqlite_bytes=sqlite_bytes,
            token_shards_bytes=token_shards_bytes,
            body_storage_mode=body_storage_mode(),
            body_chunks_bytes=body_chunks_bytes,
            input_snapshot_mode=snapshot_mode,
            encoding_cache=finalize_cache_stats(cache_stats),
        )
        runtime = dict(
            settings=settings.model_dump(mode="json"),
            profile=profile.model_dump(mode="json"),
            asset_identity=assets.identity,
            asset_revision=assets.spec.revision,
            encoder_identity=encoder.encoder.identity,
            algorithm_version=ALGORITHM_VERSION,
            code_version=__version__,
            mode_provenance="configuration_snapshot_not_verified_production_default",
            deepseek_site_assumption=(
                settings.model_id == "DeepSeek-V4-Flash-0731"
                and settings.encoding_profile == "thinking_disabled"
            ),
            sources=sources,
            timings_seconds=timing,
            resource_telemetry=telemetry,
            cpu_budget=self.base.cpu_budget,
            batch_rows=self.base.processor.batch_rows,
            batch_bytes=self.base.processor.batch_bytes,
        )
        if source := parameter_source(settings):
            runtime["parameter_source"] = source
        if window_manifest is not None:
            runtime["window_manifest"] = window_manifest
        summary = dict(
            ma_run_id=run_id,
            binding=binding.model_dump(mode="json"),
            runtime=runtime,
            file_quality=[q.model_dump(mode="json") for q in quality],
            instance_uuids=uuids,
            empty_scope_reason=(
                "empty_file" if quality[1].records_read == "0" else "all_unassigned"
            )
            if quality[1].assigned == "0"
            else None,
        )
        write_json(directory / "summary.json", summary)
        seal(directory, run_id, schema_version=seal_version)
        final = self.runs / run_id
        directory.rename(final)
        sync_directory(self.runs)
        self.store.complete(run_id, summary)
