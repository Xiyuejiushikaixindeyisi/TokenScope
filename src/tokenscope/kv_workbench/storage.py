"""Transactional KV Workbench control DB, atomic seal, and crash recovery."""

import json
import os
import sqlite3
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

from tokenscope.errors import TokenScopeError
from tokenscope.kv_workbench.contracts import (
    AnalysisReceipt,
    AnalysisSubmit,
    ComparisonReceipt,
    ComparisonSubmit,
    ScopePlanReceipt,
    ScopePlanSubmit,
)
from tokenscope.monitoring.ma.ingest import connect
from tokenscope.monitoring.pipeline import file_digest, sync_directory, write_json


def seal_artifact_dir(directory: Path, artifact_kind: str, artifact_id: str) -> str:
    """Fsync all files, write SHA256 manifest.json, and return manifest SHA256."""
    files: list[dict[str, Any]] = []
    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.name != "manifest.json":
            with path.open("rb") as stream:
                os.fsync(stream.fileno())
            files.append(
                {
                    "path": str(path.relative_to(directory)),
                    "sha256": file_digest(path),
                    "bytes": path.stat().st_size,
                }
            )
    manifest_path = directory / "manifest.json"
    write_json(
        manifest_path,
        {
            "schema_version": "kv-workbench-seal-1.0.0",
            "artifact_kind": artifact_kind,
            "artifact_id": artifact_id,
            "files": files,
        },
    )
    for child in sorted((p for p in directory.rglob("*") if p.is_dir()), reverse=True):
        sync_directory(child)
    sync_directory(directory)
    return file_digest(manifest_path)


def verify_artifact_dir(directory: Path, artifact_kind: str, artifact_id: str) -> str:
    manifest_path = directory / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            manifest.get("schema_version") != "kv-workbench-seal-1.0.0"
            or manifest.get("artifact_kind") != artifact_kind
            or manifest.get("artifact_id") != artifact_id
        ):
            raise ValueError("manifest identity mismatch")
        for entry in manifest["files"]:
            target = (directory / entry["path"]).resolve(strict=True)
            if not target.is_relative_to(directory.resolve()):
                raise ValueError("path escape")
            if file_digest(target) != entry["sha256"]:
                raise ValueError("file digest mismatch")
        return file_digest(manifest_path)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise TokenScopeError(
            "RESULT_SEAL_INVALID", f"KV artifact verification failed for {artifact_id}", 409
        ) from exc


