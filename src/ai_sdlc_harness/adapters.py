"""Native repository Agent Skill adapters for supported coding agents."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .constants import ADAPTER_ARTIFACT_PATHS, ADAPTER_SKILL_ID, LEGACY_ADAPTER_ARTIFACT_PATHS
from .files import (
    PathSafetyError,
    persist_exact_bytes,
    resolve_managed_output_under_root,
    sha256_bytes,
)
from .manifest import (
    MainManifest,
    ManagedFileRecord,
    build_managed_file_record,
    load_manifest_model,
    persist_manifest_model,
    replace_managed_file_records,
)
from .task_guidance import OWNERSHIP_GUIDANCE


ADAPTER_SKILL_MAX_BYTES = 4 * 1024


@dataclass(frozen=True)
class AdapterDefinition:
    adapter_id: str
    display_name: str
    skill_path: PurePosixPath
    root_instruction_file: str
    legacy_skill_path: PurePosixPath


ADAPTER_DEFINITIONS = (
    AdapterDefinition(
        "codex",
        "Codex",
        ADAPTER_ARTIFACT_PATHS[0],
        "AGENTS.md",
        LEGACY_ADAPTER_ARTIFACT_PATHS[0],
    ),
    AdapterDefinition(
        "claude-code",
        "Claude Code",
        ADAPTER_ARTIFACT_PATHS[1],
        "CLAUDE.md",
        LEGACY_ADAPTER_ARTIFACT_PATHS[1],
    ),
    AdapterDefinition(
        "gemini-cli",
        "Gemini CLI",
        ADAPTER_ARTIFACT_PATHS[2],
        "GEMINI.md",
        LEGACY_ADAPTER_ARTIFACT_PATHS[2],
    ),
)
ADAPTER_IDS = tuple(item.adapter_id for item in ADAPTER_DEFINITIONS)
_ADAPTERS_BY_ID = {item.adapter_id: item for item in ADAPTER_DEFINITIONS}


_SKILL_TEXT = f"""---
name: {ADAPTER_SKILL_ID}
description: Use this skill for coding, implementation, refactoring, debugging, testing, or code-review work in a repository initialized with Evidence Harness (.harness). It reads deterministic workflow status, follows the task-scoped agent workset, preserves Harness-managed outputs, and records factual evidence without bypassing human review.
---

# Evidence Harness

You execute the engineering work. The user retains authority. Harness does not invoke or orchestrate you.

## Start from structured status

- Start with `evidence-harness status --json --schema-version 2`. For a known task, run `evidence-harness status --task <slug> --json --schema-version 2`. If schema 2 is unavailable, retry without `--schema-version` and keep the human review boundary.
- Use structured status, not file presence or human-readable output. If multiple tasks leave `selected_task` empty, ask the user which to use and rerun status for that task.
- Follow `phase`, `outcome`, `next_actions`, the four-key `lineage`, and validation state. For `NEXT`, run the listed Harness producer within the user's instructions, then rerun structured status. Continue through routine safe, bounded work rather than stopping after every Harness command.
- At `implementation / REVIEW_REQUIRED`, proceed only with actions whose `authority` is `work_within_existing_authorization` in schema 2 and that the user already authorized. Status grants no permission. Inspect existing changes and verification first. If the change already exists, verify it and record results within scope instead of reimplementing it.
- Stop and ask the user when a real authority or approval decision is required, required information is unavailable, scope or intent is consequentially ambiguous, Harness reports `BLOCKED`, or progress would require changing authoritative intent merely to unblock yourself. For `REVIEW_REQUIRED`, treat `human_decision`, missing or unknown authority, and phases outside implementation as human boundaries. You may prepare supporting material, but never accept or approve for the user.

## Use the implementation handoff

When status reaches implementation, read `.harness/tasks/<slug>/generated/agent-workset.md` as the bounded workflow handoff. Load repository code and files as needed, but do not recursively load the whole `.harness` tree.

You may draft task sources within the user's intent; human-owned does not mean human-authored-only. Follow the baseline secure-engineering guardrails in the workset. Never directly edit `preflight.md`, `spec.md`, `requirements.yaml`, `test-contract-review.md`, `generated/agent-workset.md`, `generated/context-manifest.yaml`, `evidence-report.md`, or `validation-report.md`; use their `evidence-harness` producers.

Do not directly edit Harness control-plane files such as `.harness/config.yaml`, `.harness/state.json`, `.harness/manifest.json`, `.harness/generated/agent-instructions.md`, or `.harness/packs/selected.yaml`.

## Record evidence and stop at review

Record factual implementation evidence in `evidence.md` and actual verification commands and observed results in `verification.md`. Never claim a command ran when it did not.

{OWNERSHIP_GUIDANCE}

For developer-reported checks or closeout, follow Conversational Closeout in the workset. If absent, refresh the handoff with the same Harness installation first.

