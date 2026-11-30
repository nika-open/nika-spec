# 030-tool-call-row-withheld

Law: [17 §Harness tool-call observations](../../../../../spec/17-trace.md#harness-tool-call-observations-additive).

A row the producer's sink did not understand is withheld whole, as `***`. A reader
names it malformed (`null`), never a call, and the chain still walks.

The declared clean verdict is the native verifier's on these bytes. No seat, adapter or
model ran: `provenance.json` records the construction from the real chained golden001.
