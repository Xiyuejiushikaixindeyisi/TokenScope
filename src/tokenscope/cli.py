"""CLI uses the same service as HTTP; validate-input is explicitly not analysis."""

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from tokenscope.analysis_common.service_v3 import PreparationService
from tokenscope.api.app import create_app
from tokenscope.domain import RunSubmission, SettingsUpdate
from tokenscope.errors import TokenScopeError
from tokenscope.ingest_prepare import PrepareConfig, parse_column_map, prepare_csv
from tokenscope.monitoring.dispatcher import Dispatcher
from tokenscope.monitoring.ma.contracts import Submit
from tokenscope.monitoring.ma.service import MaService
from tokenscope.monitoring.ma.single_source import MaSingleSourceSubmit
from tokenscope.monitoring.rules import RuleUpdate
from tokenscope.monitoring.service import MonitoringService
from tokenscope.resources import configure_process
from tokenscope.user_monitoring.service import UserRunService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tokenscope")
    parser.add_argument("--input-root", type=Path)
    parser.add_argument("--state-root", type=Path)
    parser.add_argument("--asset-root", type=Path)
    parser.add_argument("--cpu-budget", type=int, default=8)
    subcommands = parser.add_subparsers(dest="command", required=True)
    prep = subcommands.add_parser(
        "ingest-prepare",
        help="Offline streaming CSV normalization and Data Reality Card generation",
    )
    prep.add_argument("--input", dest="input_file", type=Path, required=True)
    prep.add_argument("--output-dir", type=Path, required=True)
    prep.add_argument("--mode", choices=("user", "ma_single", "ma_pair"), required=True)
    prep.add_argument("--model", dest="model_id")
    prep.add_argument("--column-map", help="JSON mapping standard_col -> source_col or file path")
    prep.add_argument("--timezone", default="UTC", help="Explicit timezone for naive timestamps")
    prep.add_argument("--split-window-seconds", type=int)
    prep.add_argument(
        "--empty-completion-policy",
        choices=("zero", "drop", "keep"),
        default="keep",
    )
    prep.add_argument(
        "--extra-alias",
        action="append",
        default=[],
        help="Additional exact model alias to allow alongside model defaults (repeatable)",
    )
    for name in ("version", "models", "ready", "schema", "work-once"):
        subcommands.add_parser(name)
    settings = subcommands.add_parser("settings")
    settings.add_argument("model_id")
    settings.add_argument(
        "--update-json", help="SettingsUpdate JSON (expected_revision and changes)"
    )
    for name in ("validate-input", "submit"):
        command = subcommands.add_parser(name)
        command.add_argument("file_ref")
        command.add_argument("--model", required=True)
    run = subcommands.add_parser("run")
    run.add_argument("run_id")
    ma_submit = subcommands.add_parser("ma-submit")
    ma_submit.add_argument("--json", required=True)
    ma_submit_single = subcommands.add_parser("ma-submit-single")
    ma_submit_single.add_argument("--json", required=True)
    ma_run = subcommands.add_parser("ma-run")
    ma_run.add_argument("run_id")
    ma_snapshot = subcommands.add_parser("ma-snapshot")
    ma_snapshot.add_argument("run_id")
    ma_snapshot.add_argument("instance_uuid")
    ma_catalog = subcommands.add_parser("ma-catalog")
    ma_catalog.add_argument("--spec")
    ma_catalog.add_argument("--offset", type=int, default=0)
    ma_catalog.add_argument("--limit", type=int, default=100)
    ma_catalog.add_argument("--revision", type=int)
    rules = subcommands.add_parser("rules")
    rules.add_argument("--update-json")
    for name in ("metrics", "histograms", "lengths", "signals", "explain"):
        command = subcommands.add_parser(name)
        command.add_argument("run_id")
        if name in ("metrics", "histograms", "lengths"):
            command.add_argument("--appid", required=name != "metrics")
        if name in ("metrics", "lengths"):
            command.add_argument("--offset", type=int, default=0)
            command.add_argument("--limit", type=int, default=100)
        if name == "histograms":
            command.add_argument("--bin-width", type=int, default=5000)
        if name == "lengths":
            command.add_argument("--metric", default="prompt_tokens")
            command.add_argument("--lower", type=int, default=0)
            command.add_argument("--upper", type=int)
        if name == "explain":
            command.add_argument("--record", type=int, required=True)
    serve = subcommands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--viewer-root", type=Path, help="Built viewer dist for same-origin UI")
    args = parser.parse_args(argv)
    try:
        if args.command == "ingest-prepare":
            card = prepare_csv(
                PrepareConfig(
                    input_path=args.input_file,
                    output_dir=args.output_dir,
                    mode=args.mode,
                    model_id=args.model_id,
                    column_map=parse_column_map(args.column_map),
                    timezone_name=args.timezone,
                    split_window_seconds=args.split_window_seconds,
                    empty_completion_policy=args.empty_completion_policy,
                    extra_aliases=tuple(args.extra_alias),
                )
            )
            print(json.dumps(card, ensure_ascii=False, sort_keys=True))
            return 0
        if args.input_root is None or args.state_root is None:
            raise TokenScopeError(
                "INVALID_REQUEST",
                "--input-root and --state-root are required for this command",
                422,
            )
        service = MonitoringService(
            args.input_root, args.state_root, args.asset_root, args.cpu_budget
        )
        result: Any
        if args.command == "version":
            result = service.version()
        elif args.command == "models":
            result = service.models()
        elif args.command == "ready":
            result = service.readiness()
        elif args.command == "schema":
            result = create_app(service).openapi()
        elif args.command == "settings":
            if args.update_json:
                result = service.update_settings(
                    args.model_id, SettingsUpdate.model_validate_json(args.update_json)
                )
            else:
                result = service.model(args.model_id)
        elif args.command in ("validate-input", "submit"):
            submission = RunSubmission.model_validate(
                {"file_ref": args.file_ref, "model_id": args.model}
            )
            result = (
                service.validate_input(submission)
                if args.command == "validate-input"
                else service.submit(submission).model_dump(mode="json")
            )
        elif args.command == "run":
            result = service.control.run(args.run_id).model_dump(mode="json")
        elif args.command == "work-once":
            ma = MaService(service)
            dispatcher = Dispatcher(service.processor, ma.processor, state_root=service.state_root)
            user = UserRunService(service)
            dispatcher.register(user)
            dispatcher.register(PreparationService(service, user))
            processed = dispatcher.process_next()
            result = processed.model_dump(mode="json") if processed else None
        elif args.command.startswith("ma-"):
            ma = MaService(service)
            if args.command == "ma-submit":
                result = ma.submit(Submit.model_validate_json(args.json)).model_dump(mode="json")
            elif args.command == "ma-submit-single":
                result = ma.submit_single_source(
                    MaSingleSourceSubmit.model_validate_json(args.json)
                ).model_dump(mode="json")
            elif args.command == "ma-run":
                result = ma.store.receipt(args.run_id).model_dump(mode="json")
            elif args.command == "ma-snapshot":
                result = ma.snapshot(args.run_id, args.instance_uuid).model_dump(mode="json")
            else:
                result = ma.catalog(args.spec, args.offset, args.limit, args.revision).model_dump(
                    mode="json"
                )
        elif args.command == "metrics":
            result = service.metrics(args.run_id, args.appid, args.offset, args.limit)
        elif args.command == "histograms":
            result = service.histograms(args.run_id, args.appid, args.bin_width)
        elif args.command == "lengths":
            result = service.lengths(
                args.run_id,
                args.appid,
                args.metric,
                args.lower,
                args.upper,
                args.offset,
                args.limit,
            )
        elif args.command == "signals":
            result = service.control.signals(args.run_id)
        elif args.command == "explain":
            result = service.explain_encoding(args.run_id, args.record)
        elif args.command == "rules":
            result = (
                service.control.update_rule(RuleUpdate.model_validate_json(args.update_json))
                if args.update_json
                else service.control.rules()
            )
        elif args.command == "serve":
            import uvicorn

            uvicorn.run(
                create_app(service, viewer_root=args.viewer_root), host=args.host, port=args.port
            )
            return 0
        else:
            raise AssertionError("Unrecognized parsed command")
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 3 if args.command == "ready" and not result["ready"] else 0
    except TokenScopeError as exc:
        print(json.dumps({"error": exc.as_dict()}, ensure_ascii=False))
        return 2
    except ValidationError:
        print(json.dumps({"error": {"code": "INVALID_REQUEST", "message": "Invalid CLI input"}}))
        return 2
    except (sqlite3.Error, OSError):
        print(
            json.dumps(
                {
                    "error": {
                        "code": "STORAGE_UNAVAILABLE",
                        "message": "Local storage operation failed",
                    }
                }
            )
        )
        return 2


def entrypoint() -> int:
    # The dedicated OS process is constrained; programmatic main() does not alter its host.
    resource_parser = argparse.ArgumentParser(add_help=False)
    resource_parser.add_argument("--cpu-budget", type=int, default=8)
    args, _ = resource_parser.parse_known_args()
    try:
        configure_process(args.cpu_budget)
    except TokenScopeError as exc:
        print(json.dumps({"error": exc.as_dict()}))
        return 2
    return main()


if __name__ == "__main__":
    raise SystemExit(entrypoint())
