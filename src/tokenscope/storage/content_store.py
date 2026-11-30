"""Content-addressed input deduplication and BodyResolver abstraction (B2a / D1 P6)."""

import errno
import hashlib
import os
import re
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, Literal, Protocol

from tokenscope.errors import TokenScopeError
from tokenscope.paths import InputRoot

BODY_CHUNK_PATTERN = re.compile(r"^bodies-[0-9]{6,}\.bin$")
DEFAULT_BODY_CHUNK_MAX_BYTES = 256 * 1024 * 1024
BodyStorageMode = Literal["indexed_body_chunks_v1", "legacy_sqlite_inline"]


def body_storage_mode() -> BodyStorageMode:
    """Resolve active B2b body storage mode (defaults to indexed_body_chunks_v1)."""
    raw = os.environ.get("TOKENSCOPE_BODY_STORAGE_MODE", "indexed_body_chunks_v1").strip()
    if raw == "legacy_sqlite_inline":
        return "legacy_sqlite_inline"
    return "indexed_body_chunks_v1"


@dataclass(frozen=True)
class BodyLocator:
    """D1 P6 BodyLocator matching encoding-storage-1.0.schema.json."""

    layout: BodyStorageMode
    source_record_index: int
    raw_sha256: str
    effective_sha256: str
    effective_utf8_bytes: int
    json_nodes: int | None
    json_depth: int | None
    chunk_file: str | None
    chunk_offset_bytes: int | None
    chunk_length_bytes: int | None

    def to_wire_dict(self) -> dict[str, Any]:
        return {
            "layout": self.layout,
            "source_record_index": str(self.source_record_index),
            "raw_sha256": self.raw_sha256,
            "effective_sha256": self.effective_sha256,
            "effective_utf8_bytes": str(self.effective_utf8_bytes),
            "json_nodes": str(self.json_nodes) if self.json_nodes is not None else None,
            "json_depth": str(self.json_depth) if self.json_depth is not None else None,
            "chunk_file": self.chunk_file,
            "chunk_offset_bytes": (
                str(self.chunk_offset_bytes) if self.chunk_offset_bytes is not None else None
            ),
            "chunk_length_bytes": (
                str(self.chunk_length_bytes) if self.chunk_length_bytes is not None else None
            ),
        }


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


class BodyChunkWriter:
    """Append-only logical-record UTF-8 body chunk writer (`bodies-000001.bin`, B2b)."""

    def __init__(
        self,
        directory: Path,
        *,
        max_chunk_bytes: int = DEFAULT_BODY_CHUNK_MAX_BYTES,
    ) -> None:
        if max_chunk_bytes <= 0:
            raise ValueError("max_chunk_bytes must be positive")
        self.directory = directory
        self.max_chunk_bytes = max_chunk_bytes
        self.directory.mkdir(parents=True, exist_ok=True)
        existing = [
            int(p.stem.split("-")[1])
            for p in self.directory.glob("bodies-*.bin")
            if BODY_CHUNK_PATTERN.fullmatch(p.name)
        ]
        self._chunk_index = max(existing, default=0)
        self._chunk_name = ""
        self._offset = 0
        self._stream: BinaryIO | None = None
        self.total_bytes = 0
        self.chunk_files: list[str] = []

    def _rotate(self) -> None:
        if self._stream is not None:
            self._stream.flush()
            os.fsync(self._stream.fileno())
            self._stream.close()
            self._stream = None
        self._chunk_index += 1
        self._chunk_name = f"bodies-{self._chunk_index:06d}.bin"
        path = self.directory / self._chunk_name
        self._stream = path.open("xb")
        self._offset = 0
        self.chunk_files.append(self._chunk_name)

    def append(self, body_text: str) -> tuple[str, int, int]:
        """Write one complete logical record body without splitting across chunks."""
        raw = body_text.encode("utf-8")
        length = len(raw)
        if self._stream is None or (self._offset > 0 and self._offset + length > self.max_chunk_bytes):
            self._rotate()
        assert self._stream is not None
        offset = self._offset
        self._stream.write(raw)
        self._offset += length
        self.total_bytes += length
        return self._chunk_name, offset, length

    def close(self) -> None:
        if self._stream is not None:
            self._stream.flush()
            os.fsync(self._stream.fileno())
            self._stream.close()
            self._stream = None
        if self.directory.exists():
            sync_directory(self.directory)


