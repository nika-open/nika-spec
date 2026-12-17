#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Why something failed, read once it is repaired (05 §The error a recovery
reads · 03 §Each item beside its result), pinned executable: where each read is
in scope, what each can carry, the values they give, and the runtime fixtures
held to those values without an engine."""

import json
import pathlib
import unittest

import yaml

import recovered_core as core
from recovered_core import (COMPUTED, CUT_MARK, MESSAGE_MAX, beyond_code, bounded_message,
                            carries_error_text, carries_item, fans, paths, read, reads_error_text,
                            record_reads, recovered_errors, row_reads, rows, view)

RUNTIME = pathlib.Path(__file__).resolve().parent / "tests" / "runtime"
DOWN = {"code": "NIKA-BUILTIN-ASSERT-001", "category": "tool_error", "message": "no answer",
        "transient": False, "task_id": "probe", "attempt": 1}
LOOP = {"code": "NIKA-BUILTIN-FETCH-001", "category": "network_error", "message": "redirect loop",
        "transient": False, "details": {"failure": "loop", "redirects": {"hops": [{"url": "https://a"}]}}}


def recovery(value, **task):
    return {"tasks": {"t": {"invoke": {"tool": "nika:assert"}, "on_error": {"recover": value}, **task}}}


def codes(doc):
    return [e["code"] for e in recovered_errors(doc)]


class PathTests(unittest.TestCase):
    def test_every_spelling_of_one_read(self):
        for body, path in [
                ("error", ()), ("error.code", ("code",)), ("error['code']", ("code",)),
                ("(error).message", ("message",)), ("((error)).details.x", ("details", "x")),
                ("has(error.details.status_code)", ("details", "status_code")),
                ("size(error.details.redirects.hops)", ("details", "redirects", "hops")),
                ("error.details.hops[0].url", ("details", "hops", 0, "url")),
                ("error.message.contains('429')", ("message",)),
                ("error[with.k]", (COMPUTED,))]:
            with self.subTest(body=body):
                self.assertEqual(paths(body), [path])

    def test_a_member_or_a_text_named_error_is_not_the_local(self):
        for body in ["with.error", "tasks.error.output", "tasks.a.error.code", "'error.code'",
                     'item == "error"', "errors.code"]:
            with self.subTest(body=body):
                self.assertEqual(paths(body), [])

    def test_each_read_of_an_expression_is_seen(self):
        self.assertEqual(paths("error.code == 'A' ? error.message : with.error"), [("code",), ("message",)])


class ScopeTests(unittest.TestCase):
    def test_the_recovery_reads_its_members(self):
        for value in ["${{ error }}", "${{ error.code }}", {"a": ["${{ error.details.x[0].y }}"]},
                      "${{ error.category }} ${{ error.transient }}", "${{ has(error.details) }}", r"\${{ error.no }}"]:
            with self.subTest(value=value):
                self.assertEqual(codes(recovery(value)), [])

    def test_anything_else_is_unresolved(self):
        for value in ["${{ error.reason }}", "${{ error.attempt }}", "${{ error.task_id }}",
                      "${{ error.code.id }}", "${{ error.transient[0] }}", "${{ error[0] }}",
                      "${{ error[with.k] }}", {"deep": [{"er": "${{ error.Code }}"}]}]:
            with self.subTest(value=value):
                self.assertEqual(codes(recovery(value)), ["NIKA-VAR-001"])

    def test_no_other_surface_reads_it(self):
        for field, value in [("with", {"e": "${{ error }}"}), ("when", "${{ error.transient }}"),
                             ("for_each", {"items": "${{ error.details.list }}"}),
                             ("invoke", {"tool": "nika:log", "args": {"message": "${{ error.code }}"}}),
                             ("infer", {"prompt": "why: ${{ error.message }}"})]:
            with self.subTest(field=field):
                self.assertEqual(codes(recovery(None, **{field: value})), ["NIKA-VAR-001"])
        self.assertEqual(codes({**recovery(None), "outputs": {"why": "${{ error.code }}"}}), ["NIKA-VAR-001"])
        self.assertEqual(codes({**recovery(None), "model": "${{ error.code }}"}), ["NIKA-VAR-001"])

    def test_rows_belong_to_a_fan(self):
        def doc(read, **probe):
            return {"tasks": {"p": {"for_each": {"items": [1]}, **probe},
                              "r": {"with": {"x": f"${{{{ {read} }}}}"}}}}
        for read_ in ["tasks.p.items", "tasks.p.items[0]", "tasks.p.items[0].item.url",
                      "tasks.p.items[0].output", "tasks.p.items[0].error.details.failure", "size(tasks.p.items)"]:
            with self.subTest(read=read_):
                self.assertEqual(codes(doc(read_)), [])
        for read_ in ["tasks.p.items.error", "tasks.p.items[0].status", "tasks.p.items[0].error.reason",
                      "tasks.p.items[0].error.code.x"]:
            with self.subTest(read=read_):
                self.assertEqual(codes(doc(read_)), ["NIKA-VAR-003"])
        self.assertEqual(codes(doc("tasks.p.items.anything", extract={"items": ".x"})), [])
        plain = doc("tasks.p.items")
        del plain["tasks"]["p"]["for_each"]
        self.assertEqual(codes(plain), ["NIKA-VAR-001"])
        self.assertEqual(codes(doc("tasks.ghost.items")), [])  # NIKA-DAG-002 owns it

    def test_a_constant_is_text(self):
        note = {"note": "${{ error.code }} ${{ tasks.p.items }} ${{ tasks.p[with.k] }}"}
        self.assertEqual(codes({**recovery(None), "const": note}), [])
        described = {"why": {"value": "plain", "description": "${{ error.code }}"}}
        self.assertEqual(codes({**recovery(None), "outputs": described}), [])

    def test_a_projection_is_a_name(self):
        for read_, refused in [("tasks.t[with.k]", True), ("tasks[with.k].output", True), ("tasks.t[0]", True),
                               ("tasks.t['error']['code']", False), ("tasks['t'].output", False),
                               ("tasks.t.output[with.k]", False), ("group.g[with.k].output", False)]:
            with self.subTest(read=read_):
                doc = {"tasks": {"t": {}, "r": {"with": {"x": f"${{{{ {read_} }}}}"}}}}
                self.assertEqual(codes(doc), ["NIKA-VAR-020"] if refused else [])

    def test_a_recovered_value_is_null_or_of_the_declared_shape(self):
        integer = {"returns": "integer"}
        schema = {"infer": {"prompt": "p", "schema": {"type": "object", "required": ["n"]}}}
        kind = {"infer": {"prompt": "p", "classify": {"options": {"a": "x", "b": "y"}, "min_confidence": 0.9}}}
        for task, value, fits in [
                (integer, None, True), (integer, 0, True), (integer, "n/a", False), (integer, "${{ error.code }}", True),
                (schema, None, True), (schema, {"n": 1}, True), (schema, {}, False),
                (kind, {"choice": "a", "probabilities": None, "confidence": None}, True), (kind, {"label": "a"}, False),
                (kind, {}, False), (kind, {"choice": "c", "probabilities": None, "confidence": None}, False),
                (kind, {"choice": "a", "probabilities": None}, False),
                (kind, {"choice": "b", "probabilities": {"a": 0.2, "b": 0.8, "none": 0}, "confidence": 0.8}, True),
                (kind, {"choice": "b", "probabilities": {"b": 1}, "confidence": None}, False),
                (kind, {"choice": "b", "probabilities": None, "confidence": 2}, False),
                ({}, "anything", True), ({"returns": "Ghost"}, "n/a", True)]:
            with self.subTest(task=task, value=value):
                self.assertEqual(codes(recovery(value, **task)), [] if fits else ["NIKA-TYPE-101"])

    def test_total_on_any_shape(self):
        for doc in [None, [], {}, {"tasks": None}, {"tasks": {"t": None}}, {"tasks": {"t": {"on_error": 3}}},
                    {"tasks": {"t": {"on_error": {"recover": "${{ error. }}"}}}},
                    {"tasks": {"t": {"on_error": {"recover": "${{ error.code"}}}}]:
            with self.subTest(doc=doc):
                recovered_errors(doc)


class CarryTests(unittest.TestCase):
    def test_the_engine_words_carry_no_text(self):
        for value, text in [("${{ error.code }}", False), ("${{ error.category }}", False),
                            ("${{ error.transient }}", False), ("plain", False), ("${{ error }}", True),
                            ("${{ error.message }}", True), ("${{ has(error.details.x) }}", True)]:
            with self.subTest(value=value):
                self.assertEqual(reads_error_text(recovery(value)["tasks"]["t"]), text)

    def test_each_member_of_a_row_carries_its_own(self):
        for tail, item, text in [("", True, True), ("[0]", True, True), ("[0].item", True, False),
                                 ("[0].output.x", False, False), ("[0].error", False, True),
                                 ("[0].error.message", False, True), ("[0].error.code", False, False),
                                 ("[0][with.k]", True, True)]:
            with self.subTest(tail=tail):
                ((tid, path),) = row_reads(f"tasks.p.items{tail}")
                self.assertEqual((tid, carries_item(path), carries_error_text(path)), ("p", item, text))

    def test_a_closed_workflow_reads_the_code_alone(self):
        fan = fans({"tasks": {"p": {"for_each": {}}, "b": {"for_each": {}, "extract": {"items": "."}}}})
        self.assertEqual(sorted(fan), ["p"])
        for body in ["error.code", "tasks.p.items[0].error.code", "tasks.p.items[0].item",
                     "tasks.p.items[1].output", "tasks.b.items"]:
            with self.subTest(body=body):
                self.assertFalse(beyond_code(body, fan))
        for body in ["error", "error.message", "error.category", "tasks.p.items", "tasks.p.items[0]",
                     "tasks.p.items[0].error", "tasks.p.items[0].error.category", "tasks.a.error",
                     "tasks.a['error']['message']", "tasks.a.error[with.k]", "tasks.a[with.k]",
                     "group.g", "group.g[0]", "group.g[0].error", "group.g[0].error.message"]:
            with self.subTest(body=body):
                self.assertTrue(beyond_code(body, fan))
        for body in ["tasks.a.error.code", "tasks.a['error']['code']", "tasks.a.status", "group.g[0].status",
                     "group.g[0].id", "group.g[0].duration_ms",
                     "group.g[1].output.x", "group.g[1].error.code", "with.group"]:
            with self.subTest(body=body):
                self.assertFalse(beyond_code(body, fan))

    def test_a_read_carries_what_it_returns(self):
        for body, carried in [
                ("tasks.a.error.code", []), ("tasks.a.error.category", []), ("tasks.a.error.transient", []),
                ("tasks.a.error.message", [("error text", "a")]), ("tasks.a.output.x", [("output", "a")]),
                ("tasks.a.status", [("output", "a")]), ("tasks.a.cause", [("output", "a")]),
                ("tasks.a.duration_ms", [("output", "a")]), ("tasks.a[with.k]", [("output", "a"), ("error text", "a")]),
                ("tasks.p.items[0].item", [("item", "p")]), ("tasks.p.items[0].output", [("output", "p")]),
                ("tasks.p.items[0].error.code", []), ("group.g[0].error.code", []),
                ("group.g[0].status", [("group output", "g")]), ("group.g[0].id", []),
                ("group.g[0].duration_ms", [("group output", "g")]),
                ("group.g[0].output", [("group output", "g")])]:
            with self.subTest(body=body):
                self.assertEqual(record_reads(body, {"p"}), carried)

    def test_a_group_an_expression_picks_is_every_group(self):
        self.assertEqual(record_reads("group[with.k]", set()),
                         [("group output", "*"), ("group error text", "*")])

    def test_each_door_carries_the_text(self):
        for body, text in [("tasks.a.error", "error text"), ("tasks.a.error.details.x", "error text"),
                           ("tasks.a['error'].message", "error text"), ("tasks.a.error.code", None),
                           ("tasks.a.output", None), ("group.g", "group error text"),
                           ("group.g[0]", "group error text"), ("group.g[0].error.message", "group error text"),
                           ("group.g[0].error.transient", None), ("group.g[0].status", None),
                           ("tasks.p.items", "row error text"), ("tasks.p.items[0].error.category", None)]:
            with self.subTest(body=body):
                self.assertEqual([what for what, _ in record_reads(body, {"p"}) if "text" in what], [text] if text else [])


class ValueTests(unittest.TestCase):
    def test_five_members_always(self):
        self.assertEqual(view(DOWN), {"code": DOWN["code"], "category": "tool_error", "message": "no answer",
                                      "details": None, "transient": False})
        self.assertEqual(tuple(view(LOOP)), core.MEMBERS)

    def test_a_read_below_details_is_total(self):
        for path, value in [(("details", "failure"), "loop"), (("details", "redirects", "hops", 0, "url"), "https://a"),
                            (("details", "redirects", "hops", 9, "url"), None), (("details", "status_code"), None),
                            (("details", "failure", "x"), None), (("details", "redirects", "hops", -1), None)]:
            with self.subTest(path=path):
                self.assertEqual(read(view(LOOP), path), value)
        self.assertIsNone(read(view(DOWN), ("details", "redirects", "hops", 0)))
        for path in [("code",), ("details", "failure"), ()]:
            self.assertIsNone(read(None, path))  # nothing failed: the error is null

    def test_the_message_is_bounded_at_a_code_point(self):
        whole = "a" * MESSAGE_MAX
        self.assertEqual(bounded_message(whole), whole)
        for text in [whole + "a", "é" * MESSAGE_MAX, "a" + "🦋" * MESSAGE_MAX]:
            cut = bounded_message(text)
            self.assertLessEqual(len(cut.encode()), MESSAGE_MAX)
            self.assertGreater(len(cut.encode()), MESSAGE_MAX - 8)
            self.assertTrue(cut.endswith(CUT_MARK) and text.startswith(cut[:-1]))

    def test_rows_pair_by_position(self):
        self.assertEqual(rows(["a", "b"], [(1, None), (None, DOWN)]),
                         [{"item": "a", "output": 1, "error": None}, {"item": "b", "output": None, "error": view(DOWN)}])


class FixtureTests(unittest.TestCase):
    """The runtime fixtures say what these values are: a drift in either is red here."""

    def load(self, name):
        base = RUNTIME / name
        return (yaml.safe_load((base / "input.nika").read_text())["tasks"],
                json.loads((base / "expected-run.json").read_text())["tasks"])

    def test_the_rows_of_each_fan(self):
        for name in ["005-one-repaired-item-says-why", "006-every-item-repaired",
                     "007-no-item-repaired", "008-skipped-items-say-why"]:
            with self.subTest(name=name):
                tasks, expected = self.load(f"for-each/{name}")
                items, action = tasks["probe"]["for_each"]["items"], tasks["probe"]["on_error"]
                settled = [(action.get("recover"), DOWN) if item in ("dead", "gone") else (True, None)
                           for item in items]
                self.assertEqual(expected["probe"]["output"], [value for value, _ in settled])
                self.assertEqual(expected["report"]["output"],
                                 [{"item": r["item"], "output": r["output"], "code": read(r["error"], ("code",))}
                                  for r in rows(items, settled)])

    def test_the_reasons_a_report_asks_for(self):
        tasks, expected = self.load("for-each/013-reason-of-a-successful-row")
        items = tasks["probe"]["for_each"]["items"]
        got = rows(items, [(None, DOWN) if item == "dead" else (True, None) for item in items])
        asked = [row_reads(body)[0][1] for text in tasks["report"]["with"].values() for body in core._islands(text)]
        self.assertEqual(expected["report"]["output"], [read(got[path[0]]["error"], path[2:]) for path in asked])

    def test_the_value_a_recovery_writes(self):
        tasks, expected = self.load("errors/005-recovery-reads-its-error")
        written = {}
        for key, value in tasks["source"]["on_error"]["recover"].items():
            if isinstance(value, str):
                ((path,),) = [paths(body) for body in core._islands(value)]
                found = read(view(DOWN), path)
                value = found is not None if "has(" in value else found
            written[key] = value
        self.assertEqual(expected["source"]["output"], written)


if __name__ == "__main__":
    unittest.main()
