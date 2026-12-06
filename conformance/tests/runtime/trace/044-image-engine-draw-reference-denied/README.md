# 044-image-engine-draw-reference-denied

Law: [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative)
(`draw:`, *References*), [02 §Loop semantics](../../../../../spec/02-verbs.md#loop-semantics)
and [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive).

Fixture 039 under `permits.fs.read: ["./refs/**"]`, whose one call names `other/palette.png`, a
session path outside that grant. The read is judged and refused: one `permit_checked` frame with
`plane: fs` and `decision: deny`. A reference outside `permits.fs.read` is a security boundary,
so the task fails at once with `NIKA-SEC-004`; the call's record is written with status `failed`
and `request_sent: false`, and nothing is drawn (`harness_media_count: 0`).

This is an explicitly synthetic additive variant of 033: no seat, MCP server, image provider or
file existed. `provenance.json` records the construction, the inputs and one run of
`nika trace verify --json` on these bytes by the published release binary, which walks the chain.
`scripts/test_runtime_differential.py` checks the frames' order, the deny frame and the record.
