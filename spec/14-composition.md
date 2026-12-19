# 14 · Composition

> A workflow can call another workflow — as a **typed, bounded,
> authority-contained** step, not as a shell-out. The form is a tagged
> union on the verb you already know: `invoke:` carries **exactly one**
> of `tool:` or `workflow:`. No fifth verb, no magic `nika:workflow`
> builtin, no path-shaped `target:` string — the field IS the
> semantics, the same command/shell law generalized.
>
> **A word of discipline.** Everything below is the CONTRACT. An engine
> may say a composition is *specified* the moment it parses and checks;
> it may only say *proven* once it has demonstrated, together, on real
> child execution: static resolution · typed I/O · effect containment ·
> inherited budgets · cycle detection · the trace forest · nested
> receipts · semantic resume · and reference-model parity. Until that
> whole receipt exists, « proven » is not a word this contract lets an
> implementation use.
>
> This chapter is **parent→child** composition
> (`invoke: { workflow: "./child.nika" }`
> · lesson 10). The agent loop's self-check builtin `nika:compose` is a
> different door (ADR-096 · loop-only · lesson 15). Do not fuse them.

---

## The form (normative)

```yaml
tasks:
  audit:
    invoke:
      workflow: "./audits/site-audit.nika"   # a STATIC path …
      args:                                        # … or registry:owner/name@version (pinned)
        url: "${{ inputs.target }}"
    returns:                  # the child's typed outputs — composed, not re-declared
      object:
        score: integer
        findings: { array: string }
```

- `invoke:` is a **tagged union** — exactly one of `tool:` | `workflow:`,
  plus `args:`. Both present, or neither, is a validation error
  (`NIKA-PARSE` · the same shape as two verbs on one task).
- `workflow:` is a **static target**: a filesystem path OR a pinned
  `registry:owner/name@version`. A `${{ }}`-templated target is refused
  at check — a call graph you cannot draw before the run is a call
  graph you cannot bound (`NIKA-COMP-001`).
- **A registry child does not run yet, so the check refuses it.** A
  pinned `registry:owner/name@version` target is well-formed, but no
  registry child is resolved before the run: its contract, its effects
  and its place in the call graph cannot be judged, and the run refuses
  it. Until registry children run, a check refuses a pinned registry
  target with `NIKA-COMP-001`, naming the target, as the run does; a
  filesystem child is the form today. A check that accepted it promised
  a run that refuses.

## The CallableContract (normative · G20)

Everything invocable — a builtin, an MCP tool, a local child, a
registry child, a pure decision, a structured human interaction — has
ONE shape:

```
Callable<I, O, E, ε, ρ, δ>
   I  inputs (typed)      O  outputs (typed)     E  error surface
   ε  effects             ρ  resources           δ  the guarantee levels
```

A child's contract is **DERIVED from its body, never annotated**: its
`I`/`O` are the child's `inputs:`/`outputs:` ([09](./09-types.md)), its
`ε` the inferred effect boundary ([10](./10-authority.md)), its `ρ` the
symbolic certificate ([05](./05-errors.md)), its `E` the codes its body
can raise. The parent's checker consumes the contract; the parent never
restates it. One catalog serves every surface (checker · runtime ·
agent · LSP · MCP · registry · lockfile) — the partial-view drift of
today's separate invoke/agent/LSP tables ends here.

## The ten laws (normative · G22 · constitution §10.3)

A composition is well-formed iff **all ten** hold:

