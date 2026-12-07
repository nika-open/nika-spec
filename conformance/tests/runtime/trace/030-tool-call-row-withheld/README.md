# 030-tool-call-row-withheld

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

A row the producer's sink did not understand is withheld whole: `harness_tool_call`
is exactly `***`. A reader names it withheld (`"withheld"`), never a call, never
malformed and never joined to a decision; it is one of the task's 256 rows. The chain
still walks.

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
