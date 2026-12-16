# SPDX-License-Identifier: Apache-2.0
"""Independent static oracle for the access selection (01 §run · `run.access` ·
`run.reasoning` · §A task's own route).

The closed shape is the schema's (`$defs/accessSelection` · `$defs/reasoningSelection`,
one shape for the run and for an `infer:` or `agent:` task), the protocol fixed beside a
choice included. Two things need the whole document, and live here:

- which selection serves a task. A task's `access:` takes the place of `run.access`
  whole: a key it leaves out is absent, never read from the run's. Its `reasoning:`
  replaces `run.reasoning` the same way, and a task with its own `access:` and no
  `reasoning:` asks for no effort, since the run's is another route's native value.
- which routes `via:` names. A literal names one. One `${{ inputs.<name> }}` names every
  member of the closed choice its input declares, and check judges each member as if it
  were written there. The input always has a value: it is `required: true`, or it
  carries a `default:`. An input without a closed choice, a member that is not a route
  id, or an optional input without a default is NIKA-PARSE · validation_error; an input
  the file does not declare keeps NIKA-VAR-001, the code of every unresolved reference
  (04 §Resolution order).
- which routes a task can take in order: the selection that serves it, then each
  alternative of its `fallback:` list (01 §run · Declared alternatives). An alternative
  is a whole route: its omitted `model:` is the task's effective model, and its omitted
  `reasoning:` asks for no effort. Two routes of one list are equal when their route,
  protocol, model, profile, tier and effort are, read as written (a `profile:` without
  `protocol:` selects acp, and a `via:` that reads an input equals no literal). An
  alternative equal to the selection it follows, or to an earlier alternative, is
  NIKA-PARSE · validation_error: it would try the same route twice. Every alternative
  states the selection's protocol, a `profile:` reading acp: an alternative never turns
  an API call into an agent application's session, nor the reverse (NIKA-PARSE ·
  validation_error). The schema requires the selection's protocol beside a list.
"""

import re

MODEL_VERBS = ("infer", "agent")
# The line the schema draws for a literal `via`: ASCII kebab-case, nothing after it.
ROUTE_ID = re.compile(r"[a-z][a-z0-9-]*")
# The one expression `via` admits, drawn as the schema pattern draws it.
INPUT_REF = re.compile(
    r"\$\{\{[\t\n\f\r ]*inputs\.([A-Za-z_][A-Za-z0-9_]*)[\t\n\f\r ]*\}\}")


def _mapping(value):
    return value if isinstance(value, dict) else {}


def effective_access(doc, body):
    """The access selection that serves the `infer:` or `agent:` task `body`."""
    if "access" in body:
        return _mapping(body["access"])
    return _mapping(_mapping(doc.get("run")).get("access"))


def effective_effort(doc, body):
    """The native effort asked for the task, or None when it asks for none."""
    if "reasoning" in body:
        return _mapping(body["reasoning"]).get("effort")
    if "access" in body:
        return None
    return _mapping(_mapping(doc.get("run")).get("reasoning")).get("effort")


def input_of(via):
    """The input `via:` reads, or None when it is not exactly one `${{ inputs.<name> }}`."""
    match = INPUT_REF.fullmatch(via) if isinstance(via, str) else None
    return match.group(1) if match else None


def choice_of(doc, name):
    """The closed choice the input declares (`type: { enum: [...] }`), or None."""
    declared = _mapping(_mapping(doc.get("inputs")).get(name)).get("type")
    if isinstance(declared, dict) and set(declared) == {"enum"} \
            and isinstance(declared["enum"], list):
        return declared["enum"]
    return None


def always_has_a_value(doc, name):
    """The caller MUST supply the input, or the file carries its default. An absent
    `required:` reads false (01 §inputs), so it makes no promise of a value."""
    declared = _mapping(_mapping(doc.get("inputs")).get(name))
    return declared.get("required") is True or "default" in declared


def is_route_id(value):
    return isinstance(value, str) and ROUTE_ID.fullmatch(value) is not None


def route_ids(doc, access):
    """Every route the selection can take, as the file names them: the literal `via`,
    or each member of the choice its input declares. Empty when none is declared, or
    when the declaration is refused elsewhere."""
    via = access.get("via")
    if is_route_id(via):
        return [via]
    name = input_of(via)
    members = None if name is None else choice_of(doc, name)
    return [member for member in members or [] if is_route_id(member)]


def selections(doc):
    """Every declared access selection, with the place that declares it."""
    access = _mapping(doc.get("run")).get("access")
    if isinstance(access, dict):
        yield "run.access", access
    for tid, task in _mapping(doc.get("tasks")).items():
        for verb in MODEL_VERBS:
            own = _mapping(_mapping(task).get(verb)).get("access")
            if isinstance(own, dict):
                yield f"tasks.{tid}.{verb}.access", own


def alternatives(access):
    """The alternatives a selection declares, in order: its `fallback:` list, else none."""
    fallback = _mapping(access).get("fallback")
    return [alt for alt in fallback if isinstance(alt, dict)] if isinstance(fallback, list) else []


def task_model(doc, body):
    """The model a task names, else the workflow's default."""
    return body.get("model", doc.get("model"))


