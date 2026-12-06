# Trace verify contracts · LIVE (engine-consumed)

The execution-half contracts of [17 · Trace](../../../../spec/17-trace.md)
(NEP-0007): a journal (`trace.ndjson` · chained · byte-verifiable)
plus the verify verdict the walk MUST reach. A fixture is either an engine
journal or an explicitly documented synthetic variant of one. A synthetic
variant tests the reader; it is never evidence that an engine produced its
added observations. The static gate ignores this tier (no `input.yaml`); the
executable proof is engine-side (`nika trace verify` · the reference
engine replays every fixture in its conformance battery and holds the
verdict).

## Contract shape

```
tests/runtime/trace/<NNN-name>/
├── golden.nika        the workflow the journal ran (when supplied)
├── trace.ndjson            the journal under verification
└── expected-verify.json    { "verdict": …, "cost_replay"?: …, "note": … }
```

`verdict` is the WALK's (below). Optional fields assert what the
walk does not ·

- **`cost_replay`** — the independent budget-meaning leg (15 §the
  semantic hash · the pinned pricing table): `replayed` when the pin
  names a table this engine holds and the budget verdict is re-judged ·
  `refused` when it names one the engine does not · `unrecorded` when
  the journal carries no pin at all. The three arms live at `007`,
  `006` and `001`. The legs never gate each other: a refused
  cost-replay leaves a `clean` walk clean.
  The command-level differential reads the engine's separate `COST-REPLAY`
  report from the ordered `lines` of the verify JSON report; missing,
  ambiguous or unrecognized evidence fails this assertion, and a `replayed`
  re-judgment must be the next line of its marker's own entry. A known pin
  alone does not stand in for an actual budget re-judgment.
- **`prologue`** — `{present: [...], absent: [...]}` over the boot
  manifest's fields (17 §the prologue). It asserts CONTENT, not a
  verdict, which is why it is a field of its own: `absent` is a real
  claim, because a manifest states only what exists and a reader says
  « unrecorded » rather than guessing. An ambient run listing `seed`
  under `absent` is the law holding, not a gap.
  Optional `input_origins` is the exact input-name → channel map decoded
  from the prologue's JSON-string `inputs` field (04 §typed workflow
  inputs). Missing, malformed, duplicated or misattributed origins fail
  this assertion even if the journal's chain is intact. This names the
  supplying channel; it proves neither caller identity nor authorization.
  The command-level differential checks these fields independently of the
  chain verdict. Its selftests include negative channel substitutions.

Absent fields mean the fixture makes no claim there. The top-level expectation
keys are closed to `verdict`, `cost_replay`, `prologue`, `items`,
`harness_media`, `harness_tool_calls` and descriptive
`note`. Unknown assertions and misspellings are fixture errors before any engine
invocation; an adapter cannot silently ignore a claim it does not implement.

`items` optionally maps task ids to the complete expected item arrays, or
`null` when no complete table may be projected. Fixture `008` is a real
native fan-out with paged evidence; `009` removes its first page and
recomputes the unkeyed chain. Both walks are internally consistent, but
only `008` permits a complete item projection. This is a semantic
completeness check, not an authenticity claim against coherent rewriting.
The command-level differential compares these assertions to the engine's
`nika trace outputs <trace> --json --color never` task projection, version 2
(`outputs_version: 2`, bound to the same journal path): only each task's
`id` and `items` are read, and a version-1 projection is `UNSUPPORTED`.
Unsupported commands, nonzero exits, malformed output and duplicate task
identities fail the assertion; a runner never silently skips it or
reconstructs the expected table on the engine's behalf. Row order and typed
field values matter.
The expectation JSON must also reject duplicate keys at every depth and
non-JSON numeric constants. A present `items` map must name at least one
nonempty task id, with an array or `null` for each value. Omit `items` to make
no claim; an empty row array is a valid assertion of a complete empty table.
An invalid expectation is a fixture error, never an engine success or failure.
Invalid UTF-8 and exponent overflow (for example `1e999`) are fixture errors
too. A `cost_replay` claim must name one of its three arms; a `prologue` claim
must be an object with correctly typed field lists and origin map. Presence
and absence lists use unique nonempty names and cannot claim both for one
field. These checks all precede the first engine invocation.
The prologue key set is closed to `present`, `absent` and `input_origins`;
unknown spellings are errors. Its reader skips leading blank journal lines,
but never skips a malformed initial event to find a later boot. An unreadable
initial event fails the prologue claim, without reclassifying the engine call
as a crash. The prologue is read from the same journal bytes the engine
commands read; a journal that changes while they run invalidates the
measurement.

