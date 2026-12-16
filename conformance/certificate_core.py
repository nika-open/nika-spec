# SPDX-License-Identifier: Apache-2.0
"""Reference reader of the certificate `nika:fetch` reports (stdlib « The certificate presented »).

`read(der)` turns the DER bytes a server presented into the one object every engine gives for
them. It judges nothing: no signature, no date, no name match. It never raises on bytes: what
does not have the form of RFC 5280 reads `None`. Standard library only, and written from the
text, so that an engine that uses an X.509 library has an independent reader to agree with.
"""
import calendar
import hashlib

SEQUENCE, SET, BOOLEAN, INTEGER = 0x30, 0x31, 0x01, 0x02
BIT_STRING, OCTET_STRING, OID = 0x03, 0x04, 0x06
UTF8, NUMERIC, PRINTABLE, TELETEX, IA5, VISIBLE = 0x0C, 0x12, 0x13, 0x14, 0x16, 0x1A
UTC_TIME, GENERALIZED_TIME = 0x17, 0x18
DNS_NAME, IP_ADDRESS = 0x82, 0x87
SUBJECT_ALT_NAME = "2.5.29.17"
# RFC 4514 §3, the whole table. Every other attribute type is its OID.
ATTRIBUTES = {
    "2.5.4.3": "CN", "2.5.4.7": "L", "2.5.4.8": "ST", "2.5.4.10": "O", "2.5.4.11": "OU",
    "2.5.4.6": "C", "2.5.4.9": "STREET", "0.9.2342.19200300.100.1.25": "DC",
    "0.9.2342.19200300.100.1.1": "UID",
}
MAX_ENTRIES = 256
MAX_BYTES = 16 * 1024
MAX_SERIAL = 64
MAX_ARC = 2**128  # an arc is below it: room for a UUID, and nothing to print by the thousand


class Malformed(Exception):
    """These bytes do not have the form RFC 5280 gives them."""


def need(condition):
    if not condition:
        raise Malformed


def elements(data):
    """The `(tag, content)` pairs that fill `data` exactly (one-byte tags, DER lengths)."""
    found, at = [], 0
    while at < len(data):
        need(at + 2 <= len(data))
        tag, length = data[at], data[at + 1]
        need(tag & 0x1F != 0x1F)
        at += 2
        if length >= 0x80:
            size = length & 0x7F
            need(1 <= size <= 4 and at + size <= len(data))
            length = int.from_bytes(data[at:at + size], "big")
            need(length >= 0x80 and data[at] != 0)
            at += size
        need(at + length <= len(data))
        found.append((tag, data[at:at + length]))
        at += length
    return found


def only(data, tag):
    """The content of the one element, of this tag, that `data` is."""
    found = elements(data)
    need(len(found) == 1 and found[0][0] == tag)
    return found[0][1]


