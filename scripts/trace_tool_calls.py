# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2024-2026 SuperNovae Studio <contact@supernovae.studio>
"""Closed assertions on journaled harness tool-call rows: the seat's own report, never a verdict.

The native verifier still owns the chain verdict. This reader inspects the same frozen
bytes, like the prologue and image assertions. A row is what the adapter reported: nothing
here proves the seat reported every call, that a call did what its kind, title or paths
say, or that a call was permitted. The reader names the rows it folded (a withheld row as
`"withheld"`, an unreadable one as `null`), the count the task's last frame gives of the
rows not recorded, and the decisions that name a call's id with the rows they join; it
never calls the sequence complete. A frame out of its place (a row past the bound, before
the task's start, after its terminal or after the run's terminal workflow frame, a second or
early count frame, a frame with both keys or neither) breaks the law, whatever the claim and
whatever follows: a later start of the task does not clear it.
"""
import re
import unicodedata

CALL_KEYS = {"schema", "source", "tool_call_id", "kind", "title", "title_bytes", "title_cut",
             "status", "locations", "locations_more", "raw_input_bytes", "raw_output_bytes",
             "updates", "asked"}
KINDS = {"read", "edit", "delete", "move", "search", "execute", "think", "fetch",
         "switch_mode", "other"}
STATUSES = {"pending", "in_progress", "completed", "failed"}
DECISION_KEYS = {"tool_call_id", "plane", "decision", "attempt", "iteration", "rows"}
DECISION_TEXTS = ("tool_call_id", "plane", "decision")
CLAIM_KEYS = {"calls", "not_recorded", "decisions"}
TERMINALS = {"task_completed", "task_failed", "task_skipped", "task_cancelled"}
WORKFLOW_TERMINALS = {"workflow_completed", "workflow_failed", "workflow_cancelled",
                      "workflow_paused"}
WITHHELD = "***"
ROWS_RECORDED = 256
MAX_ID_BYTES = 256
MAX_TITLE_BYTES = 16 * 1024
MAX_PATH_BYTES = 4 * 1024
SHOWN_TITLE_BYTES = 1024
HALF = SHOWN_TITLE_BYTES // 2
MAX_LOCATIONS = 8
# `***` can lengthen a text where a hit is shorter than 3 bytes: a masked id or path holds at
# most three times its bound. Spec 17 keeps a row's JSON text under 100 KiB; past this bound
# a reader names it malformed.
MASKED = 3
ROW_BOUND = 128 * 1024
U64 = 2 ** 64 - 1
CUT = re.compile(r" … \[([1-9][0-9]*) bytes not shown\] … ")


def integer(value, minimum=0):
    return type(value) is int and minimum <= value <= U64


def size(text):
    return len(text.encode("utf-8"))


def folded(text):
    """A text the fold left: no control character, no whitespace but U+0020, trimmed."""
    if text != text.strip(" "):
        return False
    return not any(c != " " and (unicodedata.category(c) == "Cc" or c.isspace()) for c in text)


def display_cut(title):
    """A title the display cut made: a head and a tail of 509 to 512 bytes each (a UTF-8
    scalar is at most 4 bytes), the marker between them."""
    raw = title.encode("utf-8")
    for match in CUT.finditer(title):
        head = size(title[:match.start()])
        tail = len(raw) - size(title[:match.end()])
        if HALF - 3 <= head <= HALF and HALF - 3 <= tail <= HALF:
            return True
    return False


def title_valid(call):
    """The title folded, masked and cut by spec 17: a `think` call's empty and not cut; a title
    past the shown bound cut by the display cut; `title_cut` set only by a cut."""
    shown, cut, sent = call["title"], call["title_cut"], call["title_bytes"]
    if call["kind"] == "think":
        return shown == "" and cut is False
    if not folded(shown):
        return False
    if size(shown) > SHOWN_TITLE_BYTES:
        return cut is True and display_cut(shown)
    return cut is (sent > MAX_TITLE_BYTES)


