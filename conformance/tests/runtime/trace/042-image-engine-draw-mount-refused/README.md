# 042-image-engine-draw-mount-refused

Law: [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative)
(`draw:`), [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive)
and [17 §Harness image observations](../../../../../spec/17-trace.md#harness-image-observations-additive).

An `agent:` task that declares `images.draw:` on a seat that refuses the engine's image tool
server when the session opens. The task fails `NIKA-INFER-001`, not transient, before the
first prompt: no session frame, no request record and no observation is written, and the
terminal carries `harness_media_count: 0`. The run ends `workflow_failed`, naming the error and
the task. A trace holds no prompt, so these bytes cannot show that none was sent: that half of
the rule needs a runtime fixture of the access harness, whose scripted seats serve no tool
today.

This is an explicitly synthetic additive variant of 033: no seat, MCP server, image provider
or file existed, and these bytes do not show that an engine writes them. The session id, the
call ids, the prompts and the paths are synthetic. `provenance.json` records the construction,
the inputs (`session_directory`, `sent_prompts`, the declared `draw`) and one run of
`nika trace verify --json` on these bytes by the published 0.126.1 binary, which predates the
`@3` record and the `engine_draw` source and walks the chain `clean`.
`scripts/test_runtime_differential.py` checks the frames' order and joins and recomputes each
record's judgements from those inputs.
