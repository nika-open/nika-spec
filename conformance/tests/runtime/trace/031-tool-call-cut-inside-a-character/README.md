# 031-tool-call-cut-inside-a-character

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

An asked command whose texts are not ASCII, each cut falling inside a 3-byte
character, so each cut rounds to a character boundary. Its id, 305 bytes as sent,
keeps its longest head of at most 253 bytes that ends on a boundary (251 bytes),
then `…`: 254 bytes. The ask's `permit_checked` frame names the same bounded id and
the reader joins the two (`rows: [0]`). Its first path, past 4,096 bytes, keeps
4091 bytes and `…`. Its 1093-byte title shows a head of 511 bytes and a tail of
510 around the number of bytes left out.

The rows are synthetic: no seat, adapter or model ran, and these bytes do not show that
an engine writes them. `provenance.json` records their construction from the real
chained golden001; one run of `nika trace verify --json` on these bytes by an
unreleased development build of the reference engine, whose report the runner's trace
door reads as `clean` (`derived_by.verify`: the chain verdict only); and that build's
fold of these rows in its conformance test, which agreed with the claim on the rows
but does not read the decisions (`engine_fold`). The build's commit is on an unmerged
branch. What re-proves these bytes durably is the engine's conformance test, which
re-verifies them on every engine change once the engine's spec pin includes them. The
rows and the decisions are judged by the reader of `expected-verify.json`.
