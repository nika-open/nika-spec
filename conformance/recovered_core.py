# SPDX-License-Identifier: Apache-2.0
"""How a workflow reads why something failed, once `on_error:` repaired it.

Two reads, one error.

- **`error`** (05 §The error a recovery reads): the local of `on_error.recover:`.
  It is read nowhere but inside the recovery of the task that failed, through a
  closed set of members (`NIKA-VAR-001` otherwise). Below `error.details` a read is
  total: what the error does not say reads `null`, so a recovery never fails
  because an error had less to say.
- **`tasks.<id>.items`** (03 §Each item beside its result): the rows of a
  `for_each` task, `{item, output, error}` at the position of `.output`. A task
  that is no fan has none (`NIKA-VAR-001`); a path its shape excludes is
  `NIKA-VAR-003`. A binding the author named `items` keeps its meaning.

An error's text has more doors than these two: `tasks.<id>.error`, a `group` record
and a child's output reach it as well, and it is untrusted through each (10 §An
error's text is untrusted). `reads_error_text` and `record_reads` tell the trifecta
judge what a read can carry, `beyond_code` tells the state-folder judge. A projection
is written as a name, so that they can: one an expression computes is `NIKA-VAR-020`
(04). `view`, `read` and `rows` are the values the reads give.
"""
from __future__ import annotations

import ast

from interpolation_core import _close_island

MEMBERS = ("code", "category", "message", "details", "transient")
# What an engine chooses from closed sets. The two others may repeat text a
# server, a tool, a program or a model wrote: 10 labels them untrusted.
ENGINE_WORDS = frozenset({"code", "category", "transient"})
ROW = ("item", "output", "error")
# What the engine observed of a settle: words from closed lists and readings of its
# clock. A read of one carries no label (10).
OBSERVED = ("status", "cause", "duration_ms", "started_at", "ended_at")
# The most UTF-8 bytes an error's `message` holds, the cut mark included (05 §Fields).
MESSAGE_MAX = 4096
CUT_MARK = "…"
COMPUTED = object()  # a step an expression names, known only at run


def _islands(text: str):
    """The body of every unescaped island, a quoted `}}` never closing one."""
    cursor = 0
    while (start := text.find("${{", cursor)) >= 0:
        if start and text[start - 1] == "\\":
            cursor = start + 3
            continue
        end = _close_island(text, start + 3)
        if end is None:
            return  # NIKA-VAR-008 owns an unclosed island
        yield text[start + 3:end - 2]
        cursor = end


