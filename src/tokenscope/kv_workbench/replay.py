"""Deterministic prefix-closed replay engine (B3 eviction + B4 3-mode retention)."""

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


def _assert_prefix_closure(
    resident: set[int] | dict[int, Any], parent_map: dict[int, int | None]
) -> None:
    for b in resident:
        p = parent_map.get(b)
        if p is not None and p not in resident:
            raise AssertionError(f"Prefix closure violated: block {b} missing parent {p}")


def _children_counts(
    resident: set[int] | dict[int, Any], parent_map: dict[int, int | None]
) -> dict[int, int]:
    counts = {b: 0 for b in resident}
    for b in resident:
        p = parent_map.get(b)
        if p in counts:
            counts[p] += 1
    return counts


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
) -> ReplayOutcome:
    seen: set[int] = set()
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
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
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
        )

    resident: dict[int, list[int]] = {}  # block_id -> [touch_tick, admit_tick, freq]
    tick = 0
    total_in = total_hit = total_unadmitted = 0
    per_in = Counter()
    per_hit: Counter[str] = Counter()

    for req in requests:
        total_in += req.local_input_tokens
        per_in[req.appid] += req.local_input_tokens
        limit = max(req.local_input_tokens - 1, 0) // block_size
        matched = 0
        for b in req.block_ids[:limit]:
            if b in resident:
                matched += 1
            else:
                break
        hit = max(matched - int(mtp), 0) * block_size
        total_hit += hit
        per_hit[req.appid] += hit

        protected = set(req.block_ids[:matched])
        retained = list(req.block_ids[:matched])
        for b in req.block_ids[matched:]:
            if b in resident:
                protected.add(b)
                retained.append(b)
                continue
            if len(resident) >= cap_blocks:
                cc = _children_counts(resident, parent_map)
                cands = [x for x in resident if x not in protected and cc[x] == 0]
                if not cands:
                    total_unadmitted += len(req.block_ids) - len(retained)
                    break
                if policy == "lru_leaf_v1":
                    victim = min(cands, key=lambda x: (resident[x][0], x))
                elif policy == "fifo_leaf_v1":
                    victim = min(cands, key=lambda x: (resident[x][1], x))
                else:
                    victim = min(cands, key=lambda x: (resident[x][2], resident[x][0], x))
                del resident[victim]
            tick += 1
            resident[b] = [tick, tick, 0]
            protected.add(b)
            retained.append(b)

        for b in reversed(retained):
            tick += 1
            resident[b][0] = tick
            resident[b][2] += 1

    _assert_prefix_closure(resident, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak={},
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
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
        return replay_basic_eviction(
            requests,
            parent_map,
            cap_blocks=0,
            policy="lru_leaf_v1",
            block_size=block_size,
            mtp=mtp,
            prefix_cache_enabled=prefix_cache_enabled,
        )

    small_cap = max(1, int(cap_blocks * small_ratio)) if cap_blocks >= 2 else 0
    main_cap = cap_blocks - small_cap
    ghost_cap = max(1, main_cap)

    small: deque[int] = deque()
    main: deque[int] = deque()
    ghost: deque[int] = deque()
    ghost_set: set[int] = set()
    freq: dict[int, int] = {}
    where: dict[int, Literal["small", "main"]] = {}

    def promote_with_ancestors(b: int) -> None:
        chain: list[int] = []
        cur: int | None = b
        while cur is not None and where.get(cur) == "small":
            chain.append(cur)
            cur = parent_map.get(cur)
        for node in reversed(chain):
            small.remove(node)
            main.append(node)
            where[node] = "main"
            freq[node] = 0

    def evict_one(protected: set[int]) -> bool:
        for _ in range(len(small) + len(main) + 8):
            cc = _children_counts(where, parent_map)
            if len(small) > small_cap or (len(small) > 0 and len(main) < main_cap):
                progressed = False
                for _i in range(len(small)):
                    x = small.popleft()
                    if x in protected or cc.get(x, 0) > 0:
                        small.append(x)
                        continue
                    if freq[x] >= 1:
                        main.append(x)
                        where[x] = "main"
                        freq[x] = 0
                        p = parent_map.get(x)
                        if p is not None and where.get(p) == "small":
                            promote_with_ancestors(p)
                        progressed = True
                        break
                    del where[x]
                    del freq[x]
                    if x not in ghost_set:
                        ghost.append(x)
                        ghost_set.add(x)
                        while len(ghost) > ghost_cap:
                            ghost_set.discard(ghost.popleft())
                    return True
                if progressed:
                    continue

            if len(main) > 0:
                found_leaf = False
                for _i in range(len(main)):
                    x = main.popleft()
                    if x in protected or cc.get(x, 0) > 0:
                        main.append(x)
                        continue
                    found_leaf = True
                    if freq[x] >= 1:
                        freq[x] -= 1
                        main.append(x)
                    else:
                        del where[x]
                        del freq[x]
                        return True
                if not found_leaf:
                    for _i in range(len(small)):
                        x = small.popleft()
                        if x in protected or cc.get(x, 0) > 0:
                            small.append(x)
                            continue
                        del where[x]
                        del freq[x]
                        return True
                    return False
            else:
                return False
        return False

    total_in = total_hit = total_unadmitted = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()

    for req in requests:
        total_in += req.local_input_tokens
        per_in[req.appid] += req.local_input_tokens
        limit = max(req.local_input_tokens - 1, 0) // block_size
        matched = 0
        for b in req.block_ids[:limit]:
            if b in where:
                matched += 1
            else:
                break
        hit = max(matched - int(mtp), 0) * block_size
        total_hit += hit
        per_hit[req.appid] += hit

        protected = set(req.block_ids[:matched])
        for b in req.block_ids[:matched]:
            freq[b] = min(3, freq[b] + 1)

        retained = list(req.block_ids[:matched])
        for b in req.block_ids[matched:]:
            if b in where:
                protected.add(b)
                retained.append(b)
                continue
            while len(where) >= cap_blocks:
                if not evict_one(protected):
                    break
            if len(where) >= cap_blocks:
                total_unadmitted += len(req.block_ids) - len(retained)
                break
            if b in ghost_set:
                ghost_set.discard(b)
                try:
                    ghost.remove(b)
                except ValueError:
                    pass
                main.append(b)
                where[b] = "main"
                p = parent_map.get(b)
                if p is not None and where.get(p) == "small":
                    promote_with_ancestors(p)
            elif small_cap > 0:
                small.append(b)
                where[b] = "small"
            else:
                main.append(b)
                where[b] = "main"
            freq[b] = 0
            protected.add(b)
            retained.append(b)

    _assert_prefix_closure(where, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak={},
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
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
        return replay_basic_eviction(
            requests,
            parent_map,
            cap_blocks=0,
            policy="lru_leaf_v1",
            block_size=block_size,
            mtp=mtp,
            prefix_cache_enabled=prefix_cache_enabled,
        )

    trial_cap = max(1, int(cap_blocks * trial_ratio)) if cap_blocks >= 2 else 0
    meta_cap = max(64, cap_blocks * 4)
    seen_counts: dict[int, int] = {}
    seen_order: deque[int] = deque()
    resident: dict[int, tuple[Literal["trial", "main"], int]] = {}  # block -> (zone, touch)
    tick = 0
    total_in = total_hit = total_unadmitted = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()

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

    for req in requests:
        total_in += req.local_input_tokens
        per_in[req.appid] += req.local_input_tokens
        limit = max(req.local_input_tokens - 1, 0) // block_size
        matched = 0
        for b in req.block_ids[:limit]:
            if b in resident:
                matched += 1
            else:
                break
        hit = max(matched - int(mtp), 0) * block_size
        total_hit += hit
        per_hit[req.appid] += hit

        protected = set(req.block_ids[:matched])
        retained = list(req.block_ids[:matched])
        for b in req.block_ids[:matched]:
            cnt = record_meta(b)
            if cnt >= admit_threshold:
                resident[b] = ("main", resident[b][1])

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
                cc = _children_counts(resident, parent_map)
                trial_cands = [
                    x
                    for x, (z, _) in resident.items()
                    if x not in protected and cc[x] == 0 and z == "trial"
                ]
                main_cands = [
                    x
                    for x, (z, _) in resident.items()
                    if x not in protected and cc[x] == 0 and z == "main"
                ]
                if trial_cands:
                    victim = min(trial_cands, key=lambda x: (resident[x][1], x))
                elif target_zone == "main" and main_cands:
                    victim = min(main_cands, key=lambda x: (resident[x][1], x))
                else:
                    # Cold block denied entry into protected main zone
                    total_unadmitted += len(req.block_ids) - len(retained)
                    break
                del resident[victim]
            tick += 1
            resident[b] = (target_zone, tick)
            protected.add(b)
            retained.append(b)

        for b in reversed(retained):
            tick += 1
            zone = resident[b][0]
            if seen_counts.get(b, 0) >= admit_threshold:
                zone = "main"
            resident[b] = (zone, tick)

    _assert_prefix_closure(resident, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak={},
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
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
        return replay_basic_eviction(
            requests,
            parent_map,
            cap_blocks=0,
            policy="lru_leaf_v1",
            block_size=block_size,
            mtp=mtp,
            prefix_cache_enabled=prefix_cache_enabled,
        )

    rule_map = {r.appid: r for r in rules}
    high_cap = int(cap_blocks * protection_cap_ratio)
    # block -> [tier, expires_at_ns | None, touch_tick, owner_appid | None]
    resident: dict[int, list[Any]] = {}
    tick = 0
    total_in = total_hit = total_unadmitted = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()
    high_peak: Counter[str] = Counter()
    high_live: Counter[str] = Counter()

    for req in requests:
        # 1. Lazy demotion (NOT deletion!): expired high blocks revert to normal priority
        for meta in resident.values():
            if meta[0] == "high" and meta[1] is not None and req.handle_ns >= meta[1]:
                owner = meta[3]
                if owner is not None:
                    high_live[owner] = max(0, high_live[owner] - 1)
                meta[0] = "normal"
                meta[1] = None
                meta[3] = None

        total_in += req.local_input_tokens
        per_in[req.appid] += req.local_input_tokens
        limit = max(req.local_input_tokens - 1, 0) // block_size
        matched = 0
        for b in req.block_ids[:limit]:
            if b in resident:
                matched += 1
            else:
                break
        hit = max(matched - int(mtp), 0) * block_size
        total_hit += hit
        per_hit[req.appid] += hit

        rule = rule_map.get(req.appid)
        tier = rule.tier if rule is not None else "normal"
        duration_ns = int(rule.protection_duration_ns) if rule is not None else 0
        refresh = rule.refresh_mode if rule is not None else "sliding"

        protected = set(req.block_ids[:matched])
        retained = list(req.block_ids[:matched])
        if tier != "bypass":
            for b in req.block_ids[matched:]:
                if b in resident:
                    protected.add(b)
                    retained.append(b)
                    continue
                if len(resident) >= cap_blocks:
                    cc = _children_counts(resident, parent_map)
                    cur_high = sum(1 for m in resident.values() if m[0] == "high")
                    normal_cands = [
                        x
                        for x, m in resident.items()
                        if x not in protected and cc[x] == 0 and m[0] == "normal"
                    ]
                    high_cands = [
                        x
                        for x, m in resident.items()
                        if x not in protected and cc[x] == 0 and m[0] == "high"
                    ]
                    if (cur_high > high_cap or not normal_cands) and high_cands:
                        victim = min(high_cands, key=lambda x: (resident[x][2], x))
                    elif normal_cands:
                        victim = min(normal_cands, key=lambda x: (resident[x][2], x))
                    else:
                        total_unadmitted += len(req.block_ids) - len(retained)
                        break
                    v_meta = resident.pop(victim)
                    if v_meta[0] == "high" and v_meta[3] is not None:
                        high_live[v_meta[3]] = max(0, high_live[v_meta[3]] - 1)
                tick += 1
                resident[b] = ["normal", None, tick, None]
                protected.add(b)
                retained.append(b)
        else:
            total_unadmitted += len(req.block_ids) - matched

        for b in reversed(retained):
            tick += 1
            meta = resident[b]
            meta[2] = tick
            if tier == "high" and high_cap > 0:
                cur_high = sum(1 for m in resident.values() if m[0] == "high")
                if meta[0] == "high":
                    if refresh == "sliding":
                        meta[1] = req.handle_ns + duration_ns
                elif cur_high < high_cap:
                    meta[0] = "high"
                    meta[1] = req.handle_ns + duration_ns
                    meta[3] = req.appid
                    high_live[req.appid] += 1
                    if high_live[req.appid] > high_peak[req.appid]:
                        high_peak[req.appid] = high_live[req.appid]

    _assert_prefix_closure(resident, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak=dict(high_peak),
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
) -> ReplayOutcome:
    if not prefix_cache_enabled or cap_blocks <= 0:
        return replay_basic_eviction(
            requests,
            parent_map,
            cap_blocks=0,
            policy="lru_leaf_v1",
            block_size=block_size,
            mtp=mtp,
            prefix_cache_enabled=prefix_cache_enabled,
        )

    resident: dict[int, list[int]] = {}  # block -> [touch_tick, expires_at_ns]
    tick = 0
    total_in = total_hit = total_unadmitted = 0
    per_in: Counter[str] = Counter()
    per_hit: Counter[str] = Counter()

    for req in requests:
        # Expire blocks with handle_ns >= expires_at_ns + cascade to descendants for closure
        expired = {b for b, m in resident.items() if req.handle_ns >= m[1]}
        if expired:
            changed = True
            while changed:
                changed = False
                for b in list(resident):
                    if b not in expired and parent_map.get(b) in expired:
                        expired.add(b)
                        changed = True
            for b in expired:
                del resident[b]

        total_in += req.local_input_tokens
        per_in[req.appid] += req.local_input_tokens
        limit = max(req.local_input_tokens - 1, 0) // block_size
        matched = 0
        for b in req.block_ids[:limit]:
            if b in resident:
                matched += 1
            else:
                break
        hit = max(matched - int(mtp), 0) * block_size
        total_hit += hit
        per_hit[req.appid] += hit

        protected = set(req.block_ids[:matched])
        retained = list(req.block_ids[:matched])
        for b in req.block_ids[matched:]:
            if b in resident:
                protected.add(b)
                retained.append(b)
                continue
            if len(resident) >= cap_blocks:
                cc = _children_counts(resident, parent_map)
                cands = [x for x in resident if x not in protected and cc[x] == 0]
                if not cands:
                    total_unadmitted += len(req.block_ids) - len(retained)
                    break
                victim = min(cands, key=lambda x: (resident[x][0], x))
                del resident[victim]
            tick += 1
            resident[b] = [tick, req.handle_ns + ttl_ns]
            protected.add(b)
            retained.append(b)

        for b in reversed(retained):
            tick += 1
            resident[b][0] = tick
            if mode == "sliding":
                resident[b][1] = req.handle_ns + ttl_ns

    _assert_prefix_closure(resident, parent_map)
    return ReplayOutcome(
        input_tokens=total_in,
        hit_tokens=total_hit,
        request_count=len(requests),
        unadmitted_blocks=total_unadmitted,
        per_appid_input=dict(per_in),
        per_appid_hit=dict(per_hit),
        per_appid_high_peak={},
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
) -> ComparisonPoint:
    cap_blocks: int = spec["charged_block_capacity"]
    policy_id: str = spec["policy_id"]
    params: dict[str, Any] | None = spec["params"]
    precision: Precision = spec["precision"]
    cap_gb: str = spec["capacity_gb"]

    memo_key = (
        policy_id,
        cap_blocks,
        params.get("ttl_ns") if params else None,
        params.get("mode") if params else None,
    )
    if memo_key in memo:
        outcome = memo[memo_key]
    else:
        if policy_id in ("lru_leaf_v1", "fifo_leaf_v1", "lfu_leaf_v1"):
            outcome = replay_basic_eviction(
                eval_requests,
                parent_map,
                cap_blocks=cap_blocks,
                policy=policy_id,  # type: ignore[arg-type]
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_cache_enabled,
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
            )
        elif policy_id == "freq_admit_lru_v1":
            outcome = replay_freq_admit_lru(
                eval_requests,
                parent_map,
                cap_blocks=cap_blocks,
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_cache_enabled,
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
            )
        else:
            raise TokenScopeError("INVALID_ARGUMENT", f"Unsupported policy {policy_id}", 422)
        memo[memo_key] = outcome

    breakdown: list[AppidBreakdownRow] | None = None
    if policy_id == "retention_appid_priority_v1":
        base = baseline_cache.get(cap_blocks)
        if base is None:
            base = replay_basic_eviction(
                eval_requests,
                parent_map,
                cap_blocks=cap_blocks,
                policy="lru_leaf_v1",
                block_size=block_size,
                mtp=mtp,
                prefix_cache_enabled=prefix_cache_enabled,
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
        status="computed",
        retention_parameters=params,
        appid_breakdown=breakdown,
        tiered_stats=None,
    )
