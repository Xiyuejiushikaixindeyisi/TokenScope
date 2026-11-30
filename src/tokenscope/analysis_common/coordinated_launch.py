"""Transactional same-source coordinated launch for diagnostics v3.1 (B3 / D1 P3)."""

import hashlib
import sqlite3
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tokenscope.analysis_common.contracts import Contract, SourceSelection, canonical_metadata
from tokenscope.analysis_common.contracts_v3 import PreparationRequest3
from tokenscope.analysis_common.diagnostic_store_v3 import DiagnosticStore3
from tokenscope.analysis_common.preparation_store import PreparationStore
from tokenscope.errors import TokenScopeError
from tokenscope.monitoring.pipeline import file_digest
from tokenscope.monitoring.service import MonitoringService
from tokenscope.user_monitoring.service import UserRunService

COORDINATED_LAUNCH_VERSION: Literal["diagnostics-launch-3.1"] = "diagnostics-launch-3.1"
SAMPLING_STRATEGY_VERSION = "diagnostics-sampling-3.1"
DIAGNOSTIC_ALGO_VERSION = "clock-v3.1"
POLICY_PROFILE_CLASS = "automatic_v31"


class CoordinatedLaunchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    submission_key: str = Field(min_length=1, max_length=128)
    source: SourceSelection
    direction: Literal["low_hit"] = "low_hit"
    discovery_mode: Literal["automatic"] = "automatic"
    mode: Literal["reuse_or_create", "retry"] = "reuse_or_create"
    previous_attempt_id: str | None = Field(default=None, pattern=r"^launch-[0-9a-f]{32}$")

    @model_validator(mode="after")
    def validate_pinned_source(self) -> "CoordinatedLaunchRequest":
        if self.source.source_kind == "user_v2" and not self.source.expected_index_revision:
            raise ValueError("user_v2 coordinated launch requires expected_index_revision")
        if self.previous_attempt_id is not None and self.mode != "retry":
            raise ValueError("previous_attempt_id is only allowed when mode=retry")
        return self


class CoordinatedLaunchReceipt(Contract):
    version: Literal["diagnostics-launch-3.1"] = COORDINATED_LAUNCH_VERSION
    service_instance_id: str
    launch_id: str = Field(pattern=r"^launch-[0-9a-f]{32}$")
    reuse_key: str = Field(pattern=r"^reuse:[0-9a-f]{64}$")
    launch_status: Literal["created", "reused_active", "reused_completed", "existing_terminal"]
    attempt_number: str = Field(pattern=r"^[1-9][0-9]*$")
    parent_attempt_id: str | None = Field(default=None, pattern=r"^launch-[0-9a-f]{32}$")
    overall_state: Literal[
        "queued", "preparing", "diagnosing", "completed", "stopped", "failed", "interrupted"
    ]
    preparation_id: str = Field(pattern=r"^prep-[0-9a-f]{32}$")
    preparation_state: Literal[
        "queued", "running", "completed", "stopped", "failed", "interrupted"
    ]
    task_id: str | None = Field(default=None, pattern=r"^diag-[0-9a-f]{32}$")
    diagnosis_state: (
        Literal["queued", "running", "completed", "stopped", "failed", "interrupted"] | None
    ) = None
    reason_code: str | None = None
    report_ready: bool = False
    report_url: str | None = None
    partial_results_readable: bool = False
    retry_allowed: bool = False
    stop_diagnostics: dict[str, Any] | None = None


