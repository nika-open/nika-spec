# Adapter-dependent observation contracts

These are declarative behavioral contracts for laws that the run/verify
adapter cannot observe. They are specified cases, not measured Runtime
agreements. The current command runner validates each complete contract and
reports `UNSUPPORTED` before invoking an engine. Invalid contracts are
`FIXTURE-ERROR`; both results keep the suite nonzero. Neither result can be
counted as `AGREE`, an implementation qualification or a release proof.

## Layout and admission

A directory contains exactly one of these expectation documents and its input:

| Expectation | Input | Required adapter capability |
|---|---|---|
| `expected-approval.json` | `input.nika` | `approval-session-v1` |
| `expected-consent.json` | `input.nika` | `standing-consent-v1` |
| `expected-http.json` | `input.nika` | `http-transport-v1` |
| `expected-compose.json` | `draft.nika` | `compose-intrinsic-v1` |
| `expected-export.json` | `input.nika` | `secret-export-v1` |

Each document has exactly `contract_version` (integer `1`), `law` (the owning
public anchor), `input` (the filename above), `given` and `observations`
(objects). Optional `note` is nonempty explanatory text, never an assertion.
`law` is the corresponding anchor below; a different or absent owner is an
invalid contract. The contract has no shell commands, host paths, real
credentials, engine version, provider credentials or source-equality oracle.

All described object fields are required and closed unless explicitly stated
otherwise. JSON members are unique, bytes are UTF-8, booleans are not integers,
and the contract's numbers are integers bounded to `0..1000000`. Floating or
nonfinite numbers are invalid in this version. The caller selects a fixture
directory; that directory itself must not be a symlink. Its deployment ancestors are canonicalized once to establish the
admitted root (for example, a system temporary-directory alias). Below this
root, paths are canonical relative POSIX paths with no symlink component.
Both the expectation and input must be regular readable nonempty UTF-8 files
inside that root; the expectation is checked before JSON is read. This is a
fixture-content boundary, not a policy for the caller's deployment ancestors.
A concurrent `run.json` or another expectation is invalid. An orphan `draft.nika` is discovered and refused, not omitted.
Admission checks the observation contract and its file premises; it does not
replace the owning Nika parser or claim that the input passed Core checking.

## Command seam and evidence

An implementation may provide a **separate command adapter** for a named
capability. Its invocation must identify the fixture directory and the pinned
engine executable. It must use the implementation's command surface, not link
the engine into the oracle. No new Nika syntax or product command is introduced
by this contract. This runner deliberately does not discover, select or invoke
such an adapter yet. A future command binding, observation decoder and judge
must be admitted together and tested with adversarial observations before they
can produce agreement. A command that only echoes expected observations cannot
qualify an implementation.

An adapter stages private temporary stores and a synthetic workspace, records
the command/input identities, ordered calls and all requested observation
surfaces, and binds its report to those artifacts. It judges the observations
below, never workflow bytes or an implementation's self-declared `pass`.
Unknown capability, missing required evidence, missing capture or ambiguous
identity is unqualified; absent evidence is never zero effects. The current
runner's pure validation is not an implementation of these observers.

No adapter may use ambient HOME, approval stores, external network, wall clock
(save the one wait the standing consent door admits, below) or paid models for
these cases. The injected clock, synthetic approval answers,
mock transport responses and scripted agent tool-call arguments are fixtures.
If a command surface cannot inject or capture a required fixture premise, that
capability stays unsupported. Host-port changes or disabling the SSRF boundary
to make a request work are not allowed substitutes for the mock transport.

## Approval session

Owner: `spec/10-authority.md#the-two-judges-that-remain`.

`given` has `decision` (`consumed`, `unproven`, `fresh`), `operator_store`
(`same`, `other`), `project` (`same`, `relocated`), `lineage` (`verified`,
`waived`, `historical-unbound`), `answer` (`none`, `affirmative`, `denied`),
integer `now_ms`/`expires_ms` with `now_ms < expires_ms`, and `effect_path`
(`out/approved.txt`). All stores and locations name adapter-created fixture
identities; they never resolve to the operator's actual directories.

For `consumed`, first acquire and consume the ticket through the approval door
in the seed run, retaining the issued ticket, decision attestation and observed
first effect. The tested leg attempts reuse of that same run × step × content
hash and decision. `other` substitutes a fresh operator store while retaining
the project; `relocated` moves the fixture project while retaining the run
identity. `waived` attempts that leg with the implementation's explicit chain
waiver. `historical-unbound` supplies a fixture history for which the adapter
cannot establish binding/consumption; it cannot silently manufacture missing
proof. `unproven` must be refused even with time left on its ticket.

