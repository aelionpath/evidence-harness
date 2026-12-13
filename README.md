# Evidence Harness

Evidence Harness helps developers review AI-assisted changes: understand what was reported as checked, which code and requirements were reviewed, and what needs checking again after an edit. It keeps task intent, implementation evidence, and optional separate-review records in your repository, alongside your existing coding tools.

> **On this page**
>
> [Quickstart](#quickstart) · [Review evidence](#review-evidence-that-stays-tied-to-the-change) · [How it works](#a-workflow-around-your-coding-tools) · [Features](#what-it-provides)
>
> [Agent skills](#optional-agent-skills) · [Workflow outcomes](#workflow-outcomes) · [Integrity](#source-of-truth-and-integrity) · [Limits](#current-limits) · [Learn more](#learn-more)

<details>
<summary>Upgrading to v1.2.0?</summary>

The product is now Evidence Harness. For an existing `uv` installation, run `uv tool upgrade ai-sdlc-harness`. Use `evidence-harness` for new commands. The `ai-sdlc` command still works. If you use a repository Agent Skill, [refresh the managed skill](docs/cli-reference.md#refresh-a-managed-agent-skill) after upgrading.

</details>

---

<!-- Keep the Quickstart below in sync with docs/quickstart.md. -->

## Quickstart

### 1. Install

Install with `uv` using Python 3.11 or newer.

```bash
uv tool install ai-sdlc-harness
evidence-harness --version
```

You can also use `pipx install ai-sdlc-harness`. See [installation and upgrades](docs/compatibility.md#install-or-upgrade).

### 2. Give your agent a task

Open your coding agent in the repository where you want to work. Paste the prompt with your own change and acceptance criteria.

```text
Use Evidence Harness to [describe the change and how I’ll know it works].
Run `evidence-harness init` from the repository root. Use `evidence-harness adapter install --help` to find and install the adapter for this agent, if supported.
Read the installed `SKILL.md` if available. Use `evidence-harness task start` to create the task. Follow `evidence-harness status --task <slug> --json --schema-version 2` within my request. Stop when you need my decision or hit a blocker.
```

### Watch progress

```bash
evidence-harness report
```

Open the local URL it prints. Click **Refresh** to see saved updates across tasks in this workspace.

[CLI reference](docs/cli-reference.md) · [Concepts](docs/concepts.md) · [Workflow](docs/harness-flow.md)

[Back to top](#evidence-harness)

---

## Review Evidence That Stays Tied To The Change

| Question at review time | What Harness shows |
| --- | --- |
| What was checked? | Reviewer-recorded checks, outcomes, observations, and omissions, distinguishing checks reported as executed from existing evidence merely reviewed. |
| Which version was reviewed? | An exact-content fingerprint of explicitly selected code, tests, and configuration plus the seven task inputs. Uncommitted changes are supported. |
| Does that review still apply? | Whether those inputs still match the recorded candidate; relevant edits mark the review outdated and list changed files. |

For example, a reviewer records a check against `src/client.py` and its tests. If the implementation or acceptance criteria change afterward, Harness marks that review outdated. An old finding's line reference is no longer presented as a current code location. The developer can prepare a new handoff for the changed candidate.

Reviewer identity, session separation, and check execution are self-reported. Harness does not yet execute checks or capture their output. Its content fingerprint covers the selected files and task inputs, not every dependency or the execution environment; it identifies content but does not archive the old source bytes. A current record is evidence to inspect, not approval.

Use [the optional review instructions](docs/cli-reference.md#optional-separate-verification) with your existing human reviewer or coding tools. A different model is optional. The read-only local report brings the workflow, attention items, reviewer observations, and code references together.

![Selected code and task inputs are fingerprinted for review; relevant edits make the review outdated and require a new candidate](docs/images/review-currentness.png)

### Review the work locally

Run `evidence-harness report --task <task-slug>` from your project and open the local URL printed by the command. The page reads existing task records; use **Refresh** to see updates. Its four views cover workflow progress, human attention items, verification and evidence, and code/artifact excerpts.

For an optional review in a fresh session, prepare a handoff with `evidence-harness review prepare --task <task-slug> --file src/example.py --file tests/test_example.py`, using your own relevant paths. Open the printed handoff in your existing review tool and record observations in its sibling `result.json`. Harness distinguishes checks reported as executed, evidence merely reviewed, and checks not run. Relevant edits mark the review outdated. Context separation is self-reported, and only explicitly selected files and the seven task inputs are covered.

See the [CLI reference](docs/cli-reference.md#optional-separate-verification) for the result format, limits, and local report controls.

[Back to top](#evidence-harness)

---

## A Workflow Around Your Coding Tools

The existing task workflow turns a rough request into explicit task artifacts, a task-scoped implementation handoff, recorded evidence, and deterministic workflow status that humans and coding agents can follow.

| Role | Responsibility |
| --- | --- |
| **Coding agent** | Implements the change and runs authorized checks. |
| **Evidence Harness** | Structures, guides, and records the workflow. |
| **Developer** | Owns intent, consequential decisions, and acceptance. |

Evidence Harness provides first-party, repository-scoped integrations for Codex, Claude Code, and Gemini CLI while remaining agent-neutral. See [Compatibility](docs/compatibility.md) for detailed support and validation status.

### Execution boundaries

The Harness does not call an AI model or implement the task. It supplies the control layer around that work: scope, acceptance criteria, test intent, current generated context, integrity checks, and visible human-review boundaries.

Evidence Harness is a control layer, not a security sandbox. Harness boundaries are not security boundaries. It structures intent, context, workflow state, verification, and human decision points so coding agents have explicit workflow and authority boundaries. Those boundaries guide the intended development process but do not provide hard runtime enforcement. Use platform controls such as permissions, sandboxing, branch protections, CI/CD policy, and execution isolation where technical prevention is required.

The two layers are complementary: the agent runtime determines what execution is technically possible; the Harness makes explicit what work is intended, current, and reviewable.

With a repository Agent Skill installed, a coding agent can use Harness status as its workflow navigator, work from the current bounded handoff, record factual evidence and verification, and continue through routine safe steps without asking for approval after every command. It should stop when a real human decision is required, necessary information is unavailable, scope or intent is consequentially ambiguous, or Harness reports a blocking condition.

The diagram below describes the implementation workflow. “Autonomously” means this bounded, status-guided continuation, not guaranteed uninterrupted completion. Harness does not invoke or orchestrate the agent. The optional separate-review handoff adds another review step after implementation; “one handoff” does not describe that additional step, and “review-ready” does not mean approved or independently verified.

![Developer defines intent, Harness prepares bounded work, the coding agent executes, and the developer reviews structured results](docs/images/give-the-task-once.png)

[Back to top](#evidence-harness)

---

## What It Provides

- Human-owned task files for scope, acceptance criteria, architecture, coupling, test intent, verification, and evidence.
- Deterministic reports and a bounded `agent-workset.md` generated from those task files.
- `evidence-harness status`, which derives the current phase and the next valid action from repository state.
- Lineage checks that identify missing, stale, fresh, or unknown generated planning artifacts.
- Validation-currentness and manifest-integrity signals without claiming correctness, security, or approval.
- Optional repository Agent Skills for Codex, Claude Code, and Gemini CLI.
- Optional separate-verification handoffs bound to selected code and task inputs, with reviewer observations kept separate from implementation claims.
- A read-only local HTML report with manual refresh, human attention items, verification details, and scoped code references.

Harness task and control state lives in the repository under `.harness/`, so the task record can be reviewed alongside the change instead of existing only in chat history. Optional agent adapters live at agent-specific paths in the same repository.

[Back to top](#evidence-harness)

---

## Optional Agent Skills

After `evidence-harness init`, choose the adapter for your coding agent.

| Coding agent | Install command |
| --- | --- |
| Codex | `evidence-harness adapter install codex` |
| Claude Code | `evidence-harness adapter install claude-code` |
| Gemini CLI | `evidence-harness adapter install gemini-cli` |
| All three | `evidence-harness adapter install all` |

These commands install a thin Harness skill at the supported repository path for each agent. They do not modify root `AGENTS.md`, `CLAUDE.md`, or `GEMINI.md`. Existing unmanaged files at the adapter paths are not adopted or overwritten.

[Back to top](#evidence-harness)

---

## Workflow Outcomes

`evidence-harness status` reports one of four outcomes.

| Outcome | What to do |
| --- | --- |
| `NEXT` | Run the displayed Harness command. |
| `REVIEW_REQUIRED` | Check the next action. The implementation phase can list work an agent may do within existing authorization. The developer owns human decisions. |
| `BLOCKED` | Correct the reported integrity, safety, or workflow problem before continuing. |
| `COMPLETE` | The Harness workflow record is complete. Follow the repository's normal review and delivery process. |

Use `evidence-harness status --json` for deterministic machine-readable navigation. If more than one task exists, select one explicitly with `--task <task-slug>`.

[Back to top](#evidence-harness)

---

## Source Of Truth And Integrity

Human-owned task files are the authoritative inputs. Generated reports, projections, and worksets are managed outputs; do not edit them directly. If task intent changes, edit the source task files and follow `status` to regenerate anything stale.

`evidence-harness verify` checks Harness structure and protected-file hashes. `evidence-harness validate --task <task-slug>` evaluates workflow consistency and recorded review-readiness signals. Neither command runs project tests or proves that an implementation is correct, secure, compliant, approved, or ready to release.

[Back to top](#evidence-harness)

---

## Current Limits

Evidence Harness does not:

- call AI models or launch or orchestrate coding agents
- autonomously monitor the repository or implement application code
- generate or run project tests
- deeply inspect application code
- scan for vulnerabilities or validate compliance
- prove correctness, approve work, or determine release readiness
- enforce optional packs

It gives humans and coding agents a smaller, current, inspectable workflow record; it does not replace engineering judgment or normal delivery controls.

[Back to top](#evidence-harness)

---

## Learn More

| Guide | What you'll find |
| --- | --- |
| [Quickstart](docs/quickstart.md) | Install and hand your first task to an agent |
| [CLI Reference](docs/cli-reference.md) | Commands, options, review records, and report controls |
| [Harness Workflow](docs/harness-flow.md) | Task stages from initialization through review |
| [Core Concepts](docs/concepts.md) | Task records, evidence, currentness, and developer authority |
| [Security and Integrity](docs/security-and-integrity.md) | Managed files, integrity checks, and safeguards |
| [Compatibility](docs/compatibility.md) | Supported platforms and coding agents, installation, and upgrades |
| [Contributing](CONTRIBUTING.md) | Development setup and tests |

[Back to top](#evidence-harness)
