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

`reads_error_text`, `row_reads` and `beyond_code` tell the trifecta judge (10 §An
error's text is untrusted) and the state-folder judge (10 §The state folder) what
each read can carry. `view`, `read` and `rows` are the values the reads give.
"""
from __future__ import annotations

import ast

from interpolation_core import _close_island

MEMBERS = ("code", "category", "message", "details", "transient")
# What an engine chooses from closed sets. The two others may repeat text a
# server, a tool, a program or a model wrote: 10 labels them untrusted.
ENGINE_WORDS = frozenset({"code", "category", "transient"})
ROW = ("item", "output", "error")
# The most UTF-8 bytes `error.message` reads, the cut mark included.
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


def beyond_code(body: str, fan_ids) -> bool:
    """The body reads an error other than its code (10 §The state folder): the
    local `error`, or the row of a fan, whose `error` is whole."""
    return (any(path != ("code",) for path in paths(body))
            or any(tid in fan_ids and path[1:2] not in (("item",), ("output",))
                   and path[1:] != ("error", "code") for tid, path in row_reads(body)))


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
    if not isinstance(doc, dict):
        return []
    tasks = doc.get("tasks") if isinstance(doc.get("tasks"), dict) else {}
    out = []

    def outside(where, value):
        for path, text in _strings(value, where):
            if any(paths(body) for body in _islands(text)):
                out.append(f"{path} reads `error` outside `on_error.recover:` · only the recovery of "
                           "the task that failed reads it · a task on its `failure` edge binds "
                           "`tasks.<id>.error` in `with:`")

    for key, value in doc.items():
        if key != "tasks":
            outside(str(key), value)
    for tid, task in tasks.items():
        if not isinstance(task, dict):
            continue
        for field, value in task.items():
            if field != "on_error":
                outside(f"tasks.{tid}.{field}", value)
            elif isinstance(value, dict):
                outside(f"tasks.{tid}.on_error", {k: v for k, v in value.items() if k != "recover"})
        for path in _reads(recovered_value(task)):
            fault = _member_fault(path)
            if fault:
                out.append(f"tasks.{tid}.on_error.recover · {fault}")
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
    for where, text in _strings(doc):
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


def recovered_errors(doc) -> list[dict]:
    return [{"code": "NIKA-VAR-001", "category": "variable_error",
             "detail": f"{why} (05 §The error a recovery reads)"}
            for why in recover_error_findings(doc)] + [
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
    """What `error` holds for a recorded error (05 §Error structure), whose text
    the engine has already masked: the five members, every one present."""
    return {"code": record["code"], "category": record["category"],
            "message": bounded_message(record["message"]),
            "details": record.get("details"), "transient": record["transient"]}


def read(value, path: tuple):
    """The value at `path`. A step the value does not have reads null."""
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