def dotted(content):
    need(content and not content[-1] & 0x80)
    numbers, value, first = [], 0, True
    for byte in content:
        need(not (first and byte == 0x80))
        value, first = (value << 7) | (byte & 0x7F), not byte & 0x80
        need(value < MAX_ARC + 80)
        if first:
            numbers.append(value)
            value = 0
    top = min(numbers[0] // 40, 2)
    arcs = [top, numbers[0] - 40 * top, *numbers[1:]]
    need(max(arcs) < MAX_ARC)
    return ".".join(map(str, arcs))


def decoded(tag, content):
    """The text of a string value, else None. The alphabet of the type is never judged."""
    try:
        if tag == UTF8:
            return content.decode("utf-8")
        if tag in (NUMERIC, PRINTABLE, TELETEX, IA5, VISIBLE):
            return content.decode("ascii")
    except UnicodeDecodeError:
        pass
    return None


def name(content):
    entries = []
    for tag, relative in elements(content):
        attributes = elements(relative)
        need(tag == SET and attributes)
        for inner, attribute in attributes:
            parts = elements(attribute)
            need(inner == SEQUENCE and len(parts) == 2 and parts[0][0] == OID)
            kind = dotted(parts[0][1])
            entries.append({"type": ATTRIBUTES.get(kind, kind), "value": decoded(*parts[1])})
    return entries, 0


def address(content):
    """Dotted decimal, or IPv6 as the WHATWG URL serializer writes it, without brackets."""
    if len(content) == 4:
        return ".".join(map(str, content))
    if len(content) != 16:
        return None
    pieces = [int.from_bytes(content[i:i + 2], "big") for i in range(0, 16, 2)]
    start, longest = 0, 1
    for i in range(8):
        run = next((j for j in range(i, 8) if pieces[j]), 8) - i
        if run > longest:
            start, longest = i, run
    text = [f"{piece:x}" for piece in pieces]
    if longest == 1:
        return ":".join(text)
    return ":".join(text[:start]) + "::" + ":".join(text[start + longest:])


def alternative_names(extensions):
    """The hosts of the subjectAltName extension, and how many of its names are no host.

    `extensions` is the content of `[3]`, None without it. Neither list may be empty."""
    if extensions is None:
        return [], 0
    values, listed = [], elements(only(extensions, SEQUENCE))
    need(listed)
    for tag, extension in listed:
        parts = elements(extension)
        need(tag == SEQUENCE)
        need([part for part, _ in parts] in ([OID, OCTET_STRING], [OID, BOOLEAN, OCTET_STRING]))
        if dotted(parts[0][1]) == SUBJECT_ALT_NAME:
            values.append(parts[-1][1])
    need(len(values) <= 1)
    if not values:
        return [], 0
    entries, others, names = [], 0, elements(only(values[0], SEQUENCE))
    need(names)
    for tag, content in names:
        if tag == DNS_NAME:
            entries.append({"type": "dns", "value": decoded(IA5, content)})
        elif tag == IP_ADDRESS:
            entries.append({"type": "ip", "value": address(content)})
        else:
            others += 1
    return entries, others


def moment(tag, content):
    """`YYYY-MM-DDTHH:MM:SSZ`, from a UTCTime or a GeneralizedTime in the form of RFC 5280."""
    text = decoded(PRINTABLE, content) or ""
    digits = text[:-1]
    need(text.endswith("Z") and digits.isdigit())
    if tag == UTC_TIME:
        need(len(digits) == 12)
        digits = ("19" if digits[:2] >= "50" else "20") + digits
    need(tag in (UTC_TIME, GENERALIZED_TIME) and len(digits) == 14)
    year, month, day, hour, minute, second = (
        digits[:4], *(digits[i:i + 2] for i in range(4, 14, 2)))
    need("01" <= month <= "12" and hour <= "23" and minute <= "59" and second <= "59")
    days = 29 if month == "02" and calendar.isleap(int(year)) else calendar.mdays[int(month)]
    need(1 <= int(day) <= days)
    return f"{year}-{month}-{day}T{hour}:{minute}:{second}Z"


def serial_number(content):
    need(content and content[0] < 0x80)
    need(len(content) == 1 or content[0] or content[1] >= 0x80)
    magnitude = content.lstrip(b"\0") or b"\0"
    need(len(magnitude) <= MAX_SERIAL)
    return magnitude.hex()


def outline(der):
    """The fields of the TBSCertificate, or Malformed when the bytes are no certificate."""
    outer = elements(only(der, SEQUENCE))
    need([tag for tag, _ in outer] == [SEQUENCE, SEQUENCE, BIT_STRING])
    fields = elements(outer[0][1])
    if fields and fields[0][0] == 0xA0:
        fields = fields[1:]
    need([tag for tag, _ in fields[:6]] == [INTEGER] + [SEQUENCE] * 5)
    tail = [tag for tag, _ in fields[6:]]
    need(tail == sorted(set(tail) & {0x81, 0x82, 0xA3}))
    contents = [content for _, content in fields]
    return {"serial": contents[0], "issuer": contents[2], "validity": contents[3],
            "subject": contents[4], "extensions": contents[-1] if 0xA3 in tail else None}


def read(der):
    """The `certificate` object of these bytes."""
    result = dict.fromkeys(("issuer", "subject", "serial", "not_before", "not_after", "san"))
    result["fingerprint_sha256"] = hashlib.sha256(der).hexdigest()
    try:
        fields = outline(der)
    except Malformed:
        return result
    try:
        result["serial"] = serial_number(fields["serial"])
    except Malformed:
        pass
    for key, reader, source in (("issuer", name, "issuer"), ("subject", name, "subject"),
                                ("san", alternative_names, "extensions")):
        try:
            entries, left_out = reader(fields[source])
        except Malformed:
            continue
        result[key], size = [], 0
        for entry in entries:
            size += len(entry["type"].encode()) + len((entry["value"] or "").encode())
            if len(result[key]) == MAX_ENTRIES or size > MAX_BYTES:
                break
            result[key].append(entry)
        left_out += len(entries) - len(result[key])
        if left_out:
            result[f"{key}_left_out"] = left_out
    try:
        bounds = elements(fields["validity"])
        need(len(bounds) == 2)
    except Malformed:
        return result
    for key, bound in zip(("not_before", "not_after"), bounds):
        try:
            result[key] = moment(*bound)
        except Malformed:
            pass
    return result
