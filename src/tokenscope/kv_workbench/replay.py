"""Deterministic O(R*L*log C) prefix-closed replay engine (V5.1 eviction + 3-mode retention)."""

import heapq
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from typing import Any, Literal

from tokenscope.errors import TokenScopeError
from tokenscope.kv_workbench import REPLAY_MODEL_VERSION
from tokenscope.kv_workbench.contracts import (
    AppidBreakdownRow,
    AppidRetentionRule,
    ComparisonPoint,
    ComparisonSubmit,
    KvLayoutSpec,
    PolicyId,
    Precision,
    ValidationMode,
)
from tokenscope.kv_workbench.facts import ReplayRequestFact
from tokenscope.kv_workbench.layouts import compute_block_capacity


@dataclass(frozen=True)
class ReplayOutcome:
    input_tokens: int
    hit_tokens: int
    request_count: int
    unadmitted_blocks: int
    per_appid_input: dict[str, int]
    per_appid_hit: dict[str, int]
    per_appid_high_peak: dict[str, int]
    evicted_blocks: int = 0
    peak_resident_blocks: int = 0


def _assert_prefix_closure(
    resident: set[int] | dict[int, Any], parent_map: dict[int, int | None]
) -> None:
    for b in resident:
        p = parent_map.get(b)
        if p is not None and p not in resident:
            raise AssertionError(f"Prefix closure violated: block {b} missing parent {p}")


def slice_requests_for_validation(
    requests: list[ReplayRequestFact],
    validation_mode: ValidationMode,
    window_start_ns: int,
    window_end_ns: int,
) -> tuple[list[ReplayRequestFact], list[ReplayRequestFact]]:
    """Return (discovery_requests, eval_requests). Online mode strictly isolates H1 -> H2."""
    if validation_mode == "full_2h_offline":
        return requests, requests
    midpoint_ns = window_start_ns + (window_end_ns - window_start_ns) // 2
    h1 = [r for r in requests if r.handle_ns < midpoint_ns]
    h2 = [r for r in requests if r.handle_ns >= midpoint_ns]
    return h1, h2


def derive_online_appid_rules(
    discovery_requests: list[ReplayRequestFact],
) -> list[AppidRetentionRule]:
    """Derive per-APPID retention rules strictly from discovery window (zero future leakage)."""
    appid_block_times: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    for req in discovery_requests:
        for b in req.block_ids:
            appid_block_times[req.appid][b].append(req.handle_ns)

    rules: list[AppidRetentionRule] = []
    for appid in sorted(appid_block_times):
        seen = appid_block_times[appid]
        u = len(seen)
        one_shot = sum(1 for ts in seen.values() if len(ts) == 1)
        one_ratio = one_shot / u if u > 0 else 1.0
        intervals: list[int] = []
        for ts in seen.values():
            for i in range(1, len(ts)):
                intervals.append(max(0, ts[i] - ts[i - 1]))
        intervals.sort()
        p90 = (
            intervals[max(0, min(len(intervals) - 1, int(0.90 * len(intervals) + 0.999999) - 1))]
            if intervals
            else 0
        )

        if one_ratio >= 0.60:
            rules.append(
                AppidRetentionRule(
                    appid=appid, tier="bypass", protection_duration_ns="0", refresh_mode="sliding"
                )
            )
        elif one_ratio <= 0.35 and p90 > 0:
            rules.append(
                AppidRetentionRule(
                    appid=appid,
                    tier="high",
                    protection_duration_ns=str(max(60_000_000_000, p90)),
                    refresh_mode="sliding",
                )
            )
        else:
            rules.append(
                AppidRetentionRule(
                    appid=appid, tier="normal", protection_duration_ns="0", refresh_mode="sliding"
                )
            )
    return rules


def replay_infinite_reference(
    requests: list[ReplayRequestFact],
    *,
    block_size: int,
    mtp: bool,
    prefix_cache_enabled: bool = True,
    warmup_requests: list[ReplayRequestFact] | None = None,
) -> ReplayOutcome:
    seen: set[int] = set()
    if warmup_requests and prefix_cache_enabled:
        for req in warmup_requests:
            seen.update(req.block_ids)

    total_in = total_hit = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()
    for req in requests:
        total_in += req.local_input_tokens
        per_in[req.appid] += req.local_input_tokens
        limit = max(req.local_input_tokens - 1, 0) // block_size
        matched = 0
        if prefix_cache_enabled:
            for b in req.block_ids[:limit]:
                if b in seen:
                    matched += 1
                else:
                    break
        hit = max(matched - int(mtp), 0) * block_size if prefix_cache_enabled else 0
        total_hit += hit
        per_hit[req.appid] += hit
        if prefix_cache_enabled:
            seen.update(req.block_ids)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=0,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak={},
        evicted_blocks=0,
        peak_resident_blocks=len(seen),
    )


def _zero_capacity_outcome(
    requests: list[ReplayRequestFact], *, prefix_cache_enabled: bool
) -> ReplayOutcome:
    per_in: Counter[str] = Counter()
    unadmitted = 0
    for r in requests:
        per_in[r.appid] += r.local_input_tokens
        unadmitted += len(r.block_ids)
    return ReplayOutcome(
        input_tokens=sum(per_in.values()),
        hit_tokens=0,
        request_count=len(requests),
        unadmitted_blocks=unadmitted if prefix_cache_enabled else 0,
        per_appid_input=dict(per_in),
        per_appid_hit={k: 0 for k in per_in},
        per_appid_high_peak={},
        evicted_blocks=0,
        peak_resident_blocks=0,
    )


