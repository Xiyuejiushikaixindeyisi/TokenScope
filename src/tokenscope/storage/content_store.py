"""Content-addressed input deduplication and BodyResolver abstraction (B2a / D1 P6)."""

import errno
import hashlib
import os
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from tokenscope.errors import TokenScopeError
from tokenscope.paths import InputRoot


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@dataclass(frozen=True)
class BodyMeta:
    source_record_index: int
    raw_sha256: str
    effective_sha256: str
    effective_utf8_bytes: int
    json_nodes: int | None
    json_depth: int | None


class BodyResolver(Protocol):
    """Unified read-only body access shared by views, explain, diagnostics and KV workbench."""

    def resolve_body_meta(self, source_record_index: int) -> BodyMeta: ...

    def read_effective_body(self, source_record_index: int, max_bytes: int) -> str: ...

    def stream_effective_body(
        self, source_record_index: int, chunk_bytes: int = 65536
    ) -> Iterator[bytes]: ...


class LegacySqliteBodyResolver:
    """Adapter over inline request_records.request_input in requests.sqlite3 (V4.1 & B2a)."""

    def __init__(self, sqlite_path: Path) -> None:
        self.sqlite_path = sqlite_path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(
            self.sqlite_path.as_uri() + "?mode=ro", uri=True, check_same_thread=False
        )
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    def resolve_body_meta(self, source_record_index: int) -> BodyMeta:
        with self._connect() as db:
            cols = {row[1] for row in db.execute("PRAGMA table_info(request_records)")}
            has_ext = {"raw_sha256", "effective_sha256", "json_nodes", "json_depth"} <= cols
            if has_ext:
                row = db.execute(
                    "SELECT raw_sha256,effective_sha256,json_nodes,json_depth "
                    "FROM request_records WHERE source_record_index=?",
                    (source_record_index,),
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT source_record_index FROM request_records WHERE source_record_index=?",
                    (source_record_index,),
                ).fetchone()
            if row is None:
                raise TokenScopeError("REQUEST_NOT_FOUND", "Unknown stored request", 404)
            with db.blobopen(
                "request_records", "request_input", source_record_index, readonly=True
            ) as blob:
                size = len(blob)
                if has_ext and row["effective_sha256"]:
                    raw_sha = row["raw_sha256"] or row["effective_sha256"]
                    eff_sha = row["effective_sha256"]
                else:
                    eff_sha = hashlib.sha256(blob.read()).hexdigest()
                    raw_sha = eff_sha
            return BodyMeta(
                source_record_index=source_record_index,
                raw_sha256=raw_sha,
                effective_sha256=eff_sha,
                effective_utf8_bytes=size,
                json_nodes=row["json_nodes"] if has_ext else None,
                json_depth=row["json_depth"] if has_ext else None,
            )

    def read_effective_body(self, source_record_index: int, max_bytes: int) -> str:
        with self._connect() as db:
            with db.blobopen(
                "request_records", "request_input", source_record_index, readonly=True
            ) as blob:
                if len(blob) > max_bytes:
                    raise TokenScopeError("RECORD_BYTE_LIMIT", "Selected body exceeds limit", 422)
                return blob.read().decode("utf-8")

    def stream_effective_body(
        self, source_record_index: int, chunk_bytes: int = 65536
    ) -> Iterator[bytes]:
        with self._connect() as db:
            pos = 1
            while True:
                row = db.execute(
                    "SELECT substr(CAST(request_input AS BLOB),?,?) FROM request_records "
                    "WHERE source_record_index=?",
                    (pos, chunk_bytes, source_record_index),
                ).fetchone()
                if row is None:
                    raise TokenScopeError("REQUEST_NOT_FOUND", "Stored body unavailable", 404)
                chunk = bytes(row[0])
                if not chunk:
                    break
                yield chunk
                pos += len(chunk)


class InputContentStore:
    """Content-addressed immutable CSV repository under <state_root>/content-inputs/."""

    def __init__(self, state_root: Path) -> None:
        self.root = state_root.resolve() / "content-inputs"
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "refs.sqlite3"
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS contents (
                    content_sha256 TEXT PRIMARY KEY,
                    bytes INTEGER NOT NULL,
                    relative_path TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS refs (
                    content_sha256 TEXT NOT NULL,
                    consumer_kind TEXT NOT NULL,
                    consumer_id TEXT NOT NULL,
                    storage_mode TEXT NOT NULL,
                    PRIMARY KEY(content_sha256, consumer_kind, consumer_id)
                );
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

    def _object_path(self, digest: str) -> Path:
        return self.root / digest[:2] / f"{digest}.csv"

    def snapshot_dedup(
        self,
        inputs: InputRoot,
        file_ref: str,
        destination: Path,
        *,
        consumer_kind: str,
        consumer_id: str,
    ) -> tuple[str, str]:
        """Snapshot input into content store, then hardlink (or copy on EXDEV) to destination."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        tmp_dir = self.root / ".tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix="in-", suffix=".partial", dir=tmp_dir)
        os.close(fd)
        temp_path = Path(name)
        temp_path.unlink(missing_ok=True)
        try:
            digest = inputs.snapshot(file_ref, temp_path)
            size = temp_path.stat().st_size
            obj_path = self._object_path(digest)
            obj_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(temp_path, obj_path)
                sync_directory(obj_path.parent)
            except FileExistsError:
                # Existing immutable object in content store: verify size matches before reuse.
                if obj_path.stat().st_size != size:
                    raise TokenScopeError(
                        "CONTENT_STORE_CORRUPTED",
                        "Existing content-addressed input size differs",
                        409,
                    ) from None
            finally:
                temp_path.unlink(missing_ok=True)

            storage_mode = "hardlink"
            try:
                os.link(obj_path, destination)
            except OSError as exc:
                if exc.errno != errno.EXDEV:
                    raise
                storage_mode = "copy"
                with obj_path.open("rb") as src, destination.open("xb") as dst:
                    while block := src.read(1024 * 1024):
                        dst.write(block)
                    dst.flush()
                    os.fsync(dst.fileno())
            sync_directory(destination.parent)

            rel = str(obj_path.relative_to(self.root.parent))
            with self._connect() as db:
                db.execute(
                    "INSERT OR IGNORE INTO contents VALUES (?,?,?)",
                    (digest, size, rel),
                )
                db.execute(
                    "INSERT OR REPLACE INTO refs VALUES (?,?,?,?)",
                    (digest, consumer_kind, consumer_id, storage_mode),
                )
            return digest, storage_mode
        except BaseException:
            temp_path.unlink(missing_ok=True)
            raise

    def ref_count(self, digest: str) -> int:
        with self._connect() as db:
            return int(
                db.execute(
                    "SELECT count(*) FROM refs WHERE content_sha256=?", (digest,)
                ).fetchone()[0]
            )
