# Nika spec · CHANGELOG

All notable changes to the **Nika workflow language specification** are
documented here. The spec is the v1 contract forever · a workflow file
types no version (`nika:` carries its name since 2026-08-12) · language
additions are additive within v1 (feature-detected · no minor version in
the file). Stdlib (providers · extract modes · builtins) versions
independently.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [Unreleased]

Changes merged after the spec commit engine 0.123.0 embeds. They reach the
engine at its next `SPEC_PIN` bump.

### Clarified · `on_error:` on a `for_each` repairs items, never a fan refused before its first item (2026-12-22)

[05 §on_error](./spec/05-errors.md#error-recovery--on_error) and
[03 §max_items](./spec/03-dag.md) now say what engine 0.129.0 does: a
collection that is not an array, or longer than `max_items:`, fails the task
with `NIKA-VAR-006`, and no `recover:`, `skip:` or `on_codes:` applies.

### Changed · the model examples of two vendors (2026-12-22)

`stdlib/providers-v0.1.md` names current OpenAI and Anthropic models.
`gpt-5-mini` was retired by its vendor on 2026-12-11.

### Fixed · the two state examples report exactly what is new, and a failed fetch keeps the memory (2026-12-21)

Both files compared last run's list with this run's by position. A source
that lists its newest entry first moved every entry by one, so one new entry
read as a change to all of them, and the entry reported as added was the
oldest. Both also recovered a failed fetch to a stand-in and wrote that
stand-in over the state file: the next run reported everything as new.

- [`examples/release-radar.nika`](./examples/release-radar.nika) lists the
  entries whose link last run did not hold: one new entry at the top of the
  feed is one entry in `new_entries`, which holds entries and no longer an
  RFC 6902 patch. The sample that stands in for the feed is never written to
  the state file. State files of earlier runs are read as they are. The state
  moves last, once the digest is written: when the model or the read of the
  old state fails, the next run reports the same news again.
- [`templates/etl-state.nika`](./templates/etl-state.nika) keys each record by
  its id before `nika:json_diff` compares them: one operation per record
  added, one per field changed. Its fetch has no `on_error:` any more: a
  failed fetch fails the run and the cursor file keeps the last good state.
  A cursor file an earlier run wrote holds a list: the first run after this
  change reports one operation, the replacement of the whole document, and
  the next runs report record by record.

### Changed · `nika:fetch` names a bot challenge instead of returning an empty page (2026-12-19)

A page behind a bot challenge answers an automated client with an accepted
status and no page: a firewall sends `202 Accepted`, an empty body and
`x-amzn-waf-action: challenge`. Read as a page, that answer was an empty
string with success in every mode, and the next step judged « the page says
nothing ».

- [stdlib §nika:fetch](./stdlib/builtins-v0.1.md#nikafetch), « Why a request
  failed », adds the class `challenge`. With no `response`, an answer the
  default 2xx accepts whose headers name a bot challenge (a member of the
  value, compared without case: `challenge` or `captcha` for
  `x-amzn-waf-action`, `challenge` for `cf-mitigated`) fails
  `NIKA-BUILTIN-FETCH-001`, where v0.1 returned it as a success. It is judged
  at the head, never `extract`, keeps `details.status_code` and is not
  transient. The status alone names no challenge: an empty `202` without such
  a header, an operation still running, stays the page.
- The way out: a call that declares `response` reads an accepted answer as
  data, a challenge included, as before (`response.headers: true` shows the
  header).
- `details.challenge` is `{header, value}`: the header and the member that
  matched, both lowercase, never the rest of the value. It is present on
  `challenge`, and on a `status` failure whose answer names a challenge, as a
  refused `403`, `405` or `503` often does; that failure is not transient
  whatever its status, so a `503` that names a challenge is no longer retried.
  With `redirects`, a `challenge` failure carries the answers received as
  `{hops}`.
- The code is unchanged, so `on_codes` and recoveries that name it still
  apply; a workflow branches on `error.details.failure`.
- Conformance: the fetch observation contract and its validator learn the
  class and `error.challenge`;
  [`039`](./conformance/tests/stdlib/behavioral/fetch-response/039-bot-challenge-is-not-a-page)
  fails an accepted challenge,
  [`040`](./conformance/tests/stdlib/behavioral/fetch-response/040-an-empty-202-without-a-challenge-is-the-page)
  keeps an empty `202` without one,
  [`041`](./conformance/tests/stdlib/behavioral/fetch-response/041-a-refused-status-names-its-bot-challenge)
  and
  [`042`](./conformance/tests/stdlib/behavioral/fetch-response/042-a-503-that-names-a-challenge-is-not-transient)
  name the challenge of a refused status, a `503` not transient, and
  [`043`](./conformance/tests/stdlib/behavioral/fetch-response/043-a-declared-response-reads-a-challenge-as-data)
  reads one as data under a declared `response`.

### Changed · `nika:fetch` keeps the answers of every failure after one (2026-12-17)

With `redirects`, only a loop and a chain past its limit kept the answers they
received. Any other failure after a redirect said nothing of where the chain
had led, and a later hop refused by the permits or the SSRF floor carried no
details at all.

- [stdlib §nika:fetch](./stdlib/builtins-v0.1.md#nikafetch), « Redirects as
  evidence »: with `redirects`, every failure that follows at least one answer
  carries the answers received at `error.details.redirects` as `{hops}`, with
  no `stopped`: an unaccepted final status, an accepted answer whose headers
  name a bot challenge (`challenge`), a body that could not be received or
  read, a later hop that did not answer, and a later hop refused by the
  permits, the SSRF floor, the rule that a redirect never carries a secret to
  another host, or a connection's origin rule. A refused hop keeps its own
  code and carries `redirects` alone, no `failure` and no `status_code`; its
  target is named by its host alone, in the hops and in the message, and never
  for `NIKA-SEC-017`. A refusal of the call's own URL and a task that settles
  `NIKA-TIMEOUT-001` carry none. `loop` and `limit` keep their shapes.
- What the hops of a failure hold: of an answer's headers only `location` and
  `content_type`; no other header, no links, no body, no resolved address.
- « A secret is masked »: every hop, of a chain that succeeded or failed, the
  output's own `url`, `headers` and `links`, and the message of a failure show
  a secret of the run as `***`. A secret has two forms, as written and
  JSON-escaped, and its length is its own as resolved: at least 8 bytes, any
  span that, as written or percent-decoded once or twice, reads one of its
  forms in any ASCII letter case; shorter, any span that reads one of its
  forms exactly. Each value of a link is masked again once resolved and
  decoded. A connection's echo scan reads the answers, header values and a
  failure's message as received, before any of this masking.
- A hop's `location` never shows userinfo: one that names a URL with userinfo
  is shown resolved against the hop's `url`, without it; one the URL parser
  refuses has the userinfo of its authority cut as text, the authority found
  as a browser finds it; every other is as written.
- « Response headers and links »: an answer whose headers the engine did not
  record, such as a rehearsal's replayed answer, carries `headers: null` and
  `links: null`, never an empty list.
- « Why a request failed »: `error.details.redirects` is present for every
  failure that follows an answer, `loop` and `limit` included.
- The HTTP observation contract observes the answers of a chain: a case may
  add `redirects` to `given`, and a success then shows `hops` and a failure
  `error.redirects`, exactly `{hops}`, each hop as `{url, status_code,
  location}`. A new fault, `hop-refused`, refuses a later hop outside the
  permits; `headers: true` may join a failed chain; `secret` names a value the
  mock writes back. Eight fixtures (a refused final status after a redirect,
  an accepted chain, a refused later hop, a failed chain with its headers
  asked, a secret written back twice encoded, a secret holding a quote written
  back JSON-escaped, an eight-byte secret percent-encoded, a `location` with
  userinfo), checked for consistency only: no engine adapter runs them here.
  The validator holds the references of the masked spans and of a shown
  `location`.

Refs nika-open/nika#2381 · nika-open/nika#2390

### Added · a run that fails as designed keeps the report that explains it (2026-12-17)

A batch that refuses its input past a threshold fails on purpose, and the
person then received nothing: every file the run wrote, the rejects and the
report that says why included, was quarantined with the failed run.

- [stdlib §nika:write](./stdlib/builtins-v0.1.md#nikawrite) gains
  `keep_on_failure:`, a literal boolean (default `false`). A marked file the
  failing leg created is the run's report: when the run fails, for any
  reason, it stays in place and the other files the teardown attends are
  quarantined as before. The mark is the workflow file's alone: a template
  or other value is refused at check, and a call that is not a workflow's
  own `invoke:` task (an agent's tool call, a seat) is refused at run. The
  file holds the marked write's bytes: the engine records their sha256, and
  a file another task rewrote afterwards, or that changed since, is
  quarantined like the rest; check refuses a marked static path that another
  task's static path also names, once lexically normalized. The mark is
  refused in a state folder. A write over any other file that stood there
  before the leg (one an earlier leg left in place included) stays as the
  run left it, marked or not, and is never named a report.
- What a failed run's teardown attends is stated once, in 17: the root
  workflow's `nika:write` and `nika:edit` in the failing leg, off the
  failure route. A child workflow's files, another builtin's or a program's
  outputs and a file an earlier leg wrote and left in place are not
  attended. A file the resume put back from an earlier failed leg's
  quarantine counts as one the leg created, and a conformant engine SHOULD
  attend it (the reference engine does only when the leg serves or rewrites
  its writer: nika-open/nika#2505). A file the leg did not create (an
  earlier leg's, left in place, included) is a person's.
- [17 §The end of the run](./spec/17-trace.md#the-end-of-the-run-normative--the-teardown-seal-and-incomplete)
  defines the quarantine record (`covers.quarantine`: `dir`, `outputs`,
  `kept`, the manifest) and what it moves: a created file moves, a person's
  file stays with its original kept aside, a created file the teardown
  cannot prove is the run's (another file stands there, or its size changed)
  is left in place with its `error`, and the fold is also journaled as a
  `quarantine_recorded` frame, which with the manifest is the whole record
  of a run with no signing key. A kept report carries
  `reason: "keep_on_failure"`, a marked file that no longer held its bytes
  `reason: "not_the_report"` (additive), and a run whose only failures are
  `nika:assert` refusals (`NIKA-BUILTIN-ASSERT-001`) failed as designed.
- [10 §The state folder](./spec/10-authority.md#the-state-folder-normative)
  says what a failed run leaves there.
- [CONVENTIONS](./examples/CONVENTIONS.md) lesson 7 says that an overwrite by
  `nika:write` of an existing file stays in place, as an edit does.
- Conformance: [`118`](./conformance/tests/stdlib/builtins/118-write-keep-on-failure-literal)
  accepts a literal mark (an engine without the key refuses it);
  [`119`](./conformance/tests/stdlib/builtins/119-write-keep-on-failure-template-refused),
  [`120`](./conformance/tests/stdlib/builtins/120-write-keep-on-failure-path-also-written-refused)
  and [`121`](./conformance/tests/stdlib/builtins/121-write-keep-on-failure-state-folder-refused)
  refuse a templated mark, a marked path another task writes, and a mark in
  a state folder (a judge without these rules accepts all three). The fetch
  observation contract gains `sibling_mark` and the state `kept`:
  [`037`](./conformance/tests/stdlib/behavioral/fetch-response/037-marked-sibling-is-kept-after-a-failure)
  keeps a marked sibling after a failure and
  [`038`](./conformance/tests/stdlib/behavioral/fetch-response/038-marked-sibling-is-retained-after-success)
  retains it after a success; the validator ties `sibling_mark` to the
  input's sibling write, pinned by a test in both directions.

### Changed · the verdicts that move with the reads of a repaired error (2026-12-17)

A file outside this repository that a check admitted, the reference runner's
included, may now be refused, each for one rule, with its repair:

- A literal `recover:` value that is neither `null` nor of the shape its task
  declares (`returns:`, `schema:`, `classify:`, whose stand-in is its whole
  answer) is `NIKA-TYPE-101` at check, and a rendered one fails the recovery at
  run ([09](./spec/09-types.md#typed-value-edges-normative)). Repair: write
  `null` or a value of the shape, or declare the field the value carries.
- A task or a projection an expression computes (`tasks.X[<expression>]`,
  `tasks[<expression>]`) is `NIKA-VAR-020`
  ([04](./spec/04-variables.md#the-reference-boundary--where-tasks-may-appear)).
  Repair: write its name (`tasks.X.output`, or `tasks.X['output']`).
- `group[…]`, on any surface, and a bare `group` outside `with:`, are
  `NIKA-DAG-008`. Repair: write `group.<name>`.
- A name that resolves nothing is `NIKA-VAR-001`: `with['<name>']` that no
  binding of the task declares, and `tasks.X.items` on a task that is no
  `for_each`. Repair: name a declared binding; read `tasks.X.output`.
- `${error.…}` with one brace inside `on_error.recover:` is `NIKA-VAR-005`.
  Repair: `${{ error.… }}`, or a quoted CEL string for literal text.
- An egress task beside a private read, with no credited human gate in front,
  is `NIKA-SEC-009` when it receives untrusted content
  ([10](./spec/10-authority.md#an-errors-text-is-untrusted-normative)):
  - the text of an error (its `message` or `details`, or a whole error,
    record, row or `group` fold), whichever task failed;
  - content a called child fetched and exports through its `outputs:`, the
    child composed, whether or not the root fetches anything itself
    ([05](./spec/05-errors.md));
  - a `group` fold whose members fetched, or one member's `.status`,
    `.output` or timings: a record's status and timings keep the label of its
    output;
  - fetched content sent item by item through a `with:` binding that reads
    `item`;
  - fetched content read through a quoted name: a task (`tasks['page'].output`)
    or a binding (`with['page']`, a collection `with['links']`), or through a
    bare `with`, which reads every binding.

  Repair: send what carries no label (an error's `code`, `category` or
  `transient`, a `group` record's `id`, a fold member's `.error.code`), or put
  a credited human gate in front of the send.
- A send that carries gated content, and that also reads a `group` fold or a
  task named by a quoted name outside the gate, is `NIKA-SEC-009`: each member
  and each named task is an edge into the send, and the gate must dominate
  every path to it. Repair: put the fold's members, or the quoted task, behind
  the gate.
- A closed workflow that reads a task's error beyond its code, through a quoted
  name included (`tasks['page'].error.message`,
  `tasks.page['error']['message']`), a whole `group` fold, or a member's error
  beyond its code, is `NIKA-AUTH-013`
  ([10 §The state folder](./spec/10-authority.md#the-state-folder-normative)).
  Repair: read the error's `.code`, or one member's `.id`, `.status`,
  `.output`, `.duration_ms` or `.error.code`.

No longer refused:

- An egress task beside a private read that receives an error's `.code`,
  `.category` or `.transient`, whatever task failed: a fetch, an `exec:`, an
  `mcp:` tool, an agent or a call. They are the engine's words, never copied
  from a server's, tool's or program's answer, and carry no label.
- A closed workflow whose `const:` holds text spelled like an expression that
  reads a task's error (`"${{ tasks.x.error.message }}"`): a constant is a
  value, never read as an expression.

### Added · a workflow reads why a repaired task, or one item of a fan, failed (2026-12-16)

`on_error:` settles a failure as a success, and until now no expression could
say what had failed: a recovered task's error was in the trace alone, and a
`for_each` that kept going lost the reason of each item. Nor did anything tie a
fan's result to its item: 43 tasks in the 102 published examples and templates
pair the two lists by position with `transpose`.

- **`${{ error }}` inside `on_error.recover:`**
  ([05 §The error a recovery reads](./spec/05-errors.md#the-error-a-recovery-reads-normative)):
  a local, as `item` and `index` are, holding the error the recovery repairs.
  Five members, always present: `code`, `category`, `message`, `details`
  (whole, `null` when none) and `transient`. It is the last attempt's error, and
  in a fan the iteration's own.
- **`tasks.X.items` on a `for_each` task**
  ([03 §Each item beside its result](./spec/03-dag.md#each-item-beside-its-result--tasksxitems)):
  one closed row per item, `{ item, output, error }`, at the position of
  `.output`, whether the item succeeded or was settled by `recover:` or
  `skip:`. A value edge: readable where `.output` is, `null` where it is.
- **Why two.** The first lets the author write the value that stands in (a
  partial answer, a source marked down); it exists for a task that does not fan
  out, and says nothing of an item that succeeded. The second gives a reader
  what `.output` leaves out, whatever value stands in.
- **`tasks.X.error` of a recovered task reads the error it repaired**
  ([05](./spec/05-errors.md#the-error-a-recovered-task-keeps-normative)). 04 said
  `null` while 17 already read it so on a resume. The edge is unchanged: a
  `with:` binding of `.error` still admits a failure or a skip only, so the
  read serves a `group` fold, `outputs:` and an `unwind` task.
- Considered and refused: `tasks.X.recovered_from`, a second name for what
  `.error` reads, with a list of errors to pair by index for a fan; and a
  `for_each:` option that collects `{ ok, output, error }`, which would give
  `.output` a second meaning and settle failures nobody wrote a recovery for
  ([08 H24](./spec/08-out-of-scope.md)).
- **A read below an error is total**: below `details`, and below an `error` that
  is `null` (`tasks.X.error`, a row's, a `group` record's), a missing field reads
  `null`. Neither a recovery nor a report fails because nothing did.
- **A recovered value is `null` or fits the shape its task declares**
  (`returns:`, `schema:`, `classify:` ·
  [09](./spec/09-types.md#typed-value-edges-normative)): a literal is judged at
  check, a rendered one at run, `NIKA-TYPE-101` otherwise. Of the 20 literals the
  published examples and templates write under a declared shape, 17 are `null`
  and 3 fit.
- **A projection is written as a name**
  ([04](./spec/04-variables.md#the-reference-boundary--where-tasks-may-appear)):
  `tasks.X[<expression>]`, and a task an expression computes, are `NIKA-VAR-020`.
- An error's `message` holds at most 4,096 bytes wherever it is read or
  journaled, masked before it is cut
  ([05 §Fields](./spec/05-errors.md#fields)).
- Check: `error` outside a recovery, a member it does not have, and the rows of
  a task that is no fan are `NIKA-VAR-001`; a path a row cannot have is
  `NIKA-VAR-003`; `${error.code}` inside `recover:` is `NIKA-VAR-005`. No new
  code. `extract: { items: … }` on a fan keeps its meaning.
- Authority ([10 §An error's text is untrusted](./spec/10-authority.md#an-errors-text-is-untrusted-normative)):
  `message` and `details` are untrusted through every door (`error`, a row,
  `tasks.X.error`, a `group` record, a child's output), whatever the task was.
  The code, the category and `transient` stay trusted. Each member of a row keeps
  its own label. Secrets are masked before any read. A closed workflow reads an
  error's code alone, through a `group` fold too. No published example, template
  or snippet changes verdict.
- Trace ([17](./spec/17-trace.md)): a repaired row carries its `error`
  (additive), a `parked` row its `category` and `details`, and a resume reads
  the recorded error, a fan repaired by `skip:` included. An item is never copied
  into the journal, and `details` past the line bound are held by length and
  digest.
- Linters: `one-obvious-way/014` (a recovered value says that it is one) and
  `/015` (`tasks.X.items` instead of `transpose`).
- The reference runner judges both reads (`conformance/recovered_core.py` and
  its selftest), and `conformance/trifecta_core.py` follows `group` folds, a
  task's own error, an item through a `with:` binding, a child's `outputs:`, the
  child composed, and a call whose child realizes an ingress. 66 static
  fixtures (`core/recover-error`, `core/fan-items`, `core/authority/139` to
  `167`, `core/variables/041` to `044`, `core/types/015` to `022`,
  `core/dag-topology/032` and `033`), 42 of them refused, and 17 runtime
  fixtures.
- Spec-ahead of every engine release, `tasks.X.error` excepted.

### Changed · `release-radar` remembers in its own state folder, with no gate (2026-12-17)

The example kept its last run in `out/release-radar.json`. Reading that file
was a private read, so the workflow held the three legs of the lethal
trifecta and paused at a human gate on every run.

- [`examples/release-radar.nika`](./examples/release-radar.nika) keeps its
  state in `./.nika/state/release-radar/entries.json`, the folder reserved to
  the workflow that carries its name. The workflow reads nothing else, so
  that read is no private read ([10 §The state folder](./spec/10-authority.md#the-state-folder-normative))
  and the gate goes. A command that still passes `--answer approve=true` is
  refused, since no task is named `approve`: drop the flag. The state of
  earlier runs, kept in `out/release-radar.json`, is not read, and copying it
  into the state folder does not carry it over: a state folder gives back only
  what a closed run wrote there. The first run reports every entry as new.
- The state write now waits for the read of the last state, which it could
  overtake before.

### Added · `nika:fetch` accepts statuses by class, and reports the certificate presented (2026-12-16)

A workflow that judges where a link leads wants every final answer as data,
and what the server presented to prove its name. `response.accept` took at
most 16 exact statuses, and the certificate of an answer reached no workflow.

- [stdlib §nika:fetch](./stdlib/builtins-v0.1.md#nikafetch), « Accepted
  classes »: an entry of `response.accept` is an exact status or one of the
  four strings `"2xx"`, `"3xx"`, `"4xx"` and `"5xx"`, still 1 to 16 entries.
  `["2xx", "3xx", "4xx", "5xx"]` accepts every final answer. Any other
  string is refused, `"1xx"` among them (an interim answer is never the
  final one), and so is an entry written twice or a status that a listed class
  already accepts. There is no range form. `"3xx"` never stops a redirect,
  nothing a class accepts is retried, and `details.accepted` names a class as
  written. The text publishes the JSON Schema of `response`.
- A received status outside `100..=599`, such as `999`, is processed as a 5xx
  (RFC 9110 §15): `"5xx"` accepts it, and it is as transient as a `500`,
  without `response` too.
- « The certificate presented »: `response: { accept, tls: true }` adds `tls`
  to the final answer and, with `redirects`, to every hop: `null` over `http`,
  else `{version, certificate}`, the certificate an object with exactly
  `issuer`, `subject`, `serial`, `not_before`, `not_after`, `san` and
  `fingerprint_sha256`. Names are lists of `{type, value}`, never one line of
  text; each list keeps at most 256 entries and 16 KiB, with
  `issuer_left_out`, `subject_left_out` and `san_left_out` counting the rest.
  A member out of the form of RFC 5280 is `null`. A failed handshake still
  fails `NIKA-BUILTIN-FETCH-001`, class `tls`, and then carries the
  certificate it received at `error.details.certificate`. All of it is
  untrusted evidence: it grants nothing, and a valid certificate is no verdict
  that a site is honest.
- No new error code. Without a class and without `tls: true`, nothing else
  changes.
- `stdlib/builtins/046` held `"4xx"` as its refused wildcard; the class is
  known now, so the fixture names `"40x"` and keeps its refusal.
- `conformance/certificate-corpus/` pairs the DER bytes of 35 certificates,
  none with a private key, with the object each reads as;
  `conformance/certificate_core.py` is the reference reader, and its selftest
  shows that the corpus refuses 43 broken readers.
- 22 static fixtures (`stdlib/fetch-accept`, `stdlib/fetch-tls`), 13 of them
  refused, and 10 transport contracts (`behavioral/fetch-response/019` to
  `028`); the nine valid ones fail on the reference runner before this change.
- Spec-ahead of every engine release
  ([nika-open/nika#2386](https://github.com/nika-open/nika/issues/2386) ·
  [nika-open/nika#2400](https://github.com/nika-open/nika/issues/2400)).

### Fixed · the reference runner asks no `tools` grant for a pure-compute builtin (2026-12-16)

[01 §permits](./spec/01-envelope.md#permits--optional--the-declared-capability-boundary)
has said since 2026-08-11 that a pure-compute builtin requires no `tools`
grant under any form of the block, and that an absent block and
`permits: {}` are the same declaration. The runner applied it to an absent
block only, and refused `nika:hash` under `permits: {}` with
`NIKA-SEC-004`.

- `conformance/deep_static.py`: `permits.tools` governs the tools that
  carry an effect, for an `invoke:` and for an agent's whitelist.
- 01 §permits says what the engine already judges of `nika:decide`: it is
  pure over an inline `bundle:` object. A `bundle:` string names a file,
  so the call takes its `tools` entry and its `fs.read` grant, and an
  agent that may call `nika:decide` takes the entry too.
- Nine fixtures, `core/authority/130` to `138`: four that pass without a
  grant, and five that keep refusing.
- Not covered: the composition judge still counts every invoked tool of a
  child as a `tools` effect ([14](./spec/14-composition.md)), and with no
  block at all a rendered bundle is left to the run, which refuses it.

### Added · `nika:url` reads the facts of an address (2026-12-16)

A workflow handed a link (a scanned code, a message, a page) had no way to
read what its address says before following it: `exаmple.com`, with a
Cyrillic `а`, and `example.com` look alike to a reader and to a model, and
a printed code that opens a call or an app store says so only through its
scheme.

- [stdlib §nika:url](./stdlib/builtins-v0.1.md#nikaurl--the-facts-of-an-address),
  a data builtin: `args: { url, compare_to? }`, closed. It parses `url`
  with the WHATWG URL Standard and reads every absolute URL the parser
  accepts, whatever its scheme (`mailto:`, `tel:`, `sms:`, `market://`,
  `intent://`, `file:` included). It returns a closed object: `scheme`,
  `special_scheme` (`http`, `https`, `ws`, `wss`, `ftp`, `file`), `host`
  as written (percent-decoded, UTS #46 mapped, so lowercase · an opaque
  host as the parser serializes it · `""` for the empty host · `null` with
  no host), `ascii_host` and `unicode_host` (UTS #46 non-transitional
  ToASCII and ToUnicode), `public_suffix` and `registrable_domain` (the
  Public Suffix List, ICANN and PRIVATE sections, `null` for an IP address,
  a host that is itself a public suffix, or a `file:` host), `ip_literal`
  (`v4` for every IPv4 form WHATWG reads, decimal, octal and hex included ·
  `v6`), `port` (`null` when absent or the default), `path_depth` (`null`
  for an opaque path), `has_userinfo` (the userinfo itself is never
  echoed), `mixed_scripts` (UTS #39 §5.1, label by label),
  `confusable_skeleton` (UTS #39 skeleton of the registrable domain),
  `shortener` and `closest`, and `versions`: the Public Suffix List's own
  `VERSION`, the `sha256:` of the engine's shortener list in its canonical
  text, and the Unicode version of its data.
- With no host, the empty host or an opaque host (`mailto:`, `tel:`,
  `file:///…`, `market://details`), exactly the host-derived members are
  `null`: `ascii_host`, `unicode_host`, `public_suffix`,
  `registrable_domain`, `ip_literal`, `mixed_scripts`,
  `confusable_skeleton`, `shortener` and `closest`. A bracketed host of
  any scheme is an IPv6 address, never an opaque host. No value is a
  verdict: `shortener: false` and `mixed_scripts: false` say only what they
  measure (`аррӏе.com`, all Cyrillic, is not mixed-script).
- `closest` names the `compare_to` entry (1 to 64 names) with the smallest
  unrestricted Damerau–Levenshtein distance between skeletons, a one-label
  entry against the label in front of the public suffix; among equal
  distances, the earliest entry.
- Pure compute: it contacts nothing, carries no effect and needs no grant
  ([01 §permits](./spec/01-envelope.md#permits--optional--the-declared-capability-boundary) ·
  [10](./spec/10-authority.md)); its result is untrusted, like every tool
  result. A closed workflow may
  invoke it ([10 §The state folder](./spec/10-authority.md#the-state-folder-normative)).
- `NIKA-BUILTIN-URL-001` (an address it cannot read: a string the WHATWG
  parser refuses, a value that is not a string, more than 8192 bytes) and
  `NIKA-BUILTIN-URL-002` (a `compare_to` that is not a list of 1 to 64
  names), both `validation_error`, not transient: at check for a literal,
  at run otherwise ([05](./spec/05-errors.md)). An unknown key or a missing
  `url` is `NIKA-BUILTIN-001`.
- 33 static fixtures (`stdlib/url`, 15 refused), a closed-workflow fixture
  (`core/authority/129`) and three runtime fixtures (`runtime/builtins/003`
  to `005`, the facts of eighteen addresses pinned); the reference runner
  judges the arguments (`conformance/url_core.py` and its selftest), and
  the 15 refused fixtures pass as valid before it does.
- Spec-ahead of every engine release
  ([nika-open/nika#2399](https://github.com/nika-open/nika/issues/2399)).

### Changed · a route can name the ones that take its place when it serves nothing (2026-12-16)

Until now `fallback:` admitted only `none`: a route that could not serve
failed its task, and a file that wanted a second application had no way to
say so.

- `fallback:`, in `run.access` or in a task's own `access:`, may be a list
  of 1 to 4 alternatives instead of `none`
  ([01 §run](./spec/01-envelope.md#runaccess--runreasoning--the-route-and-the-native-effort-normative),
  « Declared alternatives »). Each alternative is a closed mapping
  `{ via, protocol, service_tier, profile, model, reasoning }`, every value
  a literal. `via:` is required and never reads an input. `protocol:` is
  required unless a `profile:` fixes `acp`. An omitted `model:` is the task's
  model; an omitted `reasoning:` asks no effort. A list needs a `via:` and its
  protocol beside it, and every alternative states that same protocol: an
  alternative never turns an API call into an agent application's session,
  nor the reverse. An alternative equal to the selection, or to an earlier alternative, is
  refused, and so is a `fallback:` inside an alternative (`NIKA-PARSE` ·
  `validation_error`).
- An alternative takes over only when the route before it served nothing:
  it was refused before the task's first request on it (on a seat, before
  its prompt is sent); or, on an API route, its first request was refused
  before any content by an answer the route types as sign-in, billing or
  quota (a rate limit included), region, permission, a model it does not
  serve, or a service unavailable that dispatched nothing; or, on a seat,
  its first turn was answered as the route documents a turn not run. A
  status code alone never decides: an untyped 403 or 4xx, and a 503 that
  does not say nothing was dispatched, leave the outcome unknown. A refusal
  about the request's content never hands over, whatever its status. Never
  once the outcome is unknown or work began: a timeout, a lost session, any
  other server error, a seat's typed failure once its prompt was sent, a
  turn that emitted anything, an answer that fails `schema:`. The same work
  is never paid twice.
- `retry:` stays on the route in force, and the next route takes over once
  `retry:` allows no further attempt on it. The
  task's `timeout:` bounds all its routes together
  ([05 §Retry policy](./spec/05-errors.md#retry-policy)).
- At launch, a route of a list that cannot be admitted is reported and
  skipped while another can be admitted; a list with no admissible route
  refuses the run as before. `--access` is judged against the selection's
  own `via:`. An engine may skip, within one run, a route already refused for
  a reason that holds for the whole run. Check compares a list as written;
  once a `via:` that reads an input is rendered, an alternative equal to the
  rendered selection is never tried a second time, and the record names it
  skipped (`same_route`).
- Check judges every alternative as if it were the selection: `vision:`,
  `images.draw`, a decision model and the model's provider
  ([02](./spec/02-verbs.md)). Check shows the cost ceiling as the highest
  route's; cost caps behave as before.
- The task records each route it tried, in order, with a closed class for
  why it left it, and the route that served: `routes_tried` on its terminal
  frame ([17 §Routes tried](./spec/17-trace.md#routes-tried-additive)). The
  declared list, whole, is part of the task's identity for a resume.
- Sentences that said no alternative exists now say when one takes over:
  02 §Subscription harness access, the codes `NIKA-INFER-001` and
  `NIKA-TIMEOUT-001` in 05, and H8 in 08.
- What does not change: `fallback: none` and an omitted `fallback:` keep
  their meaning, and every file that was valid keeps its verdict. An
  alternative grants nothing beyond `permits:` and `tools:`. A child reads its
  own file. No new error code. An engine that predates this change refuses a
  list as a `fallback:` value outside `none`; it never ignores it.
- The schema adds `$defs/accessAlternative`, and `fallback` in
  `$defs/accessSelection` is `none` or a list of it.
- Fixtures: `core/envelope/103` to `122`, `core/verbs-shape/058` to `060`,
  `core/infer-classify/032`, `stdlib/providers/011`, and
  `runtime/access-harness/040` to `047` (judged by the contract test; the
  command adapter names them unsupported, since no engine record of the routes
  tried exists yet). Not covered yet, and declared as debt in the law: a
  hand-over after a first request (an API's typed refusal, a seat's turn not
  run), a moderation refusal, an answer that fails `schema:`, `classify:` or
  an `images:` law, a cost cap, and a resume across routes.

### Fixed · a literal string argument fits a child's closed choice that has it as a member (2026-12-16)

The reference judge typed a literal string argument as `string` before comparing it with
the child's input type under the assignable relation (14 law 2), and no closed choice
accepts `string`: `args: { seat: codex }` into `seat: { type: { enum: [codex, antigravity] } }`
was refused `NIKA-COMP-004`. A literal string is now typed as the closed choice of its one
value: it fits a choice that has it as a member, `nobody` is still refused, and a pattern
or a newtype judges it as before. The reference engine 0.128.0 accepts `codex` and refuses `nobody`
the same way (`nika check` on this pair). Fixtures
`deep/composition/022` and `023`.

### Changed · a model task selects its own route, and an input can pick one (2026-12-15)

This reverses, on purpose, the rule « one run, one route »: until now a run
had one access selection, written as literals, and no task could have its
own. A workflow where one application writes, a second paints and a third
looks at the result needed one file per application.

- `infer:` and `agent:` take `access:` and `reasoning:` beside `model:`, in
  the closed shapes of `run.access` and `run.reasoning`
  ([01 §run](./spec/01-envelope.md#runaccess--runreasoning--the-route-and-the-native-effort-normative),
  « A task's own route »). A task's `access:` replaces the run's whole: a key
  it leaves out is absent, never read from the run's. A task with its own
  `access:` and no `reasoning:` asks for no effort, since an effort is the
  native value of one route; `reasoning:` alone keeps the run's route. A task
  that declares neither keeps the run's selection, as before. Both keys stay
  unknown at the task's own level, beside the verb, and under `exec:` and
  `invoke:`.
- `via:`, for the run or for a task, may be exactly one
  `${{ inputs.<name> }}` whose input declares a closed choice
  (`type: { enum: [...] }`) of route ids and always has a value: it is
  `required: true`, or it carries a `default:`. The file still names every
  route a run can take, and check judges each one as if it were written
  there: a route that the file alone shows cannot carry the task is left out
  of the choice. Check lists every route of the choice as a destination, and
  the cost ceiling is the highest any of them can reach. The input is
  rendered once, before the first task, and the rendered route is what the
  record names and what a resume compares. Any other expression is refused (`NIKA-PARSE` · `validation_error`), and so is an
  input without a closed choice, one that offers a member that is not a route
  id, and an optional one without a `default:`. An input the file does not
  declare stays `NIKA-VAR-001`. Every other key of a selection stays a
  literal.
- A choice keeps one protocol. A `via:` that reads an input has its protocol
  fixed beside it, in the same block: a literal `protocol:`, or a `profile:`,
  which selects `acp`; without one it is refused (`NIKA-PARSE` ·
  `validation_error`). An agent application runs as the person who started
  the run and reaches what an inference API cannot, and a parent's `args:`
  can carry a task's result into a child's input: the choice stays among
  routes of one kind, and never turns an API call into an agent's session.
- « Before inference » is said for a run of several routes. At launch, before
  any task runs, the engine judges every selection that serves a task on
  what it can know without a session. What only a session reveals is refused
  before the first prompt of the task that uses it, so an earlier task may
  have run. A `run.access` that no task uses refuses nothing at launch.
- Said for the first time: a child workflow reads its own file's `access:`
  and `reasoning:`, never its parent's
  ([14 §The route of a child](./spec/14-composition.md#the-route-of-a-child-normative)).
- What a route can carry is judged on the task's route: `vision:` on its
  `protocol:`, `images.draw` on its `via:`
  ([02](./spec/02-verbs.md), `NIKA-INFER-006`), whatever the run declares.
- What does not change: `fallback: none` is still the only value. A selection
  adds nothing to `permits:` or to a task's `tools:`; the tools a seat brings
  of its own stay outside them, as
  [10 §The credited gate](./spec/10-authority.md#the-credited-gate-normative)
  says. No new error code. A file that was valid keeps its meaning. An engine
  that predates this change refuses the new keys and a `via:` that reads an
  input; it never ignores them.
- The schema holds each shape once (`$defs/accessSelection` ·
  `$defs/reasoningSelection`), for the run and for both verbs. A reader that
  followed `properties/run/properties/access` inline now follows a `$ref`.
- Fixtures: `core/envelope/076` to `102`, `core/verbs-shape/051` to `057` and
  `deep/composition/021`.
  `050` stays refused, as the key beside the verb, and `061` and `071` stay
  refused: a tier and a profile belong to a selection. Their notes give the
  new reason. The reference judge is `conformance/access_core.py`.
- Runtime fixtures: `runtime/access-harness/038`, two tasks of one run on two
  routes, and `039`, a route the caller picks over the declared default. The
  access adapter and the contract test judge each task on its own selection.
  A fixture still holds one receipt and the configuration of the run's first
  ACP prompt. LAW-CONF-0501 lists the cases that still have no fixture.

### Added · the decision provider `typesafe` (2026-12-15)

- [stdlib/providers §`typesafe`](./stdlib/providers-v0.1.md#typesafe): a
  named cloud prefix whose interface is `decision`. Its models answer
  `infer:` with `classify:` and nothing else (`NIKA-INFER-008` elsewhere),
  and a model of the prefix the catalog does not list takes the same
  interface;
  the prefix is one seat for the classification, never its owner, and the
  same `classify:` runs unchanged on every generative provider.
- Models `typesafe/jev-1.14.0` and `typesafe/jev-1.13.0`; as for any
  provider, an exact version is recommended. A call is priced by its input
  tokens at the vendor's published rate, the output free, so its ceiling is
  the request limit in force (the catalog's, or the larger one an engine
  option sets) times the input rate; a request
  holds 64k tokens, one question 32k, and the vendor's long-context option
  is an engine option, not a language field. The credential is
  `TYPESAFE_API_KEY`.
- `canon.yaml` counts one more provider; the common contract and the
  provider-parity guarantee now read « every generative provider »,
  `classify:` running on all of them.
- Fixtures `stdlib/providers/008` to `010`; 008 and 010 fail on the runner
  before the prefix is registered, and 009 (an unlisted version, refused
  without `classify:`) fails without the provider-interface rule.

### Added · `infer:` classifies with any model, and a decision model answers natively (2026-12-15)

- [02 §Classification](./spec/02-verbs.md#classification--classify-normative):
  `infer:` gains `classify: { options, none?, min_confidence? }`. The answer
  is `{ choice, probabilities, confidence }`: `choice` one offered key (the
  task's own, then `none`, « none of the options fits », unless
  `none: false`), `probabilities` and `confidence` the numbers the model
  reported, or `null` when it reports none. The engine never makes up a
  number, and validates the answer against the options offered
  (`NIKA-INFER-002` widened). The classification is a fact; acting on it
  stays `when:`, `nika:jq` or `nika:decide` over basis points a `nika:jq`
  derives
  ([11 §One obvious way](./spec/11-decision.md#one-obvious-way-normative-for-linters)).
  The answer is model output, untrusted whenever an untrusted value reaches
  the prompt or a criterion, and a secret in a criterion is `NIKA-SEC-006`
  like one in the prompt.
- `options` holds 1 to 32 entries when `none` is offered (one option
  against `none` asks « is this about X? »), 2 to 32 under `none: false`,
  keys on the task-id pattern and never `none`, criteria non-empty strings
  that may interpolate; one whole `${{ }}` is judged again at run before
  any provider call. `none` and `min_confidence` (`0 < x ≤ 1`) are
  literals; the shape is closed and a present `null` is refused. `schema:` beside it is refused at parse, and
  `returns:` beside it is `NIKA-TYPE-003` (widened).
- Any model answers: a **decision model** through its choice interface, a
  generative one through a closed JSON Schema over the keys, answering
  `choice` alone with `probabilities` and `confidence` `null`. A model's
  interface (`generative` or `decision`) is a fact of the implementation's
  catalog, and a model the catalog does not list takes its provider's when
  every model the catalog lists for that provider shares one interface
  ([stdlib/providers §Model interfaces](./stdlib/providers-v0.1.md#model-interfaces--generative-and-decision));
  `mock/decision` is the test decision model, and `mock/echo` answers a
  classification with `null` numbers.
- New codes: `NIKA-INFER-007` (`validation_error`, not transient), a
  confidence below `min_confidence` or `null` under it, the answer at
  `error.details.classification`, so `on_error:` or a `failure` edge takes
  over; `NIKA-INFER-008` (`validation_error`, not transient), a
  classification that cannot be asked as written: a decision model on an
  `infer:` without `classify:` or on an `agent:`, a decision model beside
  `temperature:`, `thinking:` or `vision:`, or options that break the law
  once rendered or read through a constant.
- A classification is priced from its model's sourced rate: by its tokens,
  on a model whose output is free with a ceiling of the request limit in
  force (the catalog's, or the larger one an engine option sets) times the
  input rate (never `max_tokens` times a rate), at
  a price per call where the catalog sources one, `unpriced` without a rate;
  a price per call needs no token report. [17](./spec/17-trace.md#classification-records-additive)
  gains the additive kind `infer_classified`: the offered keys, a digest of
  the criteria, the answer, where its numbers came from, and the floor with
  its verdict.
- Fixtures `core/infer-classify/001` to `031` (8 valid, 23 refused), judged
  by the new `conformance/classify_core.py` and its selftest; each refused
  one fails on the runner without its check, and the single-option case
  (025) fails before options admitted one entry beside `none`.
  `conformance/envelope/secrets-leak-classify-criterion.nika` witnesses the
  criterion as a secret sink for an engine check.

### Added · `nika:fetch` says why a request failed (2026-12-15)

- [stdlib §nika:fetch](./stdlib/builtins-v0.1.md#nikafetch): an engine
  MUST set `error.details.failure` on every `NIKA-BUILTIN-FETCH-001` that
  follows a request attempt, one word of a closed set it chooses from what
  it observed: `status`, `timeout`, `dns`, `connect`, `tls`, `too_large`,
  `loop`, `limit`, `extract` or `other`. A timeout, a refused connection
  and a redirect loop no longer read alike. The code and the security codes
  are unchanged; `transient` is unchanged except that `loop` and `limit`
  are not transient with or without `redirects`; a loop is detected with or
  without `redirects`; the engine's
  own judgments are never widened, and a transport class may widen to
  `connect` (from `tls`) or `other`. A policy refused before any request
  carries none, and a task whose own `timeout:` expires settles
  `NIKA-TIMEOUT-001`.
- The fetch observation contract adds `failure` to the error it observes,
  and its cases name the class each fault yields
  (`stdlib/behavioral/fetch-response`).

### Added · `nika:fetch` reads response headers and the links they announce (2026-12-14)

- [stdlib §nika:fetch](./stdlib/builtins-v0.1.md#nikafetch): `response:
  { accept, headers: true }` adds to the final answer its `headers`, a list
  of `{name, value}` in the order received, names lowercase, a repeated
  header kept as separate entries, and its `links`, the RFC 8288 links its
  `Link` fields announce, each `{href, rel, anchor, type, hreflang, title,
  params}`, `href` and `anchor` resolved against the answer's URL without
  userinfo, query or fragment. Beside `redirects:`, every hop carries its
  own. Without `headers: true` the output is unchanged.
- The value of a credential header reads `"[redacted]"` (an engine MUST
  redact `set-cookie`, `set-cookie2`, `authorization`,
  `proxy-authorization`, `www-authenticate`, `cookie` and `cookie2`, and
  MAY redact more). One answer keeps at most 64 headers and 16 KiB, with
  `headers_left_out` counting the rest, and at most 64 links. `headers` is
  a boolean, `false` when absent: any other literal is refused at check, a
  templated one is judged again before the request, and `response` still
  requires `accept`.
- Fixtures `stdlib/fetch-headers/001` to `009`; four of them fail on the
  runner before this change. `stdlib/builtins/034` now names `cookies` as
  its unknown response key, since `headers` is a known one.

### Added · `exec.ok_exit` names the exits that succeed, in every capture mode (2026-12-13)

- [02 §exec](./spec/02-verbs.md#exec--shell-command): `ok_exit:
  [0, 1]` settles the listed exit codes as success and fails any other
  `NIKA-EXEC-001`, in every capture mode, `capture: structured` included.
  Keeping stdout, stderr and the code while still stopping on a failure is
  one field, no longer a `nika:jq` and a `nika:assert` after every call; a
  `grep` or a `git diff --quiet` that exits 1 is a success where it says so.
  Absent, nothing changes.
- Fixtures `core/errors/010` to `014`; 010 and 011 pass only with this change.

### Added · a fan can space its items and bound itself in time (2026-12-13)

- [03 §for_each.min_interval](./spec/03-dag.md#for_eachmin_interval--optional--space-the-starts-of-the-items):
  each item starts at least that long after the one that started before it,
  whatever `max_parallel` admits. An item that waits has not started: a batch
  that stops meanwhile records it `never_started`. A polite crawl no longer
  needs a child workflow that waits.
- [03 §for_each.deadline](./spec/03-dag.md#for_eachdeadline--optional--bound-the-whole-fan-in-time):
  the whole fan's time bound, from its start. When it passes no item starts,
  the running ones are `cancelled`, the settled ones keep their outcome, and
  the task fails `NIKA-TIMEOUT-001`, never retryable (a downstream task
  reads it through its `after:` edge). `timeout:` still bounds each
  iteration, which the schema now says too.
- Fixtures `core/dag-topology/029` to `031`.

### Added · `nika:fetch` shows where a link leads, hop by hop (2026-12-13)

- [stdlib §nika:fetch](./stdlib/builtins-v0.1.md#nikafetch): `redirects:
  { follow?, max? }` reports every answer of the redirect chain as `hops`,
  the final one last: the URL it came from with its query string (no
  userinfo, no fragment), the status, `Location` and `Content-Type` as the
  server wrote them, and the time to the answer's head. It opts into the
  `{status_code, url, body}` shape the way `response:` does; without it the
  output is unchanged. Every hop is judged by the permits and the SSRF floor.
- `follow: false` makes the first answer the final one (a 3xx is data when
  `response.accept` lists it); `max` sets how many redirects the call
  follows, `0..=20`. A loop and a chain past `max` are told apart, both
  `NIKA-BUILTIN-FETCH-001`, with their hops at `error.details.redirects`.
- Fixtures `stdlib/fetch-redirects/001` to `010`; six of them fail on the
  runner before this change.

### Changed · check judges the paths of a `for_each` over known values (2026-12-12)

- [10 §The values check can judge](./spec/10-authority.md#the-values-check-can-judge-normative)
  is the one definition of the paths `nika check` judges against
  `permits.fs`, in exactly three forms: a literal, a whole bare
  `${{ const.<name> }}` string, and now the whole bare `${{ item }}` as a
  builtin's target argument, in a `for_each` task whose collection is known
  before the run (a literal list of literals and bare const strings, or a
  bare const array of strings with no `${{`). Each element is judged as a
  literal path is: `NIKA-SEC-004` outside a declared block, `NIKA-AUTH-006`
  under an absent one. A `when:` cannot read `item`, so whenever the task
  runs its paths are those elements.
- The section names each target argument: the `path` of `nika:read`,
  `nika:grep`, `nika:write`, `nika:remove_file` and `nika:edit`, the folder
  a `nika:glob` `pattern` walks, the `out` of `nika:chart`, `nika:image_fx`
  and `nika:image_compose`, and the `output_dir` of `nika:image_generate`
  and `nika:tts_generate`. `nika:decide`'s `bundle` is judged at check only
  as a literal: a `bundle` of any other form, a whole const included, is
  left to the run. The `.vl.json` file `nika:chart` writes beside its `out`
  under `compile_to: vega_lite` (the `out` path with every trailing `.svg`
  removed) rides `permits.fs.write` as `out` does: judged at check in the
  same forms, beside each known element and beside an `out` that is one
  whole bare const, and at run before the file is written.
- `${{ item }}` stays the run's in every other place a file is named: a file
  a media tool reads (an `inputs:` element of `nika:image_compose`
  included), a `nika:fetch` file part, `nika:decide`'s `bundle`, a
  `vision:` file and an `images.save` path. So do an `inputs.*` collection,
  an element of another form, `item.<field>`, text around `${{ item }}`, a
  `with:` binding of the item and a collection longer than `max_items:`.
- A workflow that passed check before can now be refused. A fan over a known
  list with one element outside the grant used to pass check and meet the
  boundary at run; it is now refused at check, even when the task recovers
  a failed iteration (`on_error:`) or runs behind a `when:`, as the same
  task naming that file as a literal is.
- [02 §Vision inputs](./spec/02-verbs.md#vision-inputs--vision-normative),
  [02 §Reference images](./spec/02-verbs.md#reference-images--vision-normative),
  [02 §Harness images](./spec/02-verbs.md#harness-images--images-normative),
  [10 §The effect vocabulary](./spec/10-authority.md#the-effect-vocabulary-normative--closed)
  and [stdlib §nika:image_compose](./stdlib/builtins-v0.1.md#nikaimage_compose--deterministic-image-composition-media-graduate-5)
  point to it instead of restating it, and
  [stdlib §File builtins](./stdlib/builtins-v0.1.md#file-builtins) and
  [stdlib §nika:chart](./stdlib/builtins-v0.1.md#nikachart--deterministic-chart-artifacts-media-graduate-4)
  name it. The effect vocabulary no longer says a catalog entry declares its
  target argument: the section names it. `nika:image_compose`'s inputs are
  judged in the first two forms and its `out:` in all three.
- [10 §The permit-parameterization taint](./spec/10-authority.md#the-permit-parameterization-taint-normative)
  says that a value reaching an argument through `item` or a `with:` binding
  defers to the run's re-gate, even when the `inputs.*` value it carries has
  a default: the re-gate resolves only an `inputs.*` reference written in
  the argument itself.
- The reference oracle now also judges the targets of `nika:grep`,
  `nika:glob`, `nika:chart` (its `.vl.json` included), `nika:image_fx`,
  `nika:image_generate` and `nika:tts_generate` in the three forms, the read
  side of `nika:edit`, a literal `nika:decide` `bundle`, and a `nika:glob`
  `pattern` under an absent block. A `${{ item }}` followed by a line break
  stays the run's there too.
- Fixtures `core/authority/123` to `128`.

### Added · `nika:hash` hashes the bytes a value carries, and names its algorithm (2026-12-12)

- [stdlib §nika:hash](./stdlib/builtins-v0.1.md#nikahash):
  `content_encoding: base64 | hex` digests the decoded bytes, so the value
  of a binary read (`{bytes_base64, len}`, its `len` checked) gives the
  digest `shasum -a 256` prints for the file. Without it nothing changes.
  A string that does not decode is `NIKA-BUILTIN-HASH-001`.
- `algo: sha384` joins the set, and `encoding: sri` (`<algo>-<base64>`,
  W3C Subresource Integrity: sha256 · sha384 · sha512) and `encoding: oci`
  (`<algo>:<hex>`, OCI image-spec: sha256 · sha512 · blake3) give digests
  that name their algorithm. A pair a form does not define is refused.
- Fixtures `stdlib/hash/023` to `036` and `runtime/builtins/001`, `002`.

### Changed · a project whose root is or lies in a state folder holds every path in it (2026-12-11)

- [10 §The state folder](./spec/10-authority.md#the-state-folder-normative):
  at run, the judgment takes the whole path, from the root of the file
  system. In a project whose root is or lies in a state folder, every path
  under that root, the workflow's own folder included, is in that folder,
  which is never its own.

### Changed · a failed re-evaluation of a recovered task journals its mark (2026-12-11)

- [17 §A recovered task on resume](./spec/17-trace.md#a-recovered-task-on-resume-normative):
  where the evaluation of a recovered task's `recover:` fails on resume, no
  `task_recovered` precedes its `task_failed`, which journals the mark with
  no value: `reevaluated: true`, the recorded `recovered_from`, `def_hash`,
  `def_hash_core` and `input_hash`, and a `for_each` task's recorded `items`
  rows. A resume of that leg judges the task by the same section. A failure
  under a declared compatibility carries the same fields without
  `reevaluated`, and a later resume evaluates its `recover:` only where its
  `on_error` recovers the recorded `code`. The scope and conformance item 8
  name the failed re-evaluation.

### Changed · standing consent names what a record with agents cannot bind (2026-12-09)

- [10 §The two judges that remain](./spec/10-authority.md#the-two-judges-that-remain)
  (b) says what the inventory never holds: anything outside the project
  root, a symbolic link, a special file, what a hidden folder below the root
  holds unless the read reach starts inside it, and the engine's own folders
  `.nika/` and `~/.nika` whatever the reach. A read of a file the inventory
  does not hold never passes on the record. (c) leaves the granting run's
  own files out with each folder that holds one.
- (l) offers agents only where every secret the workflow or a child it
  calls declares, and every connection credential the run binds, comes from
  the environment, and never for a workflow with any task that runs on a
  seat. A record that admits agents does not apply to a run that fails either
  condition, judged on the run at hand.
- [17](./spec/17-trace.md) names the opening frame's `standing_env`: the
  names of the environment values a record that admits agents would bind,
  written only when the run can name them all.
- The standing consent contract gains a `reach` premise, and case
  `approval/024-standing-wide-read-reach-reuses` pins a record that applies
  with the read reach `./**`.

### Added · a closed workflow keeps its own state between runs (2026-12-09)

- [10 §The state folder](./spec/10-authority.md#the-state-folder-normative) is
  new. A workflow may keep what it fetched for its next run in
  `.nika/state/<name>/`, its `nika:` name. Only a closed workflow names that
  folder: its only read grants are its own state folder, it declares no
  `inputs:`, uses no connection, `exec:`, `mcp:` tool, `agent:` task, child
  workflow or file read into a prompt, invokes only a closed list of
  built-ins (`nika:edit`, and a `nika:write` with `overwrite: false`, only
  inside its own folder) and `infer:`, lets a
  secret reach only a `nika:notify` leaf, names no loopback host and reads
  no task error but its `.error.code`. In such a workflow a read of its own
  state folder is not a private read for `NIKA-SEC-009`. A workflow that
  names its state folder is never called as a child workflow.
- A `.nika/state` folder is reserved at any depth. A wide glob never reaches
  it, the workflow's own entry matches byte for byte, a path that matches
  `.nika/state` under full Unicode case folding is reserved, and at run
  paths are judged by file identity. Program confinement and the folder a stdio MCP server gets leave
  it out.
- At run, the engine keeps the digest of every file a closed run wrote there
  and refuses to read bytes it does not hold. A resumed run never writes a
  state folder. The run refuses, at admission, a call to a child that names
  its state folder and resolves only at run, and, before the seat starts, an
  `infer:` on a seat not established to load no instructions of the
  operator's own.
- [05](./spec/05-errors.md) adds `NIKA-AUTH-013`, and the private-read leg of
  `NIKA-SEC-009` excepts a closed workflow's own state folder.
  [01](./spec/01-envelope.md) says the folder is reserved.

### Changed · engine 0.127.0 is the current release (2026-12-09)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line, the
  pre-commit hook example and 00 §Pre-1.0 stability contract name engine
  0.127.0, which embeds this spec at `cf296b9`, and say where the project
  stands: 0.127 is the current release line, and 0.126.x is the previous
  one. 00 gains a dated amendment and keeps the 2026-12-03 one as
  history, and the README's family table says the frozen editor
  extension is not qualified with 0.127. The README's pin example reads
  engine v0.127.0, and its first two commands print `cf296b9`.
- The release keeps machine protocol 2. Its `SPEC_PIN` moves from
  `93188b7` to `cf296b9`. It embeds every entry from the one after the
  next down to the 0.126.1 record, and the entry on the gated examples'
  effects (2026-12-08): remote MCP servers over Streamable HTTP, project
  connections, what an MCP call costs and what its record says, the
  reference images an agent on a seat looks at and the image tool the
  engine serves it, an agent application's own profile, each `for_each`
  item's own seat evidence, standing consent and the `world_changed`
  cause, and the fixes of those days. The next entry, a standing consent
  record that may admit the runs an agent starts, landed after `cf296b9`
  and is not embedded. With 0.127.0, a workflow calls remote MCP
  servers, an `agent:` task runs on Google Antigravity, and a person can
  keep the yes typed at a gate for later runs of the unchanged workflow;
  the engine is under Apache-2.0 from this release.
- `timeline/timeline.yaml` gains `current-release-line-0-127` and
  `release-0-127-0` (published `2026-12-09T17:10:36Z` as release
  `475532900`, from engine commit `39f48250e`), proved live by
  `timeline/verify.py`. The timeline README names
  `current-release-line-0-127` as the entry that opened the current line.
- `CONFORMANT_IMPLEMENTATIONS.md` gains a 0.127.0 row, measured at
  `cf296b9` with the released macOS arm64 binary. Two runs from fresh
  checkouts gave identical verdicts. The static sweep gives 507/515: the
  eight reds of 0.126.1, with their codes, and the 55 fixtures added
  since `93188b7` all pass. The runtime differential gives 154 agree and
  10 diverge of 223 fixtures, 59 UNSUPPORTED: the ten divergences of
  0.126.1 remain with their results, and of the 34 fixtures added since
  `93188b7`, 21 agree and 13 are UNSUPPORTED. The lints differential
  keeps 7/7. `run.sh` judges 152 files, 36 more than at `93188b7`, and
  gives 138 PASS, 10 DRIFT, 0 DIVERGENT and 4 BUG: the 36 connection
  cases pass, and the four BUGs are those of 0.126.1.

### Added · a standing consent record may admit the runs an agent starts (2026-12-09)

- A standing consent record until now applied only in a run the operator
  starts ([10 §The two judges that remain](./spec/10-authority.md#the-two-judges-that-remain)).
  The offer to keep a yes now names two ways to keep it: for the operator's
  runs, or for those and the command runs an agent starts on the operator's
  machine. Declining stays the default, and the card says that only a
  person answers it.
- A record that admits agents carries a number of runs, 1 to 100, 20 by
  default, and lets through at most that many counted runs in any 24
  hours; a beat fired by its schedule is not counted. The count is kept
  in the operator's copy and written before the gate passes; at the
  limit, a gate of a run the operator or an agent starts asks again. The
  record also binds a keyed digest of each environment value the run can
  read or pass on. Agents are not offered for a workflow with an `agent:`
  task on a seat, nor for one that launches programs the engine cannot
  confine to its declared folders, nor where the granting run wrote a file
  the run can read again.
- The engine reads who started a run from the declarations agent hosts
  make in the environment, and publishes their names: a beat, the
  operator, an agent, or neither (an application on a seat, a
  continuous-integration run). A record never applies to a run read as
  neither. A beat fired on request at a chosen slot is no longer a run a
  record applies to.
- An engine that offers standing consent refuses, before it starts, any
  run whose environment file sets or clears an agent host's declaration,
  whether or not a record could apply.
- Text the workflow supplies is shown on the card as data, escaped and set
  apart, and the record names how the person's yes was proved.
- [17](./spec/17-trace.md) adds `started_by`, and `runs_used` and
  `runs_limit` for a record that admits agents, to `consent_reused`.

### Fixed · the trifecta oracle reads a tools grant by the ids it can match (2026-12-07)

- The reference oracle of `NIKA-SEC-009` reads a `permits.tools` grant as
  granting untrusted ingress when one of the ids its glob can match, read as
  02 §tool whitelist glob semantics says, is `nika:fetch` or an `mcp:` tool,
  wherever the grant's stars sit: `*:*/*` and `m*:*/*` match the `mcp:` tools
  as `mcp:<server>/*` does. The bare `*` grants every tool. A new core
  fixture, `authority/073-grant-star-before-colon-mcp-trifecta-refused`,
  holds it.

### Fixed · `NIKA-INFER-003` has one row in 05 (2026-12-07)

- The code table of 05 listed `NIKA-INFER-003` twice, in two wordings of
  the same condition: the row added with the usage-absence gate on
  2026-07-30, and a second one from the commit that brought the code into
  the diagnostics registry the same day. The second row is removed. The
  registry entry was always single, and the code's meaning, category and
  transient flag are unchanged. The prose-to-registry parity check reads
  the table by code, so it did not see the repeat.

### Fixed · the lock section names no `nika lock` command (2026-12-07)

- 15 §`nika.lock` said the lock is generated by `nika lock`. No such
  command exists: engine 0.125.2 answers `nika lock` with
  `error: unrecognized subcommand 'lock'`, no flag of its other verbs
  writes a lock, and its receipts record the lock digest as unrecorded.
  The sentence keeps its law (the lock is generated, never authored, and
  its own hash catches a hand edit) and says that this specification
  names no command that writes it.

### Added · a run stops on a changed world: the `world_changed` cause (2026-12-07)

- [13 §The transition table](./spec/13-outcomes.md#the-transition-table-normative--the-one-source-is-canonyaml)
  gains one row, `cancelled` · `world_changed`, and `canon.yaml`'s
  `outcome_transitions` the same cause: a gate passed on a standing consent
  record, and a read after it found the world the record bound changed
  (`NIKA-SEC-010` `approval.world_changed`). A task that had not started
  settles this cause rather than `upstream`. After that read no task, attempt,
  fan-out item or unwind starts and every builtin call is refused; in-flight
  work completes and is counted, except an MCP call under way, which is
  stopped and named in `stopped_calls`. A started task whose verb that read or
  the stop refused, or the stop stopped, settles `failure` · `verb_error` with
  that code, and
  `on_error` and `retry:` do not apply to it. The payload is the class's own
  (`reason`).
- [10 §The two judges that remain](./spec/10-authority.md#the-two-judges-that-remain)
  (b) names the cause, and counts a held file the run can no longer read
  among the differences that stop the run.
- Corpus: the outcome core's self-test admits the new row; the table's row
  count rises to eleven. One declared case, `runtime/approval/018`, under the
  standing consent door (`standing-consent-v1`, which admits it as
  `read-file-after-gate`): a held file replaced after the gate passed on the
  record stops the run; the reading task fails with `NIKA-SEC-010`, the write
  waiting on it and the unwind of the reading task settle `cancelled` ·
  `world_changed`, and no unwind starts. It is `DECLARED-UNQUALIFIED` like
  `008` to `017`.

### Changed · `unwind` starts nothing once a changed world stops the run (2026-12-07)

- [03 §What `unwind` guarantees](./spec/03-dag.md#what-unwind-guarantees-normative--closed-at-v1)
  amends its first guarantee, closed at v1, with one exception: once a run
  stops because a read after a gate passed on a standing consent record found
  the world the record bound changed, it starts no unwind, since any effect
  would act on a world the record no longer vouches for. An unwind already
  running continues, its builtins refused. Each unwind task the exception
  keeps from starting, for a producer that started, settles `cancelled` ·
  `world_changed`, so its terminal record names it and a person can clean up
  by hand. The engine still MAY skip only if the process dies, and MUST NOT
  start an unwind under this exception.

### Added · what the record of an MCP call says (2026-12-07)

- [02 §The cost of an MCP call](./spec/02-verbs.md#the-cost-of-an-mcp-call-normative)
  names the frame fields of a call's spend. The terminal frame of an
  `invoke:` task that calls an `mcp:` tool carries `cost_usd` for a call
  that reads priced (its price per call times the requests sent) and
  `cost_usd: 0` for one declared free, each with `cost_basis:
  catalog_price_x_calls`, `cost_as_of` (the date the price was read) and
  `mcp_catalog` (the catalog entry the server is bound to). A local call
  carries `cost_unpriced: local_tool` and an unpriced one
  `cost_unpriced: missing_catalog_price`, with no figure and no marker,
  and a call refused before its request carries no spend field. The
  fields ride the frame beside its `output`, never read from it.
  `cost_by_source` keys the spend by the call's tool. An `agent:` loop's
  priced calls join its task's spend, and its local or unpriced calls
  leave that spend unpriced; its frame carries none of the three markers.
  The stdlib's `cost_basis` paragraph names the basis.
- Under a cost cap, a call that reads priced is refused before its request
  when the cap cannot admit its price, as a draw is; each request, a
  retried one included, is judged before it is sent. A literal `invoke:` is
  not sent: the task fails with a `budget_error` and the run stops as when
  its spend reaches the cap. An `agent:` loop's call fails the task with
  `NIKA-AGENT-008`, never fed back to the model.
  02's termination outcomes, 05's `NIKA-AGENT-008` and `budget_error` rows,
  07's admission rule and 13's `cancelled` (`budget`) row name it.

### Added · standing consent, the one exception to fresh consent (2026-12-06)

- [10 §The two judges that remain](./spec/10-authority.md#the-two-judges-that-remain)
  said that a decided approval ticket is single-use for its run and that
  nothing substitutes for fresh consent. It now names one exception: a
  person may let an affirmative decision stand for later runs of the
  unchanged workflow, as a standing consent record. A later run mints its
  own ticket and takes its decision from the record. No ticket crosses a
  run, and every refusal of clause (2) reads as before.
- The exception holds under eleven clauses, for confirm-mode gates only:
  a separate act of a person, kept from an affirmative decision a person
  took at that gate (never one taken from a record, a `default:`, an
  agent's answer or input typed before the offer), after a card showing
  the step, the level, the expiry, the ceiling and what is not covered;
  the step, the content hash and a world hash, any difference re-prompting,
  the workflow bound by at least its semantic hash, each model's endpoint
  included, the files `permits.fs.read` can reach inventoried, and a read
  that differs once the gate has passed refused; a list of what the record
  does not cover, secret values included, the granting run's own written
  files the only ones left out of the inventory; an expiry, 31 days by
  default, never removed nor set past 31 days from *writes outside the
  project* up; a `permits:` block and one of five ordered effect levels,
  the highest the block reaches, each mapped; a finite cost ceiling per
  run, the lowest one where several records apply; one copy with the
  project and one with the operator, valid only where they agree in every
  field; gates the lethal-trifecta law requires; two event kinds as the
  attestation, `approval_decided` with its source named `standing` and
  `consent_reused`, and a receipt that says nobody was asked; revocation
  from the next gate that would read the record, carried by the operator's
  copy; and a fresh run the operator starts directly as the only place a
  record applies, never a resumed leg or a run started on someone else's
  request. A gate passed on a record counts among the five approvals of a
  run. The chapter also says what the exception does not claim, the reach
  of its two copies included. Chapter 17's kind vocabulary is unchanged: it
  gains both kinds when a reference engine emits them.
- An engine may offer standing consent and is not required to. Without a
  record the law is unchanged, save one field: every `approval_decided`
  names its decision's `source` in the list of clause (4). No diagnostic
  code is added.
- The reference engine does not implement standing consent. The law is
  specified ahead of it.
- Corpus: ten declared cases, `runtime/approval/008` to `017`, under a
  fifth observation door (`expected-consent.json` · `standing-consent-v1`):
  reuse on an unchanged world; a re-prompt with no gated effect after a
  change of the workflow's meaning, of `permits:`, of the resolved model,
  of an input or of a read file, on an expired record, on a project copy
  without the operator's copy and on a revoked record; and an explicit
  refusal that decides over a record that applies. They are
  `DECLARED-UNQUALIFIED`: the runner validates each contract and reports
  `UNSUPPORTED` before any engine command, as it does for approval
  sessions, and no case counts as an agreement until a command adapter
  observes it.

### Fixed · the draw provider pattern is read strictly (2026-12-06)

- `scripts/trace_media.py` raises a `ValueError` naming the schema node
  (`schemas/workflow.schema.json#/$defs/agent/.../model/pattern`) when the `images.draw` model
  pattern is absent or has another shape than `^(<provider>|...)/`, instead of reading no
  provider and refusing every drawn image without saying why.
- The bare-python test refuses `yaml` outright and holds the providers it reads equal to
  `canon/model-providers.yaml`; a new test holds the refusal of each other shape.

### Fixed · the draw trace fixtures replay on a bare python3 (2026-12-06)

- The reference trace reader (`scripts/trace_media.py`) reads the providers a drawn image's
  model may name from the workflow schema's `images.draw` model pattern, the projection of
  `canon/model-providers.yaml` that `scripts/canon-projectors.py --check` holds equal to it: the
  reader and its trace judges need the standard library alone, as an engine's trace
  conformance test runs them.
- The frames of `conformance/tests/runtime/trace/039`–`045` carry ids of the UUID text form
  (12 hexadecimal digits in the last group); their chain links, `trace_sha256` and verify
  digests are recomputed. A reader that keys frames by id no longer drops them.
- `scripts/test_runtime_differential.py` runs the reader and its media and tool-call judges
  over every trace fixture on a python with no site-packages, holds the reader's provider list
  equal to the canon list, and holds every trace fixture frame id to the UUID text form.

### Changed · an image tool the engine serves a seat (2026-12-05)

- 02 §Harness images adds `images: { draw: { model, max } }` on an
  `agent:` task. The `claude-code` seat, which brings no image tool of its
  own, can draw through the engine: on each attempt the engine serves the
  session one MCP server, named `nika_draw_` and 16 hexadecimal digits
  drawn for that attempt, with one tool, `draw_image { prompt, size?,
  references? }`, named in `session/new` as one loopback HTTP server
  reached with a bearer fresh on each attempt, which no frame, event or
  diagnostic carries. A seat that does not advertise
  `mcpCapabilities.http`, or answers that `session/new` with an error,
  fails the task `NIKA-INFER-001` before the first prompt.
- An ask is about the engine's tool exactly when its `toolCall` carries
  `_meta.claudeCode.mcpServer.name` equal to the attempt's server name and
  `_meta.claudeCode.toolName` equal to `mcp__<name>__draw_image`; any
  other ask is unchanged. The engine answers such an ask `allow_once` and
  writes its decision as a `permit_checked` frame (`plane: tool`,
  `gate: nika:image_generate`, `decision: allow`, a `why` naming
  `images.draw`, with no path or prompt), carrying the task's `attempt`,
  its `iteration` inside a `for_each` item and the ask's `tool_call_id`
  when the ask named one; the seat's row with `asked: true` joins it (17).
- Each call is the engine's own call of `nika:image_generate`, once on the
  declared model, `edit` mode when it names references, its `prompt` sent
  as written. stdlib §image_generate describes that call: no
  `output_dir`, no file and no manifest, the images' bytes in its value,
  and refused as invalid arguments when a workflow or a model makes it.
- `model:` is a literal `<provider>/<model>` with a provider of
  `nika:image_generate`; `max:` is 1 to 4, 1 when absent. Another key,
  another provider, a templated model and a `max:` outside that range are
  refused at parse. The provider list lives in `canon/model-providers.yaml`
  (outside the sealed registry documents), and `scripts/canon-projectors.py`
  projects the schema's pattern from it and checks it.
- `max:` bounds the calls of the attempt whose request is sent (a call
  refused before its request does not count), and each `nika.draw` record
  says which it was (`request_sent`). A call past `max:` is refused to the
  agent as a tool error, and nothing is drawn. Once the attempt is being
  stopped, a new call is refused, a call in flight is cut (its record
  `failed` with `request_sent: true`) and counts, and an ask about the
  tool is refused with a `deny` decision like every ask. The builtin's
  base64 value never reaches a trace frame.
- `draw:` is served on the `claude-code` seat alone, and refused with
  `NIKA-INFER-006` on any other declared route, whatever it names, among
  them those whose
  application brings an image channel of its own, today `codex` (bytes on
  the session) and `antigravity` (a session folder): at check when the
  file declares `run.access.via`, before the first prompt otherwise. 05
  and the diagnostics registry widen `NIKA-INFER-006` to say so.
- `check` prices a draw as an `invoke:` of `nika:image_generate`: `max:`
  images per attempt at the model's per-image quote at its dearest size
  and quality, since the agent picks the size at run, in the run's
  estimate. Under a cost cap, a call that reads unpriced or whose quote
  the cap cannot admit is refused before its request and fails the task
  `NIKA-AGENT-008`, as an `agent:` loop's refusal does, never a tool
  error; 05 and the diagnostics registry widen `NIKA-AGENT-008` to say
  so, 07 names draw calls in its one admission rule, and how a cap counts
  calls in flight stays engine data. Under a ceiling, a draw whose
  model reads unpriced and is not `local` refuses the run before any task
  runs.
- References are judged in the call's order, each as a session path,
  then against `permits.fs.read` (each judged read writing its
  `permit_checked` frame), then under the size limits of §Reference images
  and as PNG, JPEG or WebP, since the builtin's `edit` mode takes no GIF.
  A reference outside `permits.fs.read` is a security boundary: the task
  fails `NIKA-SEC-004` at once. Any other refused reference refuses the
  call before any request, and the turn goes on. A reference the agent
  picks is a private read: with ingress and egress in its `tools:`, a
  drawing agent holds the three legs of `NIKA-SEC-009` by itself (a MUST
  clause, the reference evaluator's `agent_private_read`, and the
  check-reject fixture `authority/072`).
- The text of every tool error the draw tool returns states the rule
  alone, never a path the agent named or the engine resolved.
- A drawn image is delivered when the engine answers its call: `images`
  keeps delivery order with any image the seat sends, and the bound of a
  `save:` counts them all. The engine writes no file but a `save:`.
- 10 adds `images.draw` to the `tools` effect, `nika:image_generate`:
  `permits.tools` admits that id, or the task is refused at check
  (`NIKA-AUTH-006` · `NIKA-SEC-004`), and the run judges it again before
  any call.
- 17 adds the recognizer `nika.draw`, whose record is the engine's own and
  whose text is the prompt the engine sent the image model. Its record is
  `nika/harness-image-request-observation@3`, the keys of `@2` and
  `request_sent`, with `source: engine_served` and the call id
  `nika-draw-<n>`; a record a harness reported stays `@2`, and a `@1` or
  `@2` record that names `nika.draw` or `engine_served` is malformed. A
  drawn image has the observation `nika/harness-image-observation@2`,
  `source: engine_draw` and the key `model`; every other observation stays
  `@1`. The conformance runner's reader checks both versions.
- A `nika.draw` record is written when the engine answers its call, drawn
  or refused, whether or not the seat reports a row, and its `references`
  are `null` when the call names none.
- The workflow schema adds `draw` under `images`. New static fixtures cover
  a valid draw, the parse refusals, a draw on `codex`, on `antigravity` and
  on `gemini-cli` (050), an absent `permits:` block, a `permits.tools` that
  does not admit `nika:image_generate`, a glob that does, and a drawing
  agent that may fetch (`NIKA-SEC-009`, 072). Synthetic
  trace journals `039` to `045` cover one drawn image, a call past `max:`,
  a reference outside the session directory, a seat that refuses the
  server, a seat that asks about the tool, whose asked row joins the
  engine's decision, a reference outside `permits.fs.read` and an admitted
  one; no engine wrote them, and the coverage matrix keeps the served
  tool's runtime contract declared and unqualified until the access harness
  has a seat that calls a served tool.

### Changed · the engine's own folder and the approval record (2026-12-06)

- 10 gains [the engine's own folder](./spec/10-authority.md#the-engines-own-folder-normative):
  no write grant reaches `~/.nika`, which is compared in any letter case. A
  `permits.fs.write` grant whose folder is `~/.nika`, holds it, or lies inside
  it is refused with `NIKA-AUTH-012`, at check as written and again at run.
  At run, the grant's folder is read at its canonical place and the folder a
  symbolic link at `~/.nika` names counts as `~/.nika` too; while that link
  names its folder through a further link, every write grant is refused. A
  stdio MCP server whose project folder is `~/.nika` or the folder that link
  names, holds either, or lies inside either is not started
  (`NIKA-MCP-005`), and none is started while that link names its folder
  through a further link.
- 02 §MCP approval and pins: approval is also kept on record in that folder,
  one record per project root that only its owner can read or write.
  `nika mcp approve <server>` records the server's entries in
  `.nika/mcp_servers.json` and `.nika/mcp_pins.json`, the rest of both
  files, and each file as it left it, only while `.nika/mcp_servers.json`
  still holds the text it read before asking or contacting anything; it
  contacts nothing when the operator's home is not known or the record
  cannot be written. A run calls a server's tool only while all of these
  still match. A change to the server's entry refuses that server; any other
  change to either file, or to the file itself, refuses every server, and so
  do a record folder that cannot be read and a run for which the operator's
  home is not known (`NIKA-MCP-006`, before any process starts or any
  request leaves). A project approved before the record existed approves
  each server once more.
- The `NIKA-AUTH-012` and `NIKA-MCP-006` rows in 05 say the same, and 05
  gains a `NIKA-MCP-005` row; the diagnostics registry's rows for the three
  codes carry the same text, each with its repair hint, and `canon.yaml`
  (now carrying `NIKA-MCP-005`) and the SSOT lock are emitted from it. The
  coverage matrix declares the three cases, which need an engine.

### Changed · the `codex` image request recognizer is measured (2026-12-05)

- 17 §Harness image requests: the `codex.image_generation` recognizer is
  now measured on a live seat (codex-acp 1.13.1 with codex-cli 0.174.0),
  no longer read from the adapter's source alone. One turn that generated
  one image showed the call titled `Image generation` when it opens, and
  its end reporting `rawOutput.revisedPrompt` with the image bytes both in
  `rawOutput.result` and as an ACP image content block. The rule does not
  change; 17 now cites the measured release.

### Changed · an MCP tool reference names a dotted tool (2026-12-05)

- 02 §tool references widens the tool segment of an `mcp:` reference to
  the characters MCP recommends for a tool name, `A-Z a-z 0-9 _ - .`, so
  `mcp:files/files.read` names the tool `files.read`. A `.` is a character
  of the tool's name, never a separator: the namespace and the server
  segment still hold none. A tool segment holds no `/`, and nothing
  escapes one: an engine that accepted a `/` in the tool part now refuses
  it (02 §Tool reference grammar (canonical)). A tool segment outside that
  set (`mcp:files/search~v2`) stays a parse error. A workflow names an MCP
  tool by its MCP name, never by the name a model sees: mapping it to a
  route's function-name rule is the engine's business. The 02 glob rules
  say a `.` is an ordinary character (`mcp:files/files.*` admits
  `files.read`), and the `mcp:` pattern of the workflow schema takes the
  `.` and no longer admits a `/` in the tool segment.
- 02 §MCP approval and pins says that a name the tool list admits outside
  that set (`café`, `search~v2`) is not refused: it is approved and pinned
  like any other, and the server keeps its other tools. A workflow cannot
  name such a tool, and the engine offers it to no agent; approval says so,
  naming the tool. The 02 glob rules now show where `*` stopping at `/`
  still matters: `mcp:*` matches no MCP tool, and `nika:*` does not match
  `nika:connectome/recall`.
- The cases `core/verbs-shape/013-mcp-dotted-tool-valid` and
  `core/verbs-shape/014-mcp-tool-outside-grammar-refused` pin the reference
  grammar, and the coverage matrix declares the tool-list case.

### Changed · a child workflow binds no connection (2026-12-05)

- 10 §connections now says that only the root workflow binds a connection.
  A child workflow that makes a connection fetch, or calls a remote MCP
  server bound to a connection, is refused at check with `NIKA-AUTH-012`
  whatever its own `permits:`, and the run refuses it at admission, before
  any task runs. The finding sits at the child and names the connection. A
  child that needs what an account returns receives it from its parent, in
  the call's `args:`. The `NIKA-AUTH-012` row in 05 and the diagnostics
  registry say the same, and the registry's repair hint names the child
  case. The pair
  `connections/child-binds-no-connection-refused` and
  `connections/child-connection-fetch-passes` pins it: the same fetch passes
  as a root and is refused as a child.
- 10 no longer lists `*:**` among the globs over a server name: a namespace
  part other than `nika:` or `mcp:` is refused at parse (02 §tool
  references), so a workflow cannot carry it.

### Changed · an agent glob that may admit an MCP tool counts beside a `file` credential (2026-12-05)

- The check list of 10 §connections and the `NIKA-AUTH-012` row in 05 named
  an `agent:` tool entry under `mcp:` among the ways to start a stdio MCP
  server beside a `file` credential, while the paragraph of 10 that tells
  stdio and remote servers apart already counted any glob that may admit a
  stdio server's tool. Both now say the same: an `agent:` whose whitelist,
  read with the 02 matcher, may admit an `mcp:` tool counts, `**` included.
  That paragraph now also says how it fails closed: a named server counts
  unless the registry names it as remote, and a glob over the server name
  counts whatever the registry holds. Two workflows the old text let pass
  beside a `file` credential are now refused at check and at run: one in a
  project with no MCP server registry, and one whose agent holds a glob over
  the server name (`mcp:*/search`) while the registry names only remote
  servers. Naming each remote server clears the second. 02 says `**`
  crosses the namespace colon. The diagnostics registry and `canon.yaml`
  carry the 05 wording, and the case
  `connections/agent-glob-beside-file-credential-refused` pins the refusal.

### Changed · the relations' laws hold over reference-free types (2026-12-05)

- 09 §the relations says over which types the laws hold: reference-free
  types, built from the types a file can write and the internal `Unknown`
  and `Never`. A file writes no reference, since the name environment is
  empty. An IR that still carries references is held to the laws only on
  the form it reaches by resolving each of them; a reference that resolves
  to `Unknown`, to nothing or through a cycle breaks them. The `PascalName`
  grammar row and the `returns:` line say a name is refused, the reference
  model builds no name set from a `types:` block, and the type core's
  selftest pins the refusal, a `types:` block included. No verdict
  changes.

### Changed · a bound on the references judged (2026-12-05)

- 17 §Session paths judges the first 64 references a call names, each
  string of at most 1,024 bytes as named; any other is not read and
  counts in `references_more`, so the three counts add up to the
  references named.

### Changed · a second image request record, with references (2026-12-05)

- 17 §Harness image requests adds the `antigravity.generate_image`
  recognizer, measured on Antigravity 1.5.24: in a session opened with
  an agent profile, the seat's agent calls its image tool itself, in a
  call titled `Run generate_image`, and the record keeps the raw input's
  `Prompt` with the role `tool_prompt`.
- A producer writes `nika/harness-image-request-observation@2`, with
  five more keys; a reader still accepts `@1`. `verbatim` says whether
  the text is whole lines of a prompt the engine sent, trailing
  whitespace aside, and `matched_prefix_bytes` how far it matches from a
  line's start, on a scalar boundary (§Lines and bytes). `references`
  lists the reference images the call names in the session's working
  directory, as session paths, at most 16; `references_more` and
  `references_outside` count the others. A reference is judged lexically,
  and every component below the session directory, one a later `..`
  drops included, is read without following a link: a link or a failed
  read counts it outside (§Session paths). The three are `null` when the
  recognizer reads no references, so a reader tells "not reported" from
  "none".
- Fixtures 037 and 038 hold one record of each form, synthetic; the
  offline test recomputes their judgements from the inputs their
  provenance records.

### Changed · one Unicode set for an MCP tool name (2026-12-04)

- 02 §MCP approval and pins names the exact set a tool name may not
  hold: an empty name, a control character (Cc), a `White_Space`
  character, a format character (Cf) or a `Default_Ignorable_Code_Point`,
  each property at Unicode 16.0. An engine refuses a name for its
  characters or its length on exactly this set, no more, with
  `NIKA-MCP-002`; the length counts code points.

### Added · remote MCP servers over Streamable HTTP (2026-12-04)

- 02 says a server's tool list is read whole, page by page, before
  anything is pinned or compared; a list the engine cannot read whole
  (a repeated cursor, more pages, bytes or tools than it reads, an
  entry that is not an object with a string `name`, or a name listed
  twice) and a tool name holding a character the name rule refuses
  or past the engine's bound (at least 128 code points) are
  `NIKA-MCP-002`, for every server, and nothing is pinned from them.
  An approved server that lists such a name now fails to connect; the
  server must rename the tool. A remote server's host is never a name
  under `.localhost` (`NIKA-MCP-007`).
- 02 gains §MCP approval and pins. A server is called only once its
  operator has approved it. Approval pins the server's identity (the
  command and arguments of a server the engine starts, or a remote
  server's URL in normal form) and each tool's `name`, `title`,
  `description`, `inputSchema`, `outputSchema` and `annotations`, never
  its `_meta` or `icons`. A call outside the pins is `NIKA-MCP-006`; a
  changed identity or pinned field, or a tool added or removed, is
  drift (`NIKA-MCP-003`). A role the operator declares for a tool sets
  its trifecta legs, and a role the engine cannot read counts as both;
  on a remote server a role decides only the private-data leg.
- 02 gains §Remote MCP servers. The engine's MCP server registry may name
  a server by a URL. The engine reaches it over the MCP Streamable HTTP
  transport only, at protocol revision `2025-11-25` only, and never
  probes for the deprecated HTTP+SSE transport. The URL is `https`, or
  plain `http` on an exact loopback host. Its host is never another IP
  literal, and it never carries userinfo, a query or a fragment.
- A call to a remote server needs its tool grant and a `net` effect on
  the server's host, judged against `permits.net.http` at check and at
  every request, as for a `nika:fetch`. A server with no connection is
  admitted by the bare `*`; a server bound to a connection needs the
  exact entry for the connection's base host, its URL's origin must be
  the connection's, and the connection must declare an `mcp`
  presentation and set none of the headers the MCP transport owns.
- A server authenticates only through the connection its registry entry
  names: the connection's `mcp` presentation and literal `headers:`
  ride every request, only to the connection's origin. The engine
  performs no authorization flow, so a `401` or `403`, at `initialize`
  or on a call, is `NIKA-MCP-001` and never transient.
- At approval and on every connect, every string the engine pins or
  hands to a model is scanned for the credential: every string of each
  tool's pinned fields, object keys included, and the `initialize`
  result's instructions and server info. A hit is refused
  with `NIKA-SEC-019` whatever `on_echo` says, and nothing is pinned
  from it. On a call, a tool result and an error text follow `on_echo`,
  as a connection fetch's response does.
- Every new session is a connect, so the pins are verified and the
  definitions scanned before any call on it. A call that gets a `404`
  with the session id is `NIKA-MCP-002`, not transient. A session id
  goes only to the URL that issued it and is never kept between runs.
- No redirect is followed. The engine answers a server's `ping`, answers
  every other server request with `-32601`, admits at most 8 per call,
  and ignores a server's notifications. A remote call whose request has
  left is never sent again: a transport failure after it is
  `NIKA-MCP-002` and not transient; a stdio server's failure class does
  not change. One request is in flight per server session. A remote
  server's pin identity is its URL only, in its WHATWG serialization:
  the connection is the operator's local grant, and a credential that
  changes the tools a server serves is drift.
- 10 counts a remote server's call as a `net` effect, prints it under
  `--infer-permits`, and counts it as untrusted ingress and external
  egress for the lethal trifecta. On a server bound to a connection, a
  tool whose approval declares no role also counts as a private read,
  unless the connection says `reads_private: false`. The stdio rule
  beside a `file` credential no longer counts a remote server.
- 01 says where a connection's `mcp` presentation and literal headers
  go.
- 05 gains `NIKA-MCP-003` and `NIKA-MCP-006`, until now only in the
  diagnostics registry, and `NIKA-MCP-007` (`security_error`, not
  transient): a remote server's registry entry refused before any
  request. `NIKA-MCP-001`, `NIKA-MCP-002`, `NIKA-SEC-009`,
  `NIKA-SEC-019` and `NIKA-AUTH-012` name the remote cases, and
  `NIKA-SEC-009` names the legs a declared role arms.
- No conformance case is added: the reference oracle does not read a
  project MCP registry. The coverage matrix names the rules
  `DECLARED-UNQUALIFIED`; the reference engine 0.126.1 refuses every
  registry entry that names a URL.

### Added · `NIKA-AGENT-008`, an `agent:` loop's MCP call refused by a cost cap (2026-12-03)

- 05 gains `NIKA-AGENT-008` (`budget_error`, not transient): a cost cap
  refused an unpriced `mcp:` call before its request, and the last
  assistant message is preserved at `error.details.partial_output`.
- 02 §The cost of an MCP call names it in the `agent:` half of the cap
  rule. Until now that rule said only "a `budget_error`, as an `agent:`
  loop whose budget runs out does", and no existing code fit: the
  loop's own budget codes name its turns (`NIKA-AGENT-001`) and its
  tokens (`NIKA-AGENT-002`), not a cost, and the run's cap code
  (`NIKA-RUN-1704`, 13) cancels the tasks that have not started and
  never fails one that is running. A literal `invoke:` still refuses
  the run before any task with the engine's budget refusal.
- 02's termination outcomes and the second exception of its tool-error
  rule name the code.

### Added · each `for_each` item keeps its own seat evidence (2026-12-03)

- An item row of a `for_each` terminal (17 §Per-item evidence, and 03 where
  it lists the row's fields) MAY carry what its own iteration recorded:
  `duration_ms`, the task-level field taken over that iteration alone, and `model_reported` with
  `model_reported_source`, the session model its harness reported. Each has
  the meaning and the shape of the task-level field of the same name, which
  the row cites and never restates. Until now a fan-out on a seat kept none
  of this per item: the terminal held the task's time alone and no model, so
  what one iteration used was lost.
- Absent is never zero. A row carries a field only when its iteration has
  the fact, and never a placeholder for it. A `never_started` row carries
  none of the fields, and a `cancelled` row never carries `duration_ms`
  (its iteration measured no time of its own); an iteration that failed before any prompt keeps its
  time and has no model; one whose seat turn failed after its prompt was
  sent keeps the model its harness reported. A reader never reads an absent
  field as zero time, zero spend or a seat that reported no model.
- The task terminal is unchanged. Its `duration_ms` stays the task's own,
  never the sum of the rows, and it folds no item's model into its own.
  Paged `task_items` rows carry the fields alike. An older reader keeps them
  as uninterpreted row data, as the published 0.126.1 projection does.
- 17's paragraph on the `model_reported` of a harness task terminal gets its
  own heading, §Harness session model, with its text unchanged, so a row can
  cite it.
- Not in this change: the item's usage split, its `tokens` and its
  `access_selection`. The spec defines none of them on the task terminal:
  the split's fields and `tokens` are the reference engine's frame fields,
  and the `nika/access-selection@1` record is named only by the
  access-harness runner contract. A row has no task-level shape to reuse for
  them, so each joins the row once 17 defines it on the terminal.
- Corpus: trace fixtures `runtime/trace/034-item-seat-evidence-own-rows`,
  `035-item-seat-evidence-absent` and
  `036-item-seat-evidence-failed-after-prompt`, synthetic variants of
  golden001 judged by their `items` assertion and by
  `scripts/test_runtime_differential.py`. No engine writes the fields yet:
  the coverage matrix names the producer's proof `DECLARED-UNQUALIFIED`,
  owed with the reference engine's change
  ([nika-open/nika#2017](https://github.com/nika-open/nika/issues/2017)).

### Changed · what an MCP call costs (2026-12-03)

- 02 gains §The cost of an MCP call. It reads `mcp:` calls only, the one an
  `invoke:` task makes and each one an `agent:` loop makes; what an `exec:`
  or a builtin's own network call costs is not read there. A price binds to
  the server the call resolves to, the catalog entry the engine's MCP
  registry binds it to, never to the alias in `mcp:<server>/<tool>`. Each
  call takes the first of four readings that applies, in this order:
  **local** (the engine runs the server in a jail it enforces with no
  network grant: `unpriced`, the operator's compute, never « free », and its
  task's journal frame names `cost_unpriced: local_tool`), **priced** (a
  non-zero price per call, with its source and date: the price for each
  request sent, a retried one included), **declared free** (a sourced price
  of zero: a proven zero) or **unpriced** (any other call, never zero). A
  server that can reach the network is never local.
- Under a cost cap, only the unpriced reading is refused, with the engine's
  budget refusal, as for an unpriced `infer:`. A literal `invoke:` of such
  a tool refuses the run before any task runs; such a call an `agent:`
  loop makes is refused before its request is sent and fails the task
  with a `budget_error`, never fed back to the model (02's tool-error rule
  and 05's `budget_error` name it beside the existing cases). A
  local call and a declared free call are admitted, a local one counting
  unpriced as a local model does. 07 names this one admission rule beside
  the reading it holds normative.
- What an MCP tool reports about its own cost is the server's word, not a
  price: an engine never counts it as spend, in a run's total, in an
  `agent:` loop's spend or against a cost cap. An `invoke:` task's output
  carries it unchanged, and in an `agent:` loop the tool result reaches the
  model unchanged.
- The stdlib's invoke-cost metering paragraph now says which builtins
  meter: those whose own output has `cost_usd` ride a `cost_basis`, the
  provider's exact report (`provider_reported`) or the engine's dated
  rates, as `nika:image_generate` and `nika:tts_generate` do. A `null`
  `cost_usd` from such a call to a paid provider enters the ledger as
  unpriced, never as zero. A `cost_usd` any other tool returns is data,
  whatever `cost_basis` rides beside it, a figure `nika:jq` or
  `nika:json_merge_patch` passes on from its input included. 07's
  `unpriced` row names « an `mcp:` tool it calls » beside its model.
- The coverage matrix gains two `DECLARED-UNQUALIFIED` rows, the MCP
  self-report and the cap admission. The runtime run door can neither
  stage an MCP server nor set a cost cap, and its receipt has no cost
  key with or without a route world, so no runtime case carries them
  yet.

### Added · an agent application's own profile for the access route (2026-12-03)

- `run.access` gains `profile` ([01 §run](./spec/01-envelope.md#runaccess--runreasoning--the-route-and-the-native-effort-normative)):
  the name of a profile the selected agent application defines in its own
  configuration (an Antigravity custom agent, or a Claude Code agent or a
  Codex profile where the route binds one), run for the session in place of
  the application's default. The name is ASCII kebab-case and a literal,
  like `via`. The engine never writes, edits or synthesizes the definition:
  the file names it, the application defines it.
- A profile is configuration, never a grant: the run's `permits:` and each
  task's `tools:` bound its session exactly as they bound the application's
  default ([12 §Five categories](./spec/12-gateway.md#five-categories-never-confused-normative)).
  The engine checklist in 01 lists the profile among the values honored
  exactly and never substituted.
- Only an agent application reached over `acp` runs a named profile:
  `profile` beside `protocol: api` is refused statically (`NIKA-PARSE` ·
  `validation_error`), and with `protocol` omitted it selects `acp`. The
  schema's guard for that pair carries `type: object`, so a scalar
  `access:` is still refused once.
- A route that offers no named profiles, or an application that does not
  define the name, is refused before inference with a diagnostic naming
  the field. The name is never ignored and never replaced by the
  application's default. The model, the effort and the tier are judged
  against what the session offers once the profile is applied. The name is
  applied the way the route offers it, before the first prompt. Where the
  session reports the profile it runs, the report is read back and a
  mismatch is refused; where it does not, the record says the profile was
  requested, never confirmed. A run that names no profile records none.
- An engine that predates the key refuses it as an unknown `run.access` key
  in both parse modes. It never ignores it.
- Fixtures: `core/envelope/066` to `075`. `039`'s note names the widened key
  set, and a name with a leading hyphen is refused, so it never reads as an
  option of the command that receives it.
- Runtime fixtures: `runtime/access-harness/028` to `037`. A profile applied
  at launch is recorded as requested, and an omitted one sends nothing and
  records nothing. A reported profile is read back, and a report naming
  another one is refused before the first prompt. An application that
  defines no profile, or not that one, opens no session, so the task fails
  with zero prompts. A route that offers no profile refuses it at admission,
  and the model and the effort are judged against the profile's offer, not
  the default's. With `protocol` omitted, a profile reaches the application
  over `acp`, never through its direct CLI, even when that CLI is signed in.
- The access adapter and its scripted peer execute those fixtures for the
  reference engine's `antigravity` route, which applies a profile as a
  launch option of its ACP server (`agy acp --agent <name>`, measured on
  Antigravity 1.5.23, whose session reports no profile). A route world lists
  the profiles the application defines, `observed` reports the profile the
  peer's process was launched with, and the receipt keeps four profile facts
  apart ([access-harness contract](./conformance/tests/runtime/access-harness/README.md)).
  No route of the binding table reports its profile, so `030` and `031` are
  judged by the contract test alone; a profile applied through a session
  method and resume under a changed profile have no fixture yet.
  LAW-CONF-0501 declares them as debt, together with a gap this feature
  shares with the service tier: a refusal on the session plane asserts its
  code and zero prompts, but not a diagnostic naming the field.

### Added · a seat's session folder, the type a save names, and the evidence of image requests (2026-12-03)

- A seat whose application writes a session's images in a folder named by
  the session's id now gives those images to `agent:` `images:` (02
  §Harness images). Today one route has such a folder: `antigravity`, at
  `.gemini/antigravity-cli/brain/<session id>/` under the home the
  application's process runs with. On the reference engine that is the
  user's own home, beside the user's own sessions, so the read's
  confinement is the only boundary between them. The engine reads the
  folder under one rule: after turns that ran (each answered `end_turn`,
  and none the route reads as not run) and before the session closes; the
  folder opened as a handle for each listing and each entry relative to
  it, no symbolic link followed below the home, no subfolder entered and no
  file whose link count is not 1; a file with no image signature in its
  first 12 bytes skipped unread past them; only files new to the turn by name and by modification time, to
  the whole second; complete PNG, JPEG or WebP bytes of at most 6 MiB, at
  most 6 MiB and one byte read per file, never converted. A file whose
  digest is that of an image the session delivered on the attempt, or of
  an image the engine sent on the session (a `vision:` reference), is
  skipped. The session id is judged when the session opens, as one plain
  path component: under `save:`, any other id fails `NIKA-AGENT-007` before
  any prompt, so no turn is spent; without `save:`, the turn runs and the
  folder is not read. Under `save:`, the read stops at the image that makes
  the delivery hold five, and the fifth-image law refuses the delivery with
  `NIKA-AGENT-007`; without `save:`, the read stops once it has kept four
  images of the folder and counts the entries left as not examined, never
  opening them.
  No other folder is opened, and a folder that sessions share (where the
  `codex` application saves its images) never is. The folder is the
  session's output, not a read of the task: no `fs.read` grant admits it
  and no `permit_checked` frame is written for it, and its confinement is
  its boundary (10). After turns that ran, a read that is refused, or
  finds no folder, gives no image: under `save:` the task fails
  `NIKA-AGENT-007`, its message naming why, and 05 and the registry widen
  that code to say so. A turn that did not run keeps its own code, which
  wins over `NIKA-AGENT-007`.
- `.output.images[].mime_type` is the type read from the bytes, never the
  type the application declared or a file name's extension. Under `save:`,
  the path's extension names a type (`.png`, `.jpg` or `.jpeg`, `.gif`,
  `.webp`), and an image of another type refuses the delivery with
  `NIKA-INFER-006` before any write: a JPEG under `.png` is refused, never
  converted. 05 and the registry widen `NIKA-INFER-006` to this refusal.
- **Behaviour change:** under `save:`, an image whose bytes do not match the
  type the saved path's extension names is now refused, on every route,
  where it was written as received until now. A seat that writes PNG saved
  under `.jpg` is refused too.
- **Behaviour change:** under `save:`, a turn that delivers a fifth image now
  fails `NIKA-AGENT-007`, which 05 and the registry widen to say the save
  cannot write what was delivered: no image, or more images than it admits.
  02 named no code for this refusal, and the reference engine reported it as
  `NIKA-INFER-001`, a provider failure. This matters to `on_codes:` filters:
  a `retry:` whose `on_codes` lists `NIKA-INFER-001` no longer replays a
  turn that would deliver five images again, and an `on_error:` whose
  `on_codes` lists it no longer catches the refusal.
- `.output.images[].path` and the `saved_path` of an image's observation are
  the `save:` path as the workflow declares it after rendering, with its
  `-n` for image n, which need not be relative to the project: a host path
  can appear in both. 02 and 17 called them project-relative. The trace
  masks every run secret in `saved_path`.
- 17 gains three additive kinds. `agent_image_folder_read`, one per attempt
  on a route with a session folder, says what the read found: its state,
  the counts of new, stale and not examined entries and of images, and the
  first 16 entries it examined that are not images of the task, with no
  folder path, session id or home. `agent_image_request_observed` keeps the
  text a seat reported for a call that made an image (the `revisedPrompt`
  of the `codex` image call, the brief of the `antigravity` image
  subagent), bounded to 32,768 bytes and masked, never folded, cut for
  display or digested, with `in_sent_prompt` saying whether it appears as
  is in a prompt the engine sent; 17 states what its masking cannot find.
  That text stays in the trace and never enters `.output`.
  `agent_session_opened` records the id of each session an `agent:` attempt
  opens. The image observation of a folder image has the source
  `seat_session_folder` and four keys of its own: `seat`, `folder_entry`,
  `file_mtime_ms` and `request_tool_call_id`.
- No seat reports the exact prompt its image model received, or the
  reference images it used: a request record is the seat's report, never
  proof of either. The `codex` recognizer is read from its adapter's source,
  pending a measurement, and 17 marks it so.
- The trace reader of `harness_media` admits the folder receipt and the
  `saved_path` a saved image carries, which it refused until now. Trace
  fixture `runtime/trace/033-image-session-folder` is a synthetic `agent:`
  task whose folder image, a complete JPEG, is saved after the session
  frame, the image call's row and request record, and the folder read. The
  three new kinds have coverage rows and no reader assertion yet.

### Added · an agent on a seat looks at reference images (2026-12-03)

- `agent:` gains `vision:` (02 §Reference images): images the agent
  application receives with the first prompt of its session. Each
  `source: file` entry is a read inside `permits.fs.read`, under the law
  and the timing of 02 §Vision inputs: `NIKA-AUTH-006` under an absent block
  and `NIKA-SEC-004` outside a declared one, judged at check for a literal or
  whole bare-const path and for any form under an `fs.read` that admits no
  path, and at run on the rendered value otherwise. A granted file that
  cannot be read fails `NIKA-BUILTIN-READ-001` or `-002`. Every file is
  judged and read before the session opens, again on each `retry:` attempt,
  and each read writes one `permit_checked` frame (10).
- The shape is closed: each entry names `source:`; a `source: file` entry
  holds `path:` and no `url:`, a `source: url` entry `url:` and no `path:`,
  neither is empty, and no entry holds another key. The list holds 1 to 8
  entries. Anything else is refused at parse (`NIKA-PARSE`). The
  `infer.vision` shape is unchanged.
- A path names one file: no glob expansion (a `*` is a character of the
  name). As for a project file, no component between the project root and
  the file is a symbolic link: a link fails `NIKA-FILE-001` before the read,
  and 05 and the registry widen that code to say so. An entry listed twice
  is read and sent twice and counts twice toward the limits.
- The limits: at most 6 MiB per file and 8 MiB per task, per item under
  `for_each`; PNG, JPEG, GIF or WebP, read from the bytes.
- New code `NIKA-INFER-006` (`validation_error`, not transient), the code of
  the vision refusals the chosen route cannot carry as written. It names
  three, each before any prompt: `vision:` on the engine's own loop, a
  `source: url` entry on a seat, and a file past a limit or of another type.
  `check` refuses the first two when the file declares the route
  (`run.access.protocol: api` or `acp`); otherwise the route resolves at
  launch and the run refuses before the first request. `source: url` is
  admitted by the shape and refused on every route. A seat whose
  application does not advertise image prompts at `initialize` refuses the
  task with `NIKA-INFER-001`, as any session that does not advertise what
  the file asks does (01 §run.access).
- The entries are provider-egress sinks of the task: a secret in one is
  `NIKA-SEC-006` unless `egress: [{ to: "agent" }]` sanctions it (01 §egress,
  05 and `canon.yaml`), and untrusted content that picks a path reaches the
  task's output (`NIKA-SEC-009`).
- A `source: file` entry, whatever its path form, is a private read of the
  agent's own, as a read tool in its whitelist is (10 §The credited gate, 05
  `NIKA-SEC-009`): an agent whose `tools:` admit ingress and egress
  (`nika:fetch`, for one) and that holds one holds the three legs by itself,
  and is refused unless a credited gate upstream, whose answer the agent
  tests, clears it. The tools an application on a seat brings of its own
  are outside this reading; the ruling on them is still owed.
- 17 gains the additive kind `agent_vision_sent`: one frame per image sent
  and per attempt, with the image's digest, size, type and dimensions, never
  its bytes, written only once every entry is read and within the limits
  and the seat has advertised image prompts. Its `path` is relative to the
  project root, or the file name alone for a file outside the project, and
  never an absolute host path.
- The JSON Schema admits `agent.vision` in that closed shape, and the
  reference checker judges an agent's vision files as it judges an infer's,
  counts a `source: file` entry as the agent's private read in the
  trifecta, and refuses `vision:` on a declared route that cannot carry it.
  Fixtures `core/verbs-shape/031` to `041`, and `core/authority/060` to
  `068`.
- Not measured: whether each application uses the images it receives, and
  the largest image its adapter takes.

### Added · project connections keep an API credential in the transport (2026-12-02)

- 01 gains [the project's connections](./spec/01-envelope.md#the-projects-connections--connections-normative):
  a `nika.yaml` declares an API by a literal `https` base URL, the store its
  credential is read from, and how each transport presents it. The operator
  keys `reads_private` and `on_echo` exist only there.
- [stdlib `nika:fetch`](./stdlib/builtins-v0.1.md#nikafetch) gains `connection`
  and `path`: the engine resolves the path in four steps, adds the credential
  itself, per hop, to the connection's origin only, refuses a redirect to
  another origin, and scans the response for the credential before the
  workflow sees it.
- 10 gains [connections carry private data](./spec/10-authority.md#connections-carry-private-data-normative):
  a connection fetch needs a `permits.net.http` entry equal to the base host,
  check reports each binding, and the fetch arms the lethal trifecta's
  private-data leg unless the operator declares `reads_private: false`. The
  credential is never a workflow value, so no `egress:` sanction is owed for it.
- 05 allocates `NIKA-PARSE-029`, `NIKA-SEC-017` to `NIKA-SEC-019` and
  `NIKA-AUTH-012`; the fetch arguments refuse with `NIKA-BUILTIN-FETCH-002`, and
  an unresolved credential fails with the existing `NIKA-VAR-001`.
- The credential stays the operator's: a secret name under the `connection:`
  prefix is refused (`NIKA-PARSE-014`); a workflow that declares a secret
  with a bound connection's store, or an `fs.read` that covers a connection's
  credential file, is refused (`NIKA-AUTH-012`); an author header never
  overrides a connection's own header, and the kept list gains `X-Forwarded`,
  `X-Real-IP` and `True-Client-IP`, with `_` read as `-` (`NIKA-SEC-018`). A
  base URL names a domain, and a `file` credential stays under the project
  directory (`NIKA-PARSE-029`). A value inserted into `path` is one encoded
  segment, and `.` or `..` is refused (`NIKA-SEC-017`); a redirect off the
  origin is `NIKA-SEC-017` whatever its URL carries, and a host that holds a
  secret is not named.
- The store rule covers every connection of the project, a child judged
  against its root, and `permits.fs.write`; the run judges by file identity
  (a declared `file` secret, a builtin read or write, a process environment
  while a connection reads the environment), and refuses a harness seat beside
  a `file` credential (`NIKA-AUTH-012`). A connection is bound only for the
  tasks check listed; a `file` credential is judged again before it is read.
  A redirect error never names the host; the kept headers gain the other
  client-address headers, `Via` and the target and method overrides; the echo
  scan decodes double percent, both percent and JSON compositions and HTML
  references.
- `conformance/connections/` and four refused-project folders carry the static
  cases; the redirect, echo and path-value cases are owed to an engine's
  run-time tests.
- Check also refuses a `permits.env` name equal to a connection's `env` key,
  a stdio MCP server in a project that declares a `file` credential, and,
  while a connection reads the environment, an `exec:` whose jail prefix is
  `/proc`, an ancestor of it or a folder under it; it judges `~/` and
  `$HOME/` grants with the operator's home, compares paths without regard to
  case, and judges a file read at compose time by file identity. On every
  surface that runs or rehearses a workflow, the run withholds the union of
  the stores of every `nika.yaml` above each root it uses, keeps withheld
  `env` keys out of every passthrough, refuses an `exec:` whose jail would
  bind a credential file and a stdio MCP server beside a `file` credential,
  withholds every `environ` path under `/proc/`, compares an opened file's
  identity again, and never copies a credential store into a rehearsal
  (`NIKA-AUTH-012`). The kept headers gain `X-HTTP-Method`,
  `X-Method-Override`, `X-Original-Host`, `X-Host` and `Accept-Encoding`
  (`NIKA-SEC-018`). The echo scan covers object keys, failure text, a hex
  credential in lower and upper case, and forms wrapped across lines, and
  states its limits and its memory. 10 states what the store rule costs and
  what a harness seat can still reach.

### Fixed · agents and child calls under the order law and the trifecta (2026-12-03)

- `NIKA-SEC-015` (the order law) now judges agents and child workflow calls
  as the tasks they stand for. An `agent:` whose `tools:` admit
  `nika:fetch`, `nika:notify` or an `mcp:*` server is a net-effecting task.
  A child `workflow:` call is net-effecting when its closure holds one, and
  a shell when its closure holds an `exec:`. A call whose closure breaks the
  law by itself is refused at the call, and a child the check cannot
  resolve counts as both ends (fail-closed).
- `NIKA-SEC-009` (the lethal trifecta) now refuses an `agent:` whose own
  `tools:` admit untrusted ingress, a private read (`nika:read` ·
  `nika:grep` · `nika:glob` · `nika:edit`) and egress, with no task
  upstream feeding it: one loop reads both into one context and can send
  both out, so it is its own source and its own sink. A blocking
  `nika:prompt` upstream of the agent, whose answer its `when:` tests,
  clears it.
- What it corrects: the order law read only `exec:` tasks downstream of an
  invoked `nika:fetch` or `nika:notify`, so a fetching agent or a child that
  ran the shell slipped past it. The trifecta needed the untrusted content
  to arrive from another task, so an agent that fetched and read by itself
  passed. 05 (`NIKA-SEC-009` · `NIKA-SEC-015`) and 10 (§the unconditional
  laws · §The credited gate) say so.
- `examples/snippets/delegate.nika` held the three legs in one agent: it
  gains a confirm gate (`ask`) that `audit` tests in `when:`.
- Both laws read an agent's `tools:` with the 02 whitelist matcher, the one
  its calls are admitted through at run: a `*` anywhere in a name, `**`
  across separators, the last matching rule deciding. `["nika:f*"]` and
  `["nika:**"]` reach `nika:fetch`; `["nika:*", "!nika:fetch",
  "!nika:notify"]` reaches no network; a bare `*` admits no namespaced tool.
- An invoked `mcp:*` tool is a net-effecting task for the order law
  (fail-closed: its effects are its server's).
- `nika:notify` is a net-effecting task for the order law on the webhook
  channel: no `channel:`, the literal `webhook`, or a `channel:` that is not
  a literal (a string that holds `${{ }}` anywhere or a value that is not a
  string), which the run may resolve to the webhook (fail-closed). A literal
  other channel is not. The reference counted every invoked notify.
- 10 §the unconditional laws lists what a child the check cannot resolve
  is: no static program path, an unreadable file, a child its own Core
  check refuses (the schema and the cross-reference rules, a dependency
  cycle included), a call-graph cycle, or the 65th child file of the walk.
- The reference trifecta credits a `choice` or `input` gate only in front
  of a task that tests its answer, and a gate with `on_error:` or
  `for_each:` in front of none (10 §The credited gate). The reference now
  refuses `conformance/envelope/trifecta-choice-gate-untested.nika`
  (`NIKA-SEC-009`), as its header expects.
- Conformance: `core/order/003`, `004` and `005`, `deep/composition/018`,
  `019` and `020`, `core/authority/057`, `058` and `059`, and
  `conformance/order_law_selftest.py`.
- Not decided here: whether a harness-seat agent that can run commands is a
  shell for the order law, the broader trifecta rule (an agent whose
  whitelist admits ingress and egress with no private-read tool of its own),
  and an MCP tool declared `private-read` as the agent's private-read leg.

### Changed · engine 0.126.1 is the current release, and 0.126.0 is recorded (2026-12-03)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line, the
  pre-commit hook example and 00 §Pre-1.0 stability contract name engine
  0.126.1, which embeds this spec at `93188b7`, as 0.126.0 does, and say
  where the project stands: 0.126 is the current release line, and 0.125.x
  is the previous one. 00 gains a dated amendment and keeps the
  2026-11-26 one as history, and the README's family table says the
  frozen editor extension is not qualified with 0.126. The README's pin
  example reads engine v0.126.1, and its first two commands print
  `93188b7`.
- Both releases keep machine protocol 2. Their `SPEC_PIN` moves from
  `810bb19` to `93188b7`, so they embed the child trace an item row
  names, 08's note on trace collection, the route fields of 01 §egress,
  the tool calls a harness seat reported and the canonical code of a
  failed access-harness task (the entries below). 0.126.0 carries
  corrections found in real use since 0.125.2, most of them on agent
  seats over ACP. 0.126.1 is a security release: on a redirect to another
  origin, `nika:fetch` and `nika:notify` drop every header that carries
  one of the run's secrets, and refuse with `NIKA-SEC-004` a redirect that
  would resend a secret in its body or carry one in its URL.
- `timeline/timeline.yaml` gains `current-release-line-0-126`,
  `release-0-126-0` (published `2026-12-03T00:50:58Z` as release
  `467091792`, from engine commit `b705d6575`) and `release-0-126-1`
  (published `2026-12-03T03:58:54Z` as release `467227831`, from engine
  commit `26662fda8`), proved live by `timeline/verify.py`. The timeline
  README names `current-release-line-0-126` as the entry that opened the
  current line.
- `CONFORMANT_IMPLEMENTATIONS.md` gains a 0.126.1 row, measured at
  `93188b7` with the released macOS arm64 binary; 0.126.0 embeds the same
  commit and is not measured apart. Two runs from fresh checkouts gave
  identical verdicts. The static sweep gives 452/460: the reds of 0.125.2
  and `stdlib/builtins/009`, whose multipart file part 0.126.0 now judges
  at check and refuses under the fixture's `fs.read` entry `./out`
  (`NIKA-SEC-004`). The runtime differential gives 133 agree and
  10 diverge of 189 fixtures: the eight new trace fixtures agree, the
  nine access-harness divergences of 0.125.2 remain, and
  `stdlib/behavioral/012` diverges, because 0.126.0 reports a value that
  holds bytes with its bytes withheld. The lints differential keeps 7/7.
  `run.sh` judges 116 files, five more than at `810bb19`, and gives
  102 PASS, 10 DRIFT, 0 DIVERGENT and 4 BUG: the five route-field cases
  pass, and the four BUGs are those of 0.125.2.

### Fixed · a task that fails on its declared route records the canonical code (2026-12-02)

- The ten `runtime/access-harness` fixtures whose task fails on its declared
  route (`008` to `011`, `013`, `021`, `023` to `026`) recorded the reference
  engine's internal access number as the task's `error_code` (`NIKA-1805`, and
  `NIKA-1804` for the session that dies). They record `NIKA-INFER-001`.
- What it corrects: 05 §Taxonomy ownership already says an engine's internal
  codes never stand in a workflow-visible error in place of the canonical
  form, and a task's error is workflow-visible. A workflow could not name the
  number in `retry.on_codes` or `on_error.on_codes`, whose pattern is the
  canonical one. No chapter changes.
- An admission refusal has no task: its `admission.error_code` keeps the
  engine's execution-access family (`NIKA-1800`..`NIKA-1849`), as before. The
  fixtures' README says which plane records which code, the coverage matrix
  rows follow, and the access contract test and the command adapter's tests
  refuse an internal number as a failed task's code.

### Added · the tool calls a harness seat reported, in the trace (2026-11-30)

- 17 gains `agent_tool_call_observed`
  ([17 §Harness tool-call observations](./spec/17-trace.md#harness-tool-call-observations-additive)):
  one row per tool call a harness seat reported in its turn, asked or not,
  written at its final status or at the turn's end with the last status it
  reported. The `nika/harness-tool-call-observation@1` row holds the call's
  id, kind, title, last status, up to 8 paths and the count of the others,
  the sizes of its raw input and output (never their bytes), the number of
  updates, and whether the harness asked about it.
- Each title and path is bounded as received (a title to 16,384 bytes, a
  path to 4,096), then folded onto one line and masked, a secret's head of
  4 bytes or more at a bound masked, before the display cut: a title shows
  at most 1,024 bytes, its longest head and tail of at most 512 bytes each
  around the count of bytes left out, with no digest. An id is bounded to
  256 bytes and never folded; it is masked where a whole secret occurs in
  it, with no head rule. A `think` call keeps its row but not its title. A
  row the producer withholds is exactly `***`, never a call. A task records
  at most 256 rows; one more frame counts the rows left out.
- The `permit_checked` frame of an ask names the call's `tool_call_id` and,
  like every harness decision, carries the task's attempt and item, so a
  reader joins a decision to its row by task, attempt, item and id. A row is
  the adapter's own report: never a decision, a judgment, or proof that the
  seat reported every call.
- Fixtures: `runtime/trace/026` to `032`, read by the new
  `expected-verify.json.harness_tool_calls` assertion.

### Changed · a secret never declassifies into a route field (2026-11-27)

- 01 §egress now names the **route fields**: a task's `model:`, an `exec:`
  `cwd:`, an `agent:` `images.save:`, the `args.model` of
  `nika:image_generate` and `nika:tts_generate`, and the closed list of
  builtin file-path arguments (`path`, `pattern`, `out`, `input`,
  `inputs[k]`, `data.path`, `image`, `images[k]`, `mask`, `output_dir`,
  `filename_prefix`, `multipart[k].path`, a string `bundle`). A secret that
  reaches one is `NIKA-SEC-006` whatever its `egress:`, a rule for the
  task's own sink or tool included. Every other argument of the same call
  stays a send the `egress:` rules decide. The `NIKA-SEC-006` rows of 05 and
  10 and the registry entry cite the route fields.
- Why: the text said an `egress:` rule sanctions a send to a tool, so a
  reader concluded that `{ to: "nika:write" }` cleared a secret in the
  `path` of `nika:write`. A model id, a directory or a path is written into
  the trace, the task's record and the name of a saved file: it is never a
  secret, and the reference engine refuses it.
- Engine: 0.125.2 refuses the first four families. The builtin file-path
  arguments are refused from the engine release after 0.125.2.
- Corpus: five negatives, `envelope/secrets-route-{task-model, exec-cwd,
  agent-images-save, media-args-model, builtin-path}`. Each declares the
  `egress:` rule for its own sink and expects `NIKA-SEC-006` at check.

### Added · an item row names its child trace (2026-11-26)

- A `for_each` item row ([17](./spec/17-trace.md)) gains `child`: the file
  name, the `trace_id`, of the trace the iteration's child workflow kept.
  Inline rows and paged `task_items` rows carry it alike. [14](./spec/14-composition.md)
  law 8 names it as the per-iteration record of the trace forest, so a
  fan-out of N children cites each of them, a skipped, recovered or
  abandoned iteration included, and a task skipped or recovered under
  `on_error:` keeps its `child` row. A retried child call cites every
  attempt: the row gains `child_attempts` (the earlier attempts' traces,
  oldest first) and each `task_retrying` frame carries the failed attempt's
  `child` row. A reader that does not know the fields keeps them as
  uninterpreted data.
- The corpus case is `conformance/tests/runtime/trace/025-child-trace-citations`,
  a real journal with no model in it. Its two fan-outs end `ok`, `recovered`
  (a child that timed out), `ok` after a retry (`child_attempts`), `failed`,
  `cancelled` (the trace its abandoned child opened) and `never_started`.
  A development build of the reference engine recorded it, from a commit in
  no release yet that its `provenance.json` names. The fixture keeps the
  parent journal alone, and the coverage matrix and the trace tier README name
  it.

### Changed · 08 states what trace collection keeps (2026-11-26)

- 08 §Trace retention, the note on the reference engine's trace
  collection, now states every hold on the evidence of a run. A run counts
  with the child traces it cites ([14](./spec/14-composition.md) law 8):
  the caps and the newest-trace exemption judge root traces, and a child
  goes only with its run. Each workflow's newest failed run is never
  rotated or removed for the size budget, a live journal is never removed
  for the budget, and nothing written after a live run began is rotated or
  budgeted while that run lives. The age cap still applies. No language
  rule changes; [ADR-100](./adr/adr-100-trace-retention.md) keeps its
  accepted text.

### Changed · engine 0.125.2 is the current release (2026-11-26)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line, the
  pre-commit hook example and 00 §Pre-1.0 stability contract name engine
  0.125.2, which embeds this spec at `810bb19`; 0.125.1 and 0.125.0 embed
  `2edc285`. 00's amendment takes the new date. The README's pin example
  reads engine v0.125.2, and its first two commands print `810bb19`.
- The release changes no language rule and keeps machine protocol 2. Its
  `SPEC_PIN` moves from `2edc285` to `810bb19`, so it embeds the argv
  floor's recursive delete of 02 §exec Security, the `NIKA-SEC-009` gate
  credit and the first pack of recipe jobs (the entries below).
- `timeline/timeline.yaml` gains `release-0-125-2` (published
  `2026-11-26T15:26:14Z` as release `459573503`, from engine commit
  `ae2d5f0b7`), proved live by `timeline/verify.py`.
- `CONFORMANT_IMPLEMENTATIONS.md` gains a 0.125.2 row, measured at
  `810bb19` with the released macOS arm64 binary. Two runs from fresh
  checkouts gave identical verdicts. The static sweep, the runtime and
  lints differentials keep every verdict of 0.125.1. `run.sh` judges 111
  files, five more than at `2edc285`, and gives 97 PASS, 10 DRIFT,
  0 DIVERGENT and 4 BUG: the three recursive-delete cases and the two
  choice-gate cases pass, and the four BUGs are those of 0.125.1.

### Changed · engine 0.125.1 is the current release (2026-11-25)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line, the
  pre-commit hook example and 00 §Pre-1.0 stability contract name engine
  0.125.1, which embeds this spec at `2edc285`, as 0.125.0 does. 00's
  2026-11-24 amendment takes the new date. The README's pin example reads
  engine v0.125.1, and its first two commands still print `2edc285`.
- The release changes no language rule and keeps machine protocol 2. It
  implements the argv floor's recursive delete that 02 §exec Security
  states after `2edc285` (the entry below): a recursive delete that leaves
  the working directory is refused, in a `command:` argv and on a
  `shell:` line.
- `timeline/timeline.yaml` gains `release-0-125-1` (published
  `2026-11-25T01:10:08Z` as release `457519878`, from engine commit
  `db136e245`), proved live by `timeline/verify.py`. The timeline README
  names `current-release-line-0-125` as the entry that opened the current
  line, where it still named the 0.124 one.
- `CONFORMANT_IMPLEMENTATIONS.md` gains a 0.125.1 row, measured at
  `2edc285` with the released macOS arm64 binary. Two runs from fresh
  checkouts gave identical verdicts. The static sweep, the runtime and
  lints differentials keep every verdict of 0.125.0. `run.sh` gives
  92 PASS, 10 DRIFT, 0 DIVERGENT and 4 BUG:
  `envelope/sec-exec-blocklist-rm-rf`, a BUG in every earlier
  measurement, now passes. On the corpus at `9f39c5b`, the four
  recursive-delete cases pass.

### Changed · the argv floor refuses a recursive delete that leaves the working directory (2026-11-24)

- 02 §exec Security now states the argv floor of `command:`: it is judged by
  structure (program identity, an interpreter's inline-eval form, and a
  recursive delete), never by joined text. A recursive delete is `rm` with a
  recursive flag or `find` with `-delete`; it is refused when its target is
  absolute (a Windows drive prefix included) or climbs above the working
  directory with `..`. A literal argv is a `NIKA-SEC-001` finding at check
  and the same refusal at run. Every simple command of a `shell:` line
  follows the same rule, whatever separates or precedes it, so `rm -fr /x`
  and `true & rm -fr /x` meet the refusal `rm -rf /x` does. A delete inside the working directory
  stays admitted.
- Why: the exec split of 2026-07-13 (#78) turned
  `envelope/sec-exec-blocklist-rm-rf` from the string `rm -rf /tmp/…` into
  argv, and no normative text described the argv floor the case relies on.
- Corpus: the case keeps its expectation, with its comment rewritten. Three
  twins: `envelope/sec-exec-recursive-delete-escape` (a `..` target,
  refused), `envelope/sec-exec-recursive-delete-inside` (a relative target,
  admitted) and `envelope/sec-exec-shell-recursive-delete-spelling`
  (`rm -fr` on a `shell:` line, refused at run).

### Added · a first pack of recipe jobs (2026-11-24)

- Seventeen job workflows join `examples/`, each with its fixtures under
  `examples/fixtures/<name>/`: `inbox-triage`, `receipt-ledger`,
  `lead-enrichment`, `feed-digest`, `docs-answer-desk`,
  `comfyui-image-chain`, `ci-failure-triage`, `workflow-watchdog`,
  `listing-link-audit`, `source-to-45-locales`, `seo-site-audit`,
  `programmatic-seo-pages`, `qr-art-forge`, `launch-campaign-forge`,
  `quote-compare-decide`, `subscription-renewal-radar` and
  `refund-chaser`. Each runs 21 to 30 tasks in phases (gather, normalize,
  judge, act, report), proves its jq law on hand-computed cases before the
  first model call, keeps state between runs where the job needs it, and
  writes a `run-report.json` built as a value under `out/<name>/`.
- Every file checks with `--native-strict` and no finding on engine
  0.125.0. Sixteen run offline under `--model mock/echo` with the exit their
  header states; `launch-campaign-forge` declares that it cannot (its Codex
  seat over ACP refuses the mock, NIKA-1801) and `qr-art-forge` needs the
  open-source `qrscan` on `PATH`. Some keep the `assert-quarantine` hint.
- `README-jobs.md` lists them, and `manifest.yaml` carries them.

### Fixed · three authoring claims the recipe pack measured false (2026-11-24)

- `CONVENTIONS.md` §8 said an input with `required: false` and a `default:`
  is unreachable from `--var`. A `--var` overrides a declared default
  (01 §inputs), and the engine does so.
- `CONVENTIONS.md` §9.7 said a red last `nika:assert` quarantines `out/`.
  Any failed run moves the files it wrote, under `out/` or elsewhere, to
  `.nika/quarantine/<trace>/`, a red assert anywhere in the DAG or a failed
  jq task alike; a file a `nika:edit` changed stays in place with its
  original under `originals/`, and a failure absorbed by `on_error:` moves
  nothing.
- `README-jobs.md` advised an `on_error: { recover: … }` sample for every
  network step. That fits a read. On an effect (a POST, a send) a recovered
  task settles `success`, so later steps record a send that never happened
  as done: an effect uses `on_error: { skip: true }` and the steps after it
  test `tasks.<id>.status`, or its recovery value says it was not sent and
  is tested.

### Changed · engine 0.125.0 is the current release, and 0.124.5 is recorded (2026-11-24)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line and 00
  §Pre-1.0 stability contract name engine 0.125.0, which embeds this spec
  at `2edc285`, and say where the project stands: 0.125 is the current
  release line, and 0.124.x is the previous one. Work stays focused on
  maintenance, security and the media capabilities workflows need; native
  video is planned for a later release. 00 gains a dated amendment and
  keeps the 2026-10-27 one as history, and the README's family table says
  the frozen editor extension is not qualified with 0.125.
- The release changes no language rule and keeps machine protocol 2. What
  it adds to `nika serve` is engine API: the owner and labels a job
  carries, the listing of jobs, fair admission between owners, a cap on
  the model calls in flight per provider, the retention of settled jobs
  and the retry of a job whose run was lost. Its security fixes bind a
  journaled gate decision to the content it approved, refuse to start an
  MCP server on a host with no OS sandbox (`NIKA-1710`), credit a `choice`
  or `input` gate under `NIKA-SEC-009` only when the guarded task tests
  its answer, and keep the agent kit's shell hook, when the `nika` binary
  is missing, from refusing commands outside a Nika project.
- Engine 0.124.5 (2026-11-20), the first engine release published from
  `nika-open/nika`, embeds `25078e7`, the commit that recorded 0.124.4.
  It changes no language rule: it moves the engine's addresses to
  `nika-open` and moves `quinn` past three QUIC advisories. The README,
  CONTRIBUTING, 00 and 07 name it with the other 0.124 releases.
- The README's pin example reads engine v0.125.0, and its three commands
  print `2edc285`. 07 §Editor tooling and `llms.txt` give the `2edc285`
  schema address for engine 0.125.0. The schema at `2edc285` is the one at
  `25078e7`, `66dbdd6` and `5a579bc`, byte for byte, and the address
  serves the same bytes.
- `timeline/timeline.yaml` gains the dated entries `release-0-124-5`,
  `release-0-125-0` (published `2026-11-24T16:24:20Z` as release
  `457015659`, from engine commit `1261da75a`) and
  `current-release-line-0-125`, proved live by `timeline/verify.py`.
- `CONFORMANT_IMPLEMENTATIONS.md` gains a 0.125.0 row, measured at
  `2edc285` with the released macOS arm64 binary, and a 0.124.5 row,
  measured at `25078e7`. Two runs from fresh checkouts gave identical
  verdicts, and every fixture keeps the verdict of 0.124.4: static sweep
  453/460, runtime 126 agree and 9 diverge, lints 7/7, `run.sh` 91 PASS,
  10 DRIFT, 0 DIVERGENT and 5 BUG.

### Changed · `NIKA-SEC-009` credits a choice or input gate only where its answer is tested (2026-11-24)

- 05 said any blocking `nika:prompt` (no `default:`) that dominates the
  egress clears the lethal trifecta, whatever its mode. A `choice` or
  `input` question answers with text, and an egress task that only waits on
  it with `after:` runs whatever the answer, the declining one included. The
  new [10 §The credited gate](./spec/10-authority.md#the-credited-gate-normative)
  states the rule: a `confirm` gate counts by its position; a `choice` or
  `input` gate counts only in front of an egress task that tests its answer
  in `when:` (directly or through a `nika:jq` stage), and an `input` gate
  also in front of a `nika:` tool call that sends only the typed answer; a
  gate of any mode with `on_error:` or `for_each:` counts in front of none.
  The 05 row and the registry entry name it.
- Corpus: `envelope/trifecta-choice-gate-untested` (refused) and
  `envelope/trifecta-choice-gate-tested` (clean). No earlier corpus case or
  example uses a `choice` or `input` gate, so no verdict moves.
- The reference engine follows this rule on `main` since
  [nika-open/nika#1908](https://github.com/nika-open/nika/pull/1908). The
  engine's `SPEC_PIN` is `2edc285`, before this change; its next bump brings
  it.

### Changed · a gated example's effects read the answer (2026-12-08)

- `weekly-radar`, `incident-war-room` and `ceo-monday-brief`: every effect
  binds `tasks.approve.output` and runs only on `true`. The two record tasks
  keep their terminal edge: the edge says when to look, the answer says
  whether.

### Changed · the Nika repositories moved to the `nika-open` organization (2026-11-20)

- The Nika repositories moved from the GitHub organization `supernovae-st`
  to `nika-open` by repository transfer: history, issues, pull requests and
  releases moved with them, and GitHub redirects the old addresses. The
  README, AGENTS, CONTRIBUTING, QUICKSTART, CITATION.cff, 07 §Editor tooling
  and §Claiming conformance, the registry contract, the runner protocol,
  `llms.txt` and `llms-full.txt` give the `nika-open` addresses, the
  `nika-open/tap` Homebrew tap and the `@nika-open/nika` npm package. The
  `bookmark-triage` example fetches `https://github.com/nika-open/nika`.
- The schema address 07 §Editor tooling pins at `66dbdd6` for engine
  0.124.4 reads `raw.githubusercontent.com/nika-open/nika-spec/…` and serves
  the same bytes. The schema `$id` and every rule, fixture and verdict are
  unchanged.
- Records keep the address of their day: released sections of this file,
  ADRs, timeline entries, conformance fixtures and findings, the superseded
  rows of `CONFORMANT_IMPLEMENTATIONS.md`, the retired Project archive's
  identities and the provenance of the estate projection still name
  `supernovae-st`.

### Changed · engine 0.124.4 is the current release (2026-11-12)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line and 00
  §Pre-1.0 stability contract name engine 0.124.4, which embeds this spec at
  `66dbdd6`. Engine 0.124.3 embeds `5a579bc`, engine 0.124.2 embeds
  `b4c692f`, and engines 0.124.0 and 0.124.1 embed `5cd95cd`. 00's
  2026-10-27 amendment keeps its wording and adds 0.124.4. The release
  changes no language rule: it adds a standing cost rule that an operator
  gives `nika serve` at startup (`--cost-policy`), which is engine API,
  ends a late session offer as its own deadline, and moves a dependency
  past a security advisory.
- The README's pin example reads engine v0.124.4, and its three commands
  print `66dbdd6`. 07 §Editor tooling and `llms.txt` give the `66dbdd6`
  schema address for engine 0.124.4: the released 0.124.4 binary's
  `nika spec --schema` prints the same bytes, which are also the bytes at
  `5a579bc` and `b4c692f`.
- `CONFORMANT_IMPLEMENTATIONS.md` lists engine 0.124.4 at `66dbdd6`,
  measured with the released binary in two runs from fresh checkouts.
  `66dbdd6` changes no fixture, schema or example of `5a579bc`, and the
  released 0.124.3 binary, run the same way on the same tree, gives the
  verdict of 0.124.4 on every fixture. No level is claimed at that
  commit, and the 0.124.3 row stays as history. The pre-commit usage
  comment pins the engine's `nika-check` hook at `v0.124.4`; the engine's
  hook file is unchanged since `v0.123.0`.
- `timeline/timeline.yaml` gains the dated entry `release-0-124-4`. The
  release line is unchanged, so no milestone is added and no gate changes.

### Changed · engine 0.124.3 is the current release (2026-11-10)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line and 00
  §Pre-1.0 stability contract name engine 0.124.3, which embeds this spec at
  `5a579bc`. Engine 0.124.2 embeds `b4c692f`, and engines 0.124.0 and
  0.124.1 embed `5cd95cd`. 00's 2026-10-27 amendment keeps its wording and
  adds 0.124.3. The release changes no language rule: it adds a
  `nika serve` route that reads what a workflow's declared ACP route
  offers, which is engine API.
- The README's pin example reads engine v0.124.3, and its three commands
  print `5a579bc`. 07 §Editor tooling and `llms.txt` give the `5a579bc`
  schema address for engine 0.124.3: the released 0.124.3 binary's
  `nika spec --schema` prints the same bytes, which are also the bytes at
  `b4c692f`.
- `CONFORMANT_IMPLEMENTATIONS.md` lists engine 0.124.3 at `5a579bc`,
  measured with the released binary in two runs from fresh checkouts.
  `5a579bc` changes no fixture, schema or example of `b4c692f`, and
  0.124.3 gives the verdict of the 0.124.2 row on every fixture. No level
  is claimed at that commit, and the 0.124.2 row stays as history. The
  pre-commit usage comment pins the engine's `nika-check` hook at
  `v0.124.3`; the engine's hook file is unchanged since `v0.123.0`.
- `timeline/timeline.yaml` gains the dated entry `release-0-124-3`. The
  release line is unchanged, so no milestone is added and no gate changes.

### Changed · engine 0.124.2 is the current release (2026-11-10)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line and 00
  §Pre-1.0 stability contract name engine 0.124.2, which embeds this spec at
  `b4c692f`, the commit that adds `run.access.service_tier`. Engines 0.124.0
  and 0.124.1 embed `5cd95cd`. 00's 2026-10-27 amendment keeps its wording
  and adds 0.124.2.
- The README's pin example reads engine v0.124.2, and its three commands
  print `b4c692f`. 07 §Editor tooling and `llms.txt` give the `b4c692f`
  schema address for engine 0.124.2: the released 0.124.2 binary's
  `nika spec --schema` prints the same bytes.
- `CONFORMANT_IMPLEMENTATIONS.md` lists engine 0.124.2 at `b4c692f`,
  measured with the released binary. The static sweep gains the ten
  `core/envelope/056` to `065` fixtures and passes them. Of the ten new
  behavioral fixtures, `runtime/access-harness/018` to `027`, five agree,
  each a refusal before the first prompt, and five diverge, each for a
  reason the row names. Nine behavioral fixtures diverge in all, the four
  of the 0.124.1 row among them, and on the fixtures both trees share
  every verdict is the one 0.124.1 gives. No level is claimed at that
  commit, and the 0.124.1 row stays as history. The pre-commit usage
  comment pins the engine's `nika-check` hook at `v0.124.2`; the engine's
  hook file is unchanged since `v0.123.0`.
- `timeline/timeline.yaml` gains the dated entry `release-0-124-2`. The
  release line is unchanged, so no milestone is added and no gate changes.

### Added · a Claude Code entry that loads `AGENTS.md` (2026-11-10)

- `CLAUDE.md` is a thin entry that makes Claude Code load `AGENTS.md`, which
  stays the vendor-neutral agent entry. It carries no guidance of its own.

### Added · a service tier for the access route (2026-11-10)

- `run.access` gains `service_tier` ([01 §run](./spec/01-envelope.md#runaccess--runreasoning--the-route-and-the-native-effort-normative)):
  the serving speed asked of the route, a closed vocabulary of two words,
  `standard` and `fast`. A route binds each word to its own native control
  and the engine applies exactly that control, or refuses before any
  inference request. A word is never translated into another model, another
  effort or another route's control, and `fast` is never served as
  `standard`. Omitted, the route keeps its default tier and nothing else
  changes: the same file parses, runs and resumes as it did.
- The tier is applied after the model and the effort, and the configuration
  read back before the first prompt must hold all three. A run that declares
  a tier records what the route offered, what was transmitted and what was
  confirmed. The tier carried on the turn itself and the tier the provider
  reports stay unknown until a witness attests them.
- An engine that predates the key refuses it as an unknown `run.access` key
  in both parse modes. It never ignores it.
- Fixtures: `core/envelope/056` to `065`. `039`'s note names the widened key
  set.
- Runtime fixtures: `runtime/access-harness/018` to `027`. Over ACP each
  word is applied after the model and the effort and read back before the
  first prompt, and an omitted tier sends no selection and records no fact.
  A tier is refused with zero prompts when the selected model does not offer
  it, when the read-back does not hold it, or when the session can only
  acknowledge a model request. `standard` is never assumed where only `fast`
  is offered. A route that binds no tier refuses it at admission, before any
  inference request.
- The access adapter and its scripted ACP peer execute those fixtures for
  the reference engine's `codex` route, whose own option is `fast-mode`
  (`on` for `fast`, `off` for `standard`). A route world lists a model's
  tier offer in the language's words, `observed` reports the word the peer
  held before its first prompt, and the receipt keeps six tier facts apart
  ([access-harness contract](./conformance/tests/runtime/access-harness/README.md)).
  A selection that resets a tier applied before it, a boolean tier option
  and resume under a changed tier have no fixture yet. LAW-CONF-0501
  declares them as debt.

### Changed · engine 0.124.1 is the current release (2026-10-28)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line and 00
  §Pre-1.0 stability contract name engine 0.124.1, which embeds this spec at
  `5cd95cd`, as 0.124.0 does. 00's 2026-10-27 amendment keeps its wording
  and adds 0.124.1.
- The README's pin example reads engine v0.124.1, and its three commands
  print the same lines. 07 §Editor tooling and `llms.txt` give the `5cd95cd`
  schema address for engines 0.124.0 and 0.124.1: the released 0.124.1
  binary's `nika spec --schema` prints the same bytes.
- `CONFORMANT_IMPLEMENTATIONS.md` lists engine 0.124.1 at `5cd95cd`,
  measured with the released binary: the counts and the reds of the 0.124.0
  row, fixture by fixture. No level is claimed at that commit, and the
  0.124.0 row stays as history. The pre-commit usage comment pins the
  engine's `nika-check` hook at `v0.124.1`; the engine's hook file is
  unchanged since `v0.123.0`.

### Changed · engine 0.124.0 is the current release (2026-10-27)

- The README, CONTRIBUTING, SECURITY, the QUICKSTART status line and 00
  §Pre-1.0 stability contract name engine 0.124.0, which embeds this spec at
  `5cd95cd`, and say where the project stands: 0.124 is the current release
  line. Work stays focused on maintenance, security and the media
  capabilities workflows need; native video is planned for 0.125. 00 gains
  a dated amendment and keeps the 2026-10-23 one as history.
- The README's pin example reads engine v0.124.0 (`5cd95cd`), the family
  table says the frozen editor extension is not qualified with 0.124, and
  the TypeScript link says that each `@supernovae-st/nika` version bundles
  the engine of the same number instead of naming 0.123.0.
- 07 §Editor tooling and `llms.txt` give the schema address pinned at
  `5cd95cd` for engine 0.124.0. The `6390b08` copy they named flags
  `nika:image_compose` and an agent's `images:`, which 0.124.0 accepts.
- `CONFORMANT_IMPLEMENTATIONS.md` lists engine 0.124.0 at `5cd95cd`,
  measured with the released binary: static sweep 443/450 (core 267/268,
  stdlib surface 109/115), runtime differential 121 agree · 4 diverge ·
  0 engine errors with 46 of 171 unsupported, lints 7/7. No level is
  claimed at that commit, and every red is named. The 0.123.0 row stays
  as history. The pre-commit usage comment pins the engine's
  `nika-check` hook at `v0.124.0`.

### Changed · a media builtin's `cost_usd` may come from a dated price catalog (2026-10-27)

- `nika:image_generate` and `nika:tts_generate` report a non-null `cost_usd`
  with `cost_basis`, the origin of the figure: the provider's own exact
  report (`provider_reported`, xai's cost ticks), or the engine's dated
  price catalog applied to what the provider reported or billed:
  `catalog_rate_x_usage` (token rates × the usage the responses reported, a
  response that reported none adding its images at the price per image),
  `catalog_price_x_images` (the price per image × the images delivered, when
  no response reports usage; the requested size class and quality, or the
  highest the catalog lists for what the request leaves open, never below)
  or `catalog_rate_x_characters` (the rate per character × the characters a
  speech request sent). A catalog figure also carries `cost_as_of`, the date
  its rates were read from the provider's public price page. When neither a
  report nor the catalog yields a figure (an unpriced model, or a model
  priced by tokens only whose response reports no usage), `cost_usd` stays
  `null` with no marker, never an estimate dressed as truth and never a
  zero. The catalog is engine data, not language surface; the
  spend-honesty law (07, law 5) is what a figure must carry. Prose only: no
  schema, fixture or language change.

### Changed · a vision file is a read inside `permits.fs.read` (2026-10-27)

- An `infer:` `vision:` entry `{ source: file, path: <path> }` is a read
  whose bytes reach the provider, the class of `nika:read`, of a `skills:`
  file and of a project file
  ([02 §Vision inputs](./spec/02-verbs.md#vision-inputs--vision-normative)).
  Its path must be admitted by `permits.fs.read`, judged before the file is
  opened: `NIKA-AUTH-006` under an absent block, `NIKA-SEC-004` outside a
  declared one, at check for a literal path or a whole bare `const`
  reference, at run for a rendered one. Before, the file was read with no
  boundary judgment, under an absent block and under `permits: {}` alike.
- A `source: url` entry stays outside the capability categories: the
  provider fetches it and Nika never does, so it needs no `fs` or
  `net.http` grant.
- 10 §the effect vocabulary lists the files whose bytes reach a model among
  the `fs` carriers, and an `infer:` is pure compute only when it reads no
  file; 01 §permits says the same of `permits: {}`.
- Whatever form a vision path takes, a boundary that admits no read at all
  (no block, `permits: {}`, a block with an empty `fs.read`) refuses it at
  check: which file a rendered path names is the run's, whether any read is
  granted is known before the run.
- A granted file that cannot be read fails the task with the read's own
  code, `NIKA-BUILTIN-READ-001` when no file is there and `-002` for any
  other read failure, before any provider call.
- The `vision:` entries are provider-egress sinks of the task: a secret in a
  URL or a file path is the `infer` leak (`NIKA-SEC-006`, 01 §egress and the
  `NIKA-SEC-006` rows), and untrusted content that picks an entry reaches
  the task's answer (`NIKA-SEC-009`).
- `nika check --infer-permits` lists every workspace vision path; a path
  that escapes the workspace is named for review, never printed as a grant.
- A workflow that names a vision file under an absent block, or outside its
  `fs.read`, is now refused. This breaking change requires the reference
  engine's next MINOR, 0.124.0, and its paired changelog entry.
- Fixtures: `core/authority/041` to `046`, `052` to `054`,
  `runtime/permits/009`. The reference runner judges a literal or
  bare-const vision path as an fs read (the absent-block requirement, the
  declared read boundary and the inferred block) and any vision file under a
  side that admits no read.

### Changed · an image save is a same-path mutation (2026-10-27)

- `images: { save: }` names at most four files: the path, then image *n*
  at its `-n` sibling (`banner-2.png` to `banner-4.png`); a turn that
  delivers a fifth image (one whose bytes arrived) fails the task before any
  file is written
  ([02 §Harness images](./spec/02-verbs.md#harness-images--images-normative)).
  At check all four are judged against `permits.fs.write` for a literal or
  whole bare `const` path, so an exact-file grant that holds only the first
  image is refused, and the inferred block lists all four. A save of any
  form under a boundary that admits no write is refused at check. At run,
  every path is fitted lexically before the first write, then judged on its
  resolved form before its own write.
- The same-path law (10 §the effect vocabulary · `NIKA-SEC-012`) names the
  save: two unordered saves of one path, a `for_each` save of one path, and
  a save beside an unordered mutation of one of its siblings are refused,
  as the reference engine already refuses them (nika#1850).
- Fixtures: `core/authority/047` to `051`, `055` and `056`.

### Added · native image composition and keyless speech (2026-10-26)

- `nika:image_compose`, the 30th builtin (stdlib §Media graduate #5): an
  ordered list of 1..=64 PNG inputs becomes one PNG artifact, laid out as a
  `grid` (columns and rows derived from the count when absent), a `row` or a
  `column`. Each image is placed at its own size (`scale: none`), scaled to
  fit its cell with the aspect kept (`fit`), or scaled and center-cropped
  to fill it (`fill`), with `gap`, `padding` and a `background` colour. The
  geometry is normative integer arithmetic, scaling is `image_fx`'s
  `resize` (`filter: auto`), alpha is composited over the background, and
  the artifact is byte-identical for identical input bytes and args: the
  recipe `image_compose/v1` rides the PNG tEXt chunk and outputs carry
  path, sha256, width and height, never bytes. Caps (each input's side,
  the summed input pixels, each scaled `fit` / `fill` box and the canvas)
  fail `NIKA-BUILTIN-IMAGE_COMPOSE-005` from the headers before any
  decompression, an input with a second IHDR is `-004`, and an input count
  outside 1..=64 is `-001`; the errors are `-001..006`, `image_fx`'s
  ladder. Every literal input is an `fs.read` a static checker judges, and
  a literal `out:` an `fs.write` (stdlib fixtures 071-079). This is the
  composition workflows borrowed from `exec magick montage`.
- `nika:tts_generate` `provider: system`: the host's own synthesizer,
  keyless and offline (macOS `/usr/bin/say`, Linux `espeak-ng` on the
  engine's `PATH`). The engine starts it itself as part of the builtin, so
  the workflow needs no `permits.exec`; the audio lands under
  `output_dir:` through `permits.fs.write`, the text is spoken as text
  (every `[[` markup delimiter is broken before it reaches the program),
  the audio is capped at 64 MiB, the journal records the start
  as a `permit_checked` frame with `plane: builtin` (spec 17), and the call
  reports unpriced local work (`cost_usd: null` · `cost_unpriced:
  local_model`). Any other host, or a missing program, fails `-002` naming
  what is missing; there is no fallback to another provider. This replaces
  `exec /usr/bin/say` in a workflow.

### Fixed · a streamed WAV's duration counts the bytes present (2026-10-26)

- A WAV `data` chunk that declares more bytes than the payload carries (a
  streamed header's `0xFFFFFFFF` placeholder) now counts only the bytes
  present, so `tts_generate`'s `duration_ms` is the real length, never the
  89478485 ms a streamed OpenAI narration reported.

### Added · an agent application's images as task values (2026-10-26)

- `agent:` gains `images:` ([02 §Harness images](./spec/02-verbs.md#harness-images--images-normative)).
  On a seat (`run.access.protocol: acp`), the images the application
  generates during the task's turn become `.output.images`, beside the final
  message at `.output.message`; each entry carries `index`, `path`, `sha256`,
  `size_bytes`, `mime_type`, `width` and `height`. Only bytes received on the
  task's own session count. A path the application reports, such as a folder
  of generated images that every session shares, is never opened. Before,
  a workflow had to ask the application to copy its image out of that shared
  folder, and the copy could be another session's image.
- `images: { save: <path> }` has the engine write the received bytes in the
  project, judged against `permits.fs.write` before any byte
  (`NIKA-AUTH-006` · `NIKA-SEC-004`). A task whose session delivered no image
  fails the new `NIKA-AGENT-007` instead of succeeding with nothing written.
  The trace observation of a written image carries `saved_path`
  ([17](./spec/17-trace.md#harness-image-observations-additive)).
- `images:` on a route without a seat is refused before the first request.
- Fixtures: `core/verbs-shape/029`, `030`, `core/authority/039`, `040`. The
  reference runner judges a literal `images.save` path as an fs write.

### Changed · structured output on a subscription seat (2026-10-26)

- The `structured_output` property of the
  [subscription harness meet](./spec/02-verbs.md#subscription-harness-access-normative)
  is met by the adapter's own level or, for JSON and JSON Schema, by the
  engine validating the terminal answer under the `schema` law: an answer
  that does not validate is never the task output (`NIKA-INFER-002`), and
  each repair is a new request that meets the four properties again.
  A seat whose adapter enforces no schema can now serve an `infer:` task
  with `schema:` instead of refusing it before any request.

### Fixed · a mock rehearsal is not called offline (2026-10-26)

- `--model mock/echo` replaces the model, not the network: a `nika:fetch`
  step still reaches its host (nika#1605). The pack called that rehearsal
  offline: « remains offline » in ten templates, « Offline by default » in
  `examples/README-jobs.md`, « the offline seat » in `templates/README.md`
  and the `nika try` lines of the README. They now say what is true: on the
  mock model, zero keys and no model call, and a fetch step still reaches
  its host.
- The files that reach the network say what their rehearsal reaches:
  `release-radar`, `seo-content-brief`, `deep-research-brief`,
  `website-brief` (its crawl of `example.com` is real),
  `api-upload-and-create`, `gate-and-act` and eight more.
  `ceo-monday-brief` no longer says its news host resolves nowhere
  (`hn.algolia.com` answers). Two recovered values change their label,
  `(stand-in · no market signal was fetched)` and
  `MacBook Air (rehearsal sample)`; no task, permit or schema changes.
- Files with no network effect keep their offline claims, which are true.

### Changed · the timeline records the reference release (2026-10-24)

- `timeline/timeline.yaml` gains two dated entries, each re-proven by
  `timeline/verify.py`: the Connectome stops being a launch condition
  (2026-10-08, D-2026-10-08-N1) and 0.123 becomes the reference release with
  the project in maintenance (2026-10-23). The forward gates keep their
  titles, conditions and notes; each gains a dated `amended:` note, and the
  ones that planned a 1.0 now say it is not scheduled.
- `verify.py` refuses an `amended:` note that is not `YYYY-MM-DD · <note>`,
  is out of date order or is dated ahead of today.

### Fixed · the retired Project archive points at the public door (2026-10-24)

- `project/` sent readers to a private planning workspace that outside
  readers cannot open (its README, manifest, CLI, verifier and skill). It
  now says planning is tracked privately and points at the public issues;
  the offline verifier requires that door and refuses a private planning
  URL, and a test keeps every file of the archive free of one. The
  timeline links in the archive's projections go to the docs page.

### Changed · the maintained line in the governing texts (2026-10-24)

- 00 §Pre-1.0 stability contract gains a dated amendment: engine 0.123.0
  is the reference release, no engine 1.0.0 is scheduled, and in the
  maintained line the grammar changes only through recorded fixes, each
  with its fixtures. The contract below it is kept as written, and the
  overview no longer says the engine's semver runs toward a 1.0 release.
- NEP-0000 carries a dated status note (dormant, no pre-freeze scheduled),
  CONTRIBUTING names the door in use, and SECURITY stops promising fixes
  to a "latest tagged release" this repository never had.
- The closing section of this file (Why no 0.0.x) and `schemas/README.md`
  still planned a `0.1.0` GA. Each gains a dated note that no GA is
  scheduled; the plan is kept as history.

### Changed · the README describes the reference release (2026-10-24)

- Status names engine 0.123.0 as the open-source reference release, the
  spec commit it embeds (`6390b08`) and the maintenance that follows; it
  no longer promises a v0.1.0 GA or ties the language's stability to an
  engine 1.0.0, which is not scheduled. The timeline link goes to the docs
  page that renders it, with its forward gates labelled as history.
- The engine clips load from the `v0.123.0` tag instead of a moving
  `main`. Each caption keeps its true capture version (0.121.0) and says
  what 0.123.0 prints for the same commands, checked by re-running them;
  the text capture of `nika check hello.nika` is re-taken on 0.123.0. The
  four clips the README links rather than embeds are labelled with their
  capture version too, and the gallery link adds that 0.123.0 lists 36
  jobs where the clip, captured with 0.121.0, shows 35.
- The family table describes the editor extension as the other
  repositories do: frozen at 0.120 and not qualified with 0.123, with
  `nika lsp` and the JSON Schema to use instead.
- Step 1 creates a virtual environment first: on Homebrew Python a bare
  `pip install` stops with `externally-managed-environment`.
- The pin example reads engine v0.123.0 (`6390b08`), and the related links
  skip the nika.sh pages that only redirect to the docs.

### Fixed · QUICKSTART counts (2026-10-24)

- The QUICKSTART said 5 variable namespaces two sections before saying 6
  (`run` joined on 2026-10-12) and 6 templates where the pack ships 22.
  Both now carry canon markers, so the projector keeps them true. Its
  status line names the spec version engine 0.123.0 embeds instead of an
  unbalanced « GA hardening » note.

### Fixed · the schema address editors use (2026-10-24)

- 07 §Editor tooling shows the modeline at the schema's own `$id`,
  `https://nika.sh/spec/v1/workflow.schema.json`, which the examples, the
  templates and `nika init` already use. It says that this address serves
  a copy published with the website, and that the copy can lag: on
  2026-10-24 it served the 2026-09-18 revision, which flags
  `nika:remove_file`, the `{ file: }` forms and `for_each.max_items` in a
  valid workflow. For the exact schema an engine embeds it names
  `nika spec --schema` offline and the address pinned at the spec commit
  online (`6390b08` for engine 0.123.0). The per-minor address it describes
  as the target (`nika.sh/schema/v0.1/…`) is marked as not served: it
  answers 404, and a reader who copied it got no schema. The normative
  paragraph keeps its law and its two causes.
- `llms.txt` gives agents the same address with the same warning, and both
  llms files now carry 17 · Trace, which they left out.

### Fixed · pre-commit hooks a consumer can install (2026-10-24)

- `nika-check-strict` ran `nika check --strict`, a flag the engine rejects,
  so the hook failed on every commit; it runs `nika check --native-strict`.
  The usage comment pinned `rev: v0.1.0`, a tag this repository never had:
  it now points `nika-check` at the engine's maintained hook (`v0.123.0`)
  and says to pin this repository's hooks at a commit SHA.

### Fixed · the human-gate twin obeys the consent law (2026-10-24)

- `conformance/envelope/trifecta-human-gate-dominates.nika` declares
  `check-pass (static only)`, yet both the reference oracle and engine
  0.123.0 refused it with `NIKA-SEC-014`: a « no » skips `ingest`, the
  skipped value reads null on the `with:` edge, and `exfil` still attempted
  its notify. `exfil` now consumes the gate's answer itself; both oracles
  accept the file, and `conformance/run.sh` scores the trifecta pair
  PASS=2. The registry records the rest of the corpus run.

### Changed · engine 0.123.0 in the conformance registry (2026-10-24)

- `CONFORMANT_IMPLEMENTATIONS.md` lists the reference release, measured with
  the released binary at `6390b08`: static sweep 414/421 (core 247/248),
  runtime differential 124 agree · 0 diverge · 46 unsupported of 170,
  lints 7/7. It earns no level claim at that commit, and each red is named
  with every cause the binary reports: `stdlib/hash/002` is refused for its
  signing arguments and, with `NIKA-SEC-006`, for a secret key with no
  `egress:` sanction, a cause that is the fixture's. The `conformance/run.sh`
  corpus run is recorded file by file; the three corpus files both oracles
  refuse at check use shapes the language no longer accepts and can be
  repaired statically. The 0.106.1 row stays as history.
- "How to be listed" and the runner protocol stop pointing at a native
  `conformance` subcommand: no engine ships one, 0.123.0 included, and the
  maintained line plans none. The suite is driven by `conformance/run.sh`,
  `scripts/parity-sweep.sh` and `scripts/runtime-differential.py`.

### Fixed · the lints differential measures again (2026-10-24)

- `scripts/lints-differential.py` handed the engine `input.yaml`, which the
  engine has refused as a program since the `.nika` hard cut. The reply was
  a parse-fatal report with no hints, read as silence: the clean fixtures
  "agreed" without being measured and the firing ones diverged. Fixtures
  are now staged as `input.nika` with their side files in a throwaway
  directory, a parse-fatal report counts as an engine error, and the
  `egress` hints the eg001 fixtures expect are read through the same door.
  On engine 0.123.0: 7 measured, 7 agree, 25 NO-DOOR.

### Fixed · the showcase tiers the docs count (2026-10-24)

- `scripts/showcase-projector.py` reads each job's tier from its
  `# showcase · T<n>` banner. It sliced the tier from a `t2-` filename
  prefix that the flat `examples/` path no longer has, so the projected
  `_showcase.mdx` always said 0 starters, 0 chains, 0 fan-outs and 0 epics.
  A job without the banner now stops the projector, in CI too, and a test
  pins the reading.

### Fixed · two jobs on their refused paths (2026-10-24)

- `examples/release-notes.nika` no longer drafts notes from a sample log when
  `git log` fails. Where git cannot be read (no such tag, not a repository,
  or a refused command, as under the macOS sandbox in 0.123.0), `history`
  recovers a notice that names the failure, and `notes`, `changelog` and
  `announce` close on it; before, the sample commits reached
  `out/CHANGELOG.md` and, with `announce=true`, the team. The sample log is
  now an explicit rehearsal (`--var rehearse=true`), never announced.
  `changelog` and `announce` bind the whole `notes` value before reading a
  field of it, and each effect consumes the gate's answer itself, so
  `nika check` reports no hint.
- `examples/pr-review-fanout.nika`: `reviews` closes when `files` is skipped.
  A « no » at the gate made the fan-out fail (`NIKA-VAR-006`, for_each over
  null), blocked `merged`, `summary` and `save`, and exited 1. Both answers
  now exit 0; the graph and its waves are unchanged.

### Fixed · model ids a reader can paste (2026-10-24)

- The swap hints, the chapter examples, the QUICKSTART and the providers
  stdlib name ids the 0.123.0 catalog resolves and prices, Moonshot aside
  (below): `groq/llama-3.3-70b-versatile` (`groq/llama-3.3-70b` is
  refused: Cerebras serves that model), `mistral/mistral-large-latest` and
  `mistral/mistral-small-latest` (the bare names are uncatalogued and
  unpriced, so a `--max-cost-usd` run refuses them with `NIKA-1709`),
  current Anthropic, DeepSeek, Gemini and xAI ids in place of retired ones,
  and `nvidia/meta/llama-3.1-70b-instruct` in place of the unpriced
  `nvidia/deepseek-ai/deepseek-r1`.
- The Moonshot section's example and default were `moonshot/kimi-k3`, which
  the catalog does not list. It now names the two ids the catalog lists,
  `moonshot/kimi-k2` (its default) and `moonshot/kimi-k2.5`, and says that
  engine 0.123.0 prices no Moonshot model, so a `--max-cost-usd` run refuses
  any of them with `NIKA-1709`.
- Names stay pass-through. `nika catalog` lists the ids an engine knows,
  priced or not (it lists `xai/grok-3`, which 0.123.0 does not price);
  `nika check` reports whether a task's model is priced.

---

## [0.2.0-draft] — 2026-10-19 · embedded in engine 0.123.0 (spec `6390b08`)

The reference engine 0.123.0 (published 2026-10-23) embeds this spec at
commit `6390b08eb9791ce49c63ee17f8466fab118cadb8`: its `SPEC_PIN` and the
pack's `SPEC_SHA` both name it, and `nika check --json` reports it offline
as `spec_sha`.
`VERSION` reads `0.2.0-draft`. Engine 0.123.0 is the open-source reference
release; after it the project is maintained (security fixes, bug fixes and
compatibility). Every entry from here down to `[0.1.0-draft]` is in that
pack. This repository carries no release tag; the commit is the identity.

### Also in this pack · merged without an entry (2026-10-12 → 2026-10-19)

- **A registry child is refused at check until it can run** (#376): a
  pinned `registry:owner/name@version` child passed the check, yet no
  registry child resolves before the run, which refuses it. The check now
  refuses it with `NIKA-COMP-001`, as the run does; a filesystem child is
  the form today. The verbs and composition chapters, lessons 10 and 15
  and the authoring guide show a child call with its target instead of an
  empty `invoke: { workflow: }`, and the failure text of `NIKA-SEC-001`
  shows a complete `on_error: { recover: … }`.
- **A prompt or system text may live in a project file** (#377): `prompt:`
  and `system:` on `infer` and `agent` accept `{ file: <path> }`, a new
  language form. The path is static and relative, stays inside the project
  root and is read at compose time under the workflow's `permits.fs.read`;
  the text is judged exactly as the same text written inline (02 §Project
  files). Its three codes became `NIKA-FILE-001/002/003` in #383. A linter
  warns `egress/001 private-key-in-prompt` on a PEM private key in a
  prompt, inline or from a file.
- **The project schema states what both `nika.yaml` readers accept**
  (#378): `schemas/project.schema.json`, which
  `nika spec --schema --project` prints, now refuses what both readers
  refuse: a beat without `plafond` and `manqué`, a plafond or ceiling of
  zero, a `décalage` other than `hash`, a `jusqu_au` that is not an ISO
  date, a suspension without its reason and date, and empty `traces` or
  `registry` blocks. It spells the project name as the readers do, and its
  cadence examples carry their zone.
- **The chapters show only examples the checker accepts** (#380): every
  complete workflow passes `nika check`, inline forms are the mappings the
  parser reads, and the QUICKSTART teaches `permits:` at the first step that
  needs it and cites `NIKA-VAR-021`.
- **The workflow schema tells the parser's truth** (#381): `when:` reads
  `inputs`, `const` and `with`; the `infer` and `agent` numbers are literals
  with the parser's bounds; `for_each.max_items` is documented; the withdrawn
  `vault` secret source left the enum and the examples; a retired version tag
  such as `v1` is refused; 03 and the providers stdlib state the 600 s
  deadline of a buffered call.
- **A beat says what it catches up** (#382): `rattraper` fires the latest
  missed slot, `{ rattraper: N }` up to the N latest, `rattraper-une-fois`
  one run for the whole silence, `sauter` none; activation shows the worst
  spend the policy allows.
- **One `NIKA-FILE` namespace** (#383): the prompt-file codes become
  `NIKA-FILE-001/002/003`, for every project file a workflow reads by path.
- **A sixth namespace, `run`** (#385): read-only facts tell a run the instant
  it serves (`run.scheduled_for`) and the silence it covers (`run.missed`).
- **A structured-output schema may live in a project file** (#386):
  `schema: { file: <path> }` on `infer` and `agent`, under the project-file
  laws (`NIKA-TYPE-007` otherwise).
- **Provider presentation order** (#387): `presentation.providers_order`
  lists the local providers first, then Mistral, Hugging Face, OpenAI, xAI
  and Anthropic, then the rest alphabetically.
- **An operator stop, in flight** (#388): 13 states that an MCP call under
  way is stopped and named in `stopped_calls`, while other in-flight work
  completes and is counted.
- **Pricing witnesses** (#390): the three cost-replay trace witnesses are
  re-recorded for the 2026-10-12 pricing table (`nika/model-pricing@1.3`).

### Fixed · the MCP revisions the canon claims (2026-10-12)

- `canon.yaml` `mcp.protocol_versions` no longer lists `2026-07-28`, and its
  latest is `2025-11-25`. The engine listed that revision but never spoke it:
  the final 2026-07-28 text has no `initialize` handshake (`server/discover`
  replaces it) and none of its requirements were implemented. The
  `mcp.protocol.2026_07_28` row leaves `canon/features.yaml` with no
  tombstone, because the same id will return with the same meaning when the
  engine speaks that revision. It pairs with an engine change under which
  `initialize` answers `2025-11-25`; the engine repins this canon with it.

### Changed · everyday builtin contracts (2026-10-12)

- `nika:notify` shapes its `webhook` body for the chat receivers it recognizes
  from `target:`. A Slack incoming webhook gets `{ text, mrkdwn: false }` and a
  Discord webhook `{ content, allowed_mentions }`, with each medium's markdown,
  link and mention controls neutralized. Every other target keeps
  `{ message, severity, data? }`. A refused delivery names the receiver's
  answer, with the target's parts withheld, and carries `details.status_code`.
- The `nika:fetch` page modes (`markdown`, `article`, `text`) return a body
  served as text that is not a page (CSV, plain text, JSON, XML, YAML) as served,
  with a stated charset rule. `body:` sent as JSON says so with
  `content-type: application/json` unless `headers:` names a content type.
- `nika:prompt`: every configuration error is `NIKA-BUILTIN-PROMPT-002`, judged
  before anyone is asked and never a pause. `PROMPT-001` names only the
  unanswerable prompt. A `confirm` default written as an answer word
  (`yes`, `n`) reads as that answer.
- `nika:convert` states that CSV cells are strings, counts the field separator
  (a semicolon or tab that outnumbers the comma separates) and writes a `null`
  as an empty cell. `nika:edit` refuses an empty `find:` (`EDIT-001`).
- Five command-level behavioral fixtures cover the convert, prompt and edit
  rules. The fetch observation contract admits `raw`/`jq` only, and notify
  has no receiver contract, so their rules have no fixture yet.

### Fixed · runtime assertion coverage (2026-09-28)

- Admission refusals now assert the structured error, witness, nonzero exit
  and absence of execution events. Compact diagnostics are not events.
- Unsupported injected-harness and receipt contracts remain visible failures
  instead of silently agreeing; unknown fixture keys fail before execution.
- Non-array evaluation fixtures use an upstream value so static rejection
  cannot mask the runtime law. Existing static refusal coverage is preserved.

### Fixed · trace claim boundaries (2026-09-28)

- Misspelled prologue assertion keys are fixture errors before engine calls.
  Leading blank journal lines no longer hide a valid boot event; an unreadable
  initial event fails its semantic assertion without blaming the engine.
- Cost replay binds its re-judgment to the marker's own following line and
  preserves stdout/stderr boundaries, including unterminated lines.

### Fixed · budget replay and malformed trace claims (2026-09-28)

- The command-level trace runner now judges requested `cost_replay` arms
  independently of chain integrity, including missing or contradictory reports.
- Malformed prologue assertions, unknown cost-replay arms, exponent overflow
  and invalid UTF-8 are fixture errors before any engine invocation.

### Fixed · trace expectation validation (2026-09-28)

- The command-level trace runner rejects duplicate expectation keys,
  non-JSON numeric constants and empty item-assertion maps before invoking
  the engine. Invalid fixtures are reported separately from engine failures;
  explicit empty tables and unrecorded tables remain distinct valid claims.

### Changed · abandoned fan-out iterations (2026-09-28)

- §§03 and 17 distinguish a started iteration abandoned before a recorded
  terminal (`cancelled`) from one whose execution never began (`never_started`).
  Already recorded outcomes remain intact; fail-fast still stops immediately.
- Paged item evidence gains `items_cancelled`. Historical tables without that
  field remain readable only when they contain no cancelled rows. Unknown
  statuses and inconsistent counts cannot produce a complete item table.
- This closed-vocabulary extension requires the reference engine's next MINOR
  after 0.121 and a paired changelog entry. It changes neither workflow syntax
  nor the trace envelope version, and it makes no physical-wire or billing claim.

### Added · explicit CSV header order (2026-09-25)

- `nika:convert` documents the implemented `columns` option for CSV emission:
  requested order, omitted cells, duplicate names, sorted remaining keys and
  malformed-list refusal. Three command-level behavioral fixtures cover these
  outcomes, paired with the default-order fixture.

### Fixed · current product direction and Project views (2026-09-25)

- The Project overview now explains Authoring, Compiler, runtime, Foundry,
  Arena, Lab and distribution, with a dated installed qualification boundary
  and links to the existing acceptance issues.
- The local Project audit inherits the launch directory instead of passing a
  relative `cwd` to macOS Seatbelt. Its Python checks remain confined and offline.

### Fixed · the reference consent oracle reads a certain skip (2026-09-18)

- **A write that only reads a stage the refusal certainly skips is refused
  (`NIKA-SEC-014`).** The reference oracle's consent walk stopped at a closed
  gate, so it never saw what read *past* it. A `with:` value edge admits a
  skipped producer and reads null (03 · edge roles), so such a reader reaches
  its verb on “no”, against the affirmative-consent law (10 · NEP-0020). The
  oracle now holds a second, bounded reading beside the first and never merges
  the two. It refuses only what it proves: the stage's bindings are total and
  its `when:` is false on a refusal (read once, before any fan-out), the
  reader is certainly admitted, and it certainly reaches an effect.
  `after: { stage: success }` on the same producer cancels the reader and
  stays valid. A skip that rests on a step that merely ran, a navigated
  binding, an undecided left operand, a comparison across two classes or a
  fan-out *reader* is not proven, and stays valid. No new code, no schema or
  prose change, no new conformance fixture: the normative policy is unchanged.
- **`conformance/consent_core_selftest.py`** states the reading as a finite
  table (35 shapes · 47 laws) and neuters four of its guards one at a time;
  each must flip exactly its own rows. It runs in the static gate.

### Changed · composed authoring goldens: KG01 is partly repaired (2026-09-18)

- **X13, a thirteenth family,** isolates the route where a refusal skips a
  stage: a reference, a variant closed by a success edge on the same stage,
  two `refused` candidates (the certain core · a fan-out stage) and two
  near-misses that differ from them by one unprovable step and still write on
  “no”.
- **KG01 stays a retained gap, as KG01-conditional.** Its witness is
  byte-identical and pinned. Both oracles still admit it, the rehearsed engine
  build can only warn, and a refusal still writes `Report: null`; those facts
  are now asserted on every rehearsal. The X13 refused candidates are its
  repaired sub-cases, not proof that the original golden is fixed. Three gaps
  remain.
- **A repair is proven by running it.** A `refused` candidate can declare a
  `refused_run`: run as written, it must be refused before any task starts and
  leave no file, so an engine that still admits it fails by the file it
  leaves. Advisory hints are expected per candidate, and a gap's recorded
  facts fail the rehearsal when they stop holding.

### Added · compile-HOT measurement split (2026-09-18)

- **[`eval/hot/splits.json`](eval/hot/splits.json)** freezes TRAIN/DEVELOPMENT
  vs HELD-OUT vs ADVERSARIAL at origin/main `7722aa66b`. Ids already on main
  and already read on 2026-09-18 (G01–G24, N01–N15, E01–E10, X01–X12, 220
  families) are DEVELOPMENT. HELD-OUT and ADVERSARIAL are empty: this pin
  has no unseen labelled set, and moving those ids would invent a holdout.
  File and `complex/` tree sha256s are recorded. `PROMOTED_HOT` stays 0;
  no compiler-generated workflows. Owners nika#1656 / nika#1666.

### Changed · pack version `0.2.0-draft` (2026-09-18)

- **`VERSION` is `0.2.0-draft`.** The pack contract (`examples/manifest.yaml`
  `pack_version`) tracks this file. Registry first-party entries mint
  `MAJOR.MINOR.PATCH` from it (`0.1.0-draft` → `0.1.0` would overwrite
  already-published immutable `0.1.0` rows). The `.nika` program-filename
  hard cut is a pre-1.0 breaking pack identity; language family remains
  v1 (`nika:` is the name, there is no `nika: v2`). Historical
  `[0.1.0-draft]` changelog and frozen proofs stay as written.

### Changed · canonical program filename is `.nika` (2026-09-18)

- **File naming law** (01 §File naming · nika#1684) — lowercase
  `<name>.nika` with a nonempty stem is the only canonical on-disk
  program filename. Project configuration remains `nika.yaml`. Runtime
  state remains `.nika/`. Retired `.nika.yaml` / `.nika.yml` are refused
  as live program paths (no matcher alias, no silent fallback, no
  content-sniffing of `foo.yaml`). Off-disk source (stdin · HTTP · pack
  blob) stays filename-independent; `tasks:` remains the type
  discriminant. Media type `application/vnd.nika+yaml` is unchanged.
  Owner sources, templates, examples, active conformance programs and
  generators move in this revision. Historical receipts and frozen
  provenance keep their original path strings.
- **File naming clarifications** (01 §File naming · nika-spec#340 review) —
  off-disk identity is the `nika:` mark plus the `tasks:` type
  discriminant, not “the first line”. The program suffix `.nika` and the
  runtime directory `.nika/` share a spelling and are distinct roles,
  not a claim that the names never collide. `nika init` remains a MUST
  emitter of `<name>.nika`. A `nika.yaml` that carries `tasks:` is
  refused at that pathname rather than coerced into a workflow.

### Added · composed authoring goldens (2026-09-18)

- **Twelve scenario families under [`eval/hot/complex/`](eval/hot/complex/README.md).**
  Each composes admitted laws into one request (fan-out, merge and approval ·
  partial failure · multi-source provenance · a bounded repair loop · missing,
  empty and null inputs · edit locality · connector grants · hostile content ·
  reject-all selection · exclusive branches · approval that shows its facts ·
  stale evidence identity) and ships a reference workflow beside the
  near-misses that read well and are wrong. Most near-misses are valid and
  `--native-strict` clean, which is why they exist.
- **A semantic judge with negative controls.** `judge.py` reads fourteen
  structure-agnostic properties from the derived graph and requires every
  candidate to be red for exactly the assertions its row declares.
  `judge_selftest.py` neuters each assertion in both directions and corrupts
  the manifest; all of it must go red. Both run in the static gate.
- **An offline behaviour rehearsal.** `behaviour.py --engine <nika>` judges
  outputs and effects (tasks started, files written, exit and refusal codes)
  under `mock/echo` with an empty environment. It needs an engine and stays
  outside the gate; its receipt names the build.
- **No language change and no conformance claim.** Eight product contracts are
  declared `UNQUALIFIED_PRODUCT_CONTRACT` with no proof attached, and three
  retained gaps stay red until an engine shows the expected behaviour. Nothing
  here promotes a HOT family.

### Added · template refusal completeness (2026-09-11)

- **Nine remaining skeletons keep a refusal witness.** `chain`, `fanout`,
  `gate-and-act`, `agent-loop`, `api-upload-and-create`, `docker-report`,
  `etl-state`, `media-asset-pack` and `website-brief` now ship
  `<id>.negative.yaml` beside the scaffold. The reference oracle asserts
  invalidity; the native engine asserts the `# Expected` diagnostic.

### Fixed · September delivery follow-up (2026-09-08)

- **Typed constants in variable fixtures** ([#313](https://github.com/supernovae-st/nika-spec/pull/313)).
  Five declarations now use `value` instead of `default`, and the boolean
  declaration uses `bool`. The positive fixture resolves scalar values again.
  The negative `for_each` case still lacks exact-code runtime qualification;
  [#159](https://github.com/supernovae-st/nika-spec/issues/159) remains open.
- **Task gates and diagnostic guidance** ([#310](https://github.com/supernovae-st/nika-spec/pull/310)).
  `when` gates the task before fan-out, without `item` or `index` in scope;
  `NIKA-PARSE-013` names reserved `extract` bindings. Read examples drop an
  unsupported argument, while jq subset enforcement and hash sign/verify
  availability retain their explicit implementation limits.
- **Fetch certificates account for both robots origins**
  ([#311](https://github.com/supernovae-st/nika-spec/pull/311)). Documentation
  includes original and destination-origin robots checks in the certificate
  counters instead of describing only the document fetch.
- **Source provenance and the research example**
  ([#312](https://github.com/supernovae-st/nika-spec/pull/312)). Refresh source
  provenance and the example manifest; keep the research task's token budget
  below its default model context window.
- **Offline timeline checks keep public proof absent**
  ([#303](https://github.com/supernovae-st/nika-spec/pull/303)). The final summary
  preserves skipped external claims as unproved; exit zero only means that
  no local check failed.

### Added · public Estate verifier projection (2026-09-09)

- **`tools/estate/`** · seven-file generated projection of the Estate verifier
  from pin `247deb86220035bed9b276606ce4a2957c5a8d57` / tree
  `895a18cc0bfed9b0bb6dd66a4e7616cb09c0e039`, emitted by the accepted Lab
  CLI (`estate/public-verifier/emit.py` on Lab main
  `ba8755410d85582279e22121bd7a4be85c13be67`, Estate tree equal to
  `8d771466dc384a48c46869b66bcefe76ec4ec46d`) and imported with git modes.
  It is not a second editable implementation; write authority is not
  switched. `scripts/check-estate-projection.py` reads `provenance.json`
  and refuses missing, extra, symlink, or digest/mode drift without Lab
  or network access and without authenticating a signature (none exists).
  Dedicated least-privilege CI: `.github/workflows/estate-projection.yml`.
  `ESTATE_PIN`, `scripts/estate.py` and existing conformance consumers are
  unchanged — they wait for the merged publication SHA.

### Changed · spec Estate consumer (2026-09-09)

- **`ESTATE_PIN` / `scripts/estate.py` / conformance mirror** · consume the
  published public projection
  `nika-spec@f14f6872a0d9d3ba12c196810082336c963d2765:tools/estate/scripts/estate.py`
  ([#315](https://github.com/supernovae-st/nika-spec/pull/315)). Historical
  nika-estate source remains `247deb86220035bed9b276606ce4a2957c5a8d57`;
  this is the explicit upgrade from `74287c75f3d52ee5cd328b6faaa5fb7eacf171f6`.
  The mirror is byte- and mode-identical to the qualified projection. CI
  fetches that already-published spec path and no longer curls nika-estate.
  `scripts/test-estate-mirror.py` refuses byte or mode mismatch. Lab remains
  the projection producer; write authority is not switched.

### Added

- **`schemas/project.schema.json`** · the project file's JSON Schema, mirrored
  beside the workflow's · emitted by the reference engine
  (`nika spec --schema --project`), never hand-typed (one-door wave 6.c).
- **A `for_each` terminal names every item** (17 §the kind vocabulary · 03
  §`for_each.fail_fast`) · the fan-out's terminal frame carries `items` ·
  one row per item in input order with `index` · `item` · `status` (`ok` ·
  `recovered` · `failed` · `never_started`) · `code` · `message` (reference
  engine 0.118 · nika#1276 · nika#1397).
- **The workflow terminal carries the run's summary** (17 §the kind
  vocabulary) · `status` · `elapsed_ms` · the `tasks_*` tally beside the
  cost fields (reference engine 0.118 · nika#1247).

### Changed

- **Digest argument validation** (`nika:hash`) · `content` is required and
  non-null; `algo` and `encoding` default only when absent and otherwise
  require strings in their closed sets. Static invalid literals refuse even
  beside a deferred template. Paired conformance fixtures cover the precision.

- **`on_error:` precedes `fail_fast`** (03 §`for_each.fail_fast`) · a
  task-level `recover` settles every failed item as recovered before the
  batch's stop policy sees it · the two knobs answer different questions.

- **`error_codes.count` names its scope.** The projected `count` plus two
  `NIKA-BUILTIN-*` rows read as the whole builtin-code family (nika#1040).
  A `scope:` sibling now says the count is the spec-normative floor;
  per-builtin and per-provider codes resolve through `nika explain` and
  are not enumerated here.
- **CEL authoring truth.** The quick-reference table, agent briefing, and
  authoring eval prompt now teach the same closed callable set as the normative
  grammar: `size(x)` · `has(x)` · `x.size()` · `x.contains(s)` ·
  `x.startsWith(s)` · `x.endsWith(s)`. A conformance selftest prevents the
  retired `size()`-only claim from returning on any of those surfaces.
- **Leftover teaching of dead forms.** After #270 the live path still
  named two retired spellings as if they were current: `config.*` sat
  on the 10-authority taint lattice (and in the 11-lesson header) as an
  untrusted source, and the lesson that teaches `lift:` was still
  called `11-declassify-the-door`. The lattice is `inputs.*` + fetch/
  tool results; `${{ config.X }}` refuses `NIKA-VALUES-003` and never
  reaches a taint judgment; the lesson is `11-lift-the-door`. Exemptions
  unchanged (dated RFC · laws that quote what they kill · REJECT
  fixtures · SSOT.md 2026-07-29 census · PARSE-004 reserved).
- **`NIKA-PARSE-004` reads as what it is.** RESERVED — retired with the
  nine-key envelope (the id moved onto `nika:`, `NIKA-PARSE-003` judges
  it, the number is never reused) — in 05-errors, the diagnostics
  registry and the projected canon; the row had kept teaching
  « `workflow:` id violates » four days after `workflow:` left the
  language. No normative change: the registry already carried
  `status: reserved`.
- **Nine-key residue.** After the grammar door retired (#269), three
  live-teaching surfaces still named a dead form as if it were current:
  ADR-099's skip-rule field lists (`on_finally:` · `vars`/`env`), the
  default-failure example's comment (`fail_workflow:`), and 16-projections
  citing `graph_format: 2` as the implicit document version. They now
  speak the nine keys; the census remainder on this repo is exemptions
  only (dated RFC · laws that name what they kill · REJECT fixtures ·
  tombstone tables · FINDINGS transcript · AGENTS repair instructions).

### Added

- **The affirmative-consent law** (10 §the affirmative-consent law ·
  NEP-0020 · normative) — a REFUSED confirm-mode `nika:prompt` settles
  success with value `false`, so every route from the gate to an
  egress-capable task must be closed (an affirmative `when:` proving
  false under the refusal substitution · `when: false` · a closer
  confirm gate): a bare `after:` route to an effect is
  **`NIKA-SEC-014`** (`security_error` · check-time). Undecidable gates
  stay advisory (sound — no false red). Conformance:
  `core/policy/011-013` · the reference oracle implements the same
  walk. The 2026-07-30 hint escalates to the refusal it was measuring.
- **File naming law** (01 §File naming · normative · #124) —
  `<name>.nika.yaml` is the canonical filename and the only form tools
  emit · `.nika.yml` is accepted by matchers and taught against (never
  emitted) · bare `.nika` is reserved · `application/vnd.nika+yaml` is
  the reserved media type (RFC 6838 vendor tree · post-1.0 gesture).
- **One claim string** (07 §Claiming · #124) — the public conformance
  claim has one form: « Nika v1 Conformant — <Level> (spec <commit>) »
  (NEP-0000 · the implementations registry · the README implementers
  path all cite it; « v0.1-compliant » stays the level bar's name in
  normative sentences).
- **GLOSSARY.md** (#126) — the disambiguation surface: canonical
  referents for the overloaded words (oracle ×2 public referents ·
  gate ×5 senses · golden · predicate-vs-status · paused/human-gate/
  nika:prompt · upstream/downstream cone) + the qualified-first-mention
  discipline.
- **Governance & supply-chain surfaces** (#125 · #128 · #130 · #135 ·
  #137) — `governance/certifications.md` (the external-standards
  matrix) · CONTRIBUTING.md (the two doors + the corpus-case test
  policy) · REUSE 3.3 compliance (REUSE.toml + LICENSES/ + CI gate) ·
  OpenSSF Scorecard + CodeQL + ruff + grouped Dependabot workflows
  (SHA-pinned) · `.bestpractices.json` self-assessment · README badges.
- **The C2 predicate vocabularies gain their law-cited conformance lanes**
  (W0 · the predicates lane) — the reference type core now judges the
  `type:` of every value declaration (`inputs:` · `config:` · typed
  `const:` · typed `outputs:`) with the same parser as `types:`/`returns:`
  (R3b · LAW-GRAMMAR-0211 · one type truth: an unknown name or a form
  outside the grammar refuses `NIKA-TYPE-001` at the io position, the
  regex dialect `NIKA-TYPE-006` included) — before this, only the schema
  pattern layer refused there. Seven fixtures the canon laws named at
  import land: `conformance/types/` (`input-typeexpr-union` ·
  `bool-spelling` valid · `io-type-outside-typeexpr` ·
  `boolean-spelling-dead` invalid) and `conformance/gates/`
  (`after-class-spellings` valid · `after-participial-spelling-dead` ·
  `after-unknown-predicate` invalid · R5 · LAW-GRAMMAR-0231). The three
  value-authority lanes (`values` · `types` · `gates`) join
  `conformance/runner.py all` — the values lane was previously exercised
  only out-of-gate — and the law files cite the minted paths.

### Changed

- **The served-grammar door retires · every source here speaks the nine
  keys** (2026-08-19 · the 0.109.0 release train). `scripts/grammar_door.py`
  downcast the ratified pack to the dialect the released binary still
  spoke, at projection time; 0.109.0 speaks the ratified grammar, so the
  door and its selftest leave whole and `scripts/showcase-projector.py`
  serves the lean source byte-for-byte (the docs managed blocks now carry
  `nika: <id>` · `inputs:`/`const:` · `after:` with `success`/`failure` ·
  consumers re-project). The last sources that still presented the old
  forms as current follow: the trace fixture `runtime/trace/007` golden
  (`nika: v1` + `workflow:`), the value-authority wording in
  `reference/values_core.py`, the diagnostics registry (`NIKA-VAR-001` ·
  `VALUES-002` teaching · `VALUES-003` · `DEFAULT-001` no longer name
  `config` as an authority · canon.yaml re-emitted), the `envelope_forever`
  one-voice phrase and 01 §intro (« names the language and names the
  file »), the pillar semantic, the llms.txt index (`nika: v1` · `types:` ·
  `policy:` · « six namespaces »), and the spec sentences that still called
  the header a version pin (06 · 08 · 13 · 17). `reference/generate.py`
  declares its `permits:` block, so the model differential reads 120/120
  again on 0.109.0 (it read 0/120 since 2026-08-13 · two walls, one of
  them the envelope). `scripts/runtime-differential.py` learns the
  `incomplete` and `refused` verify verdicts its own fixtures 004/005 pin.

- **Skill reads are INSIDE `permits.fs.read`** (02 §Agent Skills ·
  normative · 2026-08-18). The paragraph that placed `skills:` reads
  « outside `permits.fs` (exactly like the workflow file itself) » is
  retired: a skill's text is carried into the model's context — a file
  read whose bytes reach a destination, the `nika:read` class — while a
  composed child's text goes nowhere (its effects are re-judged under the
  parent). The path as written must be admitted by the declared read
  boundary, judged BEFORE the file is opened (an ungranted path never
  leaks whether it exists): an absent `permits:` block is
  `NIKA-AUTH-006`, a declared boundary that does not admit the path is
  `NIKA-SEC-004`, and only inside the boundary is a missing file
  `NIKA-AGENT-003` or a malformed one `NIKA-AGENT-004`. Relative skill
  paths resolve from the workflow file's directory (like a composed
  child · 14), never the working directory; a template or a glob is
  `NIKA-AGENT-003` at parse. Measured on the shipped 0.108.0 (2026-08-12):
  under `permits: {}` a skill path of `/etc/hosts` was read and reported
  on. Conformance: `verbs-shape/023-025` gain the `fs.read` grant they
  now need · `core/authority/030` (absent block · AUTH-006) and
  `deep/029` (declared boundary · SEC-004) are the negative pair · the
  reference oracle judges the boundary first (`deep_static.py`).

- **The E-split · `vars`/`env` die, four value authorities rise** (#142
  machine flip + the prose cascade) — the envelope `vars:`/`env:` blocks
  and the `${{ vars.X }}`/`${{ env.X }}` reads are dead forms, refused with
  a classification teaching (`NIKA-VALUES-001` / `NIKA-VALUES-002` · a
  value-namespace read outside the family is `NIKA-VALUES-003`). The value
  authorities are exactly **`inputs:`** (typed caller-supplied parameters ·
  `--var key=value` at launch) · **`config:`** (non-sensitive runtime
  config · may appear in logs) · **`const:`** (a bare literal or a typed
  `{ type, value }` constant) · **`secrets:`** (unchanged) — R3a ·
  LAW-SURFACE-0201 · classify-not-rename, no alias, no second syntax.
  The `type:` field of `inputs:`/`outputs:` now speaks the **full TypeExpr
  of 09-types** (R3b · LAW-GRAMMAR-0211): the flat 6-enum and the `boolean`
  spelling are dead (`NIKA-PARSE-015` retired — tombstoned, never reused ·
  what stays outside the grammar refuses `NIKA-TYPE-001`), and every
  declared `default:` / typed `const:` value MUST conform to its declared
  type at check (`NIKA-DEFAULT-001` · the P0 soundness hole is closed).
  Substitution namespaces 5 → **6** (`inputs` · `config` · `const` ·
  `secrets` · `with` · `tasks` · canon.yaml + every
  `<!-- canon:namespaces -->` marker). The cascade rewrote 01 §envelope +
  04 §variables to the four-authority model and swept 00 · 02 · 03 · 05 ·
  07 · 08 · 09 · 10 · 14 · 16 · README · QUICKSTART · GLOSSARY · AGENTS ·
  templates/README · stdlib (llms.txt / llms-full.txt regenerated by
  projection).

- **05 §Error code namespaces** (#123) — the table now allocates every
  namespace in use (15 → 22): `NIKA-YAML` · `NIKA-COMP` · `NIKA-DECIDE`
  · `NIKA-PORT` · `NIKA-POLICY` · `NIKA-ASSERT` · `NIKA-LOCK` join,
  plus `NIKA-REG` allocated for the reference engine's `registry:`
  resolver (engine ADR-106).
- **01 §YAML profile** (#123) — the prose caught the sealed R11 law
  set: anchors & aliases are FORBIDDEN (LAW-GRAMMAR-0101/0102 ·
  `NIKA-YAML-001/002` · the shipped engine already refuses them at
  parse); the earlier « fully supported » paragraph taught the opposite
  of the law and of the binary.
- **07 §Core conformance** (#123) — the Core bullet drops the dead W1
  scalar `workflow: <id>` (NIKA-PARSE-020) · the fixture-tree sketch
  becomes a live-dir map (lints tier · per-domain evaluators ·
  yaml-profile fixtures · type corpus).

- `skills:` on the `agent:` verb — the engine becomes an
  [Agent Skills](https://agentskills.io) **consumer** (the format
  `nika init` already produces): explicit static `SKILL.md` paths (no
  globs · no `${{ }}` · the permits explicitness law), loaded at
  compose time, injected as ONE deterministic `## Skills` section
  (source order · name + description + body · normative bytes in
  02 §Agent Skills) · check≡run via `NIKA-AGENT-003` (path does not
  resolve) + `NIKA-AGENT-004` (not a valid Agent Skill) · the skill
  text joins the referencing task's resume identity (an edited skill
  re-runs) · error codes 50 → 52 (05 + canon + JSON schema).
- `nika:chart` — the 27th builtin (stdlib §Media graduate #4 ·
  deterministic chart artifacts: rows + semantic spec → byte-identical
  SVG, sha256 into the trace chain · closed type vocabulary bar | line |
  area_band | scatter | heatmap · `out:` must end in `.svg` (the
  attestation surface) · `compile_to: vega_lite` writes the `.vl.json`
  sibling · conformance pair `018-valid-chart` +
  `019-invalid-chart-tool-typo`).
- `nika:image_fx` — the 26th builtin (stdlib §Media graduate #3 · the
  `image editing` deferred row · deterministic artistic effects — dither ·
  palette · duotone · pixelate · halftone · grain · vignette ·
  chromatic_aberration · scanlines · glitch · ascii · byte-identical
  artifacts · recipe-in-chunk `image_fx/v1` · typed
  `NIKA-BUILTIN-IMAGE_FX-001..006`).

### Added · `nika:image_generate` mode: edit (2026-07-06)

- `mode: edit` — an input image (or images) + an instruction → a new
  image. Source paths (`image:` XOR `images:`, capped per provider) are
  READ, so `permits.fs.read` must cover them (the mirror of the save
  boundary — edit reads what generate writes). A `mask:` is refused
  loudly on instruction-only providers (gemini/xai) rather than silently
  dropped. The manifest carries `mode: edit` + `source_images` (the
  provenance chain). Conformance: fixture `008-valid-image-edit` +
  `004` re-expressed (edit-without-source is refused for its SHAPE, not
  the mode). Reference engine ships M-A (mock) with wire adapters
  following.

### Added · content credentials — detect-and-preserve (2026-07-06)

- Normative: engines MUST detect upstream C2PA signals (PNG `caBX` ·
  JPEG APP11 JUMBF · RIFF `C2PA` · MP3 GEOB) before any in-file write,
  MUST stand their own embeds down on signed payloads (hard bindings
  hash byte ranges — an insert turns valid credentials into « tampered »),
  and SHOULD surface `content_credentials` (detection labels, never
  « verified ») + `watermark_declared` (provider facts, e.g. SynthID).
  Proven against real gpt-image-2 bytes (caBX present in API responses).
  EU AI Act Art. 50 (2026-08-02) makes mark preservation a compliance
  surface. Reference engine PR pairs.

### Added · `nika:tts_generate` — the 25th builtin (stdlib §Audio · 2026-07-05)

- Speech synthesis as a workflow citizen, sovereign-first: `local` (ONE
  OpenAI-speech-compatible wire — LocalAI · Kokoro-FastAPI · Speaches ·
  openedai-speech · base URL is engine config `NIKA_TTS_LOCAL_URL`) ·
  `openai` (`gpt-4o-mini-tts`) · `elevenlabs` (voice ids are path
  components — engines MUST restrict them to the id alphabet) · `mock`
  (a REAL deterministic WAV · offline CI).
- The image family's contract applied to audio: assets-not-blobs ·
  magic-byte authority (wav `duration_ms` = exact header math · mp3
  honestly null) · content-hash filenames · permit-gated atomic saves ·
  provenance manifest · honest warnings · `cost_usd` null-honest.
- Oracle: builtins count 24→25 · fixture `007-valid-tts-generate-local`.
  Reference engine PR pairs.

### Added · `nika:image_generate` polish — in-file provenance + honest cost (2026-07-05)

- **Provenance travels IN the file (PNG)**: engines SHOULD embed the
  deterministic provenance core (tool · engine version · provider · model ·
  clamped prompt · seed — no timestamp, byte-determinism holds) as a `nika`
  tEXt chunk — the ComfyUI/InvokeAI interchange practice; a sidecar manifest
  stops answering « where does this come from? » the moment the file is
  copied without it. JPEG/WebP are manifest-only, documented.
- **Output contract gains `cost_usd`** (real spend when the provider
  reports it exactly — xai bills `cost_in_usd_ticks`, 1 cent = 10⁸ ticks —
  `null` otherwise, never an estimate dressed as truth) + the normative
  **invoke-cost metering** rule: a tool whose structured output carries a
  top-level numeric `cost_usd` reports real spend; engines SHOULD meter it
  into the run's cost ledger.
- Local prose rider: SD-family servers honor the `positive | negative`
  split written directly inside `prompt:` (LocalAI pipe syntax) — no
  separate arg.

### Changed · `nika:image_generate` providers v1.1 — local-first + xai (2026-07-05)

- The provider set opens per the sovereignty review (supernovae-alignment
  Rule 3: the engine had 5 local LLM providers and ZERO sovereign image
  path): **`local`** — any OpenAI-images-compatible self-hosted server
  (LocalAI · Ollama · stable-diffusion.cpp `sd-server` · SGLang Diffusion ·
  vLLM-Omni all speak `POST {base}/v1/images/generations` → `data[].b64_json`);
  the base URL is ENGINE CONFIG (`NIKA_IMAGE_LOCAL_URL` · default LocalAI's
  `http://localhost:8080` · optional `NIKA_IMAGE_LOCAL_API_KEY`), never
  workflow data; model names are server-specific so `local` is never
  inferred from `model:` · default local timeout 300s (CPU renders run
  minutes). **`xai`** — the Imagine API (`grok-imagine-image` default ·
  the `-quality` tier is the model knob · native `aspect_ratio` +
  `resolution: 1k|2k` classes · `NIKA_XAI_API_KEY→XAI_API_KEY`).
- **Result URLs are never fetched (normative)**: engines request
  `response_format: b64_json` on url-capable wires and MUST refuse a
  url-only response — fetching a provider-supplied URL would reopen the
  SSRF surface the const-endpoint design closed.
- Output + manifest gain **`endpoint_host`** (which server rendered the
  asset — load-bearing once `local` makes the endpoint configurable), and
  the warning vocabulary grows `count_shortfall:` (a provider returned
  fewer than `n`) + `revised_prompt_clamped:` + `xai_size_class:` +
  `aspect_remapped:` — silent degradation stays non-conformant.
- Conformance: oracle learns the v1.1 provider enum · fixture
  `stdlib/builtins/006` (valid `local` generation). Reference engine PR
  pairs (supernovae-st/nika).

### Added · `nika:image_generate` — the 24th builtin · first §Media graduate (2026-07-05)

- **`nika:image_generate`** joins the canonical stdlib (23 → 24 · the first
  graduate of the deferred media class) · provider-backed image asset
  generation as an *asset pipeline*: images are **saved under a declared
  `output_dir:`** (rides `permits.fs` · `NIKA-SEC-004` gated per final path
  before any I/O) and outputs/manifest carry **paths + dimensions + sha256 —
  image bytes never ride workflow outputs**. Providers v0.1 · `openai`
  (`gpt-image-2`) · `gemini` (`gemini-3.1-flash-image`) · `mock`
  (deterministic · offline · zero keys). Normative surface in
  [stdlib/builtins-v0.1.md §Media](stdlib/builtins-v0.1.md): closed arg
  enums · size-vs-aspect_ratio resolution rule (exact size wins, loudly) ·
  magic-bytes-are-the-authority decode validation (header-only · no pixel
  decode) · the `{stem}-{provider}-{modelslug}-{index}-{sha8}.{ext}`
  filename grammar (sanitized · traversal-free) · provenance manifest
  (`manifest_version: 1`) · stable `code: message` warnings · error codes
  `NIKA-BUILTIN-IMAGE_GENERATE-001..007`. The v0.1 boundaries are refused
  loudly, never silently: `mode: edit` · `reference_images:` ·
  `save: false` are RESERVED (media roadmap). Cascade · canon.yaml
  builtins 24 · workflow.schema.json tool enum · conformance fixtures
  `stdlib/builtins/004` (reserved `mode: edit` rejected) + `005` (valid
  mock generation) · showcase `t1-og-images` (the OG-image pipeline ·
  offline-runnable). Reference engine ships it as `nika-builtin`'s Media
  module family behind the dispatcher's image plane.

### Added · ADR-099 · durable-lite run resume (2026-07-05)

- **`adr/` opens in this repo** with
  [ADR-099](adr/adr-099-durable-lite-run-resume.md) · « durable-lite run
  resume — the trace IS the checkpoint » (**accepted** · implemented by
  engine supernovae-st/nika#154). `nika run --resume <trace>` re-executes a workflow
  skipping every task whose (task-definition hash + resolved-input hash)
  matches a `task.completed` record in the run's own NDJSON trace · each
  skip is a **visible** `task.cache_hit` event (never silent) · `--from
  <task_id>` forces re-run from a node. Rider · the durable human gate: a
  non-interactive default-less `nika:prompt` journals `workflow.paused` +
  exits cleanly · `--resume` re-arms it (H5's live-pause limitation
  resolved · zero new syntax). Non-goals locked in the ADR · no
  author-facing determinism constraints (side-effectful tasks re-run
  unless hash-matched) · idempotency keys stay the NEXT deferral · zero
  envelope change (CLI + trace/event vocabulary only · `paused` joins the
  run-report workflow states additively) · no daemon.
- **08-out-of-scope amended in step** · §checkpointing carries the
  durable-lite lift note (the `checkpoint:`-block sketch REMAINS
  deferred) · H1 marks the tier lifted-by-ADR and un-couples it from
  idempotency keys · H5 points durable pause at ADR-099's `--resume` ·
  §idempotency cross-links the interplay.
- ADR numbering continues the shared Nika series (engine `docs/adr/`
  keeps the registry · ADR-098 taken in-flight engine-side) ·
  registered in the engine index with the implementation (64 ADRs valid).

### Fixed · sitemap examples bound a phantom `.urls` wrapper (2026-07-05)

- **`nika:fetch` `mode: sitemap` returns the ROOT ARRAY**
  `[{loc, changefreq, priority}, …]` · but t2-seo-content-brief sliced
  `.urls[:5]`, t3-competitor-radar `.urls[:8]`, and the 03-dag fan-out
  snippet taught `pages: ".urls[]"` (phantom wrapper AND a stream binding
  where a binding is single-valued). Every user copying the examples hit
  `NIKA-VAR-004` at the first sitemap task (F5 field report 2026-07-04).
  Fixed to `.[:5] | map(.loc)` / `.[:8] | map(.loc)` / `map(.loc)` ·
  `examples/manifest.yaml` sha256_16 regenerated. This repo is the SSOT
  the engine vendors (`sync-pack.sh`) · mirrors engine `a8c2acaa4`.

### Added · launch inputs + provider transport deadline (2026-07-05)

- **`nika run --var key=value` documented** (repeatable · overrides a
  declared `default:` · satisfies `required: true` · JSON-when-it-parses
  else string · unknown key refused pre-run) at the contract home
  (01-envelope §vars) · cross-linked from 04-variables `vars.X`,
  QUICKSTART §3 and the templates README `NIKA-VAR-001` repair row. The
  7 required-var example `# Run` lines now carry the `--var` they need.
- **§Transport deadline** (stdlib/providers-v0.1.md) · the task
  `timeout:` governs the provider HTTP deadline · per-class defaults
  when unset (local ≥300s · cloud 30s) · 600s ceiling on a fully-silent
  connection · streaming rides only an explicit budget (the idle-read
  guard reaps stalls). One cross-link from 03-dag §timeout · no
  duplicated prose.

### Added · `nika:compose` · the agent's self-check builtin (2026-06-13)

- **`nika:compose` · the 23rd canonical builtin** (Introspection · stdlib
  v0.1 builtins 22 → 23). The agent loop's self-verification intrinsic: the
  model passes a `workflow_yaml` draft it wrote and gets the full `nika check`
  verdict back as the tool result (conformance + secret-flow + permits + the
  termination/cost certificate) — it **never executes** the draft
  («generation is not permission»). Loop-only like `nika:done` (valid only
  inside an `agent:` whitelist · standalone is `NIKA-BUILTIN-COMPOSE-001`).
  Documented in `stdlib/builtins-v0.1.md` + `02-verbs.md` §agent · added to
  the closed enum in `workflow.schema.json`.
- **The tool-namespace closure is now enforced for agent whitelists.** The
  namespace set was already CLOSED at `{nika:, mcp:}` for `invoke:`; the
  `agent: tools:` whitelist now rejects a third namespace at parse too (an
  engine that previously let a non-`nika:`/`mcp:` glob through was
  spec-lax). This is what keeps `nika:compose` in the closed `nika:` set
  rather than inventing an `agent:` namespace.

### Added · the parse tier enters the registry (2026-06-12)

- **`NIKA-PARSE-001..019` allocated** (18 codes · 016 retired) — the
  structural/envelope failure class a beginner meets FIRST was emitted by
  the reference checker but absent from the normative floor: a second
  engine could not match parse-time behavior from the spec alone, and
  `nika explain` had no row to teach. The registry now carries every
  statically-emitted code: envelope (001-005) · task shape (006-012) ·
  bindings/secrets/vars (013-015) · mapping/field/structural (017-019).
- **`NIKA-PARSE-016` retirement documented** — folded into `NIKA-VAR-005`
  at the deep-conformance registry remap; the allocation hole is
  deliberate per the additive-never-repurposed rule.
- **`NIKA-BUILTIN-001` allocated** — builtin `invoke:` arg-contract
  violations (e.g. `nika:fetch` without `url:`) were emitted by the
  checker but only the `nika:done` special case (`BUILTIN-DONE-001`) had
  a row. The generic code joins the floor.
- `error_codes` count 30 → 49 · canon + prose table + errors catalog +
  docs tables re-projected in parity.

### Added · rounds 5-10 cohort (2026-06-11 · the night-loop continuation)

- **Behavioral conformance tier (contract-first)** — `tests/runtime/`
  carries the execution-half contract BEFORE the engine: fixture shape
  (`input.nika.yaml` + `run.json` + `expected-run.json` · named so the
  static gate ignores them by construction), run-report assertion schema,
  determinism rules, five areas, eleven fixtures — every input statically
  valid today. Writing them locked a position: `tool:` is schema-static
  (no expressions), so the static permits check is COMPLETE for the tools
  category; the one runtime-only escape is a dynamic fetch host.
- **`permits:` hardening pass** — PERMITS-FIT static check (the declared
  boundary must contain the body · `NIKA-SEC-004` · deep tier) + two
  flagship declarations (resume-screener: the sovereignty story — no net
  category, PII cannot leave; human-gated-ship template: argv programs +
  webhook host pinned).
- **Run-sim gate field** — the DAG model emits `gate: default | when |
  always` per task so consumers implement gate-based failure propagation
  honestly (the website break-it beat is the first consumer).
- **Registry growth** — `NIKA-VAR-009` (typed outputs validation · the
  parity ratchet's first real catch) + `NIKA-SEC-004` (permits boundary) ·
  registry at 30 codes · canon gains a count self-check (len(items) ==
  count == the counts-block mirror · both projector modes).
- **Eval routing arm** — `--condition routing/all`: the model picks the
  template family from the routing table (scored against ground truth) and
  authors without the template body.

### Fixed · rounds 5-10 cohort (2026-06-11)

- **resume-screener taught a hallucination** — the prompt asked the model
  to quote evidence from a CV it never received (only the path). Fixed
  with the read-zip-screen shape (glob → read fan-out with null recovery →
  transpose → screen over `{path, text}`).
- Header truth pass (14 files) — `on_finally` claims scoped to
  started-tasks-only, resilient fan-outs credit `recover: null`,
  release-radar names its `on_codes` scoping, run lines added to the six
  root examples missing the convention.
- Deep fixture 002 migrated `has()` → `matches()` (the CEL expansion
  legalized `has` · `matches` stays the reserved unknown-function case).
- QUICKSTART step 5 + header join the one-voice posture (check today via
  the oracle · execution at the engine milestone).
- Generated docs tables are MDX-escaped at emission (a bare brace in a
  table cell parsed as a JSX expression and killed the docs build).

### Added · divergence audit + projection ring (2026-06-11)

- **Gate-based failure propagation** — unrecovered failure no longer reads as
  a blanket kill: in-flight tasks drain, a task with an explicit `when:`
  still evaluates over terminal deps (the **always-pattern** — `when: true`
  cleanup/notify works in a failing workflow), user-cancel stays a blanket
  kill (05 §workflow-level semantics).
- **`on_error.on_codes`** — catch-side code routing (mirror of
  `retry.on_codes`); `on_error.skip` now preserves the original error at
  `tasks.X.error` (downstream per-code routing).
- **Defined-null reads** — a skipped/cancelled task's `.output` (and
  bindings) read as `null`, never an error — the diamond-join idiom is
  canonical (04 §defined-null).
- **`for_each` closed semantics** — `timeout:`/`output:` bindings apply per
  iteration; failed iterations contribute `null` placeholders at their index
  (zip alignment survives partial failure); non-array collections are
  `NIKA-VAR-006`.
- **Concrete error registry** — 28 allocated codes (the normative floor a
  second engine matches from the spec alone) + 2 additive categories
  (`process_error` · `budget_error`); machine-readable in `canon.yaml`
  (`error_codes:` · `error_categories:`); sub-namespace regex admits
  underscore builtins (`NIKA-BUILTIN-JSON_MERGE_PATCH-001`).
- **Agent-loop termination contract** — budget exhaustion is `failure`
  (`NIKA-AGENT-001/002` · partial preserved in `error.details`); tool errors
  feed back to the model EXCEPT `security_error`; `nika:done result:` arg
  defined.
- **`when:` boolean literals** — `when: true`/`false` (YAML booleans) are
  legal; bare non-`${{ }}` strings are rejected; static shape rejection is
  `NIKA-VAR-005`, eval type errors `NIKA-VAR-006` (the orphan
  `NIKA-PARSE-WHEN-001` is gone).
- **YAML profile** — anchors/aliases normative-yes; `<<:` merge keys
  rejected (YAML 1.2 dropped them).
- **Three horizon postures** — H17 caching/memoization · H18 matrix (the
  jq-product idiom) · H19 value-conditioned polling (the jq-error+retry
  pattern).
- **`NIKA-DAG-004`** — `on_error.recover` referencing a task downstream of
  the declaring task is a parse error (the recovery await would deadlock).
- Oracle: bare-`when:`, `${{ }}`-in-bindings, `nika:write` content,
  standalone `nika:done`, envelope `model:` all static now; 11 new fixtures.
- Projector v5: the served `schema/workflow.json` + `errors/catalog.json`
  (v3 · generated from the canon registry) are projection TARGETS with a
  prose↔canon parity check — the drift class is structurally closed.

### Fixed · divergence audit (2026-06-11)

- `exec` `capture: structured` makes a non-zero exit **data** (`exit_code`),
  not failure; default capture modes fail with `NIKA-EXEC-001`.
- The spec's own examples tested `status == 'failed'` — the enum is
  `failure`; corrected everywhere.
- `${{ workflow_run_id }}` ghost identifier removed from the `on_finally`
  example (it resolved against no namespace).
- `secrets:` schema is source-discriminated (`vault`/`env` require `key:` ·
  `file` requires `path:`); `mcp:` tool references require the slash; server
  names admit kebab-case.
- 06 §namespace-ownership claimed an `x-<vendor>:` third namespace while 02
  closes the set at `nika:`/`mcp:` — resolved: engine-specific tools route
  through `mcp:` (the engine hosts its own server); `x-` is reserved as a
  possible future additive minor, non-existent in v0.1.
- 07 documents the `deep/` fixture tier; `NIKA-DAG-004` + `NIKA-VAR-005`
  added to the Core conformance contract.

Pre-public hardening of the v0.1 draft (no adopters yet · free to perfect the
pillars to their immutable-forever form). Every change below is **additive
within the `nika: v1` contract** — the 5 pillars stay immutable; the stdlib
versions independently. Grounded in SOTA primary sources · CEL (cel.dev) · jq ·
RFC 9562 UUIDv7 · OpenAPI single-field envelope · Go/Kubernetes durations ·
AWS exponential-backoff-and-jitter.

### Changed

- **One data language · jq.** Output bindings (`output:`) and `fetch`
  extraction use **jq** — the same jq as the `nika:jq` builtin. RFC 9535
  JSONPath is dropped (jq is a strict superset), so an author — or an LLM —
  never has to choose between two extraction syntaxes. Nika now has exactly
  **two expression layers**: **CEL** (inside `${{ }}` · conditions +
  substitution) and **jq** (extraction + transform).
- **Stdlib consolidated · 42 → 22 builtins** (zero capability loss · 2026-05-27 cumulative · pre-ADR-086/087/088 stage was 26 · post is 22). jq
  subsumes ~13 thin data wrappers (map · filter · group_by · aggregate ·
  enrich · chunk · flatten · unflatten · json_to_csv · base64 ×2 ·
  **json_merge** = jq's recursive `*`). `task_status` removed (read
  `tasks.X.status` directly). The two JSON validators merge into one
  `nika:validate` (`format: json | yaml`).
- **`nika:json_merge` CUT · 27 → 26** (the verification-gated builtin · resolved
  2026-05-27). It was kept on the claim *"jaq lacks reliable recursive `*`"* —
  **source-verified false**: jaq's `jaq-json/src/lib.rs` has a dedicated
  `obj_merge` for `Obj * Obj`, its test corpus asserts
  `{"k":{"a":1,"b":2}} * {k:{a:0,c:3}}` → `{"k":{"a":0,"b":2,"c":3}}` (recursive),
  and `docs/corelang.dj` states *"Multiplying two objects merges them
  recursively."* So `json_merge` is exactly `jq '.[0] * .[1]'` on a `[base,
  overlay]` input → a jq-wrapper → cut by the same 42→27 principle that cut
  map/filter/etc. `json_merge_patch` (RFC 7396 · null-deletes) **stays** —
  delete-on-null is NOT `*` semantics, genuinely not jq-expressible.
- **DAG coherence · 3 fixes (03-dag + 05-errors).** (D1) `for_each` introduces
  `${{ item }}` / `${{ index }}` but the namespace model claimed "5 namespaces" ·
  now documented as **for_each-local CEL variables** (the 5 are global · item/index
  are loop-scoped). (D5) `size()` was used in canonical `when:` examples but was
  NOT in the v0.1 CEL subset nor explicitly reserved · now **the one v0.1 function**
  (collection/string length · the empty-check idiom) · string-manipulation functions
  stay reserved. (D4) the error sub-namespace is **generalized** · `NIKA-<NS>-<SUB>-<NNN>`
  valid per-builtin (`NIKA-BUILTIN-WAIT-001`) AND per-field (`NIKA-PARSE-WHEN-001`) ·
  was prose-restricted to builtin while the pattern + usage were already general.
- **Envelope coherence · 2 prose↔schema drifts (01-envelope + schema).** (E1)
  the `vars`/`outputs` typed-form `type:` prose listed 5 (`string·number·boolean·
  array·object`) but the schema enum has 6 (incl `integer`) · prose now lists
  `integer`. (E4) `secrets.source` prose said "vault **(default)**" but the schema
  made `source` **required** (contradiction) · schema now makes `source` optional
  defaulting to `vault` (the sovereign default · `secrets: { k: { key: path } }`
  works without spelling `source: vault`).
- **Introspection builtins evaluated · `dag_info`/`threads` KEPT, `threads`
  gets a portability caveat.** A "verifier d'autre candidat" sweep flagged these
  2 as the most speculative (zero usage · engine-self-introspection). Verdict ·
  KEEP — the stdlib cut criterion is **redundancy** (jq-subsumes), not rarity;
  both are **unique** (nothing else provides DAG topology / engine state) so
  neither falls under the 42→26 principle. `nika:threads` gains an **advisory**
  note (its counts reflect the engine's concurrency model · impl-dependent ·
  coarse adaptive-throttling · not a portable contract-precise number).
  > ⚠️ **§2.7 amendment 2026-05-27 evening · ADR-088 unified** · same-day after
  > the KEPT verdict above, the next Rams sweep applied the « one super-powerful
  > builtin · multi-mode args » pattern to the 4 introspection builtins
  > (`cost` + `records` + `dag_info` + `threads`) and collapsed them into
  > `nika:inspect view: <which>` view-discriminated · single registration · zero
  > capability loss. The KEEP-vs-NUKE decision above stays correct (those
  > capabilities are unique and stay shipped) · the EXPOSURE-SURFACE changed
  > (4 builtin names → 1 with view enum). Same § 42→22 principle as ADR-086/087.
- **ADR-086 · `csv_to_json` → `convert` universal multi-format.** Same Rams
  pattern · ONE super-powerful builtin (`nika:convert format: <X> direction:
  encode|decode`) subsumes csv↔json + yaml↔json + toml↔json + base64↔text ·
  zero capability loss · -1 builtin (was 26 · now 25 after this).
- **ADR-087 · `sleep` + `wait_until` → `wait` unified.** Same Rams pattern ·
  ONE super-powerful builtin (`nika:wait duration: "5s" | until: <ISO 8601>`) ·
  -1 builtin (now 24).
- **ADR-088 · 4 introspection → `inspect` view-discriminated.** Same Rams
  pattern · `nika:inspect view: cost|records|dag_info|threads` · -3 builtins
  (now **22 · final**).
- **Schema · expression-leaf `format` tags + JSONPath→jq alignment.** The
  hand-derived `schemas/workflow.schema.json` now tags its expression leaves ·
  `when:` (task + `on_finally`) carries `"format": "cel-expression"` · `output:`
  binding values carry `"format": "jq"`. These are LSP hooks (annotation-only ·
  validators ignore unknown formats · zero structural break) for future
  CEL-namespace / jq-path completion. Same change corrects the `output:`
  description, which still read « RFC 9535 JSONPath bindings » — the schema was
  lagging the already-decided prose (one data language · jq) · now aligned to
  spec/04-variables.md §216-225. The closed builtins-enum (LSP autocomplete of
  the 27) is deliberately deferred to the engine-generated `nika-schema`
  (schemars) output — a flat grep of `stdlib/builtins-v0.1.md` returns 41 names
  (27 canonical + 14 documented-as-cut), proving the enum needs structured
  codegen, not a drift-prone hand-edit.
- **Output model hardened · 5 coherence fixes (04-variables).** Audit of the
  output/binding surface against CEL + jq semantics + SOTA workflow engines
  (GitHub Actions · Argo · Temporal · n8n · Dagger) · all read the task result
  as an OBJECT, never a bare value. (1) `tasks.X` is the **result record** ·
  the bare-alias « `tasks.X` == `.output` » is removed (it made `tasks.X` both
  a scalar AND a record-with-`.status` · which CEL cannot type) · the output is
  always `${{ tasks.X.output }}`. (2) A binding resolves to **exactly one jq
  value** · a stream (`.users[]`) is a parse-time error · collect with `[ … ]`
  (`[.users[].email]`) · the canonical example was a stream-producing bug · now
  fixed. (3) **Object→string** substitution renders as compact deterministic
  JSON (sorted keys) · controlled via jq `@json`/`tostring` in `output:` (no
  pipe-filters). (4) `output:` jq is **pure jq over the raw output** · no
  `${{ }}` nesting (the 2 expression layers never mix in one string) · jq-var
  parametrization is a v0.2 candidate. (5) `.started_at`/`.ended_at` exposed
  (were reserved-but-hidden) · the dual-access example fixed (used the reserved
  `status` binding name + JSONPath `$.` syntax · now `http_status` + jq).
- **`output_format` task field REMOVED** (drafted in pre-public hardening ·
  removed before any adopter · net-never-shipped). It duplicated the per-verb
  output mechanisms (`exec.capture` · `infer`/`agent` `schema:` · the
  `nika:validate` builtin) AND its default table had drifted out of sync with
  02-verbs (claimed `exec:`/`agent:` default to `structured` · while 02-verbs
  says **stdout string** / **final-message string**) — a literal second source
  of truth contradicting the first. Output **shape is per-verb · one source**
  (the `.output` table in 02-verbs). Binary output is **tool-determined**
  (MCP image content · binary read) · opaque · flows tool→tool · file-mediated
  for `fetch`/`exec` — no task-level type enum (the source + sink tools each
  already declare their own type · the middle hint was redundant).
- **`on_error` simplified · 4 modes → 3.** `fallback:` + `value:` merge into
  one `recover:` field (a `${{ }}` ref resolves to either a task output or a
  literal) · plus `skip:` and `fail_workflow:`.
- **`depends_on` is the success-gate.** A redundant `when: status == 'success'`
  is discouraged — `when:` is for conditions *beyond* the default gate. A
  `when:` / `with:` reference to `tasks.<id>` **MUST** declare `<id>` in
  `depends_on:` (parse-time error otherwise · no invisible edges).
- **Envelope → `nika: v1`** · one field (was `apiVersion` + `schema`) ·
  follows the OpenAPI `openapi: 3.1.0` pattern (document type discriminated by
  the `workflow:` key).
- **The 4 verbs are absolute** · `infer` · `exec` · `invoke` · `agent`. The
  count is locked at 4 forever — `fetch` is a TOOL (`invoke: nika:fetch`), not
  a verb. A 5th verb would require `nika: v2` (never).
- **Expression language = CEL** · everything inside `${{ }}` (substitutions +
  `when:` predicates) is a documented subset of CEL · validated ·
  non-Turing-complete · portable.
- **`when:` is a CEL boolean** · the engine rejects non-boolean expressions at
  parse time · no truthy coercion (explicit comparison required).
- **Task `id` = snake_case** (`^[a-z][a-z0-9_]*$`) · ids appear in CEL paths
  where a hyphen is the minus operator. The `workflow:` name stays kebab-case.
- **`infer:` and `agent:` message fields unified** · both take `system:` +
  `prompt:`.
- **Tool reference grammar** · `<namespace>:<path>` with a `/` hierarchy
  (`nika:write` · `nika:connectome/recall` · `mcp:browser/navigate` · globs
  `mcp:browser/*`).
- **Agent tools default-deny** · `agent.tools:` absent → no tools (least
  privilege · pure conversation).
- **Cross-cutting fields are task-level** · `timeout` and `retry` live on the
  task, not inside a verb block.
- **One duration format** · Go / Kubernetes-style strings (`"5s"` · `"1h30m"`)
  for task `timeout`, `nika:sleep`, everywhere — quoted (YAML numeric-trap
  defense). Replaces the prior numeric `_ms` fields.
- **Model selection · one field** · `model: <provider>/<name>` (the provider is
  the prefix · `anthropic/claude-sonnet-4-6` · `openai/gpt-4o`). Removes the
  silent-nonsense trap of a separate `provider:` field. Local-vs-cloud **is the
  prefix** · `ollama/…` · `lmstudio/…` = local (no key) · the cloud providers
  use `${{ secrets.* }}`. **14 providers** (8 cloud incl. `openrouter` —
  promoted to a first-class provider per D-2026-06-10-N2 · 5 local · `ollama` ·
  `lmstudio` · `llamacpp` · `localai` · `vllm` · 1 test `mock`). Any other
  OpenAI-compatible backend rides the `openai` + base-URL escape hatch.
  Provider config stays out of the workflow — a workflow only *selects*.
- **`secrets source:` is a closed enum** · `vault` (default · sovereign) ·
  `env` (an OS env var · still masked) · `file` (mounted secret).
- **`exec.env` vs envelope `env:` disambiguated** · envelope `env:` = workflow
  config (`${{ env.* }}`) · `exec.env` = the subprocess OS environment (not
  auto-connected · pass values explicitly).

### Added

- **`outputs:` envelope block** · the workflow declares **what it returns** —
  the symmetric twin of `vars:`. Untyped (a bare `${{ tasks.X.output }}` ref)
  or typed (`{ value, type, description }`). Typed `vars:` + typed `outputs:` =
  the complete callable contract (typed in · typed out).
- **`agent:` gains `schema:`** · an agent may declare a JSON Schema to validate
  its **final message** as structured output (same contract as `infer.schema:`).
- **`for_each:` concurrency control** · `max_parallel:` (cap concurrent
  iterations · default unbounded · `max_parallel: 1` forces sequential) +
  `fail_fast:` (abort-on-error policy · default true). `for_each` is **parallel
  by default** — unlike Python's sequential `for`.
- **`on_finally:` task field** · cleanup-hook mini-tasks that **always** run
  after the parent task completes (success / fail / timeout / cancel) ·
  sequential · best-effort (errors logged, not propagated). cf Argo `onExit` ·
  Temporal `defer` · GitHub Actions `if: always()`.
- **5 stdlib builtins** · `nika:notify` (one builtin · `channel:` enum
  webhook / slack / email / discord / sms) · `nika:uuid` (v7 default ·
  timestamped · sortable · RFC 9562) · `nika:date` (op-discriminated ·
  TZ-aware · ISO 8601) · `nika:hash` (blake3 default · sha256 / sha512 ·
  md5 / sha1 excluded as broken for crypto) · `nika:wait_until` (absolute
  timestamp · sister to `nika:sleep`).
- **`for_each:`** · bounded map / fan-out over a static list or a prior task's
  array output (`${{ item }}` · `${{ index }}`).
- **`${{ secrets.X }}`** · 5th variable namespace · vault-backed · masked in
  logs · the modern `env` ⊥ `secrets` security split.
- **Typed `vars`** · optional `{ type, required, default, description }` form
  (input validation + schema generation) · the simple `name: value` form is
  preserved.
- **`nika:done`** · agent-loop completion sentinel · error if invoked outside
  an `agent:` loop.
- **YAML conventions section** (in `01-envelope`) · one rule covers the classic
  generated-config footguns (the Norway problem `no` → boolean · leading-zero
  octal · sexagesimal `12:30` · version floats `1.10` → `1.1`) · quote anything
  that could be misread.
- **YAML multi-line guidance** · `|` (literal · preserves newlines) is canonical
  for prompts / system / command fields · `>` / `>-` (folded) **forbidden** in
  prompts (collapsing newlines corrupts LLM intent).
- **Canonical JSON Schema** · `schemas/workflow.schema.json` is the
  machine-readable companion (envelope + task + verb shapes) for editor
  autocomplete + inline validation — the same DX as GitHub Actions / Docker
  Compose. The prose spec stays normative.
- **Retry `jitter`** · default on · full-jitter / equal-jitter family (AWS
  exponential-backoff-and-jitter) · anti-thundering-herd.
- **Conformance levels clarified** · Core is a static-check mode (`when:` /
  `for_each:` references resolve to known namespaces but are not evaluated) ·
  runtime evaluation is Level 2.

### Forward-compat — documented, not applied

Long-horizon v0.2 candidates (each needs an explicit re-lock + spec amendment) ·
sessions / threads (multi-turn context · LangGraph-style checkpoints) · workflow
composition (`include:` · sub-workflow execution · Argo-style) · cost-tracking
output fields (`tasks.X.cost` / `tokens` / `provider`) · multi-agent handoffs ·
cost-aware model routing (per-task cheap-vs-expensive switching).

> Still towards v0.1.0 GA · examples + conformance fixtures + JSON schemas
> pending.

---

## [0.1.0-draft] — 2026-05-22

### Added

- Initial spec repo · Apache-2.0 (patent grant for implementers).
- `spec/` · 9 sections · envelope · 4 verbs · DAG · variables · errors · stdlib
  contract · conformance · out-of-scope.
- `stdlib/` · curated v0.1 lists (13 providers · 9 extract modes · builtins ·
  media builtins deferred to a later stdlib release).
- `examples/` · placeholder (26 canonical workflows pending).
- `conformance/` · placeholder (test suite for the « v0.1-compliant » claim).
- `schemas/` · placeholder (JSON Schemas for `yaml-language-server`).

### Decisions

- **5 pillars immutable forever** · envelope · 4 verbs · DAG · variables ·
  errors. Everything else evolves in the stdlib.
- **License split** · the spec is Apache-2.0 (adoption + patent grant) · the
  reference engine is AGPL-3.0-or-later (anti-extraction).
- **Stdlib v0.1 inclusion list** · the providers / extract modes / builtins
  shipped at v0.1 (see `stdlib/`).

---

## Why no « 0.0.x »

> **Note · 2026-10-23.** No GA release is scheduled. Engine 0.123.0, the
> open-source reference release, embeds this spec at `6390b08` (`VERSION`
> reads `0.2.0-draft`), and after it the project is maintained: security
> fixes, bug fixes and compatibility. The GA plan below is kept as history;
> it is how the first draft meant to release.

This spec starts at v0.1.0-draft because it **derives from empirical
examples**, not from scratch · an earlier Nika prototype already ran 26
canonical workflows. The v0.1 spec distills that experience into the locked
contract.

The first GA release (`0.1.0`) is cut when ·

1. All 9 spec sections finalized + reviewed.
2. 26 examples published clean (`examples/`).
3. Conformance tests published (`conformance/tests/`).
4. JSON schemas consumable by `yaml-language-server` (`schemas/`).

After GA the 5 pillars are immutable forever. The stdlib evolves independently
via its own versioning (`stdlib/providers-v0.x.md` · etc.).
