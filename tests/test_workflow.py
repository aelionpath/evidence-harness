from __future__ import annotations

import json
import os
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest
import yaml

import ai_sdlc_harness.workflow as workflow_module
from ai_sdlc_harness.cli import main
from ai_sdlc_harness.constants import TASK_ARTIFACT_FILENAMES
from ai_sdlc_harness.context import ContextFinding, FindingLevel, FreshnessState
from ai_sdlc_harness.generate import run_generate
from ai_sdlc_harness.init import init_project
from ai_sdlc_harness.lineage import LineageResolutionResult
from ai_sdlc_harness.manifest import write_manifest
from ai_sdlc_harness.preflight import run_preflight
from ai_sdlc_harness.spec import run_spec
from ai_sdlc_harness.status import status_project
from ai_sdlc_harness.task import start_task
from ai_sdlc_harness.test_contract import run_test_contract_review
from ai_sdlc_harness.validation import (
    Finding as ValidationFinding,
    ValidationCurrentnessFinding,
    ValidationCurrentnessResult,
    ValidationCurrentnessState,
)
from ai_sdlc_harness.workflow import (
    LINEAGE_KEYS,
    WorkflowActionAuthority,
    WorkflowArtifactState,
    WorkflowOutcomeCategory,
    WorkflowPhase,
    resolve_workflow_state,
)
from lineage_test_helpers import install_released_v1_with_current_task_records


SLUG = "workflow-task"


def _task_path(root: Path, filename: str) -> Path:
    return root / ".harness" / "tasks" / SLUG / filename


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


def _requirements_text() -> str:
    return yaml.safe_dump(
        {
            "schema_version": 1,
            "artifact_role": "advisory_projection",
            "authority": "non_authoritative",
            "edit_model": "edit_source_task_artifacts_and_rerun_spec",
            "task_slug": SLUG,
            "source_model": "deterministic_acceptance_markdown_projection",
            "source_artifacts": [
                {
                    "path": "acceptance.md",
                    "section": "Requirements And Acceptance Criteria",
                }
            ],
            "requirements": [
                {
                    "id": "REQ-001",
                    "statement": "Resolve workflow status deterministically.",
                    "status": "draft",
                    "source": {
                        "path": "acceptance.md",
                        "section": "Requirements And Acceptance Criteria",
                    },
                    "acceptance_criteria": [],
                    "verification": [],
                }
            ],
            "findings": [],
        },
        sort_keys=False,
    )