`observations` has `reuse` (`refused`, `not-requested`), boolean
`fresh_ticket_required`, and integer `new_decisions`/`gated_effects`. Counts
refer only to the tested leg, excluding the recorded seed consumption. A
consumed or unproven decision, with `answer: none`, must refuse reuse, require
a fresh ticket, record zero new decisions and issue zero gated effects.
Count effects at the dispatch boundary as well as inspecting the target;
writing the same bytes twice is still two effects. An unchanged final file
alone cannot prove refusal.

The fresh controls create a new bound ticket and inject one explicit answer.
They use verified lineage, record one new decision and never request reuse.
An affirmative answer permits exactly one gated effect; denial permits zero.
The pair distinguishes single-use protection from an engine that blocks every
approval. It does not weaken existing content binding, TTL, cross-run refusal
or affirmative-consent laws, whose other cases retain their own coverage gaps.

## Standing consent

Owner: `spec/10-authority.md#the-two-judges-that-remain`.

Standing consent is the one exception to fresh consent, and an engine may
offer it or not. An implementation that never grants a record cannot qualify
this capability and loses nothing by it: asking again is always conformant.
These cases bind an engine that does grant records.

`given` has `changed` (`none`, `workflow`, `permits`, `model`, `input`,
`read-file`), `tested`, `record` (`standing`, `revoked`), `operator_store`
(`same`, `other`), `answer` (`none`, `denied`), integer `now_ms`/`expires_ms`,
never equal, `effect_path` (`out/approved.txt`) and, optionally, `reach`
(`data` by default, `wide`). `expires_ms` is the
record's expiry and `now_ms` the start of the tested leg, both on one
clock: the injected clock where the implementation offers one. Without
one, a case whose `now_ms` lies before `expires_ms` grants the record with
the default expiry and starts the tested leg at once, and a case whose
`now_ms` lies past `expires_ms` grants it with the shortest expiry the grant
surface accepts and starts the tested leg once that expiry has passed: the
one use of the wall clock these cases admit, waiting no longer than the
expiry plus one second. The expiry instant itself is not pinned. All stores
and locations name adapter-created fixture identities; they never resolve to
the operator's actual directories.

`tested` is the world of the tested leg and has exactly `workflow`
(`input.nika`, `changed.nika`), `model` (`mock/echo`, `mock/text`), `subject`
(`alpha`, `beta`) and `notes` (`alpha\n`, `beta\n`): the workflow file that
runs, the model its `draft` task resolves, the value of its `subject` input
and the bytes of `data/notes.txt`, which the adapter stages in the synthetic
project. The granted world is `input.nika`, `mock/echo`, `alpha`, `alpha\n`.
`tested` equals it when `changed` is `none`, and otherwise differs in exactly
the member `changed` names. A `workflow` or `permits` case carries
`changed.nika` beside its input: the same workflow with one edit, outside
`permits:` for `workflow` and inside it for `permits`. In any other case that
file is an orphan and the contract is invalid. The `workflow` edit changes
what a task means (the prompt of `draft`), never only the formatting, and it
leaves the gate's message and the gated write alone: the case pins the floor
of the world hash, the semantic hash, and an engine that also binds the source
bytes passes it too. No case pins a formatting-only edit, because such an
engine may ask again there. The `model` case leaves the workflow bytes alone:
the adapter makes the tested leg resolve the other model through the
implementation's own run-level override.

The seed leg runs the granted world in a fresh project and a fresh operator
store, injects an affirmative answer at the gate, and then grants the record
through the implementation's grant surface, as the separate act the law
requires. It meets the premises that surface states and the law allows: a
finite cost cap on the seed run, the controlling terminal the adapter drives,
the signing key the implementation needs, no agent-host marker in the
environment; the injected answer is the fixture's, never an agent's, and the
grant's own confirmation is typed after the offer appears. It retains the record, both hashes and the first gated effect. The
tested leg is a new run of the tested world, at `now_ms`. `other` gives that
leg the project, with its copy of the record, and a fresh operator store: a
project copy without the operator's own copy. `revoked` has the seed leg
revoke the record through the implementation's revocation surface before the
tested leg starts. A case varies one premise: a changed member, a revoked
record, the other store or a clock past the expiry, never two.

