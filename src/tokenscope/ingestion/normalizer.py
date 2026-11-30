"""Targeted lexical leading-zero JSON normalizer and complexity measurement (B0)."""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

NORMALIZER_RULE_VERSION = "leading-zero-v1"
REPAIRED_FIELDS = frozenset({"temperature", "top_p"})


def _reject_constant(value: str) -> None:
    raise ValueError("Nonfinite JSON value")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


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
    return json.loads(raw, parse_constant=_reject_constant, object_pairs_hook=_unique_object)


def _scan_leading_zero_insertions(raw: str) -> list[tuple[int, str]]:
    """Return sorted (char_index, field_name) insertions for root temperature/top_p `.digits`."""
    insertions: list[tuple[int, str]] = []
    n = len(raw)
    i = 0
    # Stack frames: ("{", state, current_key) or ("[", state, None)
    # Object states: "key_or_end", "colon", "value", "comma_or_end"
    # Array states: "value_or_end", "comma_or_end"
    stack: list[list[Any]] = []
    ws = " \t\r\n"

    while i < n:
        ch = raw[i]
        if ch in ws:
            i += 1
            continue

        if ch == '"':
            # Scan JSON string literal strictly without mutating it.
            start = i
            i += 1
            escaped = False
            while i < n:
                c = raw[i]
                if escaped:
                    escaped = False
                elif c == "\\":
                    escaped = True
                elif c == '"':
                    i += 1
                    break
                i += 1
            else:
                return []
            if stack:
                top = stack[-1]
                if top[0] == "{":
                    if top[1] == "key_or_end":
                        try:
                            key_text = json.loads(raw[start:i])
                        except ValueError:
                            return []
                        top[1] = "colon"
                        top[2] = key_text if isinstance(key_text, str) else None
                    elif top[1] == "value":
                        top[1] = "comma_or_end"
                        top[2] = None
                elif top[0] == "[" and top[1] == "value_or_end":
                    top[1] = "comma_or_end"
            continue

        if ch == "{":
            if stack:
                top = stack[-1]
                if top[0] == "{" and top[1] == "value":
                    top[1] = "comma_or_end"
                    top[2] = None
                elif top[0] == "[" and top[1] == "value_or_end":
                    top[1] = "comma_or_end"
            stack.append(["{", "key_or_end", None])
            i += 1
            continue

        if ch == "[":
            if stack:
                top = stack[-1]
                if top[0] == "{" and top[1] == "value":
                    top[1] = "comma_or_end"
                    top[2] = None
                elif top[0] == "[" and top[1] == "value_or_end":
                    top[1] = "comma_or_end"
            stack.append(["[", "value_or_end", None])
            i += 1
            continue

        if ch == "}":
            if not stack or stack[-1][0] != "{":
                return []
            stack.pop()
            i += 1
            continue

        if ch == "]":
            if not stack or stack[-1][0] != "[":
                return []
            stack.pop()
            i += 1
            continue

        if ch == ":":
            if not stack or stack[-1][0] != "{" or stack[-1][1] != "colon":
                return []
            stack[-1][1] = "value"
            i += 1
            continue

        if ch == ",":
            if not stack:
                return []
            top = stack[-1]
            if top[0] == "{":
                top[1] = "key_or_end"
                top[2] = None
            else:
                top[1] = "value_or_end"
            i += 1
            continue

        # Scalar value token (number, true, false, null, or malformed leading-zero decimal).
        token_start = i
        while i < n and raw[i] not in ws and raw[i] not in ",}]":
            i += 1
        token = raw[token_start:i]

        if (
            len(stack) == 1
            and stack[0][0] == "{"
            and stack[0][1] == "value"
            and stack[0][2] in REPAIRED_FIELDS
            and _is_leading_zero_positive_decimal(token)
        ):
            # Ensure next non-whitespace char is a valid JSON delimiter (',' or '}').
            j = i
            while j < n and raw[j] in ws:
                j += 1
            if j < n and raw[j] in ",}":
                insertions.append((token_start, stack[0][2]))

        if stack:
            top = stack[-1]
            if top[0] == "{" and top[1] == "value":
                top[1] = "comma_or_end"
                top[2] = None
            elif top[0] == "[" and top[1] == "value_or_end":
                top[1] = "comma_or_end"

    return insertions


