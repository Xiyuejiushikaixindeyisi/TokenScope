"""Checkpointed KV Workbench service and Dispatcher-compatible Processor."""

import fcntl
import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from tokenscope.domain import ModelSettings
from tokenscope.encoding.batch import EncodingBatchService
from tokenscope.errors import TokenScopeError
from tokenscope.kv_workbench.contracts import (
    AnalysisDataView,
    AnalysisReceipt,
    AnalysisSubmit,
    AppidProfilePage,
    AppidRetentionRule,
    CatalogEntry,
    CatalogPage,
    CohortIdentity,
    ComparisonKind,
    ComparisonPoint,
    ComparisonReceipt,
    ComparisonResults,
    ComparisonSubmit,
    HotspotDetail,
    HotspotPage,
    KvLayoutSpec,
    LayoutMatrixResponse,
    ScopePlanReceipt,
    ScopePlanSubmit,
)
from tokenscope.kv_workbench.facts import (
    build_and_persist_scope_facts,
    load_replay_facts,
    query_hotspots_page,
    read_hotspot_detail,
)
from tokenscope.kv_workbench.layouts import (
    compute_working_set_bytes,
    get_layout_by_id,
    get_layout_for_model,
    list_layouts,
)
from tokenscope.kv_workbench.replay import (
    ReplayOutcome,
    derive_online_appid_rules,
    evaluate_comparison_point,
    expand_comparison_specs,
    replay_infinite_reference,
    slice_requests_for_validation,
)
from tokenscope.kv_workbench.selection import select_instances
from tokenscope.kv_workbench.sources import (
    ResolvedSourceMeta,
    compute_source_identity_digest,
    load_encoded_records_for_uuid,
    scan_source_for_scope_plan,
)
from tokenscope.kv_workbench.storage import (
    KvWorkbenchStore,
    seal_artifact_dir,
    verify_artifact_dir,
)
from tokenscope.monitoring.ma.ingest import connect
from tokenscope.monitoring.pipeline import write_json
from tokenscope.monitoring.publications import identity as pub_identity
from tokenscope.monitoring.service import MonitoringService


def _scope_dir_name(instance_uuid: str) -> str:
    return hashlib.sha256(instance_uuid.encode("utf-8")).hexdigest()[:24]