def _strings(value, path=""):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from _strings(child, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _strings(child, f"{path}[{index}]")


def _step(tokens, at):
    """The step of `[ … ]` opened at `at`, and the index after it: a literal
    name or position, `COMPUTED` for any other expression, None when unclosed."""
    depth = 0
    for end in range(at, len(tokens)):
        depth += {"[": 1, "]": -1}.get(tokens[end][1], 0) if tokens[end][0] == "op" else 0
        if depth == 0:
            break
    else:
        return None, at
    kind, value = tokens[at + 1]
    if end == at + 2 and kind == "string":
        return ast.literal_eval(value), end + 1
    if end == at + 2 and kind == "int":
        return int(value), end + 1
    return COMPUTED, end + 1


def paths(body: str, root: str = "error") -> list[tuple]:
    """Every read rooted at `root` in one expression body, as its path.

    `with.error` and `tasks.a.error` are members of something else, and a quoted
    string is data: neither is the local `error`. Parentheses change nothing.
    """
    from deep_static import CelError, _tokenize

    try:
        tokens = _tokenize(body.strip())
    except CelError:
        return []  # NIKA-VAR-005 owns a body outside the grammar
    found = []
    for index, token in enumerate(tokens):
        if token != ("ident", root) or (index and tokens[index - 1][1] == "."):
            continue
        left, right, path = index, index + 1, []
        while True:
            value = tokens[right][1]
            if value == "." and tokens[right + 1][0] == "ident" and tokens[right + 2][1] != "(":
                path.append(tokens[right + 1][1])
                right += 2
            elif value == "[" and tokens[right][0] == "op":
                step, after = _step(tokens, right)
                if after == right:
                    break
                path.append(step)
                right = after
            elif (value == ")" and left and tokens[left - 1][1] == "("
                  and not (left > 1 and tokens[left - 2][0] == "ident" and tokens[left - 2][1] != "in")):
                left, right = left - 1, right + 1
            else:
                break
        found.append(tuple(path))
    return found


def recovered_value(task):
    on_error = task.get("on_error") if isinstance(task, dict) else None
    return on_error.get("recover") if isinstance(on_error, dict) else None


def _reads(value):
    return [path for _, text in _strings(value) for body in _islands(text) for path in paths(body)]


def surfaces(doc):
    """(where, value) of each place whose islands are evaluated: the default model, the
    `outputs:` values, every field of a task. A `const:` is a value, never a template."""
    if not isinstance(doc, dict):
        return
    yield "model", doc.get("model")
    outputs = doc.get("outputs")
    for name, entry in outputs.items() if isinstance(outputs, dict) else []:
        yield f"outputs.{name}", entry.get("value") if isinstance(entry, dict) else entry
    tasks = doc.get("tasks")
    for tid, task in tasks.items() if isinstance(tasks, dict) else []:
        for field, value in task.items() if isinstance(task, dict) else []:
            yield f"tasks.{tid}.{field}", value


def reads_error_text(task) -> bool:
    """The task's `recover:` reads the error's message, its details, or the whole
    error: text a remote party or a model may have written (10)."""
    return any(not path or path[0] not in ENGINE_WORDS for path in _reads(recovered_value(task)))


def fans(doc) -> dict:
    """The tasks whose `.items` is the fan's rows: each `for_each` task that
    declares no `extract:` binding of that name."""
    tasks = doc.get("tasks") if isinstance(doc, dict) else None
    return {tid: task for tid, task in (tasks.items() if isinstance(tasks, dict) else [])
            if isinstance(task, dict) and "for_each" in task and not _binds_items(task)}


def _binds_items(task) -> bool:
    return isinstance(task.get("extract"), dict) and "items" in task["extract"]


def row_reads(body: str) -> list[tuple]:
    """Every `tasks.<id>.items…` read of the body, as (id, the path below `items`)."""
    return [(path[0], path[2:]) for path in paths(body, "tasks")
            if len(path) > 1 and path[1] == "items"]


def carries_item(path: tuple) -> bool:
    """The read may return an element of the collection."""
    return len(path) < 2 or path[1] not in ("output", "error")


def carries_error_text(path: tuple) -> bool:
    """The read may return an error's message or details."""
    if len(path) < 2 or path[1] not in ROW:
        return True
    return path[1] == "error" and (len(path) < 3 or path[2] not in ENGINE_WORDS)


def parses(body: str) -> bool:
    """The body is in the grammar's tokens, so `paths` sees every read it makes."""
    from deep_static import CelError, _tokenize

    try:
        _tokenize(body.strip())
    except CelError:
        return False
    return True


def _text(member: tuple) -> bool:
    """A read below `error` returns its text: anything but an engine word."""
    return len(member) < 1 or member[0] not in ENGINE_WORDS


def record_reads(body: str, fan_ids) -> list[tuple[str, str]]:
    """What each read of a settled record may carry, as (what, name): `output` and
    `error text` of a task, `item` of a fan's rows, and `group output` and
    `group error text` of the members of a group. A read carries what it can
    return and nothing else: an error's code, category and transient, and what
    the engine observed of a settle, carry no label, the task's output label
    included (10). A read whose shape no name proves carries all it might."""
    out = []
    for path in paths(body, "tasks"):
        if not path or not isinstance(path[0], str):
            continue  # names no task: NIKA-VAR-020
        tid, rest = path[0], path[1:]
        if not rest or not isinstance(rest[0], str):
            out.extend([("output", tid), ("error text", tid)])  # the record, or a field no name says
        elif rest[0] == "error":
            if _text(rest[1:]):
                out.append(("error text", tid))
        elif rest[0] in OBSERVED:
            continue  # the engine's words and clock
        elif rest[0] == "items" and tid in fan_ids:
            member = rest[1:]
            if carries_item(member):
                out.append(("item", tid))
            if carries_error_text(member):
                out.append(("row error text", tid))
            if len(member) < 2 or member[1] not in ("item", "error"):
                out.append(("output", tid))
        else:
            out.append(("output", tid))
    for path in paths(body, "group"):
        if path and not isinstance(path[0], str):
            out.extend([("group output", "*"), ("group error text", "*")])  # NIKA-DAG-008 · any group
        elif path:
            member = path[2:]
            if not member or member[0] not in ("id", "error", *OBSERVED):
                out.append(("group output", path[0]))
            if (not member or member[0] not in ("id", "status", "output", "duration_ms", "error")
                    or member[0] == "error" and (len(member) < 2 or member[1] not in ENGINE_WORDS)):
                out.append(("group error text", path[0]))
    return out


def beyond_code(body: str, fan_ids) -> bool:
    """The body may read an error other than its code (10 §The state folder), through any
    door: the local `error`, a record's, a row's, or a `group` fold's, whose records hold
    whole errors. A read whose shape does not prove it narrow counts as one."""
    def record(path):
        if len(path) < 2 or not all(isinstance(step, str) for step in path[:2]):
            return True
        if path[1] == "items" and path[0] in fan_ids:
            return path[3:4] not in (("item",), ("output",)) and path[3:] != ("error", "code")
        return path[1] == "error" and path[2:3] != ("code",)

    def fold(path):
        return (path[2:3] not in (("id",), ("status",), ("output",), ("duration_ms",))
                and path[2:4] != ("error", "code"))

    return (any(path != ("code",) for path in paths(body))
            or any(map(record, paths(body, "tasks"))) or any(map(fold, paths(body, "group"))))


def _member_fault(path: tuple) -> str | None:
    if not path:
        return None  # the whole error: the object of its five members
    head = path[0]
    if head not in MEMBERS:
        name = f"`error.{head}`" if isinstance(head, str) else "a member no literal names"
        return f"{name} is not a member of `error` · the closed set is {' · '.join(MEMBERS)}"
    if len(path) > 1 and head != "details":
        return f"`error.{head}` is a {'boolean' if head == 'transient' else 'string'}, nothing lies below it"
    return None


def recover_error_findings(doc) -> list[str]:
    """Why the document's reads of `error` are refused (05 §The error a recovery reads)."""
    out = []
    for where, value in surfaces(doc):
        if where.startswith("tasks.") and where.endswith(".on_error"):
            for path in _reads(recovered_value({"on_error": value})):
                if fault := _member_fault(path):
                    out.append(f"{where}.recover · {fault}")
            continue
        for path, text in _strings(value, where):
            if any(paths(body) for body in _islands(text)):
                out.append(f"{path} reads `error` outside `on_error.recover:` · only the recovery of "
                           "the task that failed reads it · a task on its `failure` edge binds "
                           "`tasks.<id>.error` in `with:`")
    return out


def computed_projection_findings(doc) -> list[str]:
    """Reads of a record whose task or projection an expression computes (04)."""
    out = []
    for where, value in surfaces(doc):
        for path, text in _strings(value, where):
            for body in _islands(text):
                for read_ in paths(body, "tasks"):
                    if any(not isinstance(step, str) for step in read_[:2]):
                        out.append(f"{path} computes the {'task' if not isinstance(read_[0], str) else 'projection'} "
                                   "it reads · a task and its projection are written as names, so that the edge "
                                   "and what crosses it are read in the file")
    return out


def _row_fault(path: tuple) -> str | None:
    """Why a path below `tasks.<id>.items` can name nothing, or None."""
    if not path:
        return None
    if isinstance(path[0], str):
        return f"`.items` is a list of rows, it has no member `{path[0]}` (write `.items[0].{path[0]}`)"
    if len(path) < 2 or path[1] is COMPUTED:
        return None
    if path[1] not in ROW:
        return f"a row has no `{path[1]}` · its members are {' · '.join(ROW)}"
    return _member_fault(path[2:]) if path[1] == "error" and path[2:3] != (COMPUTED,) else None


def fan_items_findings(doc) -> list[tuple[str, str]]:
    """(code, why) for each `tasks.<id>.items` read the document's own text refutes."""
    tasks = doc.get("tasks") if isinstance(doc, dict) else None
    if not isinstance(tasks, dict):
        return []
    rows_of, out = fans(doc), []
    for where, text in [found for at, value in surfaces(doc) for found in _strings(value, at)]:
        for body in _islands(text):
            for tid, path in row_reads(body):
                task = tasks.get(tid)
                if not isinstance(task, dict) or _binds_items(task):
                    continue  # an unknown task is NIKA-DAG-002's · a binding is the author's
                if tid not in rows_of:
                    out.append(("NIKA-VAR-001", f"{where} reads tasks.{tid}.items, but `{tid}` is no "
                                                "`for_each` task and declares no binding of that name"))
                elif fault := _row_fault(path):
                    out.append(("NIKA-VAR-003", f"{where} · tasks.{tid}.items · {fault}"))
    return out


def _shape_holds(task, value) -> tuple[str, bool] | None:
    """(the contract's spelling, whether `value` fits it), or None where the task
    declares no shape this judge reads (a malformed one is another law's)."""
    from jsonschema import Draft202012Validator
    from jsonschema.exceptions import SchemaError

    from classify_core import offered_keys, output_schema
    from type_core import TypeError_, fits, parse_type

    if "returns" in task:
        try:
            return "returns:", fits(value, parse_type(task["returns"], set(), "returns"), {})
        except TypeError_:
            return None
    for verb in ("infer", "agent"):
        body = task.get(verb)
        if not isinstance(body, dict) or "images" in body:
            continue  # `images:` wraps the message: the run judges that one
        name = "classify" if isinstance(body.get("classify"), dict) else "schema"
        schema = (_stand_in(body["classify"], output_schema, offered_keys) if name == "classify"
                  else body.get("schema"))
        if isinstance(schema, dict):
            try:
                Draft202012Validator.check_schema(schema)
                return f"{name}:", Draft202012Validator(schema).is_valid(value)
            except (SchemaError, LookupError):
                return None
    return None


def _stand_in(classify, output_schema, offered_keys) -> dict:
    """The shape a stand-in for a classification has (09 · 02 §Classification): its whole
    answer, `choice` one of the offered keys, `probabilities` null or each offered key
    mapped to a number in [0, 1], `confidence` null or such a number, all three present.
    Where the options render at run, the keys are judged then."""
    unit = {"type": "number", "minimum": 0, "maximum": 1}
    schema = output_schema(classify)
    schema["required"] = ["choice", "probabilities", "confidence"]
    schema["properties"]["confidence"] = {"type": ["number", "null"], "minimum": 0, "maximum": 1}
    keys = offered_keys(classify)
    if keys is not None:
        schema["properties"]["choice"] = {"type": "string", "enum": keys}
        schema["properties"]["probabilities"] = {
            "type": ["object", "null"], "additionalProperties": False, "required": keys,
            "properties": {key: unit for key in keys}}
    return schema


def recovered_shape_findings(doc) -> list[str]:
    """Each literal `recover:` that is neither `null` nor of the shape its task declares
    (09 §A recovered value). A value that holds an island is judged once rendered."""
    tasks = doc.get("tasks") if isinstance(doc, dict) else None
    out = []
    for tid, task in tasks.items() if isinstance(tasks, dict) else []:
        value = recovered_value(task)
        if value is None or any(True for _, text in _strings(value) for _ in _islands(text)):
            continue
        held = _shape_holds(task, value)
        if held and not held[1]:
            out.append(f"tasks.{tid}.on_error.recover does not fit the task's `{held[0]}` and is not null · "
                       "a reader of the output would be promised a shape it does not have")
    return out


def recovered_errors(doc) -> list[dict]:
    return [{"code": "NIKA-VAR-001", "category": "variable_error",
             "detail": f"{why} (05 §The error a recovery reads)"}
            for why in recover_error_findings(doc)] + [
            {"code": "NIKA-VAR-020", "category": "validation_error",
             "detail": f"{why} (04 §The reference boundary)"}
            for why in computed_projection_findings(doc)] + [
            {"code": "NIKA-TYPE-101", "category": "validation_error",
             "detail": f"{why} (09 §Typed value edges)"}
            for why in recovered_shape_findings(doc)] + [
            {"code": code, "category": "variable_error" if code == "NIKA-VAR-001" else "validation_error",
             "detail": f"{why} (03 §Each item beside its result)"}
            for code, why in fan_items_findings(doc)]


# ── the reading ──────────────────────────────────────────────────────────

def bounded_message(text: str) -> str:
    """`text` in at most MESSAGE_MAX bytes of UTF-8: cut at a code point, marked."""
    raw = text.encode("utf-8")
    if len(raw) <= MESSAGE_MAX:
        return text
    kept = raw[:MESSAGE_MAX - len(CUT_MARK.encode("utf-8"))].decode("utf-8", "ignore")
    return kept + CUT_MARK


def view(record: dict) -> dict:
    """What `error` holds for an error (05 §Error structure), whose text the engine
    has already masked: the five members, every one present."""
    return {"code": record["code"], "category": record["category"],
            "message": bounded_message(record["message"]),
            "details": record.get("details"), "transient": record["transient"]}


def read(value, path: tuple):
    """The value at `path` below an error, `None` where nothing failed. A read there is
    total: a step the value does not have reads null."""
    for step in path:
        if isinstance(value, dict) and isinstance(step, str):
            value = value.get(step)
        elif (isinstance(value, list) and isinstance(step, int) and not isinstance(step, bool)
              and 0 <= step < len(value)):
            value = value[step]
        else:
            return None
    return value


def rows(items: list, settled: list) -> list[dict]:
    """`tasks.<id>.items` of a fan that settled success. `settled` holds, per item in
    input order, (its value, the recorded error `on_error:` repaired or None)."""
    return [{"item": item, "output": value, "error": view(error) if error else None}
            for item, (value, error) in zip(items, settled, strict=True)]