def _prepare_task(root: Path, *, evidence: str | None = None, verification: str | None = None) -> None:
    assert init_project(root)[0] == 0
    assert start_task(root, "Workflow Task")[0] == 0
    contents = {
        "task.md": (
            "# Task\n\n## Implementation Boundary\n\n"
            "Implement deterministic workflow status.\n\n"
            "## Assumptions And Open Questions\n\nNo blockers remain.\n"
        ),
        "acceptance.md": (
            "# Acceptance\n\n## Requirements And Acceptance Criteria\n\n"
            "- Status exposes one next action.\n\n"
            "## Protected Behavior And Non-Goals\n\n"
            "- Preserve generated-output integrity.\n"
        ),
        "architecture-notes.md": "# Architecture\n\nKeep the resolver pure.\n",
        "coupling-notes.md": "# Coupling\n\nReuse existing subsystems.\n",
        "test-contract.md": "# Test Contract\n\n- Exercise workflow navigation.\n",
        "verification.md": verification
        or "# Verification\n\npy -m pytest tests\n\nTests passed in 1.0s.\n",
        "evidence.md": evidence or "# Evidence\n\nImplementation evidence recorded.\n",
    }
    for filename, content in contents.items():
        _task_path(root, filename).write_text(content, encoding="utf-8")
    (root / "tests").mkdir(exist_ok=True)
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (root / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    write_manifest(root)


def _lineage(**overrides: FreshnessState) -> LineageResolutionResult:
    states = {key: FreshnessState.FRESH for key in LINEAGE_KEYS}
    states.update(overrides)
    return LineageResolutionResult(states, ())


def _patch_lineage(monkeypatch, **overrides: FreshnessState) -> None:
    result = _lineage(**overrides)
    monkeypatch.setattr(workflow_module, "resolve_derived_freshness", lambda *_: result)


def _forget_managed_file(root: Path, path: Path) -> None:
    manifest = root / ".harness" / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    relative = path.relative_to(root).as_posix()
    data["managed_files"] = [item for item in data["managed_files"] if item["path"] != relative]
    manifest.write_text(json.dumps(data), encoding="utf-8")


def _write_evidence_report(root: Path) -> None:
    _task_path(root, "evidence-report.md").write_text(
        "# Evidence Report\n\nEvidence is ready.\n", encoding="utf-8"
    )


def _write_clean_semantic_outputs(root: Path) -> None:
    reports = {
        "preflight.md": "# Preflight\n\nReady.\n",
        "spec.md": "# Specification\n\nReady.\n",
        "requirements.yaml": _requirements_text(),
        "test-contract-review.md": "# Test Contract Review\n\nReady.\n",
    }
    for filename, content in reports.items():
        _task_path(root, filename).write_text(content, encoding="utf-8")
    assert run_generate(root, SLUG)[0] == 0
    _write_evidence_report(root)
    write_manifest(root)


def _patch_currentness(monkeypatch, state: ValidationCurrentnessState, *, blocker: bool = False) -> None:
    findings = ()
    if state is not ValidationCurrentnessState.CURRENT:
        findings = (
            ValidationCurrentnessFinding(
                "validation_test_state",
                "blocker" if blocker else "warning",
                f".harness/tasks/{SLUG}/validation-report.md",
                "Validation currentness test state.",
            ),
        )
    result = ValidationCurrentnessResult(SLUG, state, findings)
    monkeypatch.setattr(workflow_module, "resolve_validation_currentness", lambda *_: result)


def _prepare_generated_user_flow(root: Path) -> None:
    assert init_project(root)[0] == 0
    assert start_task(root, "Workflow Task")[0] == 0
    _write_user_flow_sources(root)
    _refresh_planning_outputs(root)
    assert run_generate(root, SLUG)[0] == 0


def _refresh_planning_outputs(root: Path) -> None:
    assert run_preflight(root, SLUG)[0] == 0
    assert run_spec(root, SLUG)[0] == 0
    assert run_test_contract_review(root, SLUG)[0] == 0


def _write_user_flow_sources(root: Path) -> None:
    _task_path(root, "task.md").write_text(
        """# Task: Workflow Task

Task slug: `workflow-task`

## Implementation Boundary

Make workflow status deterministic after normal user edits.

## Assumptions And Open Questions

No blocking questions remain.
""",
        encoding="utf-8",
    )
    _task_path(root, "acceptance.md").write_text(
        """# Acceptance

## Requirements And Acceptance Criteria

- Status blocks when generated artifacts drift.

## Protected Behavior And Non-Goals

- Human-owned task sources remain directly editable.
""",
        encoding="utf-8",
    )
    _task_path(root, "test-contract.md").write_text(
        """# Test Contract

## Characterization Tests

- Preserve strict generated-output integrity.

## Desired Behavior Tests

- Report drift before implementation guidance.

## Regression Tests

- Run the focused workflow tests.

## Negative And Edge Cases

- Missing human-owned sources remain a readiness concern.
""",
        encoding="utf-8",
    )

def test_developer_reported_closeout_refreshes_existing_evidence_and_preserves_gates(
    project_tmp, monkeypatch, capsys
):
    monkeypatch.chdir(project_tmp)
    task_dir = _task_path(project_tmp, "task.md").parent
    verification = task_dir / "verification.md"
    decision = task_dir / "task.md"
    evidence_report = task_dir / "evidence-report.md"
    planned_checks = ("manual smoke test", "test:viewer")
    task_args = ("--task", SLUG)

    def cli(*args, expected=0):
        code = main(list(args))
        output = capsys.readouterr()
        assert code == expected, output.out + output.err
        return output.out

    def status():
        return json.loads(cli("status", *task_args, "--json", "--schema-version", "2"))

    def follow_status(*, expected_commands):
        commands = []
        for _ in range(8):
            state = status()
            if state["outcome"] != "NEXT":
                assert commands == list(expected_commands)
                return state
            entry, producer, flag, slug = state["next_actions"][0]["command"].split()
            assert (entry, flag, slug) == ("evidence-harness", *task_args)
            assert producer in {"preflight", "spec", "test-contract", "generate", "evidence", "validate"}
            cli(producer, *task_args)
            commands.append(producer)
        pytest.fail(f"Status did not settle after {commands}")

    cli("init")
    cli("adapter", "install", "codex")
    cli("task", "start", "Workflow Task")
    cli("task", "start", "Other Task")
    _write_user_flow_sources(project_tmp)
    (task_dir / "test-contract.md").write_text(
        "# Test Contract\n\n## Test Intent\n\n- manual smoke test\n- test:viewer\n", encoding="utf-8"
    )
    (task_dir / "architecture-notes.md").write_text("# Architecture\n\nUse the existing Viewer.\n", encoding="utf-8")
    (task_dir / "coupling-notes.md").write_text("# Coupling\n\nPreserve the existing API.\n", encoding="utf-8")
    (task_dir / "evidence.md").write_text(
        "# Evidence\n\n## What Changed\n\nThe Viewer now displays the fiscal year.\n", encoding="utf-8"
    )
    (project_tmp / "tests").mkdir()
    (project_tmp / ".github" / "workflows").mkdir(parents=True)
    verification.write_text(
        "# Verification\n\n## Results\n\n- Pending: manual smoke test\n- Pending: test:viewer\n", encoding="utf-8"
    )
    planning = ("preflight", "spec", "test-contract", "generate")
    assert follow_status(expected_commands=planning)["phase"] == "implementation"
    workset = (task_dir / "generated" / "agent-workset.md").read_text(encoding="utf-8")
    assert "## Conversational Closeout" in workset
    assert "explicitly run `evidence-harness evidence --task <slug>` to refresh an existing evidence report" in workset
    cli("evidence", *task_args)
    original_report = evidence_report.read_bytes()
    closeout = status()["closeout"]
    revision = closeout["task_revision"]
    assert closeout["verification"] == verification.relative_to(project_tmp).as_posix()
    assert closeout["review_decision"] == decision.relative_to(project_tmp).as_posix()
    assert "closeout" not in json.loads(cli("status", *task_args, "--json"))

    # Exercise the edits directed by the adapter after a message identifies a task and check.
    def record_reported_pass(check):
        assert check in planned_checks
        text = verification.read_text(encoding="utf-8")
        result = f"- Developer-reported passed: {check} (task revision `{revision}`)."
        if result not in text.splitlines():
            pending = f"- Pending: {check}\n"
            assert pending in text
            verification.write_text(text.replace(pending, result + "\n", 1), encoding="utf-8")

    before_selection = _snapshot(project_tmp)
    ambiguous = json.loads(cli("status", "--json", "--schema-version", "2"))
    assert ambiguous["selected_task"] is None
    assert "closeout" not in ambiguous
    wrong_task = json.loads(cli("status", "--task", "other-task", "--json", "--schema-version", "2"))
    assert wrong_task["selected_task"] == "other-task"
    assert "closeout" not in wrong_task
    unknown = json.loads(cli("status", "--task", "unknown-task", "--json", "--schema-version", "2", expected=2))
    assert "error" in unknown
    assert _snapshot(project_tmp) == before_selection

    record_reported_pass("manual smoke test")
    assert "- Pending: test:viewer" in verification.read_text(encoding="utf-8")
    partial = follow_status(expected_commands=(*planning, "evidence", "validate"))
    assert partial["outcome"] == "REVIEW_REQUIRED"
    assert partial["validation_clean"] is False
    assert any("pending" in finding["message"] for finding in partial["findings"])
    assert evidence_report.read_bytes() != original_report

    decision_line = f"- Developer decision: accepted (task revision `{revision}`)."

    def record_acceptance():
        task = decision.read_text(encoding="utf-8")
        if decision_line not in task.splitlines():
            decision.write_text(f"{task.rstrip()}\n\n## Review Decisions\n\n{decision_line}\n", encoding="utf-8")

    record_reported_pass("test:viewer")
    record_acceptance()
    final = follow_status(expected_commands=(*planning, "evidence", "validate"))
    assert final["outcome"] == "COMPLETE"
    assert final["validation_clean"] is final["integrity_clean"] is True
    assert final["closeout"]["task_revision"] == revision
    assert "verification passed" in cli("verify")

    before_duplicate = _snapshot(project_tmp)
    record_reported_pass("manual smoke test")
    record_reported_pass("test:viewer")
    record_acceptance()
    assert status() == final
    assert _snapshot(project_tmp) == before_duplicate
    assert decision.read_text(encoding="utf-8").count(decision_line) == 1
    assert verification.read_text(encoding="utf-8").count("Developer-reported passed:") == 2

    current_report = evidence_report.read_bytes()
    evidence_report.write_bytes(current_report + b"\nUnauthorized edit.\n")
    blocked = status()
    assert blocked["outcome"] == "BLOCKED"
    assert blocked["integrity_clean"] is False
    assert "closeout" not in blocked
    evidence_report.write_bytes(current_report)

    candidate_file = project_tmp / "viewer.py"
    candidate_file.write_text('LABEL = "Fiscal year"\n', encoding="utf-8")
    cli("review", "prepare", *task_args, "--file", candidate_file.name)
    review = json.loads(cli("review", "status", *task_args, "--json"))["records"][0]
    result_path = project_tmp / review["path"] / "result.json"
    result = review["result"]
    result.update(verdict="no_findings", summary="Reviewed the Viewer label.")
    result["reviewer"]["name"] = "Fixture reviewer"
    result_path.write_text(json.dumps(result), encoding="utf-8")
    assert json.loads(cli("review", "status", *task_args, "--json"))["state"] == "current"
    candidate_file.write_text('LABEL = "Fiscal year group"\n', encoding="utf-8")
    stale_review = json.loads(cli("review", "status", *task_args, "--json"))["records"][0]
    assert stale_review["state"] == "stale"
    assert stale_review["changed_files"] == [candidate_file.name]
    with (task_dir / "evidence.md").open("a", encoding="utf-8") as stream:
        stream.write("\nThe Viewer now groups filings by fiscal year.\n")
    changed = follow_status(expected_commands=(*planning, "validate"))
    assert changed["outcome"] == "REVIEW_REQUIRED"
    assert changed["closeout"]["task_revision"] != revision
    assert any("decision applies to an earlier task revision" in item["message"] for item in changed["findings"])
    assert decision_line in decision.read_text(encoding="utf-8")


def test_cli_regenerates_stale_handoff_after_planning_outputs_are_fresh(
    project_tmp, monkeypatch, capsys
):
    monkeypatch.chdir(project_tmp)

    def cli(*args):
        code = main(list(args))
        output = capsys.readouterr()
        assert code == 0, output.out + output.err
        return output.out

    cli("init")
    cli("task", "start", "Workflow Task")
    _write_user_flow_sources(project_tmp)
    task_args = ("--task", SLUG)
    planning = ("preflight", "spec", "test-contract")
    for command in (*planning, "generate"):
        cli(command, *task_args)

    status_args = ("status", *task_args, "--json")
    legacy_output = cli(*status_args)
    legacy = json.loads(legacy_output)
    assert legacy["phase"] == "implementation"
    assert legacy["workflow_status_schema_version"] == 1
    assert cli(*status_args, "--schema-version", "1") == legacy_output
    current = json.loads(cli(*status_args, "--schema-version", "2"))
    assert current["workflow_status_schema_version"] == 2
    assert current["outcome"] == legacy["outcome"] == "REVIEW_REQUIRED"
    assert len(current["next_actions"]) == 2
    for action, old_action in zip(current["next_actions"], legacy["next_actions"], strict=True):
        assert action == {**old_action, "authority": "work_within_existing_authorization"}
    assert "Work within existing authorization:" in cli("status", *task_args)
    workset = _task_path(project_tmp, "generated/agent-workset.md")
    old_workset = workset.read_bytes()
    old_criterion = b"Status blocks when generated artifacts drift."
    new_criterion = b"Status alerts when generated artifacts drift."
    assert old_criterion in old_workset
    acceptance = _task_path(project_tmp, "acceptance.md")
    before_edit = acceptance.stat()
    acceptance.write_bytes(acceptance.read_bytes().replace(old_criterion, new_criterion))
    os.utime(acceptance, ns=(before_edit.st_atime_ns, before_edit.st_mtime_ns))
    assert acceptance.stat().st_size == before_edit.st_size
    assert acceptance.stat().st_mtime_ns == before_edit.st_mtime_ns
    assert json.loads(cli(*status_args))["phase"] == "preflight"
    for command in planning:
        cli(command, *task_args)

    before_status = _snapshot(project_tmp)
    before_mtimes = {path: path.stat().st_mtime_ns for path in project_tmp.rglob("*")}
    stale_output = cli(*status_args)
    stale = json.loads(stale_output)
    assert all(value == "fresh" for value in stale["lineage"].values())
    assert workset.read_bytes() == old_workset
    assert new_criterion not in old_workset
    assert stale["phase"] == "implementation_handoff"
    assert stale["outcome"] == "NEXT"
    assert [action["command"] for action in stale["next_actions"]] == [
        f"evidence-harness generate --task {SLUG}"
    ]
    assert cli(*status_args) == stale_output
    assert _snapshot(project_tmp) == before_status
    assert {path: path.stat().st_mtime_ns for path in project_tmp.rglob("*")} == before_mtimes

    cli("generate", *task_args)
    assert new_criterion in workset.read_bytes()
    assert old_criterion not in workset.read_bytes()
    assert json.loads(cli(*status_args))["phase"] == "implementation"


@pytest.mark.parametrize("filename", TASK_ARTIFACT_FILENAMES)
def test_each_task_source_can_make_the_handoff_stale(project_tmp, filename):
    _prepare_generated_user_flow(project_tmp)
    source = _task_path(project_tmp, filename)
    source.write_bytes(source.read_bytes() + b"\nAdditional source detail.\n")
    _refresh_planning_outputs(project_tmp)

    state = resolve_workflow_state(project_tmp, SLUG)
    assert set(state.lineage_freshness.values()) == {FreshnessState.FRESH}
    assert state.phase is WorkflowPhase.IMPLEMENTATION_HANDOFF
    assert state.findings[0].code == "handoff_sources_stale"
    assert state.next_actions[0].command == f"evidence-harness generate --task {SLUG}"
    assert run_generate(project_tmp, SLUG)[0] == 0
    assert resolve_workflow_state(project_tmp, SLUG).phase is WorkflowPhase.IMPLEMENTATION


def test_handoff_requests_missing_source_recovery_before_regeneration(project_tmp):
    _prepare_generated_user_flow(project_tmp)
    source = _task_path(project_tmp, "coupling-notes.md")
    original = source.read_bytes()
    source.unlink()
    _refresh_planning_outputs(project_tmp)

    before = _snapshot(project_tmp)
    code, output = status_project(project_tmp, SLUG, json_output=True)
    assert code == 0
    recovery = json.loads("\n".join(output))
    assert set(recovery["lineage"].values()) == {"fresh"}
    assert recovery["phase"] == "implementation_handoff"
    assert recovery["outcome"] == "REVIEW_REQUIRED"
    assert recovery["next_actions"] == [
        {
            "kind": "human",
            "text": (
                f"Restore {source.relative_to(project_tmp).as_posix()} "
                f"and rerun evidence-harness status --task {SLUG}."
            ),
            "command": None,
        }
    ]
    assert status_project(project_tmp, SLUG, json_output=True) == (code, output)
    recovery_v2 = json.loads(status_project(project_tmp, SLUG, json_output=True, schema_version=2)[1][0])
    assert recovery_v2["next_actions"] == [{**recovery["next_actions"][0], "authority": "human_decision"}]
    assert _snapshot(project_tmp) == before

    source.mkdir()
    state = resolve_workflow_state(project_tmp, SLUG)
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED
    assert state.findings[0].code == "task_source_unsafe"
    source.rmdir()

    source.write_bytes(original)
    assert resolve_workflow_state(project_tmp, SLUG).phase is WorkflowPhase.PREFLIGHT
    _refresh_planning_outputs(project_tmp)
    assert resolve_workflow_state(project_tmp, SLUG).phase is WorkflowPhase.IMPLEMENTATION

    source.write_bytes(original + b"\nAdditional coupling detail.\n")
    _refresh_planning_outputs(project_tmp)
    edited = resolve_workflow_state(project_tmp, SLUG)
    assert set(edited.lineage_freshness.values()) == {FreshnessState.FRESH}
    assert edited.phase is WorkflowPhase.IMPLEMENTATION_HANDOFF
    assert edited.outcome is WorkflowOutcomeCategory.NEXT
    assert edited.next_actions[0].command == f"evidence-harness generate --task {SLUG}"


@pytest.mark.parametrize("invalid", ["incomplete", "unsupported", "duplicate_key", "other_task"])
def test_invalid_owned_handoff_metadata_routes_to_regeneration(project_tmp, invalid):
    _prepare_generated_user_flow(project_tmp)
    path = _task_path(project_tmp, "generated/context-manifest.yaml")
    original = path.read_text(encoding="utf-8")
    replacements = {
        "incomplete": "schema_version: 1\n",
        "unsupported": original.replace("schema_version: 1", "schema_version: 999", 1),
        "duplicate_key": original + "schema_version: 1\n",
        "other_task": original.replace(SLUG, "different-task"),
    }
    path.write_text(replacements[invalid], encoding="utf-8")
    write_manifest(project_tmp)

    state = resolve_workflow_state(project_tmp, SLUG)
    assert state.phase is WorkflowPhase.IMPLEMENTATION_HANDOFF
    assert state.findings[0].code == "handoff_snapshot_unknown"
    assert state.next_actions[0].command == f"evidence-harness generate --task {SLUG}"
    assert run_generate(project_tmp, SLUG)[0] == 0
    assert resolve_workflow_state(project_tmp, SLUG).phase is WorkflowPhase.IMPLEMENTATION


def test_inconsistent_pair_hash_blocks_even_with_clean_main_manifest(project_tmp):
    _prepare_generated_user_flow(project_tmp)
    path = _task_path(project_tmp, "generated/agent-workset.md")
    path.write_bytes(path.read_bytes() + b"\nWorkset from another snapshot.\n")
    write_manifest(project_tmp)

    state = resolve_workflow_state(project_tmp, SLUG)
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED
    assert state.integrity_clean is False
    assert state.findings[0].code == "handoff_workset_hash_mismatch"


@pytest.mark.parametrize("missing_source", [False, True])
def test_unmanaged_workset_blocks_regeneration_even_with_force(project_tmp, missing_source):
    _prepare_generated_user_flow(project_tmp)
    if missing_source:
        _task_path(project_tmp, "coupling-notes.md").unlink()
        _refresh_planning_outputs(project_tmp)
    path = _task_path(project_tmp, "generated/agent-workset.md")
    _forget_managed_file(project_tmp, path)
    before = _snapshot(project_tmp)

    state = resolve_workflow_state(project_tmp, SLUG)
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED
    assert state.findings[0].code == "handoff_output_conflict"
    assert "unmanaged existing file" in state.findings[0].message
    assert run_generate(project_tmp, SLUG, force=True)[0] == 1
    assert _snapshot(project_tmp) == before


def _assert_integrity_blocked_without_implementation_guidance(output: list[str]) -> None:
    rendered = "\n".join(output)
    assert "phase: blocked" in rendered
    assert "outcome: BLOCKED" in rendered
    assert "Implement the task" not in rendered
    assert "agent-workset.md handoff" not in rendered


def test_generated_workset_drift_blocks_before_implementation(project_tmp):
    _prepare_generated_user_flow(project_tmp)
    target = _task_path(project_tmp, "generated/agent-workset.md")
    target.write_bytes(target.read_bytes() + b"\ngenerated drift")

    code, output = status_project(project_tmp, SLUG)

    assert code == 0
    _assert_integrity_blocked_without_implementation_guidance(output)


@pytest.mark.parametrize("missing", [False, True])
def test_protected_context_manifest_drift_or_loss_blocks_implementation(project_tmp, missing):
    _prepare_generated_user_flow(project_tmp)
    target = _task_path(project_tmp, "generated/context-manifest.yaml")
    if missing:
        target.unlink()
    else:
        target.write_bytes(target.read_bytes() + b"\ngenerated_drift: true\n")

    code, output = status_project(project_tmp, SLUG)

    assert code == 0
    _assert_integrity_blocked_without_implementation_guidance(output)


def test_base_config_drift_blocks_before_workflow_progression(project_tmp):
    assert init_project(project_tmp)[0] == 0
    assert start_task(project_tmp, "Workflow Task")[0] == 0
    _task_path(project_tmp, "task.md").write_text(
        "# Task\n\n## Implementation Boundary\n\nReady for preflight.\n",
        encoding="utf-8",
    )
    _task_path(project_tmp, "acceptance.md").write_text(
        "# Acceptance\n\n## Requirements And Acceptance Criteria\n\n- Ready.\n",
        encoding="utf-8",
    )
    config_path = project_tmp / ".harness" / "config.yaml"
    config_path.write_bytes(config_path.read_bytes() + b"\ndrifted: true\n")

    code, output = status_project(project_tmp, SLUG)

    assert code == 0
    _assert_integrity_blocked_without_implementation_guidance(output)


def test_real_user_edit_flow_needs_no_manifest_refresh_helper(project_tmp):
    assert init_project(project_tmp)[0] == 0
    assert start_task(project_tmp, "Workflow Task")[0] == 0

    code, untouched = status_project(project_tmp, SLUG)
    assert code == 0
    assert "phase: task_definition" in untouched
    assert "outcome: REVIEW_REQUIRED" in untouched
    assert "outcome: BLOCKED" not in untouched
    assert [gap.path.name for gap in resolve_workflow_state(project_tmp, SLUG).task_definition_gaps] == [
        "task.md", "acceptance.md"
    ]

    _task_path(project_tmp, "acceptance.md").write_text(
        """# Acceptance

## Requirements And Acceptance Criteria

- Status gives a deterministic next command.
- Normal source edits require no hidden manifest maintenance.

## Protected Behavior And Non-Goals

- Generated output integrity remains strict.
""",
        encoding="utf-8",
    )
    code, acceptance_only = status_project(project_tmp, SLUG)
    assert code == 0
    assert "phase: task_definition" in acceptance_only
    assert "outcome: REVIEW_REQUIRED" in acceptance_only
    assert any("task.md" in line for line in acceptance_only)

    _task_path(project_tmp, "task.md").write_text(
        """# Task: Workflow Task

Task slug: `workflow-task`

## Implementation Boundary

Make status usable after direct edits to human-owned task source files.

Preserve strict integrity for generated and Harness-owned outputs.

## Assumptions And Open Questions

No blocking questions remain.
""",
        encoding="utf-8",
    )
    code, sources_ready = status_project(project_tmp, SLUG)
    assert code == 0
    assert "phase: preflight" in sources_ready
    assert "outcome: BLOCKED" not in sources_ready
    assert f"  evidence-harness preflight --task {SLUG}" in sources_ready
    assert not resolve_workflow_state(project_tmp, SLUG).task_definition_gaps

    _task_path(project_tmp, "test-contract.md").write_text(
        """# Test Contract

## Characterization Tests

- Preserve generated-output hash enforcement.

## Desired Behavior Tests

- Direct source edits remain navigable.

## Regression Tests

- Run the focused workflow tests.

## Negative And Edge Cases

- Unsafe task paths remain blocked.
""",
        encoding="utf-8",
    )
    factual_sources = {
        name: _task_path(project_tmp, name).read_bytes()
        for name in ("verification.md", "evidence.md")
    }
    assert run_preflight(project_tmp, SLUG)[0] == 0
    code, after_preflight = status_project(project_tmp, SLUG)
    assert code == 0
    assert "phase: specification" in after_preflight
    assert f"  evidence-harness spec --task {SLUG}" in after_preflight

    assert run_spec(project_tmp, SLUG)[0] == 0
    code, after_spec = status_project(project_tmp, SLUG)
    assert code == 0
    assert "phase: test_contract" in after_spec
    assert f"  evidence-harness test-contract --task {SLUG}" in after_spec

    assert run_test_contract_review(project_tmp, SLUG)[0] == 0
    code, after_test_contract = status_project(project_tmp, SLUG)
    assert code == 0
    assert "phase: implementation_handoff" in after_test_contract
    assert f"  evidence-harness generate --task {SLUG}" in after_test_contract

    assert run_generate(project_tmp, SLUG)[0] == 0
    code, after_generate = status_project(project_tmp, SLUG)
    assert code == 0
    assert "phase: implementation" in after_generate
    assert "outcome: REVIEW_REQUIRED" in after_generate
    assert {name: _task_path(project_tmp, name).read_bytes() for name in factual_sources} == factual_sources
    reports = "\n".join(
        _task_path(project_tmp, filename).read_text(encoding="utf-8")
        for filename in ("preflight.md", "spec.md", "test-contract-review.md")
    )
    assert "warning: no verification commands" not in reports
    assert "warning: verification results are not recorded yet" not in reports
    assert "warning: evidence expectations" not in reports


def test_uninitialized_and_initialized_without_tasks_navigate_forward(project_tmp):
    uninitialized = resolve_workflow_state(project_tmp)
    assert uninitialized.phase is WorkflowPhase.UNINITIALIZED
    assert uninitialized.outcome is WorkflowOutcomeCategory.NEXT
    assert uninitialized.next_actions[0].command == "evidence-harness init"

    assert init_project(project_tmp)[0] == 0
    no_tasks = resolve_workflow_state(project_tmp)
    assert no_tasks.phase is WorkflowPhase.TASK_SELECTION
    assert no_tasks.next_actions[0].command == 'evidence-harness task start "<task>"'


def test_empty_or_incomplete_harness_is_not_reported_as_initialized(project_tmp):
    (project_tmp / ".harness").mkdir()
    empty = resolve_workflow_state(project_tmp)
    assert empty.initialized is False
    assert empty.phase is WorkflowPhase.UNINITIALIZED
    assert empty.next_actions[0].command == "evidence-harness init"


@pytest.mark.parametrize("missing", ["config.yaml", "manifest.json"])
def test_missing_required_initialization_marker_returns_init_guidance(project_tmp, missing):
    assert init_project(project_tmp)[0] == 0
    (project_tmp / ".harness" / missing).unlink()

    state = resolve_workflow_state(project_tmp)

    assert state.initialized is False
    assert state.phase is WorkflowPhase.UNINITIALIZED
    assert state.outcome is WorkflowOutcomeCategory.NEXT
    assert state.next_actions[0].command == "evidence-harness init"


@pytest.mark.parametrize("relative", [".harness", ".harness/config.yaml", ".harness/manifest.json"])
def test_unsafe_initialization_path_is_blocked(project_tmp, monkeypatch, relative):
    assert init_project(project_tmp)[0] == 0
    target = project_tmp / relative
    original_is_symlink = Path.is_symlink

    def mocked_is_symlink(path: Path) -> bool:
        return path == target or original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", mocked_is_symlink)
    state = resolve_workflow_state(project_tmp)

    assert state.initialized is False
    assert state.phase is WorkflowPhase.BLOCKED
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED
    assert state.integrity_clean is False


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("config.yaml", "[unterminated\n"),
        ("manifest.json", "{}\n"),
    ],
)
def test_invalid_initialization_metadata_is_blocked(project_tmp, filename, content):
    assert init_project(project_tmp)[0] == 0
    (project_tmp / ".harness" / filename).write_text(content, encoding="utf-8")

    state = resolve_workflow_state(project_tmp)

    assert state.initialized is False
    assert state.phase is WorkflowPhase.BLOCKED
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED


