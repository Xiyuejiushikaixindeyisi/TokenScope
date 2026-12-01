"""Resource limits, cgroup v1/v2 memory accounting and structured telemetry (B0)."""

import os
import resource
import shutil
from pathlib import Path
from typing import Any

from tokenscope.errors import TokenScopeError

# Kernel sentinel values >= 2^60 (~1 EiB) denote "unlimited" in cgroup v1.
CGROUP_V1_UNLIMITED_THRESHOLD = 1 << 60


def configure_process(cpu_budget: int) -> None:
    if cpu_budget <= 0:
        raise TokenScopeError("INVALID_CPU_BUDGET", "CPU budget must be positive", 422)
    for name in (
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    ):
        os.environ[name] = "1"
    os.environ["RAYON_NUM_THREADS"] = str(cpu_budget)
    if hasattr(os, "sched_getaffinity"):
        available = sorted(os.sched_getaffinity(0))
        os.sched_setaffinity(0, available[:cpu_budget])


def ensure_sqlite_tmpdir(state_root: Path | None = None) -> Path | None:
    """Ensure SQLITE_TMPDIR points to a writable directory outside small /tmp tmpfs."""
    raw = os.environ.get("SQLITE_TMPDIR", "").strip()
    if raw:
        target = Path(raw)
    elif state_root is not None:
        target = state_root / ".sqlite_tmp"
        os.environ["SQLITE_TMPDIR"] = str(target)
    else:
        return None
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    return target


def _read_int(path: Path) -> int | None:
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not text or text == "max":
        return None
    try:
        value = int(text)
    except ValueError:
        return None
    return value if value >= 0 else None


def _read_kv_file(path: Path) -> dict[str, int]:
    result: dict[str, int] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2:
                try:
                    result[parts[0]] = int(parts[1])
                except ValueError:
                    continue
    except OSError:
        pass
    return result


def read_cgroup_memory(cgroup_root: Path = Path("/sys/fs/cgroup")) -> dict[str, Any]:
    """Read cgroup v2 or cgroup v1 memory metrics without mixing RSS and page cache."""
    # cgroup v2 unified hierarchy
    v2_max = cgroup_root / "memory.max"
    v2_cur = cgroup_root / "memory.current"
    if v2_max.is_file() and v2_cur.is_file():
        limit = _read_int(v2_max)
        usage = _read_int(v2_cur)
        stat = _read_kv_file(cgroup_root / "memory.stat")
        events = _read_kv_file(cgroup_root / "memory.events")
        max_usage = _read_int(cgroup_root / "memory.peak")
        anon = stat.get("anon")
        file_cache = stat.get("file")
        oom_kill = events.get("oom_kill")
        return {
            "version": "v2",
            "limit_bytes": str(limit) if limit is not None else None,
            "usage_bytes": str(usage) if usage is not None else None,
            "rss_bytes": str(anon) if anon is not None else None,
            "file_cache_bytes": str(file_cache) if file_cache is not None else None,
            "max_usage_bytes": str(max_usage) if max_usage is not None else None,
            "failcnt": str(events["high"]) if "high" in events else None,
            "oom_killed_observed": (oom_kill > 0) if oom_kill is not None else None,
            "_limit_int": limit,
            "_usage_int": usage,
            "_reclaimable_int": stat.get("inactive_file", 0),
        }

    # cgroup v1 memory controller
    v1_dir = cgroup_root / "memory"
    v1_limit_file = v1_dir / "memory.limit_in_bytes"
    v1_usage_file = v1_dir / "memory.usage_in_bytes"
    if v1_limit_file.is_file() and v1_usage_file.is_file():
        raw_limit = _read_int(v1_limit_file)
        limit = (
            raw_limit
            if raw_limit is not None and raw_limit < CGROUP_V1_UNLIMITED_THRESHOLD
            else None
        )
        usage = _read_int(v1_usage_file)
        max_usage = _read_int(v1_dir / "memory.max_usage_in_bytes")
        failcnt = _read_int(v1_dir / "memory.failcnt")
        stat = _read_kv_file(v1_dir / "memory.stat")
        rss = stat.get("total_rss", stat.get("rss"))
        file_cache = stat.get("total_cache", stat.get("cache"))
        reclaimable = stat.get("total_inactive_file", stat.get("inactive_file", 0))
        oom_ctrl = _read_kv_file(v1_dir / "memory.oom_control")
        oom_kill = oom_ctrl.get("oom_kill")
        return {
            "version": "v1",
            "limit_bytes": str(limit) if limit is not None else None,
            "usage_bytes": str(usage) if usage is not None else None,
            "rss_bytes": str(rss) if rss is not None else None,
            "file_cache_bytes": str(file_cache) if file_cache is not None else None,
            "max_usage_bytes": str(max_usage) if max_usage is not None else None,
            "failcnt": str(failcnt) if failcnt is not None else None,
            "oom_killed_observed": (oom_kill > 0) if oom_kill is not None else None,
            "_limit_int": limit,
            "_usage_int": usage,
            "_reclaimable_int": reclaimable,
        }

    return {
        "version": "none",
        "limit_bytes": None,
        "usage_bytes": None,
        "rss_bytes": None,
        "file_cache_bytes": None,
        "max_usage_bytes": None,
        "failcnt": None,
        "oom_killed_observed": None,
        "_limit_int": None,
        "_usage_int": None,
        "_reclaimable_int": 0,
    }


