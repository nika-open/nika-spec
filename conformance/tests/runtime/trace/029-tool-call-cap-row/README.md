# 029-tool-call-cap-row

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

A seat that reported 300 calls in one task: 256 rows, the task's bound, then one more
frame, the task's last of the kind, whose `harness_tool_calls_not_recorded` is 44:
the rows the producer would have written past the bound. The count covers reported
calls only, and a call reported again after the producer forgot it would count again;
nothing here shows a call the seat never reported.

The rows are synthetic: no seat, adapter or model ran, and these bytes do not show that
an engine writes them. `provenance.json` records their construction from the real
chained golden001, one run of the reference engine's `nika trace verify` on these
bytes, which exited 0 (`derived_by.verify`: the chain verdict only), and the engine's
own fold of these rows in its conformance test, which agreed with the claim on the
rows but does not read the decisions (`engine_fold`). Both ran on a development
commit in no release yet. The rows and the decisions are judged by the reader of
`expected-verify.json`.