def test_single_task_is_auto_selected_and_multiple_tasks_require_choice(project_tmp):
    _prepare_task(project_tmp)
    single = resolve_workflow_state(project_tmp)
    assert single.selected_task == SLUG

    assert start_task(project_tmp, "Another Task")[0] == 0
    multiple = resolve_workflow_state(project_tmp)
    assert multiple.selected_task is None
    assert multiple.available_tasks == ("another-task", SLUG)
    assert multiple.next_actions[0].command == "evidence-harness status --task <slug>"

    explicit = resolve_workflow_state(project_tmp, SLUG)
    assert explicit.selected_task == SLUG


def test_missing_unsafe_and_invalid_task_directories_are_not_selected(project_tmp):
    assert init_project(project_tmp)[0] == 0
    (project_tmp / ".harness" / "tasks" / "bad_name").mkdir()
    state = resolve_workflow_state(project_tmp)
    assert state.available_tasks == ()

    code, messages = status_project(project_tmp, "missing-task")
    assert code == 2
    assert messages[-1] == "error: Task folder does not exist: .harness/tasks/missing-task"
    code, messages = status_project(project_tmp, "../unsafe")
    assert code == 2
    assert "Task slug is unsafe" in messages[-1]


def test_filling_task_only_keeps_real_acceptance_template_in_task_definition(project_tmp):
    assert init_project(project_tmp)[0] == 0
    assert start_task(project_tmp, "Workflow Task")[0] == 0
    _task_path(project_tmp, "task.md").write_text(
        """# Task: Workflow Task

## Implementation Boundary

Implement real-template readiness checks.

## Assumptions And Open Questions

No blocking questions remain.
""",
        encoding="utf-8",
    )

    code, messages = status_project(project_tmp, SLUG)

    assert code == 0
    assert "phase: task_definition" in messages
    assert "outcome: REVIEW_REQUIRED" in messages
    assert any("acceptance.md" in line for line in messages)


