from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import threading
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

import pytest

import ai_sdlc_harness.report as report
from ai_sdlc_harness.cli import main
from ai_sdlc_harness.init import init_project
from ai_sdlc_harness.preflight import run_preflight
from ai_sdlc_harness.review import MAX_FILE_BYTES, ReviewError, inspect_reviews, prepare_review
from ai_sdlc_harness.task import start_task


@pytest.fixture
def project(tmp_path):
    assert init_project(tmp_path)[0] == 0
    assert start_task(tmp_path, "Example")[0] == 0
    (tmp_path / "app.py").write_text('password = "private-value"\n# <script>alert(1)</script>\nreturn_value = 42\n', encoding="utf-8")
    assert prepare_review(tmp_path, "example", ["app.py"])[0] == 0
    latest = inspect_reviews(tmp_path, "example")["records"][0]
    path = tmp_path / latest["path"] / "result.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    result.update(verdict="changes_requested", summary="Check the return value.")
    result["reviewer"]["name"] = "Declared reviewer"
    result["findings"] = [{"severity": "warning", "message": "Inspect the return value", "path": "app.py", "line": 3}]
    result["checks"] = [
        {"command": "pytest", "mode": "reviewed", "outcome": "passed", "observation": "Read the implementer log; did not rerun."},
        {"command": "integration tests", "mode": "not_run", "outcome": "skipped", "observation": "No test service available."},
    ]
    path.write_text(json.dumps(result), encoding="utf-8")
    return tmp_path


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_report_is_read_only_redacts_and_resolves_scoped_code(project):
    before = snapshot(project)
    doc = report.report_document(project, "example")
    assert snapshot(project) == before
    assert doc["workflow"]["workflow_status_schema_version"] == 1
    assert all("authority" not in action for action in doc["workflow"]["next_actions"])
    assert "evidence_brief" not in doc
    assert "follow_up_briefs" not in doc
    assert doc["reviews"]["state"] == "current"
    assert doc["reviews"]["records"][0]["result"]["reviewer"]["name"] == "Declared reviewer"
    assert doc["references"][0]["line"] == 3
    assert doc["references"][0]["state"] == "present"
    assert "private-value" not in json.dumps(doc)
    assert "[REDACTED]" in doc["sources"][0]["text"]
    assert "<script>alert(1)</script>" in doc["sources"][0]["text"]  # UI renders as text.
    assert [c["mode"] for c in doc["reviews"]["records"][0]["result"]["checks"]] == ["reviewed", "not_run"]
    assert "_observations" not in doc


def test_refresh_detects_edits_without_attaching_old_line_to_new_code(project):
    report.report_document(project, "example")
    (project / "app.py").write_text("# Completely different candidate\n", encoding="utf-8")
    doc = report.report_document(project, "example")
    assert doc["reviews"]["state"] == "stale"
    assert doc["references"][0]["state"] == "stale"
    assert "Completely different" not in doc["references"][0]["text"]
    assert "Completely different" in doc["sources"][0]["text"]


