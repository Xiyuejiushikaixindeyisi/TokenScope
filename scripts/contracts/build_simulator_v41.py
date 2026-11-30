"""Export a new model-extension contract; never rewrite historical contracts."""

import argparse
import copy
import hashlib
import json
import tempfile
from pathlib import Path

from tokenscope.domain import DEFAULT_SETTINGS

ROOT = Path(__file__).resolve().parents[2]
OLD_MODELS = ["GLM-5.2", "Qwen3.6-27B", "DeepSeek-V4-Flash-0731"]
MODELS = list(DEFAULT_SETTINGS)


def extend(value):
    """Only exact typed model enums and their cache-mode conditionals change."""
    if isinstance(value, list):
        return [extend(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {key: extend(item) for key, item in value.items()}
    if result.get("enum") == OLD_MODELS:
        result["enum"] = MODELS
    clauses = result.get("allOf", [])
    condition_models = {
        item.get("if", {}).get("properties", {}).get("model_id", {}).get("const")
        for item in clauses
    }
    if condition_models == set(OLD_MODELS):
        for model in MODELS:
            if model in OLD_MODELS:
                continue
            settings = DEFAULT_SETTINGS[model]
            modes = [settings.cache_mode]
            if model.startswith("DeepSeek"):
                modes.append("deepseek_hybrid")
            elif model.startswith("Qwen"):
                modes.append("qwen_hybrid")
            clauses.append(
                {
                    "if": {"properties": {"model_id": {"const": model}}},
                    "then": {"properties": {"cache_mode": {"enum": modes}}},
                }
            )
    return result


def read(path):
    return json.loads((ROOT / path).read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision", choices=("ds41-r1", "eight-models-r2"))
    args = parser.parse_args()
    out = ROOT / "docs/contracts/simulator-v41" / args.revision
    out.mkdir(parents=True, exist_ok=False)
    sources = {
        "view.schema.json": "docs/contracts/schemas/monitoring-view-v1.schema.json",
        "view.openapi.json": "src/tokenscope/api/monitoring_view_openapi.json",
        "user.schema.json": "docs/contracts/user-monitoring-v2/2.0.0/schema.json",
        "user-discovery.schema.json": "docs/contracts/user-monitoring-v2/2.1.0/schema.json",
        "ma.schema.json": "docs/contracts/ma-monitoring-v2/schema.json",
    }
    for name, path in sources.items():
        write(out / name, extend(read(path)))
    # Runtime consumes the new package; the historical S0 file remains untouched.
    write(
        ROOT / "src/tokenscope/api/monitoring_view_v41_openapi.json",
        read(out / "view.openapi.json"),
    )
    from tokenscope.api.app import create_app
    from tokenscope.monitoring.service import MonitoringService

    temp_root = ROOT / "artifacts/validation/simulator-v41/contract-generation"
    temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp_root) as temporary:
        path = Path(temporary)
        inputs = path / "inputs"
        inputs.mkdir()
        service = MonitoringService(inputs, path / "state", ROOT, cpu_budget=2)
        runtime = create_app(service, start_worker=False).openapi()
    write(out / "runtime.openapi.json", runtime)
    user = copy.deepcopy(runtime)
    user["paths"] = {k: v for k, v in user["paths"].items() if k.startswith("/monitoring/user-v2/")}
    write(out / "user.openapi.json", user)
    legacy_paths = read("docs/contracts/user-monitoring-v2/2.0.0/runtime.openapi.json")["paths"]
    legacy = copy.deepcopy(user)
    legacy["paths"] = {
        path: {
            method: operation
            for method, operation in operations.items()
            if method in legacy_paths.get(path, {})
        }
        for path, operations in user["paths"].items()
        if path in legacy_paths
    }
    write(out / "user-original-operations.openapi.json", legacy)
    write(
        out / "models.json",
        {
            "models": MODELS,
            "services": {
                model: next(
                    (a for a in settings.model_aliases if a != model and not a.islower()), model
                )
                for model, settings in DEFAULT_SETTINGS.items()
            },
        },
    )
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir())}
    write(
        out / "manifest.json",
        {
            "contract_revision": args.revision,
            "status": "candidate_pending_runtime_tests",
            "models": MODELS,
            "files": files,
            "historical_inputs": {
                p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sources.values()
            },
        },
    )
    print(out)


if __name__ == "__main__":
    main()