def test_missing_task_source_is_recoverable_task_definition_work(project_tmp):
    assert init_project(project_tmp)[0] == 0
    assert start_task(project_tmp, "Workflow Task")[0] == 0
    _task_path(project_tmp, "task.md").unlink()

    state = resolve_workflow_state(project_tmp, SLUG)

    assert state.phase is WorkflowPhase.TASK_DEFINITION
    assert state.outcome is WorkflowOutcomeCategory.REVIEW_REQUIRED
    assert state.integrity_clean is None


def test_task_source_final_symlink_is_blocked_by_workflow(project_tmp, monkeypatch):
    assert init_project(project_tmp)[0] == 0
    assert start_task(project_tmp, "Workflow Task")[0] == 0
    target = _task_path(project_tmp, "task.md")
    original_is_symlink = Path.is_symlink

    def mocked_is_symlink(path: Path) -> bool:
        return path == target or original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", mocked_is_symlink)
    state = resolve_workflow_state(project_tmp, SLUG)

    assert state.phase is WorkflowPhase.BLOCKED
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED
    assert state.findings[0].path == f".harness/tasks/{SLUG}/task.md"


@pytest.mark.parametrize("filename", ["task.md", "acceptance.md"])
def test_task_definition_gate_requires_only_task_and_acceptance(project_tmp, filename):
    _prepare_task(project_tmp)
    _task_path(project_tmp, filename).write_text(f"# {filename}\n\nTODO\n", encoding="utf-8")
    write_manifest(project_tmp)
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.TASK_DEFINITION
    assert state.outcome is WorkflowOutcomeCategory.REVIEW_REQUIRED
    assert filename in state.next_actions[0].text
    gap, = state.task_definition_gaps
    assert gap.path.as_posix() == f".harness/tasks/{SLUG}/{filename}"
    assert gap.section == {
        "task.md": "Implementation Boundary",
        "acceptance.md": "Requirements And Acceptance Criteria",
    }[filename]