def test_report_explains_preflight_freshness_without_changing_workflow(project_tmp, monkeypatch, capsys):
    monkeypatch.chdir(project_tmp)

    def cli(*args):
        code = main(list(args))
        output = capsys.readouterr()
        assert code == 0, output.out + output.err
        return output.out

    slug = "preflight-refresh"
    task_args = ("--task", slug)
    task_root = project_tmp / ".harness" / "tasks" / slug
    preflight_path = task_root / "preflight.md"
    relative_path = preflight_path.relative_to(project_tmp).as_posix()
    rerun = f"evidence-harness preflight --task {slug}"

    def inspect():
        before = snapshot(project_tmp)
        doc = report.report_document(project_tmp, slug)
        status = json.loads(cli("status", *task_args, "--json"))
        assert snapshot(project_tmp) == before
        assert doc["workflow"] == status
        item = next(item for item in doc["artifacts"] if item["path"] == relative_path)
        return item, status

    cli("init")
    cli("task", "start", "Preflight refresh")
    item, _ = inspect()
    assert item["state"] == "missing"
    assert item["pending_state"] == "pending_generation"
    assert "freshness" not in item

    cli("preflight", *task_args)
    item, status = inspect()
    assert status["phase"] == "task_definition"
    assert status["lineage"]["preflight"] is None
    assert item["state"] == "present"
    assert "# Preflight Report" in item["text"]
    assert item["freshness"] == {"state": "saved_unchecked"}

    (task_root / "task.md").write_text(
        "# Task\n\n## Implementation Boundary\n\nRead the saved planning record.\n", encoding="utf-8"
    )
    (task_root / "acceptance.md").write_text(
        "# Acceptance\n\n## Requirements And Acceptance Criteria\n\nRead the recorded input state.\n",
        encoding="utf-8",
    )
    item, status = inspect()
    assert status["lineage"]["preflight"] == "stale"
    assert status["next_actions"][0]["command"] == rerun
    assert item["freshness"] == {
        "state": "stale", "message": "Tracked Preflight inputs changed.", "rerun_command": rerun,
    }

    cli("preflight", *task_args)
    item, status = inspect()
    assert status["lineage"]["preflight"] == "fresh"
    assert item["freshness"] == {"state": "fresh"}

    manifest_path = project_tmp / ".harness" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    record = next(
        record for record in manifest["generated_artifact_provenance"]
        if record["output_path"] == relative_path
    )
    record["producer_version"] -= 1
    unchanged = snapshot(project_tmp)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    unchanged[manifest_path.relative_to(project_tmp)] = manifest_path.read_bytes()
    item, status = inspect()
    assert snapshot(project_tmp) == unchanged
    assert status["lineage"]["preflight"] == "stale"
    assert status["next_actions"][0]["command"] == rerun
    assert item["freshness"] == {
        "state": "stale",
        "message": "The recorded Preflight producer revision differs from the current revision.",
        "rerun_command": rerun,
    }

    resolve_workflow = report.resolve_workflow_state
    with monkeypatch.context() as without_cause:
        without_cause.setattr(
            report,
            "resolve_workflow_state",
            lambda root, task: replace(resolve_workflow(root, task), preflight_stale_causes=()),
        )
        item, status = inspect()
    assert status["lineage"]["preflight"] == "stale"
    assert item["freshness"] == {
        "state": "stale",
        "message": "The saved Preflight no longer matches its recorded provenance.",
        "rerun_command": rerun,
    }

    preflight_path.unlink()
    item, status = inspect()
    assert status["outcome"] == "BLOCKED"
    assert item["state"] == "missing"
    assert "pending_state" not in item
    assert "freshness" not in item


