#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The certificate reader reads every corpus row as written, and the corpus kills a broken reader."""

import base64
import json
import re
import types
import unittest
from pathlib import Path

import certificate_core

HERE = Path(__file__).resolve().parent
ROWS = [json.loads(line) for line in
        (HERE / "certificate-corpus" / "corpus.jsonl").read_text(encoding="utf-8").splitlines()]
MEMBERS = {"issuer", "subject", "serial", "not_before", "not_after", "san", "fingerprint_sha256"}

# One broken rule each: the name, the text of the reader it changes, and what it becomes.
MUTANTS = [
    ("an OID named past the table", '"2.5.4.6": "C",', '"2.5.4.6": "C", "2.5.4.5": "serialNumber",'),
    ("a PrintableString held to its alphabet", 'return content.decode("ascii")',
     'return content.decode("ascii") if b"_" not in content else None'),
    ("a TeletexString left unread", "TELETEX, IA5, VISIBLE):", "IA5, VISIBLE):"),
    ("Latin-1 read in an ASCII type", 'content.decode("ascii")', 'content.decode("latin-1")'),
    ("a text cut at NUL", 'content.decode("utf-8")', 'content.split(b"\\0")[0].decode("utf-8")'),
    ("invalid UTF-8 replaced", 'content.decode("utf-8")', 'content.decode("utf-8", "replace")'),
    ("a BMPString decoded", "    return None\n\n\ndef name",
     '    return content.decode("utf-16-be") if tag == 0x1E else None\n\n\ndef name'),
    ("the attributes last to first", "return entries, 0", "return entries[::-1], 0"),
    ("the last zero run compressed", "if run > longest:", "if run >= longest and run > 1:"),
    ("an address with no zero run compressed", "if longest == 1:", "if not longest:"),
    ("a DNS name lowercased", "decoded(IA5, content)}", "(decoded(IA5, content) or '').lower() or None}"),
    ("a name of another kind not counted", "others += 1", "others += 0"),
    ("the first of two extensions taken", "need(len(values) <= 1)", "values = values[:1]"),
    ("a two-digit year from 70 in 19YY", '>= "50"', '>= "70"'),
    ("a date never checked", "need(1 <= int(day) <= days)", ""),
    ("the sign byte of a serial kept", 'content.lstrip(b"\\0") or b"\\0"', "content"),
    ("a serial zero left empty", 'content.lstrip(b"\\0") or b"\\0"', 'content.lstrip(b"\\0")'),
    ("a negative serial read", "content[0] < 0x80", "True"),
    ("a serial of any length", "need(len(magnitude) <= MAX_SERIAL)", ""),
    ("no bound on entries", "len(result[key]) == MAX_ENTRIES or", ""),
    ("no bound on bytes", "or size > MAX_BYTES", ""),
    ("the last byte of the bound refused", "or size > MAX_BYTES", "or size >= MAX_BYTES"),
    ("a null counted as a text", '(entry["value"] or "")', '(entry["value"] or "null")'),
    ("an arc of any size", "need(max(arcs) < MAX_ARC)", "need(True)"),
    ("a second arc bounded as encoded", "need(max(arcs) < MAX_ARC)", "need(max(numbers) < MAX_ARC)"),
    ("a serial with a needless byte read", "need(len(content) == 1 or content[0] or content[1] >= 0x80)", ""),
    ("an empty [3] read as none", "if extensions is None:", "if not extensions:"),
    ("an empty list of extensions read", "    need(listed)\n", ""),
    ("an empty list of names read", "    need(names)\n", ""),
    ("a critical flag of any type", "[OID, BOOLEAN, OCTET_STRING]", "[OID, 5, OCTET_STRING]"),
    ("a san entry written once", "return entries, others",
     "return [e for i, e in enumerate(entries) if e not in entries[:i]], others"),
    ("an unknown name tag refused", "others += 1", "need(tag & 0xC0 == 0x80 and tag & 0x1F < 9); others += 1"),
    ("an RDN sorted as DER asks", "in attributes:", "in sorted(attributes):"),
    ("a GeneralizedTime only from 2050", "need(1 <= int(day) <= days)",
     'need(1 <= int(day) <= days and (tag == UTC_TIME or year >= "2050"))'),
    ("the version judged", "fields = fields[1:]",
     'need(fields[0][1] in (b"\\2\\1\\1", b"\\2\\1\\2")); fields = fields[1:]'),
    ("an empty issuer refused", '("issuer", name, "issuer")',
     '("issuer", lambda content: need(content) or name(content), "issuer")'),
    ("a name of another kind read", "            others += 1",
     "            others += 1\n            if tag & 0x20: elements(content)"),
    ("any extension at most once", "need(len(values) <= 1)",
     "need(len(values) <= 1 and len({elements(part)[0] for _, part in listed}) == len(listed))"),
    ("the signature judged", "== [SEQUENCE, SEQUENCE, BIT_STRING])",
     "== [SEQUENCE, SEQUENCE, BIT_STRING] and outer[2][1])"),
    ("two of three times read", "need(len(bounds) == 2)", "need(len(bounds) >= 2)"),
    ("a leap second read", 'second <= "59"', 'second <= "60"'),
    ("a short entry kept past the cut", "                break\n",
     "                size -= len(entry['type']) + len(entry['value'] or '')\n                continue\n"),
    ("bytes after the end allowed", "need(len(found) == 1 and found[0][0] == tag)",
     "need(found and found[0][0] == tag)"),
]


def reads(reader):
    return [reader(base64.b64decode(row["der"])) == row["certificate"] for row in ROWS]


class CertificateTests(unittest.TestCase):
    def test_every_row_reads_as_written(self):
        for row in ROWS:
            with self.subTest(row=row["name"]):
                self.assertEqual(certificate_core.read(base64.b64decode(row["der"])),
                                 row["certificate"])

    def test_the_text_shows_the_first_row(self):
        text = (HERE.parent / "stdlib" / "builtins-v0.1.md").read_text(encoding="utf-8")
        section = text.partition("**The certificate presented (normative)**")[2]
        shown = json.loads(re.search(r"```json\n(.*?)```", section, re.S)[1])
        self.assertEqual(shown, {"version": "1.3", "certificate": ROWS[0]["certificate"]})

    def test_the_corpus_kills_every_mutant(self):
        source = Path(certificate_core.__file__).read_text(encoding="utf-8")
        for name, old, new in MUTANTS:
            with self.subTest(mutant=name):
                self.assertEqual(source.count(old), 1, "the mutant must change one place")
                mutant = types.ModuleType("mutant")
                exec(compile(source.replace(old, new), name, "exec"), mutant.__dict__)
                self.assertIn(False, reads(mutant.read))

    def test_any_bytes_give_the_closed_object(self):
        whole = base64.b64decode(ROWS[0]["der"])
        cut = [whole[:size] for size in range(len(whole))]
        flipped = [whole[:i] + bytes([whole[i] ^ bit]) + whole[i + 1:]
                   for i in range(len(whole)) for bit in (0x01, 0x20, 0x80, 0xFF)]
        for der in cut + flipped:
            found = certificate_core.read(der)
            self.assertEqual(set(found) - {f"{key}_left_out" for key in ("issuer", "subject", "san")},
                             MEMBERS)
            self.assertIsNotNone(found["fingerprint_sha256"])


if __name__ == "__main__":
    unittest.main()