def _write_checkpoint_json(path: Path, value: Any) -> None:
    """Atomically overwrite a resumable checkpoint file via fsync + os.replace."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


class KvWorkbenchProcessor:
    """Quantum-bounded Dispatcher processor: releases worker.lock between work units."""

    def __init__(
        self,
        base: MonitoringService,
        store: KvWorkbenchStore,
        *,
        quantum_seconds: float = 10.0,
        extra_layouts: dict[str, KvLayoutSpec] | None = None,
        encoder_override: EncodingBatchService | None = None,
    ) -> None:
        self.base = base
        self.store = store
        self.ma_runs_root = base.state_root / "ma" / "runs"
        self.quantum_seconds = quantum_seconds
        self.extra_layouts = extra_layouts or {}
        self.encoder_override = encoder_override

    def recover(self) -> None:
        """Finalize renamed-but-unpublished artifacts; never re-count committed checkpoints."""
        with connect(self.store.path, readonly=True) as db:
            running_plans = [
                r[0] for r in db.execute("SELECT plan_id FROM scope_plans WHERE state='running'")
            ]
            running_analyses = [
                r[0] for r in db.execute("SELECT analysis_id FROM analyses WHERE state='running'")
            ]
            running_comps = [
                r[0]
                for r in db.execute("SELECT comparison_id FROM comparisons WHERE state='running'")
            ]

        for plan_id in running_plans:
            final = self.store.plans_dir / plan_id
            if final.is_dir() and (final / "manifest.json").is_file():
                try:
                    sha = verify_artifact_dir(final, "scope_plan", plan_id)
                    receipt = ScopePlanReceipt.model_validate_json(
                        (final / "plan.json").read_text(encoding="utf-8")
                    )
                    self.store.complete_plan(plan_id, sha, receipt)
                except TokenScopeError as exc:
                    self.store.fail_plan(plan_id, exc.code, interrupted=True)
            else:
                self.store.fail_plan(plan_id, "WORKER_INTERRUPTED", interrupted=True)

        for aid in running_analyses:
            final = self.store.analyses_dir / aid
            if final.is_dir() and (final / "manifest.json").is_file():
                try:
                    sha = verify_artifact_dir(final, "analysis", aid)
                    summary = json.loads((final / "summary.json").read_text(encoding="utf-8"))
                    self.store.complete_analysis(
                        aid,
                        availability=summary["availability"],
                        facts_digest=summary["facts_digest"],
                        manifest_sha=sha,
                        summary=summary,
                        completed_units=len(summary["selected_uuids"]),
                        total_units=len(summary["selected_uuids"]),
                    )
                except TokenScopeError as exc:
                    self.store.fail_analysis(aid, exc.code, interrupted=True)

        for cid in running_comps:
            final = self.store.comparisons_dir / cid
            if final.is_dir() and (final / "manifest.json").is_file():
                try:
                    sha = verify_artifact_dir(final, "comparison", cid)
                    results = ComparisonResults.model_validate_json(
                        (final / "results.json").read_text(encoding="utf-8")
                    )
                    self.store.complete_comparison(cid, sha, len(results.points))
                except TokenScopeError as exc:
                    self.store.fail_comparison(cid, exc.code, interrupted=True)

    def process_next(self) -> BaseModel | None:
        with (self.base.state_root / "worker.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return None
            self.recover()

            plan_row = self.store.next_runnable_plan()
            if plan_row is not None:
                return self._step_plan(plan_row)

            analysis_row = self.store.next_runnable_analysis()
            if analysis_row is not None:
                return self._step_analysis(analysis_row)

            comp_row = self.store.next_runnable_comparison()
            if comp_row is not None:
                return self._step_comparison(comp_row)
            return None

    def _step_plan(self, row: sqlite3.Row) -> ScopePlanReceipt:
        plan_id = str(row["plan_id"])
        submit = ScopePlanSubmit.model_validate_json(row["request_json"])
        self.store.mark_plan_running(plan_id)
        partial = self.store.work_dir / f"{plan_id}.partial"
        final = self.store.plans_dir / plan_id
        try:
            partial.mkdir(parents=True, exist_ok=True)
            meta, summaries = scan_source_for_scope_plan(
                self.base, self.ma_runs_root, submit.source, work_dir=partial
            )
            sel = select_instances(summaries, submit.selection_seed)
            receipt = ScopePlanReceipt(
                service_instance_id=self.store.service_id,
                plan_id=plan_id,
                submission_key=submit.submission_key,
                state="completed",
                window_coverage=meta.window_coverage,
                window_start_utc=meta.window_start_utc,
                window_end_utc=meta.window_end_utc,
                window_seconds=str(meta.window_seconds),
                cohort_identity=meta.cohort_identity,
                outlier_status=sel.outlier_status,
                representative_uuid=sel.representative_uuid,
                outlier_uuids=sel.outlier_uuids,
                selected_uuids=sel.selected_uuids,
                uuid_summaries=sel.summaries,
            )
            meta_json = {
                "source_kind": meta.source_kind,
                "source_digest": meta.source_digest,
                "window_coverage": meta.window_coverage,
                "window_start_utc": meta.window_start_utc,
                "window_end_utc": meta.window_end_utc,
                "window_start_ns": meta.window_start_ns,
                "window_end_ns": meta.window_end_ns,
                "window_seconds": meta.window_seconds,
                "cohort_identity": meta.cohort_identity.model_dump(mode="json"),
                "settings": meta.settings.model_dump(mode="json"),
                "asset_identity": meta.asset_identity,
                "source_roles": list(meta.source_roles),
                "ma_run_dir": str(meta.ma_run_dir) if meta.ma_run_dir else None,
                "snapshot_csv_rel": "source.csv" if meta.snapshot_csv_path else None,
            }
            write_json(partial / "source_meta.json", meta_json)
            write_json(partial / "plan.json", receipt.model_dump(mode="json"))
            sha = seal_artifact_dir(partial, "scope_plan", plan_id)
            partial.rename(final)
            receipt_sealed = receipt.model_copy(update={"plan_manifest_sha256": sha})
            self.store.complete_plan(plan_id, sha, receipt_sealed)
            return receipt_sealed
        except TokenScopeError as exc:
            self.store.fail_plan(plan_id, exc.code, detail=exc.message[:512])
            return self._plan_receipt_from_db(plan_id)
        except Exception as exc:
            self.store.fail_plan(plan_id, "INTERNAL_ERROR", detail=str(exc)[:256])
            return self._plan_receipt_from_db(plan_id)

    def _plan_receipt_from_db(self, plan_id: str, *, reused: bool = False) -> ScopePlanReceipt:
        row = self.store.get_plan_row(plan_id)
        if row["result_json"]:
            r = ScopePlanReceipt.model_validate_json(row["result_json"])
            return r.model_copy(update={"reused": reused})
        submit = ScopePlanSubmit.model_validate_json(row["request_json"])
        model_id = submit.source.model_id if hasattr(submit.source, "model_id") else "GLM-5.3"
        spec_name = (
            submit.source.model_standard_name
            if hasattr(submit.source, "model_standard_name")
            else "pending"
        )
        return ScopePlanReceipt(
            service_instance_id=self.store.service_id,
            plan_id=plan_id,
            plan_manifest_sha256=row["manifest_sha256"],
            submission_key=row["submission_key"],
            reused=reused,
            state=row["state"],
            window_coverage="full_2h",
            window_start_utc="1970-01-01T00:00:00Z",
            window_end_utc="1970-01-01T02:00:00Z",
            window_seconds="7200",
            cohort_identity=CohortIdentity(model_id=model_id, model_standard_name=spec_name),
            outlier_status="insufficient_evidence",
            error_code=row["error_code"],
            error_detail=row["error_detail"],
        )

    def _load_plan_source_meta(self, plan_id: str) -> tuple[ScopePlanReceipt, ResolvedSourceMeta]:
        plan_dir = self.store.plans_dir / plan_id
        verify_artifact_dir(plan_dir, "scope_plan", plan_id)
        receipt = ScopePlanReceipt.model_validate_json(
            (plan_dir / "plan.json").read_text(encoding="utf-8")
        )
        raw = json.loads((plan_dir / "source_meta.json").read_text(encoding="utf-8"))
        snap_rel = raw.get("snapshot_csv_rel")
        meta = ResolvedSourceMeta(
            source_kind=raw["source_kind"],
            source_digest=raw["source_digest"],
            window_coverage=raw["window_coverage"],
            window_start_utc=raw["window_start_utc"],
            window_end_utc=raw["window_end_utc"],
            window_start_ns=int(raw["window_start_ns"]),
            window_end_ns=int(raw["window_end_ns"]),
            window_seconds=int(raw["window_seconds"]),
            cohort_identity=CohortIdentity.model_validate(raw["cohort_identity"]),
            settings=ModelSettings.model_validate(raw["settings"]),
            asset_identity=raw["asset_identity"],
            source_roles=tuple(raw["source_roles"]),
            ma_run_dir=Path(raw["ma_run_dir"]) if raw.get("ma_run_dir") else None,
            snapshot_csv_path=(plan_dir / snap_rel) if snap_rel else None,
        )
        return receipt, meta

    def _step_analysis(self, row: sqlite3.Row) -> AnalysisReceipt:
        """Process ONE UUID scope per quantum, checkpointing to partial dir."""
        analysis_id = str(row["analysis_id"])
        submit = AnalysisSubmit.model_validate_json(row["request_json"])
        partial = self.store.work_dir / f"{analysis_id}.partial"
        final = self.store.analyses_dir / analysis_id
        try:
            plan_receipt, meta = self._load_plan_source_meta(submit.plan_id)
            uuids = list(plan_receipt.selected_uuids)
            total_units = len(uuids)
            partial.mkdir(parents=True, exist_ok=True)
            cp_path = partial / "checkpoint.json"
            cp: dict[str, Any] = (
                json.loads(cp_path.read_text(encoding="utf-8"))
                if cp_path.is_file()
                else {"completed_uuids": [], "scope_digests": {}, "eligible_total": 0}
            )
            done_set = set(cp["completed_uuids"])
            remaining = [u for u in uuids if u not in done_set]

            self.store.update_analysis_progress(analysis_id, len(done_set), total_units)

            if remaining:
                uuid = remaining[0]
                scope_sub = partial / "scopes" / _scope_dir_name(uuid)
                tok_work = scope_sub / "tokens" if meta.source_kind == "ma_file_2h" else None
                records, quality, _ = load_encoded_records_for_uuid(
                    self.base,
                    meta,
                    uuid,
                    token_work_dir=tok_work,
                    encoder_override=self.encoder_override,
                )
                f_digest, data_view, _, _ = build_and_persist_scope_facts(
                    scope_dir=scope_sub,
                    service_instance_id=self.store.service_id,
                    analysis_id=analysis_id,
                    instance_uuid=uuid,
                    model_standard_name=meta.cohort_identity.model_standard_name,
                    settings=meta.settings,
                    asset_identity=meta.asset_identity,
                    window_coverage=meta.window_coverage,
                    window_start_utc=meta.window_start_utc,
                    window_end_utc=meta.window_end_utc,
                    window_start_ns=meta.window_start_ns,
                    window_end_ns=meta.window_end_ns,
                    window_seconds=meta.window_seconds,
                    records=records,
                    quality=quality,
                )
                cp["completed_uuids"].append(uuid)
                cp["scope_digests"][uuid] = f_digest
                cp["eligible_total"] += int(data_view.request_count_e)
                _write_checkpoint_json(cp_path, cp)
                self.store.update_analysis_progress(
                    analysis_id, len(cp["completed_uuids"]), total_units
                )
                if len(cp["completed_uuids"]) < total_units:
                    # Quantum boundary reached: release worker.lock for fairness
                    return self.store.analysis_receipt(analysis_id)

            # All selected UUIDs finished -> seal & atomically publish
            overall_digest = compute_source_identity_digest(meta, uuids)
            combined_facts = hashlib.sha256(
                json.dumps(
                    {"source": overall_digest, "scopes": cp["scope_digests"]},
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
            availability = "available" if cp["eligible_total"] > 0 else "no_eligible_requests"
            summary = {
                "analysis_id": analysis_id,
                "plan_id": submit.plan_id,
                "model_id": meta.settings.model_id,
                "model_standard_name": meta.cohort_identity.model_standard_name,
                "window_coverage": meta.window_coverage,
                "window_start_utc": meta.window_start_utc,
                "window_end_utc": meta.window_end_utc,
                "selected_uuids": uuids,
                "scope_digests": cp["scope_digests"],
                "facts_digest": combined_facts,
                "availability": availability,
            }
            write_json(partial / "summary.json", summary)
            sha = seal_artifact_dir(partial, "analysis", analysis_id)
            partial.rename(final)
            self.store.complete_analysis(
                analysis_id,
                availability=availability,
                facts_digest=combined_facts,
                manifest_sha=sha,
                summary=summary,
                completed_units=total_units,
                total_units=total_units,
            )
        except TokenScopeError as exc:
            self.store.fail_analysis(analysis_id, exc.code, detail=exc.message[:512])
            return self.store.analysis_receipt(analysis_id)
        except Exception as exc:
            self.store.fail_analysis(analysis_id, "INTERNAL_ERROR", detail=str(exc)[:256])
            return self.store.analysis_receipt(analysis_id)

        if availability == "available":
            self._enqueue_default_baseline_comparisons(
                analysis_id=analysis_id,
                analysis_dir=final,
                uuids=uuids,
                scope_digests=cp["scope_digests"],
                model_id=meta.settings.model_id,
                block_size=meta.settings.effective_block_size,
            )
        return self.store.analysis_receipt(analysis_id)

    def _enqueue_default_baseline_comparisons(
        self,
        *,
        analysis_id: str,
        analysis_dir: Path,
        uuids: list[str],
        scope_digests: dict[str, str],
        model_id: str,
        block_size: int,
    ) -> None:
        """Auto-enqueue standard FP16 baseline comparisons so Page 2/3 display immediately."""
        layout: KvLayoutSpec | None = None
        for extra in self.extra_layouts.values():
            if extra.model_id == model_id and extra.status != "unavailable":
                layout = extra
                break
        if layout is None:
            try:
                candidate = get_layout_for_model(model_id)
                if candidate.status != "unavailable":
                    layout = candidate
            except TokenScopeError:
                return
        if layout is None:
            return

        for uuid in uuids:
            scope_digest = scope_digests.get(uuid)
            if not scope_digest:
                continue
            scope_tag = _scope_dir_name(uuid)[:12]
            scope_dir = analysis_dir / "scopes" / _scope_dir_name(uuid)
            appid_rules: list[AppidRetentionRule] = []
            try:
                with connect(scope_dir / "facts.sqlite3", readonly=True) as db:
                    raw_appids = db.execute(
                        "SELECT value FROM meta WHERE key='appid_profiles_json'"
                    ).fetchone()[0]
                page = AppidProfilePage.model_validate_json(raw_appids)
                for row in page.rows:
                    if row.traffic_archetype == "high_one_shot_cold":
                        appid_rules.append(
                            AppidRetentionRule(
                                appid=row.appid, tier="bypass", protection_duration_ns="0"
                            )
                        )
                    elif row.traffic_archetype in (
                        "high_freq_short_interval",
                        "long_span_template",
                        "long_context_workflow",
                    ):
                        appid_rules.append(
                            AppidRetentionRule(
                                appid=row.appid,
                                tier="high",
                                protection_duration_ns="900000000000",
                            )
                        )
                    else:
                        appid_rules.append(
                            AppidRetentionRule(
                                appid=row.appid, tier="normal", protection_duration_ns="0"
                            )
                        )
            except Exception:
                appid_rules = []

            default_caps_gb = ["32", "64", "128", "256", "512", "1024", "2048"]
            defaults: list[ComparisonSubmit] = [
                ComparisonSubmit(
                    submission_key=f"auto-default-{analysis_id}-{scope_tag}-eviction",
                    analysis_id=analysis_id,
                    facts_digest=scope_digest,
                    instance_uuid=uuid,
                    comparison_kind="eviction",
                    layout_id=layout.layout_id,
                    precisions=["fp16"],
                    capacities_gb=default_caps_gb,
                    policies=["lru_leaf_v1", "fifo_leaf_v1", "lfu_leaf_v1"],
                ),
                ComparisonSubmit(
                    submission_key=f"auto-default-{analysis_id}-{scope_tag}-ret-auto",
                    analysis_id=analysis_id,
                    facts_digest=scope_digest,
                    instance_uuid=uuid,
                    comparison_kind="retention_auto",
                    layout_id=layout.layout_id,
                    precisions=["fp16"],
                    capacities_gb=default_caps_gb,
                    policies=["lru_leaf_v1", "s3fifo_prefix_v1", "freq_admit_lru_v1"],
                ),
            ]
            if appid_rules:
                defaults.append(
                    ComparisonSubmit(
                        submission_key=f"auto-default-{analysis_id}-{scope_tag}-ret-appid",
                        analysis_id=analysis_id,
                        facts_digest=scope_digest,
                        instance_uuid=uuid,
                        comparison_kind="retention_appid_priority",
                        layout_id=layout.layout_id,
                        precisions=["fp16"],
                        capacities_gb=default_caps_gb,
                        validation_mode="full_2h_offline",
                        protection_cap_ratio=0.4,
                        appid_rules=appid_rules,
                    )
                )
            for sub in defaults:
                specs = expand_comparison_specs(sub, layout, block_size)
                self.store.enqueue_comparison(sub, total_points=len(specs))

    def _step_comparison(self, row: sqlite3.Row) -> ComparisonReceipt:
        """Evaluate comparison points in bounded quanta, saving progress at point boundaries."""
        comp_id = str(row["comparison_id"])
        submit = ComparisonSubmit.model_validate_json(row["request_json"])
        partial = self.store.work_dir / f"{comp_id}.partial"
        final = self.store.comparisons_dir / comp_id
        try:
            analysis_dir = self.store.analyses_dir / submit.analysis_id
            verify_artifact_dir(analysis_dir, "analysis", submit.analysis_id)
            summary = json.loads((analysis_dir / "summary.json").read_text(encoding="utf-8"))
            scope_digest = summary["scope_digests"].get(submit.instance_uuid)
            if scope_digest is None:
                raise TokenScopeError(
                    "INSTANCE_NOT_FOUND", f"UUID {submit.instance_uuid} not in analysis", 404
                )
            if submit.facts_digest not in (scope_digest, summary["facts_digest"]):
                raise TokenScopeError("SOURCE_UNAVAILABLE", "facts_digest mismatch", 409)

            scope_dir = analysis_dir / "scopes" / _scope_dir_name(submit.instance_uuid)
            facts_meta, parent_map, all_reqs = load_replay_facts(scope_dir)
            block_size = int(facts_meta["effective_block_size"])
            mtp = facts_meta["mtp"] == "1"
            prefix_enabled = facts_meta["prefix_cache_enabled"] == "1"
            win_start_ns = int(facts_meta["window_start_ns"])
            win_end_ns = int(facts_meta["window_end_ns"])

            layout = get_layout_by_id(submit.layout_id, extra_layouts=self.extra_layouts)
            specs = expand_comparison_specs(submit, layout, block_size)

            disc_reqs, eval_reqs = slice_requests_for_validation(
                all_reqs, submit.validation_mode, win_start_ns, win_end_ns
            )
            warmup_reqs = disc_reqs if submit.validation_mode == "split_h1_to_h2_online" else None
            appid_rules = list(submit.appid_rules)
            if (
                submit.comparison_kind == "retention_appid_priority"
                and not appid_rules
                and submit.validation_mode == "split_h1_to_h2_online"
            ):
                appid_rules = derive_online_appid_rules(disc_reqs)

            # Exact unique/reused block counts over active replay stream (warmup + eval)
            block_hits: dict[int, int] = {}
            for r in (warmup_reqs or []) + eval_reqs:
                for b in r.block_ids:
                    block_hits[b] = block_hits.get(b, 0) + 1
            total_unique_blocks = len(block_hits)
            reused_blocks = sum(1 for c in block_hits.values() if c >= 2)

            inf_ref = replay_infinite_reference(
                eval_reqs,
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_enabled,
                warmup_requests=warmup_reqs,
            )

            partial.mkdir(parents=True, exist_ok=True)
            cp_path = partial / "points_checkpoint.json"
            done_points: list[dict[str, Any]] = (
                json.loads(cp_path.read_text(encoding="utf-8")) if cp_path.is_file() else []
            )
            start_idx = len(done_points)
            self.store.update_comparison_progress(comp_id, start_idx)

            baseline_cache: dict[int, ReplayOutcome] = {}
            memo: dict[tuple[Any, ...], ReplayOutcome] = {}
            t0 = time.monotonic()

            idx = start_idx
            while idx < len(specs):
                pt = evaluate_comparison_point(
                    spec=specs[idx],
                    scope_id=f"{submit.analysis_id}:{submit.instance_uuid}",
                    facts_digest=scope_digest,
                    layout_id=layout.layout_id,
                    validation_mode=submit.validation_mode,
                    eval_requests=eval_reqs,
                    parent_map=parent_map,
                    block_size=block_size,
                    mtp=mtp,
                    prefix_cache_enabled=prefix_enabled,
                    appid_rules=appid_rules,
                    protection_cap_ratio=submit.protection_cap_ratio,
                    baseline_cache=baseline_cache,
                    memo=memo,
                    warmup_requests=warmup_reqs,
                    total_unique_blocks=total_unique_blocks,
                    infinite_ref=inf_ref,
                )
                done_points.append(pt.model_dump(mode="json"))
                idx += 1
                if idx < len(specs) and (time.monotonic() - t0) >= self.quantum_seconds:
                    _write_checkpoint_json(cp_path, done_points)
                    self.store.update_comparison_progress(comp_id, idx)
                    return self.store.comparison_receipt(comp_id)

            inf_rate = (
                (inf_ref.hit_tokens / inf_ref.input_tokens) if inf_ref.input_tokens > 0 else None
            )
            primary_precision = submit.precisions[0]
            ws_hot_b, ws_hot_gb = compute_working_set_bytes(
                layout, primary_precision, reused_blocks, block_size
            )
            ws_full_b, ws_full_gb = compute_working_set_bytes(
                layout, primary_precision, total_unique_blocks, block_size
            )
            results = ComparisonResults(
                service_instance_id=self.store.service_id,
                comparison_id=comp_id,
                analysis_id=submit.analysis_id,
                facts_digest=scope_digest,
                instance_uuid=submit.instance_uuid,
                comparison_kind=submit.comparison_kind,
                validation_mode=submit.validation_mode,
                layout_id=layout.layout_id,
                infinite_reference_hit_tokens=str(inf_ref.hit_tokens),
                infinite_reference_input_tokens=str(inf_ref.input_tokens),
                infinite_reference_hit_rate=inf_rate,
                unique_block_count=str(total_unique_blocks),
                reused_block_count=str(reused_blocks),
                working_set_bytes_hot=str(ws_hot_b),
                working_set_bytes_full=str(ws_full_b),
                working_set_gb_hot=ws_hot_gb,
                working_set_gb_full=ws_full_gb,
                points=[ComparisonPoint.model_validate(p) for p in done_points],
            )
            write_json(partial / "results.json", results.model_dump(mode="json"))
            sha = seal_artifact_dir(partial, "comparison", comp_id)
            partial.rename(final)
            self.store.complete_comparison(comp_id, sha, len(done_points))
            return self.store.comparison_receipt(comp_id)
        except TokenScopeError as exc:
            self.store.fail_comparison(comp_id, exc.code, detail=exc.message[:512])
            return self.store.comparison_receipt(comp_id)
        except Exception as exc:
            self.store.fail_comparison(comp_id, "INTERNAL_ERROR", detail=str(exc)[:256])
            return self.store.comparison_receipt(comp_id)


class KvWorkbenchService:
    """HTTP/CLI service layer; GET operations strictly read-only over sealed results."""

    def __init__(
        self,
        base: MonitoringService,
        *,
        quantum_seconds: float = 10.0,
        extra_layouts: dict[str, KvLayoutSpec] | None = None,
        encoder_override: EncodingBatchService | None = None,
    ) -> None:
        self.base = base
        with base.control.connect() as db:
            self.service_id = pub_identity(db, require_ready=False)["service_instance_id"]
        self.store = KvWorkbenchStore(base.state_root, self.service_id)
        self.extra_layouts = extra_layouts or {}
        self.processor = KvWorkbenchProcessor(
            base,
            self.store,
            quantum_seconds=quantum_seconds,
            extra_layouts=self.extra_layouts,
            encoder_override=encoder_override,
        )

    def layouts(self) -> LayoutMatrixResponse:
        return LayoutMatrixResponse(
            service_instance_id=self.service_id,
            layouts=[*list_layouts(), *self.extra_layouts.values()],
        )

    def submit_scope_plan(self, submit: ScopePlanSubmit) -> ScopePlanReceipt:
        plan_id, reused = self.store.enqueue_plan(submit)
        return self.processor._plan_receipt_from_db(plan_id, reused=reused)

    def get_scope_plan(self, plan_id: str) -> ScopePlanReceipt:
        return self.processor._plan_receipt_from_db(plan_id)

    def submit_analysis(self, submit: AnalysisSubmit) -> AnalysisReceipt:
        plan_row = self.store.get_plan_row(submit.plan_id)
        if (
            plan_row["state"] != "completed"
            or plan_row["manifest_sha256"] != submit.plan_manifest_sha256
        ):
            raise TokenScopeError(
                "SOURCE_UNAVAILABLE", "Scope plan must be completed with matching manifest SHA", 409
            )
        plan_receipt = ScopePlanReceipt.model_validate_json(plan_row["result_json"])
        analysis_id, reused = self.store.enqueue_analysis(
            submit, total_units=len(plan_receipt.selected_uuids)
        )
        return self.store.analysis_receipt(analysis_id, reused=reused)

    def get_analysis(self, analysis_id: str) -> AnalysisReceipt:
        return self.store.analysis_receipt(analysis_id)

    def catalog(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        catalog_revision: int | None = None,
    ) -> CatalogPage:
        if limit < 1 or limit > 500 or offset < 0:
            raise TokenScopeError("INVALID_ARGUMENT", "Invalid pagination arguments", 422)
        with connect(self.store.path, readonly=True) as db:
            db.execute("BEGIN")
            current = int(db.execute("SELECT revision FROM metadata WHERE id=1").fetchone()[0])
            if (offset > 0 and catalog_revision is None) or (
                catalog_revision is not None and catalog_revision != current
            ):
                raise TokenScopeError(
                    "CATALOG_REVISION_CONFLICT", "KV workbench catalog revision changed", 409
                )
            total = int(
                db.execute("SELECT count(*) FROM analyses WHERE state='completed'").fetchone()[0]
            )
            entries: list[CatalogEntry] = []
            for r in db.execute(
                "SELECT analysis_id, plan_id, manifest_sha256, summary_json FROM analyses "
                "WHERE state='completed' ORDER BY seq DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ):
                s = json.loads(r["summary_json"])
                entries.append(
                    CatalogEntry(
                        analysis_id=r["analysis_id"],
                        plan_id=r["plan_id"],
                        model_id=s["model_id"],
                        model_standard_name=s["model_standard_name"],
                        window_coverage=s["window_coverage"],
                        window_start_utc=s["window_start_utc"],
                        window_end_utc=s["window_end_utc"],
                        selected_uuids=s["selected_uuids"],
                        facts_digest=s["facts_digest"],
                        manifest_sha256=r["manifest_sha256"],
                    )
                )
        return CatalogPage(
            service_instance_id=self.service_id,
            catalog_revision=str(current),
            total=str(total),
            next_offset=str(offset + limit) if offset + limit < total else None,
            entries=entries,
        )

    def _verified_scope_dir(self, analysis_id: str, instance_uuid: str) -> Path:
        row = self.store.get_analysis_row(analysis_id)
        if row["state"] != "completed":
            raise TokenScopeError("SNAPSHOT_NOT_READY", "Analysis is not completed", 409)
        analysis_dir = self.store.analyses_dir / analysis_id
        summary = json.loads(row["summary_json"])
        if instance_uuid not in summary.get("scope_digests", {}):
            raise TokenScopeError(
                "INSTANCE_NOT_FOUND", f"Unknown UUID {instance_uuid} in analysis {analysis_id}", 404
            )
        scope_dir = analysis_dir / "scopes" / _scope_dir_name(instance_uuid)
        if not (scope_dir / "facts.sqlite3").is_file():
            raise TokenScopeError("SOURCE_UNAVAILABLE", "Sealed facts missing", 409)
        return scope_dir

    def get_analysis_data(self, analysis_id: str, instance_uuid: str) -> AnalysisDataView:
        scope_dir = self._verified_scope_dir(analysis_id, instance_uuid)
        with connect(scope_dir / "facts.sqlite3", readonly=True) as db:
            raw = db.execute("SELECT value FROM meta WHERE key='data_view_json'").fetchone()[0]
        dv = AnalysisDataView.model_validate_json(raw)
        updates: dict[str, Any] = {}
        try:
            live_layout = get_layout_for_model(dv.model_id)
        except TokenScopeError:
            live_layout = None
        if (
            live_layout is not None
            and dv.layout_status == "unavailable"
            and live_layout.status != "unavailable"
        ):
            updates["layout_id"] = live_layout.layout_id
            updates["layout_status"] = live_layout.status
        reused = max(0, int(dv.unique_block_count) - int(dv.one_shot_block_count))
        if dv.reused_block_count is None:
            updates["reused_block_count"] = str(reused)
        if (
            live_layout is not None
            and live_layout.status != "unavailable"
            and (dv.working_set_bytes_hot is None or dv.working_set_bytes_full is None)
        ):
            bsize = int(dv.effective_block_size)
            hb, hgb = compute_working_set_bytes(live_layout, "fp16", reused, bsize)
            fb, fgb = compute_working_set_bytes(
                live_layout, "fp16", int(dv.unique_block_count), bsize
            )
            updates["working_set_bytes_hot"] = str(hb)
            updates["working_set_bytes_full"] = str(fb)
            updates["working_set_gb_hot"] = hgb
            updates["working_set_gb_full"] = fgb
        return dv.model_copy(update=updates) if updates else dv

    def get_appid_profiles(self, analysis_id: str, instance_uuid: str) -> AppidProfilePage:
        scope_dir = self._verified_scope_dir(analysis_id, instance_uuid)
        with connect(scope_dir / "facts.sqlite3", readonly=True) as db:
            raw = db.execute("SELECT value FROM meta WHERE key='appid_profiles_json'").fetchone()[0]
        return AppidProfilePage.model_validate_json(raw)

    def get_hotspots(
        self,
        analysis_id: str,
        instance_uuid: str,
        *,
        appid: str | None = None,
        sort: Literal["reuse", "tokens", "credited_tokens"] = "reuse",
        offset: int = 0,
        limit: int = 100,
    ) -> HotspotPage:
        if limit < 1 or limit > 500 or offset < 0:
            raise TokenScopeError("INVALID_ARGUMENT", "Invalid hotspot pagination", 422)
        scope_dir = self._verified_scope_dir(analysis_id, instance_uuid)
        return query_hotspots_page(
            scope_dir,
            service_instance_id=self.service_id,
            analysis_id=analysis_id,
            instance_uuid=instance_uuid,
            appid=appid,
            sort=sort,
            offset=offset,
            limit=limit,
        )

    def get_hotspot_detail(
        self, analysis_id: str, instance_uuid: str, hotspot_id: str
    ) -> HotspotDetail:
        scope_dir = self._verified_scope_dir(analysis_id, instance_uuid)
        detail = read_hotspot_detail(scope_dir, hotspot_id)
        if detail is None:
            raise TokenScopeError("HOTSPOT_NOT_FOUND", f"Unknown hotspot: {hotspot_id}", 404)
        return detail

    def submit_comparison(self, submit: ComparisonSubmit) -> ComparisonReceipt:
        row = self.store.get_analysis_row(submit.analysis_id)
        if row["state"] != "completed":
            raise TokenScopeError("SNAPSHOT_NOT_READY", "Analysis must be completed", 409)
        summary = json.loads(row["summary_json"])
        scope_digest = summary.get("scope_digests", {}).get(submit.instance_uuid)
        if scope_digest is None:
            raise TokenScopeError("INSTANCE_NOT_FOUND", "Unknown UUID in analysis", 404)
        if submit.facts_digest not in (scope_digest, summary["facts_digest"]):
            raise TokenScopeError("SOURCE_UNAVAILABLE", "facts_digest does not match analysis", 409)

        scope_dir = self._verified_scope_dir(submit.analysis_id, submit.instance_uuid)
        with connect(scope_dir / "facts.sqlite3", readonly=True) as db:
            block_size = int(
                db.execute("SELECT value FROM meta WHERE key='effective_block_size'").fetchone()[0]
            )
        layout = get_layout_by_id(submit.layout_id, extra_layouts=self.extra_layouts)
        specs = expand_comparison_specs(submit, layout, block_size)
        comp_id, reused = self.store.enqueue_comparison(submit, total_points=len(specs))
        return self.store.comparison_receipt(comp_id, reused=reused)

    def get_comparison(self, comparison_id: str) -> ComparisonReceipt:
        return self.store.comparison_receipt(comparison_id)

    def get_comparison_results(self, comparison_id: str) -> ComparisonResults:
        row = self.store.get_comparison_row(comparison_id)
        if row["state"] != "completed":
            raise TokenScopeError("SNAPSHOT_NOT_READY", "Comparison is not completed", 409)
        final = self.store.comparisons_dir / comparison_id
        verify_artifact_dir(final, "comparison", comparison_id)
        return ComparisonResults.model_validate_json(
            (final / "results.json").read_text(encoding="utf-8")
        )

    def get_latest_comparison_results(
        self,
        analysis_id: str,
        instance_uuid: str,
        comparison_kind: ComparisonKind,
    ) -> ComparisonResults:
        self._verified_scope_dir(analysis_id, instance_uuid)
        comp_id = self.store.latest_completed_comparison_id(
            analysis_id, instance_uuid, comparison_kind
        )
        if comp_id is None:
            raise TokenScopeError(
                "COMPARISON_NOT_FOUND",
                f"No completed {comparison_kind} comparison for {analysis_id}/{instance_uuid}",
                404,
            )
        return self.get_comparison_results(comp_id)
