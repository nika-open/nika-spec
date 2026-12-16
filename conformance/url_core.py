# SPDX-License-Identifier: Apache-2.0
"""Independent static oracle for the arguments of `nika:url` (builtins-v0.1.md §nika:url).

The arguments are closed: `url` (required) and `compare_to` (optional). A literal is
judged before the run; a `${{ }}` value is judged when it resolves, and it never hides a
literal beside it.

Any absolute URL the WHATWG parser accepts is read, whatever its scheme: `mailto:`,
`tel:`, `market://`, `intent://` and `file:` included.

This is a floor, not the engine. It refuses what the standard library alone can prove:
a failure of the WHATWG URL parser on the scheme, the authority, the port, an IPv4 or
IPv6 host, a forbidden code point in a domain or an opaque host, a Punycode label that
cannot decode to a non-ASCII label, and a `compare_to` entry that is not a name. The rest
of UTS #46 on a non-ASCII label (its mapping table, the Bidi and joiner rules) is the
engine's check.
"""

import ipaddress
import re
import urllib.parse

ARGS = ("url", "compare_to")
# the WHATWG special schemes: their host is a domain or an IP address
SPECIAL_SCHEMES = ("http", "https", "ws", "wss", "ftp", "file")
MAX_URL_BYTES = 8192
MAX_NAMES = 64
MAX_NAME_BYTES = 253

ARG_CODE = "NIKA-BUILTIN-001"
URL_CODE = "NIKA-BUILTIN-URL-001"
NAME_CODE = "NIKA-BUILTIN-URL-002"

_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*:")
# WHATWG URL: forbidden host code points, plus C0 controls, % and DEL for a domain
_FORBIDDEN_HOST = set("\x00\t\n\r #/:<>?@[\\]^|")
_FORBIDDEN_DOMAIN = _FORBIDDEN_HOST | {chr(c) for c in range(0x20)} | {"%", "\x7f"}
# UTS #46 maps these full stops to "." before labels are split
_FULL_STOPS = ("。", "．", "｡")
_DIGITS = re.compile(r"[0-9]+")
_OCTAL = re.compile(r"[0-7]*")
_HEX = re.compile(r"[0-9A-Fa-f]*")


def _expression(value):
    return isinstance(value, str) and "${{" in value


def _ipv4_number(part):
    """The WHATWG IPv4 number parser: decimal, `0`-led octal, `0x` hex, or None."""
    if part == "":
        return None
    if part[:2] in ("0x", "0X"):
        digits, pattern, radix = part[2:], _HEX, 16
    elif len(part) > 1 and part[0] == "0":
        digits, pattern, radix = part[1:], _OCTAL, 8
    else:
        digits, pattern, radix = part, _DIGITS, 10
    if digits == "":
        return 0
    if not pattern.fullmatch(digits):
        return None
    return int(digits, radix)


def _ends_in_number(domain):
    """WHATWG « ends in a number »: the last label (one trailing dot aside) is a number."""
    parts = domain.split(".")
    if parts[-1] == "":
        if len(parts) == 1:
            return False
        parts = parts[:-1]
    last = parts[-1]
    if last and _DIGITS.fullmatch(last):
        return True
    return _ipv4_number(last) is not None


def _ipv4_parses(domain):
    """The WHATWG IPv4 parser succeeds on `domain`."""
    parts = domain.split(".")
    if parts[-1] == "" and len(parts) > 1:
        parts = parts[:-1]
    if len(parts) > 4:
        return False
    numbers = [_ipv4_number(part) for part in parts]
    if any(n is None for n in numbers):
        return False
    if any(n > 255 for n in numbers[:-1]):
        return False
    return numbers[-1] < 256 ** (5 - len(numbers))


def _punycode_reason(label):
    """Why an `xn--` label fails UTS #46 ToASCII with IgnoreInvalidPunycode=false, in
    every Unicode version, or None. Rules that changed between versions (a label that
    decodes to ASCII only is an error since Unicode 15.1) are the engine's."""
    try:
        decoded = label[4:].encode("ascii").decode("punycode")
    except (UnicodeError, ValueError):
        return f"label '{label}' is not valid Punycode"
    if any(ord(c) < 0x20 or 0x7F <= ord(c) <= 0x9F for c in decoded):
        return f"label '{label}' decodes to a control character"
    return None


def _domain_reason(domain):
    """Why a percent-decoded, non-bracketed host fails the WHATWG host parser, or None."""
    if "�" in domain:
        return "the host is not UTF-8 once percent-decoded (U+FFFD is in no domain)"
    folded = domain.lower() if domain.isascii() else domain
    bad = sorted({c for c in folded if c.isascii() and c in _FORBIDDEN_DOMAIN})
    if bad:
        return "the host holds a forbidden domain code point " + " ".join(repr(c) for c in bad)
    if not folded.isascii():
        for stop in _FULL_STOPS:
            folded = folded.replace(stop, ".")
    for label in folded.split("."):
        if label.isascii() and label.lower().startswith("xn--"):
            reason = _punycode_reason(label.lower())
            if reason:
                return reason
    if folded.isascii() and _ends_in_number(folded) and not _ipv4_parses(folded):
        return f"the host '{folded}' ends in a number and is not an IPv4 address"
    return None


