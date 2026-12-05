# 038-image-request-references-unreported

Law: [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive).

Fixture 033 with its request recorded in a `nika/harness-image-request-observation@2`
record by the `antigravity.image_subagent` recognizer, which reads no references. So
`references`, `references_more` and `references_outside` are `null`: the seat did not report
references, which a reader must not read as "none". A recognizer that reads references but
finds none in the call would write `[]`, `0` and `0`.

The brief is taken unchanged from the prompt the engine sent, on one line: `in_sent_prompt`
and `verbatim` are `true`, and `matched_prefix_bytes` equals `prompt_bytes`. The row is 033's.

This is an explicitly synthetic additive variant of 033, with the same limits: no seat,
folder, file or model existed, and these bytes do not show that an engine writes them.
`provenance.json` records the construction and one run of `nika trace verify --json` by the
published 0.126.1 binary, which walks the chain `clean`. The record's keys are judged by
`scripts/test_runtime_differential.py`.
