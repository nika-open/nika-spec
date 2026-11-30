# 028-tool-call-open-at-turn-end

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

A call with no final status: its row holds the last status reported, `in_progress`,
and no raw output. A producer writes such a row at the end of the turn that left the
call open, or early, when a new call passed its bound of open calls (256 in the
reference engine). The row is the same either way, so these bytes do not say which
happened, nor that the call ever ended.

The rows are synthetic: no seat, adapter or model ran, and these bytes do not show that
an engine writes them. `provenance.json` records their construction from the real
chained golden001, one run of the reference engine's `nika trace verify` on these
bytes, which exited 0 (`derived_by.verify`: the chain verdict only), and the engine's
own fold of these rows in its conformance test, which agreed with the claim on the
rows but does not read the decisions (`engine_fold`). Both ran on a development
commit in no release yet. The rows and the decisions are judged by the reader of
`expected-verify.json`.