def test_report_distinguishes_pending_artifacts_from_lost_records(project_tmp, monkeypatch, capsys):
    monkeypatch.chdir(project_tmp)

    def cli(*args):
        code = main(list(args))
        output = capsys.readouterr()
        assert code == 0, output.out + output.err
        return output.out

    slug = "financial-filings"
    task_args = ("--task", slug)
    task_dir = project_tmp / ".harness" / "tasks" / slug
    prefix = task_dir.relative_to(project_tmp).as_posix()
    planning = ("preflight.md", "spec.md", "requirements.yaml", "test-contract-review.md")
    handoff = ("generated/agent-workset.md", "generated/context-manifest.yaml")
    later = ("evidence-report.md", "validation-report.md")

    def inspect():
        before = snapshot(project_tmp)
        doc = report.report_document(project_tmp, slug, workflow_schema_version=2, include_evidence_brief=True)
        assert snapshot(project_tmp) == before
        return doc, {item["path"].removeprefix(prefix + "/"): item for item in doc["artifacts"]}

    cli("init")
    cli("task", "start", "Financial Filings")
    task_inputs = {
        "task.md": "# Task: Financial Filings\n\n## Implementation Boundary\n\nShow filing dates in the Viewer.\n",
        "acceptance.md": "# Acceptance\n\n## Requirements And Acceptance Criteria\n\n- Show the fiscal year.\n",
        "test-contract.md": "# Test Contract\n\n## Test Intent\n\n- Check that the Viewer shows the fiscal year.\n",
    }
    for name, content in task_inputs.items():
        (task_dir / name).write_text(content, encoding="utf-8")

    source = task_dir / "coupling-notes.md"
    original = source.read_bytes()
    source.unlink()
    _, before_planning = inspect()
    source.write_bytes(original)

    for command in ("preflight", "spec", "test-contract"):
        cli(command, *task_args)
    before_status = snapshot(project_tmp)
    status = json.loads(cli("status", *task_args, "--json", "--schema-version", "2"))
    assert snapshot(project_tmp) == before_status
    assert status["phase"] == "implementation_handoff"
    assert status["outcome"] == "NEXT"
    assert set(status["lineage"].values()) == {"fresh"}
    assert set(status["generated_handoff"].values()) == {"missing"}
    assert status["next_actions"][0]["command"] == f"evidence-harness generate --task {slug}"
    assert not any(finding["code"] == "handoff_snapshot_unknown" for finding in status["findings"])

    assert before_planning[source.name]["state"] == "missing"
    assert "pending_state" not in before_planning[source.name]
    assert {before_planning[name]["pending_state"] for name in planning} == {"pending_generation"}
    doc, records = inspect()
    assert doc["workflow"] == status
    assert all(records[name]["state"] == "present" for name in planning)
    assert {records[name]["pending_state"] for name in handoff} == {"pending_handoff"}
    assert {records[name]["pending_state"] for name in later} == {"expected_after_implementation"}

    generated = task_dir / "generated"
    generated.write_text("A file occupies the handoff directory.\n", encoding="utf-8")
    doc, records = inspect()
    assert doc["workflow"]["outcome"] == "BLOCKED"
    assert all(records[name]["state"] == "unreadable" for name in handoff)
    assert all("pending_state" not in records[name] for name in handoff)
    generated.unlink()

    cli("generate", *task_args)
    doc, records = inspect()
    assert doc["workflow"]["phase"] == "implementation"
    closeout = doc["workflow"]["closeout"]
    assert closeout == {
        "task_revision": closeout["task_revision"],
        "test_plan": f"{prefix}/test-contract.md",
        "verification": f"{prefix}/verification.md",
        "review_decision": f"{prefix}/task.md",
        "evidence_report": f"{prefix}/evidence-report.md",
    }
    assert len(closeout["task_revision"]) == 64
    assert all(records[name]["state"] == "present" for name in handoff)
    assert all("pending_state" not in records[name] for name in handoff)

    for name in handoff:
        (task_dir / name).unlink()
    doc, records = inspect()
    assert doc["workflow"]["outcome"] == "BLOCKED"
    assert "closeout" not in doc["workflow"]
    for name in handoff:
        assert records[name]["state"] == "missing"
        assert "pending_state" not in records[name]
        message = f"missing file {prefix}/{name}"
        assert any(finding["level"] == "blocker" and finding["message"] == message for finding in doc["workflow"]["findings"])


