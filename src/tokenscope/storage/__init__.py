"""Shared immutable content storage and body resolution abstractions."""

from tokenscope.storage.content_store import (
    BodyChunkWriter,
    BodyLocator,
    BodyMeta,
    BodyResolver,
    BodyStorageMode,
    IndexedBodyChunkResolver,
    InputContentStore,
    LegacySqliteBodyResolver,
    body_storage_mode,
    open_body_resolver,
)

__all__ = [
    "BodyChunkWriter",
    "BodyLocator",
    "BodyMeta",
    "BodyResolver",
    "BodyStorageMode",
    "IndexedBodyChunkResolver",
    "InputContentStore",
    "LegacySqliteBodyResolver",
    "body_storage_mode",
    "open_body_resolver",
]