def call_valid(call):
    """A well-typed row within its bounds."""
    if not isinstance(call, dict) or set(call) != CALL_KEYS:
        return False
    if call["schema"] != "nika/harness-tool-call-observation@1" \
            or call["source"] != "harness_reported" \
            or call["kind"] not in KINDS or call["status"] not in STATUSES \
            or not isinstance(call["tool_call_id"], str) or not isinstance(call["title"], str) \
            or type(call["title_cut"]) is not bool or type(call["asked"]) is not bool:
        return False
    for key in ("title_bytes", "locations_more", "updates"):
        if not integer(call[key]):
            return False
    for key in ("raw_input_bytes", "raw_output_bytes"):
        if call[key] is not None and not integer(call[key]):
            return False
    if size(call["tool_call_id"]) > MASKED * MAX_ID_BYTES:
        return False
    paths = call["locations"]
    if not isinstance(paths, list) or len(paths) > MAX_LOCATIONS \
            or (call["locations_more"] > 0 and len(paths) < MAX_LOCATIONS) \
            or not all(isinstance(path, str) and folded(path)
                       and size(path) <= MASKED * MAX_PATH_BYTES for path in paths):
        return False
    return title_valid(call)


def row_valid(row):
    return isinstance(row, dict) and set(row) == {"attempt", "iteration", "call"} \
        and integer(row["attempt"], 1) \
        and (row["iteration"] is None or integer(row["iteration"])) \
        and call_valid(row["call"])


def decision_valid(decision, rows):
    if not isinstance(decision, dict) or set(decision) != DECISION_KEYS:
        return False
    joined = decision["rows"]
    return all(isinstance(decision[key], str) and decision[key] for key in DECISION_TEXTS) \
        and size(decision["tool_call_id"]) <= MASKED * MAX_ID_BYTES \
        and integer(decision["attempt"], 1) \
        and (decision["iteration"] is None or integer(decision["iteration"])) \
        and isinstance(joined, list) and joined == sorted(set(joined)) \
        and all(integer(at) and at < rows for at in joined)


def validate_expected(expected):
    """Fixture mistakes refuse before the first engine command, including unknown keys."""
    if not isinstance(expected, dict) or not expected:
        raise ValueError("harness_tool_calls must be a nonempty task map")
    for task, claim in expected.items():
        if not isinstance(task, str) or not task or not isinstance(claim, dict) \
                or set(claim) != CLAIM_KEYS:
            raise ValueError("harness_tool_calls task requires calls, not_recorded, decisions")
        rows = claim["calls"]
        if not isinstance(rows, list) or len(rows) > ROWS_RECORDED \
                or any(row is not None and row != "withheld" and not row_valid(row)
                       for row in rows):
            raise ValueError("harness_tool_calls calls must be at most 256 call rows, "
                             "\"withheld\" or null for unreadable frames")
        left_out = claim["not_recorded"]
        if left_out is not None and not (integer(left_out, 1) and len(rows) == ROWS_RECORDED):
            raise ValueError("harness_tool_calls not_recorded must be null, or a positive "
                             "integer after 256 rows")
        decisions = claim["decisions"]
        if not isinstance(decisions, list) \
                or not all(decision_valid(d, len(rows)) for d in decisions):
            raise ValueError("harness_tool_calls decisions must be {tool_call_id, plane, "
                             "decision, attempt, iteration, rows}")


def fields_of(event):
    fields = event.get("fields")
    if not isinstance(fields, list):
        raise ValueError("event fields must be an array")
    result = {}
    for field in fields:
        if not isinstance(field, dict) or set(field) != {"key", "value"} \
                or not isinstance(field["key"], str) or field["key"] in result:
            raise ValueError("malformed or duplicate event field")
        result[field["key"]] = field["value"]
    return result


def parsed_call(raw, loads):
    if not isinstance(raw, str) or size(raw) > ROW_BOUND:
        return None
    try:
        return loads(raw)
    except (ValueError, TypeError):
        return None


