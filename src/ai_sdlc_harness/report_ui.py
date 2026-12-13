"""Bundled, dependency-free report assets. Repository content is text, not HTML."""

HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Evidence Harness workspace report</title><link rel="stylesheet" href="style.css"><script defer src="app.js"></script></head>
<body><a class="skip" href="#main">Skip to report</a>
<header class="site-header">
  <div class="shell header-row">
    <div class="identity"><strong>Evidence Harness</strong><span id="project" title="Local workspace folder"></span></div>
    <div class="controls">
      <button id="theme" type="button" aria-label="Dark mode" aria-pressed="false" title="Switch to dark mode">
        <svg class="moon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true">
          <path d="M20.9 13.3A9 9 0 0 1 10.7 3.1a9 9 0 1 0 10.2 10.2Z"/>
        </svg>
        <svg class="sun" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="4"/>
          <path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4"/>
        </svg>
      </button>
      <button id="refresh" type="button">Refresh</button>
    </div>
  </div>
</header>
<main class="shell" id="main">
  <div id="notice" role="status" aria-live="polite"></div>
  <section class="hero">
    <h1>Workspace progress</h1>
    <time id="updated" class="small" hidden></time>
  </section>
  <section id="progress" aria-label="Progress summary" aria-busy="true"></section>
  <details class="file report-guide">
    <summary>How to read this report</summary>
    <p>The summary above covers the tasks recorded in this workspace. Each task is a piece of work with a local record in <code>.harness/tasks/&lt;task&gt;/task.md</code>. Workflow completion and review outcomes are tracked independently.</p>
    <p>Select a task to see its progress, changes, and decisions. Use Findings for review follow-up, Evidence for the recorded checks and review scope, and Files for source excerpts.</p>
  </details>
  <section id="work" aria-label="Task drill-down" hidden>
    <aside class="task-sidebar card" aria-labelledby="tasks-title">
      <h2 id="tasks-title">Workspace tasks</h2>
      <p class="small">Work items from this workspace’s <code>.harness/tasks/</code>.</p>
      <input id="task-search" class="filter" type="search" aria-label="Search workspace tasks" placeholder="Search tasks">
      <div id="task-filter" hidden>
        <p id="task-filter-status" class="small" role="status"></p>
        <button id="clear-task-filter" type="button" aria-controls="tasks">Clear filter</button>
      </div>
      <nav aria-label="Workspace tasks"><ul id="tasks"></ul></nav>
      <p id="no-tasks-match" class="small" role="status" hidden></p>
    </aside>
    <div id="task-detail">
      <header id="task-heading" class="task-heading"></header>
      <div class="task-tabs" role="tablist" aria-label="Selected task details">
        <button id="tab-overview" type="button" role="tab" aria-controls="overview" aria-selected="true">Overview</button>
        <button id="tab-attention" type="button" role="tab" aria-controls="attention" aria-selected="false" tabindex="-1">Findings <span id="attention-count"></span></button>
        <button id="tab-evidence" type="button" role="tab" aria-controls="evidence" aria-selected="false" tabindex="-1">Evidence</button>
        <button id="tab-artifacts" type="button" role="tab" aria-controls="artifacts" aria-selected="false" tabindex="-1">Files</button>
      </div>
      <p id="detail-status" role="status" hidden></p>
      <div id="detail-sections" hidden>
        <section id="overview" role="tabpanel" aria-labelledby="tab-overview" tabindex="0"></section>
        <section id="attention" role="tabpanel" aria-labelledby="tab-attention" tabindex="0" hidden></section>
        <section id="evidence" role="tabpanel" aria-labelledby="tab-evidence" tabindex="0" hidden></section>
        <section id="artifacts" role="tabpanel" aria-labelledby="tab-artifacts" tabindex="0" hidden></section>
      </div>
    </div>
  </section>
  <footer><span>Local · Read-only</span><span>Aelion Path · Apache 2.0</span></footer>
  <noscript>Enable JavaScript to view the report or run <code>evidence-harness status --json</code>.</noscript>
