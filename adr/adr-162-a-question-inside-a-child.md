---
id: ADR-162
title: "A question inside a child workflow is a question of the run"
status: proposed
date: 2026-12-19
phase: ""
deciders: ["@ThibautMelen"]
tags: [composition, human-gate, prompt, pause, resume, for-each, consent, trace]
affects_crates: [nika-runtime, nika-service-execution, nika-dap, nika-cli, nika-serve]
affects_layers: [L2, L4]
supersedes: []
superseded_by: []
related: [ADR-099, ADR-100]
requires: []
enables: []
amends: []
fci: []
inv: []
shadow_zones: []
nika_codes: [NIKA-BUILTIN-PROMPT-001]
---

# ADR-162 · A question inside a child workflow is a question of the run

## Context

A `nika:prompt` that no one can answer and that has no `default:` may become a durable pause at
the top level ([stdlib §nika:prompt](../stdlib/builtins-v0.1.md#nikaprompt), ADR-099): the run
exits paused, a resume binds the answer, completed work is served from the journal. The same
question inside a child workflow ([14](../spec/14-composition.md)) fails the parent with
`NIKA-BUILTIN-PROMPT-001`, and the message teaches a resume that cannot be done. Composition
isolates a step, and the step it isolates is often the one that asks.

A first draft added a section to chapter 14. Its review found that it:

1. added `paused` to a child record's outcome, while chapter 13 closes the classes at four;
2. gave a `for_each` of children no resume rule;
3. turned the top-level MAY into a MUST for children, leaving an engine that fails
   `PROMPT-001` at the top level with no conforming behaviour for a child;
4. said nothing of an agent's ask, of nested children, of consent tickets per call path (the
   dedup law and the limit of five approvals per run), or of a resume whose inputs changed.

This note settles those points before the chapter text is written again.

## Decision

### 1 · One law at every depth

A gate inside a child is answered exactly as the same gate would be at the top level, in the
same run: an interactive run asks it live; an answer given at launch binds; a `default:`
applies; otherwise, an engine that turns an unanswerable top-level prompt into a durable pause
MUST do the same for a child's, and pause the root run. An engine that fails `PROMPT-001` at
the top level fails it in a child too, and MUST NOT teach a resume it cannot perform. The MAY
of the stdlib stays a MAY; what is required is that depth changes nothing.

### 2 · The outcome model does not grow

Chapter 13 is untouched. A paused task has no terminal class at the top level (17: no terminal
frame, named by the run's `workflow_paused`); an invoking task whose child paused is the same:
unsettled, not `paused`. `paused` is a **run** state (the run-level terminal frames already
include `workflow_paused`), and a child's run state is what the parent records for it, never a
task outcome class. The law-8 record that rides a terminal task frame is written when the
invoking task settles, after the resume.

### 3 · The call path

A gate is named by its call path: the task ids from the root's invoking task down to the gate's
task, joined by `.`, a `for_each` iteration adding its zero-based index after its task id
(`call.ok` · `batch.2.ok` · `outer.inner.ok`). Task ids hold no `.` and never begin with a
digit, so a path reads one way only. A top-level gate's path is its task id, as today.

### 4 · The trace stays additive, one level at a time

Each run's `workflow_paused` frame keeps `task` (its own paused task, or the invoking task whose
child paused) and adds `gates`: one JSON array text with one entry per gate pending in that
run's subtree, in call order, each `{path, mode}` plus, for a gate inside a child, `child`: the
record of the **direct** child that holds it (`target`, `trace_id`, `chain_head`, `run:
paused`). For `outer.inner.ok`, the root's entry names `outer`'s trace; `outer`'s own
`workflow_paused` names `inner`'s trace for `inner.ok`. Each frame names only its direct
children, as law 8 does: the forest is walked, never flattened. A reader that does not know
`gates` still reads a paused run naming a paused task.

### 5 · Resume

The invoking task is served from its child's journal only where it would be served at the top
level (ADR-099): its definition, its resolved inputs (the args it passes, so a changed `--var`
those args consume counts) and the child's semantic identity (14 law 10) are unchanged. Then the
child resumes from its own journal: its settled tasks are served as any resume serves them, and
its gate binds the answer given for its call path. Otherwise the child runs again from its start
and asks again; the abandoned leg stays cited. A gate left unanswered by a resume pauses again.
An answer whose path names no pending gate is refused, as an answer to an unknown task is.

### 6 · `for_each` of children

Per iteration, as ADR-099 resumes a fan:

- an iteration whose child settled before the pause (success, failure handled by the fan's
  policy, recovery) keeps its row and is served on resume when its item and child are unchanged:
  its effects are not run twice;
- an iteration whose child paused is resumed from that child's journal (§5);
- an iteration that had not started runs on resume.

The fan task settles once every iteration has. A run pauses only when nothing failed: an
unhandled failure anywhere in the run settles it `failure`, and the gates pending at that moment
are recorded unanswered with it. This holds at every depth, the top level included.

### 7 · Consent

A gate's approval ticket (10 §The two judges that remain) is scoped to the **root** run and the
gate's call path: the resumed child is a later leg of the same root run, never a cross-run
replay. The content binding, the TTL and single use stand. The dedup law stands as written:
identical rendered prompts ride one ticket, so a fan whose iterations show the same question is
answered once, and one whose questions differ (the item in the message) is answered per path.
The limit of five approvals counts the tickets of the whole forest. Standing consent does not
apply to a gate inside a child in this version: such a gate takes a fresh decision.

### 8 · Hosts and agents

- `nika serve` settles a job whose child paused as paused, with the call paths it waits on.
- An agent task's ask outside its grants has no top-level pause law in the specification today
  (the reference engine pauses on it). This note does not add one: when the specification gives
  the top-level ask a pause, §1 carries it to every depth unchanged.

### 9 · Check

A static check that resolves a child names its gates by call path, so the answers a run can
take are known before it starts, and counts them toward the limit of five where it can.

## Consequences

- Chapter 14 gains « A question inside a child », written from §1 to §9; chapter 17 names
  `gates` on `workflow_paused` (additive); chapter 10 names the root-run scope of a child's
  ticket; chapter 13 is unchanged.
- The reference engine re-raises a child's pause (a placeholder for it already exists in
  `nika-runtime` and `nika-service-execution`), binds a call path's answer into the child,
  mints the child's ticket against the root run, resumes a child from its journal, and serves
  per-iteration fan rows on resume.