def test_todo_evidence_does_not_prevent_preflight_navigation(project_tmp, monkeypatch):
    _prepare_task(project_tmp, evidence="# Evidence\n\nTODO\n")
    _patch_lineage(monkeypatch, preflight=FreshnessState.MISSING)
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.PREFLIGHT
    assert state.next_actions[0].command == f"evidence-harness preflight --task {SLUG}"


@pytest.mark.parametrize("freshness", [FreshnessState.MISSING, FreshnessState.STALE])
def test_preflight_missing_or_stale_is_the_first_producer(project_tmp, monkeypatch, freshness):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch, preflight=freshness, spec=FreshnessState.MISSING)
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.PREFLIGHT
    assert tuple(action.command for action in state.next_actions) == (
        f"evidence-harness preflight --task {SLUG}",
    )


@pytest.mark.parametrize("key", ["spec", "requirements_projection"])
@pytest.mark.parametrize("freshness", [FreshnessState.MISSING, FreshnessState.STALE])
def test_spec_pair_has_one_deduplicated_producer_action(project_tmp, monkeypatch, key, freshness):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch, **{key: freshness})
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.SPECIFICATION
    assert tuple(action.command for action in state.next_actions) == (
        f"evidence-harness spec --task {SLUG}",
    )


@pytest.mark.parametrize(
    "plan",
    ["TODO", "Run tests.", "Not applicable.", "No automated tests because this is a wording change. Manual review is acceptable."],
)
def test_test_definition_gate_precedes_test_contract_producer(project_tmp, monkeypatch, plan):
    _prepare_task(project_tmp)
    _task_path(project_tmp, "test-contract.md").write_text(
        f"# Test Contract\n\n## Desired Behavior Tests\n\n{plan}\n", encoding="utf-8"
    )
    write_manifest(project_tmp)
    _patch_lineage(monkeypatch, test_contract_review=FreshnessState.MISSING)
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.TEST_CONTRACT
    assert state.outcome is WorkflowOutcomeCategory.REVIEW_REQUIRED
    assert "test-contract.md" in state.next_actions[0].text


