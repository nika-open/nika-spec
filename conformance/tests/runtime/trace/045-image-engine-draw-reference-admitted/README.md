# 045-image-engine-draw-reference-admitted

Law: [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative)
(`draw:`, *References* and *A call*) and
[17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive).

Fixture 039 under `permits.fs.read: ["./refs/**"]`, whose one call names `refs/palette.png`.
The read is judged and admitted: one `permit_checked` frame with `plane: fs` and
`decision: allow`, written before the call's record. The call runs the builtin's `edit` mode
with that reference; its record lists it (`references: ["refs/palette.png"]`, none outside),
says the request was sent, and the drawn image is observed and saved as in 039.

This is an explicitly synthetic additive variant of 033: no seat, MCP server, image provider or
file existed. `provenance.json` records the construction, the inputs and one run of
`nika trace verify --json` on these bytes by the published release binary, which walks the chain.
`scripts/test_runtime_differential.py` checks the frames' order, the allow frame and the record.