def _is_leading_zero_positive_decimal(token: str) -> bool:
    """Match strictly `.digits` with optional exponent `e/E[+-]?digits`; reject negatives."""
    if len(token) < 2 or token[0] != ".":
        return False
    idx = 1
    n = len(token)
    digits = 0
    while idx < n and "0" <= token[idx] <= "9":
        digits += 1
        idx += 1
    if digits == 0:
        return False
    if idx == n:
        return True
    if token[idx] not in "eE":
        return False
    idx += 1
    if idx < n and token[idx] in "+-":
        idx += 1
    exp_digits = 0
    while idx < n and "0" <= token[idx] <= "9":
        exp_digits += 1
        idx += 1
    return exp_digits > 0 and idx == n


def normalize_leading_zero_json(raw: str) -> NormalizationResult:
    """Repair only root-level `temperature`/`top_p` missing-leading-zero decimals.

    Valid JSON passes through unchanged with zero lexical scanning overhead.
    """
    raw_bytes = raw.encode("utf-8", errors="surrogatepass")
    raw_sha = hashlib.sha256(raw_bytes).hexdigest()
    try:
        _strict_loads(raw)
        return NormalizationResult(
            effective_body=raw,
            raw_sha256=raw_sha,
            effective_sha256=raw_sha,
            repaired=False,
            rule_version=None,
            patches=(),
        )
    except (ValueError, RecursionError):
        pass

    insertions = _scan_leading_zero_insertions(raw)
    if not insertions:
        return NormalizationResult(
            effective_body=raw,
            raw_sha256=raw_sha,
            effective_sha256=raw_sha,
            repaired=False,
            rule_version=None,
            patches=(),
        )

    pieces: list[str] = []
    patches: list[NormalizationPatch] = []
    prev = 0
    utf8_cursor = 0
    for pos, field_name in insertions:
        segment = raw[prev:pos]
        utf8_cursor += len(segment.encode("utf-8", errors="surrogatepass"))
        patches.append(NormalizationPatch(field_path=f"/{field_name}", utf8_offset=utf8_cursor))
        pieces.append(segment)
        pieces.append("0")
        prev = pos
    pieces.append(raw[prev:])
    candidate = "".join(pieces)

    try:
        _strict_loads(candidate)
    except (ValueError, RecursionError):
        return NormalizationResult(
            effective_body=raw,
            raw_sha256=raw_sha,
            effective_sha256=raw_sha,
            repaired=False,
            rule_version=None,
            patches=(),
        )

    effective_sha = hashlib.sha256(candidate.encode("utf-8", errors="surrogatepass")).hexdigest()
    return NormalizationResult(
        effective_body=candidate,
        raw_sha256=raw_sha,
        effective_sha256=effective_sha,
        repaired=True,
        rule_version=NORMALIZER_RULE_VERSION,
        patches=tuple(patches),
    )


def measure_json_complexity(raw: str) -> tuple[int, int]:
    """Count lexical JSON nodes and max nesting depth identically to runtime_v3.guard_json."""
    depth = max_depth = nodes = 0
    quoted = escaped = scalar = False
    for character in raw:
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
            continue
        if character == '"':
            quoted, scalar = True, False
            nodes += 1
        elif character in "[{":
            depth += 1
            if depth > max_depth:
                max_depth = depth
            nodes += 1
            scalar = False
        elif character in "]}":
            depth -= 1
            scalar = False
        elif character in ",: \t\r\n":
            scalar = False
        elif not scalar:
            scalar = True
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
