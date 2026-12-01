"""Targeted lexical leading-zero JSON normalizer and complexity measurement (B0 / V5.1-A).

Uses CPython's compiled C `_json` `raw_decode` + `scanstring` to parse root-level
object members in a single pass: nested values (`messages`, `tools`, etc.) are decoded
directly in C with zero Python per-character scanning, while root `temperature`/`top_p`
missing-leading-zero decimals (`.digits`) are repaired in-place without a wasted
first full-document failing `json.loads()`.
"""

import hashlib
import json
import math
import re
from dataclasses import dataclass
from json.decoder import WHITESPACE, scanstring
from typing import Any

NORMALIZER_RULE_VERSION = "leading-zero-v1"
REPAIRED_FIELDS = frozenset({"temperature", "top_p"})

_LEADING_ZERO_DECIMAL_RE = re.compile(r"\.[0-9]+(?:[eE][+-]?[0-9]+)?")
_WHITESPACE_CHARS = " \t\r\n"
_COMPLEXITY_TOKEN_RE = re.compile(
    r'"[^"\\]*(?:\\.[^"\\]*)*"'
    r"|[{}[\]]"
    r'|[^\s{}[\]:,"]+'
    r'|"',
    re.DOTALL,
)


def _reject_constant(value: str) -> None:
    raise ValueError("Nonfinite JSON value")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


_STRICT_DECODER = json.JSONDecoder(
    parse_constant=_reject_constant,
    object_pairs_hook=_unique_object,
)


@dataclass(frozen=True)
class NormalizationPatch:
    field_path: str
    utf8_offset: int

    def to_dict(self) -> dict[str, Any]:
        return {"field_path": self.field_path, "utf8_offset": self.utf8_offset}


