# SPDX-License-Identifier: Apache-2.0
"""Independent static oracle for the stdlib single-fetch observation policy."""


def _expression(value):
    return isinstance(value, str) and "${{" in value


def findings(response):
    """Validate all known parts; no unresolved value becomes an accepted status.

    The shape is closed: `accept` (required) and `headers` (an optional boolean,
    absent meaning false). A templated `accept` never hides a literal `headers`
    beside it."""
    if _expression(response):
        return []
    if not isinstance(response, dict):
        return ["response: must be an object with an accept array"]
    unknown = [key for key in response if key not in ("accept", "headers")]
    if unknown:
        return [f"response.{unknown[0]}: unknown field"]
    if "accept" not in response:
        return ["response.accept: required"]
    errors = []
    if "headers" in response:
        headers = response["headers"]
        if not _expression(headers) and type(headers) is not bool:
            errors.append("response.headers: expected a boolean")
    accepted = response["accept"]
    if _expression(accepted):
        return errors
    if not isinstance(accepted, list) or not 1 <= len(accepted) <= 16:
        return errors + ["response.accept: expected 1..16 distinct integer statuses"]
    seen = set()
    for index, status in enumerate(accepted):
        if _expression(status):
            continue
        if type(status) is not int or not 200 <= status <= 599:
            errors.append(f"response.accept[{index}]: expected integer 200..599")
        elif status in seen:
            errors.append(f"response.accept[{index}]: duplicate status")
        else:
            seen.add(status)
    return errors