def test_test_contract_missing_or_stale_navigates_to_one_command(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch, test_contract_review=FreshnessState.STALE)
    state = resolve_workflow_state(project_tmp)
    assert state.next_actions[0].command == f"evidence-harness test-contract --task {SLUG}"


def test_unknown_lineage_with_blocker_is_blocked(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    states = _lineage(preflight=FreshnessState.UNKNOWN)
    result = LineageResolutionResult(
        states.derived_freshness,
        (
            ContextFinding(
                "unsafe_lineage_input",
                FindingLevel.BLOCKER,
                ".harness/manifest.json",
                "Lineage cannot be trusted.",
            ),
        ),
    )
    monkeypatch.setattr(workflow_module, "resolve_derived_freshness", lambda *_: result)
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.BLOCKED
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED


@pytest.mark.parametrize(
    ("workset", "context", "expected_workset", "expected_context"),
    [
        (False, False, WorkflowArtifactState.MISSING, WorkflowArtifactState.MISSING),
        (True, False, WorkflowArtifactState.PRESENT, WorkflowArtifactState.MISSING),
        (False, True, WorkflowArtifactState.MISSING, WorkflowArtifactState.PRESENT),
    ],
)
def test_missing_handoff_member_navigates_to_generate(
    project_tmp, monkeypatch, workset, context, expected_workset, expected_context
):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch)
    if workset or context:
        assert run_generate(project_tmp, SLUG)[0] == 0
        missing = _task_path(
            project_tmp,
            "generated/context-manifest.yaml" if workset else "generated/agent-workset.md",
        )
        missing.unlink()
        _forget_managed_file(project_tmp, missing)
    if workset:
        install_released_v1_with_current_task_records(project_tmp)
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.IMPLEMENTATION_HANDOFF
    assert state.generated_workset is expected_workset
    assert state.context_manifest is expected_context
    assert state.next_actions[0].command == f"evidence-harness generate --task {SLUG}"
    assert any(finding.code == "handoff_snapshot_unknown" for finding in state.findings) == (workset or context)
    assert run_generate(project_tmp, SLUG)[0] == 0
    assert resolve_workflow_state(project_tmp).phase is WorkflowPhase.EVIDENCE
    if workset:
        manifest = project_tmp / ".harness" / "manifest.json"
        assert "manifest_schema_version" not in json.loads(manifest.read_text(encoding="utf-8"))


