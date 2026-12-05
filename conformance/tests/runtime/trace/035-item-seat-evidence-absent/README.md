# 035-item-seat-evidence-absent

Law: [17 §Per-item evidence](../../../../../spec/17-trace.md#per-item-evidence-additive)
(absent is never zero) and [03 §`for_each.fail_fast:`](../../../../../spec/03-dag.md).

Task `think` fans out over `a`, `b` and `c` one at a time. `a` ends `ok` and its row carries
its own `duration_ms` and the model its session reported. `b` fails before any prompt:
the seat's application exited before its session opened (`NIKA-INFER-001`). Its row
carries its own time, since the iteration ran, and no model, since no session reported
one. The failure stops the batch, so `c` is `never_started` and its row carries none of
the fields. No row holds a `0`, an empty string or a `null` in place of a fact its
iteration does not have: a reader or producer that fills one in fails the `items`
assertion, which compares every row field. `stamp` is cancelled behind `think`, and the
run fails.

This is an explicitly synthetic additive variant of the real chained golden001: no seat
or model ran, and these bytes do not show that an engine writes the fields. The
prologue, with its workflow and semantic hashes, is golden001's, whose `think` is an
`infer:` task. The failed terminal takes the shape of fixture `011`'s real failed fan-out
terminal. `provenance.json` records the construction and one run of the published 0.126.1
binary, which predates the fields: its `nika trace verify --json` walks the chain `clean`,
and its `nika trace outputs --json` keeps every row field as uninterpreted data, so the
runner's trace door agrees. The rows are judged by the `items` assertion of
`expected-verify.json`; the absence law and the terminal by
`scripts/test_runtime_differential.py`.