def _validate_chunk_path(bodies_dir: Path, chunk_file: str) -> Path:
    if not BODY_CHUNK_PATTERN.fullmatch(chunk_file):
        raise TokenScopeError("BODY_CHUNK_INVALID", f"Invalid body chunk name: {chunk_file}", 409)
    resolved = (bodies_dir / chunk_file).resolve()
    base = bodies_dir.resolve()
    if not resolved.is_relative_to(base):
        raise TokenScopeError("BODY_CHUNK_INVALID", "Body chunk escapes directory", 409)
    if not resolved.is_file():
        raise TokenScopeError("BODY_CHUNK_MISSING", f"Missing body chunk file: {chunk_file}", 409)
    return resolved


def _read_chunk_slice(
    bodies_dir: Path,
    chunk_file: str,
    offset_bytes: int,
    length_bytes: int,
    *,
    max_bytes: int | None = None,
    expected_sha256: str | None = None,
) -> bytes:
    if offset_bytes < 0 or length_bytes < 0:
        raise TokenScopeError("BODY_CHUNK_INVALID", "Negative body chunk bounds", 409)
    if max_bytes is not None and length_bytes > max_bytes:
        raise TokenScopeError("RECORD_BYTE_LIMIT", "Selected body exceeds limit", 422)
    path = _validate_chunk_path(bodies_dir, chunk_file)
    size = path.stat().st_size
    if offset_bytes + length_bytes > size:
        raise TokenScopeError("BODY_CHUNK_TRUNCATED", "Body chunk slice exceeds file size", 409)
    with path.open("rb") as stream:
        stream.seek(offset_bytes)
        data = stream.read(length_bytes)
    if len(data) != length_bytes:
        raise TokenScopeError("BODY_CHUNK_TRUNCATED", "Short read from body chunk", 409)
    if expected_sha256 and hashlib.sha256(data).hexdigest() != expected_sha256:
        raise TokenScopeError("BODY_DIGEST_MISMATCH", "Stored body chunk digest mismatch", 409)
    return data