class CoordinatedLaunchStore:
    """Atomic reuse_key + submission_key coordination backed by preparations.sqlite3."""

    def __init__(
        self,
        preparations: PreparationStore,
        diagnoses: DiagnosticStore3,
        instance_id: str,
        *,
        base: MonitoringService | None = None,
        user: UserRunService | None = None,
    ) -> None:
        self.preparations = preparations
        self.diagnoses = diagnoses
        self.instance_id = instance_id
        self.base = base
        self.user = user
        with preparations.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS coordinated_launches (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    launch_id TEXT UNIQUE NOT NULL,
                    submission_key TEXT UNIQUE NOT NULL,
                    reuse_key TEXT NOT NULL,
                    intent_digest TEXT NOT NULL,
                    attempt_number INTEGER NOT NULL,
                    parent_attempt_id TEXT,
                    preparation_id TEXT NOT NULL,
                    task_id TEXT,
                    request_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_cl_reuse ON coordinated_launches(reuse_key, seq DESC);
                CREATE INDEX IF NOT EXISTS idx_cl_prep ON coordinated_launches(preparation_id);
            """)

    def _pin_source_identity(self, source: SourceSelection) -> tuple[str, str | None, str]:
        """Verify source is readable & pinned without heavy hashing; return (base_run_id, rev, manifest_sha)."""
        base_id = source.base_run_id
        rev = source.expected_index_revision
        if source.source_kind == "user_v2":
            if self.user is None or source.user_run_id is None:
                raise TokenScopeError("USER_SOURCE_UNAVAILABLE", "User source unavailable", 503)
            rec = self.user.receipt(source.user_run_id)
            if rec.state.value not in ("ready", "empty"):
                raise TokenScopeError("RESULT_NOT_READY", "User source is not published", 409)
            if rec.index_revision != rev:
                raise TokenScopeError(
                    "INDEX_REVISION_CONFLICT", "Pinned user index revision differs", 409
                )
            base_id = rec.base_run_id
        if base_id is None:
            raise TokenScopeError("SOURCE_UNAVAILABLE", "Base source unavailable", 503)
        if self.base is None:
            manifest_sha = "0" * 64
        else:
            self.base.control.result(base_id)
            manifest_path = (self.base.state_root / "runs" / base_id / "manifest.json").resolve()
            if not manifest_path.is_file():
                raise TokenScopeError("SOURCE_UNAVAILABLE", "Source manifest unavailable", 409)
            manifest_sha = file_digest(manifest_path)
        return base_id, rev, manifest_sha

    def compute_reuse_key(self, request: CoordinatedLaunchRequest) -> str:
        base_id, rev, manifest_sha = self._pin_source_identity(request.source)
        payload = {
            "service_instance_id": self.instance_id,
            "source_kind": request.source.source_kind,
            "base_run_id": base_id,
            "user_run_id": request.source.user_run_id,
            "index_revision": rev,
            "manifest_sha256": manifest_sha,
            "appid": request.source.appid,
            "window": request.source.window.model_dump(mode="json") if request.source.window else None,
            "direction": request.direction,
            "discovery_mode": request.discovery_mode,
            "sampling_version": SAMPLING_STRATEGY_VERSION,
            "diagnostic_algorithm_version": DIAGNOSTIC_ALGO_VERSION,
            "policy_profile_class": POLICY_PROFILE_CLASS,
        }
        return "reuse:" + hashlib.sha256(canonical_metadata(payload)).hexdigest()

    def _build_receipt(
        self,
        row: sqlite3.Row,
        *,
        launch_status: Literal["created", "reused_active", "reused_completed", "existing_terminal"],
    ) -> CoordinatedLaunchReceipt:
        prep_id = str(row["preparation_id"])
        prep_exec = self.preparations.execution(prep_id)
        prep_state = prep_exec.state
        task_id: str | None = row["task_id"]
        diag_state = None
        reason_code = prep_exec.reason_code
        stop_diag = (
            prep_exec.telemetry.get("stop_diagnostics")
            if isinstance(prep_exec.telemetry, dict)
            else None
        )
        report_ready = False
        report_url = None
        partial_readable = False

        if task_id is not None:
            diag_exec = self.diagnoses.execution(task_id)
            diag_state = diag_exec.state
            if diag_exec.reason_code is not None:
                reason_code = diag_exec.reason_code
            if isinstance(diag_exec.telemetry, dict) and diag_exec.telemetry.get("stop_diagnostics"):
                stop_diag = diag_exec.telemetry["stop_diagnostics"]
            has_report = any(c.kind == "report" for c in diag_exec.checkpoints)
            if has_report:
                report_ready = True
                report_url = f"/diagnostics/v3/tasks/{task_id}/report"
                partial_readable = diag_state in ("stopped", "failed", "interrupted")

        if prep_state == "queued":
            overall: Literal[
                "queued", "preparing", "diagnosing", "completed", "stopped", "failed", "interrupted"
            ] = "queued"
        elif prep_state == "running":
            overall = "preparing"
        elif prep_state in ("stopped", "failed", "interrupted"):
            overall = prep_state
        else:
            # Preparation completed
            if task_id is None:
                overall = "diagnosing"
            elif diag_state in ("queued", "running"):
                overall = "diagnosing"
            elif diag_state == "completed":
                overall = "completed"
            elif diag_state in ("stopped", "failed", "interrupted"):
                overall = diag_state
            else:
                overall = "diagnosing"

        retry_allowed = overall in ("stopped", "failed", "interrupted")
        return CoordinatedLaunchReceipt(
            service_instance_id=self.instance_id,
            launch_id=str(row["launch_id"]),
            reuse_key=str(row["reuse_key"]),
            launch_status=launch_status,
            attempt_number=str(row["attempt_number"]),
            parent_attempt_id=row["parent_attempt_id"],
            overall_state=overall,
            preparation_id=prep_id,
            preparation_state=prep_state,
            task_id=task_id,
            diagnosis_state=diag_state,
            reason_code=reason_code,
            report_ready=report_ready,
            report_url=report_url,
            partial_results_readable=partial_readable,
            retry_allowed=retry_allowed,
            stop_diagnostics=stop_diag,
        )

    def launch(self, request: CoordinatedLaunchRequest) -> tuple[CoordinatedLaunchReceipt, int]:
        """Atomically reuse active/completed launch, report existing terminal, or create new attempt."""
        reuse_key = self.compute_reuse_key(request)
        intent_digest = hashlib.sha256(
            canonical_metadata(request.model_dump(exclude={"submission_key"}))
        ).hexdigest()

        with self.preparations.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            by_key = db.execute(
                "SELECT * FROM coordinated_launches WHERE submission_key=?",
                (request.submission_key,),
            ).fetchone()
            if by_key is not None:
                if by_key["intent_digest"] != intent_digest:
                    raise TokenScopeError(
                        "SUBMISSION_CONFLICT", "Submission key has another launch intent", 409
                    )
                rec = self._build_receipt(by_key, launch_status="reused_active")
                status: Literal["created", "reused_active", "reused_completed", "existing_terminal"] = (
                    "reused_completed"
                    if rec.overall_state == "completed"
                    else "existing_terminal"
                    if rec.overall_state in ("stopped", "failed", "interrupted")
                    else "reused_active"
                )
                return rec.model_copy(update={"launch_status": status}), 200

            latest = db.execute(
                "SELECT * FROM coordinated_launches WHERE reuse_key=? ORDER BY seq DESC LIMIT 1",
                (reuse_key,),
            ).fetchone()

            if latest is not None and request.mode == "reuse_or_create":
                current = self._build_receipt(latest, launch_status="reused_active")
                if current.overall_state in ("queued", "preparing", "diagnosing"):
                    return current.model_copy(update={"launch_status": "reused_active"}), 200
                if current.overall_state == "completed":
                    return current.model_copy(update={"launch_status": "reused_completed"}), 200
                # Terminal failure/stopped/interrupted: report without silent rerun or permanent lock.
                return current.model_copy(update={"launch_status": "existing_terminal"}), 200

            attempt_number = (int(latest["attempt_number"]) + 1) if latest is not None else 1
            parent_attempt = (
                request.previous_attempt_id
                if request.previous_attempt_id is not None
                else (str(latest["launch_id"]) if latest is not None else None)
            )
            launch_id = "launch-" + uuid4().hex
            prep_sub_key = f"cl-prep:{launch_id}"
            prep_req = PreparationRequest3(
                submission_key=prep_sub_key,
                source=request.source,
                direction=request.direction,
                discovery_mode=request.discovery_mode,
            )
            # Inline insert into preparations + executions inside the same BEGIN IMMEDIATE transaction!
            from tokenscope.analysis_common.contracts_v3 import PreparationReceipt3
            from tokenscope.analysis_common.execution_v3 import Execution3

            prep_id = "prep-" + uuid4().hex
            prep_receipt = PreparationReceipt3(
                preparation_id=prep_id, state="queued", intent_digest=prep_req.intent_digest
            )
            prep_exec = Execution3(task_id=prep_id, state="queued", phase="preparation")
            db.execute(
                "INSERT INTO preparations VALUES (?,?,?,?,?)",
                (
                    prep_id,
                    prep_sub_key,
                    prep_req.model_dump_json(),
                    prep_req.intent_digest,
                    prep_receipt.model_dump_json(),
                ),
            )
            db.execute(
                "INSERT INTO executions VALUES (?,?,?)",
                (prep_id, "queued", prep_exec.model_dump_json()),
            )
            db.execute(
                """INSERT INTO coordinated_launches
                (launch_id,submission_key,reuse_key,intent_digest,attempt_number,
                 parent_attempt_id,preparation_id,task_id,request_json)
                VALUES (?,?,?,?,?,?,?,NULL,?)""",
                (
                    launch_id,
                    request.submission_key,
                    reuse_key,
                    intent_digest,
                    attempt_number,
                    parent_attempt,
                    prep_id,
                    request.model_dump_json(),
                ),
            )
            created = db.execute(
                "SELECT * FROM coordinated_launches WHERE launch_id=?", (launch_id,)
            ).fetchone()
        return self._build_receipt(created, launch_status="created"), 202

    def get(self, launch_id: str) -> CoordinatedLaunchReceipt:
        with self.preparations.connect() as db:
            row = db.execute(
                "SELECT * FROM coordinated_launches WHERE launch_id=?", (launch_id,)
            ).fetchone()
        if row is None:
            raise TokenScopeError("LAUNCH_NOT_FOUND", "Unknown coordinated launch", 404)
        rec = self._build_receipt(row, launch_status="reused_active")
        status: Literal["created", "reused_active", "reused_completed", "existing_terminal"] = (
            "reused_completed"
            if rec.overall_state == "completed"
            else "existing_terminal"
            if rec.overall_state in ("stopped", "failed", "interrupted")
            else "reused_active"
        )
        return rec.model_copy(update={"launch_status": status})

    def lookup_by_reuse_key(self, reuse_key: str) -> CoordinatedLaunchReceipt | None:
        with self.preparations.connect() as db:
            row = db.execute(
                "SELECT * FROM coordinated_launches WHERE reuse_key=? ORDER BY seq DESC LIMIT 1",
                (reuse_key,),
            ).fetchone()
        if row is None:
            return None
        return self.get(str(row["launch_id"]))

    def chain_diagnosis_after_preparation(self, preparation_id: str) -> str | None:
        """Called by worker once a coordinated preparation completes; atomically enqueues diagnosis."""
        with self.preparations.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT launch_id,task_id FROM coordinated_launches WHERE preparation_id=?",
                (preparation_id,),
            ).fetchone()
            if row is None or row["task_id"] is not None:
                return str(row["task_id"]) if row and row["task_id"] else None
            launch_id = str(row["launch_id"])
            diag_sub_key = f"cl-diag:{launch_id}"
            from tokenscope.analysis_common.execution_v3 import Execution3

            task_id = "diag-" + uuid4().hex
            value = Execution3(task_id=task_id, state="queued", phase="diagnosis")
            db.execute(
                "INSERT INTO diagnoses VALUES (?,?,?,?,?)",
                (task_id, diag_sub_key, preparation_id, "queued", value.model_dump_json()),
            )
            db.execute(
                "UPDATE coordinated_launches SET task_id=? WHERE launch_id=?",
                (task_id, launch_id),
            )
            return task_id
