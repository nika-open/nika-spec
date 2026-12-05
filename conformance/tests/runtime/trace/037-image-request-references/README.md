# 037-image-request-references

Law: [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive)
and [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative).

Fixture 033 with its request recorded by the `antigravity.generate_image` recognizer, in a
`nika/harness-image-request-observation@2` record. The seat's agent called its image tool
itself, as Antigravity 1.5.24 does in a session opened with an agent profile: the row is a
call titled `Run generate_image`, and its record keeps the prompt the agent gave the tool,
role `tool_prompt`.

The agent kept the head of a line it was sent and rewrote its end. The sent line reads
"A small red paper boat on calm blue water, soft morning light." and the tool's prompt
continues ", in the style of the reference images." after its first 61 bytes. So
`in_sent_prompt` and `verbatim` are `false`, and `matched_prefix_bytes` is `61` of
`prompt_bytes` `100`: the key says how far the text passed unchanged from a line's start.

The call named five reference images, judged against the session directory `/work/project`:

| `ImagePaths` entry | judged |
|---|---|
| `/work/project/style/boat.png` | `style/boat.png` |
| `/work/project/style/../refs/sea.png` | `refs/sea.png`, its `..` taken lexically; `style` read too |
| `/srv/shared/palette.png` | outside |
| `refs//waves/./crest.png` | `refs/waves/crest.png`, relative, its empty and `.` components dropped |
| `/work/project/../project/rope.png` | outside: its `..` left the session directory |

So `references` lists three session paths, `references_more` is `0` and
`references_outside` is `2`. No path below the session directory existed, so no read found
a link. The folder image names the request in `request_tool_call_id`.

This is an explicitly synthetic additive variant of 033: no seat, session directory, folder,
file or model existed, and these bytes do not show that an engine writes them. The raw input,
the call id and the paths are synthetic; only the raw input's shape was measured on a real
1.5.24 seat. `provenance.json` records the construction, the inputs (`session_directory`,
`sent_prompts`, `raw_input`) and one run of `nika trace verify --json` on these bytes by the
published 0.126.1 binary, which predates the `@2` record and walks the chain `clean`.
`scripts/test_runtime_differential.py` recomputes the row's `raw_input_bytes` and the record's
judgements from those inputs, and checks the link case beside them: with `style` a symbolic
link, `refs/sea.png` counts outside as well. The image receipt is judged by the reader of
`expected-verify.json`.
