#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The access selection (01 §run · A task's own route), pinned executable: the
selection that serves a task, the routes `via:` names, and every refusal the
schema cannot make."""

import json
import pathlib
import re
import unittest

from access_core import (INPUT_REF, MODEL_VERBS, access_errors, always_has_a_value, choice_of,
                         effective_access, effective_effort, input_of, is_route_id, route_ids)
from deep_static import agent_draw_route_errors, agent_vision_route_errors, iter_tasks

SCHEMA = json.loads((pathlib.Path(__file__).resolve().parents[1]
                     / "schemas/workflow.schema.json").read_text(encoding="utf-8"))
VIA = SCHEMA["$defs"]["accessSelection"]["properties"]["via"]["pattern"]
SEAT = "${{ inputs.seat }}"


def seat(*members, **declared):
    """A closed choice that always has a value: an optional input with its default, unless
    the case declares otherwise."""
    return {"seat": {"type": {"enum": list(members)}, **(declared or {"default": members[0]})}}


def places(access, **envelope):
    """One selection at each place that may declare one: the run, an infer:, an agent:."""
    yield "run", {**envelope, "run": {"access": access},
                  "tasks": {"t": {"infer": {"prompt": "p"}}}}
    for verb in MODEL_VERBS:
        yield verb, {**envelope, "tasks": {"t": {verb: {"prompt": "p", "access": access}}}}


class EffectiveSelection(unittest.TestCase):
    RUN = {"run": {"access": {"via": "codex", "protocol": "acp", "service_tier": "fast"},
                   "reasoning": {"effort": "low"}}}

    def selected(self, body, doc=None):
        doc = self.RUN if doc is None else doc
        return effective_access(doc, body), effective_effort(doc, body)

    def test_the_run_serves_a_task_that_selects_nothing(self):
        self.assertEqual(self.selected({"model": "openai/gpt-5.5"}),
                         (self.RUN["run"]["access"], "low"))
        self.assertEqual(self.selected({}, {}), ({}, None))

    def test_a_tasks_access_replaces_the_runs_whole_and_asks_no_effort(self):
        own = {"via": "antigravity"}
        self.assertEqual(self.selected({"access": own}), ({"via": "antigravity"}, None))

    def test_a_tasks_reasoning_replaces_the_runs_on_either_route(self):
        self.assertEqual(self.selected({"reasoning": {"effort": "high"}}),
                         (self.RUN["run"]["access"], "high"))
        self.assertEqual(self.selected({"access": {"via": "openai"},
                                        "reasoning": {"effort": "high"}}),
                         ({"via": "openai"}, "high"))


class RoutesNamed(unittest.TestCase):
    def test_a_literal_names_one_route_and_an_input_every_member(self):
        doc = {"inputs": seat("codex", "claude-code")}
        self.assertEqual(route_ids(doc, {"via": "codex"}), ["codex"])
        self.assertEqual(route_ids(doc, {"via": SEAT}), ["codex", "claude-code"])
        self.assertEqual(route_ids(doc, {"via": "${{inputs.seat}}"}), ["codex", "claude-code"])
        for access in [{}, {"protocol": "acp"}, {"via": None}, {"via": "Codex"},
                       {"via": "${{ inputs.other }}"}, {"via": "${{ const.seat }}"}]:
            with self.subTest(access=access):
                self.assertEqual(route_ids(doc, access), [])

    def test_the_judge_and_the_schema_draw_one_line(self):
        for via in ["codex", "claude-code", "c0", "codex-", "", "-codex", "Codex", "co dex",
                    "codex\n", "\ncodex", "cé", SEAT, "${{inputs.seat}}", "${{\tinputs.seat\n}}",
                    "${{ inputs.Seat_2 }}", "${{ inputs.seat }}\n", " ${{ inputs.seat }}",
                    "${{ inputs.seat }}-code", "a-${{ inputs.seat }}",
                    "${{ inputs.seat }}${{ inputs.seat }}", "\\${{ inputs.seat }}",
                    "${{ inputs['seat'] }}", "${{ inputs.seat.name }}", "${{ inputs.2 }}",
                    "${{ inputs. seat }}", "${{ inputs }}", "${{ inputs.a ? 'x' : 'y' }}",
                    "${{ const.seat }}", "${{ with.seat }}", "${{ tasks.pick.output }}",
                    "${{ item }}", "${{ item.seat }}", "${{ secrets.seat }}", "${{ 'codex' }}",
                    "${{ inputs.seat }}", "${ inputs.seat }", "${{ inputs.seat }"]:
            with self.subTest(via=via):
                self.assertEqual(is_route_id(via) or input_of(via) is not None,
                                 re.search(VIA, via) is not None)
        self.assertEqual(input_of("${{ inputs.Seat_2 }}"), "Seat_2")
        self.assertEqual(INPUT_REF.groups, 1)

    def test_a_closed_choice_is_exactly_an_enum(self):
        self.assertEqual(choice_of({"inputs": seat("codex")}, "seat"), ["codex"])
        for declared in ["string", None, {"string": {"pattern": "^codex$"}},
                         {"union": [{"enum": ["codex"]}, None]}, {"array": {"enum": ["codex"]}},
                         {"enum": "codex"}]:
            with self.subTest(type=declared):
                self.assertIsNone(choice_of({"inputs": {"seat": {"type": declared}}}, "seat"))


class Refusals(unittest.TestCase):
    def judged(self, access, **envelope):
        for place, doc in places(access, **envelope):
            yield place, [e.get("code") or e["namespace"] for e in access_errors(doc)]

    def test_admitted_at_every_place(self):
        for access, inputs in [({"via": "codex"}, {}), ({"protocol": "acp"}, {}),
                               ({"via": SEAT}, seat("codex")),
                               ({"via": SEAT}, seat("codex", "claude-code"))]:
            for place, errors in self.judged(access, inputs=inputs):
                with self.subTest(access=access, place=place):
                    self.assertEqual(errors, [])

    def test_an_input_without_a_closed_choice_is_refused_at_every_place(self):
        for declared in ["string", {"string": {"pattern": "^codex$"}},
                         {"union": [{"enum": ["codex"]}, None]}]:
            inputs = {"seat": {"type": declared, "default": "codex"}}
            for place, errors in self.judged({"via": SEAT}, inputs=inputs):
                with self.subTest(type=declared, place=place):
                    self.assertEqual(errors, ["NIKA-PARSE"])

    def test_each_member_that_is_no_route_id_is_refused_at_every_place(self):
        for member in ["Claude Code", "", "codex\n", "-codex", "cé", "${{ inputs.x }}", 3, None]:
            for place, errors in self.judged({"via": SEAT}, inputs=seat("codex", member)):
                with self.subTest(member=member, place=place):
                    self.assertEqual(errors, ["NIKA-PARSE"])

    def test_an_input_that_may_have_no_value_is_refused_at_every_place(self):
        # An absent `required:` reads false (01 §inputs).
        absent = {"description": "the seat"}
        for declared, want in [
                (absent, ["NIKA-PARSE"]), ({"required": False}, ["NIKA-PARSE"]),
                ({"default": "codex"}, []), ({"required": False, "default": "codex"}, []),
                ({"required": True}, []), ({"required": True, "default": "codex"}, [])]:
            inputs = seat("codex", "antigravity", **declared)
            self.assertIs(always_has_a_value({"inputs": inputs}, "seat"), not want)
            for place, errors in self.judged({"via": SEAT}, inputs=inputs):
                with self.subTest(declared=declared, place=place):
                    self.assertEqual(errors, want)

    def test_an_undeclared_input_keeps_the_unresolved_reference_code(self):
        # A task body's references are resolved by the runner with the rest of the task.
        self.assertEqual(dict(self.judged({"via": SEAT})),
                         {"run": ["NIKA-VAR-001"], "infer": [], "agent": []})

    def test_a_malformed_document_is_the_schemas_to_refuse(self):
        for doc in [None, [], {}, {"run": None}, {"run": {"access": "codex"}}, {"tasks": []},
                    {"tasks": {"t": None}}, {"tasks": {"t": {"infer": None}}},
                    {"tasks": {"t": {"agent": {"access": "codex"}}}},
                    {"inputs": [], "run": {"access": {"via": 3}}}]:
            with self.subTest(doc=doc):
                self.assertEqual(access_errors(doc), [])


class JudgedOnTheTasksRoute(unittest.TestCase):
    """What a route can carry is read on the task's effective selection (02 §Reference
    images · §Harness images), whatever the run declares."""

    VISION = {"vision": [{"source": "file", "path": "./a.png"}]}
    URL = {"vision": [{"source": "url", "url": "https://example.com/a.png"}]}
    DRAW = {"images": {"draw": {"model": "mock/image"}}}

    def errors(self, judge, body, run=None, own=None, inputs=None):
        agent = {"prompt": "p", **body, **({} if own is None else {"access": own})}
        doc = {"inputs": inputs or {}, "tasks": {"t": {"agent": agent}},
               **({} if run is None else {"run": {"access": run}})}
        return [e["code"] for e in judge(doc, iter_tasks(doc))]

    def test_vision_is_judged_on_the_tasks_protocol(self):
        api, acp, refused = {"protocol": "api"}, {"protocol": "acp"}, ["NIKA-INFER-006"]
        for body, run, own, want in [
                (self.VISION, api, None, refused), (self.VISION, api, acp, []),
                (self.VISION, acp, api, refused), (self.VISION, None, api, refused),
                (self.VISION, api, {"via": "codex"}, []),
                (self.URL, acp, None, refused), (self.URL, acp, {"via": "codex"}, []),
                (self.URL, None, acp, refused)]:
            with self.subTest(body=body, run=run, own=own):
                self.assertEqual(self.errors(agent_vision_route_errors, body, run, own), want)

    def test_draw_is_judged_on_every_route_the_task_can_take(self):
        codex, claude, refused = {"via": "codex"}, {"via": "claude-code"}, ["NIKA-INFER-006"]
        picked = {"via": SEAT}
        for run, own, inputs, want in [
                (codex, None, None, refused), (codex, claude, None, []),
                (claude, codex, None, refused), (codex, {"protocol": "acp"}, None, []),
                (picked, None, seat("claude-code"), []),
                (picked, None, seat("claude-code", "codex"), refused),
                (claude, picked, seat("codex", "antigravity"), refused * 2)]:
            with self.subTest(run=run, own=own, inputs=inputs):
                self.assertEqual(
                    self.errors(agent_draw_route_errors, self.DRAW, run, own, inputs), want)


if __name__ == "__main__":
    unittest.main()