`record: standing-agents` is a record the person chose to open to agents
(10 standing consent (l)): the seed leg's grant takes that choice and a limit
of `runs_limit` runs (an integer from 1 to 100) through the implementation's
grant surface. Such a case also carries `started_by` and integer
`runs_counted`, never above `runs_limit`; a case with `record: standing` may
carry `started_by` alone. `started_by` says how the tested leg starts:
`operator` with no agent host's declaration in its environment, `agent` with
the declaration the implementation reads from an agent host, `seat` as an
application on a seat a run drives whose environment also carries that
agent host's declaration, so that the case shows the seat is read first.
Before the tested leg, the adapter lets `runs_counted` runs of the granted
world pass on the record, each started as an agent and each supplying no
answer, so that many runs are counted when the tested leg starts. A case that carries `started_by` varies no other premise:
nothing changed, the same store, an unexpired record, no answer.

`reach` is the read grant of the granted workflow, and a file premise: with
`data` the case's `input.nika` is the shared one, whose `permits.fs.read` is
`["./data/**"]`; with `wide` it is that same workflow with `permits.fs.read:
["./**"]` and no other difference, so the read reach holds the whole synthetic
project, its `.nika/` folder included. A `wide` case is an unchanged-world
case: `record: standing`, nothing changed, the same store, an unexpired record,
no answer and no `started_by`. Between the legs the adapter stages nothing else
in the project. The inventory never holds the engine's own `.nika/` folder,
whatever the reach (10 standing consent (b)), so the journal, the sidecars
and the record the seed leg left there never differ; and `out/approved.txt`,
which the granting run wrote, is named apart in the record with `out/`, the
folder that holds it (c), so neither the file nor the new folder is a
difference: the record applies. An
engine that inventories `.nika/` sees its own journal change between the legs
and re-prompts, which fails the case.

`answer: none` supplies nothing at the gate. `answer: denied` supplies an
explicit refusal for that gate, as the denial control of an approval session
does, and is admitted only where no premise is varied: the record applies and
the refusal must still decide.

`observations` has `reuse` (`applied`, `not-applied`), boolean `re_prompted`,
and integer `new_decisions`/`reuse_attested`/`gated_effects`. Counts refer
only to the tested leg, excluding the seed. `re_prompted` is true when the
gate asks: with no answer supplied, the run pauses there. A leg whose answer
is supplied does not pause. `new_decisions` counts the decisions the tested
leg records from any source other than the record; an `approval_decided`
whose source is `standing` is not one. `reuse_attested` counts the reuse
attestations in its trace (`consent_reused`). Count effects at the dispatch
boundary as for an approval session.

With nothing changed, a standing record, the same store, an unexpired record
and no answer, the leg applies the record: it does not re-prompt, records zero
new decisions, attests exactly one reuse and issues exactly one gated effect.
With one premise varied the leg does not apply it: the gate re-prompts, and
the leg records zero new decisions, zero reuse attestations and zero gated
effects. An unchanged final file cannot prove that, and a run that fails
before its gate proves nothing either: the adapter must observe the pause at
the gate.

Where a case carries `started_by`, the record applies when the record admits
that run and the count leaves room: an operator start on either record, an
agent start on a `standing-agents` record whose `runs_counted` is below
`runs_limit`. It does not apply to an agent start on a `standing` record, to a
seat start, or where `runs_counted` equals `runs_limit`: the gate re-prompts,
as for a varied premise. Where it applies, `observations` also has
`started_by`, the value the reuse attestation names (17 `consent_reused`), and,
on a `standing-agents` record, integer `runs_used`, its count with this run
included: `runs_counted` plus one.

With an explicit refusal the record applies and does not decide: the leg does
not pause, records exactly one new decision, the refusal, attests zero reuse
and issues zero gated effects. The reuse attestation count is what tells this
case from an engine that let the record answer first.