Rerun structured status. At `COMPLETE`, report workflow completion and stop for human review and normal delivery. `COMPLETE` is not proof of correctness, security, compliance, approval, or release readiness.
"""


@dataclass(frozen=True)
class _InstallPlan:
    definition: AdapterDefinition
    target: Path
    existed: bool
    expected_bytes: bytes
    record: ManagedFileRecord | None
    legacy_record: ManagedFileRecord | None
    needs_file_write: bool
    needs_manifest_update: bool


def _timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def render_adapter_skill(adapter_id: str) -> bytes:
    """Render deterministic, semantically common skill bytes for one adapter."""

    if adapter_id not in _ADAPTERS_BY_ID:
        raise ValueError(f"unsupported adapter ID: {adapter_id}")
    content = _SKILL_TEXT.encode("utf-8")
    if len(content) > ADAPTER_SKILL_MAX_BYTES:
        raise ValueError("rendered adapter skill exceeds the 4 KiB limit")
    return content


def _selected_definitions(adapter_id: str) -> tuple[AdapterDefinition, ...]:
    if adapter_id == "all":
        return ADAPTER_DEFINITIONS
    definition = _ADAPTERS_BY_ID.get(adapter_id)
    if definition is None:
        raise ValueError(f"unsupported adapter ID: {adapter_id}")
    return (definition,)


def _valid_owned_record(record: ManagedFileRecord) -> bool:
    return (
        record.protected
        and record.hash_algorithm == "sha256"
        and record.sha256 is not None
    )


def _inspect_legacy_skill(
    root: Path,
    path: PurePosixPath,
    record: ManagedFileRecord | None,
) -> Path:
    target = resolve_managed_output_under_root(root, path)
    if record is not None and not _valid_owned_record(record):
        raise ValueError(f"invalid legacy adapter ownership record: {path}")
    if not target.exists():
        return target
    if not target.is_file():
        raise ValueError(f"legacy adapter path is not a safe regular file: {path}")
    if record is None or sha256_bytes(target.read_bytes()) != record.sha256:
        raise ValueError(
            f"legacy adapter is unmanaged or locally edited: {path}; "
            "move it outside the skills directory before retrying"
        )
    return target


def _legacy_backup_path(root: Path, definition: AdapterDefinition) -> Path:
    name = f"{definition.adapter_id}-{definition.legacy_skill_path.parent.name}.md"
    relative = f".harness/adapter-backups/{name}"
    backup = resolve_managed_output_under_root(root, relative)
    if backup.exists():
        raise ValueError(f"adapter backup already exists: {relative}; move the backup before retrying")
    return backup


def _plan_adapter(
    root: Path,
    definition: AdapterDefinition,
    manifest: MainManifest,
    *,
    force: bool,
) -> _InstallPlan:
    path_text = definition.skill_path.as_posix()
    target = resolve_managed_output_under_root(root, definition.skill_path)
    expected_bytes = render_adapter_skill(definition.adapter_id)
    expected_hash = sha256_bytes(expected_bytes)
    records = {record.path: record for record in manifest.managed_files}
    record = records.get(path_text)
    legacy_record = records.get(definition.legacy_skill_path.as_posix())
    legacy_target = _inspect_legacy_skill(root, definition.legacy_skill_path, legacy_record)
    if legacy_target.exists():
        _legacy_backup_path(root, definition)

    try:
        exists = target.exists()
    except OSError as exc:
        raise OSError(f"could not inspect adapter path {path_text}") from exc

    if exists and (target.is_symlink() or not target.is_file()):
        raise ValueError(f"adapter path is not a safe regular file: {path_text}")
    if exists and record is None:
        raise ValueError(f"unmanaged existing adapter file: {path_text}")
    if record is not None and not _valid_owned_record(record):
        raise ValueError(f"invalid adapter ownership record: {path_text}")

    if not exists:
        if record is not None and not force:
            raise ValueError(
                f"managed adapter file is missing: {path_text}; rerun with --force to restore it"
            )
        return _InstallPlan(
            definition,
            target,
            False,
            expected_bytes,
            record,
            legacy_record,
            True,
            True,
        )

    try:
        current_bytes = target.read_bytes()
    except OSError as exc:
        raise OSError(f"could not read adapter file {path_text}") from exc
    current_hash = sha256_bytes(current_bytes)
    assert record is not None
    if current_hash != record.sha256 and not force:
        raise ValueError(
            f"hash drift detected for {path_text}; rerun with --force to restore it"
        )
    if current_bytes != expected_bytes and not force:
        raise ValueError(
            f"managed adapter content differs from the current template: {path_text}; "
            "rerun with --force to refresh it"
        )

    return _InstallPlan(
        definition,
        target,
        True,
        expected_bytes,
        record,
        legacy_record,
        current_bytes != expected_bytes,
        record.sha256 != expected_hash,
    )


def _result_messages(plans: tuple[_InstallPlan, ...], *, dry_run: bool) -> list[str]:
    messages: list[str] = []
    for plan in plans:
        path_text = plan.definition.skill_path.as_posix()
        has_changes = (
            plan.needs_file_write or plan.needs_manifest_update or plan.legacy_record is not None
        )
        if dry_run:
            action = "planned" if has_changes else "skipped"
        else:
            action = "installed" if has_changes else "skipped"
        messages.extend(
            (
                f"{action} {plan.definition.display_name} adapter: {path_text}",
                f"agent ID: {plan.definition.adapter_id}",
                f"root {plan.definition.root_instruction_file} was not modified",
            )
        )
        if plan.legacy_record is not None:
            action = "would retire" if dry_run else "retired"
            messages.append(f"{action} legacy skill: {plan.legacy_record.path}")
    if dry_run:
        messages.append("dry run; no files written")
    return messages


def _retire_legacy_skills(root: Path, manifest_path: Path, plans: tuple[_InstallPlan, ...]) -> None:
    migrations = [plan for plan in plans if plan.legacy_record is not None]
    if not migrations:
        return

    manifest = load_manifest_model(manifest_path)
    records = {record.path: record for record in manifest.managed_files}
    retired_paths: list[str] = []
    backups: list[tuple[Path, Path]] = []
    for plan in migrations:
        legacy_path = plan.definition.legacy_skill_path
        skill_path = plan.definition.skill_path
        new_record = records.get(skill_path.as_posix())
        current_target = resolve_managed_output_under_root(root, skill_path)
        if (
            new_record is None
            or not _valid_owned_record(new_record)
            or new_record.sha256 != sha256_bytes(plan.expected_bytes)
            or current_target.read_bytes() != plan.expected_bytes
        ):
            raise ValueError("new adapter ownership could not be confirmed")
        if records.get(legacy_path.as_posix()) != plan.legacy_record:
            raise ValueError("legacy adapter ownership changed during installation")
        legacy_target = _inspect_legacy_skill(root, legacy_path, plan.legacy_record)
        if legacy_target.exists():
            backups.append((legacy_target, _legacy_backup_path(root, plan.definition)))
        retired_paths.append(legacy_path.as_posix())

    # The manifest already owns the new skill. If cleanup fails, a retry can
    # finish retiring the legacy records, including files already backed up.
    for target, backup in backups:
        backup.parent.mkdir(parents=True, exist_ok=True)
        target.rename(backup)
    for path in retired_paths:
        del records[path]

    persist_manifest_model(
        root,
        replace(manifest, managed_files=tuple(records.values()), generated_at=_timestamp()),
    )


def install_adapters(
    root: Path,
    adapter_id: str,
    *,
    dry_run: bool = False,
    force: bool = False,
) -> tuple[int, list[str]]:
    """Install one or all native repository adapter skills safely."""

    try:
        definitions = _selected_definitions(adapter_id)
    except ValueError as exc:
        return 2, [str(exc)]

    try:
        manifest_path = resolve_managed_output_under_root(
            root, PurePosixPath(".harness/manifest.json")
        )
        if not (root / ".harness").is_dir() or not manifest_path.is_file():
            return 1, [
                "Evidence Harness is not initialized. Run `evidence-harness init` from the project root."
            ]
        manifest = load_manifest_model(manifest_path)
    except (OSError, RuntimeError, ValueError, PathSafetyError):
        return 1, ["Could not load a safe, valid Harness manifest for adapter installation."]

    plans: list[_InstallPlan] = []
    blockers: list[str] = []
    for definition in definitions:
        try:
            plans.append(_plan_adapter(root, definition, manifest, force=force))
        except PathSafetyError:
            blockers.append(
                f"could not safely inspect adapter path: {definition.skill_path.as_posix()}"
            )
        except ValueError as exc:
            blockers.append(str(exc))
        except (OSError, RuntimeError):
            blockers.append(
                f"could not safely inspect adapter path: {definition.skill_path.as_posix()}"
            )
    if blockers:
        return 1, ["Adapter installation blocked.", *(f"- {item}" for item in blockers)]

    planned = tuple(plans)
    if dry_run:
        return 0, _result_messages(planned, dry_run=True)

    persisted_paths: list[str] = []
    try:
        for plan in planned:
            if plan.needs_file_write:
                persist_exact_bytes(plan.target, plan.expected_bytes)
                persisted_paths.append(plan.definition.skill_path.as_posix())
    except Exception:
        return 1, [
            "Could not persist all planned adapter skill files.",
            "The Harness manifest was not refreshed.",
        ]

    try:
        replacements = tuple(
            build_managed_file_record(root, plan.definition.skill_path)
            for plan in planned
        )
        current_by_path = {record.path: record for record in manifest.managed_files}
        manifest_changed = any(
            current_by_path.get(record.path) != record for record in replacements
        )
        if manifest_changed:
            updated = replace_managed_file_records(
                manifest,
                replacements,
                generated_at=_timestamp(),
            )
            persist_manifest_model(root, updated)
    except Exception:
        paths = ", ".join(persisted_paths) or "none"
        return 1, [
            "Adapter skill files were persisted, but the Harness manifest could not be refreshed.",
            f"persisted adapter paths: {paths}",
            "The manifest does not claim the current adapter state.",
        ]

    try:
        _retire_legacy_skills(root, manifest_path, planned)
    except (OSError, RuntimeError, ValueError):
        return 1, [
            "The Evidence Harness skill was installed, but legacy adapter cleanup could not finish.",
            "Rerun adapter install to complete the migration.",
        ]

    return 0, _result_messages(planned, dry_run=False)
