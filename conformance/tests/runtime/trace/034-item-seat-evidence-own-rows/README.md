# 034-item-seat-evidence-own-rows

Law: [17 §Per-item evidence](../../../../../spec/17-trace.md#per-item-evidence-additive)
and [17 §Harness session model](../../../../../spec/17-trace.md#harness-session-model-additive).

Task `think` fans out over `a` and `b` on a harness seat, and both items end `ok`. Each
row carries its own `duration_ms` and the model its own session reported:
`model_reported` with `model_reported_source`, the pair a harness task terminal carries.
The two rows name different models on purpose, so a reader that copies one row's model
to the other, or that keeps only the fields of the older rows, fails the `items`
assertion. The terminal is unchanged: its `duration_ms` is the task's own, not the sum of
the rows, and it carries no `model_reported`.

This is an explicitly synthetic additive variant of the real chained golden001: no seat
or model ran, and these bytes do not show that an engine writes the fields. The
prologue, with its workflow and semantic hashes, is golden001's, whose `think` is an
`infer:` task, and so are the terminal's def and input hashes, which no seat run
measured. The terminal carries no token count and no unpriced mark: 02 bars numeric
meters on subscription inference, as in 035 and 036. `provenance.json` records the construction and one run of the
published 0.126.1 binary, which predates the fields: its `nika trace verify --json` walks
the chain `clean`, and its `nika trace outputs --json` keeps every row field as
uninterpreted data, so the runner's trace door agrees. The rows are judged by the `items`
assertion of `expected-verify.json`; the absence law and the terminal by
`scripts/test_runtime_differential.py`.
