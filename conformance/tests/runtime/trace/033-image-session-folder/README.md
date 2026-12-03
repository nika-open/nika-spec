# 033-image-session-folder

Law: [17 §Harness image observations](../../../../../spec/17-trace.md#harness-image-observations-additive)
and [02 §Harness images](../../../../../spec/02-verbs.md#harness-images--images-normative).

One image the engine took from the session folder of the task's seat and saved: its
receipt names the source `seat_session_folder`, the seat, the file's name in the folder,
its modification time, the image request it answers and the project-relative path the
engine wrote. No call carried its bytes, so `tool_call_id` is `null`; the engine read the
file, so `file_verified` is `true`. No folder path, session id or host path appears.

This is an explicitly synthetic additive variant of the real chained golden001: no seat,
folder, file or model existed, and these bytes do not show that an engine writes them.
`provenance.json` records the construction and one run of `nika trace verify --json` on
these bytes by the published 0.126.1 binary, which predates the folder source and walks
the chain `clean` (`derived_by.verify`: the chain verdict only). The receipt is judged by
the reader of `expected-verify.json`. What re-proves these bytes durably is the engine's
conformance test, once the engine's spec pin includes them.