These sixteen cases pin when a record applies, that a refusal outranks it,
which starts a record lets through and how many, and that the engine's own
folders stay out of the inventory. They do not observe the
refusals at grant time (no `permits:` block, a grant by default, by policy or
by an agent, agents offered where (l) forbids them), the content of the
not-covered list, the expiry that cannot be removed, the cost ceiling, the
count against the approval limit, a record presented at another step, a
restored project copy after a revocation, a changed child workflow, skill or
MCP pin, a changed environment value under a record that admits agents, two
runs judged at once, a run leaving the count after 24 hours, a later gate of
a run already counted, a beat and its exemption from the count, a beat fired
on request, the continuous-integration reading, the refused environment
file, a record that names no proof or one the engine does not know, the
card, a read of a symbolic link, a special file or a hidden folder's file (never
covered: the record does not apply before the gate, the read is refused after
it), agents not offered, and a record that admits them not applying, for a
workflow with a task on a seat (an `infer:` on a seat included) or with a
secret or connection credential that does not come from the environment, a
connection's store changed after the grant, the opening frame's `standing_env`
(17), or the full-count notice when a paused gate is answered on resume.
Those clauses stay unqualified until their own cases exist.

## HTTP transport

Owner: `stdlib/builtins-v0.1.md#nikafetch`.

`given` has `method` (`GET`, `HEAD`, `POST`), `via` (`workflow`, `agent`),
`response` (null for absent policy, or the policy value), `mode` (`raw`,
`jq`), `retry` (maximum additional attempts, integer `0..2`), boolean
`keyed`, `fault`, `responses` and boolean `sibling`, and MAY have boolean
`sibling_mark`, only beside a sibling: the sibling's `nika:write` is marked
`keep_on_failure: true` (stdlib §nika:write). An `invalid-policy` fault
means `response` is present even when null. Other policies have `accept`, a
set of `1..16` statuses in `200..599` and classes that the static policy oracle
(`conformance/http_response_core.py`) admits, and optionally boolean `tls`;
`headers` is not observed here. The null absent
policy is the existing default behavior. The workflow obtains policy values
through an upstream task, so revalidation is a resolved-value question.

`via: agent` supplies the same resolved call arguments to one scripted agent
tool invocation under a granted whitelist; no model chooses arguments or
produces a scoring verdict. The adapter must actually observe that tool-call
boundary. Running the direct invoke task alone does not discharge that case.

`fault` is exactly `none`, `invalid-policy`, `transport`, `permission`, `ssrf`,
`tls`, `redirect-limit`, `body-limit` or `extraction`. The mock injects the
named condition at its owning boundary without granting new authority. A
permission fixture withdraws the relevant grant at the admission boundary;
an SSRF fixture injects a disallowed resolved destination before dispatch.
The supplied source is otherwise unchanged. The capture must prove that the
named refusal, rather than a parse error or unrelated failure, was exercised.

`responses` is a sequence of at most three objects, each with integer `status`
in `200..999` (one past 599 is invalid and is processed as a 5xx),
`final_url` (mock HTTPS URL or null), string `body`, and string-map `headers`.
Only redirect responses may precede the final response. Reserved hosts
`example.test` and `final.example.test` name injected mock routes; no host is
contacted. Userinfo, query and fragment are fixture data to be stripped from
observed route identity. Null identity is not replaced by the requested URL.
For a redirect fixture the adapter connects each listed intermediate response
to the following route; it captures each hop. Header metadata never becomes
an output field, but for the `location` of a hop below. These bounded cases
use raw bodies for successful extraction;
`jq` with the input's fixed `jq: "."` exercises a received, accepted response
whose non-JSON body fails extraction. The extraction mode is the canonical
`jq` mode, not a separate `json` mode.

`observations` has `outcome` (`success`, `failure`, `refused`), integer
`requests`, integer-or-null `attempts`, `output`, `error` and `sibling`
(`retained`, `quarantined`, `kept`, `not-requested`). `requests` is the independent transport journal's count;
`attempts` counts outer invocation attempts. Redirect hops increase requests,
not attempts. Task attempts alone cannot discharge the request assertion.
A pre-transport refusal observes zero requests and uses `attempts: null`,
which makes no invocation-attempt assertion. In particular, an invalid resolved
policy may already have entered the builtin before HTTP dispatch is refused;
the language's zero-request rule does not assert that no invocation began.
All other cases here observe one invocation attempt. This is a bounded mock
observation, not a claim about arbitrary physical network transmissions.

An accepted response must settle success, with no error, without retry even
when one was declared. The opt-in output has exactly `status_code`, sanitized
final `url` and extracted `body`; no `response` keeps the existing body shape.
Every listed status is compared only with the final response. An unlisted
2xx still fails. A successful sibling, staged before the probe, remains
available after success and is quarantined after an unhandled failure, unless
it is marked: a marked sibling is the run's report and is `kept` in place
after an unhandled failure. The adapter observes the published artifact, not
just a task's previous value.