def test_evidence_brief_reads_bounded_source_sections_and_preserves_review_scope(project):
    task = project / ".harness" / "tasks" / "example"
    (task / "acceptance.md").write_text(
        "# Acceptance\n\n## Acceptance Criteria\n\n- The returned value remains 42.\n", encoding="utf-8"
    )
    (task / "evidence.md").write_text(
        "# Evidence\n\n## Final Evidence\n\n- Adapted the return format.\n"
        "password = \"private-brief-value\"\n"
        "## Changed Artifacts\n\n- app.py\n", encoding="utf-8"
    )
    (task / "verification.md").write_text(
        "# Verification\n\n## Commands And Tests To Run Later\n\n- pytest other.py\n"
        "\n## Results\n\n" + "\n" * 125 + "- 2 passed.\n"
        + ("- A detailed observation.\n" * 7)
        + "\n## Not Run / Why\n\n- Integration check skipped because the service was offline.\n"
        "\n## Manual Review Notes\n\n- Observed the value in the UI.\n", encoding="utf-8"
    )
    before = snapshot(project)

    doc = report.report_document(project, "example", include_evidence_brief=True)

    assert snapshot(project) == before
    brief = doc["evidence_brief"]
    assert brief["requirements"]["text"] == "- The returned value remains 42."
    assert brief["requirements"]["path"].endswith("/acceptance.md")
    assert "[REDACTED]" in brief["what_changed"]["text"]
    assert "private-brief-value" not in json.dumps(doc)
    assert brief["artifacts_updated"]["text"] == "- app.py"
    assert not brief["tests_run"]["text"]
    assert "2 passed" in brief["results"]["text"]
    assert brief["results"]["truncated"] is True
    results_ref = brief["results"]["reference"]
    assert results_ref["text"].splitlines()[results_ref["line"] - results_ref["start_line"]] == "## Results"
    assert "service was offline" in brief["not_run"]["text"]
    skipped_ref = brief["not_run"]["reference"]
    assert skipped_ref["path"].endswith("/verification.md")
    assert skipped_ref["text"].splitlines()[skipped_ref["line"] - skipped_ref["start_line"]] == "## Not Run / Why"
    assert "Observed the value" in brief["manual_review"]["text"]
    assert doc["reviews"]["state"] == "stale"
    assert doc["reviews"]["records"][0]["selected_files"] == ["app.py"]
    assert doc["references"][0]["state"] == "stale"


@pytest.mark.parametrize("state", ["empty", "TODO-only", "missing artifact", "unreadable artifact"])
def test_evidence_brief_distinguishes_unfilled_sections_from_unavailable_sources(project, state):
    verification = project / ".harness" / "tasks" / "example" / "verification.md"
    if state == "empty":
        verification.write_text("# Verification\n\n## Results\n\n## Manual Review Notes\n", encoding="utf-8")
    elif state == "missing artifact":
        verification.unlink()
    elif state == "unreadable artifact":
        verification.write_bytes(b"\xff")
    before = snapshot(project)

    doc = report.report_document(project, "example", include_evidence_brief=True)

    assert snapshot(project) == before
    item = doc["evidence_brief"]["results"]
    assert item["path"] == verification.relative_to(project).as_posix()
    assert item["state"] == state
    assert item["text"] == ""
    if state in {"empty", "TODO-only"}:
        reference = item["reference"]
        assert reference["path"] == item["path"]
        assert reference["state"] == "present"
        assert reference["text"].splitlines()[reference["line"] - reference["start_line"]] == "## Results"
    else:
        assert "reference" not in item


