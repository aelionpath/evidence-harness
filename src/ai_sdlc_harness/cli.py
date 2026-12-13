"""Argparse CLI for Evidence Harness."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .adapters import ADAPTER_IDS, install_adapters
from .constants import AGENT_CHOICES, CLI_COMMAND, HARNESS_VERSION, LEGACY_CLI_COMMAND, PRODUCT_NAME
from .evidence import run_evidence
from .generate import run_generate
from .init import init_project
from .preflight import run_preflight
from .spec import run_spec
from .status import WORKFLOW_AUTHORITY_SCHEMA_VERSION, WORKFLOW_STATUS_SCHEMA_VERSION, status_project
from .task import start_task
from .test_contract import run_test_contract_review
from .validate import run_validate
from .verify import verify_project


def build_parser(*, prog: str = CLI_COMMAND) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=prog,
        description=f"{PRODUCT_NAME}: deterministic repo-local control for bounded, reviewable AI-assisted software changes.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {HARNESS_VERSION}")
    subparsers = parser.add_subparsers(dest="command")

    init_parser = subparsers.add_parser("init", help="Initialize .harness/ in the current project.")
    init_parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files.")
    init_parser.add_argument("--force", action="store_true", help="Rewrite known managed .harness files.")
    init_parser.add_argument(
        "--agent",
        choices=AGENT_CHOICES,
        default="none",
        help="Record a requested agent adapter. Init records the request but does not install adapters.",
    )

    status_parser = subparsers.add_parser(
        "status",
        help="Show read-only workflow status.",
        description="Show read-only workflow status.",
    )
    status_parser.add_argument(
        "--task", help="Explicit existing safe task slug to inspect."
    )
    adapter_parser = subparsers.add_parser(
        "adapter",
        help="Manage explicit repository-scoped agent adapters.",
    )
    adapter_subparsers = adapter_parser.add_subparsers(dest="adapter_command")
    adapter_install_parser = adapter_subparsers.add_parser(
        "install",
        help="Install a native repository Agent Skill.",
    )
    adapter_install_parser.add_argument(
        "adapter_id",
        choices=(*ADAPTER_IDS, "all"),
        help="Adapter ID to install, or all.",
    )
    adapter_install_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show planned adapter changes without writing files.",
    )
    adapter_install_parser.add_argument(
        "--force",
        action="store_true",
        help="Restore or refresh only an existing Harness-managed adapter skill.",
    )
    status_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit deterministic machine-readable workflow status.",
    )
    status_parser.add_argument(
        "--schema-version",
        type=int,
        choices=(WORKFLOW_STATUS_SCHEMA_VERSION, WORKFLOW_AUTHORITY_SCHEMA_VERSION),
        help="Select the status JSON schema. Defaults to 1. Version 2 adds action authority.",
    )
    subparsers.add_parser("verify", help="Verify harness structure and protected file hashes.")
    preflight_parser = subparsers.add_parser("preflight", help="Create a task-readiness preflight report.")
    preflight_parser.add_argument("--task", required=True, help="Existing safe task slug.")
    preflight_parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files.")
    preflight_parser.add_argument("--force", action="store_true", help="Rewrite manifest-managed preflight.md only.")
    spec_parser = subparsers.add_parser("spec", help="Create a deterministic task implementation-intent spec.")
    spec_parser.add_argument("--task", required=True, help="Existing safe task slug.")
    spec_parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files.")
    spec_parser.add_argument("--force", action="store_true", help="Rewrite manifest-managed spec.md only.")
    test_contract_parser = subparsers.add_parser(
        "test-contract",
        help="Create a test-contract readiness review report.",
    )
    test_contract_parser.add_argument("--task", required=True, help="Existing safe task slug.")
    test_contract_parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files.")
    test_contract_parser.add_argument(
        "--force",
        action="store_true",
        help="Rewrite manifest-managed test-contract-review.md only.",
    )
    generate_parser = subparsers.add_parser("generate", help="Create a deterministic task-scoped agent workset.")
    generate_parser.add_argument("--task", required=True, help="Existing safe task slug.")
    generate_parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files.")
    generate_parser.add_argument(
        "--force",
        action="store_true",
        help="Rewrite manifest-managed generate-owned outputs for the selected task only.",
    )
    evidence_parser = subparsers.add_parser("evidence", help="Create a deterministic task-scoped evidence report.")
    evidence_parser.add_argument("--task", required=True, help="Existing safe task slug.")
    evidence_parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files.")
    evidence_parser.add_argument(
        "--force",
        action="store_true",
        help="Rewrite manifest-managed evidence-report.md only.",
    )
    validate_parser = subparsers.add_parser("validate", help="Create a deterministic task workflow validation report.")
    validate_parser.add_argument("--task", required=True, help="Existing safe task slug.")
    validate_parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files.")
    validate_parser.add_argument(
        "--force",
        action="store_true",
        help="Rewrite manifest-managed validation-report.md only.",
    )
    review_parser = subparsers.add_parser("review", help="Prepare or inspect optional separate verification.")
    review_commands = review_parser.add_subparsers(dest="review_command", required=True)
    review_prepare = review_commands.add_parser("prepare", help="Create a new scoped handoff and result template; never overwrite earlier reviews.")
    review_prepare.add_argument("--task", required=True, help="Existing safe task slug.")
    review_prepare.add_argument("--file", action="append", required=True, dest="files", help="Relevant repository-relative source/test/config file. Repeat for every file in scope.")
    review_status = review_commands.add_parser("status", help="Inspect review records without changing files.")
    review_status.add_argument("--task", required=True, help="Existing safe task slug.")
    review_status.add_argument("--json", action="store_true", help="Emit review records as JSON.")
    report_parser = subparsers.add_parser("report", help="Serve a read-only local workspace report.")
    report_parser.add_argument("--task", help="Select an existing task for single-task inspection.")
    report_parser.add_argument("--port", type=int, default=0, help="Loopback port; 0 chooses a free port (default).")
    report_parser.add_argument("--json", action="store_true", help="Print one read-only report snapshot instead of serving HTML.")
    task_parser = subparsers.add_parser("task", help="Manage task-level harness artifacts.")
    task_subparsers = task_parser.add_subparsers(dest="task_command")
    task_start_parser = task_subparsers.add_parser("start", help="Create task-level harness artifacts.")
    task_start_parser.add_argument("title", help="Human-readable task title.")
    task_start_parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files.")
    task_start_parser.add_argument("--force", action="store_true", help="Rewrite manifest-managed task files only.")
    return parser


def main(argv: Sequence[str] | None = None, *, prog: str = CLI_COMMAND) -> int:
    parser = build_parser(prog=prog)
    args = parser.parse_args(argv)
    root = Path.cwd()

    if args.command == "init":
        code, messages = init_project(root, agent=args.agent, dry_run=args.dry_run, force=args.force)
    elif args.command == "status":
        if args.schema_version is not None and not args.json:
            parser.error("--schema-version requires --json")
        code, messages = status_project(
            root,
            task_slug=args.task,
            json_output=args.json,
            schema_version=args.schema_version or WORKFLOW_STATUS_SCHEMA_VERSION,
        )
    elif args.command == "adapter" and args.adapter_command == "install":
        code, messages = install_adapters(
            root,
            args.adapter_id,
            dry_run=args.dry_run,
            force=args.force,
        )
    elif args.command == "adapter":
        parser.print_help()
        return 0
    elif args.command == "verify":
        code, messages = verify_project(root)
    elif args.command == "preflight":
        code, messages = run_preflight(root, args.task, dry_run=args.dry_run, force=args.force)
    elif args.command == "spec":
        code, messages = run_spec(root, args.task, dry_run=args.dry_run, force=args.force)
    elif args.command == "test-contract":
        code, messages = run_test_contract_review(root, args.task, dry_run=args.dry_run, force=args.force)
    elif args.command == "generate":
        code, messages = run_generate(root, args.task, dry_run=args.dry_run, force=args.force)
    elif args.command == "evidence":
        code, messages = run_evidence(root, args.task, dry_run=args.dry_run, force=args.force)
    elif args.command == "validate":
        code, messages = run_validate(root, args.task, dry_run=args.dry_run, force=args.force)
    elif args.command == "review":
        from .review import display_value, inspect_reviews, prepare_review

        if args.review_command == "prepare":
            code, messages = prepare_review(root, args.task, args.files)
        else:
            try:
                document = inspect_reviews(root, args.task)
                code = 0
                messages = [json.dumps(display_value(document), ensure_ascii=False, indent=2)] if args.json else [
                    f"Separate verification: {document['state']}",
                    *[f"{record['review_id']}: {record['state']}" for record in document["records"]],
                    "Context separation is self-reported. Currentness is not approval or proof of correctness.",
                ]
            except (OSError, ValueError):
                code, messages = 1, ["Cannot inspect review records safely. Check the task and its review files."]
    elif args.command == "report":
        from .report import report_document, serve_report

        if not 0 <= args.port <= 65535:
            parser.error("--port must be between 0 and 65535")
        if not args.json:
            return serve_report(root, args.task, args.port)
        try:
            code, messages = 0, [json.dumps(report_document(root, args.task), ensure_ascii=False, indent=2)]
        except (OSError, ValueError, TypeError, RecursionError):
            code, messages = 1, ["Cannot inspect this task safely or consistently. Check the task files and retry."]
    elif args.command == "task" and args.task_command == "start":
        code, messages = start_task(root, args.title, dry_run=args.dry_run, force=args.force)
    elif args.command == "task":
        parser.print_help()
        return 0
    else:
        parser.print_help()
        return 0

    for message in messages:
        print(message)
    return code


def legacy_main() -> int:
    return main(prog=LEGACY_CLI_COMMAND)