def stamp(fields):
    """The attempt and item a frame carries, or None when they are not well formed."""
    attempt, iteration = fields.get("attempt"), fields.get("iteration")
    if not integer(attempt, 1) or (iteration is not None and not integer(iteration)):
        return None
    return attempt, iteration


def fresh(started):
    return {"calls": [], "not_recorded": None, "decisions": [], "started": started,
            "terminal": False}


def observe(state, fields, loads):
    """Fold one `agent_tool_call_observed` frame into its task's state; False when the frame
    breaks the rows' law."""
    has_row = "harness_tool_call" in fields
    has_count = "harness_tool_calls_not_recorded" in fields
    if not state["started"] or state["terminal"] or state["not_recorded"] is not None \
            or has_row == has_count:
        return False
    if has_count:
        left_out = fields["harness_tool_calls_not_recorded"]
        if not integer(left_out, 1) or len(state["calls"]) != ROWS_RECORDED \
                or stamp(fields) is None:
            return False
        state["not_recorded"] = left_out
        return True
    if len(state["calls"]) == ROWS_RECORDED:
        return False
    if fields["harness_tool_call"] == WITHHELD:
        # A withheld row is still a frame of its task's attempt: without a well-formed stamp
        # it is unreadable, as a call row would be.
        state["calls"].append("withheld" if stamp(fields) is not None else None)
        return True
    row = {"call": parsed_call(fields["harness_tool_call"], loads),
           "attempt": fields.get("attempt"), "iteration": fields.get("iteration")}
    state["calls"].append(row if row_valid(row) else None)
    return True


def joined(state):
    """Each decision with the indexes of the call rows sharing its attempt, item and id."""
    for decision in state["decisions"]:
        key = (decision["attempt"], decision["iteration"], decision["tool_call_id"])
        decision["rows"] = [at for at, row in enumerate(state["calls"])
                            if isinstance(row, dict)
                            and (row["attempt"], row["iteration"],
                                 row["call"]["tool_call_id"]) == key]
    return {key: state[key] for key in CLAIM_KEYS}


def compare_journal(raw, expected, loads, equal):
    """Compare explicit facts, with no path access, permission or completeness inference."""
    states = {}
    # A task whose frames broke the law stays named, whatever follows in the journal: a later
    # start of the task, or a later run in the same journal, does not clear it.
    broken = set()
    closed = False
    try:
        for line in raw.splitlines():
            if not line.strip():
                continue
            event = loads(line.decode("utf-8"))
            if not isinstance(event, dict):
                raise ValueError("event must be an object")
            kind = event.get("kind")
            fields = fields_of(event)
            if kind == "workflow_started":
                states.clear()
                closed = False
                continue
            if kind in WORKFLOW_TERMINALS:
                # The run's end closes every task (a paused run's `workflow_paused` names the
                # task it paused on, which it closes too).
                closed = True
                continue
            task = fields.get("task")
            if not isinstance(task, str) or task not in expected:
                continue
            if kind in {"task_started", "task_cache_hit"}:
                states[task] = fresh(True)
                continue
            state = states.setdefault(task, fresh(False))
            if kind == "agent_tool_call_observed":
                if closed or not observe(state, fields, loads):
                    broken.add(task)
            elif kind in TERMINALS:
                state["terminal"] = True
            elif kind == "permit_checked" and isinstance(fields.get("tool_call_id"), str):
                state["decisions"].append({key: fields.get(key) for key in DECISION_KEYS
                                           if key != "rows"})
        differences = []
        for task, wanted in expected.items():
            state = states.get(task)
            if task in broken:
                differences.append(f"harness_tool_calls {task}: a frame breaks the rows' law")
            elif state is None:
                differences.append(f"harness_tool_calls {task}: task evidence absent")
            elif not equal(joined(state), wanted):
                differences.append(f"harness_tool_calls {task}: journal rows differ from expectation")
        return differences
    except (ValueError, TypeError, UnicodeError) as error:
        return [f"harness_tool_calls: unreadable journal evidence ({error})"]
