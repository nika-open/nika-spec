# 029-tool-call-cap-row

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

A seat that reported 300 calls in one task: 256 rows, the task's bound, then one last
row whose `harness_tool_calls_not_recorded` is 44, the exact number left out. The
count covers reported calls only; nothing here shows a call the seat never reported.

The declared clean verdict is the native verifier's on these bytes. No seat, adapter or
model ran: `provenance.json` records the construction from the real chained golden001.
