# 027-tool-call-long-command-title

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

A command the seat asked about, whose 2003-byte title shows its first
and last 512 bytes around the count of bytes left out. The ask's `permit_checked`
frame names the same `tool_call_id` and carries the same attempt: the reader joins
the two (`rows: [0]`), and the decision stays that frame's.

The rows are synthetic: no seat, adapter or model ran, and these bytes do not show that
an engine writes them. `provenance.json` records their construction from the real
chained golden001, one run of the reference engine's `nika trace verify` on these
bytes, which exited 0 (`derived_by.verify`: the chain verdict only), and the engine's
own fold of these rows in its conformance test, which agreed with the claim on the
rows but does not read the decisions (`engine_fold`). Both ran on a development
commit in no release yet. The rows and the decisions are judged by the reader of
`expected-verify.json`.
