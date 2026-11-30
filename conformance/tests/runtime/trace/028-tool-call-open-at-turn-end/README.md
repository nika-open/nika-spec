# 028-tool-call-open-at-turn-end

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

A call the turn ended on before the seat reported a final status: its row is written
at the turn's end with the last status it reported, `in_progress`, and no raw output.

The declared clean verdict is the native verifier's on these bytes. No seat, adapter or
model ran: `provenance.json` records the construction from the real chained golden001.