class IndexedBodyChunkResolver:
    """Unified B2b BodyResolver supporting both indexed_body_chunks_v1 and legacy_sqlite_inline."""

    def __init__(self, sqlite_path: Path, bodies_dir: Path | None = None) -> None:
        self.sqlite_path = sqlite_path
        self.bodies_dir = bodies_dir if bodies_dir is not None else sqlite_path.parent / "bodies"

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

    @staticmethod
    def body_length_from_row(row: sqlite3.Row | dict[str, Any]) -> int:
        keys = row.keys() if isinstance(row, sqlite3.Row) else row
        if "body_layout" in keys and row["body_layout"] == "indexed_body_chunks_v1":
            length = row["body_length_bytes"]
            if length is None:
                raise TokenScopeError("BODY_CHUNK_INVALID", "Missing body_length_bytes", 409)
            return int(length)
        raw = row["request_input"] or ""
        return len(str(raw).encode("utf-8"))

    @staticmethod
    def read_from_row(
        bodies_dir: Path,
        row: sqlite3.Row | dict[str, Any],
        *,
        max_bytes: int | None = None,
        verify_digest: bool = False,
    ) -> str:
        keys = row.keys() if isinstance(row, sqlite3.Row) else row
        if "body_layout" in keys and row["body_layout"] == "indexed_body_chunks_v1":
            chunk_file = row["body_chunk_file"]
            offset = row["body_offset_bytes"]
            length = row["body_length_bytes"]
            if not chunk_file or offset is None or length is None:
                raise TokenScopeError("BODY_CHUNK_INVALID", "Incomplete body chunk locator", 409)
            expected = (
                str(row["effective_sha256"])
                if verify_digest and "effective_sha256" in keys and row["effective_sha256"]
                else None
            )
            data = _read_chunk_slice(
                bodies_dir,
                str(chunk_file),
                int(offset),
                int(length),
                max_bytes=max_bytes,
                expected_sha256=expected,
            )
            return data.decode("utf-8")
        raw = str(row["request_input"] or "")
        raw_bytes = raw.encode("utf-8")
        if max_bytes is not None and len(raw_bytes) > max_bytes:
            raise TokenScopeError("RECORD_BYTE_LIMIT", "Selected body exceeds limit", 422)
        if verify_digest and "effective_sha256" in keys and row["effective_sha256"]:
            if hashlib.sha256(raw_bytes).hexdigest() != str(row["effective_sha256"]):
                raise TokenScopeError("BODY_DIGEST_MISMATCH", "Stored inline body digest mismatch", 409)
        return raw

    def _fetch_row(self, db: sqlite3.Connection, source_record_index: int) -> tuple[sqlite3.Row, set[str]]:
        cols = {row[1] for row in db.execute("PRAGMA table_info(request_records)")}
        want = ["source_record_index"]
        for col in (
            "raw_sha256",
            "effective_sha256",
            "json_nodes",
            "json_depth",
            "body_layout",
            "body_chunk_file",
            "body_offset_bytes",
            "body_length_bytes",
        ):
            if col in cols:
                want.append(col)
        row = db.execute(
            f"SELECT {','.join(want)} FROM request_records WHERE source_record_index=?",
            (source_record_index,),
        ).fetchone()
        if row is None:
            raise TokenScopeError("REQUEST_NOT_FOUND", "Unknown stored request", 404)
        return row, cols

    def resolve_locator(self, source_record_index: int) -> BodyLocator:
        with self._connect() as db:
            row, cols = self._fetch_row(db, source_record_index)
            layout: BodyStorageMode = (
                "indexed_body_chunks_v1"
                if "body_layout" in cols and row["body_layout"] == "indexed_body_chunks_v1"
                else "legacy_sqlite_inline"
            )
            has_ext = {"raw_sha256", "effective_sha256", "json_nodes", "json_depth"} <= cols
            if layout == "indexed_body_chunks_v1":
                chunk_file = str(row["body_chunk_file"] or "")
                offset = int(row["body_offset_bytes"])
                length = int(row["body_length_bytes"])
                eff_sha = str(row["effective_sha256"] or "") if has_ext else ""
                if not eff_sha:
                    data = _read_chunk_slice(self.bodies_dir, chunk_file, offset, length)
                    eff_sha = hashlib.sha256(data).hexdigest()
                raw_sha = str(row["raw_sha256"] or eff_sha) if has_ext else eff_sha
                return BodyLocator(
                    layout=layout,
                    source_record_index=source_record_index,
                    raw_sha256=raw_sha,
                    effective_sha256=eff_sha,
                    effective_utf8_bytes=length,
                    json_nodes=row["json_nodes"] if has_ext else None,
                    json_depth=row["json_depth"] if has_ext else None,
                    chunk_file=chunk_file,
                    chunk_offset_bytes=offset,
                    chunk_length_bytes=length,
                )
            with db.blobopen(
                "request_records", "request_input", source_record_index, readonly=True
            ) as blob:
                size = len(blob)
                if has_ext and row["effective_sha256"]:
                    eff_sha = str(row["effective_sha256"])
                    raw_sha = str(row["raw_sha256"] or eff_sha)
                else:
                    eff_sha = hashlib.sha256(blob.read()).hexdigest()
                    raw_sha = eff_sha
            return BodyLocator(
                layout="legacy_sqlite_inline",
                source_record_index=source_record_index,
                raw_sha256=raw_sha,
                effective_sha256=eff_sha,
                effective_utf8_bytes=size,
                json_nodes=row["json_nodes"] if has_ext else None,
                json_depth=row["json_depth"] if has_ext else None,
                chunk_file=None,
                chunk_offset_bytes=None,
                chunk_length_bytes=None,
            )

    def resolve_body_meta(self, source_record_index: int) -> BodyMeta:
        loc = self.resolve_locator(source_record_index)
        return BodyMeta(
            source_record_index=loc.source_record_index,
            raw_sha256=loc.raw_sha256,
            effective_sha256=loc.effective_sha256,
            effective_utf8_bytes=loc.effective_utf8_bytes,
            json_nodes=loc.json_nodes,
            json_depth=loc.json_depth,
        )

    def read_effective_body(
        self, source_record_index: int, max_bytes: int, *, verify_digest: bool = True
    ) -> str:
        with self._connect() as db:
            row, cols = self._fetch_row(db, source_record_index)
            if "body_layout" in cols and row["body_layout"] == "indexed_body_chunks_v1":
                chunk_file = str(row["body_chunk_file"] or "")
                offset = int(row["body_offset_bytes"])
                length = int(row["body_length_bytes"])
                expected = (
                    str(row["effective_sha256"])
                    if verify_digest and "effective_sha256" in cols and row["effective_sha256"]
                    else None
                )
                data = _read_chunk_slice(
                    self.bodies_dir,
                    chunk_file,
                    offset,
                    length,
                    max_bytes=max_bytes,
                    expected_sha256=expected,
                )
                return data.decode("utf-8")
            with db.blobopen(
                "request_records", "request_input", source_record_index, readonly=True
            ) as blob:
                if len(blob) > max_bytes:
                    raise TokenScopeError("RECORD_BYTE_LIMIT", "Selected body exceeds limit", 422)
                raw = blob.read()
                if verify_digest and "effective_sha256" in cols and row["effective_sha256"]:
                    if hashlib.sha256(raw).hexdigest() != str(row["effective_sha256"]):
                        raise TokenScopeError(
                            "BODY_DIGEST_MISMATCH", "Stored inline body digest mismatch", 409
                        )
                return raw.decode("utf-8")

    def read_preview(self, source_record_index: int, max_preview_bytes: int = 65536) -> tuple[str, int]:
        """Return (preview_text, total_utf8_bytes) for detail views."""
        with self._connect() as db:
            row, cols = self._fetch_row(db, source_record_index)
            if "body_layout" in cols and row["body_layout"] == "indexed_body_chunks_v1":
                chunk_file = str(row["body_chunk_file"] or "")
                offset = int(row["body_offset_bytes"])
                length = int(row["body_length_bytes"])
                take = min(length, max_preview_bytes)
                data = _read_chunk_slice(self.bodies_dir, chunk_file, offset, take)
                return data.decode("utf-8", errors="ignore"), length
            inline = db.execute(
                "SELECT length(CAST(request_input AS BLOB)), "
                "substr(CAST(request_input AS BLOB),1,?) FROM request_records "
                "WHERE source_record_index=?",
                (max_preview_bytes, source_record_index),
            ).fetchone()
            if inline is None:
                raise TokenScopeError("REQUEST_NOT_FOUND", "Unknown stored request", 404)
            return bytes(inline[1]).decode("utf-8", errors="ignore"), int(inline[0])

    def stream_effective_body(
        self, source_record_index: int, chunk_bytes: int = 65536
    ) -> Iterator[bytes]:
        with self._connect() as db:
            row, cols = self._fetch_row(db, source_record_index)
            if "body_layout" in cols and row["body_layout"] == "indexed_body_chunks_v1":
                chunk_file = str(row["body_chunk_file"] or "")
                offset = int(row["body_offset_bytes"])
                length = int(row["body_length_bytes"])
                path = _validate_chunk_path(self.bodies_dir, chunk_file)
                if offset + length > path.stat().st_size:
                    raise TokenScopeError("BODY_CHUNK_TRUNCATED", "Body chunk slice truncated", 409)
                with path.open("rb") as stream:
                    stream.seek(offset)
                    remaining = length
                    while remaining > 0:
                        part = stream.read(min(chunk_bytes, remaining))
                        if not part:
                            raise TokenScopeError("BODY_CHUNK_TRUNCATED", "Short body chunk read", 409)
                        remaining -= len(part)
                        yield part
                return
            pos = 1
            while True:
                inline = db.execute(
                    "SELECT substr(CAST(request_input AS BLOB),?,?) FROM request_records "
                    "WHERE source_record_index=?",
                    (pos, chunk_bytes, source_record_index),
                ).fetchone()
                if inline is None:
                    raise TokenScopeError("REQUEST_NOT_FOUND", "Stored body unavailable", 404)
                part = bytes(inline[0])
                if not part:
                    break
                yield part
                pos += len(part)


def open_body_resolver(sqlite_path: Path, bodies_dir: Path | None = None) -> IndexedBodyChunkResolver:
    """Open a unified BodyResolver supporting both legacy inline and B2b chunked runs."""
    return IndexedBodyChunkResolver(sqlite_path, bodies_dir=bodies_dir)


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