def test_follow_up_brief_stays_scoped_to_the_selected_finding(project):
    task = project / ".harness" / "tasks" / "example"
    (task / "acceptance.md").write_text(
        "# Acceptance\n\n## Acceptance Criteria\n\n- Preserve the sample value.\n", encoding="utf-8"
    )
    assert prepare_review(project, "example", ["app.py"])[0] == 0
    review = inspect_reviews(project, "example")["records"][0]
    result_file = project / review["path"] / "result.json"
    result = json.loads(result_file.read_text(encoding="utf-8"))
    result.update(verdict="changes_requested", summary="Review findings are ready.")
    result["reviewer"]["name"] = "Reviewer"
    result["findings"] = [
        {"severity": "warning", "message": "Confirm the sample output.\npassword = private-brief-value", "path": "app.py", "line": 3},
        {"severity": "warning", "message": "An unrelated finding.", "path": None, "line": None},
        {"severity": "info", "message": "Investigate the recorded location.", "path": "app.py", "line": 90},
    ]
    result["checks"] = [
        {"mode": "reviewed", "outcome": "passed", "command": "read-past-check", "observation": "Read older output."},
        {"mode": "not_run", "outcome": "skipped", "command": "skipped-check", "observation": "Unavailable."},
        {"mode": "executed", "outcome": "failed", "command": "pytest tests/test_app.py", "observation": "Output changed."},
    ]
    result_file.write_text(json.dumps(result), encoding="utf-8")
    before = snapshot(project)

    doc = report.report_document(project, "example", include_evidence_brief=True)

    assert snapshot(project) == before
    assert doc["reviews"]["state"] == "current"
    brief, unscoped, unresolved = doc["follow_up_briefs"]
    assert "app.py:3" in brief
    assert "Keep edits in app.py. Ask before widening the edit scope." in brief
    assert "Preserve the sample value" in brief
    assert "An unrelated finding" not in brief
    assert "> Confirm the sample output." in brief
    assert "private-brief-value" not in brief
    assert "[REDACTED]" in brief
    assert "> pytest tests/test_app.py" in brief
    assert "read-past-check" not in brief
    assert "skipped-check" not in brief
    assert "get the developer's agreement before editing" in unscoped
    assert "app.py:90" not in unresolved
    assert "Re-locate and confirm the issue" in unresolved
    plan = doc["review_plan_prompt"]
    assert "Review findings (3)" in plan
    assert review["path"] + "/result.json" in plan
    assert "every entry in the result's findings list" in plan
    assert "Wait for the developer" in plan
    assert "An unrelated finding" not in plan

    (project / "app.py").write_text("return_value = 43\n", encoding="utf-8")
    stale_doc = report.report_document(project, "example", include_evidence_brief=True)
    stale_brief = stale_doc["follow_up_briefs"][0]
    assert "Review state at report refresh: stale" in stale_brief
    assert "Review state at report refresh: stale" in stale_doc["review_plan_prompt"]
    assert "app.py:3" not in stale_brief
    assert "Re-locate and confirm the issue" in stale_brief

    result["verdict"] = "pending"
    result_file.write_text(json.dumps(result), encoding="utf-8")
    pending_doc = report.report_document(project, "example", include_evidence_brief=True)
    assert pending_doc["follow_up_briefs"] == [None, None, None]
    assert "review_plan_prompt" not in pending_doc


def test_excerpts_are_bounded_and_out_of_range_is_explicit(project):
    (project / "long.py").write_text("line\n" * 200, encoding="utf-8")
    excerpt = report._excerpt(project, "long.py", 80)
    assert excerpt["truncated"] is True
    assert excerpt["start_line"] == 73
    assert len(excerpt["text"].splitlines()) == 120
    assert report._excerpt(project, "long.py", 201)["state"] == "unresolved"


def test_multiline_key_is_redacted_before_excerpt_and_lines_are_preserved(project):
    text = "-----BEGIN " + "PRIVATE KEY-----\n" + "private-body\n" * 20 + "-----END " + "PRIVATE KEY-----\nvisible = 1\n"
    (project / "embedded.txt").write_text(text, encoding="utf-8")
    excerpt = report._excerpt(project, "embedded.txt", 15)
    assert "private-body" not in excerpt["text"]
    assert excerpt["start_line"] == 8
    assert excerpt["total_lines"] == 23
    assert excerpt["text"].splitlines()[-1] == "visible = 1"


def test_moving_snapshot_is_refused(monkeypatch, project):
    calls = []
    def collect(*args):
        calls.append(1)
        return {"version": len(calls)}
    monkeypatch.setattr(report, "_collect", collect)
    with pytest.raises(ReviewError, match="changed"):
        report.report_document(project, "example")
    assert len(calls) == 4


def test_empty_project_is_actionable_and_does_not_initialize(tmp_path):
    doc = report.report_document(tmp_path)
    assert not list(tmp_path.iterdir())
    assert doc["workflow"]["selected_task"] is None
    assert doc["workflow"]["next_actions"]


