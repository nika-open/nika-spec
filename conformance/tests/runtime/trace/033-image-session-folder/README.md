# 033-image-session-folder

Law: [17 §Harness image observations](../../../../../spec/17-trace.md#harness-image-observations-additive),
[17 §Harness image folder reads](../../../../../spec/17-trace.md#harness-image-folder-reads-additive),
[17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive),
[17 §Harness sessions](../../../../../spec/17-trace.md#harness-sessions-additive)
and [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative).

An `agent:` task on the `antigravity` seat whose one image the engine took from the
session folder and saved. In the task's frames, in order: `agent_session_opened` with the
session's id; the row of the call that made the image (`agent_tool_call_observed`); right
after it, that call's request record (`agent_image_request_observed`, the brief the seat's
agent gave its image subagent); `agent_image_folder_read` (state `read`, one new entry, one
image); then the image's observation, and the task terminal with `harness_media_count: 1`.

The observation names the source `seat_session_folder`, the seat, the file's name in the
folder, its modification time, the request it answers (`request_tool_call_id` is the
record's `tool_call_id`) and the path the engine wrote, as the save declares it. No call
carried its bytes, so `tool_call_id` is `null`; the engine read the file, so
`file_verified` is `true`. Its size and digest are those of a complete 141-byte JPEG, 1 by
1, whose bytes `provenance.json` holds. No folder path or home appears; the session id is
only in the session frame. The declared boundary grants `fs.write` on `./out/**`, the four
paths a save of `./out/boat.jpg` names.

This is an explicitly synthetic additive variant of the real chained golden001: no seat,
folder, file or model existed, and these bytes do not show that an engine writes them.
The session id, call id, brief, file name and times are synthetic, and the blob locator
names no stored blob. The workflow and semantic hashes, the def and input hashes and the
terminal's token count and unpriced mark are golden001's, which no seat run measured.
`provenance.json` records the construction and one run of `nika trace verify --json` on
these bytes by the published 0.126.1 binary, which predates the folder source and the
three kinds, and walks the chain `clean` (`derived_by.verify`: the chain verdict only). The
receipt is judged by the reader of `expected-verify.json`; the order of the frames, the
join and the image bytes by `scripts/test_runtime_differential.py`. What re-proves these
bytes durably is the engine's conformance test, once the engine's spec pin includes them.
