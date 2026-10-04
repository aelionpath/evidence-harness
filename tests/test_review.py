from __future__ import annotations

import json

import pytest

import ai_sdlc_harness.review as review_module
from ai_sdlc_harness.cli import main
from ai_sdlc_harness.init import init_project
from ai_sdlc_harness.review import candidate, inspect_reviews, prepare_review, safe_read
from ai_sdlc_harness.task import start_task
from ai_sdlc_harness.workflow import resolve_workflow_state


@pytest.fixture
def review_project(tmp_path):
    assert init_project(tmp_path)[0] == 0
    assert start_task(tmp_path, "Example")[0] == 0
    (tmp_path / "app.py").write_text("def answer():\n    return 42\n", encoding="utf-8")
    return tmp_path


def prepare(root):
    code, messages = prepare_review(root, "example", ["app.py"])
    assert code == 0, messages
    record = inspect_reviews(root, "example")["records"][0]
    return root / record["path"]


def complete(record, **overrides):
    path = record / "result.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    result.update(verdict="no_findings", summary="Inspected the selected implementation.")
    result["reviewer"].update(name="Test reviewer", fresh_context="unknown")
    result.update(overrides)
    path.write_text(json.dumps(result), encoding="utf-8")
    return result


def test_prepare_preserves_workflow_manifest_and_earlier_records(review_project):
    root = review_project
    state = resolve_workflow_state(root, "example")
    original = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    first = prepare(root)
    first_contents = {p.name: p.read_bytes() for p in first.iterdir()}
    second = prepare(root)
    assert first != second
    assert first_contents == {p.name: p.read_bytes() for p in first.iterdir()}
    assert all((root / p).read_bytes() == data for p, data in original.items())
    assert resolve_workflow_state(root, "example") == state
    reviews = inspect_reviews(root, "example")
    assert reviews["records"][0]["review_id"] == second.name
    assert reviews["state"] == "pending"
    assert len(reviews["records"][0]["files"]) == 8


@pytest.mark.parametrize("path", ["app.py", ".harness/tasks/example/acceptance.md", ".harness/tasks/example/evidence.md"])
def test_relevant_edits_stale_the_exact_candidate(review_project, path):
    record = prepare(review_project)
    complete(record)
    assert inspect_reviews(review_project, "example")["state"] == "current"
    with (review_project / path).open("ab") as stream:
        stream.write(b"\n# New content\n")
    latest = inspect_reviews(review_project, "example")["records"][0]
    assert latest["state"] == "stale"
    assert latest["changed_files"] == [path]
    assert latest["separation"] == "unverified"


