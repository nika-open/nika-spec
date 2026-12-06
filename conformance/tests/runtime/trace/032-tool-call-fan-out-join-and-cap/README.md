# 032-tool-call-fan-out-join-and-cap

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

Two items of one task, each a harness session of its own, both name their first call
`call_0` and both ask about it: item 0's ask is allowed, item 1's denied. Each
decision carries the attempt and the item its row carries, so the reader joins item
0's decision to row 0 and item 1's to row 200, never across. The task's bound holds
across the items: 200 rows of item 0 and 56 of item 1 make the 256, then one more
frame counts 30 rows not recorded, stamped with item 1, the item of the first row it
counts. Item 1's denied call is reported `completed` on purpose: a row is the seat's
own report, never a judgment, and a seat may report a call it was denied.

The rows are synthetic: no seat, adapter or model ran, and these bytes do not show that
an engine writes them. `provenance.json` records their construction from the real
chained golden001; one run of `nika trace verify --json` on these bytes by an
unreleased development build of the reference engine, whose report the runner's trace
door reads as `clean` (`derived_by.verify`: the chain verdict only); and that build's
fold of these rows in its conformance test, which agreed with the claim on the rows
but does not read the decisions (`engine_fold`). The build's commit is on an unmerged
branch. What re-proves these bytes durably is the engine's conformance test, which
re-verifies them on every engine change once the engine's spec pin includes them. The
rows and the decisions are judged by the reader of `expected-verify.json`.