### Harness-image receipt assertions

`harness_media` is a nonempty task-id map. Each task has exactly these keys:

```json
{
  "observations": [],
  "terminal_count": 0,
  "complete": true,
  "model": {
    "model_reported": null,
    "model_reported_source": null,
    "model_served": null
  }
}
```

`observations` is the ordered list of `{attempt, iteration, image}` rows in
that task's current observation leg. `attempt` is a positive integer;
`iteration` is null or a nonnegative integer. A null row explicitly expects a
malformed observation frame; it can never support `complete: true`.
`terminal_count` is a nonnegative integer or null for an absent/unusable count.
`complete` requires a start, a terminal, an exact count, no malformed rows and
no images after the terminal. A new task start/cache hit resets the leg.

The image assertion is the closed `nika/harness-image-observation@1` receipt:
`schema`, `source`, `tool_call_id`, `mime_type`, `received_bytes`, `blob`,
`storage`, `storage_failure`, `received_sha256`, `reported_saved_path`,
`file_verified` and `permission_evidence`, and `saved_path` when the engine
wrote the image. That is the `save:` path as the workflow declares it after
rendering, its run secrets masked, not necessarily relative to the project (a
host path can appear): a nonempty path with no NUL, never on a `storage: none`
receipt, and never opened by the reader. Permission evidence is the literal
`separate permit_checked frames`. The nullable fields stay null when unknown.
A receipt has one of two sources ·

- `harness_reported`: `tool_call_id` is a string, `file_verified` is false,
  and the receipt holds no other key.