1. **Static target** — the callee is resolvable before the run (path or
   pinned registry ref · never templated · a pinned registry ref is
   refused until registry children run, [§the form](#the-form-normative)).
2. **Typed call** — the parent's `args:` fit the child's `inputs:` and
   the child's `outputs:` fit the parent's `returns:` (the assignable
   relation of [09](./09-types.md) · one type core, composed).
3. **Zero implicit authority** — `Authority(child) ⊆ Authority(parent)
   ∩ declared`. A child never gains a capability the parent lacks, and
   never more than the call-site declares. Import-side, this is the
   containment law of [12](./12-gateway.md).
4. **Effect containment** — the child's effect boundary is a subset of
   the parent's; a child effect outside it is `NIKA-COMP-002` at check,
   `NIKA-SEC-004` at run.
5. **Resources summed** — the child's symbolic certificate composes into
   the parent's (`Bound(parent) ⊇ Bound(parent-own) + Bound(child)` —
   two `Bound`s sum to a `Bound`, the algebra closes).
6. **Inherited deadlines/budgets** — the child runs under `min(parent
   remaining, child declared)` for time and cost; a child cannot outlive
   or outspend its caller.
7. **Acyclic call graph** — the static call graph is acyclic; a literal
   self-launch or a static cycle is refused at check (`NIKA-COMP-003`).
   The runtime depth cap (`NIKA-SEC-003`) is **defense in depth**, not
   the primary guard — a templated target that could recurse is
   bounded there, fail-closed.
8. **Trace forest** — the child keeps its OWN hash-chain; the parent's
   trace records the child's `{semantic_hash, plan_id, trace_id,
   chain_head, outcome}` (the [13](./13-outcomes.md) Outcome, composed)
   — a forest of chains, never one flattened stream. The record rides
   the task's terminal frame whatever the task settled as, an
   `on_error:` skip or recovery included. A `for_each` iteration that
   runs a child also names that child's `trace_id` on its item row
   (`child` · [17](./17-trace.md)), an iteration the batch abandoned
   included, so a fan-out of N children cites each of them. A retried
   call runs one child per attempt, and each is cited: the record of a
   failed attempt rides the `task_retrying` frame that replays it, and
   an item row names its earlier attempts (`child_attempts`).
9. **Composed receipts** — nested receipts compose by Merkle: the
   parent's receipt commits to the child's receipt digest, so a proof
   of the whole contains a proof of each part.
10. **Semantic cache identity** — a child result is cached by the
    child's **semantic identity** (its canonical Semantic IR · W6),
    never by its path or the call site — two call sites that resolve to
    the same semantic child share the cache; the same path resolving to
    two different bodies does not.

## The error of a failed child (normative)

A call whose child run failed fails its task, and `on_error:` applies to the call as to
any verb. The error a recovery reads, and the one a fan's row holds, is the call's own,
with its five members as any error has: its `code` and its `category` are those the
child's run failed with, its `message` names the child, its `details` are `null` and its
`transient` is `false`, so a `retry:` on the call names the codes it retries in `on_codes:`
([05 §Retry policy](./05-errors.md#retry-policy)). What the child's own tasks and items met
stays in the child's journal (law 8).

A reason the caller needs crosses as data. The child repairs the failure where it
happened, reads why there ([05](./05-errors.md#the-error-a-recovery-reads-normative) ·
[03 §Each item beside its result](./03-dag.md#each-item-beside-its-result--tasksxitems)),
and exports it through its typed `outputs:` (law 2), where the text of an error keeps its
label ([10](./10-authority.md#an-errors-text-is-untrusted-normative)). A fan of children is two levels, and
each reads its own errors: the caller its calls', the child its items'. Fixture:
`runtime/for-each/011-child-per-item`.

## The route of a child (normative)

A child workflow reads its own file's `access:` and `reasoning:`, never its
parent's. The parent's `run.access` and `run.reasoning`, and the selection of
any of its tasks, their `fallback:` lists included, stop at the `invoke:` that
runs the child; a child that
declares neither runs as any file that declares neither
([01 §run](./01-envelope.md#runaccess--runreasoning--the-route-and-the-native-effort-normative)).

A parent reaches a child's route by one door, the child's own `inputs:`.
Where the child's `via:` reads an input, the parent's `args:` supply it, and
the child's file still names every route of the choice and fixes the protocol
beside it. A child's selections are judged when the child starts, since the
argument that picks one may be a result of its parent. Fixture: `deep/composition/021-child-reads-its-own-route-passes`.

## A question inside a child (normative)

A human gate is a decision point wherever it sits. A gate that blocks
inside a child (a `nika:prompt` that no one can answer and that has no
`default:`, or an agent task's ask outside its grants) **pauses the root
run**, exactly as the same gate pauses a top-level run
([10 §The two judges that remain](./10-authority.md#the-two-judges-that-remain)).
It never fails the parent: composition isolates a step, and the step it
isolates is often the one that asks.

1. **The call path names the gate.** A gate inside a child is named by
   its *call path*: the task ids from the root's invoking task down to the
   gate's own task, joined by `.`, a `for_each` iteration adding its
   zero-based index after its task id (`call.ok` · `batch.2.ok` ·
   `outer.inner.ok`). A task id never holds `.` and never begins with a
   digit ([03](./03-dag.md)), so a path reads one way only. An answer
   given at launch or bound by a resume names the gate by its call path;
   an answer whose path names no gate is refused, as an answer to an
   unknown task is.
2. **The parent pauses.** The invoking task neither succeeds nor fails: it
   has no terminal frame, as a paused top-level task has none, and the
   root run settles `paused`. Tasks already settled stay settled. A
   `for_each` whose iterations ran children keeps the rows of the
   iterations that settled; every iteration whose child paused is named by
   its own call path.
3. **One resume answers the forest.** Resuming the root run with an answer
   for each named call path resumes each paused child from its own
   journal: the child's tasks that settled before the pause are served as
   any resume serves them (task and inputs unchanged), the gate binds its
   answer, and the child runs on. The parent's settled tasks are served
   from the parent's journal. A resume that reaches another unanswered gate
   pauses again, as at the top level.
4. **The ticket belongs to the root run.** The approval ticket of a gate
   inside a child is scoped to the root run and the gate's call path: the
   child that resumes is a later leg of the same root run, never a
   cross-run replay. Every other clause of the ticket stands (the shown
   hash, the TTL, single use), and the per-run limit counts every gate of
   the forest.
5. **The trace stays additive** ([17](./17-trace.md)). The child's journal
   ends its leg with its own `workflow_paused` frame, which names the
   gate's task as it does today. The parent's `workflow_paused` frame
   names the invoking task in `task`, as today, and adds `gates`: one JSON
   array text with one entry per paused gate of the forest, in call order,
   each `{path, child, mode}` (`child` the trace-forest record of law 8,
   its outcome `paused`). A reader that does not know `gates` still reads a
   paused run that names a paused task. `paused` joins the outcomes a child
   record can carry.
6. **Check names the child's gates.** A static check counts a child's gate
   among the gates of the parent's run and names it by its call path, so
   the answers a run can take are known before it starts.

## Agent capability closure (normative · G25)

An `agent:` task's reachable surface is **one public field**: `tools:`. A glob
resolves to an EXACT set in the lockfile (hashed and shown). An agent can never
reach a path-shaped or dynamic target — the closure is static, the same law as
the top-level form.

> ⚰️ **This paragraph promised a second field, `workflows:`, and it does not
> exist** (removed 2026-08-11 · verified against the published schema, whose
> `agent` object carries `max_tokens_total · max_turns · model · prompt ·
> schema · skills · system · temperature · tools`, and against the engine,
> which refuses any other name with `NIKA-PARSE-005`). A normative sentence
> describing a field nobody can write is worse than silence: a reader builds
> on it, and an implementer ships it. **The subtraction is the fix** — if
> workflow-reachability becomes a real capability it comes back as an addition,
> which a closed vocabulary always permits.

## Errors (the `NIKA-COMP` namespace · new in this chapter)

| Code | Category | Meaning |
|---|---|---|
| `NIKA-COMP-001` | `validation_error` | a `workflow:` target is not statically resolvable (templated · malformed · unpinned registry ref · a pinned registry ref until registry children run) |
| `NIKA-COMP-002` | `security_error` | the child's effect boundary exceeds the parent ∩ declared (law 3/4) |
| `NIKA-COMP-003` | `validation_error` | the static call graph is not acyclic (self-launch · cycle · law 7) |
| `NIKA-COMP-004` | `validation_error` | the typed call does not compose (args ⋢ inputs, or outputs ⋢ returns · law 2) |

`NIKA-SEC-003` (run-recursion depth) stays the runtime backstop for the
templated-target case.

## `nika:run` and the sibling-run workaround (normative note)

Two histories closed when this chapter shipped, and
[08](./08-out-of-scope.md) records both. The once-proposed **`nika:run`
builtin was abandoned, never shipped** · a builtin would have carried the
child as a string argument — invisible to the type system, the effect
boundary and the acyclicity check. The field IS the semantics, so the form
is the tagged union above. The **sibling-run workaround** — `exec: { command: ["nika", "run",
"sub.nika", "--output", "json"], capture: stdout }` — **remains valid** as the
process floor (floor 1 of the [08 three floors](./08-out-of-scope.md)) and
as the one form for what a static call graph cannot express (an unbounded
cursor chain). What the process boundary cannot carry — the typed contract,
effect containment, the trace forest — is exactly what `invoke: { workflow: <path> }`
adds: wherever the target is static, a linter recommends the native form.

## What v1 deliberately does not do

- **No dynamic dispatch.** A target is static — no computed workflow
  names, ever (the acyclicity and the cost story both depend on it).
- **No cross-workflow orchestration language.** Nika composes typed
  calls; a pipeline-of-workflows scheduler is a different problem
  ([08](./08-out-of-scope.md) · Temporal/Airflow class · out forever).
- **No session callables yet.** `Callable` reserves `Session`
  (protocol-shaped) beside today's `Unary`; the v1 form is unary.
- **No rewrite/e-graph equivalence.** Semantic-equivalence rewriting of
  compositions is LAB (never auto · benchmark before any core
  dependency).

## Related

- [09 · Types](./09-types.md) — the typed call (law 2)
- [10 · Authority](./10-authority.md) — effect containment (laws 3/4)
- [12 · Gateway](./12-gateway.md) — the import-side containment this
  generalizes
- [13 · Outcomes](./13-outcomes.md) — the child Outcome the trace forest
  records