def route_list(doc, body):
    """Every route the `infer:` or `agent:` task `body` can take, in order, each with the
    model and the effort asked of it: the selection that serves it, then each alternative."""
    access = effective_access(doc, body)
    model = task_model(doc, body)
    return [(access, model, effective_effort(doc, body)),
            *((alt, alt.get("model", model), _mapping(alt.get("reasoning")).get("effort"))
              for alt in alternatives(access))]


def models_of(doc, body):
    """Every model a task can be served with, distinct, in the order of its routes."""
    seen = []
    for _, model, _ in route_list(doc, body):
        if model not in seen:
            seen.append(model)
    return seen


def protocol_of(access):
    """The protocol a route states: its `protocol:`, else acp when a `profile:` fixes it."""
    return access.get("protocol", "acp" if "profile" in access else None)


def _route(access, model, effort):
    """A route of a list, read as written: a profile without a protocol selects acp."""
    return (access.get("via"), protocol_of(access), model, access.get("profile"),
            access.get("service_tier"), effort)


def protocol_errors(doc):
    """One protocol across a list: every alternative states the selection's."""
    errs = []
    for where, access in selections(doc):
        stated = protocol_of(access)
        if stated not in ("api", "acp"):
            continue  # the schema refuses a list without its protocol
        for index, alt in enumerate(alternatives(access)):
            other = protocol_of(alt)
            if other in ("api", "acp") and other != stated:
                errs.append({"namespace": "NIKA-PARSE", "category": "validation_error",
                             "detail": f"{where}.fallback[{index}] · protocol {other} after a "
                                       f"selection over {stated} · every alternative states "
                                       "the selection's protocol: an alternative never turns an "
                                       "API call into an agent application's session, nor the "
                                       "reverse (01 §run)"})
    return errs


def _served(doc):
    """Each declared selection that declares alternatives, with the model and the effort of
    every model task it serves. A list no task uses is read with the workflow's model and
    the run's effort, so that its alternatives are still compared with each other."""
    run = _mapping(doc.get("run"))
    places = {}
    for tid, task in _mapping(doc.get("tasks")).items():
        for verb in MODEL_VERBS:
            body = _mapping(task).get(verb)
            if not isinstance(body, dict):
                continue
            where = f"tasks.{tid}.{verb}.access" if "access" in body else "run.access"
            access = effective_access(doc, body)
            if alternatives(access):
                places.setdefault(where, (access, []))[1].append(
                    (task_model(doc, body), effective_effort(doc, body)))
    access = _mapping(run.get("access"))
    if alternatives(access) and "run.access" not in places:
        places["run.access"] = (access, [(doc.get("model"),
                                          _mapping(run.get("reasoning")).get("effort"))])
    return places


def list_errors(doc):
    """What the schema cannot say of a `fallback:` list: no two of its routes are equal."""
    errs, seen_errs = [], set()
    for where, (access, uses) in _served(doc).items():
        for model, effort in uses:
            first = _route(access, model, effort)
            earlier = []
            for index, alt in enumerate(alternatives(access)):
                route = _route(alt, alt.get("model", model),
                               _mapping(alt.get("reasoning")).get("effort"))
                if route == first:
                    key = (where, index, "selection")
                    detail = (f"{where}.fallback[{index}] · equal to the selection it follows "
                              "(route, protocol, model, profile, tier and effort) · it would try "
                              "the same route twice · drop it, or change what it asks (01 §run)")
                elif route in earlier:
                    key = (where, index, "duplicate")
                    detail = (f"{where}.fallback[{index}] · equal to fallback"
                              f"[{earlier.index(route)}] (route, protocol, model, profile, tier "
                              "and effort) · a list names each route once (01 §run)")
                else:
                    earlier.append(route)
                    continue
                earlier.append(route)
                if key not in seen_errs:
                    seen_errs.add(key)
                    errs.append({"namespace": "NIKA-PARSE", "category": "validation_error",
                                 "detail": detail})
    return errs


def access_errors(doc):
    """What the schema cannot say of `via: ${{ inputs.<name> }}` and of a `fallback:` list
    (01 §run)."""
    if not isinstance(doc, dict):
        return []
    errs = protocol_errors(doc) + list_errors(doc)
    for where, access in selections(doc):
        name = input_of(access.get("via"))
        if name is None:
            continue
        if name not in _mapping(doc.get("inputs")):
            # A task body's references are resolved with the rest of the task.
            if where == "run.access":
                errs.append({"code": "NIKA-VAR-001", "category": "variable_error",
                             "detail": f"{where}.via · inputs.{name} is not declared"})
            continue
        members = choice_of(doc, name)
        if members is None:
            errs.append({"namespace": "NIKA-PARSE", "category": "validation_error",
                         "detail": f"{where}.via · inputs.{name} declares no closed choice · "
                                   "the file names every route a run can take: declare "
                                   "type: { enum: [...] } with the route ids (01 §run)"})
            continue
        if not always_has_a_value(doc, name):
            errs.append({"namespace": "NIKA-PARSE", "category": "validation_error",
                         "detail": f"{where}.via · inputs.{name} is optional and has no "
                                   "default, so a run could have no route · add a default:, "
                                   "or required: true (01 §run)"})
        for member in members:
            if not is_route_id(member):
                errs.append({"namespace": "NIKA-PARSE", "category": "validation_error",
                             "detail": f"{where}.via · inputs.{name} offers {member!r}, which "
                                       "is not a route id · a route id is ASCII kebab-case "
                                       "(^[a-z][a-z0-9-]*$ · 01 §run)"})
    return errs