def _host_reason(host, special=True):
    """Why the WHATWG host parser fails on `host`: a domain for a special scheme, an
    opaque host otherwise (no decoding, no UTS #46), an IPv6 address in brackets in both."""
    if host.startswith("["):
        if not host.endswith("]"):
            return "an IPv6 host is closed by ']'"
        inner = host[1:-1]
        if "%" in inner:
            return "an IPv6 host carries no zone identifier"
        try:
            ipaddress.IPv6Address(inner)
        except ValueError:
            return f"'{inner}' is not an IPv6 address"
        return None
    if not special:
        bad = sorted({c for c in host if c in _FORBIDDEN_HOST})
        if bad:
            return "the host holds a forbidden host code point " + " ".join(repr(c) for c in bad)
        return None
    decoded = urllib.parse.unquote_to_bytes(host).decode("utf-8", errors="replace")
    return _domain_reason(decoded)


def _file_reason(rest):
    """The WHATWG file states: after two slashes, a host that is not a Windows drive
    letter is parsed as a special host (no userinfo, no port)."""
    if len(rest) < 2 or rest[0] not in "/\\" or rest[1] not in "/\\":
        return None
    buffer = re.split(r"[/\\?#]", rest[2:], maxsplit=1)[0]
    if buffer == "" or re.fullmatch(r"[A-Za-z][:|]", buffer):
        return None
    return _host_reason(buffer)


def url_reason(url):
    """Why a literal `url` is refused (NIKA-BUILTIN-URL-001), or None. The username and
    password are never quoted."""
    if not isinstance(url, str):
        return "url: expected a string"
    if len(url.encode("utf-8")) > MAX_URL_BYTES:
        return f"url: longer than {MAX_URL_BYTES} bytes"
    text = url.strip("".join(chr(c) for c in range(0x21)))
    text = text.replace("\t", "").replace("\n", "").replace("\r", "")
    match = _SCHEME.match(text)
    if not match:
        return "url: no scheme, and nika:url reads an absolute URL"
    scheme = match.group(0)[:-1].lower()
    rest = text[match.end():]
    special = scheme in SPECIAL_SCHEMES
    if scheme == "file":
        reason = _file_reason(rest)
        return f"url: {reason}" if reason else None
    if special:
        rest, delimiters = rest.lstrip("/\\"), r"[/\\?#]"
    elif rest.startswith("//"):
        rest, delimiters = rest[2:], r"[/?#]"
    else:
        return None  # no authority: a path, opaque or not, never fails the parser
    authority = re.split(delimiters, rest, maxsplit=1)[0]
    host_port = authority.rsplit("@", 1)[-1]
    if "@" in authority and host_port == "":
        return "url: no host after the userinfo"
    host, port, inside, colon = host_port, "", False, False
    for index, char in enumerate(host_port):
        if char == "[":
            inside = True
        elif char == "]":
            inside = False
        elif char == ":" and not inside:
            host, port, colon = host_port[:index], host_port[index + 1:], True
            break
    if host == "" and (special or colon):
        return "url: no host"
    # the port text is never quoted: a password the author meant can sit there
    if port and not _DIGITS.fullmatch(port):
        return "url: the port is not a number"
    if port and int(port) > 65535:
        return "url: the port is above 65535"
    if host == "":
        return None  # the empty host of a non-special scheme (`foo:///x`)
    reason = _host_reason(host, special)
    return f"url: {reason}" if reason else None


def name_reason(entry):
    """Why a literal `compare_to` entry is not a name (NIKA-BUILTIN-URL-002), or None."""
    if not isinstance(entry, str):
        return "expected a string"
    if entry == "":
        return "an empty string is not a name"
    if "�" in entry:
        return "U+FFFD is in no name"
    bad = sorted({c for c in entry if c.isascii() and c in _FORBIDDEN_DOMAIN})
    if bad:
        return "a name holds no " + " ".join(repr(c) for c in bad) + " (a URL, a port or an address is not a name)"
    folded = entry
    for stop in _FULL_STOPS:
        folded = folded.replace(stop, ".")
    labels = folded.split(".")
    if any(label == "" for label in labels):
        return "a name has no empty label (no leading, trailing or doubled dot)"
    for label in labels:
        if label.isascii() and label.lower().startswith("xn--"):
            reason = _punycode_reason(label.lower())
            if reason:
                return reason
    if folded.isascii():
        if len(folded) > MAX_NAME_BYTES:
            return f"a name is at most {MAX_NAME_BYTES} bytes in its ASCII form"
        if _ends_in_number(folded.lower()):
            return "a name whose last label is a number is an IPv4 address, not a name"
    return None


def findings(args):
    """[(code, detail)] for the `args` of one `nika:url` call."""
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return [(ARG_CODE, "args: expected an object with url")]
    out = []
    for key in args:
        if key not in ARGS:
            out.append((ARG_CODE, f"args.{key}: unknown argument (url · compare_to)"))
    if "url" not in args:
        out.append((ARG_CODE, "url: required"))
    elif not _expression(args["url"]):
        reason = url_reason(args["url"])
        if reason:
            out.append((URL_CODE, reason))
    if "compare_to" in args:
        names = args["compare_to"]
        if _expression(names):
            return out
        if not isinstance(names, list):
            return out + [(NAME_CODE, f"compare_to: expected a list of 1 to {MAX_NAMES} names")]
        if not 1 <= len(names) <= MAX_NAMES:
            out.append((NAME_CODE, f"compare_to: {len(names)} names, expected 1 to {MAX_NAMES}"))
        for index, entry in enumerate(names):
            if _expression(entry):
                continue
            reason = name_reason(entry)
            if reason:
                out.append((NAME_CODE, f"compare_to[{index}]: {reason}"))
    return out