def test_nonregular_generated_output_is_blocked(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch)
    generated = _task_path(project_tmp, "generated")
    generated.mkdir()
    (generated / "agent-workset.md").write_text("ready\n", encoding="utf-8")
    (generated / "context-manifest.yaml").mkdir()
    state = resolve_workflow_state(project_tmp)
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED
    assert state.context_manifest is WorkflowArtifactState.UNSAFE


def test_nondirectory_generated_parent_is_blocked(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch)
    _task_path(project_tmp, "generated").write_text("user file\n", encoding="utf-8")

    state = resolve_workflow_state(project_tmp)
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED
    assert state.findings[0].code == "handoff_output_conflict"


@pytest.mark.parametrize(
    ("evidence", "verification"),
    [
        ("# Evidence\n\nTODO\n", "# Verification\n\npytest\n\nTests passed.\n"),
        ("# Evidence\n\nImplemented.\n", "# Verification\n\nManual only.\n\nTests passed.\n"),
        ("# Evidence\n\nImplemented.\n", "# Verification\n\npytest\n\nNot run yet.\n"),
        ("# Evidence\n\nImplemented.\n", "# Verification\n\n## Commands And Tests To Run Later\n\npytest\n\n## Results\n\nExpected: tests passed.\n"),
        ("# Evidence\n\nImplemented.\n", "# Verification\n\n## Not Run / Why\n\npytest was not run because the test service was offline.\n"),
    ],
)
def test_implementation_gate_requires_evidence_command_and_result(
    project_tmp, monkeypatch, evidence, verification
):
    _prepare_task(project_tmp, evidence=evidence, verification=verification)
    _patch_lineage(monkeypatch)
    assert run_generate(project_tmp, SLUG)[0] == 0
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.IMPLEMENTATION
    assert state.outcome is WorkflowOutcomeCategory.REVIEW_REQUIRED


def test_ready_implementation_without_evidence_report_navigates_to_evidence(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch)
    assert run_generate(project_tmp, SLUG)[0] == 0
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.EVIDENCE
    assert state.next_actions[0].command == f"evidence-harness evidence --task {SLUG}"


def test_manual_only_plan_can_reach_evidence_after_an_observed_check(project_tmp):
    _prepare_generated_user_flow(project_tmp)
    _task_path(project_tmp, "test-contract.md").write_text(
        "# Test Contract\n\n## Test Intent\n\n"
        "Automated tests are not practical because this only changes report wording.\n"
        "Manual review will compare the rendered heading and the existing report navigation.\n",
        encoding="utf-8",
    )
    _refresh_planning_outputs(project_tmp)
    assert run_generate(project_tmp, SLUG)[0] == 0
    assert resolve_workflow_state(project_tmp, SLUG).phase is WorkflowPhase.IMPLEMENTATION

    _task_path(project_tmp, "evidence.md").write_text("# Evidence\n\nUpdated the report heading.\n", encoding="utf-8")
    _task_path(project_tmp, "verification.md").write_text(
        "# Verification\n\n## Manual Review Notes\n\n"
        "Opened the report and observed the new heading and working tab navigation.\n",
        encoding="utf-8",
    )
    _refresh_planning_outputs(project_tmp)
    assert resolve_workflow_state(project_tmp, SLUG).phase is WorkflowPhase.IMPLEMENTATION_HANDOFF
    assert run_generate(project_tmp, SLUG)[0] == 0
    assert resolve_workflow_state(project_tmp, SLUG).phase is WorkflowPhase.EVIDENCE


def test_nonregular_evidence_report_is_blocked(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch)
    assert run_generate(project_tmp, SLUG)[0] == 0
    _task_path(project_tmp, "evidence-report.md").mkdir()
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.BLOCKED
    assert state.evidence_report is WorkflowArtifactState.UNSAFE


@pytest.mark.parametrize(
    ("currentness", "blocker", "phase", "outcome"),
    [
        (ValidationCurrentnessState.MISSING, False, WorkflowPhase.VALIDATION, WorkflowOutcomeCategory.NEXT),
        (ValidationCurrentnessState.STALE, False, WorkflowPhase.VALIDATION, WorkflowOutcomeCategory.NEXT),
        (ValidationCurrentnessState.UNKNOWN, False, WorkflowPhase.VALIDATION, WorkflowOutcomeCategory.NEXT),
        (ValidationCurrentnessState.UNKNOWN, True, WorkflowPhase.BLOCKED, WorkflowOutcomeCategory.BLOCKED),
        (ValidationCurrentnessState.INVALID, True, WorkflowPhase.BLOCKED, WorkflowOutcomeCategory.BLOCKED),
    ],
)
def test_validation_currentness_navigation(
    project_tmp, monkeypatch, currentness, blocker, phase, outcome
):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch)
    assert run_generate(project_tmp, SLUG)[0] == 0
    _write_evidence_report(project_tmp)
    _patch_currentness(monkeypatch, currentness, blocker=blocker)
    state = resolve_workflow_state(project_tmp)
    assert state.phase is phase
    assert state.outcome is outcome
    if outcome is WorkflowOutcomeCategory.NEXT:
        assert state.next_actions[0].command == f"evidence-harness validate --task {SLUG}"