def available_memory(
    *,
    cgroup_root: Path = Path("/sys/fs/cgroup"),
    meminfo_path: Path = Path("/proc/meminfo"),
) -> int:
    """Include visible cgroup v2 or v1 memory limits; never assume host RAM belongs to this job."""
    available = 0
    for line in meminfo_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("MemAvailable:"):
            available = int(line.split()[1]) * 1024
            break

    cg = read_cgroup_memory(cgroup_root)
    limit = cg["_limit_int"]
    usage = cg["_usage_int"]
    reclaimable = cg["_reclaimable_int"]
    if limit is not None and usage is not None:
        # In cgroup v1/v2, inactive file cache is reclaimable; never exceed container limit.
        effective_used = max(0, usage - min(reclaimable, usage))
        cgroup_available = max(0, limit - effective_used)
        available = min(available, cgroup_available) if available > 0 else cgroup_available

    if available <= 0:
        raise TokenScopeError("RESOURCE_ENFORCEMENT_UNAVAILABLE", "No available memory bound", 503)
    return available


def current_process_rss() -> int:
    try:
        return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except OSError:
        return 0


def process_vm_peak() -> int | None:
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmPeak:"):
                return int(line.split()[1]) * 1024
    except OSError:
        pass
    return None


def state_free_bytes(path: Path) -> int:
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return 0


def collect_resource_telemetry(
    *,
    state_root_free_before: int,
    state_root_free_after: int,
    run_directory_bytes: int,
    sqlite_bytes: int,
    token_shards_bytes: int,
    input_snapshot_mode: str = "copy",
    body_storage_mode: str = "legacy_sqlite_inline",
    body_chunks_bytes: int = 0,
    verification_mode: str = "none",
    verification_bytes: int = 0,
    verification_elapsed_ms: int = 0,
    encoding_cache: dict[str, Any] | None = None,
    cgroup_root: Path = Path("/sys/fs/cgroup"),
) -> dict[str, Any]:
    """Build D1 P5 ResourceTelemetry v1 dictionary."""
    cg = read_cgroup_memory(cgroup_root)
    cgroup_wire = {k: v for k, v in cg.items() if not k.startswith("_")}
    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    vm_peak = process_vm_peak()
    default_cache = {
        "mode": "disabled",
        "empty_partition_short_circuit": False,
        "candidates": "0",
        "l1_hits": "0",
        "l1_hits_backfilled_json_tokens": "0",
        "l2_hits": "0",
        "intra_run_dedup_hits": "0",
        "misses": "0",
        "corrupt_fallbacks": "0",
        "json_tokens_skipped_for_ma": "0",
        "probe_elapsed_ms": "0",
    }
    if encoding_cache:
        default_cache.update(encoding_cache)
    return {
        "schema_version": "resource-telemetry-1",
        "process": {
            "rss_current_bytes": str(current_process_rss()),
            "rss_peak_bytes": str(peak_rss),
            "vm_peak_bytes": str(vm_peak) if vm_peak is not None else None,
            "rss_peak_scope": "ru_maxrss_process_lifetime",
        },
        "cgroup": cgroup_wire,
        "disk": {
            "state_root_free_bytes_before": str(state_root_free_before),
            "state_root_free_bytes_after": str(state_root_free_after),
            "run_directory_bytes": str(run_directory_bytes),
            "sqlite_bytes": str(sqlite_bytes),
            "token_shards_bytes": str(token_shards_bytes),
            "body_chunks_bytes": str(body_chunks_bytes),
            "body_storage_mode": body_storage_mode,
            "input_snapshot_mode": input_snapshot_mode,
        },
        "verification": {
            "mode": verification_mode,
            "bytes_read": str(verification_bytes),
            "elapsed_ms": str(verification_elapsed_ms),
        },
        "encoding_cache": default_cache,
    }
