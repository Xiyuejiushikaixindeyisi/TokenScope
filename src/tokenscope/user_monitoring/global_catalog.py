"""Publish-time global default-group side projection for exact cross-service ranking (B1)."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tokenscope.errors import TokenScopeError
from tokenscope.user_monitoring.contracts import RankRow
from tokenscope.user_monitoring.discovery import Discovery
from tokenscope.user_monitoring.global_contracts import (
    GLOBAL_SORT_FIELDS,
    GlobalCatalogCoverage,
    GlobalRankingPage,
    GlobalRankQuery,
    GlobalRankRow,
    ServiceCoverageSummary,
    evaluate_long_low,
)
from tokenscope.user_monitoring.ranking import compare
from tokenscope.user_monitoring.service import UserRunService

SCHEMA_VERSION = 1


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f") + "000Z"


class GlobalCatalogService:
    """Side-effect-free GET reads over global_catalog.sqlite3; writes only on publish/backfill."""

    def __init__(self, user: UserRunService) -> None:
        self.user = user
        self.discovery = Discovery(user)
        self.path: Path = user.root / "global_catalog.sqlite3"
        self._initialize()

    def _initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA_VERSION):
                raise TokenScopeError(
                    "STORAGE_UNAVAILABLE", "Unsupported global catalog schema", 503
                )
            db.executescript("""
                CREATE TABLE IF NOT EXISTS catalog_meta (
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    catalog_revision INTEGER NOT NULL,
                    initialized INTEGER NOT NULL,
                    degraded_runs INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS published_runs (
                    user_run_id TEXT PRIMARY KEY,
                    base_run_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    common_name TEXT NOT NULL,
                    index_revision TEXT NOT NULL,
                    registration_order INTEGER NOT NULL,
                    state TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS run_groups (
                    user_run_id TEXT NOT NULL,
                    appid TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    common_name TEXT NOT NULL,
                    registration_order INTEGER NOT NULL,
                    PRIMARY KEY(user_run_id, appid)
                );
                CREATE INDEX IF NOT EXISTS idx_run_groups_scope
                    ON run_groups(appid, model_id, common_name);
                CREATE TABLE IF NOT EXISTS global_default_groups (
                    appid TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    common_name TEXT NOT NULL,
                    width INTEGER NOT NULL,
                    user_run_id TEXT NOT NULL,
                    registration_order INTEGER NOT NULL,
                    mean_input_tokens TEXT,
                    request_count TEXT NOT NULL,
                    ideal_hit_rate TEXT,
                    total_ideal_compute_tokens TEXT NOT NULL,
                    typical_ideal_compute_tokens TEXT NOT NULL,
                    long_low_recommended INTEGER NOT NULL,
                    payload TEXT NOT NULL,
                    PRIMARY KEY(appid, model_id, common_name, width)
                );
                CREATE INDEX IF NOT EXISTS idx_gdg_width_service
                    ON global_default_groups(width, common_name, model_id);
                CREATE INDEX IF NOT EXISTS idx_gdg_width_rec
                    ON global_default_groups(width, long_low_recommended);
            """)
            existing = db.execute("SELECT 1 FROM catalog_meta WHERE id=1").fetchone()
            if existing is None:
                # Fresh empty state starts ready; pre-existing published runs need explicit backfill.
                has_prior = False
                with self.user.store.connect(readonly=True) as udb:
                    has_prior = (
                        udb.execute(
                            "SELECT 1 FROM runs WHERE state IN ('ready','empty') LIMIT 1"
                        ).fetchone()
                        is not None
                    )
                db.execute(
                    "INSERT INTO catalog_meta VALUES (1, 0, ?, 0, ?)",
                    (0 if has_prior else 1, _utc_now()),
                )
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def _connect(self, *, readonly: bool = False) -> Iterator[sqlite3.Connection]:
        uri = self.path.as_uri() + ("?mode=ro" if readonly else "?mode=rw")
        db = sqlite3.connect(uri, uri=True, timeout=30) if (readonly or self.path.exists()) else sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def is_initialized(self) -> bool:
        with self._connect(readonly=True) as db:
            row = db.execute("SELECT initialized FROM catalog_meta WHERE id=1").fetchone()
            return bool(row and row["initialized"])

    def _load_run_rows(
        self, run_row: dict[str, Any]
    ) -> tuple[Any, dict[int, list[RankRow]]]:
        run_id = run_row["id"]
        revision = run_row["revision"]
        with self.user.index(run_id, revision) as idb:
            meta = json.loads(idb.execute("SELECT payload FROM metadata").fetchone()[0])
            source = self.discovery.source(run_id, revision, meta)
            by_width: dict[int, list[RankRow]] = {1000: [], 2000: [], 5000: []}
            for w in (1000, 2000, 5000):
                for g in idb.execute(
                    "SELECT payload FROM groups WHERE width=? ORDER BY appid", (w,)
                ):
                    by_width[w].append(RankRow.model_validate_json(g[0]))
        return source, by_width

    def publish_run(self, user_run_id: str) -> int:
        """Atomically incorporate one newly published user run into global_catalog.sqlite3."""
        with self.user.store.connect(readonly=True) as udb:
            row = udb.execute(
                "SELECT rowid AS registration_order,* FROM runs WHERE id=?", (user_run_id,)
            ).fetchone()
        if row is None or row["state"] not in ("ready", "empty"):
            return self.revision()
        run_dict = dict(row)
        reg_order = int(run_dict["registration_order"])

        if run_dict["state"] == "empty":
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "INSERT OR REPLACE INTO published_runs VALUES (?,?,?,?,?,?,?)",
                    (
                        user_run_id,
                        run_dict["base_id"],
                        run_dict["model_id"],
                        run_dict["common_name"],
                        run_dict["revision"] or "",
                        reg_order,
                        "empty",
                    ),
                )
                rev = db.execute("SELECT catalog_revision FROM catalog_meta WHERE id=1").fetchone()[0] + 1
                db.execute(
                    "UPDATE catalog_meta SET catalog_revision=?,initialized=1,updated_at=? WHERE id=1",
                    (rev, _utc_now()),
                )
                return int(rev)

        source, by_width = self._load_run_rows(run_dict)
        model_id = run_dict["model_id"]
        common_name = run_dict["common_name"]

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT OR REPLACE INTO published_runs VALUES (?,?,?,?,?,?,?)",
                (
                    user_run_id,
                    run_dict["base_id"],
                    model_id,
                    common_name,
                    run_dict["revision"],
                    reg_order,
                    "ready",
                ),
            )
            appids = [r.appid for r in by_width[5000]]
            for appid in appids:
                db.execute(
                    "INSERT OR REPLACE INTO run_groups VALUES (?,?,?,?,?)",
                    (user_run_id, appid, model_id, common_name, reg_order),
                )
            for width, rank_rows in by_width.items():
                for rr in rank_rows:
                    appid = rr.appid
                    hist_count = db.execute(
                        "SELECT count(*) FROM run_groups WHERE appid=? AND model_id=? AND common_name=?",
                        (appid, model_id, common_name),
                    ).fetchone()[0]
                    current = db.execute(
                        "SELECT registration_order,payload FROM global_default_groups "
                        "WHERE appid=? AND model_id=? AND common_name=? AND width=?",
                        (appid, model_id, common_name, width),
                    ).fetchone()
                    if current is not None and int(current["registration_order"]) > reg_order:
                        # Older registration never replaces a newer default; only update history count.
                        existing_obj = json.loads(current["payload"])
                        existing_obj["history_run_count"] = str(hist_count)
                        db.execute(
                            "UPDATE global_default_groups SET payload=? "
                            "WHERE appid=? AND model_id=? AND common_name=? AND width=?",
                            (json.dumps(existing_obj, ensure_ascii=False), appid, model_id, common_name, width),
                        )
                        continue
                    n = int(rr.request_count)
                    p = int(rr.total_prompt_tokens)
                    h = int(rr.total_ideal_cached_tokens)
                    rec = evaluate_long_low(n, p, h)
                    row_dto = GlobalRankRow(
                        source=source,
                        appid=appid,
                        registration_order=str(reg_order),
                        is_default=True,
                        history_run_count=str(hist_count),
                        request_count=rr.request_count,
                        total_prompt_tokens=rr.total_prompt_tokens,
                        total_ideal_cached_tokens=rr.total_ideal_cached_tokens,
                        total_ideal_compute_tokens=rr.total_ideal_compute_tokens,
                        mean_input_tokens={"numerator": str(p), "denominator": str(n)} if n else None,
                        ideal_hit_rate=rr.ideal_hit_rate,
                        ideal_hit_rate_exact={"numerator": str(h), "denominator": str(p)} if p else None,
                        prompt_p90=rr.prompt_p90,
                        typical_compute_tokens=rr.typical_compute_tokens,
                        representative_bin=rr.representative_bin,
                        tie_count=rr.tie_count,
                        long_low_recommendation=rec,
                    )
                    db.execute(
                        """INSERT OR REPLACE INTO global_default_groups VALUES
                        (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            appid,
                            model_id,
                            common_name,
                            width,
                            user_run_id,
                            reg_order,
                            f"{p}/{n}" if n else None,
                            str(n),
                            f"{h}/{p}" if p else None,
                            rr.total_ideal_compute_tokens,
                            f"{rr.typical_compute_tokens.numerator}/{rr.typical_compute_tokens.denominator}",
                            int(rec["recommended"]),
                            row_dto.model_dump_json(),
                        ),
                    )
            rev = db.execute("SELECT catalog_revision FROM catalog_meta WHERE id=1").fetchone()[0] + 1
            db.execute(
                "UPDATE catalog_meta SET catalog_revision=?,initialized=1,updated_at=? WHERE id=1",
                (rev, _utc_now()),
            )
            return int(rev)

    def rebuild(self) -> int:
        """Explicit background/maintenance backfill from sealed user indexes; never called by GET."""
        with self.user.store.connect(readonly=True) as udb:
            runs = [
                dict(r)
                for r in udb.execute(
                    "SELECT rowid AS registration_order,* FROM runs "
                    "WHERE state IN ('ready','empty') ORDER BY rowid ASC"
                )
            ]
        degraded = 0
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            prev_rev = db.execute("SELECT catalog_revision FROM catalog_meta WHERE id=1").fetchone()[0]
            db.execute("DELETE FROM published_runs")
            db.execute("DELETE FROM run_groups")
            db.execute("DELETE FROM global_default_groups")
            db.execute(
                "UPDATE catalog_meta SET degraded_runs=0,updated_at=? WHERE id=1",
                (_utc_now(),),
            )
        for r in runs:
            try:
                self.publish_run(r["id"])
            except TokenScopeError:
                degraded += 1
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur_rev = db.execute("SELECT catalog_revision FROM catalog_meta WHERE id=1").fetchone()[0]
            next_rev = max(cur_rev, prev_rev) + 1
            db.execute(
                "UPDATE catalog_meta SET catalog_revision=?,initialized=1,degraded_runs=?,updated_at=? WHERE id=1",
                (next_rev, degraded, _utc_now()),
            )
            return int(next_rev)

    def revision(self) -> int:
        with self._connect(readonly=True) as db:
            row = db.execute("SELECT catalog_revision FROM catalog_meta WHERE id=1").fetchone()
            return int(row[0]) if row else 0

    def _coverage(self, db: sqlite3.Connection, degraded: int) -> GlobalCatalogCoverage:
        published_user_runs = db.execute("SELECT count(*) FROM published_runs").fetchone()[0]
        default_group_count = db.execute(
            "SELECT count(*) FROM global_default_groups WHERE width=5000"
        ).fetchone()[0]
        services = [
            ServiceCoverageSummary(
                common_name=row["common_name"],
                model_id=row["model_id"],
                default_group_count=str(row["cnt"]),
            )
            for row in db.execute(
                "SELECT common_name,model_id,count(*) AS cnt FROM global_default_groups "
                "WHERE width=5000 GROUP BY common_name,model_id ORDER BY common_name,model_id"
            )
        ]
        # Count completed base runs not bound to any user_v2 run (lightweight SQL, no file hashing).
        with self.user.store.connect(readonly=True) as udb:
            bound_ids = {
                row[0]
                for row in udb.execute("SELECT base_id FROM runs WHERE base_id IS NOT NULL")
            }
            pending_user = udb.execute(
                "SELECT count(*) FROM runs WHERE state IN ('accepted','base_pending','indexing')"
            ).fetchone()[0]
        with self.user.base.control.connect() as bdb:
            completed_base = {
                row[0]
                for row in bdb.execute(
                    "SELECT run_id FROM analysis_runs WHERE status='completed'"
                )
            }
        unbound = len(completed_base - bound_ids)
        corrupted_or_pending = degraded + pending_user
        return GlobalCatalogCoverage(
            status="partial_degraded" if degraded > 0 else "complete",
            published_user_runs=str(published_user_runs),
            default_group_count=str(default_group_count),
            unbound_base_runs_count=str(unbound),
            corrupted_or_pending_runs_count=str(corrupted_or_pending),
            available_services=services,
        )

    def query(self, q: GlobalRankQuery) -> GlobalRankingPage:
        """Strictly read-only global filter + EXACT rational sort + pagination."""
        if int(q.offset) > 0 and q.catalog_revision is None:
            raise TokenScopeError(
                "CATALOG_REVISION_CONFLICT",
                "Subsequent pages require catalog_revision",
                409,
            )
        with self._connect(readonly=True) as db:
            meta = db.execute(
                "SELECT catalog_revision,initialized,degraded_runs FROM catalog_meta WHERE id=1"
            ).fetchone()
            if meta is None or not meta["initialized"]:
                raise TokenScopeError(
                    "GLOBAL_CATALOG_NOT_READY",
                    "Global catalog backfill has not completed",
                    503,
                )
            current_rev = str(meta["catalog_revision"])
            if q.catalog_revision is not None and q.catalog_revision != current_rev:
                raise TokenScopeError(
                    "CATALOG_REVISION_CONFLICT",
                    "Global catalog revision changed; reload from first page",
                    409,
                )
            db.create_collation("EXACT", compare)
            where = ["width=?"]
            params: list[Any] = [q.bin_width]
            if q.appid_contains is not None:
                where.append("instr(appid,?)>0")
                params.append(q.appid_contains)
            if q.common_name is not None:
                where.append("common_name=?")
                params.append(q.common_name)
            if q.model_id is not None:
                where.append("model_id=?")
                params.append(q.model_id)
            if q.long_low_recommended_only:
                where.append("long_low_recommended=1")
            for name in GLOBAL_SORT_FIELDS:
                for suffix, op in (("min", ">="), ("max", "<=")):
                    bound = getattr(q, name + "_" + suffix)
                    if bound is not None:
                        where.append(f"{name} IS NOT NULL AND {name} COLLATE EXACT {op} ?")
                        params.append(bound)
            condition = " AND ".join(where)
            total = db.execute(
                "SELECT count(*) FROM global_default_groups WHERE " + condition, params
            ).fetchone()[0]
            sql = (
                "SELECT payload FROM global_default_groups WHERE "
                + condition
                + f" ORDER BY {q.sort} IS NULL ASC, {q.sort} COLLATE EXACT {q.direction}, "
                + "appid COLLATE BINARY ASC, model_id COLLATE BINARY ASC, "
                + "common_name COLLATE BINARY ASC, user_run_id COLLATE BINARY ASC "
                + "LIMIT ? OFFSET ?"
            )
            records = db.execute(sql, (*params, q.limit, int(q.offset))).fetchall()
            rows = [GlobalRankRow.model_validate_json(r[0]) for r in records]
            coverage = self._coverage(db, int(meta["degraded_runs"]))
        end = int(q.offset) + len(rows)
        return GlobalRankingPage(
            service_instance_id=self.user.service_id,
            catalog_revision=current_rev,
            bin_width=q.bin_width,
            sort=q.sort,
            direction=q.direction,
            total=str(total),
            next_offset=str(end) if end < total else None,
            coverage=coverage,
            rows=rows,
        )
