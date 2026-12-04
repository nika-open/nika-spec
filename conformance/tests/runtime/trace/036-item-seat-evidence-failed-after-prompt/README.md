# 036-item-seat-evidence-failed-after-prompt

Law: [17 §Per-item evidence](../../../../../spec/17-trace.md#per-item-evidence-additive)
and [17 §Harness session model](../../../../../spec/17-trace.md#harness-session-model-additive).

Task `think` fans out over `a` and `b` one at a time. `a` ends `ok`. `b`'s seat turn stops
at the output cap after its prompt was sent (`NIKA-AGENT-006`). A failed iteration keeps
what it recorded: `b`'s row carries its own `duration_ms` and the model its session
reported, beside its `code` and `message`, as a failed harness task terminal may carry
`model_reported`. A reader or producer that keeps the evidence of `ok` rows only fails the
`items` assertion. `stamp` is cancelled behind `think`, and the run fails.

This is an explicitly synthetic additive variant of the real chained golden001: no seat
or model ran, and these bytes do not show that an engine writes the fields. The
prologue, with its workflow and semantic hashes, is golden001's, whose `think` is an
`infer:` task. The failed terminal takes the shape of fixture `011`'s real failed fan-out
terminal. `provenance.json` records the construction and one run of the published 0.126.1
binary, which predates the fields: its `nika trace verify --json` walks the chain `clean`,
and its `nika trace outputs --json` keeps every row field as uninterpreted data, so the
runner's trace door agrees. The rows are judged by the `items` assertion of
`expected-verify.json`; the per-item law and the terminal by
`scripts/test_runtime_differential.py`.
