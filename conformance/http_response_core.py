# SPDX-License-Identifier: Apache-2.0
"""Independent static oracle for the stdlib single-fetch observation policy."""

# The four classes `accept` may name (stdlib §nika:fetch, « Accepted classes »). `1xx` is not one:
# an interim answer precedes the final one, the only answer `accept` is compared with.
CLASSES = ("2xx", "3xx", "4xx", "5xx")
SWITCHES = ("headers", "tls")


def _expression(value):
    return isinstance(value, str) and "${{" in value


def accepts(accepted, status):
    """True when a resolved, valid `accept` list accepts this final status. A status outside
    100..599 is invalid, and is processed as a 5xx (RFC 9110 §15)."""
    hundred = status // 100 if 100 <= status <= 599 else 5
    return status in accepted or f"{hundred}xx" in accepted


def _entry_errors(accepted):
    """One finding per literal entry at fault. `accept` is a set: an entry written twice is a
    fault, and so is a status that a class listed anywhere beside it already covers."""
    errors = []
    seen = set()
    for index, entry in enumerate(accepted):
        if _expression(entry):
            continue
        place = f"response.accept[{index}]"
        if type(entry) is str:
            if entry == "1xx":
                errors.append(f"{place}: 1xx is never a final answer")
                continue
            if entry not in CLASSES:
                errors.append(f"{place}: expected one of {', '.join(CLASSES)}, or an integer")
                continue
        elif type(entry) is not int or not 200 <= entry <= 599:
            errors.append(f"{place}: expected integer 200..599 or a class such as \"4xx\"")
            continue
        elif f"{entry // 100}xx" in accepted:
            errors.append(f"{place}: {entry // 100}xx already accepts {entry}")
        if entry in seen:
            errors.append(f"{place}: duplicate entry")
        seen.add(entry)
    return errors


def findings(response):
    """Validate all known parts; no unresolved value becomes an accepted status.

    The shape is closed: `accept` (required), `headers` and `tls` (optional booleans,
    absent meaning false). A templated `accept` never hides a literal switch beside it."""
    if _expression(response):
        return []
    if not isinstance(response, dict):
        return ["response: must be an object with an accept array"]
    unknown = [key for key in response if key not in ("accept", *SWITCHES)]
    if unknown:
        return [f"response.{unknown[0]}: unknown field"]
    if "accept" not in response:
        return ["response.accept: required"]
    errors = [f"response.{key}: expected a boolean" for key in SWITCHES
              if key in response and not _expression(response[key])
              and type(response[key]) is not bool]
    accepted = response["accept"]
    if _expression(accepted):
        return errors
    if not isinstance(accepted, list) or not 1 <= len(accepted) <= 16:
        return errors + ["response.accept: expected 1..16 distinct statuses or classes"]
    return errors + _entry_errors(accepted)
