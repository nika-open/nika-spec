# 041-image-engine-draw-reference-outside

Law: [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative)
(`draw:`), [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive)
and [17 §Harness image observations](../../../../../spec/17-trace.md#harness-image-observations-additive).

Fixture 039 whose one call names one reference, `/srv/shared/palette.png`, outside the
session directory `/work/project`. Judged as a session path it counts outside: `references` is
`[]`, `references_more` is `0` and `references_outside` is `1`. The call is refused before any
read: no `permit_checked` frame is written for the task, nothing is drawn, and the record's
status is `failed`. The agent answers without an image; the task declares no `save:`, so it
completes with `.output.images` empty and `harness_media_count: 0`.

This is an explicitly synthetic additive variant of 033: no seat, MCP server, image provider
or file existed, and these bytes do not show that an engine writes them. The session id, the
call ids, the prompts and the paths are synthetic. `provenance.json` records the construction,
the inputs (`session_directory`, `sent_prompts`, the declared `draw`) and one run of
`nika trace verify --json` on these bytes by the published 0.126.1 binary, which predates the
`@3` record and the `engine_draw` source and walks the chain `clean`.
`scripts/test_runtime_differential.py` checks the frames' order and joins and recomputes each
record's judgements from those inputs.