- `seat_session_folder`, an image the engine took from the seat's session
  folder ([17](../../../../spec/17-trace.md#harness-image-observations-additive)):
  `tool_call_id` and `reported_saved_path` are null, `file_verified` is true,
  the MIME type is `image/png`, `image/jpeg` or `image/webp`, the received size
  is 1 byte to 6 MiB, `storage` is not `none`, and four more keys are
  required: `seat` (`antigravity`), `folder_entry` (a nonempty file name of at
  most 765 bytes, neither `.` nor `..`, with no `/` and no NUL),
  `file_mtime_ms` (an integer from 0 to 2^64 − 1) and `request_tool_call_id`
  (null, or a nonempty id of at most 768 bytes).
`storage: none` has no received bytes, digest, blob or storage failure.
Received bytes use a nonnegative size and a lowercase hexadecimal SHA-256.
`stored` additionally requires a `{hash, mime_type, size}` blob locator with a
`blake3:` digest, matching size and compatible MIME; `failed` has a failure
string and no blob; `unconfirmed` has neither blob nor store answer.
Missing blob metadata never satisfies a stored-receipt assertion.
The reader bounds each image JSON string to 64 KiB; malformed or larger
observations remain incomplete, never truncated into complete evidence.

The model object has exactly the keys shown. `model_reported_source` is null
or `session_config`, `confirmed_selection`, `accepted_request`, `unspecified`;
reported names are strings or null. This assertion version requires
`model_served: null`: configuration/selection reports cannot satisfy a
response identity attestation. An observed served-identity field diverges
from this explicit absence claim; it is not silently discarded.

Like `prologue`, this assertion reads the exact frozen journal bytes, after
the native verifier reply is required. It does **not** test `trace outputs`
or another engine UI projection. Neither the reader nor the fixture opens
`reported_saved_path` or a blob locator. Even `storage: stored` checks a
linked receipt only; current blob existence, successful image decoding,
permission, invoice and served model require their own evidence.
The image fixtures declare synthetic additions and their source digest in
`provenance.json`. Their offline reader tests are not a live engine result.
Fixture `033` is an `agent:` task's image taken from its seat's session folder
and saved, after the session frame, the image call's row and request record,
and the folder read that 17 requires; the published 0.126.1 binary, which
predates that source and those kinds, walked its chain once as `clean`.
Fixtures `037` and `038` are synthetic variants of `033` whose request record
is `nika/harness-image-request-observation@2`: `037` from
`antigravity.generate_image`, with references judged against a session
directory, and `038` from `antigravity.image_subagent`, whose references are
`null`. Their `provenance.json` records the inputs they were built from (the
session directory, the prompts sent, the raw input), and the offline test
recomputes each record's judgements from them; the published 0.126.1 binary
walked each chain once as `clean`. Fixtures `039` to `045` are synthetic
variants of `033` for an image the engine drew through its own tool
(02 §Harness images `draw:`): `039` one drawn image, its `nika.draw` record
(`@3`, source `engine_served`, `request_sent: true`) and its `engine_draw`
observation (`@2`); `040` a call past `max:`, recorded `failed` with
`request_sent: false` and no image; `041` a call whose one reference lies
outside the session directory, refused before any read; `042` a seat that
refuses the engine's tool server, so the task fails `NIKA-INFER-001` with no
session frame; `043` a seat that asks about the tool, the engine's `allow`
decision joined by the seat's asked row, titled with the attempt's server
name; `044` a reference outside `permits.fs.read`, a `deny` read frame and
the task failed `NIKA-SEC-004`; and `045` an admitted reference, an `allow`
read frame and the image drawn in edit mode. Their `provenance.json`
records the inputs (the session directory, the prompts sent, the declared
draw and each call's references); the offline test checks the order, the
joins, the bound and the judgements those inputs give, and the published
0.126.1 binary walked each chain once as `clean`. The kinds `agent_image_folder_read`,
`agent_image_request_observed` and `agent_session_opened` (17) have no
assertion family in `expected-verify.json` yet: these journals are
synthetic, and the offline tests check their order, keys, versions, join and
the judgements their inputs give.
Unknown keys, impossible complete claims and ill-typed expectations fail
before any engine command; they are never silently ignored.

### Harness tool-call row assertions

`harness_tool_calls` is a nonempty task-id map. Each task has exactly these keys:

```json
{
  "calls": [],
  "not_recorded": null,
  "decisions": []
}
```

`calls` is the ordered list of the rows of that task's current observation leg,
one per `agent_tool_call_observed` frame that carries `harness_tool_call`: a
`{attempt, iteration, call}` object for a readable row, the string `"withheld"`
for a row whose `harness_tool_call` is exactly `***` and whose frame carries a
well-formed `attempt` (and `iteration`, when present; the producer's sink
withheld it: never a call, never malformed, never joined), or null for a row a reader cannot read
(text that is not one JSON object, a row over 131,072 bytes, a row of another
shape or out of its bounds, or a frame without a well-formed `attempt` or with
an ill-formed `iteration`). It holds at most 256 entries.
`call` is the closed `nika/harness-tool-call-observation@1` row of
[17](../../../../spec/17-trace.md#harness-tool-call-observations-additive):
every key present, `kind` and `status` from their closed words, sizes as
nonnegative integers or null where the chapter allows it, at most 8
`locations` (8 when `locations_more` is positive), an id of at most 768 bytes
and paths of at most 12,288 (three times their bounds: an upper bound on what
masking makes of them, since hits that overlap or touch merge into one `***`),
integers of at most 2^64 − 1, the title and each path folded (no control
character, no whitespace but U+0020, trimmed), a `think` call's title empty
and not cut, `title_cut` true exactly when the title was cut, and a title of
more than 1,024 bytes only as the display cut makes it: its longest head and
tail of at most 512 bytes on scalar boundaries, so 509 to 512 bytes each,
around the marker, which is, byte by byte, a space, U+2026, a
space, `[`, the decimal count with no sign, leading zero or separator, a
space, `bytes not shown]`, a space, U+2026 and a space.

`not_recorded` is the positive count the task's count frame carries in
`harness_tool_calls_not_recorded`, or null when no frame counts rows left out;
it is not null only after 256 rows. `decisions` lists, in journal order, the
`{tool_call_id, plane, decision, attempt, iteration, rows}` of each of the
task's `permit_checked` frames that names a `tool_call_id`, where `attempt`
and `iteration` are the frame's own and `rows` the ascending indexes in
`calls` of the readable rows with the same attempt, iteration and id: the join
of an ask with its row. A new task start or cache hit resets the leg.

Whatever the claim, a reader reports a difference for a frame of this kind
before its task's start, after its terminal frame (`task_completed`,
`task_failed`, `task_skipped` or `task_cancelled`) or after the run's terminal
workflow frame (`workflow_completed`, `workflow_failed`, `workflow_cancelled`
or `workflow_paused`, which names a paused task) until a new
`workflow_started`, a 257th row, a count frame before the 256th row, after
another or without its attempt, a row after the count frame, and a frame with
both `harness_tool_call` and `harness_tool_calls_not_recorded` or neither. The
reset of a leg does not clear it: the difference stays named after a later
start of the task or a later run in the same journal.

There is no `complete` claim: the journal cannot show that a seat reported
every call, so a reader asserts the rows it folds, never their completeness.
Like `harness_media`, this assertion reads the exact frozen journal bytes after
the native verifier's reply, opens no path a row names, and judges no call:
the decision stays the `permit_checked` frame's. Unknown keys and ill-typed
expectations fail before any engine command.

Fixtures `026` to `032` are synthetic variants of `001`, each recording in
`provenance.json` its construction, one run of the reference engine's
`nika trace verify --json` on its bytes with the verdict word the runner's
trace door reads from that report, and the engine's own fold of its rows, both
by an unreleased development build of a commit on an unmerged branch. What
re-proves them durably is the engine's conformance test, which re-verifies
these bytes on every engine change once the engine's spec pin includes them.
The cases are: a read (`026`), an asked command whose
long title is cut and whose decision names it (`027`), a call with no final
status (`028`), 256 rows and the frame counting 44 rows not recorded (`029`),
a withheld row (`030`), an asked command whose id, title and path are cut
inside a character and whose bounded id still joins (`031`), and two items
naming the same call id, each joined to its own decision, with the bound held
across the items (`032`). They test the reader; they never show that an
engine writes these rows.

Fixtures `011` and `012` retain actual inline and paged item observations
with `failed`, `cancelled` and `never_started` rows. `013` is the historical
zero-cancelled count omission. `014` omits a required cancelled count, `015`
changes that count, and `016` substitutes an unknown paged status; their
chains remain consistent but their item projections MUST be incomplete.
Each case records its source hash, engine pin and exact mutations in
`provenance.json`. Re-chaining these unkeyed negative fixtures tests the
reader's semantic completeness rules, never authenticity against rewriting.

Fixture `025` is a real composition run (14 law 8): every item row names the
child trace its iteration ran (`child`, whatever the row's status, a
`cancelled` row included), a retried iteration adds `child_attempts`, and the
journal keeps the `task_retrying` and terminal `child` rows of plain calls;
the door asserts the two `items` tables only. It holds the parent journal alone:
the reference engine's verify then adds one line per cited child that is not
beside it, and the verdict and the exit do not change.

Fixtures `034` to `036` hold the item rows of
[17 §Per-item evidence](../../../../spec/17-trace.md#per-item-evidence-additive).
Each is a synthetic variant of `001` whose `think` task becomes a fan-out on a
harness seat: two `ok` rows, each with its own `duration_ms` and the model its
own session reported (`034`); an `ok` row with all three fields, a row that
failed before any prompt with its time and no model, and a `never_started` row
with none of them (`035`); and a failed row that keeps its time and its
session's model beside its code (`036`). The `items` assertion compares every
row field, so a reader that drops a field, copies one row's model to another
or writes a `0` for a fact its iteration lacks diverges.
`scripts/test_runtime_differential.py` also checks that each claim is the
journal's own table, that the task terminal carries no `model_reported` and
no numeric meter, that a `never_started` row carries none of the fields, and
that a `cancelled` row carries no `duration_ms`. Each `provenance.json`
records the construction and one run of the published 0.126.1 binary, which
predates the fields: it walks each chain `clean`, and its projection keeps the
fields as uninterpreted row data, so the door agrees.

DEBT declared (never closed in silence): no engine writes these fields yet, so
`034` to `036` prove the reader only, never that an engine writes them. No
fixture shows a `cancelled` row, so its rule (never a `duration_ms`) is
stated and checked as a law, never shown. The
producer's proof is a real fan-out journal on a seat, recorded like `025`. It
is owed with the reference engine's change
([nika-open/nika#2017](https://github.com/nika-open/nika/issues/2017)), and the
coverage matrix names it `DECLARED-UNQUALIFIED` until then.

Verdict law · four classes, and the first three all mean « the chain
walks » ·

- `clean` (17 §the permit witness · NEP-0007 law 3) — the chain walks
  and every required frame is present, the lifecycle terminal included.
- `finding` — the chain walks but a NEP-0007 requirement is unmet (the
  absent witness on an effectful run · old journals land here honestly).
- `incomplete` (17 §the end of the run · NEP-0011 law 3) — the chain
  walks and no lifecycle-terminal frame is ever reached: the run was
  killed or crashed between writes. Its own class on purpose — never
  success, never silently failure, never forgery. A dying process cannot
  attest its own death, so the classification is the READER's, and the
  verify exit is `incomplete`'s own class (5 · engine ADR-129 · 0.118):
  never 0 (a walk that reached an end), never 2 (forged).
- `forged` — the chain breaks (any byte edit, insertion, deletion,
  reorder).

A journal whose LAST line is half-written is a fourth thing again (a
torn tail · a crash mid-write, not tampering) and the engine names it
separately: conflating it with `forged` would make every crashed run
look tampered with.

`refused` is the fifth entry and the only one that is NOT a walk
verdict: a decode bound fired **before** the walk ran (15 §the verifier
is a fortress · the 1 MiB line bound · the 256 MiB file bound), so the
journal has no verdict at all. Refusal is total — never a truncate and
continue — and it exits nonzero, where every walk verdict that reached
an end exits on the tier ladder and `incomplete` exits on its own class.

A bound fixture costs its bound: `005` carries a 1 MiB line because
that is the only way to cross a 1 MiB bound. One repeated byte packs to
about 1.7 KiB, the same trade `yaml-profile/invalid/document-over-cap.nika`
already makes on the authoring side.

## Command-level reading · the reference engine's JSON report

The command-level differential reads `nika trace verify <journal> --json
--color never` on one absolute journal path: one JSON document framed by its
exit (stdout for 0, 2 and 5; `nika: ` and the document on stderr for 3), with
`verify_version` 1, `trace` equal to that path and `exit` equal to the process
exit. Only these families yield a verdict; every ladder has `replay`
`not-asked`. A line that begins with a leg marker (`UNSEALED — `,
`SEALED — `, `SEAL FORGED — `, `ANCHORED — `, `ANCHOR FORGED — `,
`REPLAYED — `, …) states that leg: it must agree with the typed field, and a
refusing leg is always stated. A non-ladder report states no leg, except a
buried seal's own `SEAL BURIED — ` line.

| report | exit | verdict |
|---|---|---|
| ladder `ok`·`unsealed`·`not-present`, `sealed`·`sealed`·`not-present` or `anchored`·`sealed`·`anchored`, headline `intact`, no witness finding | 0 | `clean` |
| the same ladder with exactly one witness `FINDING — ` line | 0 | `finding` |
| ladder `ok`·`unsealed`·`not-present`, headline `incomplete`, liveness `alive`, `dead` or `unknown` | 5 | `incomplete` |
| ladder with a `forged` seal, or `sealed`·`sealed` with an anchor `gap` | 2 | `forged` |
| `broken` (`BROKEN at line …`) or `buried-seal` (`TAMPERED — …` with its `SEAL BURIED — ` line) | 2 | `forged` |
| `line-over-long` (the line-bound report, its size above its bound) | 2 | `refused` |
| `refused` with the exact total-file-bound report for this journal | 3 | `refused` |

A torn headline attests no lifecycle end: it is `UNSUPPORTED` for a `clean`,
`finding` or `incomplete` claim and a divergence from the others. An
unattributable seal, an unchained, empty or unreadable journal, and a refusal
without the file-bound report (a key refusal) agree with no current fixture.
An unknown family, value or version is `UNSUPPORTED`; any other reply is a
divergence, never a verdict inferred from its exit.
