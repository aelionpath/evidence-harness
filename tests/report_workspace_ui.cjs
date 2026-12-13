const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const {html, script} = JSON.parse(fs.readFileSync(0, 'utf8'));
let focused;
let clipboardText;

class Element {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.dataset = {};
    this.attributes = new Map();
    this.events = new Map();
    this.value = '';
    this.hidden = false;
    this.text = '';
  }
  append(...items) { this.children.push(...items); }
  prepend(...items) { this.children.unshift(...items); }
  replaceChildren(...items) { this.text = ''; this.children = items; }
  get childElementCount() { return this.children.filter(item => item instanceof Element).length; }
  get textContent() {
    return this.text + this.children.map(item => typeof item === 'string' ? item : item.textContent).join('');
  }
  set textContent(text) { this.replaceChildren(); this.text = text; }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  getAttribute(name) { return this.attributes.get(name); }
  removeAttribute(name) { this.attributes.delete(name); }
  addEventListener(name, handler) { this.events.set(name, handler); }
  focus() { focused = this.id; }
  scrollIntoView() {}
  descendants() {
    return this.children.filter(item => item instanceof Element)
      .flatMap(item => [item, ...item.descendants()]);
  }
  querySelectorAll(selector) {
    const [, tag, data] = /^(\w+)\[data-([\w-]+)\]$/.exec(selector);
    const key = data.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
    return this.descendants().filter(item => item.tag === tag && key in item.dataset);
  }
  querySelector(selector) {
    const [tag, css] = selector.split('.');
    return this.descendants().find(item => (!tag || item.tag === tag) && item.className?.split(' ').includes(css));
  }
}