@dataclass(frozen=True)
class NormalizationResult:
    effective_body: str
    raw_sha256: str
    effective_sha256: str
    repaired: bool
    rule_version: str | None
    patches: tuple[NormalizationPatch, ...]

    def to_json(self) -> str | None:
        if not self.repaired:
            return None
        return json.dumps(
            {
                "rule_version": self.rule_version,
                "raw_sha256": self.raw_sha256,
                "effective_sha256": self.effective_sha256,
                "patches": [p.to_dict() for p in self.patches],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )


def _strict_loads(raw: str) -> Any:
    return _STRICT_DECODER.decode(raw)


def _is_leading_zero_positive_decimal(token: str) -> bool:
    """Match strictly `.digits` with optional exponent `e/E[+-]?digits`; reject negatives."""
    return _LEADING_ZERO_DECIMAL_RE.fullmatch(token) is not None


def _parse_root_object_with_leading_zero(
    raw: str,
) -> tuple[dict[str, Any], list[tuple[int, str]]]:
    """Parse a root JSON object in one C-accelerated pass, capturing root `.digits` repairs.

    Raises ValueError / RecursionError on any syntax error, duplicate key, nonfinite number,
    unclosed string, trailing garbage, or nested leading-zero decimal.
    """
    n = len(raw)
    ws_match = WHITESPACE.match
    pos = ws_match(raw, 0).end()  # type: ignore[union-attr]
    if pos >= n or raw[pos] != "{":
        raise ValueError("Not a JSON object")
    pos = ws_match(raw, pos + 1).end()  # type: ignore[union-attr]

    result: dict[str, Any] = {}
    insertions: list[tuple[int, str]] = []

    if pos < n and raw[pos] == "}":
        end_pos = ws_match(raw, pos + 1).end()  # type: ignore[union-attr]
        if end_pos != n:
            raise ValueError("Extra data")
        return result, insertions

    raw_decode = _STRICT_DECODER.raw_decode
    lz_match = _LEADING_ZERO_DECIMAL_RE.match

    while True:
        if pos >= n or raw[pos] != '"':
            raise ValueError("Expecting property name enclosed in double quotes")
        key, pos = scanstring(raw, pos + 1, True)
        if key in result:
            raise ValueError("Duplicate JSON key")
        pos = ws_match(raw, pos).end()  # type: ignore[union-attr]
        if pos >= n or raw[pos] != ":":
            raise ValueError("Expecting ':' delimiter")
        pos = ws_match(raw, pos + 1).end()  # type: ignore[union-attr]
        if pos >= n:
            raise ValueError("Expecting value")

        if raw[pos] == "." and key in REPAIRED_FIELDS:
            m = lz_match(raw, pos)
            if m is None:
                raise ValueError("Invalid leading-zero decimal")
            end = m.end()
            next_pos = ws_match(raw, end).end()  # type: ignore[union-attr]
            if next_pos >= n or raw[next_pos] not in ",}":
                raise ValueError("Expecting ',' or '}' delimiter")
            val = float("0" + raw[pos:end])
            if not math.isfinite(val):
                raise ValueError("Nonfinite JSON value")
            insertions.append((pos, key))
            result[key] = val
            pos = next_pos
        else:
            val, pos = raw_decode(raw, pos)
            result[key] = val
            pos = ws_match(raw, pos).end()  # type: ignore[union-attr]

        if pos >= n:
            raise ValueError("Unterminated JSON object")
        ch = raw[pos]
        if ch == ",":
            pos = ws_match(raw, pos + 1).end()  # type: ignore[union-attr]
            continue
        if ch == "}":
            end_pos = ws_match(raw, pos + 1).end()  # type: ignore[union-attr]
            if end_pos != n:
                raise ValueError("Extra data")
            return result, insertions
        raise ValueError("Expecting ',' or '}' delimiter")


def _scan_leading_zero_insertions(raw: str) -> list[tuple[int, str]]:
    """Return sorted (char_index, field_name) insertions for root temperature/top_p `.digits`."""
    try:
        _, insertions = _parse_root_object_with_leading_zero(raw)
        return insertions
    except (ValueError, RecursionError):
        return []


def normalize_and_parse_leading_zero_json(raw: str) -> tuple[NormalizationResult, Any | None]:
    """Repair root `temperature`/`top_p` missing-leading-zero decimals and return parsed object.

    Single-pass C-accelerated path:
    - Parses root object via C `raw_decode` + `scanstring` in ONE pass (no wasted failing
      `json.loads()` on 99.95% leading-zero payloads, and no second parse after patching).
    - Computes raw_sha256 and effective_sha256 in a single UTF-8 encoding pass over segments.
    """
    parsed: Any | None = None
    insertions: list[tuple[int, str]] = []
    try:
        parsed, insertions = _parse_root_object_with_leading_zero(raw)
    except (ValueError, RecursionError):
        # Could be valid non-object JSON (e.g. array/primitive) or genuinely invalid JSON.
        try:
            parsed = _strict_loads(raw)
        except (ValueError, RecursionError):
            parsed = None
        insertions = []

    if not insertions:
        raw_sha = hashlib.sha256(raw.encode("utf-8", errors="surrogatepass")).hexdigest()
        return (
            NormalizationResult(
                effective_body=raw,
                raw_sha256=raw_sha,
                effective_sha256=raw_sha,
                repaired=False,
                rule_version=None,
                patches=(),
            ),
            parsed,
        )

    pieces: list[str] = []
    patches: list[NormalizationPatch] = []
    raw_hasher = hashlib.sha256()
    eff_hasher = hashlib.sha256()
    prev = 0
    utf8_cursor = 0
    for pos, field_name in insertions:
        segment = raw[prev:pos]
        seg_bytes = segment.encode("utf-8", errors="surrogatepass")
        raw_hasher.update(seg_bytes)
        eff_hasher.update(seg_bytes)
        eff_hasher.update(b"0")
        utf8_cursor += len(seg_bytes)
        patches.append(NormalizationPatch(field_path=f"/{field_name}", utf8_offset=utf8_cursor))
        pieces.append(segment)
        pieces.append("0")
        prev = pos
    tail = raw[prev:]
    tail_bytes = tail.encode("utf-8", errors="surrogatepass")
    raw_hasher.update(tail_bytes)
    eff_hasher.update(tail_bytes)
    pieces.append(tail)
    candidate = "".join(pieces)

    return (
        NormalizationResult(
            effective_body=candidate,
            raw_sha256=raw_hasher.hexdigest(),
            effective_sha256=eff_hasher.hexdigest(),
            repaired=True,
            rule_version=NORMALIZER_RULE_VERSION,
            patches=tuple(patches),
        ),
        parsed,
    )


def normalize_leading_zero_json(raw: str) -> NormalizationResult:
    """Repair only root-level `temperature`/`top_p` missing-leading-zero decimals."""
    result, _ = normalize_and_parse_leading_zero_json(raw)
    return result


def measure_json_complexity(raw: str) -> tuple[int, int]:
    """Count lexical JSON nodes and max nesting depth identically to runtime_v3.guard_json."""
    depth = max_depth = nodes = 0
    for m in _COMPLEXITY_TOKEN_RE.finditer(raw):
        start = m.start()
        ch = raw[start]
        if ch == "[" or ch == "{":
            depth += 1
            if depth > max_depth:
                max_depth = depth
            nodes += 1
        elif ch == "]" or ch == "}":
            depth -= 1
        elif ch == '"' and m.end() - start == 1:
            nodes += 1
            break
        else:
            nodes += 1
    return nodes, max_depth


def measure_parsed_json_complexity(parsed: Any) -> tuple[int, int]:
    """Count exact JSON nodes & max depth directly from parsed Python object (zero text scan)."""
    nodes = 0
    max_depth = 0
    stack: list[tuple[Any, int]] = [(parsed, 0)]
    while stack:
        value, depth = stack.pop()
        if isinstance(value, dict):
            next_depth = depth + 1
            if next_depth > max_depth:
                max_depth = next_depth
            nodes += 1 + len(value)
            for v in value.values():
                if isinstance(v, (dict, list)):
                    stack.append((v, next_depth))
                else:
                    nodes += 1
        elif isinstance(value, list):
            next_depth = depth + 1
            if next_depth > max_depth:
                max_depth = next_depth
            nodes += 1
            for item in value:
                if isinstance(item, (dict, list)):
                    stack.append((item, next_depth))
                else:
                    nodes += 1
        else:
            nodes += 1
    return nodes, max_depth


def count_string_fields(request: Any) -> int:
    """Count decoded string leaves without allocating JSON pointer/hash evidence dicts."""
    count = 0
    stack: list[Any] = [request]
    while stack:
        value = stack.pop()
        if isinstance(value, str):
            count += 1
        elif isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return count