- To confirm in the engine before the text: that a run with a failure and a pending gate settles
  `failure` today at the top level (§6), and that per-iteration fan rows are served on resume for
  a child-running fan.

## Conformance

- Static: a check of a parent names a resolvable child's gate by its call path; an answer path
  that names no gate is refused.
- Runtime (trace): a paused child leaves two chains, the parent's `workflow_paused` naming the
  child's trace in `gates`; a resume answering the call path settles both runs green; the same
  for a fan of two children, one settled and one paused, the settled one not run again; a changed
  input to the invoking task runs the child again and asks again; a failure beside a pending gate
  settles the run `failure`.

## Alternatives

- **`paused` as a fifth outcome class.** Rejected: every edge predicate reads the class, and a
  class no edge can admit adds nothing but a hole in chapter 13's closed set.
- **Address a gate by the child's file path** (`./child.nika:ok`). Rejected: two calls of one
  child, or the iterations of a fan, would share a name.
- **Fail the parent and let a person re-run the child alone.** Rejected: the parent's settled
  work, its spend included, would run again, and the child's question would be asked out of the
  context that gives it meaning.

## Related

ADR-099 (durable-lite resume), ADR-100 (a paused trace, root or child, is never removed),
[14](../spec/14-composition.md) laws 8 and 10, [10](../spec/10-authority.md) the approval
ticket, [13](../spec/13-outcomes.md) the closed classes.
