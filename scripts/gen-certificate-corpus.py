#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The certificate corpus: the bytes a server presents, and the one object they read as.

Writes `conformance/certificate-corpus/corpus.jsonl`, one JSON object per line: `name`, `der`
(the certificate, base64), `certificate` (the object of stdlib §nika:fetch, « The certificate
presented ») and `note`. An engine reads each `der` with its own reader and compares the object;
`conformance/certificate_core_selftest.py` does it with the reference reader.

Each `certificate` below is written by hand from the text, never taken from the reader, its
SHA-256 aside. No row has a private key: the public key is a point of zeros, on no curve, and the
signature is zeros. A row is for a reader of bytes, and no TLS stack can serve or verify one.

usage:
  python3 scripts/gen-certificate-corpus.py --write
  python3 scripts/gen-certificate-corpus.py --check        # drift gate
"""
import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "conformance" / "certificate-corpus" / "corpus.jsonl"


# ---- DER, the writing half
def tlv(tag, *parts):
    content = b"".join(parts)
    size = len(content)
    if size < 0x80:
        return bytes([tag, size]) + content
    length = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(length)]) + length + content


def oid(dotted):
    """An arc may be written in hexadecimal: Python refuses to print a very long one in decimal."""
    numbers = [int(number, 0) for number in dotted.split(".")]
    out = b""
    for number in [numbers[0] * 40 + numbers[1], *numbers[2:]]:
        septets = [number & 0x7F]
        while number := number >> 7:
            septets.insert(0, 0x80 | (number & 0x7F))
        out += bytes(septets)
    return tlv(0x06, out)


def utf8(text):
    return tlv(0x0C, text.encode())


def printable(text):
    return tlv(0x13, text.encode())


def attribute(kind, value):
    return tlv(0x30, oid(kind), value)


def relative(*attributes):
    return tlv(0x31, *attributes)


def name(*pairs):
    """A name of one-attribute RDNs."""
    return tlv(0x30, *(relative(attribute(kind, value)) for kind, value in pairs))


def extension(kind, value, *critical):
    return tlv(0x30, oid(kind), *critical, tlv(0x04, value))


def alternative_names(*names):
    return extension(SAN, tlv(0x30, *names))


def dns(text):
    return tlv(0x82, text.encode())


C, O, OU, CN, L, ST = "2.5.4.6", "2.5.4.10", "2.5.4.11", "2.5.4.3", "2.5.4.7", "2.5.4.8"
STREET, DC, UID = "2.5.4.9", "0.9.2342.19200300.100.1.25", "0.9.2342.19200300.100.1.1"
SAN = "2.5.29.17"
TRUE = tlv(0x01, b"\xff")
ISSUER = name((C, printable("US")), (O, printable("Example Trust")), (CN, printable("Example CA 1")))
SUBJECT = name((CN, utf8("example.com")))
TIMES = (tlv(0x17, b"261201083704Z"), tlv(0x17, b"270301083703Z"))
# What the defaults above read as.
READ = {
    "issuer": [{"type": "C", "value": "US"}, {"type": "O", "value": "Example Trust"},
               {"type": "CN", "value": "Example CA 1"}],
    "subject": [{"type": "CN", "value": "example.com"}],
    "serial": "2a",
    "not_before": "2026-12-01T08:37:04Z",
    "not_after": "2027-03-01T08:37:03Z",
    "san": [{"type": "dns", "value": "example.com"}],
}
NOTHING = dict.fromkeys(READ)


def certificate(serial=b"\x2a", issuer=ISSUER, times=TIMES, subject=SUBJECT,
                extensions=(alternative_names(dns("example.com")),), version=b"\2", tail=None,
                algorithm=tlv(0x30, oid("1.2.840.10045.4.3.2")), signature=bytes(9)):
    key = tlv(0x30, tlv(0x30, oid("1.2.840.10045.2.1"), oid("1.2.840.10045.3.1.7")),
              tlv(0x03, b"\0\4", bytes(64)))
    if tail is None:
        tail = [tlv(0xA3, tlv(0x30, *extensions))] if extensions else []
    head = [tlv(0xA0, tlv(0x02, version))] if tail else []
    body = tlv(0x30, *head, tlv(0x02, serial), algorithm, issuer, tlv(0x30, *times), subject,
               key, *tail)
    return tlv(0x30, body, algorithm, tlv(0x03, signature))


def entry(kind, value):
    return {"type": kind, "value": value}


def rows():
    yield ("ordinary", certificate(
        serial=bytes.fromhex("00fb3a17e4dcc74b68"),
        extensions=(extension("2.5.29.19", tlv(0x30), TRUE),
                    alternative_names(dns("example.com"), dns("*.example.com")))),
        {**READ, "serial": "fb3a17e4dcc74b68",
         "san": [entry("dns", "example.com"), entry("dns", "*.example.com")]},
        "The shape most public servers present; the 00 in front of fb is the sign byte of DER.")
    yield ("names-are-never-escaped", certificate(
        issuer=name((O, utf8("Acme, Inc. + Sons")), (CN, utf8("x, O=Example Trust")),
                    (CN, utf8(" #\"<=>;\\ ")))),
        {**READ, "issuer": [entry("O", "Acme, Inc. + Sons"), entry("CN", "x, O=Example Trust"),
                            entry("CN", " #\"<=>;\\ ")]},
        "A common name that would read as an organization in a one-line name stays one value.")
    yield ("attribute-order", certificate(subject=tlv(
        0x30, relative(attribute(DC, tlv(0x16, b"test"))), relative(attribute(DC, tlv(0x16, b"example"))),
        relative(attribute(OU, utf8("b")), attribute(CN, utf8("a"))),
        relative(attribute(OU, utf8("b"))))),
        {**READ, "subject": [entry("DC", "test"), entry("DC", "example"), entry("OU", "b"),
                             entry("CN", "a"), entry("OU", "b")]},
        "The order encoded, inside an RDN that DER would sort the other way too; a repeated "
        "attribute is kept.")
    yield ("attribute-types", certificate(subject=name(
        (L, utf8("Paris")), (ST, utf8("Île-de-France")), (STREET, utf8("1 rue")), (UID, utf8("u1")),
        ("2.5.4.5", printable("12345")), ("1.3.6.1.4.1.311.60.2.1.3", printable("FR")),
        ("1.2.840.113549.1.9.1", tlv(0x16, b"a@example.com")), ("2.999.4294967296", utf8("x")))),
        {**READ, "subject": [entry("L", "Paris"), entry("ST", "Île-de-France"),
                             entry("STREET", "1 rue"), entry("UID", "u1"),
                             entry("2.5.4.5", "12345"), entry("1.3.6.1.4.1.311.60.2.1.3", "FR"),
                             entry("1.2.840.113549.1.9.1", "a@example.com"),
                             entry("2.999.4294967296", "x")]},
        "Nine short names; serialNumber, the jurisdiction and emailAddress are OIDs.")
    yield ("attribute-types-of-128-bits", certificate(subject=name(
        (f"2.25.{2**128 - 1}", utf8("x")), (f"2.{2**128 - 1}", utf8("y")))),
        {**READ, "subject": [entry("2.25.340282366920938463463374607431768211455", "x"),
                             entry("2.340282366920938463463374607431768211455", "y")]},
        "The largest arc, the last a UUID can be; as a second arc it is encoded 80 above itself.")
    yield ("attribute-types-past-128-bits", certificate(
        issuer=name((f"2.25.{hex(1 << 16000)}", utf8("x"))), subject=name((f"2.25.{2**128}", utf8("x")))),
        {**READ, "issuer": None, "subject": None},
        "An arc of 2^128, and one of nearly five thousand digits.")
    yield ("string-types", certificate(subject=name(
        (CN, printable("*.a_b.example")), (CN, tlv(0x14, b"*.example.com")), (CN, tlv(0x12, b"42")),
        (CN, tlv(0x1A, b"visible")), (CN, utf8("a\0b‮c")), (CN, utf8("é")),
        (CN, tlv(0x14, b"caf\xe9")), (CN, tlv(0x16, "é".encode())), (CN, tlv(0x0C, b"\xff")),
        (CN, tlv(0x1E, "ab".encode("utf-16-be"))), (CN, tlv(0x02, b"\1")))),
        {**READ, "subject": [entry("CN", "*.a_b.example"), entry("CN", "*.example.com"),
                             entry("CN", "42"), entry("CN", "visible"), entry("CN", "a\0b‮c"),
                             entry("CN", "é"), *[entry("CN", None)] * 5]},
        "An alphabet is never judged and nothing is cut or normalized; a byte past ASCII outside "
        "a UTF8String, invalid UTF-8, a BMPString and an INTEGER are null.")
    yield ("empty-subject", certificate(
        serial=bytes.fromhex("037e7a"), subject=name(),
        extensions=(extension(SAN, tlv(0x30, dns("example.com")), TRUE),)),
        {**READ, "serial": "037e7a", "subject": []},
        "Every name in a critical subjectAltName; a serial keeps two digits per byte.")
    yield ("empty-issuer", certificate(issuer=name()), {**READ, "issuer": []},
           "RFC 5280 §4.1.2.4 asks an authority for a name; a certificate without one still reads.")
    yield ("san-kinds", certificate(extensions=(alternative_names(
        dns("WWW.Example.com"), dns("xn--exmple-4nf.example"), tlv(0x87, bytes([192, 0, 2, 1])),
        tlv(0x87, bytes.fromhex("20010db8000000000000000000000001")),
        tlv(0x87, bytes.fromhex("00000000000000000000ffffc0000201")),
        tlv(0x87, bytes.fromhex("20010db8000000010001000100010001")),
        tlv(0x87, bytes.fromhex("20010000000000010000000000010001")), tlv(0x87, bytes(16)),
        tlv(0x87, bytes(8)), dns("é.example"), tlv(0x86, b"https://example.com/"),
        tlv(0x81, b"a@example.com"), tlv(0xA4, name((CN, utf8("x")))),
        tlv(0xA0, oid("1.2.3"), tlv(0xA0, utf8("x"))), dns("WWW.Example.com"),
        tlv(0xA2, b"a.example"), tlv(0x89, b"b.example"), utf8("c.example")),)),
        {**READ, "san": [entry("dns", "WWW.Example.com"), entry("dns", "xn--exmple-4nf.example"),
                         entry("ip", "192.0.2.1"), entry("ip", "2001:db8::1"),
                         entry("ip", "::ffff:c000:201"), entry("ip", "2001:db8:0:1:1:1:1:1"),
                         entry("ip", "2001::1:0:0:1:1"), entry("ip", "::"), entry("ip", None),
                         entry("dns", None), entry("dns", "WWW.Example.com")], "san_left_out": 7},
        "Case and Punycode kept; the first longest run of zero pieces is compressed, a single one "
        "never, and a mapped IPv4 address stays in hex; a name repeated is kept; a URI, an email, a directory name, an otherName and three "
        "tags that name nothing are counted, not listed.")
    yield ("no-extensions", certificate(extensions=()), {**READ, "san": []},
           "A version 1 certificate.")
    yield ("san-without-a-host", certificate(extensions=(
        alternative_names(tlv(0x86, b"https://example.com/")),)),
        {**READ, "san": [], "san_left_out": 1}, "The extension is there and names no host.")
    yield ("san-name-of-broken-content", certificate(extensions=(
        alternative_names(tlv(0xA4, b"\xff"), dns("example.com")),)),
        {**READ, "san_left_out": 1}, "A directory name that holds no name: it is counted, not read.")
    yield ("san-empty", certificate(extensions=(alternative_names(),)), {**READ, "san": None},
           "GeneralNames holds at least one name.")
    yield ("extensions-empty", certificate(tail=[tlv(0xA3, tlv(0x30))]), {**READ, "san": None},
           "Extensions holds at least one extension.")
    yield ("extensions-absent-from-their-tag", certificate(tail=[tlv(0xA3)]), {**READ, "san": None},
           "A [3] with nothing in it is not the same as no [3].")
    yield ("extension-out-of-form", certificate(extensions=(
        alternative_names(dns("example.com")), extension("2.5.29.19", tlv(0x30), tlv(0x05)))),
        {**READ, "san": None}, "A NULL where the critical flag goes, in another extension.")
    yield ("parts-not-judged", certificate(
        version=b"\x09", algorithm=tlv(0x30, b"\xff"), tail=[
            tlv(0x81, b""), tlv(0x82, b"\xff"), tlv(0xA3, tlv(0x30, extension(
                SAN, tlv(0x30, dns("example.com")), tlv(0x01, b"\1"))))]), READ,
        "A version 10, algorithms and unique identifiers that hold no value, a flag that DER "
        "writes ff.")
    yield ("signature-empty", certificate(signature=b""), READ,
           "A BIT STRING without the byte that counts its unused bits: the signature is not judged.")
    yield ("another-extension-twice", certificate(extensions=(
        extension("2.5.29.19", tlv(0x30)), alternative_names(dns("example.com")),
        extension("2.5.29.19", tlv(0x30)))), READ, "Only two subjectAltName extensions matter here.")
    yield ("san-twice", certificate(extensions=(
        alternative_names(dns("example.com")), alternative_names(dns("example.org")))),
        {**READ, "san": None}, "An extension appears at most once (RFC 5280 §4.2).")
    yield ("san-past-256-entries", certificate(extensions=(alternative_names(
        tlv(0x86, b"https://example.com/"), *(dns(f"h{i}.example") for i in range(300))),)),
        {**READ, "san": [entry("dns", f"h{i}.example") for i in range(256)], "san_left_out": 45},
        "The first 256 hosts; 44 hosts and one URI are left out.")
    yield ("subject-past-16-kib", certificate(subject=name(
        (OU, utf8("a")), (O, utf8("b" * 16384)), (CN, utf8("c")))),
        {**READ, "subject": [entry("OU", "a")], "subject_left_out": 2},
        "The entry that passes the bound is left out with every entry after it, short ones too.")
    yield ("subject-of-16-kib", certificate(subject=name(
        (O, utf8("b" * 16381)), (CN, tlv(0x1E, b"\0a")), (C, printable("US")))),
        {**READ, "subject": [entry("O", "b" * 16381), entry("CN", None)], "subject_left_out": 1},
        "16,384 bytes exactly are kept: 1 and 16,381, then 2 for a type whose value is null.")
    yield ("times-both-encodings", certificate(
        times=(tlv(0x17, b"500101000000Z"), tlv(0x18, b"99991231235959Z"))),
        {**READ, "not_before": "1950-01-01T00:00:00Z", "not_after": "9999-12-31T23:59:59Z"},
        "A two-digit year from 50 is 19YY; 9999 is how RFC 5280 writes « no expiration ».")
    yield ("times-generalized-before-2050", certificate(
        times=(tlv(0x18, b"19491231235959Z"), tlv(0x18, b"20270301083703Z"))),
        {**READ, "not_before": "1949-12-31T23:59:59Z", "not_after": "2027-03-01T08:37:03Z"},
        "RFC 5280 has an authority write a date through 2049 as UTCTime; a reader reads it anyway.")
    yield ("times-out-of-form", certificate(
        times=(tlv(0x17, b"2612010837Z"), tlv(0x18, b"20270229000000Z"))),
        {**READ, "not_before": None, "not_after": None},
        "No seconds, and a 29 February the year does not have.")
    yield ("time-with-a-second-of-60", certificate(times=(tlv(0x17, b"261201083760Z"), TIMES[1])),
           {**READ, "not_before": None}, "No leap second; the other date still reads.")
    yield ("validity-of-three-times", certificate(times=(*TIMES, TIMES[1])),
           {**READ, "not_before": None, "not_after": None}, "Two of three would be a guess.")
    yield ("serial-zero", certificate(serial=b"\0"), {**READ, "serial": "00"}, "Zero is one byte.")
    yield ("serial-negative", certificate(serial=b"\xfb\x3a"), {**READ, "serial": None},
           "RFC 5280 §4.1.2.2 requires a positive integer.")
    yield ("serial-not-minimal", certificate(serial=b"\0\0\x2a"), {**READ, "serial": None},
           "DER writes an integer in the fewest bytes.")
    yield ("serial-past-64-bytes", certificate(serial=b"\1" * 65), {**READ, "serial": None},
           "RFC 5280 stops at 20; a longer serial reads up to 64.")
    yield ("issuer-out-of-form", certificate(
        issuer=tlv(0x30, relative(tlv(0x30, oid(CN))))), {**READ, "issuer": None},
        "An attribute without its value; the members beside it still read.")
    yield ("bytes-after-the-end", certificate() + b"\5\0", NOTHING,
           "One element too many, and the bytes are no certificate; the digest is still theirs.")


def render():
    lines = []
    for key, der, expected, note in rows():
        row = {"name": key, "der": base64.b64encode(der).decode(),
               "certificate": {**expected, "fingerprint_sha256": hashlib.sha256(der).hexdigest()},
               "note": note}
        lines.append(json.dumps(row, ensure_ascii=True))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    write = parser.parse_args().write
    rendered = render()
    if write:
        CORPUS.parent.mkdir(parents=True, exist_ok=True)
        CORPUS.write_text(rendered, encoding="utf-8")
    elif not CORPUS.is_file() or CORPUS.read_text(encoding="utf-8") != rendered:
        print("certificate-corpus DRIFT — run scripts/gen-certificate-corpus.py --write",
              file=sys.stderr)
        return 1
    print(f"certificate-corpus: {rendered.count(chr(10))} rows {'written' if write else 'in sync'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
