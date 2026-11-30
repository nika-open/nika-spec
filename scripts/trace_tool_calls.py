# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2024-2026 SuperNovae Studio <contact@supernovae.studio>
"""Closed assertions on journaled harness tool-call rows: the seat's own report, never a verdict.

The native verifier still owns the chain verdict. This reader inspects the same frozen
bytes, like the prologue and image assertions. A row is what the adapter reported: nothing
here proves the seat reported every call, that a call did what its title says, or that a
call was permitted. The reader names the rows it folded, the count the task's last row
gives of the calls not recorded, and the decisions that name a call's id; it never calls
the sequence complete.
"""
import re

CALL_KEYS = {"schema", "source", "tool_call_id", "kind", "title", "title_bytes", "title_cut",
             "status", "locations", "locations_more", "raw_input_bytes", "raw_output_bytes",
             "updates", "asked"}
KINDS = {"read", "edit", "delete", "move", "search", "execute", "think", "fetch",
         "switch_mode", "other"}
STATUSES = {"pending", "in_progress", "completed", "failed"}
DECISION_KEYS = {"tool_call_id", "plane", "decision"}
CLAIM_KEYS = {"calls", "not_recorded", "decisions"}
SHOWN_TITLE_BYTES = 1024
MAX_LOCATIONS = 8
ROW_BOUND = 64 * 1024
CUT = re.compile(r" … \[[0-9]+ bytes not shown\] … ")


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def call_valid(call):
    """A well-typed row; a title over its shown bound must say it was cut."""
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
    paths = call["locations"]
    if not isinstance(paths, list) or len(paths) > MAX_LOCATIONS \
            or not all(isinstance(path, str) for path in paths):
        return False
    shown = call["title"]
    if "\n" in shown or "\r" in shown:
        return False
    if len(shown.encode("utf-8")) > SHOWN_TITLE_BYTES:
        return call["title_cut"] and CUT.search(shown) is not None
    return True


def row_valid(row):
    return isinstance(row, dict) and set(row) == {"attempt", "iteration", "call"} \
        and integer(row["attempt"], 1) \
        and (row["iteration"] is None or integer(row["iteration"])) \
        and call_valid(row["call"])


def decision_valid(decision):
    return isinstance(decision, dict) and set(decision) == DECISION_KEYS \
        and all(isinstance(decision[key], str) and decision[key] for key in DECISION_KEYS)


def validate_expected(expected):
    """Fixture mistakes refuse before the first engine command, including unknown keys."""
    if not isinstance(expected, dict) or not expected:
        raise ValueError("harness_tool_calls must be a nonempty task map")
    for task, claim in expected.items():
        if not isinstance(task, str) or not task or not isinstance(claim, dict) \
                or set(claim) != CLAIM_KEYS:
            raise ValueError("harness_tool_calls task requires calls, not_recorded, decisions")
        rows = claim["calls"]
        if not isinstance(rows, list) or any(row is not None and not row_valid(row) for row in rows):
            raise ValueError("harness_tool_calls calls must be call rows or null for malformed frames")
        if claim["not_recorded"] is not None and not integer(claim["not_recorded"], 1):
            raise ValueError("harness_tool_calls not_recorded must be a positive integer or null")
        decisions = claim["decisions"]
        if not isinstance(decisions, list) or not all(decision_valid(d) for d in decisions):
            raise ValueError("harness_tool_calls decisions must be {tool_call_id, plane, decision}")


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
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > ROW_BOUND:
        return None
    try:
        return loads(raw)
    except (ValueError, TypeError):
        return None


def compare_journal(raw, expected, loads, equal):
    """Compare explicit facts, with no path access, permission or completeness inference."""
    states = {}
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
                continue
            task = fields.get("task")
            if not isinstance(task, str) or task not in expected:
                continue
            if kind in {"task_started", "task_cache_hit"}:
                states[task] = {"calls": [], "not_recorded": None, "decisions": []}
                continue
            state = states.setdefault(task, {"calls": [], "not_recorded": None, "decisions": []})
            if kind == "agent_tool_call_observed":
                left_out = fields.get("harness_tool_calls_not_recorded")
                if "harness_tool_call" not in fields and integer(left_out, 1):
                    state["not_recorded"] = left_out
                    continue
                row = {"call": parsed_call(fields.get("harness_tool_call"), loads),
                       "attempt": fields.get("attempt"), "iteration": fields.get("iteration")}
                state["calls"].append(row if row_valid(row) else None)
            elif kind == "permit_checked" and isinstance(fields.get("tool_call_id"), str):
                state["decisions"].append({key: fields.get(key) for key in DECISION_KEYS})
        differences = []
        for task, wanted in expected.items():
            state = states.get(task)
            if state is None:
                differences.append(f"harness_tool_calls {task}: task evidence absent")
            elif not equal(state, wanted):
                differences.append(f"harness_tool_calls {task}: journal rows differ from expectation")
        return differences
    except (ValueError, TypeError, UnicodeError) as error:
        return [f"harness_tool_calls: unreadable journal evidence ({error})"]
