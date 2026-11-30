# 032-tool-call-fan-out-join-and-cap

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

Two items of one task, each a harness session of its own, both name their first call
`call_0` and both ask about it: item 0's ask is allowed, item 1's denied. Each
decision carries the attempt and the item its row carries, so the reader joins item
0's decision to row 0 and item 1's to row 200, never across. The task's bound holds
across the items: 200 rows of item 0 and 56 of item 1 make the 256, then one more
frame counts 30 rows not recorded, stamped with item 1, the item of the first row it
counts.

The rows are synthetic: no seat, adapter or model ran, and these bytes do not show that
an engine writes them. `provenance.json` records their construction from the real
chained golden001, one run of the reference engine's `nika trace verify` on these
bytes, which exited 0 (`derived_by.verify`: the chain verdict only), and the engine's
own fold of these rows in its conformance test, which agreed with the claim on the
rows but does not read the decisions (`engine_fold`). Both ran on a development
commit in no release yet. The rows and the decisions are judged by the reader of
`expected-verify.json`.