class KvWorkbenchStore:
    def __init__(self, state_root: Path, service_id: str) -> None:
        self.state_root = state_root.resolve()
        self.root = self.state_root / "kv-workbench"
        self.service_id = service_id
        self.plans_dir = self.root / "plans"
        self.analyses_dir = self.root / "analyses"
        self.comparisons_dir = self.root / "comparisons"
        self.work_dir = self.root / "work"
        for d in (
            self.root,
            self.plans_dir,
            self.analyses_dir,
            self.comparisons_dir,
            self.work_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "control.sqlite3"
        with connect(self.path) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL);
            INSERT OR IGNORE INTO metadata VALUES (1, 0);

            CREATE TABLE IF NOT EXISTS scope_plans (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                plan_id TEXT UNIQUE NOT NULL,
                submission_key TEXT UNIQUE NOT NULL,
                request_json TEXT NOT NULL,
                state TEXT NOT NULL,
                manifest_sha256 TEXT,
                result_json TEXT,
                error_code TEXT,
                error_detail TEXT
            );

            CREATE TABLE IF NOT EXISTS analyses (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT UNIQUE NOT NULL,
                submission_key TEXT UNIQUE NOT NULL,
                plan_id TEXT NOT NULL,
                request_json TEXT NOT NULL,
                state TEXT NOT NULL,
                availability TEXT NOT NULL DEFAULT 'pending',
                facts_digest TEXT,
                manifest_sha256 TEXT,
                catalog_revision INTEGER,
                completed_units INTEGER NOT NULL DEFAULT 0,
                total_units INTEGER NOT NULL DEFAULT 0,
                summary_json TEXT,
                error_code TEXT,
                error_detail TEXT
            );

            CREATE TABLE IF NOT EXISTS comparisons (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                comparison_id TEXT UNIQUE NOT NULL,
                submission_key TEXT UNIQUE NOT NULL,
                analysis_id TEXT NOT NULL,
                instance_uuid TEXT NOT NULL,
                comparison_kind TEXT NOT NULL,
                request_json TEXT NOT NULL,
                state TEXT NOT NULL,
                completed_points INTEGER NOT NULL DEFAULT 0,
                total_points INTEGER NOT NULL DEFAULT 0,
                manifest_sha256 TEXT,
                error_code TEXT,
                error_detail TEXT
            );
            PRAGMA user_version=1;
            """)

    # ---- Scope Plans ----
    def enqueue_plan(self, submit: ScopePlanSubmit) -> tuple[str, bool]:
        req_json = submit.model_dump_json()
        with connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT plan_id, request_json FROM scope_plans WHERE submission_key=?",
                (submit.submission_key,),
            ).fetchone()
            if row is not None:
                if ScopePlanSubmit.model_validate_json(row["request_json"]) != submit:
                    raise TokenScopeError(
                        "SUBMISSION_CONFLICT", "Submission key bound to different scope plan", 409
                    )
                return str(row["plan_id"]), True
            plan_id = f"kvp-{uuid4().hex[:16]}"
            db.execute(
                "INSERT INTO scope_plans(plan_id, submission_key, request_json, state) "
                "VALUES (?, ?, ?, 'queued')",
                (plan_id, submit.submission_key, req_json),
            )
            return plan_id, False

    def get_plan_row(self, plan_id: str) -> sqlite3.Row:
        with connect(self.path, readonly=True) as db:
            row = db.execute("SELECT * FROM scope_plans WHERE plan_id=?", (plan_id,)).fetchone()
        if row is None:
            raise TokenScopeError("PLAN_NOT_FOUND", f"Unknown scope plan: {plan_id}", 404)
        return cast(sqlite3.Row, row)

    def next_runnable_plan(self) -> sqlite3.Row | None:
        with connect(self.path, readonly=True) as db:
            row = db.execute(
                "SELECT * FROM scope_plans WHERE state='queued' ORDER BY seq LIMIT 1"
            ).fetchone()
        return cast(sqlite3.Row | None, row)

    def mark_plan_running(self, plan_id: str) -> None:
        with connect(self.path) as db:
            db.execute(
                "UPDATE scope_plans SET state='running' WHERE plan_id=? AND state='queued'",
                (plan_id,),
            )

    def complete_plan(self, plan_id: str, manifest_sha: str, receipt: ScopePlanReceipt) -> None:
        with connect(self.path) as db:
            db.execute(
                "UPDATE scope_plans SET state='completed', manifest_sha256=?, result_json=?, "
                "error_code=NULL, error_detail=NULL WHERE plan_id=?",
                (manifest_sha, receipt.model_dump_json(), plan_id),
            )

    def fail_plan(
        self, plan_id: str, code: str, detail: str | None = None, *, interrupted: bool = False
    ) -> None:
        with connect(self.path) as db:
            db.execute(
                "UPDATE scope_plans SET state=?, error_code=?, error_detail=? WHERE plan_id=?",
                ("interrupted" if interrupted else "failed", code, detail, plan_id),
            )

    # ---- Analyses ----
    def enqueue_analysis(self, submit: AnalysisSubmit, total_units: int) -> tuple[str, bool]:
        req_json = submit.model_dump_json()
        with connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT analysis_id, request_json FROM analyses WHERE submission_key=?",
                (submit.submission_key,),
            ).fetchone()
            if row is not None:
                if AnalysisSubmit.model_validate_json(row["request_json"]) != submit:
                    raise TokenScopeError(
                        "SUBMISSION_CONFLICT", "Submission key bound to different analysis", 409
                    )
                return str(row["analysis_id"]), True
            analysis_id = f"kva-{uuid4().hex[:16]}"
            db.execute(
                "INSERT INTO analyses("
                "analysis_id, submission_key, plan_id, request_json, state, total_units"
                ") VALUES (?, ?, ?, ?, 'queued', ?)",
                (analysis_id, submit.submission_key, submit.plan_id, req_json, total_units),
            )
            return analysis_id, False

    def get_analysis_row(self, analysis_id: str) -> sqlite3.Row:
        with connect(self.path, readonly=True) as db:
            row = db.execute(
                "SELECT * FROM analyses WHERE analysis_id=?", (analysis_id,)
            ).fetchone()
        if row is None:
            raise TokenScopeError("ANALYSIS_NOT_FOUND", f"Unknown analysis: {analysis_id}", 404)
        return cast(sqlite3.Row, row)

    def next_runnable_analysis(self) -> sqlite3.Row | None:
        with connect(self.path, readonly=True) as db:
            row = db.execute(
                "SELECT * FROM analyses WHERE state IN ('queued', 'running') ORDER BY seq LIMIT 1"
            ).fetchone()
        return cast(sqlite3.Row | None, row)

    def update_analysis_progress(
        self, analysis_id: str, completed_units: int, total_units: int
    ) -> None:
        with connect(self.path) as db:
            db.execute(
                "UPDATE analyses SET state='running', completed_units=?, total_units=? "
                "WHERE analysis_id=?",
                (completed_units, total_units, analysis_id),
            )

    def complete_analysis(
        self,
        analysis_id: str,
        *,
        availability: str,
        facts_digest: str,
        manifest_sha: str,
        summary: dict[str, Any],
        completed_units: int,
        total_units: int,
    ) -> int:
        with connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT state, catalog_revision FROM analyses WHERE analysis_id=?", (analysis_id,)
            ).fetchone()
            if row and row["state"] == "completed" and row["catalog_revision"] is not None:
                return int(row["catalog_revision"])
            db.execute("UPDATE metadata SET revision = revision + 1 WHERE id=1")
            rev = int(db.execute("SELECT revision FROM metadata WHERE id=1").fetchone()[0])
            db.execute(
                """UPDATE analyses
                   SET state='completed', availability=?, facts_digest=?, manifest_sha256=?,
                       catalog_revision=?, completed_units=?, total_units=?, summary_json=?,
                       error_code=NULL, error_detail=NULL
                   WHERE analysis_id=?""",
                (
                    availability,
                    facts_digest,
                    manifest_sha,
                    rev,
                    completed_units,
                    total_units,
                    json.dumps(summary, ensure_ascii=False),
                    analysis_id,
                ),
            )
            return rev

    def fail_analysis(
        self, analysis_id: str, code: str, detail: str | None = None, *, interrupted: bool = False
    ) -> None:
        with connect(self.path) as db:
            db.execute(
                "UPDATE analyses SET state=?, availability='failed', error_code=?, error_detail=? "
                "WHERE analysis_id=?",
                ("interrupted" if interrupted else "failed", code, detail, analysis_id),
            )

    def analysis_receipt(self, analysis_id: str, *, reused: bool = False) -> AnalysisReceipt:
        row = self.get_analysis_row(analysis_id)
        summary = json.loads(row["summary_json"]) if row["summary_json"] else {}
        return AnalysisReceipt(
            service_instance_id=self.service_id,
            analysis_id=row["analysis_id"],
            submission_key=row["submission_key"],
            plan_id=row["plan_id"],
            reused=reused,
            state=row["state"],
            availability=row["availability"],
            facts_digest=row["facts_digest"],
            manifest_sha256=row["manifest_sha256"],
            catalog_revision=str(row["catalog_revision"])
            if row["catalog_revision"] is not None
            else None,
            selected_uuids=summary.get("selected_uuids", []),
            completed_units=str(row["completed_units"]),
            total_units=str(row["total_units"]),
            error_code=row["error_code"],
            error_detail=row["error_detail"],
        )

    # ---- Comparisons ----
    def enqueue_comparison(self, submit: ComparisonSubmit, total_points: int) -> tuple[str, bool]:
        req_json = submit.model_dump_json()
        with connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT comparison_id, request_json FROM comparisons WHERE submission_key=?",
                (submit.submission_key,),
            ).fetchone()
            if row is not None:
                if ComparisonSubmit.model_validate_json(row["request_json"]) != submit:
                    raise TokenScopeError(
                        "SUBMISSION_CONFLICT", "Submission key bound to different comparison", 409
                    )
                return str(row["comparison_id"]), True
            comp_id = f"kvc-{uuid4().hex[:16]}"
            db.execute(
                """INSERT INTO comparisons(comparison_id, submission_key, analysis_id,
                   instance_uuid, comparison_kind, request_json, state, total_points)
                   VALUES (?, ?, ?, ?, ?, ?, 'queued', ?)""",
                (
                    comp_id,
                    submit.submission_key,
                    submit.analysis_id,
                    submit.instance_uuid,
                    submit.comparison_kind,
                    req_json,
                    total_points,
                ),
            )
            return comp_id, False

    def get_comparison_row(self, comparison_id: str) -> sqlite3.Row:
        with connect(self.path, readonly=True) as db:
            row = db.execute(
                "SELECT * FROM comparisons WHERE comparison_id=?", (comparison_id,)
            ).fetchone()
        if row is None:
            raise TokenScopeError(
                "COMPARISON_NOT_FOUND", f"Unknown comparison: {comparison_id}", 404
            )
        return cast(sqlite3.Row, row)

    def latest_completed_comparison_id(
        self,
        analysis_id: str,
        instance_uuid: str,
        comparison_kind: str,
    ) -> str | None:
        with connect(self.path, readonly=True) as db:
            row = db.execute(
                "SELECT comparison_id FROM comparisons "
                "WHERE analysis_id=? AND instance_uuid=? AND comparison_kind=? AND state='completed' "
                "ORDER BY seq DESC LIMIT 1",
                (analysis_id, instance_uuid, comparison_kind),
            ).fetchone()
        return str(row["comparison_id"]) if row is not None else None

    def next_runnable_comparison(self) -> sqlite3.Row | None:
        with connect(self.path, readonly=True) as db:
            row = db.execute(
                "SELECT * FROM comparisons WHERE state IN ('queued', 'running') "
                "ORDER BY seq LIMIT 1"
            ).fetchone()
        return cast(sqlite3.Row | None, row)

    def update_comparison_progress(self, comparison_id: str, completed_points: int) -> None:
        with connect(self.path) as db:
            db.execute(
                "UPDATE comparisons SET state='running', completed_points=? WHERE comparison_id=?",
                (completed_points, comparison_id),
            )

    def complete_comparison(
        self, comparison_id: str, manifest_sha: str, completed_points: int
    ) -> None:
        with connect(self.path) as db:
            db.execute(
                "UPDATE comparisons SET state='completed', completed_points=?, manifest_sha256=?, "
                "error_code=NULL, error_detail=NULL WHERE comparison_id=?",
                (completed_points, manifest_sha, comparison_id),
            )

    def fail_comparison(
        self, comparison_id: str, code: str, detail: str | None = None, *, interrupted: bool = False
    ) -> None:
        with connect(self.path) as db:
            db.execute(
                "UPDATE comparisons SET state=?, error_code=?, error_detail=? "
                "WHERE comparison_id=?",
                ("interrupted" if interrupted else "failed", code, detail, comparison_id),
            )

    def comparison_receipt(self, comparison_id: str, *, reused: bool = False) -> ComparisonReceipt:
        row = self.get_comparison_row(comparison_id)
        return ComparisonReceipt(
            service_instance_id=self.service_id,
            comparison_id=row["comparison_id"],
            submission_key=row["submission_key"],
            analysis_id=row["analysis_id"],
            instance_uuid=row["instance_uuid"],
            comparison_kind=row["comparison_kind"],
            reused=reused,
            state=row["state"],
            completed_points=str(row["completed_points"]),
            total_points=str(row["total_points"]),
            manifest_sha256=row["manifest_sha256"],
            error_code=row["error_code"],
            error_detail=row["error_detail"],
        )