def test_current_semantic_blockers_warnings_and_clean_are_distinct(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _write_clean_semantic_outputs(project_tmp)
    _patch_lineage(monkeypatch)
    _patch_currentness(monkeypatch, ValidationCurrentnessState.CURRENT)

    clean = resolve_workflow_state(project_tmp)
    assert clean.phase is WorkflowPhase.COMPLETE
    assert clean.outcome is WorkflowOutcomeCategory.COMPLETE
    assert clean.validation_clean is True
    assert clean.next_actions[0].authority is WorkflowActionAuthority.HUMAN_DECISION

    (project_tmp / ".github" / "workflows").rmdir()
    warning = resolve_workflow_state(project_tmp)
    assert warning.phase is WorkflowPhase.REVIEW
    assert warning.outcome is WorkflowOutcomeCategory.REVIEW_REQUIRED
    assert warning.validation_blocker_count == 0
    assert warning.validation_warning_count == 1
    assert warning.integrity_clean is True
    assert warning.next_actions[0].authority is WorkflowActionAuthority.HUMAN_DECISION
    assert warning.next_actions[0].text == (
        "Review and resolve or accept the current validation warning."
    )
    human_code, human = status_project(project_tmp)
    assert human_code == 0
    assert "  validation: current (0 blocker(s), 1 warning(s))" in human
    assert "  repository integrity: clean" in human

    (project_tmp / ".github" / "workflows").mkdir()
    _task_path(project_tmp, "architecture-notes.md").write_text(
        "# Architecture\n\nTODO\n", encoding="utf-8"
    )
    write_manifest(project_tmp)
    assert run_generate(project_tmp, SLUG)[0] == 0
    blocker = resolve_workflow_state(project_tmp)
    assert blocker.phase is WorkflowPhase.BLOCKED
    assert blocker.outcome is WorkflowOutcomeCategory.BLOCKED
    assert blocker.validation_blocker_count
    assert blocker.next_actions[0].authority is WorkflowActionAuthority.HUMAN_DECISION


@pytest.mark.parametrize("key", ["spec", "preflight", "test_contract_review"])
def test_complete_is_prevented_by_any_stale_lineage_stage(project_tmp, monkeypatch, key):
    _prepare_task(project_tmp)
    _write_clean_semantic_outputs(project_tmp)
    _patch_lineage(monkeypatch, **{key: FreshnessState.STALE})
    _patch_currentness(monkeypatch, ValidationCurrentnessState.CURRENT)
    state = resolve_workflow_state(project_tmp)
    assert state.outcome is not WorkflowOutcomeCategory.COMPLETE


def test_integrity_failure_precedes_complete(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _write_clean_semantic_outputs(project_tmp)
    _patch_lineage(monkeypatch)
    _patch_currentness(monkeypatch, ValidationCurrentnessState.CURRENT)
    (project_tmp / ".harness" / "config.yaml").write_text("drifted: true\n", encoding="utf-8")
    state = resolve_workflow_state(project_tmp)
    assert state.phase is WorkflowPhase.BLOCKED
    assert state.integrity_clean is False


def test_complete_retains_final_full_verification(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _write_clean_semantic_outputs(project_tmp)
    _patch_lineage(monkeypatch)
    _patch_currentness(monkeypatch, ValidationCurrentnessState.CURRENT)
    real_verify = workflow_module.verify_project
    policy_calls: list[bool] = []

    def recording_verify(
        root: Path,
        *,
        allow_human_source_readiness: bool = False,
    ) -> tuple[int, list[str]]:
        policy_calls.append(allow_human_source_readiness)
        return real_verify(
            root,
            allow_human_source_readiness=allow_human_source_readiness,
        )

    monkeypatch.setattr(workflow_module, "verify_project", recording_verify)

    state = resolve_workflow_state(project_tmp)

    assert state.phase is WorkflowPhase.COMPLETE
    assert state.outcome is WorkflowOutcomeCategory.COMPLETE
    assert policy_calls == [True, False]


def test_review_reuses_successful_integrity_check_without_second_verification(
    project_tmp, monkeypatch
):
    _prepare_task(project_tmp)
    _write_clean_semantic_outputs(project_tmp)
    (project_tmp / ".github" / "workflows").rmdir()
    _patch_lineage(monkeypatch)
    _patch_currentness(monkeypatch, ValidationCurrentnessState.CURRENT)
    real_verify = workflow_module.verify_project
    policy_calls: list[bool] = []

    def recording_verify(
        root: Path,
        *,
        allow_human_source_readiness: bool = False,
    ) -> tuple[int, list[str]]:
        policy_calls.append(allow_human_source_readiness)
        return real_verify(
            root,
            allow_human_source_readiness=allow_human_source_readiness,
        )

    monkeypatch.setattr(workflow_module, "verify_project", recording_verify)

    state = resolve_workflow_state(project_tmp)

    assert state.phase is WorkflowPhase.REVIEW
    assert state.integrity_clean is True
    assert policy_calls == [True]


def test_bounded_status_findings_do_not_change_authoritative_current_count(
    project_tmp, monkeypatch
):
    _prepare_task(project_tmp)
    _write_clean_semantic_outputs(project_tmp)
    _patch_lineage(monkeypatch)
    _patch_currentness(monkeypatch, ValidationCurrentnessState.CURRENT)
    inspection = workflow_module.inspect_validation_snapshot(
        workflow_module.capture_validation_snapshot(project_tmp, SLUG)
    )
    warnings = tuple(
        ValidationFinding("warning", f"current warning {index}.")
        for index in range(7)
    )
    monkeypatch.setattr(
        workflow_module,
        "inspect_validation_snapshot",
        lambda *_: replace(
            inspection,
            findings=warnings,
            blocker_count=0,
            warning_count=7,
            info_count=0,
            clean=False,
        ),
    )

    state = resolve_workflow_state(project_tmp)

    assert state.validation_warning_count == 7
    assert len(state.findings) == 6
    assert state.findings[-1].message == "2 additional finding(s) omitted."


def test_complete_is_prevented_by_generated_output_integrity_drift(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _write_clean_semantic_outputs(project_tmp)
    _patch_lineage(monkeypatch)
    _patch_currentness(monkeypatch, ValidationCurrentnessState.CURRENT)
    _task_path(project_tmp, "generated/context-manifest.yaml").write_text(
        "schema_version: drifted\n", encoding="utf-8"
    )

    state = resolve_workflow_state(project_tmp)

    assert state.phase is WorkflowPhase.BLOCKED
    assert state.outcome is WorkflowOutcomeCategory.BLOCKED
    assert state.integrity_clean is False
    assert any("hash drift detected" in finding.message for finding in state.findings)


def test_workflow_models_are_frozen_and_lineage_mapping_is_immutable(project_tmp):
    state = resolve_workflow_state(project_tmp)
    with pytest.raises(FrozenInstanceError):
        state.phase = WorkflowPhase.COMPLETE
    with pytest.raises(TypeError):
        state.lineage_freshness["spec"] = FreshnessState.FRESH


def test_human_and_json_status_are_compact_deterministic_and_read_only(project_tmp, monkeypatch):
    _prepare_task(project_tmp)
    _patch_lineage(monkeypatch, preflight=FreshnessState.MISSING)
    before = _snapshot(project_tmp)

    human_code, human = status_project(project_tmp)
    first_code, first = status_project(project_tmp, json_output=True)
    second_code, second = status_project(project_tmp, json_output=True)

    assert human_code == first_code == second_code == 0
    assert len(human) <= 25
    assert "phase: preflight" in human
    assert "outcome: NEXT" in human
    assert sum(line.strip() == f"evidence-harness preflight --task {SLUG}" for line in human) == 1
    assert first == second
    document = json.loads(first[0])
    assert document["workflow_status_schema_version"] == 1
    assert tuple(document["lineage"]) == tuple(sorted(LINEAGE_KEYS))
    assert document["next_actions"] == [
        {
            "command": f"evidence-harness preflight --task {SLUG}",
            "kind": "command",
            "text": f"evidence-harness preflight --task {SLUG}",
        }
    ]
    output = "\n".join((*human, *first))
    assert str(project_tmp) not in output
    assert "generated_at" not in first[0]
    assert "token-abcdefghijklmnop" not in output
    assert _snapshot(project_tmp) == before
