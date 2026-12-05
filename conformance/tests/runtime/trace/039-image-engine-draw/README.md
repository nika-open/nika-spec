# 039-image-engine-draw

Law: [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative)
(`draw:`), [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive)
and [17 §Harness image observations](../../../../../spec/17-trace.md#harness-image-observations-additive).

An `agent:` task on the `claude-code` seat declares
`images: { draw: { model: "mock/mock-image-1" }, save: "./out/banner.png" }`. The seat's agent
called the engine's tool `draw_image` once, with a prompt and no references. In the task's
frames, in order: `agent_session_opened`; the call's request record, a
`nika/harness-image-request-observation@3` with recognizer `nika.draw`, source
`engine_served`, id `nika-draw-1` and status `completed`; the image's observation, source
`engine_draw`, whose `tool_call_id` is the record's and whose `model` is the declared one; and
the task terminal with `harness_media_count: 1`. The seat reported no row for the call, and
none is needed: the record is the engine's own.

The prompt is a whole line of the prompt the engine sent, so `in_sent_prompt` and `verbatim`
are `true` and `matched_prefix_bytes` is its `prompt_bytes`. The call named no `references`
argument, so `references` and its counts are `null`. The image is a complete 1 by 1 PNG whose
bytes `provenance.json` holds; `.output.images` lists it at index 0, at the `save:` path.

This is an explicitly synthetic additive variant of 033: no seat, MCP server, image provider
or file existed, and these bytes do not show that an engine writes them. The session id, the
call ids, the prompts and the paths are synthetic. `provenance.json` records the construction,
the inputs (`session_directory`, `sent_prompts`, the declared `draw`) and one run of
`nika trace verify --json` on these bytes by the published 0.126.1 binary, which predates the
`@3` record and the `engine_draw` source and walks the chain `clean`.
`scripts/test_runtime_differential.py` checks the frames' order and joins and recomputes each
record's judgements from those inputs.