const nodes = new Map();
for (const [, tag, markup] of html.matchAll(/<([a-z][\w-]*)\b([^<>]*)>/g)) {
  const attrs = Object.fromEntries([...markup.matchAll(/([\w-]+)(?:="([^"]*)")?/g)]
    .map(([, name, value]) => [name, value ?? '']));
  if (!attrs.id) continue;
  const node = new Element(tag);
  node.id = attrs.id;
  node.hidden = 'hidden' in attrs;
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  nodes.set(node.id, node);
}
const document = {
  documentElement: new Element('html'),
  createElement: tag => new Element(tag),
  querySelectorAll: () => [...nodes.values()].filter(node => node.getAttribute('role') === 'tab'),
  getElementById: id => nodes.get(id) || [...nodes.values()]
    .flatMap(node => node.descendants()).find(node => node.id === id) || null
};

function task(slug, phase, outcome, next_actions, review = {state: 'not_requested'}) {
  return {slug, title: slug, trace: [], workflow: {workflow_status_schema_version: 2, phase, outcome, next_actions}, review};
}
const human = text => ({kind: 'human', authority: 'human_decision', text});
const tasks = [
  task('newer-task', 'preflight', 'NEXT', []),
  task('scope-gate', 'task_definition', 'REVIEW_REQUIRED', [human('Complete the task scope.')]),
  task('reviewed-task', 'complete', 'COMPLETE', [human('Human review / normal delivery process.')],
    {state: 'current', verdict: 'changes_requested', summary: 'Check the return value.'}),
  task('blocked-task', 'blocked', 'BLOCKED', [human('Correct the integrity finding.')], {state: 'missing'}),
  task('authorized-work', 'implementation', 'REVIEW_REQUIRED',
    [{kind: 'human', authority: 'work_within_existing_authorization', text: 'Implement the remaining work.'}])
];
const workspace = {project: 'Example', inspected_at: '2026-01-01T00:00:00Z', tasks};

function detail(task) {
  const {state, verdict, summary, error} = task.review;
  const result = verdict ? {verdict, summary, findings: [], checks: [], limitations: [], reviewer: {}} : null;
  return {
    workflow: {...task.workflow, selected_task: task.slug, lineage: {}, generated_handoff: {}, findings: []},
    reviews: {error, records: state === 'not_requested' || error ? [] : [{state, path: 'review', result}]},
    task_definition: task.task_definition,
    evidence_brief: task.evidence_brief,
    artifacts: task.artifacts || [], sources: [], references: []
  };
}
const context = vm.createContext({
  document,
  navigator: {clipboard: {writeText: async text => { clipboardText = text; }}},
  localStorage: {getItem: () => null},
  fetch: async (path, options) => {
    assert.equal(options.method, undefined);
    if (path === 'workspace') return {ok: true, json: async () => workspace};
    const slug = decodeURIComponent(path.split('data?task=')[1]);
    return {ok: true, json: async () => detail(tasks.find(task => task.slug === slug))};
  }
});

const get = id => document.getElementById(id);
const visible = () => get('tasks').children.filter(item => !item.hidden).map(item => item.dataset.task);
const countButton = id => get('progress').querySelectorAll('button[data-task-filter]')
  .find(button => button.dataset.taskFilter === id);
const reason = (slug, panel) => get('tasks').children.find(item => item.dataset.task === slug)
  .children.find(button => button.getAttribute('aria-controls') === panel);
const click = control => control.events.get('click')();
const search = text => {
  get('task-search').value = text;
  get('task-search').events.get('input')();
};

async function verify() {
  await vm.runInContext(script, context);
  assert.ok(get('progress').textContent.includes('Optional separate review'));
  assert.ok(get('progress').textContent.includes('Not requested means no separate review handoff was recorded.'));

  const completedTask = tasks[2];
  const completedWorkflow = completedTask.workflow;
  completedTask.workflow = {...completedWorkflow, phase: 'review', outcome: 'REVIEW_REQUIRED'};
  await click(get('refresh'));
  const completeRow = get('progress').descendants().find(item =>
    item.children[0]?.tag === 'dt' && item.children[0].textContent === 'Complete');
  assert.equal(completeRow.querySelector('span.zero-count').textContent, '0');
  assert.equal(countButton('workflow:complete'), undefined);
  completedTask.workflow = completedWorkflow;
  await click(get('refresh'));
  assert.equal(get('progress').querySelector('span.zero-count'), undefined);

  for (const [id, expected] of Object.entries({
    'workflow:all': ['newer-task', 'scope-gate', 'reviewed-task', 'blocked-task', 'authorized-work'],
    'workflow:complete': ['reviewed-task'],
    'workflow:remaining': ['newer-task', 'scope-gate', 'blocked-task', 'authorized-work'],
    'workflow:attention': ['scope-gate', 'reviewed-task', 'blocked-task'],
    'review:not_requested': ['newer-task', 'scope-gate', 'authorized-work'],
    'review:changes_requested': ['reviewed-task'],
    'review:missing': ['blocked-task']
  })) {
    const control = countButton(id);
    assert.equal(control.type, 'button');
    assert.equal(control.getAttribute('aria-controls'), 'tasks');
    assert.equal(Number(control.textContent), expected.length, id);
    click(control);
    assert.equal(control.getAttribute('aria-pressed'), 'true');
    assert.deepEqual(visible(), expected, id);
  }

  const workflowReason = reason('scope-gate', 'overview');
  assert.ok(workflowReason.textContent.includes('Complete the task scope.'));
  await click(workflowReason);
  assert.equal(focused, 'overview');
  const reviewReason = reason('reviewed-task', 'attention');
  assert.ok(reviewReason.textContent.includes('Changes requested'));
  await click(reviewReason);
  assert.equal(focused, 'attention');
  assert.ok(reason('blocked-task', 'attention').textContent.includes('Correct the integrity finding.'));
  await click(reason('blocked-task', 'evidence'));
  assert.equal(focused, 'evidence');

  click(countButton('workflow:attention'));
  search('scope');
  assert.deepEqual(visible(), ['scope-gate']);
  search('newer');
  assert.deepEqual(visible(), []);
  assert.equal(get('no-tasks-match').hidden, false);
  assert.equal(get('no-tasks-match').textContent, 'No tasks match this filter and search.');
  click(get('clear-task-filter'));
  assert.equal(focused, 'task-search');
  assert.equal(get('task-filter').hidden, true);
  assert.equal(get('no-tasks-match').hidden, true);
  assert.deepEqual(visible(), ['newer-task']);

  search('scope');
  click(countButton('workflow:attention'));
  await click(reason('scope-gate', 'overview'));
  const scope = tasks[1];
  scope.workflow = {phase: 'preflight', outcome: 'NEXT', next_actions: []};
  workspace.tasks = [scope, tasks[0], ...tasks.slice(2)];
  await click(get('refresh'));
  assert.equal(get('select-task-scope-gate').getAttribute('aria-current'), 'true');
  assert.equal(get('task-search').value, 'scope');
  assert.equal(get('task-filter').hidden, false);
  assert.ok(get('task-filter-status').textContent.includes('Need attention'));
  assert.equal(countButton('workflow:attention').textContent, '2');
  assert.equal(countButton('workflow:attention').getAttribute('aria-pressed'), 'true');
  assert.deepEqual(visible(), []);
  search('');
  assert.deepEqual(visible(), ['reviewed-task', 'blocked-task']);
  click(get('clear-task-filter'));
  assert.deepEqual(visible(), ['scope-gate', 'newer-task', 'reviewed-task', 'blocked-task', 'authorized-work']);

  click(countButton('review:changes_requested'));
  tasks[2].review.verdict = 'no_findings';
  await click(get('refresh'));
  assert.equal(countButton('review:changes_requested'), undefined);
  assert.equal(get('task-filter').hidden, false);
  assert.equal(get('no-tasks-match').textContent, 'No tasks match this filter.');
  assert.deepEqual(visible(), []);
}

async function verifyTaskDefinitionGuidance() {
  click(get('clear-task-filter'));
  const scope = tasks[1];
  const prefix = '.harness/tasks/scope-gate';
  const task = {
    path: prefix + '/task.md', section: 'Implementation Boundary',
    guidance: 'Describe the intended change, its scope and limits, and any unresolved questions.'
  };
  const acceptance = {
    path: prefix + '/acceptance.md', section: 'Requirements And Acceptance Criteria',
    guidance: 'Describe observable outcomes and the existing behavior that must be preserved.'
  };
  const taskText = '# Task\n\n## Implementation Boundary\n\nTODO: Define the change.';
  scope.workflow = {phase: 'task_definition', outcome: 'REVIEW_REQUIRED', next_actions: [human('Draft the task.')]};
  scope.artifacts = [
    {path: task.path, state: 'present', start_line: 1, text: taskText},
    {path: acceptance.path, state: 'present', start_line: 1, text: '# Acceptance criteria'}
  ];
  function guide(records) {
    scope.task_definition = {
      records, preflight_command: 'evidence-harness preflight --task scope-gate',
      draft_prompt: 'Draft these sections\n' + records.map(record => record.path + ' ' + record.section).join('\n')
    };
  }
  const panels = () => [get('overview'), get('attention')];
  const findButton = (panel, text) => panel.descendants().find(item => item.tag === 'button' && item.textContent === text);
  const taskLink = 'task.md \u00b7 Implementation Boundary';
  const acceptanceLink = 'acceptance.md \u00b7 Requirements And Acceptance Criteria';

  guide([task, acceptance]);
  await click(get('refresh'));
  for (const panel of panels()) {
    assert.ok(panel.textContent.includes(task.guidance));
    assert.ok(panel.textContent.includes(acceptance.guidance));
    assert.ok(panel.textContent.includes('Review the draft before running evidence-harness preflight --task scope-gate.'));
    assert.ok(!panel.textContent.includes('## Review Decisions'));
    assert.ok(findButton(panel, taskLink));
    assert.ok(findButton(panel, acceptanceLink));
    await click(findButton(panel, 'Copy Codex prompt'));
    assert.equal(clipboardText, scope.task_definition.draft_prompt);
  }
  click(findButton(get('overview'), taskLink));
  assert.ok(get('reference-view').textContent.includes('TODO: Define the change.'));
  assert.equal(get('tab-artifacts').getAttribute('aria-selected'), 'true');

  guide([acceptance]);
  await click(get('refresh'));
  for (const panel of panels()) {
    assert.equal(findButton(panel, taskLink), undefined);
    assert.ok(findButton(panel, acceptanceLink));
  }

  guide([task]);
  scope.artifacts[0].state = 'missing';
  scope.artifacts[0].text = '';
  await click(get('refresh'));
  for (const panel of panels()) {
    assert.equal(findButton(panel, taskLink), undefined);
    assert.equal(findButton(panel, acceptanceLink), undefined);
    assert.ok(panel.textContent.includes(task.path));
    assert.ok(panel.textContent.includes(task.guidance));
  }

  delete scope.task_definition;
  scope.workflow = {phase: 'preflight', outcome: 'NEXT', next_actions: [{kind: 'command', text: 'Run Preflight.'}]};
  await click(get('refresh'));
  for (const panel of panels()) assert.equal(findButton(panel, 'Copy Codex prompt'), undefined);
  assert.ok(get('overview').textContent.includes('Run Preflight.'));
}

async function verifyEvidencePreviews() {
  const scope = tasks[1];
  const prefix = '.harness/tasks/scope-gate';
  const verification = prefix + '/verification.md';
  const evidence = prefix + '/evidence.md';
  const acceptance = prefix + '/acceptance.md';
  const url = 'https://example.test/' + 'long-segment'.repeat(35);
  const reference = (path, text, start_line, line) => ({path, state: 'present', text, start_line, line});
  const record = (path, state, text = '', excerpt) => ({path, state, text, reference: excerpt});
  const results = reference(verification, '# Verification\n## Results\nTODO: Record observed results.', 20, 21);
  const skipped = '- Integration check skipped because the service was offline.';
  const acceptanceText = '- Preserve the format described at ' + url;
  scope.evidence_brief = {
    requirements: record(acceptance, 'substantive', acceptanceText,
      reference(acceptance, '## Acceptance Criteria\n' + acceptanceText, 70, 70)),
    what_changed: record(evidence, 'missing artifact'),
    artifacts_updated: record(evidence, 'missing artifact'),
    tests_run: record(verification, 'empty'),
    results: record(verification, 'TODO-only', '', results),
    manual_review: record(prefix + '/unavailable.md', 'unreadable artifact'),
    not_run: record(verification, 'substantive', skipped,
      reference(verification, '## Not Run / Why\n' + skipped, 32, 32))
  };
  await click(get('refresh'));
  const panel = get('evidence');
  assert.ok(panel.textContent.includes('any optional separate review'));
  assert.ok(panel.textContent.includes('select Evidence report for the saved summary generated by Harness'));
  assert.ok(panel.textContent.includes('Source file missing.'));
  assert.ok(panel.textContent.includes('Source file unavailable for preview.'));
  assert.ok(panel.textContent.includes('Record the commands and checks you actually ran.'));
  assert.ok(panel.textContent.includes(skipped));

  function open(label) {
    const link = panel.descendants().find(item => item.tag === 'button' && item.textContent === label);
    assert.ok(link, 'Expected a source link with the label ' + label);
    click(link);
    return get('reference-view');
  }
  const add = open('Where to add reported results');
  assert.ok(add.textContent.includes(verification + ':21'));
  assert.ok(add.textContent.includes('The highlighted heading marks where to add this entry.'));
  const heading = add.querySelector('.focus-line');
  assert.deepEqual(heading.children.map(part => part.textContent), ['21', '## Results']);
  assert.ok(add.querySelector('pre.markdown-code'));

  const locate = open('Locate acceptance criteria');
  assert.ok(locate.textContent.includes('The highlighted heading marks the source of the evidence excerpt.'));
  const source = locate.querySelector('pre.markdown-code');
  assert.deepEqual(source.children[0].children.map(part => part.textContent), ['70', '## Acceptance Criteria']);
  assert.deepEqual(source.children[1].children.map(part => part.textContent), ['71', acceptanceText]);

  const omission = open('Locate checks omitted');
  assert.ok(omission.textContent.includes(verification + ':32'));
  assert.ok(omission.textContent.includes(skipped));
  vm.runInContext(`openReference('app.py', 9, null,
    {path: 'app.py', state: 'present', start_line: 9, line: 9, text: 'return 42'})`, context);
  const codePreview = get('reference-view');
  assert.equal(codePreview.querySelector('pre.markdown-code'), undefined);
  assert.equal(codePreview.querySelector('pre.code').children[0].textContent, '   9  return 42');
  assert.ok(codePreview.querySelector('.focus-line'));
}

async function verifyCloseoutGuidance() {
  const scope = tasks[1];
  const prefix = '.harness/tasks/scope-gate';
  const closeout = {
    task_revision: 'a'.repeat(64), test_plan: prefix + '/test-contract.md',
    verification: prefix + '/verification.md', review_decision: prefix + '/task.md',
    evidence_report: prefix + '/evidence-report.md'
  };
  scope.artifacts = [
    {path: closeout.test_plan, state: 'present', start_line: 1, text: '# Test Contract'},
    {path: closeout.verification, state: 'present', start_line: 1, text: '- Pending: test:viewer'},
    {path: closeout.review_decision, state: 'present', start_line: 1, text: '## Review Decisions'},
    {path: closeout.evidence_report, state: 'missing'}
  ];
  scope.workflow = {phase: 'review', outcome: 'REVIEW_REQUIRED', closeout, next_actions: [human('Viewer check pending.')]};
  await click(get('refresh'));
  const overview = get('overview');
  const control = label => overview.descendants().find(item => item.tag === 'button' && item.textContent === label);
  assert.ok(overview.textContent.includes('Run the developer-owned checks.'));
  assert.ok(control('Planned checks'));
  assert.ok(control('Review decisions'));
  assert.equal(control('Saved evidence report'), undefined);
  await click(control('Copy closeout prompt'));
  assert.equal(clipboardText, 'For task scope-gate, [planned check name] passed. I accept the change. Close the task.');
  click(control('Verification results'));
  assert.equal(get('tab-artifacts').getAttribute('aria-selected'), 'true');
  assert.ok(get('reference-view').textContent.includes(closeout.verification));
  assert.ok(get('reference-view').textContent.includes('Pending: test:viewer'));
  scope.workflow = {phase: 'complete', outcome: 'COMPLETE', closeout, next_actions: []};
  await click(get('refresh'));
  assert.equal(control('Copy closeout prompt'), undefined);
}

async function verifyOptionalReviewVisibility() {
  const hasHeading = (panel, title) => get(panel).descendants()
    .some(item => item.tag === 'h2' && item.textContent === title);
  assert.ok(hasHeading('progress', 'Optional separate review'));
  assert.equal(hasHeading('overview', 'Separate review'), false);
  assert.equal(hasHeading('evidence', 'Separate review'), false);

  await click(get('select-task-reviewed-task'));
  assert.ok(hasHeading('overview', 'Separate review'));
  assert.ok(hasHeading('evidence', 'Review scope'));
  click(countButton('review:no_findings'));
  search('reviewed');

  for (const task of tasks) task.review = {state: 'not_requested'};
  await click(get('refresh'));
  assert.equal(hasHeading('progress', 'Optional separate review'), false);
  assert.ok(hasHeading('progress', 'Summary'));
  assert.ok(hasHeading('overview', 'Next step'));
  assert.equal(hasHeading('overview', 'Separate review'), false);
  assert.equal(hasHeading('evidence', 'Review scope'), false);
  assert.equal(hasHeading('evidence', 'Separate review'), false);
  assert.equal(get('task-filter').hidden, true);
  assert.equal(get('task-search').value, 'reviewed');
  assert.deepEqual(visible(), ['reviewed-task']);
  assert.equal(get('select-task-reviewed-task').getAttribute('aria-current'), 'true');

  tasks[2].review = {state: 'pending'};
  await click(get('refresh'));
  assert.ok(hasHeading('progress', 'Optional separate review'));
  assert.ok(hasHeading('overview', 'Separate review'));
  assert.ok(hasHeading('evidence', 'Review scope'));

  const error = 'Review location is unreadable or unsafe.';
  tasks[2].review = {state: 'invalid', error};
  await click(get('refresh'));
  assert.ok(hasHeading('progress', 'Optional separate review'));
  assert.ok(get('overview').textContent.includes(error));
  assert.ok(get('evidence').textContent.includes(error));
}

verify().then(verifyTaskDefinitionGuidance).then(verifyEvidencePreviews).then(verifyCloseoutGuidance)
  .then(verifyOptionalReviewVisibility)
  .catch(error => { console.error(error); process.exitCode = 1; });
