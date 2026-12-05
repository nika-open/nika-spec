# 037-image-request-references

Law: [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive)
and [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative).

Fixture 033 with its request recorded by the `antigravity.generate_image` recognizer, in a
`nika/harness-image-request-observation@2` record. The seat's agent called its image tool
itself, as Antigravity 1.5.24 does in a session opened with an agent profile: the row is a
call titled `Run generate_image`, and its record keeps the prompt the agent gave the tool,
role `tool_prompt`.

The agent rewrote the prompt, so `in_sent_prompt` and `verbatim` are `false`, and
`matched_prefix_bytes` is `0`. The call named three reference images. Two lie in the project
and are written as project paths: `style/boat.png`, and `refs/sea.png`, whose `..` was
taken lexically and stayed inside the project. The third lies outside it, so it is counted in
`references_outside` and never written. `references_more` is `0`. The folder image names the
request in `request_tool_call_id`.

This is an explicitly synthetic additive variant of 033: no seat, project, folder, file or
model existed, and these bytes do not show that an engine writes them. The raw input whose
size the row gives, the call id and the paths are synthetic; only the raw input's shape was
measured on a real 1.5.24 seat. `provenance.json` records the construction and one run of
`nika trace verify --json` on these bytes by the published 0.126.1 binary, which predates the
`@2` record and walks the chain `clean`. The record's keys and the join are judged by
`scripts/test_runtime_differential.py`, the image receipt by the reader of
`expected-verify.json`.
