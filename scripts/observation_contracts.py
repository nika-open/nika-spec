# SPDX-License-Identifier: Apache-2.0
"""Pure admission of adapter-dependent conformance data; never an engine verdict.

These closed contracts describe observations at five doors. This module has no
process, socket, provider or engine imports. Valid data still needs an adapter.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin, urlsplit, urlunsplit

CONFORMANCE = Path(__file__).resolve().parent.parent / "conformance"
sys.path.insert(0, str(CONFORMANCE))
from http_response_core import accepts, findings  # noqa: E402 · the policy oracle

DOORS = {
    "expected-approval.json": "approval-session-v1",
    "expected-consent.json": "standing-consent-v1",
    "expected-http.json": "http-transport-v1",
    "expected-compose.json": "compose-intrinsic-v1",
    "expected-export.json": "secret-export-v1",
}
LAWS = {
    "approval-session-v1": "spec/10-authority.md#the-two-judges-that-remain",
    "standing-consent-v1": "spec/10-authority.md#the-two-judges-that-remain",
    "http-transport-v1": "stdlib/builtins-v0.1.md#nikafetch",
    "compose-intrinsic-v1": "stdlib/builtins-v0.1.md#nikacompose--self-check-a-drafted-workflow-agent-loops-only",
    "secret-export-v1": "spec/01-envelope.md#egress--optional--sanctioned-destinations-declassification",
}
SURFACES = ["stdout", "stderr", "journal", "trace-outputs"]
# Split so that a licence linter never reads the rest of a line as an expression.
SPDX_TAG = "# SPDX-" "License-Identifier:"
# The world a standing consent record is granted in, and the one member each
# named change replaces in the tested leg.
GRANTED_WORLD = {"workflow": "input.nika", "model": "mock/echo", "subject": "alpha",
                 "notes": "alpha\n"}
WORLD_CHANGES = {"workflow": ("workflow", "changed.nika"), "permits": ("workflow", "changed.nika"),
                 "model": ("model", "mock/text"), "input": ("subject", "beta"),
                 "read-file": ("notes", "beta\n")}
# The read grant of the granted workflow (`given.reach`, `data` by default).
# A `wide` world is the same workflow granting the whole project, the
# engine's own hidden folders included, which the inventory never holds.
READ_REACH = {"data": ["./data/**"], "wide": ["./**"]}
# A held file that changes after the gate passed on the record: the run stops
# (13 · world_changed). The reading task fails, the write and the unwind of the
# reading task never start.
AFTER_GATE_STOP = {"reuse": "applied", "re_prompted": False, "new_decisions": 0,
                   "reuse_attested": 1, "gated_effects": 0, "stopped": "NIKA-SEC-010",
                   "tasks": {"recheck": {"class": "failure", "cause": "verb_error",
                                         "code": "NIKA-SEC-010"},
                             "effect": {"class": "cancelled", "cause": "world_changed"},
                             "tidy": {"class": "cancelled", "cause": "world_changed"}},
                   "unwinds_started": 0}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(value, required, optional=()):
    require(type(value) is dict, "expected an object")
    require(set(required) <= value.keys(), "missing required fields")
    require(value.keys() <= set(required) | set(optional), "unknown fields")


def choice(value, allowed):
    require(type(value) is str and value in allowed, "unknown enum value")


def integer(value, minimum=0):
    require(type(value) is int and value >= minimum, "expected a bounded integer")
    require(value <= 1_000_000, "integer exceeds fixture bound")


def boolean(value):
    require(type(value) is bool, "expected a boolean")


def text(value):
    require(type(value) is str and bool(value), "expected nonempty text")


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON member")
        result[key] = value
    return result


def invalid_number(value):
    raise ValueError("non-integer or non-JSON number in observation contract")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs,
                      parse_float=invalid_number, parse_constant=invalid_number)


def fixture_file(directory, name):
    text(name)
    path = PurePosixPath(name)
    require(not path.is_absolute() and ".." not in path.parts and "\\" not in name,
            "fixture paths must be portable and confined")
    require(str(path) == name and name not in {".", ""}, "noncanonical fixture path")
    resolved = directory / name
    require(not any((directory / Path(*path.parts[:i])).is_symlink()
                    for i in range(1, len(path.parts) + 1)), "symlink fixture path")
    require(resolved.is_file(), "missing fixture input")
    require(bool(resolved.read_text(encoding="utf-8").strip()), "empty fixture input")


def approval(given, observed):
    fields(given, {"decision", "operator_store", "project", "lineage", "answer",
                   "now_ms", "expires_ms", "effect_path"})
    choice(given["decision"], {"consumed", "unproven", "fresh"})
    choice(given["operator_store"], {"same", "other"})
    choice(given["project"], {"same", "relocated"})
    choice(given["lineage"], {"verified", "waived", "historical-unbound"})
    choice(given["answer"], {"none", "affirmative", "denied"})
    integer(given["now_ms"]); integer(given["expires_ms"])
    require(given["now_ms"] < given["expires_ms"], "these cases require an unexpired ticket")
    require(given["effect_path"] == "out/approved.txt", "unknown effect target")
    fields(observed, {"reuse", "fresh_ticket_required", "new_decisions", "gated_effects"})
    choice(observed["reuse"], {"refused", "not-requested"})
    boolean(observed["fresh_ticket_required"])
    integer(observed["new_decisions"]); integer(observed["gated_effects"])
    if given["decision"] in {"consumed", "unproven"}:
        require(given["answer"] == "none", "reuse case must supply no fresh decision")
        require(observed == {"reuse": "refused", "fresh_ticket_required": True,
                             "new_decisions": 0, "gated_effects": 0},
                "a consumed or unproven decision grants no effect")
    else:
        require(given["lineage"] == "verified" and given["answer"] != "none",
                "fresh control needs a bound ticket and an explicit answer")
        require(observed == {"reuse": "not-requested", "fresh_ticket_required": False,
                             "new_decisions": 1,
                             "gated_effects": int(given["answer"] == "affirmative")},
                "fresh approval and denial must be distinguished")


def consent_after_gate(given, observed):
    fields(given, {"changed", "tested", "after_gate", "record", "operator_store", "answer",
                   "now_ms", "expires_ms", "effect_path"})
    fields(given["tested"], set(GRANTED_WORLD))
    require(given["tested"] == GRANTED_WORLD, "the gate passes on the granted world")
    member, value = WORLD_CHANGES["read-file"]
    require(given["after_gate"] == {member: value}, "only the held file changes, after the gate")
    require(given["record"] == "standing" and given["operator_store"] == "same"
            and given["answer"] == "none", "the record applies and nobody answers")
    integer(given["now_ms"]); integer(given["expires_ms"])
    require(given["now_ms"] < given["expires_ms"], "the record has not expired")
    require(given["effect_path"] == "out/approved.txt", "unknown effect target")
    fields(observed, set(AFTER_GATE_STOP))
    choice(observed["reuse"], {"applied", "not-applied"})
    boolean(observed["re_prompted"])
    for name in ("new_decisions", "reuse_attested", "gated_effects", "unwinds_started"):
        integer(observed[name])
    require(observed == AFTER_GATE_STOP,
            "a held file changed after the gate stops the run: the reading task fails, "
            "nothing unstarted starts and no unwind starts")


def consent(given, observed):
    require(type(given) is dict, "expected an object")
    if given.get("changed") == "read-file-after-gate":
        consent_after_gate(given, observed)
        return
    fields(given, {"changed", "tested", "record", "operator_store", "answer", "now_ms",
                   "expires_ms", "effect_path"},
           {"started_by", "runs_counted", "runs_limit", "reach"})
    choice(given["changed"], {"none", *WORLD_CHANGES})
    fields(given["tested"], set(GRANTED_WORLD))
    for value in given["tested"].values():
        text(value)
    world = dict(GRANTED_WORLD)
    if given["changed"] != "none":
        member, value = WORLD_CHANGES[given["changed"]]
        world[member] = value
    require(given["tested"] == world, "the tested world differs only in the named member")
    choice(given["record"], {"standing", "standing-agents", "revoked"})
    choice(given["operator_store"], {"same", "other"})
    choice(given["answer"], {"none", "denied"})
    integer(given["now_ms"]); integer(given["expires_ms"])
    require(given["now_ms"] != given["expires_ms"], "the expiry instant itself is not pinned")
    require(given["effect_path"] == "out/approved.txt", "unknown effect target")
    premises = [given["changed"] != "none", given["record"] == "revoked",
                given["operator_store"] == "other", given["now_ms"] > given["expires_ms"]]
    require(sum(premises) <= 1, "one case varies one premise of the record")
    choice(given.get("reach", "data"), set(READ_REACH))
    if given.get("reach") == "wide":
        require(not any(premises) and given["record"] == "standing"
                and given["answer"] == "none" and "started_by" not in given,
                "a wide read reach is the granted world of an unchanged-world case, nothing "
                "else varied")
    agents = given["record"] == "standing-agents"
    who = "started_by" in given
    require(("runs_counted" in given) == agents and ("runs_limit" in given) == agents,
            "a count is given exactly where the record admits agents")
    require(who or not agents, "a record that admits agents names who starts the tested leg")
    if who:
        choice(given["started_by"], {"operator", "agent", "seat"})
        require(not any(premises) and given["answer"] == "none",
                "who starts the run and the count are the only premises such a case varies")
    if agents:
        integer(given["runs_limit"], 1)
        require(given["runs_limit"] <= 100, "a record admits at most 100 runs a day")
        integer(given["runs_counted"])
        require(given["runs_counted"] <= given["runs_limit"], "the count never passes the limit")
        premises += [given["started_by"] == "seat",
                     given["runs_counted"] == given["runs_limit"]]
    elif who:
        premises += [given["started_by"] != "operator"]
    attested = {"started_by", "runs_used"} if agents else {"started_by"}
    reused = who and not any(premises)
    fields(observed, {"reuse", "re_prompted", "new_decisions", "reuse_attested", "gated_effects"}
           | (attested if reused else set()))
    choice(observed["reuse"], {"applied", "not-applied"})
    boolean(observed["re_prompted"])
    integer(observed["new_decisions"]); integer(observed["reuse_attested"])
    integer(observed["gated_effects"])
    if reused:
        require(observed["started_by"] == given["started_by"],
                "the reuse attests who started the run")
        if agents:
            require(observed["runs_used"] == given["runs_counted"] + 1,
                    "the reuse attests the runs counted, this one included")
        observed = {k: v for k, v in observed.items() if k not in attested}
    if given["answer"] == "denied":
        require(not any(premises), "a refusal case refuses over a record that applies")
        require(observed == {"reuse": "not-applied", "re_prompted": False, "new_decisions": 1,
                             "reuse_attested": 0, "gated_effects": 0},
                "an explicit refusal decides: the record does not, and nothing is gated through")
    elif any(premises):
        require(observed == {"reuse": "not-applied", "re_prompted": True, "new_decisions": 0,
                             "reuse_attested": 0, "gated_effects": 0},
                "a changed world, a revoked, expired or half-copied record, a run the record "
                "does not admit or a full count re-prompts")
    else:
        require(observed == {"reuse": "applied", "re_prompted": False, "new_decisions": 0,
                             "reuse_attested": 1, "gated_effects": 1},
                "an unchanged world proceeds once on the record, attested as a reuse")


def policy_valid(policy, headers=False):
    """A resolved policy these cases can observe: valid, with no expression left in it, and
    without `headers` unless the case may hold it (`headers`: a failed chain's answers)."""
    return (type(policy) is dict and (headers or "headers" not in policy)
            and "${{" not in json.dumps(policy) and not findings(policy))


def corpus_certificate(key):
    """The object a row of the certificate corpus reads as."""
    text(key)
    rows = map(json.loads, (CONFORMANCE / "certificate-corpus" / "corpus.jsonl")
               .read_text(encoding="utf-8").splitlines())
    found = [row["certificate"] for row in rows if row["name"] == key]
    require(len(found) == 1, f"no certificate corpus row {key!r}")
    return found[0]


def route(value):
    if value is None:
        return None
    text(value)
    parsed = urlsplit(value)
    require(parsed.scheme == "https" and parsed.hostname in {"example.test", "final.example.test"},
            "transport fixture routes must use reserved mock HTTPS hosts")
    require(parsed.port is None, "fixture route has no host port")
    return urlunsplit((parsed.scheme, parsed.hostname, parsed.path, "", ""))


HEX = b"0123456789abcdefABCDEF"


def _decoded(view, plus_is_space):
    """`view` (bytes and the span of the text each comes from) with every `%XX` decoded, and
    every `+` read as a space when `plus_is_space`, each byte still tied to its span."""
    data, spans = view
    out, out_spans, at = bytearray(), [], 0
    while at < len(data):
        value, width = data[at], 1
        if value == 0x2B and plus_is_space:
            value = 0x20
        elif value == 0x25 and at + 3 <= len(data) and all(c in HEX for c in data[at + 1:at + 3]):
            value, width = int(data[at + 1:at + 3], 16), 3
        out.append(value)
        out_spans.append((spans[at][0], spans[at + width - 1][1]))
        at += width
    return bytes(out), out_spans


def masked(text, secret):
    """`text` with `secret` masked as `***` (stdlib « A secret is masked »). The secret has two
    forms, as written and JSON-escaped, and its length is its own as resolved: at least 8 bytes,
    each form is found as written, percent-decoded once or twice (`+` as a space or kept) and in
    any ASCII letter case; shorter, each form exactly as written. A run of masked characters
    reads `***` once."""
    if text is None or secret is None:
        return text
    raw = text.encode()
    forms = {secret.encode(), json.dumps(secret, ensure_ascii=False)[1:-1].encode()}
    written = (raw, [(at, at + 1) for at in range(len(raw))])
    if len(secret.encode()) < 8:
        views = [written]
    else:
        once = _decoded(written, False)
        views = [(view.lower(), spans) for view, spans in
                 (written, once, _decoded(written, True), _decoded(once, False), _decoded(once, True))]
        forms = {form.lower() for form in forms}
    hit = [False] * len(raw)
    for view, spans in views:
        for needle in forms:
            start = view.find(needle)
            while start != -1:
                for at in range(spans[start][0], spans[start + len(needle) - 1][1]):
                    hit[at] = True
                start = view.find(needle, start + 1)
    shown, at, inside = [], 0, False
    for ch in text:
        width = len(ch.encode())
        if any(hit[at:at + width]):
            if not inside:
                shown.append("***")
            inside = True
        else:
            inside = False
            shown.append(ch)
        at += width
    return "".join(shown)


SPECIAL_SCHEMES = ("http", "https", "ws", "wss", "ftp", "file")


def userinfo_cut(location):
    """`location` without the userinfo of its authority, cut as text (stdlib « Redirects as
    evidence »): the authority begins after the slashes that follow a special scheme (`/` and `\\`
    alike, any number), after two such slashes that begin a reference, or after the `//` that
    follows another scheme; it ends at the first `/`, `\\`, `?` or `#`, and its text up to its
    last `@` goes. `None` when there is no authority or it names no userinfo."""
    scheme, colon, rest = location.partition(":")
    if not (colon and scheme[:1].isascii() and scheme[:1].isalpha()
            and all(c.isascii() and (c.isalnum() or c in "+-.") for c in scheme)):
        scheme, rest = None, location
    slashes = len(rest) - len(rest.lstrip("/\\"))
    if scheme is None:
        has_authority = slashes >= 2
    else:
        has_authority = scheme.lower() in SPECIAL_SCHEMES or rest.startswith("//")
    if not has_authority:
        return None
    start = len(location) - len(rest) + slashes
    authority = location[start:]
    end = min([at for at in (authority.find(c) for c in "/\\?#") if at != -1],
              default=len(authority))
    at = authority.rfind("@", 0, end)
    return None if at == -1 else location[:start] + authority[at + 1:]


def shown_location(location, base):
    """A `location` as a hop shows it (stdlib « Redirects as evidence »): as written, unless it
    names userinfo, read as a browser reads it against `base` (the hop's URL) less that URL's
    userinfo: then that URL, resolved, without its userinfo. One the parser refuses has the
    userinfo of its authority cut as text (`userinfo_cut`). This reading covers the spellings a
    fixture uses: `\\` read as `/`, any number of slashes after a special scheme, and the base's
    own scheme without two slashes, which begins a path."""
    text = location.replace("\\", "/")
    scheme, colon, rest = text.partition(":")
    if colon and scheme.lower() in SPECIAL_SCHEMES:
        if scheme.lower() == urlsplit(base).scheme and not rest.startswith("//"):
            text = rest if rest.startswith("/") else "./" + rest
        else:
            text = scheme + "://" + rest.lstrip("/")
    try:
        named = urlsplit(urljoin(base, text))
        if named.username is None and named.password is None:
            return location
        _ = named.port  # a port out of range is a refusal
    except ValueError:
        cut = userinfo_cut(location)
        return location if cut is None else cut
    host = named.hostname or ""
    host = f"[{host}]" if ":" in host else host
    netloc = host + (f":{named.port}" if named.port is not None else "")
    return urlunsplit((named.scheme, netloc, named.path or "/", named.query, named.fragment))


def answers(replies, secret=None):
    """The answers of a chain as `hops` shows them, projected to `{url, status_code, location}`: the
    URL each came from with its query, without userinfo or fragment, its status, and its `location`
    header as `shown_location` reads it, null when absent; `secret` masked in both."""
    shown = []
    for reply in replies:
        parsed = urlsplit(reply["final_url"])
        url = urlunsplit((parsed.scheme, parsed.hostname, parsed.path, parsed.query, ""))
        location = reply["headers"].get("location")
        if location is not None:
            location = shown_location(location, url)
        shown.append({"url": masked(url, secret), "status_code": reply["status"],
                      "location": masked(location, secret)})
    return shown


# The `error.details.failure` class each fault may yield (stdlib §nika:fetch, « Why a request
# failed »): the observed class, or a widening the law allows for a transport class (`tls` to
# `connect`, a transport class to `other`). A `transport` fault is a refused or reset connection.
FAILURE_CLASSES = {
    "none": {"status", "challenge"},
    "extraction": {"extract"},
    "transport": {"connect", "other"},
    "tls": {"tls", "connect", "other"},
    "redirect-limit": {"limit"},
    "body-limit": {"too_large"},
    "hop-refused": set(),
}

# The hosts a fixture's mock serves; a later hop elsewhere is outside every fixture's permits.
MOCK_HOSTS = {"example.test", "final.example.test"}


# The response headers that name a bot challenge, in the law's order, with the members of their
# value that do (stdlib §nika:fetch, `challenge`).
CHALLENGE_HEADERS = (("x-amzn-waf-action", ("challenge", "captcha")), ("cf-mitigated", ("challenge",)))


def challenge_named(final):
    """The bot challenge a final response names, as `error.challenge` shows it: `{header, value}`,
    the first header of the law's list whose value, split on commas and each member trimmed,
    holds one of its members compared without case, and that member, both lowercase. `None` when
    no header names one. The status never does: an empty 202 is an answer."""
    headers = {name.lower(): value for name, value in final["headers"].items()}
    for header, names in CHALLENGE_HEADERS:
        for member in headers.get(header, "").split(","):
            if member.strip().lower() in names:
                return {"header": header, "value": member.strip().lower()}
    return None


def http(given, observed):
    fields(given, {"method", "via", "response", "mode", "retry", "keyed", "fault",
                   "responses", "sibling"}, {"tls", "redirects", "secret", "sibling_mark"})
    choice(given["method"], {"GET", "HEAD", "POST"})
    choice(given["via"], {"workflow", "agent"})
    choice(given["mode"], {"raw", "jq"})
    integer(given["retry"]); require(given["retry"] <= 2, "unbounded retry fixture")
    boolean(given["keyed"]); boolean(given["sibling"])
    marked = given.get("sibling_mark", False)
    boolean(marked)
    require(given["sibling"] or not marked, "a sibling mark without a sibling")
    choice(given["fault"], {"none", "invalid-policy", "transport", "permission", "ssrf",
                            "tls", "redirect-limit", "body-limit", "extraction", "hop-refused"})
    keeps = given.get("redirects", False)
    boolean(keeps)
    secret = given.get("secret")
    require(secret is None or (type(secret) is str and secret and keeps),
            "a secret is a nonempty string, observed in the answers of a chain")
    policy = given["response"]
    headers_case = keeps and type(policy) is dict and policy.get("headers") is True
    if given["fault"] == "invalid-policy":
        require(not policy_valid(policy), "invalid-policy case contains a valid policy")
    else:
        require(policy is None or policy_valid(policy, headers_case), "invalid response policy")
    observes_tls = policy_valid(policy) and policy.get("tls") is True
    presented = None
    if "tls" in given:
        require(given["fault"] in {"none", "tls"}, "only an answer or a failed handshake has TLS facts")
        fields(given["tls"], {"version", "certificate"})
        choice(given["tls"]["version"], {"1.2", "1.3"})
        if given["tls"]["certificate"] is not None:
            presented = corpus_certificate(given["tls"]["certificate"])
        require(presented is not None or given["fault"] == "tls",
                "an https answer always has its server's certificate")
    else:
        require(not observes_tls, "a case that observes TLS names what the mock presents")
    replies = given["responses"]
    require(type(replies) is list and len(replies) <= 3, "invalid mock response sequence")
    if keeps:
        require(given["fault"] in {"none", "extraction", "hop-refused"},
                "the answers are observed where a response was received")
        require(all(reply.get("final_url") is not None for reply in replies),
                "every answer of an observed chain has its own URL")
    for response in replies:
        fields(response, {"status", "final_url", "body", "headers"})
        integer(response["status"]); require(200 <= response["status"] <= 999, "no final HTTP status")
        route(response["final_url"])
        require(type(response["body"]) is str, "mock body must be text")
        require(type(response["headers"]) is dict and all(type(k) is str and type(v) is str
                for k, v in response["headers"].items()), "invalid mock headers")
    require(all(300 <= response["status"] <= 399 for response in replies[:-1]),
            "only redirect responses precede the final response")
    refused_host = None
    if given["fault"] == "hop-refused":
        require(keeps and replies and 300 <= replies[-1]["status"] <= 399,
                "a refused later hop follows the redirects the chain keeps")
        refused_host = urlsplit(replies[-1]["headers"].get("location", "")).hostname
        require(refused_host is not None and refused_host not in MOCK_HOSTS,
                "the last redirect leads to a host outside the fixture's permits")
    fields(observed, {"outcome", "requests", "attempts", "output", "error", "sibling"})
    choice(observed["outcome"], {"success", "failure", "refused"})
    integer(observed["requests"])
    if observed["attempts"] is not None:
        integer(observed["attempts"])
    choice(observed["sibling"], {"retained", "quarantined", "kept", "not-requested"})
    if not given["sibling"]:
        require(observed["sibling"] == "not-requested", "sibling assertion without a sibling")
    fault = given["fault"]
    if fault in {"invalid-policy", "permission", "ssrf"}:
        require(not replies and observed["requests"] == 0, "pre-transport refusal sends no request")
        require(observed["outcome"] == "refused" and observed["attempts"] is None,
                "pre-transport refusal makes no invocation-attempt assertion")
    else:
        require(observed["requests"] == (len(replies) or 1) and observed["attempts"] == 1,
                "these bounded cases observe one attempt and every mock transport request")
    if fault in {"none", "extraction", "hop-refused"}:
        require(bool(replies), "status case needs a received response")
    else:
        require(not replies, "fault case must not fabricate a received status")
    final = replies[-1] if replies else None
    accepted = final is not None and ((200 <= final["status"] <= 299) if policy is None
                                     else accepts(policy["accept"], final["status"]))
    named = challenge_named(final) if fault == "none" else None
    challenged = named is not None and accepted and policy is None
    require(fault != "extraction" or policy is not None or challenge_named(final) is None,
            "an answer that names a bot challenge is the challenge class, never an extraction")
    success = fault == "none" and accepted and not challenged
    require(not (success and headers_case), "a chain that succeeds with its headers is not observed here")
    if success:
        require(given["mode"] == "raw", "successful extraction is raw in this contract version")
        require(observed["outcome"] == "success" and observed["error"] is None,
                "accepted status is success, never a recovered error")
        if policy is None and not keeps:
            require(observed["output"] == final["body"], "legacy raw body shape changed")
        else:
            fields(observed["output"], {"status_code", "url", "body"} | ({"tls"} if observes_tls else set())
                   | ({"hops"} if keeps else set()))
            if keeps:
                require(observed["output"]["hops"] == answers(replies, secret),
                        "every answer of the chain, in order, as received")
            if observes_tls:
                require(observed["output"]["tls"] == {"version": given["tls"]["version"],
                                                      "certificate": presented},
                        "the version negotiated and the certificate presented, as the corpus reads it")
            require(observed["output"]["status_code"] == final["status"], "wrong observed status")
            require(type(observed["output"]["status_code"]) is int, "status must be an integer")
            require(observed["output"]["url"] == route(final["final_url"]),
                    "unknown or final route was replaced or disclosed")
            require(given["mode"] == "raw", "successful jq extraction needs a separate contract extension")
            require(observed["output"]["body"] == final["body"], "wrong extracted body")
        if given["sibling"]:
            require(observed["sibling"] == "retained", "successful sibling was quarantined")
    else:
        require(observed["outcome"] != "success" and observed["output"] is None,
                "failure cannot become an observation")
        if fault not in {"invalid-policy", "permission", "ssrf"}:
            require(observed["outcome"] == "failure", "received failure is not a pre-transport refusal")
        failed_handshake = observes_tls and fault == "tls"
        fields(observed["error"], {"code", "status_code", "accepted", "transient", "failure"}
               | ({"certificate"} if failed_handshake else set())
               | ({"challenge"} if named else set())
               | ({"redirects"} if keeps else set()))
        if keeps:
            kept = answers(replies, secret)
            if refused_host is not None:
                kept[-1]["location"] = refused_host
            require(observed["error"]["redirects"] == {"hops": kept},
                    "a failure after an answer keeps every answer received, with no stopped")
        if failed_handshake:
            require(observed["error"]["certificate"] == presented,
                    "the certificate of the failed handshake, or null when none was received")
            require(observed["error"]["failure"] == "tls",
                    "the certificate is reported with the tls class, never with a widened one")
        failure = observed["error"]["failure"]
        if fault in {"invalid-policy", "permission", "ssrf"}:
            require(failure is None, "a security or policy refusal carries no failure class")
        else:
            allowed = FAILURE_CLASSES[fault]
            require(failure is None or failure in allowed,
                    f"failure class {failure!r} is not one this fault can yield ({sorted(allowed)})")
        codes = {"none": "NIKA-BUILTIN-FETCH-001", "extraction": "NIKA-BUILTIN-FETCH-001",
                 "hop-refused": "NIKA-SEC-004"}
        require(observed["error"]["code"] == codes.get(fault),
                "received status, extraction and refused-hop failures keep their diagnostic")
        answered = final if fault != "hop-refused" else None
        require(observed["error"]["status_code"] == (answered["status"] if answered else None),
                "missing received status or fabricated transport status")
        expected_accept = (policy["accept"] if policy_valid(policy, headers_case) and answered
                           else None)
        require(observed["error"]["accepted"] == expected_accept, "wrong accepted-status evidence")
        transient = observed["error"]["transient"]
        require(transient is None or type(transient) is bool, "invalid transient observation")
        if given["method"] == "POST" and not given["keyed"]:
            require((transient is None or transient is False) and given["retry"] == 0,
                    "keyless effects cannot be blindly retried")
        elif fault == "none" and final is not None and final["status"] >= 400 and not named:
            status_transient = final["status"] >= 500 or final["status"] in {408, 429}
            require(transient is None or transient is status_transient,
                    "status transient assertion contradicts the normative table")
        elif fault in {"redirect-limit", "hop-refused"}:
            require(transient is not True, "a redirect limit and a security refusal are not transient")
        if named:
            require(observed["error"]["challenge"] == named,
                    "the header that names the challenge and the member that matched, lowercase")
            require(transient is not True, "an answer that names a bot challenge is not transient")
        if challenged:
            require(failure == "challenge",
                    "an answer the absent policy accepts that names a bot challenge is the challenge class")
        else:
            require(failure != "challenge",
                    "the challenge class needs an answer the absent policy accepts that names a bot challenge")
        if given["sibling"]:
            # A sibling marked `keep_on_failure: true` is the run's report: it stays in place
            # (stdlib §nika:write); an unmarked one is quarantined.
            require(observed["sibling"] == ("kept" if marked else "quarantined"),
                    "unhandled failure quarantines an unmarked sibling and keeps a marked one")
    if fault == "extraction":
        require(given["mode"] == "jq" and accepted, "extraction pair needs an accepted status")


def compose(given, observed):
    fields(given, {"case", "child"})
    choice(given["case"], {"pure", "core-invalid", "missing-child", "effectful", "secret-flow", "capability-escape"})
    require(given["child"] == ("absent-child.nika" if given["case"] == "missing-child" else None),
            "unexpected child fixture")
    fields(observed, {"valid", "child_reads", "draft_effects", "secret_findings", "capability_escapes",
                      "certificate", "saved_check"})
    boolean(observed["valid"]); boolean(observed["certificate"])
    integer(observed["child_reads"]); integer(observed["draft_effects"])
    choice(observed["secret_findings"], {"zero", "positive"})
    choice(observed["capability_escapes"], {"zero", "positive"})
    choice(observed["saved_check"], {"not-requested", "NIKA-COMP-001"})
    require(observed["valid"] == (given["case"] != "core-invalid"), "valid means parsing and Core only")
    require(observed["child_reads"] == observed["draft_effects"] == 0,
            "self-check neither resolves children nor executes drafts")
    require(observed["secret_findings"] == ("positive" if given["case"] == "secret-flow" else "zero"),
            "secret report must remain separate from valid")
    require(observed["capability_escapes"] == ("positive" if given["case"] == "capability-escape" else "zero"),
            "capability report must remain separate from valid")
    require(observed["certificate"], "certificate summary must be observed")
    require(observed["saved_check"] == ("NIKA-COMP-001" if given["case"] == "missing-child" else "not-requested"),
            "in-memory and file-aware doors must remain distinct")


def export(given, observed):
    fields(given, {"case", "secret", "public_sentinel"})
    choice(given["case"], {"derived", "identity", "direct"})
    require(given["secret"] == "synthetic-conformance-secret-7f29", "only the declared synthetic secret is allowed")
    require(given["public_sentinel"] == "public-control", "missing public control")
    fields(observed, {"allowed_outcomes", "derived_value", "secret_occurrences", "surfaces", "public_sentinel", "refusal_code"})
    require(observed["allowed_outcomes"] == (["delivered"] if given["case"] == "derived" else ["refused"] if given["case"] == "direct" else ["redacted", "refused"]),
            "derived value must cross; the secret's identity must not")
    require(observed["derived_value"] is (True if given["case"] == "derived" else None),
            "the derived export is the JSON boolean, not a string")
    require(type(observed["secret_occurrences"]) is int and observed["secret_occurrences"] == 0,
            "secret bytes are forbidden")
    require(observed["surfaces"] == SURFACES, "every named export surface must be observed")
    require(observed["public_sentinel"] == given["public_sentinel"], "masking may not erase the public control")
    require(observed["refusal_code"] == ("NIKA-SEC-007" if given["case"] == "direct" else None),
            "direct secret export keeps its check refusal")


def read_grant(path):
    """`permits.fs.read` of a consent input: one SPDX comment line, then JSON."""
    first, _, body = path.read_text(encoding="utf-8").partition("\n")
    require(first.startswith(SPDX_TAG), "consent input lacks its SPDX line")
    try:
        workflow = json.loads(body, object_pairs_hook=unique_pairs)
    except ValueError:
        raise ValueError("a consent input is JSON after its SPDX line") from None
    permits = workflow.get("permits") if type(workflow) is dict else None
    fs = permits.get("fs") if type(permits) is dict else None
    return fs.get("read") if type(fs) is dict else None


def sibling_mark(path):
    """Whether the sibling write of an HTTP input is marked `keep_on_failure: true`: one SPDX
    comment line, then JSON, whose `sibling` task invokes `nika:write`."""
    first, _, body = path.read_text(encoding="utf-8").partition("\n")
    require(first.startswith(SPDX_TAG), "http input lacks its SPDX line")
    try:
        workflow = json.loads(body, object_pairs_hook=unique_pairs)
    except ValueError:
        raise ValueError("an http input is JSON after its SPDX line") from None
    tasks = workflow.get("tasks") if type(workflow) is dict else None
    task = tasks.get("sibling") if type(tasks) is dict else None
    invoke = task.get("invoke") if type(task) is dict else None
    require(type(invoke) is dict and invoke.get("tool") == "nika:write",
            "a sibling case's input has no sibling nika:write task")
    args = invoke.get("args")
    return type(args) is dict and args.get("keep_on_failure") is True


def validate(directory: Path, claim: str) -> str:
    """Validate the entire new contract, then return its missing adapter capability.

    Does not validate Nika Core or assert an engine result. A caller must report
    UNSUPPORTED, never AGREE, until a command adapter observes this contract.
    """
    require(not directory.is_symlink(), "symlink fixture directory")
    # The caller selects the fixture root; canonicalize its deployment ancestors.
    # Every path below this admitted root is checked before its contents are read.
    directory = directory.resolve(strict=True)
    require(directory.is_dir(), "fixture root is not a directory")
    require(claim in DOORS, "unknown observation door")
    fixture_file(directory, claim)
    document = load(directory / claim)
    fields(document, {"contract_version", "law", "input", "given", "observations"}, {"note"})
    require(type(document["contract_version"]) is int and document["contract_version"] == 1,
            "unsupported observation contract version")
    capability = DOORS[claim]
    require(document["law"] == LAWS[capability], "missing or unknown owning law")
    if "note" in document:
        text(document["note"])
    expected_input = "draft.nika" if claim == "expected-compose.json" else "input.nika"
    require(document["input"] == expected_input, "wrong input for this door")
    fixture_file(directory, document["input"])
    require(not (directory / "run.json").exists(), "an observation fixture cannot also request a run")
    handlers = {"expected-approval.json": approval, "expected-consent.json": consent,
                "expected-http.json": http, "expected-compose.json": compose,
                "expected-export.json": export}
    handlers[claim](document["given"], document["observations"])
    if claim == "expected-consent.json":
        require(read_grant(directory / "input.nika")
                == READ_REACH[document["given"].get("reach", "data")],
                "the input's read grant is not the reach the case names")
        if document["given"]["tested"]["workflow"] == "changed.nika":
            fixture_file(directory, "changed.nika")
            require((directory / "changed.nika").read_bytes() != (directory / "input.nika").read_bytes(),
                    "changed-workflow premise is false")
        else:
            require(not (directory / "changed.nika").exists(), "orphan changed workflow")
    if claim == "expected-http.json" and document["given"]["sibling"]:
        require(sibling_mark(directory / "input.nika") is document["given"].get("sibling_mark", False),
                "the sibling's keep_on_failure in the input is not the mark the case names")
    if claim == "expected-compose.json" and document["given"]["case"] == "missing-child":
        require(not (directory / "absent-child.nika").exists(), "missing-child premise is false")
    return capability
