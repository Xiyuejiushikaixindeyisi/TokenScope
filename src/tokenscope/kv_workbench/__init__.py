"""TokenScope V5 KV Workbench (independent B1-B4 modules per frozen KV-S0 1.0.0)."""

from typing import Literal

KV_WORKBENCH_SCHEMA_VERSION: Literal["kv-workbench-1.0.0"] = "kv-workbench-1.0.0"
SELECTION_POLICY_VERSION: Literal["conservative-mad-v1"] = "conservative-mad-v1"
REPLAY_MODEL_VERSION: Literal["prefix_leaf_atomic_v1"] = "prefix_leaf_atomic_v1"

__all__ = [
    "KV_WORKBENCH_SCHEMA_VERSION",
    "REPLAY_MODEL_VERSION",
    "SELECTION_POLICY_VERSION",
]