def replay_basic_eviction(
    requests: list[ReplayRequestFact],
    parent_map: dict[int, int | None],
    *,
    cap_blocks: int,
    policy: Literal["lru_leaf_v1", "fifo_leaf_v1", "lfu_leaf_v1"],
    block_size: int,
    mtp: bool,
    prefix_cache_enabled: bool = True,
    warmup_requests: list[ReplayRequestFact] | None = None,
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
        return _zero_capacity_outcome(requests, prefix_cache_enabled=prefix_cache_enabled)

    resident: dict[int, list[int]] = {}  # block_id -> [touch_tick, admit_tick, freq]
    child_count: dict[int, int] = {}
    leaf_heap: list[tuple[int, ...]] = []
    tick = 0

    def push_leaf(b: int) -> None:
        meta = resident[b]
        if policy == "lru_leaf_v1":
            heapq.heappush(leaf_heap, (meta[0], b))
        elif policy == "fifo_leaf_v1":
            heapq.heappush(leaf_heap, (meta[1], b))
        else:
            heapq.heappush(leaf_heap, (meta[2], meta[0], b))

    def evict_one(protected: set[int], deferred: list[int]) -> bool:
        while leaf_heap:
            entry = heapq.heappop(leaf_heap)
            b = entry[-1]
            meta = resident.get(b)
            if meta is None or child_count.get(b, 0) > 0:
                continue
            if policy == "lru_leaf_v1":
                if entry[0] != meta[0]:
                    continue
            elif policy == "fifo_leaf_v1":
                if entry[0] != meta[1]:
                    continue
            else:
                if entry[0] != meta[2] or entry[1] != meta[0]:
                    continue
            if b in protected:
                deferred.append(b)
                continue
            del resident[b]
            del child_count[b]
            p = parent_map.get(b)
            if p is not None and p in child_count:
                child_count[p] -= 1
                if child_count[p] == 0:
                    push_leaf(p)
            return True
        return False

    total_in = total_hit = total_unadmitted = total_evicted = peak_resident = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()

    phases: list[tuple[bool, list[ReplayRequestFact]]] = []
    if warmup_requests:
        phases.append((False, warmup_requests))
    phases.append((True, requests))

    for is_eval, batch in phases:
        for req in batch:
            limit = max(req.local_input_tokens - 1, 0) // block_size
            matched = 0
            for b in req.block_ids[:limit]:
                if b in resident:
                    matched += 1
                else:
                    break
            if is_eval:
                total_in += req.local_input_tokens
                per_in[req.appid] += req.local_input_tokens
                hit = max(matched - int(mtp), 0) * block_size
                total_hit += hit
                per_hit[req.appid] += hit

            protected = set(req.block_ids[:matched])
            retained = list(req.block_ids[:matched])
            deferred: list[int] = []
            for b in req.block_ids[matched:]:
                if b in resident:
                    protected.add(b)
                    retained.append(b)
                    continue
                if len(resident) >= cap_blocks:
                    if not evict_one(protected, deferred):
                        if is_eval:
                            total_unadmitted += len(req.block_ids) - len(retained)
                        break
                    if is_eval:
                        total_evicted += 1
                tick += 1
                resident[b] = [tick, tick, 0]
                child_count[b] = 0
                p = parent_map.get(b)
                if p is not None and p in child_count:
                    child_count[p] += 1
                protected.add(b)
                retained.append(b)

            for b in reversed(retained):
                tick += 1
                resident[b][0] = tick
                resident[b][2] += 1

            for b in deferred:
                if b in resident and child_count.get(b, 0) == 0:
                    push_leaf(b)
            for b in retained:
                if child_count.get(b, 0) == 0:
                    push_leaf(b)

            if is_eval and len(resident) > peak_resident:
                peak_resident = len(resident)

    _assert_prefix_closure(resident, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak={},
        evicted_blocks=total_evicted,
        peak_resident_blocks=peak_resident,
    )


def replay_s3fifo_prefix(
    requests: list[ReplayRequestFact],
    parent_map: dict[int, int | None],
    *,
    cap_blocks: int,
    block_size: int,
    mtp: bool,
    small_ratio: float = 0.10,
    prefix_cache_enabled: bool = True,
    warmup_requests: list[ReplayRequestFact] | None = None,
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
        return _zero_capacity_outcome(requests, prefix_cache_enabled=prefix_cache_enabled)

    small_cap = max(1, int(cap_blocks * small_ratio)) if cap_blocks >= 2 else 0
    main_cap = cap_blocks - small_cap
    ghost_cap = max(1, main_cap)

    where: dict[int, Literal["small", "main"]] = {}
    freq: dict[int, int] = {}
    seq_of: dict[int, int] = {}
    child_count: dict[int, int] = {}
    small_heap: list[tuple[int, int]] = []
    main_heap: list[tuple[int, int]] = []
    small_count = 0
    main_count = 0
    fifo_seq = 0

    ghost: deque[int] = deque()
    ghost_set: set[int] = set()

    def next_seq() -> int:
        nonlocal fifo_seq
        fifo_seq += 1
        return fifo_seq

    def push_leaf(b: int) -> None:
        if child_count.get(b, 0) != 0:
            return
        z = where.get(b)
        if z == "small":
            heapq.heappush(small_heap, (seq_of[b], b))
        elif z == "main":
            heapq.heappush(main_heap, (seq_of[b], b))

    def add_ghost(b: int) -> None:
        if b in ghost_set:
            return
        ghost.append(b)
        ghost_set.add(b)
        while len(ghost_set) > ghost_cap and ghost:
            old = ghost.popleft()
            ghost_set.discard(old)

    def promote_with_ancestors(b: int) -> None:
        nonlocal small_count, main_count
        chain: list[int] = []
        cur: int | None = b
        while cur is not None and where.get(cur) == "small":
            chain.append(cur)
            cur = parent_map.get(cur)
        for node in reversed(chain):
            where[node] = "main"
            small_count -= 1
            main_count += 1
            freq[node] = 0
            seq_of[node] = next_seq()
            push_leaf(node)

    def remove_resident(b: int) -> None:
        nonlocal small_count, main_count
        z = where.pop(b)
        if z == "small":
            small_count -= 1
        else:
            main_count -= 1
        freq.pop(b, None)
        seq_of.pop(b, None)
        del child_count[b]
        p = parent_map.get(b)
        if p is not None and p in child_count:
            child_count[p] -= 1
            if child_count[p] == 0:
                push_leaf(p)

    def evict_one(protected: set[int], deferred: list[int]) -> bool:
        nonlocal small_count, main_count
        # Bound loop safely against malformed inputs while allowing promotions/re-queues
        budget = max(32, (small_count + main_count) * 4 + 16)
        for _ in range(budget):
            if small_count > small_cap or (small_count > 0 and main_count < main_cap):
                progressed = False
                while small_heap:
                    s, x = heapq.heappop(small_heap)
                    if where.get(x) != "small" or seq_of.get(x) != s or child_count.get(x, 0) > 0:
                        continue
                    if x in protected:
                        deferred.append(x)
                        continue
                    if freq[x] >= 1:
                        where[x] = "main"
                        small_count -= 1
                        main_count += 1
                        freq[x] = 0
                        seq_of[x] = next_seq()
                        push_leaf(x)
                        p = parent_map.get(x)
                        if p is not None and where.get(p) == "small":
                            promote_with_ancestors(p)
                        progressed = True
                        break
                    remove_resident(x)
                    add_ghost(x)
                    return True
                if progressed:
                    continue

            if main_count > 0:
                found_main = False
                while main_heap:
                    s, x = heapq.heappop(main_heap)
                    if where.get(x) != "main" or seq_of.get(x) != s or child_count.get(x, 0) > 0:
                        continue
                    if x in protected:
                        deferred.append(x)
                        continue
                    found_main = True
                    if freq[x] >= 1:
                        freq[x] -= 1
                        seq_of[x] = next_seq()
                        heapq.heappush(main_heap, (seq_of[x], x))
                    else:
                        remove_resident(x)
                        return True
                if not found_main:
                    # Fallback: evict an unprotected leaf from small if all main leaves are protected
                    while small_heap:
                        s, x = heapq.heappop(small_heap)
                        if (
                            where.get(x) != "small"
                            or seq_of.get(x) != s
                            or child_count.get(x, 0) > 0
                        ):
                            continue
                        if x in protected:
                            deferred.append(x)
                            continue
                        remove_resident(x)
                        return True
                    return False
            else:
                return False
        return False

    total_in = total_hit = total_unadmitted = total_evicted = peak_resident = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()

    phases: list[tuple[bool, list[ReplayRequestFact]]] = []
    if warmup_requests:
        phases.append((False, warmup_requests))
    phases.append((True, requests))

    for is_eval, batch in phases:
        for req in batch:
            limit = max(req.local_input_tokens - 1, 0) // block_size
            matched = 0
            for b in req.block_ids[:limit]:
                if b in where:
                    matched += 1
                else:
                    break
            if is_eval:
                total_in += req.local_input_tokens
                per_in[req.appid] += req.local_input_tokens
                hit = max(matched - int(mtp), 0) * block_size
                total_hit += hit
                per_hit[req.appid] += hit

            protected = set(req.block_ids[:matched])
            for b in req.block_ids[:matched]:
                freq[b] = min(3, freq[b] + 1)

            retained = list(req.block_ids[:matched])
            deferred: list[int] = []
            for b in req.block_ids[matched:]:
                if b in where:
                    protected.add(b)
                    retained.append(b)
                    continue
                while len(where) >= cap_blocks:
                    if not evict_one(protected, deferred):
                        break
                    if is_eval:
                        total_evicted += 1
                if len(where) >= cap_blocks:
                    if is_eval:
                        total_unadmitted += len(req.block_ids) - len(retained)
                    break

                child_count[b] = 0
                p = parent_map.get(b)
                if p is not None and p in child_count:
                    child_count[p] += 1

                if b in ghost_set:
                    ghost_set.discard(b)
                    where[b] = "main"
                    main_count += 1
                    seq_of[b] = next_seq()
                    if p is not None and where.get(p) == "small":
                        promote_with_ancestors(p)
                elif small_cap > 0:
                    where[b] = "small"
                    small_count += 1
                    seq_of[b] = next_seq()
                else:
                    where[b] = "main"
                    main_count += 1
                    seq_of[b] = next_seq()
                freq[b] = 0
                protected.add(b)
                retained.append(b)

            for b in deferred:
                if b in where:
                    push_leaf(b)
            for b in retained:
                push_leaf(b)

            if is_eval and len(where) > peak_resident:
                peak_resident = len(where)

    _assert_prefix_closure(where, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak={},
        evicted_blocks=total_evicted,
        peak_resident_blocks=peak_resident,
    )


def replay_freq_admit_lru(
    requests: list[ReplayRequestFact],
    parent_map: dict[int, int | None],
    *,
    cap_blocks: int,
    block_size: int,
    mtp: bool,
    admit_threshold: int = 2,
    trial_ratio: float = 0.10,
    prefix_cache_enabled: bool = True,
    warmup_requests: list[ReplayRequestFact] | None = None,
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
        return _zero_capacity_outcome(requests, prefix_cache_enabled=prefix_cache_enabled)

    trial_cap = max(1, int(cap_blocks * trial_ratio)) if cap_blocks >= 2 else 0
    meta_cap = max(64, cap_blocks * 4)
    seen_counts: dict[int, int] = {}
    seen_order: deque[int] = deque()
    resident: dict[int, list[Any]] = {}  # block -> [zone, touch_tick]
    child_count: dict[int, int] = {}
    trial_heap: list[tuple[int, int]] = []
    main_heap: list[tuple[int, int]] = []
    tick = 0

    def record_meta(b: int) -> int:
        if b in seen_counts:
            seen_counts[b] += 1
            return seen_counts[b]
        seen_counts[b] = 1
        seen_order.append(b)
        while len(seen_counts) > meta_cap and seen_order:
            old = seen_order.popleft()
            seen_counts.pop(old, None)
        return 1

    def push_leaf(b: int) -> None:
        if child_count.get(b, 0) != 0:
            return
        meta = resident.get(b)
        if meta is None:
            return
        if meta[0] == "trial":
            heapq.heappush(trial_heap, (meta[1], b))
        else:
            heapq.heappush(main_heap, (meta[1], b))

    def pop_victim(
        heap: list[tuple[int, int]],
        expected_zone: Literal["trial", "main"],
        protected: set[int],
        deferred: list[int],
    ) -> int | None:
        while heap:
            t, b = heapq.heappop(heap)
            meta = resident.get(b)
            if meta is None or meta[0] != expected_zone or meta[1] != t or child_count.get(b, 0) > 0:
                continue
            if b in protected:
                deferred.append(b)
                continue
            return b
        return None

    total_in = total_hit = total_unadmitted = total_evicted = peak_resident = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()

    phases: list[tuple[bool, list[ReplayRequestFact]]] = []
    if warmup_requests:
        phases.append((False, warmup_requests))
    phases.append((True, requests))

    for is_eval, batch in phases:
        for req in batch:
            limit = max(req.local_input_tokens - 1, 0) // block_size
            matched = 0
            for b in req.block_ids[:limit]:
                if b in resident:
                    matched += 1
                else:
                    break
            if is_eval:
                total_in += req.local_input_tokens
                per_in[req.appid] += req.local_input_tokens
                hit = max(matched - int(mtp), 0) * block_size
                total_hit += hit
                per_hit[req.appid] += hit

            protected = set(req.block_ids[:matched])
            retained = list(req.block_ids[:matched])
            for b in req.block_ids[:matched]:
                cnt = record_meta(b)
                if cnt >= admit_threshold:
                    resident[b][0] = "main"

            deferred: list[int] = []
            for b in req.block_ids[matched:]:
                cnt = record_meta(b)
                if b in resident:
                    protected.add(b)
                    retained.append(b)
                    continue
                target_zone: Literal["trial", "main"] = (
                    "main" if (cnt >= admit_threshold or trial_cap == 0) else "trial"
                )
                if len(resident) >= cap_blocks:
                    victim = pop_victim(trial_heap, "trial", protected, deferred)
                    if victim is None and target_zone == "main":
                        victim = pop_victim(main_heap, "main", protected, deferred)
                    if victim is None:
                        if is_eval:
                            total_unadmitted += len(req.block_ids) - len(retained)
                        break
                    del resident[victim]
                    del child_count[victim]
                    p_vic = parent_map.get(victim)
                    if p_vic is not None and p_vic in child_count:
                        child_count[p_vic] -= 1
                        if child_count[p_vic] == 0:
                            push_leaf(p_vic)
                    if is_eval:
                        total_evicted += 1
                tick += 1
                resident[b] = [target_zone, tick]
                child_count[b] = 0
                p = parent_map.get(b)
                if p is not None and p in child_count:
                    child_count[p] += 1
                protected.add(b)
                retained.append(b)

            for b in reversed(retained):
                tick += 1
                if seen_counts.get(b, 0) >= admit_threshold:
                    resident[b][0] = "main"
                resident[b][1] = tick

            for b in deferred:
                push_leaf(b)
            for b in retained:
                push_leaf(b)

            if is_eval and len(resident) > peak_resident:
                peak_resident = len(resident)

    _assert_prefix_closure(resident, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak={},
        evicted_blocks=total_evicted,
        peak_resident_blocks=peak_resident,
    )


def replay_appid_priority(
    requests: list[ReplayRequestFact],
    parent_map: dict[int, int | None],
    *,
    cap_blocks: int,
    rules: list[AppidRetentionRule],
    protection_cap_ratio: float,
    block_size: int,
    mtp: bool,
    prefix_cache_enabled: bool = True,
    warmup_requests: list[ReplayRequestFact] | None = None,
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
        return _zero_capacity_outcome(requests, prefix_cache_enabled=prefix_cache_enabled)

    rule_map = {r.appid: r for r in rules}
    high_cap = int(cap_blocks * protection_cap_ratio)
    # block -> [tier, expires_at_ns | None, touch_tick, owner_appid | None]
    resident: dict[int, list[Any]] = {}
    child_count: dict[int, int] = {}
    normal_heap: list[tuple[int, int]] = []
    high_heap: list[tuple[int, int]] = []
    expiry_heap: list[tuple[int, int]] = []
    cur_high = 0
    tick = 0

    def push_leaf(b: int) -> None:
        if child_count.get(b, 0) != 0:
            return
        meta = resident.get(b)
        if meta is None:
            return
        if meta[0] == "high":
            heapq.heappush(high_heap, (meta[2], b))
        else:
            heapq.heappush(normal_heap, (meta[2], b))

    def pop_victim(
        heap: list[tuple[int, int]],
        expected_tier: Literal["normal", "high"],
        protected: set[int],
        deferred: list[int],
    ) -> int | None:
        while heap:
            t, b = heapq.heappop(heap)
            meta = resident.get(b)
            if (
                meta is None
                or meta[0] != expected_tier
                or meta[2] != t
                or child_count.get(b, 0) > 0
            ):
                continue
            if b in protected:
                deferred.append(b)
                continue
            return b
        return None

    total_in = total_hit = total_unadmitted = total_evicted = peak_resident = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()
    high_peak: Counter[str] = Counter()
    high_live: Counter[str] = Counter()

    phases: list[tuple[bool, list[ReplayRequestFact]]] = []
    if warmup_requests:
        phases.append((False, warmup_requests))
    phases.append((True, requests))

    for is_eval, batch in phases:
        for req in batch:
            # 1. O(k log C) lazy demotion: expired high blocks revert to normal priority (NOT deleted)
            while expiry_heap and expiry_heap[0][0] <= req.handle_ns:
                exp_ns, b = heapq.heappop(expiry_heap)
                meta = resident.get(b)
                if meta is None or meta[0] != "high" or meta[1] != exp_ns:
                    continue
                owner = meta[3]
                if owner is not None:
                    high_live[owner] = max(0, high_live[owner] - 1)
                meta[0] = "normal"
                meta[1] = None
                meta[3] = None
                cur_high -= 1
                push_leaf(b)

            limit = max(req.local_input_tokens - 1, 0) // block_size
            matched = 0
            for b in req.block_ids[:limit]:
                if b in resident:
                    matched += 1
                else:
                    break
            if is_eval:
                total_in += req.local_input_tokens
                per_in[req.appid] += req.local_input_tokens
                hit = max(matched - int(mtp), 0) * block_size
                total_hit += hit
                per_hit[req.appid] += hit

            # Warmup phase runs neutral LRU (zero future leakage from H1-derived rules)
            if is_eval:
                rule = rule_map.get(req.appid)
                tier = rule.tier if rule is not None else "normal"
                duration_ns = int(rule.protection_duration_ns) if rule is not None else 0
                refresh = rule.refresh_mode if rule is not None else "sliding"
            else:
                tier = "normal"
                duration_ns = 0
                refresh = "sliding"

            protected = set(req.block_ids[:matched])
            retained = list(req.block_ids[:matched])
            deferred: list[int] = []
            if tier != "bypass":
                for b in req.block_ids[matched:]:
                    if b in resident:
                        protected.add(b)
                        retained.append(b)
                        continue
                    if len(resident) >= cap_blocks:
                        victim: int | None = None
                        if cur_high > high_cap:
                            victim = pop_victim(high_heap, "high", protected, deferred)
                        if victim is None:
                            victim = pop_victim(normal_heap, "normal", protected, deferred)
                        if victim is None:
                            victim = pop_victim(high_heap, "high", protected, deferred)
                        if victim is None:
                            if is_eval:
                                total_unadmitted += len(req.block_ids) - len(retained)
                            break
                        v_meta = resident.pop(victim)
                        del child_count[victim]
                        if v_meta[0] == "high":
                            cur_high -= 1
                            if v_meta[3] is not None:
                                high_live[v_meta[3]] = max(0, high_live[v_meta[3]] - 1)
                        p_vic = parent_map.get(victim)
                        if p_vic is not None and p_vic in child_count:
                            child_count[p_vic] -= 1
                            if child_count[p_vic] == 0:
                                push_leaf(p_vic)
                        if is_eval:
                            total_evicted += 1
                    tick += 1
                    resident[b] = ["normal", None, tick, None]
                    child_count[b] = 0
                    p = parent_map.get(b)
                    if p is not None and p in child_count:
                        child_count[p] += 1
                    protected.add(b)
                    retained.append(b)
            elif is_eval:
                total_unadmitted += len(req.block_ids) - matched

            # Update touch ticks leaf-first (preserves leaf-first LRU ordering)
            for b in reversed(retained):
                tick += 1
                resident[b][2] = tick

            # V5.1: Root-to-leaf high-priority promotion so shared shallow system prefixes
            # claim protection quota BEFORE deep per-turn leaf blocks!
            if is_eval and tier == "high" and high_cap > 0:
                for b in retained:
                    meta = resident[b]
                    if meta[0] == "high":
                        if refresh == "sliding":
                            new_exp = req.handle_ns + duration_ns
                            meta[1] = new_exp
                            heapq.heappush(expiry_heap, (new_exp, b))
                    elif cur_high < high_cap:
                        new_exp = req.handle_ns + duration_ns
                        meta[0] = "high"
                        meta[1] = new_exp
                        meta[3] = req.appid
                        cur_high += 1
                        heapq.heappush(expiry_heap, (new_exp, b))
                        high_live[req.appid] += 1
                        if high_live[req.appid] > high_peak[req.appid]:
                            high_peak[req.appid] = high_live[req.appid]

            for b in deferred:
                push_leaf(b)
            for b in retained:
                push_leaf(b)

            if is_eval and len(resident) > peak_resident:
                peak_resident = len(resident)

    _assert_prefix_closure(resident, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak=dict(high_peak),
        evicted_blocks=total_evicted,
        peak_resident_blocks=peak_resident,
    )


def replay_hard_ttl_lru(
    requests: list[ReplayRequestFact],
    parent_map: dict[int, int | None],
    *,
    cap_blocks: int,
    ttl_ns: int,
    mode: Literal["sliding", "fixed"],
    block_size: int,
    mtp: bool,
    prefix_cache_enabled: bool = True,
    warmup_requests: list[ReplayRequestFact] | None = None,
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
        return _zero_capacity_outcome(requests, prefix_cache_enabled=prefix_cache_enabled)

    resident: dict[int, list[int]] = {}  # block -> [touch_tick, expires_at_ns]
    children_map: dict[int, set[int]] = {}
    lru_heap: list[tuple[int, int]] = []
    expiry_heap: list[tuple[int, int]] = []
    tick = 0

    def push_leaf(b: int) -> None:
        meta = resident.get(b)
        if meta is not None and not children_map.get(b):
            heapq.heappush(lru_heap, (meta[0], b))

    def remove_node(b: int) -> None:
        resident.pop(b, None)
        children_map.pop(b, None)
        p = parent_map.get(b)
        if p is not None and p in children_map:
            children_map[p].discard(b)
            if not children_map[p]:
                push_leaf(p)

    def evict_one(protected: set[int], deferred: list[int]) -> bool:
        while lru_heap:
            t, b = heapq.heappop(lru_heap)
            meta = resident.get(b)
            if meta is None or meta[0] != t or children_map.get(b):
                continue
            if b in protected:
                deferred.append(b)
                continue
            remove_node(b)
            return True
        return False

    total_in = total_hit = total_unadmitted = total_evicted = peak_resident = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()

    phases: list[tuple[bool, list[ReplayRequestFact]]] = []
    if warmup_requests:
        phases.append((False, warmup_requests))
    phases.append((True, requests))

    for is_eval, batch in phases:
        for req in batch:
            # Expire blocks with handle_ns >= expires_at_ns + BFS cascade to descendants
            expired_roots: list[int] = []
            while expiry_heap and expiry_heap[0][0] <= req.handle_ns:
                exp_ns, b = heapq.heappop(expiry_heap)
                meta = resident.get(b)
                if meta is None or meta[1] != exp_ns:
                    continue
                expired_roots.append(b)

            if expired_roots:
                to_drop: set[int] = set()
                queue: deque[int] = deque(expired_roots)
                while queue:
                    node = queue.popleft()
                    if node in to_drop or node not in resident:
                        continue
                    to_drop.add(node)
                    for ch in children_map.get(node, ()):
                        if ch not in to_drop:
                            queue.append(ch)
                for node in to_drop:
                    remove_node(node)
                if is_eval:
                    total_evicted += len(to_drop)

            limit = max(req.local_input_tokens - 1, 0) // block_size
            matched = 0
            for b in req.block_ids[:limit]:
                if b in resident:
                    matched += 1
                else:
                    break
            if is_eval:
                total_in += req.local_input_tokens
                per_in[req.appid] += req.local_input_tokens
                hit = max(matched - int(mtp), 0) * block_size
                total_hit += hit
                per_hit[req.appid] += hit

            protected = set(req.block_ids[:matched])
            retained = list(req.block_ids[:matched])
            deferred: list[int] = []
            for b in req.block_ids[matched:]:
                if b in resident:
                    protected.add(b)
                    retained.append(b)
                    continue
                if len(resident) >= cap_blocks:
                    if not evict_one(protected, deferred):
                        if is_eval:
                            total_unadmitted += len(req.block_ids) - len(retained)
                        break
                    if is_eval:
                        total_evicted += 1
                tick += 1
                exp_ns = req.handle_ns + ttl_ns
                resident[b] = [tick, exp_ns]
                children_map[b] = set()
                p = parent_map.get(b)
                if p is not None and p in children_map:
                    children_map[p].add(b)
                heapq.heappush(expiry_heap, (exp_ns, b))
                protected.add(b)
                retained.append(b)

            for b in reversed(retained):
                tick += 1
                resident[b][0] = tick
                if mode == "sliding":
                    exp_ns = req.handle_ns + ttl_ns
                    resident[b][1] = exp_ns
                    heapq.heappush(expiry_heap, (exp_ns, b))

            for b in deferred:
                push_leaf(b)
            for b in retained:
                push_leaf(b)

            if is_eval and len(resident) > peak_resident:
                peak_resident = len(resident)

    _assert_prefix_closure(resident, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak={},
        evicted_blocks=total_evicted,
        peak_resident_blocks=peak_resident,
    )


def expand_comparison_specs(
    submit: ComparisonSubmit,
    layout: KvLayoutSpec,
    effective_block_size: int,
) -> list[dict[str, Any]]:
    """Validate V6 reservation, combination budget <= 128, and expand requested points."""
    if submit.tier_budgets is not None and len(submit.tier_budgets) > 1:
        raise TokenScopeError(
            "V6_TIERED_NOT_ENABLED",
            "Multi-tier L1/L2/L3 simulation is reserved for TokenScope V6",
            422,
        )

    if submit.comparison_kind == "eviction":
        policies: list[PolicyId] = submit.policies or [
            "lru_leaf_v1",
            "fifo_leaf_v1",
            "lfu_leaf_v1",
        ]
        entries: list[dict[str, Any]] = [{"policy_id": p, "params": None} for p in policies]
    elif submit.comparison_kind == "retention_auto":
        policies = submit.policies or [
            "lru_leaf_v1",
            "s3fifo_prefix_v1",
            "freq_admit_lru_v1",
        ]
        entries = [{"policy_id": p, "params": None} for p in policies]
    elif submit.comparison_kind == "retention_appid_priority":
        entries = [
            {"policy_id": "lru_leaf_v1", "params": {"baseline": True}},
            {
                "policy_id": "retention_appid_priority_v1",
                "params": {
                    "protection_cap_ratio": submit.protection_cap_ratio,
                    "validation_mode": submit.validation_mode,
                },
            },
        ]
    else:
        entries = [{"policy_id": "lru_leaf_v1", "params": {"ttl_ns": None, "baseline": True}}]
        for dur in submit.hard_ttl_durations_ns:
            entries.append(
                {
                    "policy_id": "hard_ttl_lru_v1",
                    "params": {"ttl_ns": int(dur), "mode": submit.hard_ttl_mode},
                }
            )

    total_combos = len(submit.precisions) * len(submit.capacities_gb) * len(entries)
    if total_combos > 128:
        raise TokenScopeError(
            "INVALID_ARGUMENT",
            f"Comparison requests {total_combos} combinations, exceeding limit 128",
            422,
        )

    specs: list[dict[str, Any]] = []
    for precision in submit.precisions:
        for cap_gb in submit.capacities_gb:
            calc = compute_block_capacity(layout, precision, cap_gb, effective_block_size)
            for entry in entries:
                specs.append(
                    {
                        "precision": precision,
                        "capacity_gb": cap_gb,
                        "capacity_bytes": calc.capacity_bytes,
                        "charged_block_capacity": calc.charged_block_capacity,
                        "policy_id": entry["policy_id"],
                        "params": entry["params"],
                    }
                )
    return specs


def evaluate_comparison_point(
    *,
    spec: dict[str, Any],
    scope_id: str,
    facts_digest: str,
    layout_id: str,
    validation_mode: ValidationMode,
    eval_requests: list[ReplayRequestFact],
    parent_map: dict[int, int | None],
    block_size: int,
    mtp: bool,
    prefix_cache_enabled: bool,
    appid_rules: list[AppidRetentionRule],
    protection_cap_ratio: float,
    baseline_cache: dict[int, ReplayOutcome],
    memo: dict[tuple[Any, ...], ReplayOutcome],
    warmup_requests: list[ReplayRequestFact] | None = None,
    total_unique_blocks: int | None = None,
    infinite_ref: ReplayOutcome | None = None,
) -> ComparisonPoint:
    cap_blocks: int = spec["charged_block_capacity"]
    policy_id: str = spec["policy_id"]
    params: dict[str, Any] | None = spec["params"]
    precision: Precision = spec["precision"]
    cap_gb: str = spec["capacity_gb"]

    is_saturated = (
        prefix_cache_enabled
        and total_unique_blocks is not None
        and total_unique_blocks > 0
        and cap_blocks >= total_unique_blocks
    )
    has_bypass_rule = any(r.tier == "bypass" for r in appid_rules)

    # Exact saturation short-circuit: when C >= U_total, capacity eviction can never occur.
    if is_saturated and policy_id in (
        "lru_leaf_v1",
        "fifo_leaf_v1",
        "lfu_leaf_v1",
        "s3fifo_prefix_v1",
        "freq_admit_lru_v1",
    ):
        memo_key: tuple[Any, ...] = ("saturated_infinite",)
    elif is_saturated and policy_id == "retention_appid_priority_v1" and not has_bypass_rule:
        memo_key = ("saturated_infinite",)
    elif is_saturated and policy_id == "retention_appid_priority_v1":
        memo_key = ("saturated_appid_bypass", policy_id)
    elif is_saturated and policy_id == "hard_ttl_lru_v1":
        memo_key = (
            "saturated_ttl",
            policy_id,
            params.get("ttl_ns") if params else None,
            params.get("mode") if params else None,
        )
    else:
        memo_key = (
            policy_id,
            cap_blocks,
            params.get("ttl_ns") if params else None,
            params.get("mode") if params else None,
        )

    if memo_key == ("saturated_infinite",) and infinite_ref is not None:
        outcome = infinite_ref
        if policy_id == "lru_leaf_v1":
            baseline_cache[cap_blocks] = outcome
    elif memo_key in memo:
        outcome = memo[memo_key]
        if policy_id == "lru_leaf_v1":
            baseline_cache[cap_blocks] = outcome
    else:
        if memo_key == ("saturated_infinite",):
            outcome = replay_infinite_reference(
                eval_requests,
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_cache_enabled,
                warmup_requests=warmup_requests,
            )
            if policy_id == "lru_leaf_v1":
                baseline_cache[cap_blocks] = outcome
        elif policy_id in ("lru_leaf_v1", "fifo_leaf_v1", "lfu_leaf_v1"):
            outcome = replay_basic_eviction(
                eval_requests,
                parent_map,
                cap_blocks=cap_blocks,
                policy=policy_id,  # type: ignore[arg-type]
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_cache_enabled,
                warmup_requests=warmup_requests,
            )
            if policy_id == "lru_leaf_v1":
                baseline_cache[cap_blocks] = outcome
        elif policy_id == "s3fifo_prefix_v1":
            outcome = replay_s3fifo_prefix(
                eval_requests,
                parent_map,
                cap_blocks=cap_blocks,
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_cache_enabled,
                warmup_requests=warmup_requests,
            )
        elif policy_id == "freq_admit_lru_v1":
            outcome = replay_freq_admit_lru(
                eval_requests,
                parent_map,
                cap_blocks=cap_blocks,
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_cache_enabled,
                warmup_requests=warmup_requests,
            )
        elif policy_id == "retention_appid_priority_v1":
            outcome = replay_appid_priority(
                eval_requests,
                parent_map,
                cap_blocks=cap_blocks,
                rules=appid_rules,
                protection_cap_ratio=protection_cap_ratio,
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_cache_enabled,
                warmup_requests=warmup_requests,
            )
        elif policy_id == "hard_ttl_lru_v1":
            assert params is not None
            outcome = replay_hard_ttl_lru(
                eval_requests,
                parent_map,
                cap_blocks=cap_blocks,
                ttl_ns=int(params["ttl_ns"]),
                mode=params["mode"],
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_cache_enabled,
                warmup_requests=warmup_requests,
            )
        else:
            raise TokenScopeError("INVALID_ARGUMENT", f"Unsupported policy {policy_id}", 422)
        memo[memo_key] = outcome

    breakdown: list[AppidBreakdownRow] | None = None
    if policy_id == "retention_appid_priority_v1":
        base = baseline_cache.get(cap_blocks)
        if base is None:
            if is_saturated and infinite_ref is not None:
                base = infinite_ref
            else:
                base = replay_basic_eviction(
                    eval_requests,
                    parent_map,
                    cap_blocks=cap_blocks,
                    policy="lru_leaf_v1",
                    block_size=block_size,
                    mtp=mtp,
                    prefix_cache_enabled=prefix_cache_enabled,
                    warmup_requests=warmup_requests,
                )
            baseline_cache[cap_blocks] = base
        rule_map = {r.appid: r for r in appid_rules}
        breakdown = []
        for appid in sorted(outcome.per_appid_input):
            inp = outcome.per_appid_input[appid]
            b_hit = base.per_appid_hit.get(appid, 0)
            c_hit = outcome.per_appid_hit.get(appid, 0)
            b_rate = (b_hit / inp) if inp > 0 else None
            c_rate = (c_hit / inp) if inp > 0 else None
            delta = (
                ((c_rate - b_rate) * 100.0) if (b_rate is not None and c_rate is not None) else None
            )
            r = rule_map.get(appid)
            breakdown.append(
                AppidBreakdownRow(
                    appid=appid,
                    tier=r.tier if r is not None else "normal",
                    protection_duration_ns=r.protection_duration_ns if r is not None else "0",
                    input_tokens=str(inp),
                    baseline_hit_tokens=str(b_hit),
                    candidate_hit_tokens=str(c_hit),
                    baseline_hit_rate=b_rate,
                    candidate_hit_rate=c_rate,
                    delta_pp=delta,
                    protected_blocks_peak=str(outcome.per_appid_high_peak.get(appid, 0)),
                )
            )

    hit_rate = (outcome.hit_tokens / outcome.input_tokens) if outcome.input_tokens > 0 else None
    evictions_per_req = (
        (outcome.evicted_blocks / outcome.request_count) if outcome.request_count > 0 else 0.0
    )
    return ComparisonPoint(
        scope_id=scope_id,
        facts_digest=facts_digest,
        policy_id=policy_id,
        policy_version=REPLAY_MODEL_VERSION,
        validation_mode=validation_mode,
        layout_id=layout_id,
        precision=precision,
        capacity_gb=cap_gb,
        capacity_bytes=str(spec["capacity_bytes"]),
        charged_block_capacity=str(cap_blocks),
        input_tokens=str(outcome.input_tokens),
        hit_tokens=str(outcome.hit_tokens),
        hit_rate=hit_rate,
        request_count=str(outcome.request_count),
        unadmitted_blocks=str(outcome.unadmitted_blocks),
        evicted_blocks=str(outcome.evicted_blocks),
        evictions_per_request=evictions_per_req,
        peak_resident_blocks=str(outcome.peak_resident_blocks),
        saturated_at_capacity=is_saturated,
        status="computed",
        retention_parameters=params,
        appid_breakdown=breakdown,
        tiered_stats=None,
    )
