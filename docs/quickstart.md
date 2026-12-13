# Quickstart

## 1. Install

Install with `uv` using Python 3.11 or newer.

```bash
uv tool install ai-sdlc-harness
evidence-harness --version
```

You can also use `pipx install ai-sdlc-harness`. See [installation and upgrades](compatibility.md#install-or-upgrade).

## 2. Give your agent a task

Open your coding agent in the repository where you want to work. Paste the prompt with your own change and acceptance criteria.

```text
Use Evidence Harness to [describe the change and how I’ll know it works].
Run `evidence-harness init` from the repository root. Use `evidence-harness adapter install --help` to find and install the adapter for this agent, if supported.
Read the installed `SKILL.md` if available. Use `evidence-harness task start` to create the task. Follow `evidence-harness status --task <slug> --json --schema-version 2` within my request. Stop when you need my decision or hit a blocker.
```

## Watch progress

```bash
evidence-harness report
```

Open the local URL it prints. Click **Refresh** to see saved updates across tasks in this workspace.

[CLI reference](cli-reference.md) · [Concepts](concepts.md) · [Workflow](harness-flow.md)