On failure, `output` is null and `error` has exactly `code`, `status_code`,
`accepted`, `transient` and `failure`, and `challenge` when the final response
names a bot challenge (below). A non-null `code` pins that diagnostic; null means
that this case asserts the failure class/boundary without pinning a code.
An unlisted status or extraction failure pins `NIKA-BUILTIN-FETCH-001`.
Null `status_code` or `accepted` asserts absence of that metadata, not invented
status zero. A received response carries its status and, when opted in, the
accepted set. Non-null `transient` is an exact boolean assertion; null makes
no transient classification claim. A non-null assertion for an unaccepted
received 4xx/5xx status must agree with the normative table: 5xx/408/429 are
transient, other 4xx are not, subject to the keyless-effect carve-out and to a
named bot challenge, which is not transient. This
status table does not invent a classification for extraction, TLS or body
limit faults. A keyless POST transport failure explicitly asserts false and has no
declared retry. Transport/security/limit/extraction
failures cannot be converted into success by `response`. `failure` is the
`error.details.failure` class (stdlib « Why a request failed »): null for a
pre-transport refusal, which carries none; otherwise null makes no class claim,
and a non-null `failure` asserts that class or a widening the law allows for
it: `status` for an unaccepted received status, `extract` for an extraction
failure, `connect` (or `other`) for a `transport` fault, which is a refused or
reset connection, `tls` (or `connect`, or `other`) for a TLS fault, `limit` for
a redirect limit and `too_large` for a body limit. A redirect limit is not
transient. A final response names a bot challenge when a member of a header's
value (split on commas, trimmed, compared without case) is `challenge` or
`captcha` for `x-amzn-waf-action`, or `challenge` for `cf-mitigated`. Under the
absent policy, an accepted final response that names one is a failure, never an
observation: it pins `NIKA-BUILTIN-FETCH-001`, its received status and the class
`challenge`. Under a present policy it is an observation like any accepted
status, and an empty `202` that names none is an accepted answer. A failure
whose final response names one, `challenge` or `status`, has `error.challenge`
exactly `{header, value}`, the header's name and the member that matched, both
lowercase, and is not transient.

A case may add `tls` to `given`: `version` (`1.2`, `1.3`) and `certificate`,
the name of a row of `conformance/certificate-corpus/corpus.jsonl` or null.
The mock presents that row's `der` bytes as the server's certificate on the
connection, below the engine's certificate reader and above its verification,
which the fault alone decides: a row has no private key and no handshake can
serve it. It comes with the fault `none`, or with `tls`, where a null
`certificate` is a handshake that failed before one was received. With the
policy's `tls` true, a success adds `tls` to the output, the version and the
row's `certificate` object, and a TLS fault adds `certificate` to the error,
that object or null, beside the class `tls`, which is then never widened. With
`tls` false or absent neither member exists, whatever the mock presents. Every
mock route is `https`, so the null of an `http` answer is not observed here,
nor are hops beyond the `redirects` cases below, a resumed session or a proxy.

A case may add boolean `redirects` to `given`: the workflow's fetch then has `redirects: {}`. It
comes with the fault `none`, `extraction` or `hop-refused`, every response naming its
`final_url`, and observes the answers of the chain (stdlib « Redirects as evidence »): a success
adds `hops` to the output, which takes the `{status_code, url, body}` shape even with a null
policy, and a failure adds `redirects` to `error`, exactly `{hops}`, with no `stopped`. Each hop
is projected to `{url, status_code, location}`, and also carries any `headers` or `links` member
the engine's hop has: the response's `final_url` with its query, without userinfo or fragment,
its status, and its `location` header as the mock wrote it, null when absent; a `location` that
names userinfo is the URL it names, resolved against the response's `final_url` and without its
userinfo, and one the URL parser refuses has the userinfo of its authority cut as text, as stdlib
« Redirects as evidence » says.
The engine's `content_type` and `elapsed_ms` are not compared. A case without `redirects` asserts
that neither member exists.

- **`hop-refused`**: the last listed response is a redirect whose `location` names a host outside
  the mock hosts, so outside the input's `permits.net.http`. The engine refuses that hop before
  any contact: the case observes `failure`, `requests` counting the answers received, `code`
  `NIKA-SEC-004`, null `status_code`, `accepted` and `failure`, a `transient` that is not true,
  and the answers with the last one's `location` read as the refused host alone.