</main></body></html>"""

STYLE = """
:root {
  color-scheme: light;
  --page: #f6f6f6; --surface: #fff; --soft: #f1f1f1; --ink: #171717;
  --muted: #595959; --line: #d9d9d9; --control: #b4b4b4;
  --shadow: 0 1px 2px #00000008, 0 4px 14px #00000005;
  --good-bg: #e3f2e7; --good: #245836;
  --warn-bg: #f9ecd7; --warn: #764800;
  --bad-bg: #fae3e3; --bad: #8a2525;
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --page: #151515; --surface: #202020; --soft: #2a2a2a; --ink: #f4f4f4;
  --muted: #bdbdbd; --line: #3b3b3b; --control: #707070;
  --shadow: 0 1px 2px #0005, 0 4px 14px #0002;
  --good-bg: #253e2e; --good: #b3e5c0;
  --warn-bg: #48361c; --warn: #ffd791;
  --bad-bg: #4b2828; --bad: #ffc4c4;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink); font: 15px/1.55 "Helvetica Neue", Arial, sans-serif; }
button, select, input { font: inherit; }
button, select, input {
  max-width: 100%; min-height: 34px; border: 1px solid var(--control);
  border-radius: 5px; background: var(--surface); color: var(--ink); padding: 5px 10px;
}
button, summary { cursor: pointer; }
button { font-weight: 600; }
button:disabled { cursor: progress; opacity: .65; }
button:hover, summary:hover { background: var(--soft); }
:focus-visible { outline: 2px solid var(--ink); outline-offset: 3px; }
a { color: inherit; }
.shell { width: min(100% - 64px, 1240px); margin-inline: auto; }
.site-header { background: var(--surface); border-bottom: 1px solid var(--line); }
.header-row, .identity, .controls, .hero-top, .meta, .section-head, .row, footer { display: flex; align-items: center; }
.header-row { justify-content: space-between; gap: 16px 24px; min-height: 70px; padding-block: 12px; flex-wrap: wrap; }
.identity, .controls { flex-wrap: wrap; gap: 6px 12px; min-width: 0; }
.identity strong { font-size: 18px; }
.identity span { color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
.identity span:not(:empty) { border-left: 1px solid var(--line); padding-left: 12px; }
.controls { font-size: 13px; }
.controls label { color: var(--muted); }
#theme { width: 34px; padding: 0; display: inline-grid; place-items: center; }
#theme .sun, #theme[aria-pressed="true"] .moon { display: none; }
#theme[aria-pressed="true"] .sun { display: block; }
main { padding-bottom: 26px; }
.hero { padding: 30px 0 22px; }
.hero-top, .meta { gap: 7px 12px; flex-wrap: wrap; }
h1, h2, h3, h4, p { overflow-wrap: anywhere; }
h1 { font-size: clamp(25px, 3vw, 35px); line-height: 1.18; letter-spacing: -.025em; margin: 9px 0; }
h2 { font-size: 19px; line-height: 1.3; margin: 0 0 12px; }
h3 { font-size: 15px; margin: 0 0 6px; }
p { margin: 0 0 10px; }
p:last-child { margin-bottom: 0; }
.meta, .small, .tagline, footer { color: var(--muted); font-size: 13px; }
.pill { display: inline-block; padding: 2px 8px; border-radius: 20px; font-size: 12px; font-weight: 600; }
.neutral { background: var(--soft); color: var(--ink); }
.good { background: var(--good-bg); color: var(--good); }
.warn { background: var(--warn-bg); color: var(--warn); }
.bad { background: var(--bad-bg); color: var(--bad); }
.card, .empty { padding: clamp(14px, 2.2vw, 23px); min-width: 0; }
.card, .empty, .table-wrap, details.file {
  border: 1px solid var(--line); border-radius: 8px; background: var(--surface); box-shadow: var(--shadow);
}
.summary-grid { display: grid; gap: 14px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.summary-grid > :only-child { grid-column: 1 / -1; }
.workspace-summary .card { padding: 10px 14px; }
.workspace-summary h2 { margin: 0 0 4px; font-size: 15px; }
.progress-stats { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 0; }
.progress-stats div { display: flex; align-items: baseline; gap: 5px; }
.progress-stats dt { font-size: 12px; color: var(--muted); }
.progress-stats dd { margin: 0; font-size: 17px; line-height: 1.2; font-weight: 700; font-variant-numeric: tabular-nums; }
.progress-stats button, .progress-stats .zero-count {
  display: inline-flex; align-items: center; justify-content: center;
  min-height: 28px; min-width: 28px; padding: 2px 6px; font: inherit;
}
.progress-stats .zero-count { border: 1px solid transparent; }
.progress-stats button[aria-pressed="true"] { background: var(--ink); color: var(--surface); }
.workspace-summary .review-note { margin-top: 8px; }
.workspace-summary progress { display: block; width: 100%; height: 6px; margin-top: 8px; accent-color: var(--ink); }
.report-guide { margin-top: 12px; }
#work { display: grid; grid-template-columns: minmax(200px, 1fr) minmax(0, 3fr); gap: 20px; align-items: start; margin-top: 24px; }
.task-sidebar { position: sticky; top: 12px; padding: 14px; }
.task-sidebar h2 { margin-bottom: 4px; }
.task-sidebar .filter { width: 100%; max-width: none; }
#task-filter { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 10px; margin-top: 8px; }
#task-filter-status { margin: 0; }
#clear-task-filter { font-size: 12px; }
#tasks { display: grid; gap: 4px; max-height: min(55vh, 32rem); overflow-y: auto; margin: 10px 0 0; padding: 3px; list-style: none; }
#tasks button { display: block; width: 100%; min-width: 0; text-align: left; overflow-wrap: anywhere; border-color: transparent; }
#tasks button[aria-current="true"] { border-color: var(--control); border-inline-start: 3px solid var(--ink); background: var(--soft); }
#tasks button .small { display: block; font-weight: 400; }
#tasks .task-attention { min-height: 28px; padding: 3px 8px 3px 14px; font-size: 12px; color: var(--muted); }
.task-heading { margin-bottom: 8px; }
.task-heading h2 { margin-bottom: 4px; }
.task-status { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.task-trace h3 { margin: 0 0 5px; }
.task-trace > section + section { border-top: 1px solid var(--line); margin-top: 12px; padding-top: 12px; }
.task-tabs { display: flex; flex-wrap: wrap; gap: 2px 14px; border-bottom: 1px solid var(--line); margin-bottom: 16px; }
.task-tabs button { border: 0; border-radius: 0; border-bottom: 2px solid transparent; padding: 6px 2px; background: transparent; }
.task-tabs button:hover { background: var(--soft); }
.task-tabs button[aria-selected="true"] { border-bottom-color: var(--ink); }
#attention-count:not(:empty) { margin-left: 3px; border-radius: 12px; padding: 1px 6px; background: var(--soft); font-size: 12px; }
#overview > * + *, #attention > * + *, #evidence > * + *, #artifacts > * + * { margin-top: 16px; }
.summary-line { margin-bottom: 12px; }
.step-list { list-style: none; display: flex; flex-wrap: wrap; align-items: center; padding: 0; margin: 0; gap: 8px; font-size: 13px; }
.step-list li { display: flex; align-items: center; gap: 8px; color: var(--muted); }
.step-list li + li::before { content: "›"; color: var(--muted); }
.step-list [aria-current="step"] { color: var(--ink); font-weight: 700; background: var(--soft); padding: 3px 7px; border-radius: 4px; }
.row { justify-content: space-between; gap: 12px; padding: 9px 0; }
.row + .row, .brief-entry + .brief-entry { border-top: 1px solid var(--line); }
.row > :first-child { overflow-wrap: anywhere; }
details { margin: 8px 0 0; }
summary { padding: 8px 0; border-radius: 4px; font-weight: 600; font-size: 13px; overflow-wrap: anywhere; }
details.file { padding: 3px 14px; }
summary .pill { margin-left: 8px; }
details pre { margin-top: 4px; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; text-align: left; }
th, td { padding: 10px 15px; vertical-align: top; overflow-wrap: anywhere; }
thead { background: var(--soft); font-size: 12px; }
tbody tr + tr { border-top: 1px solid var(--line); }
td:first-child { width: 8rem; }
td:last-child { width: 34%; }
.finding-text { white-space: pre-wrap; }
.text-action { padding: 0; border: 0; border-radius: 2px; background: transparent; font-weight: 400; text-decoration: underline; text-align: left; overflow-wrap: anywhere; }
.text-action code { color: inherit; }
.action-list { margin: 0; padding-left: 20px; }
.action-list li + li { margin-top: 8px; }
.brief-entry + .brief-entry { margin-top: 11px; padding-top: 11px; }
.brief-entry h4 { margin: 0 0 3px; font-size: 13px; }
.brief-excerpt { white-space: pre-wrap; }
.record-list { margin-top: 12px; }
.finding-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; }
.record-nav { display: grid; gap: 6px; }
.record-nav button { justify-self: start; }
.reference-path { display: block; margin-bottom: 8px; }
.brief-entry button, .actions button { font-size: 12px; }
.review-summary { margin: 10px 0; }
.section-head { justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.section-head h2 { margin: 0; }
.filter { width: min(100%, 300px); }
.alert { padding: 12px 15px; border-radius: 6px; margin-top: 14px; background: var(--bad-bg); color: var(--bad); }
pre {
  background: var(--soft); color: var(--ink); padding: 10px 12px;
  border: 1px solid var(--line); border-radius: 6px; overflow: auto; max-height: 400px;
  font: 12px/1.65 ui-monospace, Consolas, monospace; tab-size: 4; white-space: pre-wrap; overflow-wrap: anywhere;
}
pre.code { white-space: pre; overflow-wrap: normal; }
.code-line { display: block; min-height: 1.65em; }
pre.code.markdown-code { white-space: pre-wrap; overflow-wrap: anywhere; }
.markdown-code .code-line { display: grid; grid-template-columns: minmax(4ch, max-content) minmax(0, 1fr); gap: 2ch; }
.markdown-code .line-number { text-align: right; }
.focus-line { background: var(--warn-bg); color: var(--warn); }
code { font: 12px/1.65 ui-monospace, Consolas, monospace; overflow-wrap: anywhere; }
.actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 8px; padding-bottom: 5px; }
.toast { font-size: 12px; color: var(--muted); }
.spotlight { border-color: var(--control); }
.list { padding-left: 20px; overflow-wrap: anywhere; }
.verification-detail { margin-top: 16px; }
footer { justify-content: space-between; flex-wrap: wrap; gap: 8px 20px; border-top: 1px solid var(--line); margin-top: 30px; padding-top: 12px; }
.skip { position: absolute; top: -100px; left: 12px; z-index: 2; padding: 8px; background: var(--surface); }
.skip:focus { top: 8px; }
[hidden] { display: none !important; }
@media (max-width: 720px) {
  .shell { width: calc(100% - 32px); }
  .header-row { min-height: auto; }
  .identity, .controls { width: 100%; }
  .hero { padding-top: 22px; }
  .summary-grid, #work { grid-template-columns: 1fr; }
  .task-sidebar { position: static; }
  #tasks { max-height: 12rem; }
  th, td { padding: 8px; }
  td:first-child { width: auto; }
}
@media (max-width: 520px) {
  table, tbody, tr, td { display: block; width: 100%; }
  thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  tbody tr { padding: 9px 11px; }
  td, td:last-child { padding: 3px 0; width: 100%; }
}
"""

SCRIPT = r"""
'use strict';
const $=id=>document.getElementById(id);
let workspace = null, current = null, selectedTask = null, detailRequest = 0;
let opened = new Set(), filterText = '', severityFilter = '', activeTab = 'overview';
let activeTaskFilter = null;
const tabs = [...document.querySelectorAll('[role="tab"]')];
const labels = {
  NEXT: 'Next step ready', REVIEW_REQUIRED: 'Human review needed', BLOCKED: 'Blocked',
  COMPLETE: 'Workflow record complete', not_requested: 'Not requested', missing: 'Missing',
  pending_generation: 'Pending generation', pending_handoff: 'Pending handoff',
  expected_after_implementation: 'Expected after implementation',
  saved_unchecked: 'Saved · freshness unchecked',
  pending: 'Awaiting reviewer', current: 'Current record', stale: 'Outdated record',
  invalid: 'Needs inspection', unknown: 'Unknown', fresh: 'Current', present: 'Available',
  unreadable: 'Unavailable', unresolved: 'Unresolved reference', no_findings: 'No findings reported',
  changes_requested: 'Changes requested', inconclusive: 'Inconclusive', info: 'Info',
  warning: 'Warning', blocker: 'Blocker', passed: 'Passed', failed: 'Failed', skipped: 'Skipped',
  uninitialized: 'Project setup', task_selection: 'Task selection', task_definition: 'Task definition',
  preflight: 'Preflight', specification: 'Specification', test_contract: 'Test contract',
  implementation_handoff: 'Implementation handoff', implementation: 'Implementation',
  evidence: 'Evidence', validation: 'Validation', review: 'Review', complete: 'Workflow complete', blocked: 'Blocked'
};
const nice=s=>labels[s]||String(s??'Not inspected').replaceAll('_',' ');
const tone=s=>['BLOCKED','invalid','failed','blocker'].includes(s)?'bad':['stale','pending','missing','REVIEW_REQUIRED','changes_requested','warning','unknown','inconclusive','unreadable'].includes(s)?'warn':['COMPLETE','current','fresh','passed'].includes(s)?'good':'neutral';
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function badge(s){return el('span',nice(s),'pill '+tone(s));}
function p(text,cls){return el('p',text,cls);}
function button(text,fn){const b=el('button',text);b.type='button';b.addEventListener('click',fn);return b;}
function empty(node,title,text){const box=el('div',undefined,'empty');box.append(el('h2',title),p(text,'tagline'));node.append(box);}
function selectTab(panel, focus = false) {
  activeTab = panel;
  for (const tab of tabs) {
    const id = tab.getAttribute('aria-controls');
    const active = id === panel;
    tab.setAttribute('aria-selected', String(active));
    tab.tabIndex = active ? 0 : -1;
    $(id).hidden = !active;
    if (active && focus) tab.focus();
  }
}
for (const [index, tab] of tabs.entries()) {
  tab.addEventListener('click', () => selectTab(tab.getAttribute('aria-controls')));
  tab.addEventListener('keydown', event => {
    const positions = {
      ArrowLeft: (index + tabs.length - 1) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1
    };
    const target = tabs[positions[event.key]];
    if (!target) return;
    event.preventDefault();
    selectTab(target.getAttribute('aria-controls'), true);
  });
}
function goToRecord(id) {
  selectTab(id);
  const section = $(id);
  section.focus({preventScroll: true});
  section.scrollIntoView({block: 'start'});
}
function section(node,title){node.append(el('h2',title));}
function latest(){return current?.reviews.records[0]||null;}
function isImplementationWork(workflow,action){
  return workflow.workflow_status_schema_version===2 && workflow.phase==='implementation' &&
    workflow.outcome==='REVIEW_REQUIRED' && action.kind==='human' &&
    action.authority==='work_within_existing_authorization';
}
function workflowLabel(workflow){
  const human=workflow.next_actions.filter(action=>action.kind==='human');
  return human.length && human.every(action=>isImplementationWork(workflow,action))
    ? 'Implementation work pending' : nice(workflow.outcome);
}
function humanItems(){
  const workflow=current.workflow;
  return workflow.next_actions.filter(action=>action.kind==='human'&&!isImplementationWork(workflow,action));
}
function artifactState(item) {
  return item.freshness?.state || item.pending_state || item.state;
}
function appendFreshnessDetail(node, item) {
  const freshness = item?.freshness;
  if (!freshness?.message) return;
  const detail = p(freshness.message, 'small');
  if (freshness.rerun_command) detail.append(' Rerun ', el('code', freshness.rerun_command), '.');
  node.append(detail);
}
function codeBlock(item) {
  if (item.state !== 'present') return p(item.text || nice(artifactState(item)), 'small');
  const markdown = /\.(?:md|markdown)$/i.test(item.path);
  const pre = el('pre', undefined, markdown ? 'code markdown-code' : 'code');
  for (const [index, line] of item.text.split('\n').entries()) {
    const number = item.start_line + index;
    const css = number === item.line ? 'code-line focus-line' : 'code-line';
    if (markdown) {
      const row = el('span', undefined, css);
      row.append(el('span', String(number), 'line-number'), el('span', line));
      pre.append(row);
    } else {
      pre.append(el('span', String(number).padStart(4, ' ') + '  ' + line, css));
    }
  }
  return pre;
}
function copyButton(value, label='Copy reference', preview=null){
  const wrapper=el('div',undefined,'actions');
  wrapper.append(button(label,async()=>{
    let message='Copied';
    try{await navigator.clipboard.writeText(value);}catch{
      if(preview)preview.open=true;
      message='Copy unavailable. Select the text and copy it manually.';
    }
    let note=wrapper.querySelector('.toast');
    if(!note){note=el('span','','toast');note.setAttribute('role','status');wrapper.append(note);}
    note.textContent=message;
  }));
  return wrapper;
}
function openReference(path, line = null, context = null, record = null) {
  selectTab('artifacts');
  const area = $('reference-view');
  area.replaceChildren();
  const scoped = current.references.find(ref => ref.path === path && ref.line === line);
  const item = record || scoped || current.sources.find(ref => ref.path === path) || current.artifacts.find(ref => ref.path === path);
  const box = el('section', undefined, 'card spotlight');
  box.tabIndex = -1;
  const location = path + (line ? ':' + line : '');
  box.append(el('h2', scoped?.state === 'stale' && !record ? 'Earlier review reference' : context?.title || 'File reference'),
    el('code', location, 'reference-path'));
  if (item?.freshness) {
    box.append(badge(artifactState(item)));
    appendFreshnessDetail(box, item);
  }
  if (context?.instruction) box.append(p(context.instruction, 'small'));
  if (item) {
    box.append(codeBlock(item));
    if (item.truncated) box.append(p('For the full record, open this path in your editor.', 'small'));
  }
  else box.append(p('Open this repository-relative path in your editor to inspect the file.', 'small'));
  box.append(copyButton(item?.state === 'present' ? location : path));
  area.append(box);
  box.focus();
  box.scrollIntoView({block:'start'});
  const code = box.querySelector('pre.code');
  const highlight = code?.querySelector('.focus-line');
  if (highlight) code.scrollTop = highlight.offsetTop - code.offsetTop - 32;
}

const taskRecords = {
  'task.md': ['Task definition', 'Check the goal and the boundaries of the work.'],
  'acceptance.md': ['Acceptance criteria', 'Check what must be true for this task to be accepted.'],
  'preflight.md': ['Preflight', 'Check readiness, missing inputs, and decisions needed before work starts.'],
  'spec.md': ['Task spec', 'Check the proposed behavior, protected behavior, affected areas, and open questions for this task.'],
  'requirements.yaml': ['Requirements projection', 'Check the structured requirements generated from this task’s inputs.'],
  'test-contract.md': ['Test contract', 'Check the behaviors and edge cases the task calls for verifying.'],
  'test-contract-review.md': ['Test contract review', 'Check whether the planned verification covers the task requirements.'],
  'generated/agent-workset.md': ['Implementation handoff', 'Check the instructions and boundaries given to the coding assistant.'],
  'generated/context-manifest.yaml': ['Context manifest', 'Check which task inputs were captured for the implementation handoff.'],
  'evidence-report.md': ['Evidence report', 'Check which implementation and verification inputs were recorded.'],
  'validation-report.md': ['Validation report', 'Check recorded issues and whether the task is ready for review.']
};
function taskArtifact(filename) {
  return current.artifacts.find(record => record.path.endsWith('/' + filename));
}
function openTaskRecord(filename) {
  const item = taskArtifact(filename);
  if (!item) return;
  const [title, instruction] = taskRecords[filename];
  openReference(item.path, null, {title, instruction}, item);
}

function table(heading, columns) {
  const wrap = el('div', undefined, 'table-wrap');
  const grid = el('table');
  grid.setAttribute('aria-label', heading);
  const head = el('thead');
  const row = el('tr');
  for (const column of columns) {
    const cell = el('th', column);
    cell.scope = 'col';
    row.append(cell);
  }
  head.append(row);
  const body = el('tbody');
  grid.append(head, body);
  wrap.append(grid);
  return { wrap, body };
}
function findingRow(item, state, followUp) {
  const row = el('tr');
  const status = el('td');
  const content = el('td');
  const evidence = el('td');
  const outdated = state && state !== 'current';
  status.append(badge(item.severity || item.level || 'warning'));
  if (outdated) status.append(p(nice(state), 'small'));
  content.append(p(item.message, 'finding-text'));
  if (item.path) {
    const label = item.path + (item.line ? ':' + item.line : '');
    const link = button('', () => openReference(item.path, item.line || null, {
      title: 'Finding location',
      instruction: 'Use this excerpt to confirm the finding, then make any fix in your editor or coding assistant.'
    }));
    link.className = 'text-action';
    link.append(el('code', label));
    evidence.append(link);
  }
  if (followUp) {
    const preview = el('details');
    preview.append(el('summary', 'Preview fix prompt'), el('pre', followUp));
    content.append(copyButton(followUp, 'Copy fix prompt', preview));
    content.append(preview);
  }
  row.append(status, content, evidence);
  return row;
}
function nextSteps(actions) {
  const list = el('ul', undefined, 'action-list');
  for (const action of actions) {
    const item = el('li');
    item.append(p(action.text));
    // Command actions often show the whole command in their description.
    if (action.command && !action.text.includes(action.command)) item.append(el('pre', action.command));
    list.append(item);
  }
  return list;
}
function appendReviewDecisionNote(panel) {
  const {phase, outcome, selected_task: taskSlug, closeout} = current.workflow;
  if (phase === 'task_definition' || outcome !== 'REVIEW_REQUIRED' || !taskSlug || closeout) return;
  const note = p('To document what you reviewed and decided, add a dated entry under ', 'small');
  note.append(el('code', '## Review Decisions'), ' in ',
    el('code', `.harness/tasks/${taskSlug}/task.md`), ' in your editor, then refresh the report.');
  panel.append(note);
}
function appendCloseoutGuidance(panel) {
  const {selected_task: taskSlug, closeout, outcome} = current.workflow;
  if (!closeout || outcome === 'BLOCKED' || outcome === 'COMPLETE') return;
  const prompt = `For task ${taskSlug}, [planned check name] passed. I accept the change. Close the task.`;
  const preview = el('details');
  preview.append(el('summary', 'Preview closeout prompt'), el('pre', prompt));
  const records = el('div', undefined, 'record-nav');
  for (const [key, label] of [['test_plan', 'Planned checks'], ['verification', 'Verification results'],
    ['review_decision', 'Review decisions'], ['evidence_report', 'Saved evidence report']]) {
    const artifact = current.artifacts.find(item => item.path === closeout[key]);
    if (artifact?.state === 'present') {
      records.append(button(label, () => openReference(artifact.path, null, {title: label}, artifact)));
    }
  }
  panel.append(el('h3', 'Close the task with Codex'),
    p('Run the developer-owned checks. Tell Codex the results using the planned check names, and state your decision when you are ready. Replace the bracketed text with the check you performed.', 'small'),
    copyButton(prompt, 'Copy closeout prompt', preview), preview, records);
}
function appendTaskDefinitionGuidance(panel) {
  const {records, draft_prompt: prompt, preflight_command: command} = current.task_definition;
  const list = el('ul', undefined, 'action-list');
  for (const record of records) {
    const entry = el('li');
    const artifact = current.artifacts.find(item => item.path === record.path);
    if (artifact && artifact.state !== 'missing') {
      const filename = record.path.split('/').pop();
      const link = button(filename + ' · ' + record.section, () => openReference(record.path, null, {
        title: record.section, instruction: record.guidance
      }, artifact));
      link.className = 'text-action';
      entry.append(link);
    } else {
      entry.append(el('code', record.path), ' · ' + record.section + ' ', badge('missing'));
    }
    entry.append(p(record.guidance, 'small'));
    list.append(entry);
  }
  const preview = el('details');
  preview.append(el('summary', 'Preview Codex prompt'), el('pre', prompt));
  const review = p('Review the draft before running ', 'small');
  review.append(el('code', command), '.');
  panel.append(list, copyButton(prompt, 'Copy Codex prompt', preview), preview, review);
}
const workflowSteps = [
  ['Define', ['task_definition'], ['task.md', 'acceptance.md']],
  ['Plan', ['preflight', 'specification', 'test_contract'], ['preflight.md', 'spec.md', 'requirements.yaml', 'test-contract.md', 'test-contract-review.md']],
  ['Implement', ['implementation_handoff', 'implementation'], ['generated/agent-workset.md', 'generated/context-manifest.yaml']],
  ['Verify', ['evidence', 'validation'], ['evidence-report.md', 'validation-report.md']],
  ['Review', ['review', 'complete']]
];
function workflowPath(workflow) {
  if (!workflow.selected_task) return null;
  const currentStep = workflowSteps.findIndex(([, phases]) => phases.includes(workflow.phase));
  const panel = el('section', undefined, 'card');
  const steps = el('ol', undefined, 'step-list');
  const records = el('div', undefined, 'record-nav record-list');
  for (const [index, [label, , files]] of workflowSteps.entries()) {
    const item = el('li');
    const step = button(label, () => {
      if (!files) {
        goToRecord('evidence');
        return;
      }
      records.replaceChildren(el('h3', label + ' records'));
      for (const file of files) {
        const item = taskArtifact(file);
        const entry = button(taskRecords[file][0], () => openTaskRecord(file));
        if (item && (item.freshness || item.state !== 'present')) entry.append(' ', badge(artifactState(item)));
        records.append(entry);
      }
    });
    if (index === currentStep) step.setAttribute('aria-current', 'step');
    item.append(step);
    steps.append(item);
  }
  panel.append(el('h2', 'Workflow stage'),
    p('Open a stage to inspect its current records. Separate review history is available in Evidence.', 'small'),
    steps, records);
  return panel;
}
function overview(task) {
  const node = $('overview');
  node.replaceChildren();
  const workflow = current.workflow;
  const review = latest();
  const summary = el('div', undefined, 'summary-grid');
  const next = el('section', undefined, 'card');
  next.append(el('h2', 'Next step'));
  if (current.task_definition) appendTaskDefinitionGuidance(next);
  else if (workflow.next_actions.length) next.append(nextSteps(workflow.next_actions));
  else next.append(p('No next step recorded.'));
  if (workflow.phase === 'implementation_handoff' && workflow.outcome === 'NEXT' &&
      taskArtifact('generated/agent-workset.md')?.pending_state === 'pending_handoff') {
    next.append(p('Generate creates the workset and context manifest for implementation.', 'small'));
  }
  appendReviewDecisionNote(next);
  appendCloseoutGuidance(next);
  summary.append(next);

  if (review || current.reviews.error) {
    const record = el('section', undefined, 'card');
    record.append(el('h2', 'Separate review'));
    if (review) {
      const line = p('', 'summary-line');
      line.append(badge(review.state));
      if (review.state === 'current' && review.result && review.result.verdict !== 'pending') {
        line.append(' ', badge(review.result.verdict));
      }
      record.append(line);
      if (review.result?.summary) record.append(p(review.result.summary, 'finding-text review-summary'));
      if (review.state !== 'current' && review.error) record.append(p(review.error, 'small'));
      const count = review.result?.findings.length || 0;
      record.append(button(count ? 'Open findings (' + count + ')' : 'Open evidence',
        () => goToRecord(count ? 'attention' : 'evidence')));
    } else {
      record.append(p(current.reviews.error, 'small'));
    }
    if (review?.result?.findings.length) summary.prepend(record);
    else summary.append(record);
  }
  node.append(summary);
  const trace = el('section', undefined, 'card task-trace');
  trace.append(el('h2', 'Changes, scope and decisions'));
  if (!task.trace.some(entry => entry.label === 'What changed and why')) {
    trace.append(p('No implementation summary recorded.', 'small'));
  }
  for (const entry of task.trace) trace.append(renderTrace(entry));
  if (!task.trace.some(entry => ['Decisions', 'Review decisions', 'Scope changes', 'Risk acceptances'].includes(entry.label))) {
    trace.append(p('Record scope changes or decisions under those headings in task.md or evidence.md to show them here.', 'small'));
  }
  node.append(trace);
  const path = workflowPath(workflow);
  if (path) node.append(path);
  if (workflow.selected_task) {
    const integrity = el('details', undefined, 'file');
    integrity.append(el('summary', 'Planning and validation records'),
      p('Current means the output and its tracked inputs match their recorded fingerprints. Follow Next step to create pending records or refresh outdated ones. Missing records need attention.', 'small'));
    const items = [
      ['Preflight', workflow.lineage.preflight, 'preflight.md'],
      ['Task spec', workflow.lineage.spec, 'spec.md'],
      ['Requirements projection', workflow.lineage.requirements_projection, 'requirements.yaml'],
      ['Test contract review', workflow.lineage.test_contract_review, 'test-contract-review.md'],
      ['Implementation handoff', workflow.generated_handoff['agent-workset.md'], 'generated/agent-workset.md'],
      ['Context manifest', workflow.generated_handoff['context-manifest.yaml'], 'generated/context-manifest.yaml'],
      ['Evidence report', workflow.evidence_report_status, 'evidence-report.md'],
      ['Validation report', workflow.validation_currentness, 'validation-report.md'],
      ['Managed-file integrity', workflow.integrity_clean === null ? 'unknown' : workflow.integrity_clean ? 'fresh' : 'invalid']
    ];
    for (const [label, value, file] of items) {
      const row = el('div', undefined, 'row');
      const item = file ? taskArtifact(file) : null;
      const state = item && (item.freshness || item.state !== 'present') ? artifactState(item) : value;
      row.append(file ? button(label, () => openTaskRecord(file)) : el('span', label), badge(state));
      integrity.append(row);
      appendFreshnessDetail(integrity, item);
    }
    node.append(integrity);
  }
}
function attention() {
  const node = $('attention');
  node.replaceChildren();
  const actions = humanItems();
  if (current.task_definition) {
    const panel = el('section', undefined, 'card');
    panel.append(el('h2', 'Task definition'));
    appendTaskDefinitionGuidance(panel);
    node.append(panel);
  } else if (actions.length) {
    const panel = el('section', undefined, 'card');
    panel.append(el('h2', 'Decision or action needed'), nextSteps(actions));
    appendReviewDecisionNote(panel);
    appendCloseoutGuidance(panel);
    node.append(panel);
  }
  const review = latest();
  const findings = review?.result?.findings || [];
  const workflowFindings = current.workflow.findings;
  if (findings.length) {
    section(node, 'Reviewer findings');
    if (review.state !== 'current') node.append(p('These observations belong to an earlier candidate. Confirm the current location before editing.', 'small'));
    if (current.review_plan_prompt) {
      const preview = el('details');
      preview.append(el('summary', 'Preview plan prompt'), el('pre', current.review_plan_prompt));
      node.append(p('Use a fix prompt for one finding or paste the plan prompt into a coding assistant in this workspace to triage all findings from the review record.', 'small'),
        copyButton(current.review_plan_prompt, 'Copy plan prompt for all findings', preview), preview);
    }
    const controls = el('div', undefined, 'finding-controls');
    const select = el('select');
    select.id = 'severity-filter';
    for (const severity of ['', 'blocker', 'warning', 'info']) {
      const option = el('option', severity ? nice(severity) : 'All severities');
      option.value = severity;
      option.selected = severity === severityFilter;
      select.append(option);
    }
    const label = el('label', 'Show severity');
    label.htmlFor = select.id;
    controls.append(label, select);
    const severityHelp = el('details', undefined, 'file');
    const resultPath = review.path + '/result.json';
    severityHelp.append(el('summary', 'How severity is assigned'),
      p('Use Blocker for a finding that should stop acceptance, Warning for a concern to address or explicitly accept, and Info for a follow-up observation. Reviewers set these labels in result.json. Change a finding’s severity there and refresh. Harness workflow findings use separate built-in checks.', 'small'),
      el('code', resultPath), copyButton(resultPath, 'Copy review result path'));
    node.append(controls, severityHelp);
    const { wrap, body } = table('Reviewer findings', ['Severity', 'Finding', 'Code reference']);
    const none = p('No reviewer findings match this severity.', 'small');
    function showFindings() {
      body.replaceChildren();
      for (const [index, finding] of findings.entries()) {
        if (!severityFilter || finding.severity === severityFilter) {
          body.append(findingRow(finding, review.state, current.follow_up_briefs?.[index]));
        }
      }
      wrap.hidden = !body.childElementCount;
      none.hidden = !wrap.hidden;
    }
    select.addEventListener('change', () => {
      severityFilter = select.value;
      showFindings();
    });
    showFindings();
    node.append(wrap, none);
  } else if (review?.result && ['inconclusive', 'changes_requested'].includes(review.result.verdict)) {
    const panel = el('section', undefined, 'card');
    panel.append(el('h2', 'Reviewer summary'), badge(review.state),
      p(review.result.summary), button('Open evidence', () => goToRecord('evidence')));
    node.append(panel);
  }
  if (workflowFindings.length) {
    section(node, 'Workflow findings');
    const { wrap, body } = table('Workflow findings', ['Severity', 'Finding', 'File']);
    for (const finding of workflowFindings) body.append(findingRow(finding));
    node.append(wrap);
  }
  const count = findings.length + workflowFindings.length;
  $('attention-count').textContent = count ? String(count) : '';
  if (!count && !node.childElementCount) {
    empty(node, 'No findings to show', review ? 'Open Evidence for the review state and recorded checks.' : 'No separate review findings have been recorded for this task.');
  }
}


function artifactDetails(item, group = 'artifact') {
  const details = el('details', undefined, 'file');
  const key = group + ':' + item.path;
  details.dataset.search = item.path.toLowerCase();
  details.open = opened.has(key);
  details.addEventListener('toggle', () => {
    if (details.open) opened.add(key);
    else opened.delete(key);
  });
  const summary = el('summary', item.path);
  summary.append(badge(artifactState(item)));
  details.append(summary);
  if (item.role) details.append(p(item.role, 'small'));
  appendFreshnessDetail(details, item);
  details.append(codeBlock(item));
  if (item.truncated) details.append(p('Excerpt shortened. Open the complete file locally.', 'small'));
  details.append(copyButton(item.path));
  return details;
}
const evidenceFields = [
  ['requirements', 'Acceptance criteria', 'Record observable outcomes and behavior to preserve.'],
  ['what_changed', 'Reported changes', 'Record what changed and why.'],
  ['artifacts_updated', 'Files named in the change record', 'List the files and other artifacts changed for this task.'],
  ['tests_run', 'Commands and checks', 'Record the commands and checks you actually ran.'],
  ['results', 'Reported results', 'Record observed results, including passed, failed, or skipped checks.'],
  ['manual_review', 'Manual observations', 'Record what you checked by hand and what you observed.'],
  ['not_run', 'Checks omitted', 'Record planned checks you skipped and why.']
];
const evidenceSourceAvailability = {
  'missing artifact': 'Source file missing.',
  'unreadable artifact': 'Source file unavailable for preview.'
};
function evidenceBrief(node) {
  if (!current.evidence_brief) return;
  const details = el('details', undefined, 'file');
  details.append(el('summary', 'Acceptance and implementation records'),
    p('Compare the acceptance criteria with the recorded changes and checks.', 'small'));
  const sources = new Map();
  for (const [key, label, guidance] of evidenceFields) {
    const record = current.evidence_brief[key];
    if (!sources.has(record.path)) sources.set(record.path, []);
    sources.get(record.path).push([label, guidance, record]);
  }
  for (const [path, entries] of sources) {
    const source = el('details', undefined, 'file');
    const filename = path.split('/').pop();
    source.append(el('summary', filename));
    for (const [label, guidance, record] of entries) {
      const entry = el('div', undefined, 'brief-entry');
      entry.append(el('h4', label));
      if (record.text) {
        entry.append(p(record.text, 'brief-excerpt'));
        if (record.truncated) entry.append(p('Excerpt shortened.', 'small'));
      } else {
        entry.append(p(evidenceSourceAvailability[record.state] || guidance, 'small'));
      }
      if (record.reference) {
        const action = record.text ? 'Locate ' : 'Where to add ';
        const instruction = record.text ? 'The highlighted heading marks the source of the evidence excerpt.'
          : 'The highlighted heading marks where to add this entry. ' + guidance;
        entry.append(button(action + label.toLowerCase(), () => openReference(path, record.reference.line, {
          title: label,
          instruction
        }, record.reference)));
      }
      source.append(entry);
    }
    details.append(source);
  }
  node.append(details);
}


function reviewScope(box, review) {
  if (!review.candidate) return;
  box.append(p('Candidate fingerprint', 'small'), el('code', review.candidate));
  const captured = new Date(review.created_at);
  if (Number.isFinite(captured.getTime())) {
    const timestamp = el('time', captured.toLocaleString());
    timestamp.dateTime = review.created_at;
    const date = p('Handoff captured ', 'small');
    date.append(timestamp);
    box.append(date);
  }
  const selected = el('details');
  const files = el('ul', undefined, 'list');
  for (const path of review.selected_files) files.append(el('li', path));
  selected.append(el('summary', 'Selected files (' + review.selected_files.length + ')'), files);
  box.append(p('The person or tool preparing the review selects files with evidence-harness review prepare --file. Harness records those files and the seven task inputs in the candidate fingerprint. The fingerprint identifies the content covered.', 'small'), selected);
}
function reviewerRecord(node, review) {
  const result = review.result;
  if (!result || result.verdict === 'pending') return;
  const historical = review.state !== 'current';
  section(node, historical ? 'Checks on the earlier candidate' : 'Reviewer checks');
  node.append(p('The reviewer chooses checks using the acceptance criteria, test contract, and code in scope, then records observations in result.json. Harness displays those entries.', 'small'));
  const modes = { executed: 'Reported run', reviewed: 'Earlier evidence inspected', not_run: 'Omitted' };
  if (result.checks.length) {
    const { wrap, body } = table('Reviewer checks', ['Result', 'Check', 'Observation']);
    for (const entry of result.checks) {
      const row = el('tr');
      const status = el('td');
      const check = el('td');
      const observation = el('td', entry.observation);
      status.append(badge(entry.outcome));
      check.append(el('code', entry.command), p(modes[entry.mode], 'small'));
      row.append(status, check, observation);
      body.append(row);
    }
    node.append(wrap);
  } else {
    node.append(p('No checks recorded by the reviewer.', 'small'));
  }
  const details = el('details', undefined, 'file');
  details.append(el('summary', 'Review limitations'),
    p('Fresh review context: ' + result.reviewer.fresh_context + ' (self-reported).', 'small'));
  if (result.limitations.length) {
    const list = el('ul', undefined, 'list');
    for (const limitation of result.limitations) list.append(el('li', limitation));
    details.append(list);
  }
  node.append(details);
}


function evidence() {
  const node = $('evidence');
  node.replaceChildren();
  if (!current.workflow.selected_task) {
    empty(node, 'Choose a task', 'Select a task to see its evidence and review records.');
    return;
  }
  node.append(p('Evidence shows excerpts from task source files and any optional separate review. In Overview, open Verify and select Evidence report for the saved summary generated by Harness.', 'small'));
  const review = latest();
  if (review) {
    reviewerRecord(node, review);
    const box = el('section', undefined, 'card');
    box.append(el('h2', 'Review scope'), badge(review.state));
    reviewScope(box, review);
    if (review.error) box.append(p(review.error));
    const handoff = review.path + '/handoff.md';
    box.append(el('code', handoff), copyButton(handoff, 'Copy handoff path'));
    if (review.state === 'pending' || review.state === 'missing') {
      box.append(p('Record reviewer observations in the sibling result.json.', 'small'));
    }
    if (review.changed_files?.length) {
      const files = el('ul', undefined, 'list');
      for (const path of review.changed_files) files.append(el('li', path));
      box.append(el('h3', 'Changed since this handoff'), files);
    }
    node.append(box);
    if (current.reviews.records.length > 1) {
      const history = el('details', undefined, 'file');
      history.append(el('summary', 'Earlier review records (' + (current.reviews.records.length - 1) + ')'));
      for (const record of current.reviews.records.slice(1)) {
        const row = el('div', undefined, 'row history');
        const captured = record.created_at && new Date(record.created_at);
        const label = captured && Number.isFinite(captured.getTime()) ? captured.toLocaleString() : record.review_id;
        row.append(el('span', label), badge(record.state), copyButton(record.path + '/result.json', 'Copy earlier result path'));
        history.append(row);
      }
      node.append(history);
    }
    if (current.reviews.omitted) node.append(p(current.reviews.omitted + ' earlier records omitted from this bounded report.', 'small'));
  } else if (current.reviews.error) {
    empty(node, 'Separate review', current.reviews.error);
  }
  evidenceBrief(node);
}
function artifacts() {
  const node = $('artifacts');
  node.replaceChildren();
  const reference = el('div');
  reference.id = 'reference-view';
  node.append(reference);
  const heading = el('div', undefined, 'section-head');
  heading.append(el('h2', 'File lookup'));
  const input = el('input', undefined, 'filter');
  input.type = 'search';
  input.placeholder = 'Search file paths';
  input.setAttribute('aria-label', 'Search file paths');
  input.value = filterText;
  input.addEventListener('input', () => {
    filterText = input.value;
    applyFilter();
  });
  heading.append(input);
  node.append(heading, p('Use file lookup when you need more context for a finding or want to inspect a task record. For the complete file or diff, use your editor.', 'small'));
  if (current.sources.length) {
    const source = el('details', undefined, 'file');
    source.open = Boolean(filterText) || opened.has('file-group:review');
    source.dataset.group = 'review';
    source.append(el('summary', 'Files in the review scope (' + current.sources.length + ')'));
    for (const item of current.sources) source.append(artifactDetails(item, 'source'));
    source.addEventListener('toggle', () => {
      if (filterText) return;
      if (source.open) opened.add('file-group:review');
      else opened.delete('file-group:review');
    });
    node.append(source);
  }
  if (current.artifacts.length) {
    const records = el('details', undefined, 'file');
    records.open = Boolean(filterText) || opened.has('file-group:task');
    records.dataset.group = 'task';
    records.append(el('summary', 'Task records (' + current.artifacts.length + ')'));
    for (const item of current.artifacts) records.append(artifactDetails(item));
    records.addEventListener('toggle', () => {
      if (filterText) return;
      if (records.open) opened.add('file-group:task');
      else opened.delete('file-group:task');
    });
    node.append(records);
  }
  const emptyFilter = p('No file paths match your search.', 'small');
  emptyFilter.id = 'no-file-matches';
  node.append(emptyFilter);
  applyFilter();
}
function applyFilter() {
  const query = filterText.trim().toLowerCase();
  let matches = 0;
  for (const group of $('artifacts').querySelectorAll('details[data-group]')) {
    let groupMatches = 0;
    for (const item of group.querySelectorAll('details[data-search]')) {
      item.hidden = !item.dataset.search.includes(query);
      if (!item.hidden) groupMatches++;
    }
    group.hidden = Boolean(query) && groupMatches === 0;
    group.open = Boolean(query) || opened.has('file-group:' + group.dataset.group);
    matches += groupMatches;
  }
  $('no-file-matches').hidden = !query || matches > 0;
}

function reviewStatus(review) {
  return review.state === 'current' && review.verdict ? review.verdict : review.state;
}
function workflowComplete(task) {
  return task.workflow.outcome === 'COMPLETE';
}
function attentionReasons(task) {
  const {workflow, review} = task;
  const reasons = [];
  const blocked = workflow.outcome === 'BLOCKED';
  const decision = workflow.next_actions.find(action => action.authority === 'human_decision');
  if (blocked || (decision && !workflowComplete(task))) {
    reasons.push({
      text: 'Workflow · ' + (decision?.text || nice(workflow.outcome)),
      panel: blocked ? 'attention' : 'overview'
    });
  }
  const reviewIssue = review.state === 'current' && ['changes_requested', 'inconclusive'].includes(review.verdict);
  if (reviewIssue || ['invalid', 'stale', 'missing', 'pending'].includes(review.state)) {
    const state = review.state === 'missing' ? 'Review result missing' : nice(reviewStatus(review));
    reasons.push({text: 'Separate review · ' + state, panel: reviewIssue ? 'attention' : 'evidence'});
  }
  return reasons;
}
function needsAttention(task) {
  return attentionReasons(task).length > 0;
}
function setTaskFilter(filter) {
  activeTaskFilter = activeTaskFilter?.id === filter?.id ? null : filter;
  filterTasks();
}
function appendSummaryCount(stats, tasks, filter) {
  const count = tasks.filter(filter.matches).length;
  const row = el('div');
  const value = el('dd');
  if (count) {
    const control = button(String(count), () => setTaskFilter(filter));
    control.dataset.taskFilter = filter.id;
    control.setAttribute('aria-label', 'Filter by ' + filter.label + ' (' + count + ')');
    control.setAttribute('aria-controls', 'tasks');
    value.append(control);
  } else {
    value.append(el('span', '0', 'zero-count'));
  }
  row.append(el('dt', filter.label), value);
  stats.append(row);
}
function renderProgress(tasks) {
  const node = $('progress');
  node.replaceChildren();
  node.setAttribute('aria-busy', 'false');
  const hasReviews = tasks.some(task => task.review.state !== 'not_requested');
  if (!hasReviews && activeTaskFilter?.id.startsWith('review:')) activeTaskFilter = null;
  if (!tasks.length) {
    empty(node, 'No task records in this workspace', 'Tasks appear here when they are recorded under .harness/tasks.');
    if (workspace.next_actions.length) node.append(nextSteps(workspace.next_actions));
    return;
  }
  const stats = el('dl', undefined, 'progress-stats');
  for (const filter of [
    {id: 'workflow:all', label: 'Recorded tasks', matches: () => true},
    {id: 'workflow:complete', label: 'Complete', matches: workflowComplete},
    {id: 'workflow:remaining', label: 'Remaining', matches: task => !workflowComplete(task)},
    {id: 'workflow:attention', label: 'Need attention', matches: needsAttention}
  ]) {
    appendSummaryCount(stats, tasks, filter);
  }
  const progressBar = el('progress');
  progressBar.max = tasks.length;
  progressBar.value = tasks.filter(workflowComplete).length;
  progressBar.setAttribute('aria-label', 'Completed task workflows');
  const card = el('section', undefined, 'card');
  card.append(el('h2', 'Summary'), stats, progressBar);
  const grid = el('div', undefined, 'summary-grid workspace-summary');
  grid.append(card);
  if (hasReviews) {
    const summary = el('section', undefined, 'card');
    const reviewStats = el('dl', undefined, 'progress-stats');
    for (const state of new Set(tasks.map(task => reviewStatus(task.review)))) {
      appendSummaryCount(reviewStats, tasks, {
        id: 'review:' + state, label: nice(state), matches: task => reviewStatus(task.review) === state
      });
    }
    summary.append(el('h2', 'Optional separate review'), reviewStats,
      p('Not requested means no separate review handoff was recorded.', 'small review-note'));
    grid.append(summary);
  }
  node.append(grid);
}
function renderTrace(record) {
  const entry = el('section');
  const source = record.path.split('/').pop() + (record.line ? ':' + record.line : '');
  entry.append(el('h3', record.label), p(record.text, 'brief-excerpt'),
    p(source + (record.truncated ? ' · Excerpt shortened' : ''), 'small'));
  return entry;
}
function renderTaskMenuItem(task) {
  const {slug, title, workflow, review} = task;
  const item = el('li');
  item.dataset.task = slug;
  item.dataset.search = [title, slug, nice(workflow.phase), workflowLabel(workflow), nice(review.verdict)].join(' ').toLowerCase();
  const select = button(title, () => showTask(task));
  select.id = 'select-task-' + slug;
  select.setAttribute('aria-controls', 'task-detail');
  select.append(el('span', workflowLabel(workflow), 'small'));
  item.append(select);
  for (const reason of attentionReasons(task)) {
    const link = button(reason.text, () => showTask(task, reason.panel));
    link.className = 'text-action task-attention';
    link.setAttribute('aria-label', reason.text + ' (' + title + ')');
    link.setAttribute('aria-controls', reason.panel);
    item.append(link);
  }
  return item;
}
function filterTasks() {
  const query = $('task-search').value.trim().toLowerCase();
  const matches = activeTaskFilter
    ? new Set(workspace.tasks.filter(activeTaskFilter.matches).map(task => task.slug)) : null;
  let count = 0;
  for (const item of $('tasks').children) {
    item.hidden = !item.dataset.search.includes(query) || (matches !== null && !matches.has(item.dataset.task));
    if (!item.hidden) count++;
  }
  for (const control of $('progress').querySelectorAll('button[data-task-filter]')) {
    control.setAttribute('aria-pressed', String(control.dataset.taskFilter === activeTaskFilter?.id));
  }
  $('task-filter').hidden = !activeTaskFilter;
  $('task-filter-status').textContent = activeTaskFilter
    ? 'Filter · ' + activeTaskFilter.label + ' · ' + count + (count === 1 ? ' task' : ' tasks') : '';
  const noMatches = $('no-tasks-match');
  noMatches.hidden = count > 0 || (!query && !activeTaskFilter);
  noMatches.textContent = activeTaskFilter
    ? (query ? 'No tasks match this filter and search.' : 'No tasks match this filter.')
    : 'No tasks match your search.';
}
function renderWorkspace() {
  const timestamp = $('updated');
  timestamp.hidden = false;
  timestamp.dateTime = workspace.inspected_at;
  timestamp.textContent = 'Refreshed ' + new Date(workspace.inspected_at).toLocaleString();
  $('project').textContent = workspace.project;
  const tasks = workspace.tasks;
  renderProgress(tasks);
  const menu = $('tasks');
  const scrollTop = menu.scrollTop;
  menu.replaceChildren(...tasks.map(renderTaskMenuItem));
  $('work').hidden = !tasks.length;
  filterTasks();
  menu.scrollTop = scrollTop;
  return tasks.find(task => task.slug === selectedTask) || tasks[0];
}
async function showTask(task, panel = null) {
  const {slug, title, workflow, review} = task;
  const request = ++detailRequest;
  if (current?.workflow.selected_task !== slug) {
    opened = new Set();
    filterText = '';
    severityFilter = '';
  }
  $('select-task-' + selectedTask)?.removeAttribute('aria-current');
  selectedTask = slug;
  $('select-task-' + slug).setAttribute('aria-current', 'true');
  const heading = $('task-heading');
  const state = el('div', undefined, 'task-status');
  state.append(el('span', nice(workflow.phase), 'small'), el('span', workflowLabel(workflow), 'pill ' + tone(workflow.outcome)));
  heading.replaceChildren(el('h2', title));
  if (task.goal) heading.append(p(task.goal, 'small'));
  heading.append(state);
  $('attention-count').textContent = review.finding_count ? String(review.finding_count) : '';
  const status = $('detail-status');
  status.hidden = false;
  status.textContent = 'Loading task records…';
  $('detail-sections').hidden = true;
  try {
    const data = await fetchReport('data?task=' + encodeURIComponent(slug));
    if (request !== detailRequest) return;
    current = data;
    overview(task);
    attention();
    evidence();
    artifacts();
    status.hidden = true;
    $('detail-sections').hidden = false;
    if (panel) goToRecord(panel);
    else selectTab(activeTab);
  } catch {
    if (request !== detailRequest) return;
    status.textContent = 'Could not load these task records. ';
    status.append(button('Retry task', () => showTask(task, panel)));
  }
}
async function fetchReport(path) {
  const response = await fetch(path, {cache: 'no-store', credentials: 'omit'});
  if (!response.ok) throw new Error('Inspection failed');
  return response.json();
}
async function refresh() {
  const trigger = $('refresh');
  trigger.disabled = true;
  trigger.textContent = 'Refreshing…';
  try {
    workspace = await fetchReport('workspace');
    const task = renderWorkspace();
    $('notice').replaceChildren();
    if (task) await showTask(task);
    else {
      detailRequest++;
      selectedTask = null;
      current = null;
    }
  } catch {
    const message = workspace ? 'Refresh failed. The previous workspace snapshot is shown.' : 'Unable to load the workspace report.';
    $('notice').replaceChildren(el('div', message + ' Check the local report terminal and try again.', 'alert'));
  } finally {
    $('progress').setAttribute('aria-busy', 'false');
    trigger.disabled = false;
    trigger.textContent = 'Refresh';
  }
}

const theme = $('theme');
const themeKey = 'harness-report-theme';
let dark = false;
try {
  dark = localStorage.getItem(themeKey) === 'dark';
} catch {
  // Browser storage may be disabled for local sessions.
}
function applyTheme() {
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  theme.setAttribute('aria-pressed', String(dark));
  theme.title = dark ? 'Switch to light mode' : 'Switch to dark mode';
}
theme.addEventListener('click', () => {
  dark = !dark;
  applyTheme();
  try { localStorage.setItem(themeKey, dark ? 'dark' : 'light'); } catch { /* Choice still applies to this page. */ }
});
applyTheme();

$('refresh').addEventListener('click', refresh);
$('task-search').addEventListener('input', filterTasks);
$('clear-task-filter').addEventListener('click', () => {
  setTaskFilter(null);
  $('task-search').focus();
});
refresh();
"""
