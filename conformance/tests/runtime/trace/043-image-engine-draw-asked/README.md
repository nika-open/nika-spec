# 043-image-engine-draw-asked

Law: [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative)
(`draw:`, *The permission.*), [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive)
(the join with a decision), [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive)
and [17 §Harness image observations](../../../../../spec/17-trace.md#harness-image-observations-additive).

The task of 039, on the `claude-code` seat, with
`images: { draw: { model: "mock/mock-image-1" }, save: "./out/banner.png" }`. The seat asked
permission for its call of the engine's tool `draw_image`, the engine answered `allow_once`, and
the seat reported a row for the call. In the task's frames, in order: `agent_session_opened`;
the ask's decision, a `permit_checked` frame with `plane: tool`, `gate: nika:image_generate`,
`decision: allow`, a `why` naming `images.draw`, the seat's id `toolu_draw_1` as
`tool_call_id` and `attempt: 1`, with no `iteration` outside an item; the call's request record,
a `nika/harness-image-request-observation@3` with recognizer `nika.draw`, source
`engine_served`, id `nika-draw-1` and status `completed`; the image's observation, source
`engine_draw`, whose `tool_call_id` is the record's and whose `model` is the declared one; the
seat's row, a `nika/harness-tool-call-observation@1` with id `toolu_draw_1`, kind `other`,
title `mcp__nika_draw_5f0c2a9e7b1d4386__draw_image` (the attempt's server name, `nika_draw_` and 16 hexadecimal digits), status `completed` and `asked: true`, written when the task
settles; and the task terminal with `harness_media_count: 1`.

The row joins the decision by `task`, `attempt`, `iteration` (absent on both) and
`tool_call_id`, so the asked row has its decision. The row and the request record carry
different ids: the seat names its call, and the engine gives the call it serves `nika-draw-<n>`,
so the record does not join the row, and the image joins the record. The decision's `why` names
the rule and holds no path and no prompt.

The prompt is a whole line of the prompt the engine sent, so `in_sent_prompt` and `verbatim`
are `true` and `matched_prefix_bytes` is its `prompt_bytes`. The call named no `references`
argument, so `references` and its counts are `null`. The image is the complete 1 by 1 PNG of
039; `.output.images` lists it at index 0, at the `save:` path.

This is an explicitly synthetic additive variant of 033: no seat, MCP server, image provider
or file existed, and these bytes do not show that an engine writes them. The session id, the
call ids, the prompts and the paths are synthetic. `provenance.json` records the construction,
the inputs (`session_directory`, `sent_prompts`, the declared `draw`, the seat's raw input) and
one run of `nika trace verify --json` on these bytes by the published 0.126.1 binary, which
predates the `@3` record, the `engine_draw` source and this decision and walks the chain
`clean`. `expected-verify.json` states the rows, the decision and the row it joins, and the
image; the runner's reader compares them to these bytes.
`scripts/test_runtime_differential.py` checks the frames' order and joins and recomputes the
record's judgements from those inputs.