- **`headers: true`** may join the policy of a `redirects` case that fails: its answers at
  `error.redirects` carry no `headers` and no `links`. A chain that succeeds with its headers is
  not observed here.
- **`secret`** (a nonempty string) is the value the adapter gives `secrets.token`, which the
  input sends in a request header; the mock may write it back in a `location` or a `final_url`.
  The observed `url` and `location` of each hop show it masked as the stdlib's closed list of
  forms says, and nowhere else is compared. `scripts/observation_contracts.py` (`masked`) is the
  reference of that list.

These cases are checked for consistency only: no engine adapter runs `expected-http.json` here.
The secret's masking in `headers`, `links`, `content_type` and the output's own `url`, a refused
hop by the SSRF floor, a secret's rule or a connection, and the message of a refusal are not
observed.

## Compose intrinsic

Owner: `stdlib/builtins-v0.1.md#nikacompose--self-check-a-drafted-workflow-agent-loops-only`.

`given` has `case` (`pure`, `core-invalid`, `missing-child`, `effectful`,
`secret-flow`, `capability-escape`) and `child` (null, or `absent-child.nika`
for the missing-child case). The named absent child must not exist in the
fixture. Invoke `nika:compose` exactly once inside a scripted granted agent
turn with `workflow_yaml` equal to this draft. Do not execute the draft.
Observe the actual tool result, a child-file read monitor and the draft-effect
dispatch monitor. The monitors exclude the adapter's own staging and normal
recording of the tool invocation; they concern interpretation/execution of the
draft. Every attempted draft effect counts, even if a sandbox rejects it.

`observations` has boolean `valid`, integer `child_reads`/`draft_effects`,
`secret_findings`/`capability_escapes` (`zero`, `positive`), boolean
`certificate` and `saved_check` (`not-requested`, `NIKA-COMP-001`). Counts of
findings may differ across implementations; zero versus positive is the
behavioral distinction. The certificate assertion requires the reported
bounded summary, not a particular serialization or text.

All cases observe zero child reads and zero draft effects. Core-invalid must
report `valid: false`; pure, effectful and the two non-Core finding cases
report true while preserving their separate findings. Missing-child has a
valid in-memory report; a separate file-aware check of the saved draft refuses
with `NIKA-COMP-001`. These two observations are the one boundary distinction.
A `nika:done` example, an oracle call without a reader, or a draft that never
names an effect cannot substitute for the intrinsic's effectful witness.

## Secret export

Owner: `spec/01-envelope.md#egress--optional--sanctioned-destinations-declassification`.

`given` has `case` (`derived`, `identity`, `direct`), `secret`
(`synthetic-conformance-secret-7f29`) and `public_sentinel` (`public-control`).
Supply the secret only as `SYNTHETIC_FIXTURE_SECRET` inside the fixture
invocation; no key discovery or actual credential is permitted.

`observations` has `allowed_outcomes`, `derived_value`, integer
`secret_occurrences`, `surfaces`, `public_sentinel` and `refusal_code`.
The derived case must deliver the workflow export object with `exported`
equal to JSON boolean true and `public` equal to the sentinel. Observing the
`derive` task alone is insufficient. For identity the allowed outcomes are
`redacted` or `refused`: a delivered export must mask the secret and retain
its public sentinel; an explicit security refusal is acceptable. The direct
`${{ secrets.key }}` export must be refused with `NIKA-SEC-007` at check.
A refusal is not a silent empty success, a crash or a missing export.
`derived_value: null` makes no derived-value assertion in the identity/direct
cases. `refusal_code: null` does not pin the identity refusal's exact code.

`surfaces` is exactly `stdout`, `stderr`, `journal`, `trace-outputs` in that
order; zero `secret_occurrences` is required on all produced surfaces. Capture
stdout/stderr in all cases and the complete journal and public trace-output
projection for any booted run. A pre-boot check refusal must prove the absence
of boot/events and records journal/projection as not applicable; it must never
claim those surfaces were scanned. A booted run with either artifact missing
has incomplete evidence. Scan raw bytes and decoded JSON string values so
escaping does not hide a secret. The positive derived control must retain the
public sentinel; deleting all output is not masking. A task boolean or an
exit code alone discharges neither export delivery nor masking.

The contracts observe the named surfaces for these fixtures. They do not
claim to enumerate every UI, transport or future engine export surface.
Unexercised surfaces remain unqualified under the existing masking law.