def test_scope_is_explicit_and_tracks_creation_deletion_and_exact_bytes(review_project):
    root = review_project
    before = candidate(root, "example", ["app.py", "new.py"])
    (root / "outside.py").write_text("not selected", encoding="utf-8")
    assert candidate(root, "example", ["new.py", "app.py", "app.py"]) == before
    (root / "new.py").write_text("new", encoding="utf-8")
    assert candidate(root, "example", ["app.py", "new.py"])["digest"] != before["digest"]
    (root / "new.py").unlink()
    data = (root / "app.py").read_bytes()
    (root / "app.py").write_bytes(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n") + b" ")
    assert candidate(root, "example", ["app.py", "new.py"])["digest"] != before["digest"]
    (root / "app.py").unlink()
    assert candidate(root, "example", ["app.py", "new.py"])["digest"] != before["digest"]


@pytest.mark.parametrize("path", ["../outside", "/outside", "C:/outside", "app.py:secret", "./app.py", ".git/config", ".env", "keys/key.pem", ".harness/config.yaml"])
def test_unsafe_and_sensitive_scope_is_rejected_without_writing(review_project, path):
    code, _ = prepare_review(review_project, "example", [path])
    assert code == 1
    assert not (review_project / ".harness/tasks/example/reviews").exists()


@pytest.mark.parametrize("content", [b"\x00binary", b"\xff", b"x" * 256001], ids=["binary", "encoding", "oversized"])
def test_unsupported_inputs_are_bounded_and_rejected(review_project, content):
    (review_project / "app.py").write_bytes(content)
    assert prepare_review(review_project, "example", ["app.py"])[0] == 1


@pytest.mark.parametrize("mutation", ["digest", "path", "json", "contradiction", "not_run", "identity"])
def test_invalid_results_fail_closed(review_project, mutation):
    record = prepare(review_project)
    result = complete(record)
    if mutation == "digest":
        result["candidate_digest"] = "0" * 64
    elif mutation == "path":
        result["verdict"] = "changes_requested"
        result["findings"] = [{"severity": "warning", "message": "Inspect", "path": "../outside", "line": 1}]
    elif mutation in ("contradiction", "not_run"):
        result["checks"] = [{"command": "pytest", "mode": "not_run" if mutation == "not_run" else "executed", "outcome": "failed", "observation": "Failure"}]
    elif mutation == "identity":
        result["reviewer"]["name"] = ""
    (record / "result.json").write_text("{" if mutation == "json" else json.dumps(result), encoding="utf-8")
    assert inspect_reviews(review_project, "example")["state"] == "invalid"


def test_missing_and_tampered_snapshot_are_not_current(review_project):
    record = prepare(review_project)
    (record / "result.json").unlink()
    assert inspect_reviews(review_project, "example")["state"] == "missing"
    path = record / "snapshot.json"
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    snapshot["files"][0]["sha256"] = "0" * 64
    path.write_text(json.dumps(snapshot), encoding="utf-8")
    assert inspect_reviews(review_project, "example")["state"] == "invalid"


def test_linked_files_are_never_read(review_project):
    link = review_project / "link.py"
    try:
        link.symlink_to(review_project / "app.py")
    except OSError:
        pytest.skip("Symlink creation unavailable on this host")
    with pytest.raises(ValueError):
        safe_read(review_project, "link.py")
    assert prepare_review(review_project, "example", ["link.py"])[0] == 1


def test_cli_json_remains_valid_after_redaction(review_project, monkeypatch, capsys):
    record = prepare(review_project)
    complete(record, summary='password = super-private\nObserved "quotes" safely.')
    monkeypatch.chdir(review_project)
    assert main(["review", "status", "--task", "example", "--json"]) == 0
    output = capsys.readouterr().out
    assert "super-private" not in output
    assert json.loads(output)["records"][0]["result"]["summary"].startswith("password = [REDACTED]")


@pytest.mark.parametrize("name", ["token", "refresh_token", "refresh-token", "refreshToken", "access_token"])
def test_opaque_token_assignments_are_redacted_without_moving_lines(name):
    value = f'"{name}": "synthetic-credential-value"\nnext line\n'
    redacted = review_module.display_text(value)
    assert "synthetic-credential-value" not in redacted
    assert redacted == f'"{name}": [REDACTED]\nnext line\n'


def test_limits_and_latest_pending_record_do_not_fall_back_to_old_success(review_project, monkeypatch):
    first = prepare(review_project)
    complete(first)
    second = prepare(review_project)
    monkeypatch.setattr(review_module, "MAX_REVIEWS", 1)
    reviews = inspect_reviews(review_project, "example")
    assert reviews["state"] == "pending"
    assert reviews["omitted"] == 1
    assert reviews["records"][0]["review_id"] == second.name
    assert prepare_review(review_project, "example", [f"file{i}.py" for i in range(101)])[0] == 1
    monkeypatch.setattr(review_module, "MAX_TOTAL_BYTES", 1)
    assert prepare_review(review_project, "example", ["app.py"])[0] == 1


def test_handoff_refuses_inputs_changing_during_preparation(review_project, monkeypatch):
    original = review_module.candidate
    def capture(*args):
        value = original(*args)
        with (review_project / "app.py").open("ab") as stream:
            stream.write(b"\n# concurrent edit\n")
        return value
    monkeypatch.setattr(review_module, "candidate", capture)
    assert prepare_review(review_project, "example", ["app.py"])[0] == 1
    assert not (review_project / ".harness/tasks/example/reviews").exists()
