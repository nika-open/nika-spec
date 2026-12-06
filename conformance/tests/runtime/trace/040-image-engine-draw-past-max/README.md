# 040-image-engine-draw-past-max

Law: [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative)
(`draw:`), [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive)
and [17 §Harness image observations](../../../../../spec/17-trace.md#harness-image-observations-additive).

Fixture 039 with a second call. The task declares `max: 1`, so the call `nika-draw-2` is
past the bound: the engine refuses it to the agent as a tool error and draws nothing. Its
record is written all the same, with status `failed`, and no observation follows it. The
task's one image is the first call's, and `harness_media_count` is `1`.

The second prompt is no line of the prompt the engine sent: `in_sent_prompt` and `verbatim`
are `false`, and `matched_prefix_bytes` is `0`.

This is an explicitly synthetic additive variant of 033: no seat, MCP server, image provider
or file existed, and these bytes do not show that an engine writes them. The session id, the
call ids, the prompts and the paths are synthetic. `provenance.json` records the construction,
the inputs (`session_directory`, `sent_prompts`, the declared `draw`) and one run of
`nika trace verify --json` on these bytes by the published 0.126.1 binary, which predates the
`@3` record and the `engine_draw` source and walks the chain `clean`.
`scripts/test_runtime_differential.py` checks the frames' order and joins and recomputes each
record's judgements from those inputs.
