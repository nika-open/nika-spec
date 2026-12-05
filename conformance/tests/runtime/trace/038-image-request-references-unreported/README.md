# 038-image-request-references-unreported

Law: [17 §Harness image requests](../../../../../spec/17-trace.md#harness-image-requests-additive).

Fixture 033 with its request recorded in a `nika/harness-image-request-observation@2`
record by the `antigravity.image_subagent` recognizer, which reads no references. So
`references`, `references_more` and `references_outside` are `null`: the seat did not report
references, which a reader must not read as "none". A recognizer that reads references but
finds none in the call would write `[]`, `0` and `0`.

The brief is a whole line of the prompt the engine sent, which ends that line with two
spaces: trailing whitespace aside, the lines are equal, so `verbatim` is `true`. The prompt
also holds the brief's bytes from that line's start, so `matched_prefix_bytes` equals
`prompt_bytes` (`62`), and holds them as one contiguous part, so `in_sent_prompt` is `true`.
The three are judged apart, and none implies another: a brief that ended with a line feed
the prompt lacks would stay verbatim with one byte less held. The row is 033's, its raw input
not recorded.

This is an explicitly synthetic additive variant of 033, with the same limits: no seat,
folder, file or model existed, and these bytes do not show that an engine writes them.
`provenance.json` records the construction, the inputs (`session_directory`,
`sent_prompts`) and one run of `nika trace verify --json` by the published 0.126.1 binary,
which walks the chain `clean`. `scripts/test_runtime_differential.py` judges the record's keys
and recomputes its judgements from those inputs.