@pytest.fixture
def server(project):
    server = report.create_report_server(project, "example")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def request(server, suffix="data", *, method="GET", headers=None, path=None):
    url = urlsplit(server.report_url)
    connection = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
    try:
        connection.request(method, path if path is not None else url.path + suffix, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def test_server_serves_only_local_read_only_views(server, project):
    before = snapshot(project)
    status, headers, body = request(server)
    assert status == 200
    document = json.loads(body)
    assert document["reviews"]["state"] == "current"
    assert document["task_titles"] == {"example": "Example"}
    assert document["reviews"]["records"][0]["result"]["reviewer"] == {"fresh_context": "unknown"}
    assert b"Declared reviewer" not in body
    assert document["workflow"]["workflow_status_schema_version"] == 2
    assert document["workflow"]["next_actions"][0]["authority"] == "human_decision"
    assert document["evidence_brief"]["results"]["state"] == "TODO-only"
    assert document["evidence_brief"]["results"]["text"] == ""
    assert "app.py:3" in document["follow_up_briefs"][0]
    assert headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert "Access-Control-Allow-Origin" not in headers
    html_status, _, html = request(server, "")
    assert html_status == 200
    assert b"<title>Evidence Harness workspace report</title>" in html
    assert b"evidence-harness status --json" in html
    assert request(server, "style.css")[0] == 200
    assert request(server, "app.js")[0] == 200
    assert request(server, path="/data")[0] == 404
    assert request(server, "app.py")[0] == 404
    for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
        assert request(server, method=method)[0] == 405
    for headers in ({"Host": "attacker.test"}, {"Origin": "https://attacker.test"}, {"Sec-Fetch-Site": "cross-site"}):
        assert request(server, headers=headers)[0] == 403
    assert snapshot(project) == before


@pytest.mark.parametrize("query", ["?file=app.py", "?task=example&task=other", "?task=../../outside"])
def test_invalid_queries_do_not_disclose_files(server, query):
    status, _, body = request(server, "data" + query)
    assert status == 409
    assert "private-value" not in body.decode()


def test_task_switch_and_manual_refresh_read_latest_data(server, project):
    assert start_task(project, "Second task")[0] == 0
    status, _, body = request(server, "data?task=second-task")
    assert status == 200
    assert json.loads(body)["workflow"]["selected_task"] == "second-task"
    assert json.loads(body)["task_titles"]["second-task"] == "Second task"
    assert json.loads(body)["reviews"]["state"] == "not_requested"
    (project / "app.py").write_text("changed", encoding="utf-8")
    assert json.loads(request(server)[2])["reviews"]["state"] == "stale"


def test_report_explains_only_the_unfinished_task_definition_records(server, project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    prefix = ".harness/tasks/example"
    task = project / prefix / "task.md"
    acceptance = project / prefix / "acceptance.md"
    sections = {"task.md": "Implementation Boundary", "acceptance.md": "Requirements And Acceptance Criteria"}

    def inspect():
        before = snapshot(project)
        status, _, body = request(server, "data?task=example")
        assert status == 200
        doc = json.loads(body)
        assert main(["status", "--task", "example", "--json", "--schema-version", "2"]) == 0
        assert doc["workflow"] == json.loads(capsys.readouterr().out)
        assert snapshot(project) == before
        return doc

    def assert_gate(*filenames):
        doc = inspect()
        assert doc["workflow"]["phase"] == "task_definition"
        assert "task_definition" not in doc["workflow"]
        guide = doc["task_definition"]
        assert [(record["path"], record["section"]) for record in guide["records"]] == [
            (f"{prefix}/{name}", sections[name]) for name in filenames
        ]
        assert guide["preflight_command"] == "evidence-harness preflight --task example"
        assert "Ask me to review the draft before running Preflight." in guide["draft_prompt"]
        for name in sections:
            assert (f"{prefix}/{name}" in guide["draft_prompt"]) == (name in filenames)
        return doc

    assert_gate("task.md", "acceptance.md")
    ready_task = "# Task: Example\n\n## Implementation Boundary\n\nClarify the report's definition gate.\n"
    task.write_text(ready_task, encoding="utf-8")
    assert_gate("acceptance.md")

    acceptance.write_text(
        "# Acceptance\n\n## Requirements And Acceptance Criteria\n\n- Show the unfinished sections.\n",
        encoding="utf-8",
    )
    task.write_text(
        "# Task: Example\n\n## Implementation Boundary\n\nTODO: Define the change.\n\n"
        "## Assumptions And Open Questions\n\nThe report is read-only.\n",
        encoding="utf-8",
    )
    assert_gate("task.md")

    task.unlink()
    missing = assert_gate("task.md")
    assert any(item["path"] == f"{prefix}/task.md" and item["state"] == "missing" for item in missing["artifacts"])

    task.write_text(ready_task, encoding="utf-8")
    ready = inspect()
    assert ready["workflow"]["phase"] == "preflight"
    assert "task_definition" not in ready


def test_workspace_report_aggregates_task_trace_and_review_without_writes(server, project):
    assert start_task(project, "Second task")[0] == 0
    original_task = project / ".harness" / "tasks" / "example"
    (original_task / "evidence.md").write_text(
        "# Evidence\n\n## Final Evidence\n\nChanged the parser to accept a valid format.\n"
        "\n## Changed Artifacts\n\n- parser.py\n"
        "\n## Scope Changes\n\nExclude the legacy format.\n"
        "\n## Review Decisions\n\nKeep the existing error message.\n",
        encoding="utf-8",
    )
    other_task = project / ".harness" / "tasks" / "second-task"
    (other_task / "evidence.md").write_text(
        "# Evidence\n\n## Decisions\n\nDefer the cleanup.\n",
        encoding="utf-8",
    )
    before = snapshot(project)

    status, _, body = request(server, "workspace")

    assert status == 200
    tasks = {task["slug"]: task for task in json.loads(body)["tasks"]}
    assert set(tasks) == {"example", "second-task"}
    first = tasks["example"]
    assert first["workflow"]["phase"] == "task_definition"
    assert first["review"]["state"] == "stale"
    assert first["review"]["verdict"] == "changes_requested"
    assert first["review"]["scope"] == ["app.py"]
    assert first["review"]["finding_count"] == 1
    trace = {entry["label"]: entry for entry in first["trace"]}
    assert trace["Files recorded in evidence"]["text"] == "- parser.py"
    assert trace["Scope changes"]["text"] == "Exclude the legacy format."
    assert trace["Review decisions"]["text"] == "Keep the existing error message."
    assert trace["Review decisions"]["path"].endswith("/example/evidence.md")
    assert tasks["second-task"]["review"]["state"] == "not_requested"
    assert any(entry["text"] == "Defer the cleanup." for entry in tasks["second-task"]["trace"])
    assert b"Declared reviewer" not in body
    assert b"private-value" not in body
    assert request(server, "workspace?task=example")[0] == 409
    assert snapshot(project) == before

    (other_task / "evidence.md").write_text(
        "# Evidence\n\n## Decisions\n\nResume the cleanup.\n",
        encoding="utf-8",
    )
    assert b"Resume the cleanup." in request(server, "workspace")[2]


def test_workspace_orders_saved_task_records_by_write_time(server, project):
    assert start_task(project, "Newer task")[0] == 0
    tasks = project / ".harness" / "tasks"
    older = tasks / "example"
    newer = tasks / "newer-task"
    (newer / "task.md").write_text(
        "# Task: Newer task\n\n## Implementation Boundary\n\nCheck the report order.\n", encoding="utf-8"
    )
    acceptance = newer / "acceptance.md"
    acceptance.write_text(
        "# Acceptance\n\n## Requirements And Acceptance Criteria\n\n- Show the most recent updates first.\n",
        encoding="utf-8",
    )
    baseline = 1_700_000_000
    for path in tasks.rglob("*"):
        if path.is_file():
            os.utime(path, (baseline, baseline))
    os.utime(acceptance, (baseline + 10, baseline + 10))

    def inspect():
        before = snapshot(project)
        mtimes = {path: (project / path).stat().st_mtime_ns for path in before}
        status, _, body = request(server, "workspace")
        assert status == 200
        assert snapshot(project) == before
        assert {path: (project / path).stat().st_mtime_ns for path in before} == mtimes
        return json.loads(body)["tasks"]

    ordered = inspect()
    assert [task["slug"] for task in ordered] == ["newer-task", "example"]
    assert ordered[0]["workflow"]["outcome"] == "NEXT"
    assert ordered[1]["workflow"]["outcome"] == "REVIEW_REQUIRED"
    assert ordered[1]["review"]["verdict"] == "changes_requested"
    assert inspect() == ordered

    for path in (project / "app.py", project / ".harness" / "cache.json", older / "scratch.md"):
        path.write_text("An edit outside the recognized task records.\n", encoding="utf-8")
        os.utime(path, (baseline + 100, baseline + 100))
    assert [task["slug"] for task in inspect()] == ["newer-task", "example"]

    workset = older / "generated" / "agent-workset.md"
    workset.mkdir(parents=True)
    oversized = workset.parent / "context-manifest.yaml"
    oversized.write_bytes(b"x" * (MAX_FILE_BYTES + 1))
    os.utime(workset, (baseline + 100, baseline + 100))
    os.utime(oversized, (baseline + 100, baseline + 100))
    assert [task["slug"] for task in inspect()] == ["newer-task", "example"]

    source = older / "verification.md"
    source.write_text("# Verification\n\n## Results\n\nObserved the correct ordering.\n", encoding="utf-8")
    os.utime(source, (baseline + 20, baseline + 20))
    assert [task["slug"] for task in inspect()] == ["example", "newer-task"]

    assert run_preflight(project, "newer-task")[0] == 0
    output = newer / "preflight.md"
    os.utime(output, (baseline + 30, baseline + 30))
    assert [task["slug"] for task in inspect()] == ["newer-task", "example"]

    os.utime(output, (baseline + 20, baseline + 20))
    assert [task["slug"] for task in inspect()] == ["example", "newer-task"]
    assert [task["slug"] for task in inspect()] == ["example", "newer-task"]


def test_workspace_counts_a_saved_result_from_an_earlier_review(server, project):
    first = inspect_reviews(project, "example")["records"][0]
    assert prepare_review(project, "example", ["app.py"])[0] == 0
    latest = inspect_reviews(project, "example")["records"][0]
    assert latest["review_id"] != first["review_id"]
    assert start_task(project, "Newer task")[0] == 0
    tasks = project / ".harness" / "tasks"
    baseline = 1_700_000_000
    for path in tasks.rglob("*"):
        if path.is_file():
            os.utime(path, (baseline, baseline))
    newer = tasks / "newer-task" / "task.md"
    os.utime(newer, (baseline + 10, baseline + 10))

    def inspect():
        status, _, body = request(server, "workspace")
        assert status == 200
        return json.loads(body)["tasks"]

    assert [task["slug"] for task in inspect()] == ["newer-task", "example"]
    scratch = project / latest["path"] / "scratch.md"
    scratch.write_text("This review note is outside the saved review records.\n", encoding="utf-8")
    os.utime(scratch, (baseline + 30, baseline + 30))
    assert [task["slug"] for task in inspect()] == ["newer-task", "example"]

    result_path = project / first["path"] / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    result["summary"] = "Saved an updated observation on the earlier review."
    result_path.write_text(json.dumps(result), encoding="utf-8")
    os.utime(result_path, (baseline + 20, baseline + 20))
    ordered = inspect()
    assert [task["slug"] for task in ordered] == ["example", "newer-task"]
    assert ordered[0]["review"]["state"] == "pending"
    assert ordered[0]["review"]["captured_at"] == latest["created_at"]


def test_cli_report_json_and_port_validation(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    assert main(["report", "--task", "example", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["report_schema_version"] == 1
    with pytest.raises(SystemExit):
        main(["report", "--port", "65536"])


def test_workspace_summary_filters_and_attention_links():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable for the report script test")
    result = subprocess.run(
        [node, str(Path(__file__).with_name("report_workspace_ui.cjs"))],
        input=json.dumps({"html": report.HTML, "script": report.SCRIPT}),
        encoding="utf-8",
        capture_output=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stdout + result.stderr
