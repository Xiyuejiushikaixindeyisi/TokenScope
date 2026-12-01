"""Deterministic representative UUID selection and conservative MAD outlier detection."""

import hashlib
from dataclasses import dataclass

from tokenscope.kv_workbench.contracts import OutlierStatus, UuidTrafficSummary

ABS_FLOORS: dict[str, float] = {
    "requests_per_second": 0.25,
    "input_tokens_per_second": 500.0,
    "mean_prompt_tokens": 1000.0,
}


@dataclass(frozen=True)
class SelectionOutcome:
    outlier_status: OutlierStatus
    representative_uuid: str | None
    outlier_uuids: list[str]
    selected_uuids: list[str]
    summaries: list[UuidTrafficSummary]


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _deterministic_draw(seed: str, uuids: list[str]) -> str:
    return min(
        uuids,
        key=lambda u: (hashlib.sha256(f"{seed}\x00{u}".encode()).hexdigest(), u),
    )


def _select_medoid(pool: list[UuidTrafficSummary], selection_seed: str) -> str:
    """Pick the instance closest to the multi-dimensional median (standardized L1 medoid)."""
    if len(pool) == 1:
        return pool[0].instance_uuid

    metric_stats: dict[str, tuple[float, float]] = {}
    for metric_name, abs_floor in ABS_FLOORS.items():
        vals = [
            float(getattr(s, metric_name)) for s in pool if getattr(s, metric_name) is not None
        ]
        if not vals:
            continue
        med = _median(vals)
        mad = _median([abs(v - med) for v in vals])
        scale = mad if mad > 0.0 else max(abs(med), abs_floor, 1e-9)
        metric_stats[metric_name] = (med, scale)

    def _medoid_key(summary: UuidTrafficSummary) -> tuple[float, str, str]:
        dists: list[float] = []
        for metric_name, (med, scale) in metric_stats.items():
            raw = getattr(summary, metric_name)
            if raw is not None:
                dists.append(abs(float(raw) - med) / scale)
        score = (sum(dists) / len(dists)) if dists else float("inf")
        tie = hashlib.sha256(f"{selection_seed}\x00{summary.instance_uuid}".encode()).hexdigest()
        return (round(score, 12), tie, summary.instance_uuid)

    return min(pool, key=_medoid_key).instance_uuid


def select_instances(
    summaries: list[UuidTrafficSummary],
    selection_seed: str,
    *,
    max_outliers: int = 2,
) -> SelectionOutcome:
    """Apply conservative-mad-v1: pick 1 Medoid representative + at most 2 clear outliers."""
    if not summaries:
        return SelectionOutcome(
            outlier_status="insufficient_evidence",
            representative_uuid=None,
            outlier_uuids=[],
            selected_uuids=[],
            summaries=[],
        )

    ordered = sorted(summaries, key=lambda s: s.instance_uuid)

    if len(ordered) < 5:
        representative = _select_medoid(ordered, selection_seed)
        updated = [
            s.model_copy(update={"is_representative": s.instance_uuid == representative})
            for s in ordered
        ]
        return SelectionOutcome(
            outlier_status="insufficient_evidence",
            representative_uuid=representative,
            outlier_uuids=[],
            selected_uuids=[representative],
            summaries=updated,
        )

    reasons_by_uuid: dict[str, list[str]] = {s.instance_uuid: [] for s in ordered}
    score_by_uuid: dict[str, float] = {s.instance_uuid: 0.0 for s in ordered}
    any_metric_evaluated = False

    for metric_name, abs_floor in ABS_FLOORS.items():
        pairs = [
            (s.instance_uuid, getattr(s, metric_name))
            for s in ordered
            if getattr(s, metric_name) is not None
        ]
        if len(pairs) < 5:
            continue
        any_metric_evaluated = True
        vals = [float(v) for _, v in pairs]
        med = _median(vals)
        mad = _median([abs(x - med) for x in vals])

        for uuid, raw_val in pairs:
            x = float(raw_val)
            diff = abs(x - med)
            triggered = False
            score = 0.0
            if mad > 0.0:
                robust_z = 0.67449 * diff / mad
                ratio = max(x, med) / max(min(x, med), 1e-9)
                if robust_z > 3.5 and ratio >= 2.0 and diff >= abs_floor:
                    triggered = True
                    score = robust_z
            elif med > 0.0:
                ratio = max(x, med) / max(min(x, med), 1e-9)
                if ratio >= 3.0 and diff >= 2.0 * abs_floor:
                    triggered = True
                    score = ratio
            else:
                if x >= 2.0 * abs_floor:
                    triggered = True
                    score = x / max(abs_floor, 1e-9)

            if triggered:
                reasons_by_uuid[uuid].append(f"{metric_name}:score={score:.2f}")
                score_by_uuid[uuid] = max(score_by_uuid[uuid], score)

    if not any_metric_evaluated:
        representative = _select_medoid(ordered, selection_seed)
        updated = [
            s.model_copy(update={"is_representative": s.instance_uuid == representative})
            for s in ordered
        ]
        return SelectionOutcome(
            outlier_status="insufficient_evidence",
            representative_uuid=representative,
            outlier_uuids=[],
            selected_uuids=[representative],
            summaries=updated,
        )

    non_outlier_pool = [s for s in ordered if not reasons_by_uuid[s.instance_uuid]]
    representative = _select_medoid(non_outlier_pool or ordered, selection_seed)

    flagged = [u for u in reasons_by_uuid if reasons_by_uuid[u] and u != representative]
    flagged.sort(key=lambda u: (-score_by_uuid[u], u))
    outliers = flagged[:max_outliers]
    outlier_set = set(outliers)
    selected = [representative, *outliers]

    updated = [
        s.model_copy(
            update={
                "is_representative": s.instance_uuid == representative,
                "is_outlier": s.instance_uuid in outlier_set
                or (s.instance_uuid == representative and bool(reasons_by_uuid[s.instance_uuid])),
                "outlier_reasons": reasons_by_uuid[s.instance_uuid],
            }
        )
        for s in ordered
    ]

    any_flagged = bool(outliers) or bool(reasons_by_uuid[representative])
    return SelectionOutcome(
        outlier_status="found" if any_flagged else "none",
        representative_uuid=representative,
        outlier_uuids=outliers,
        selected_uuids=selected,
        summaries=updated,
    )
