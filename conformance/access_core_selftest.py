#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The access selection (01 §run · A task's own route · Declared alternatives), pinned
executable: the selection that serves a task, the routes `via:` names, the routes a
`fallback:` list adds, and every refusal the schema cannot make."""

import json
import pathlib
import re
import unittest

from access_core import (INPUT_REF, MODEL_VERBS, access_errors, alternatives, always_has_a_value,
                         choice_of, effective_access, effective_effort, input_of, is_route_id,
                         list_errors, models_of, protocol_errors, route_ids, route_list)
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


class DeclaredAlternatives(unittest.TestCase):
    """A `fallback:` list adds whole routes, tried in order (01 §run · Declared alternatives)."""

    SPARE = {"via": "claude-code", "protocol": "acp"}

    def doc(self, access, body=None, **envelope):
        return {"model": "openai/gpt-5.5", **envelope, "run": {"access": access},
                "tasks": {"t": {"agent": {"prompt": "p", **(body or {})}}}}

    def refused(self, access, body=None, **envelope):
        return [e["namespace"] for e in list_errors(self.doc(access, body, **envelope))]

    def test_the_routes_of_a_task_in_order(self):
        access = {"via": "codex", "protocol": "acp",
                  "fallback": [self.SPARE, {"via": "antigravity", "profile": "brief",
                                            "model": "gemini/gemini-3-pro",
                                            "reasoning": {"effort": "high"}}]}
        doc = self.doc(access)
        doc["run"]["reasoning"] = {"effort": "low"}
        body = doc["tasks"]["t"]["agent"]
        self.assertEqual([(a.get("via"), m, e) for a, m, e in route_list(doc, body)], [
            ("codex", "openai/gpt-5.5", "low"),           # the selection, the run's effort
            ("claude-code", "openai/gpt-5.5", None),      # the task's model, no effort asked
            ("antigravity", "gemini/gemini-3-pro", "high")])
        self.assertEqual(models_of(doc, body), ["openai/gpt-5.5", "gemini/gemini-3-pro"])

    def test_no_list_adds_no_route(self):
        for fallback in ["none", None, [], "api", {"via": "x"}, ["claude-code"]]:
            with self.subTest(fallback=fallback):
                self.assertEqual(alternatives({"via": "codex", "fallback": fallback}), [])
        self.assertEqual(len(route_list({}, {})), 1)

    def test_distinct_routes_are_admitted(self):
        for fallback in [[self.SPARE], [{"via": "codex", "protocol": "api"}],
                         [{"via": "codex", "protocol": "acp", "model": "openai/gpt-5.4"}],
                         [{"via": "codex", "protocol": "acp", "reasoning": {"effort": "low"}}],
                         [{"via": "codex", "protocol": "acp", "service_tier": "fast"}],
                         [{"via": "codex", "profile": "brief"}],
                         [self.SPARE, dict(self.SPARE, model="anthropic/claude-haiku-4-5")]]:
            with self.subTest(fallback=fallback):
                self.assertEqual(self.refused({"via": "codex", "protocol": "acp",
                                               "fallback": fallback}), [])

    def test_an_alternative_equal_to_the_selection_is_refused(self):
        for selection, alternative in [
                ({"via": "codex", "protocol": "acp"}, {"via": "codex", "protocol": "acp"}),
                # an omitted model is the task's
                ({"via": "codex", "protocol": "acp"},
                 {"via": "codex", "protocol": "acp", "model": "openai/gpt-5.5"}),
                # a profile without a protocol selects acp, on either side
                ({"via": "antigravity", "profile": "brief"},
                 {"via": "antigravity", "protocol": "acp", "profile": "brief"}),
                ({"via": "antigravity", "protocol": "acp", "profile": "brief"},
                 {"via": "antigravity", "profile": "brief"})]:
            with self.subTest(selection=selection, alternative=alternative):
                self.assertEqual(self.refused({**selection, "fallback": [alternative]}),
                                 ["NIKA-PARSE"])

    def test_the_selection_is_read_with_its_effort_and_as_written(self):
        same = {"via": "codex", "protocol": "acp"}
        doc = self.doc({**same, "fallback": [same]})
        doc["run"]["reasoning"] = {"effort": "high"}
        # The selection asks high; the alternative asks no effort: another request.
        self.assertEqual(list_errors(doc), [])
        doc["run"]["access"]["fallback"] = [dict(same, reasoning={"effort": "high"})]
        self.assertEqual(len(list_errors(doc)), 1)
        # A via that reads an input equals no literal; an omitted protocol none written.
        picked = {"via": SEAT, "protocol": "acp", "fallback": [same]}
        self.assertEqual(self.refused(picked, inputs=seat("codex", "antigravity")), [])
        self.assertEqual(self.refused({"via": "codex", "fallback": [same]}), [])

    def test_a_duplicate_alternative_is_refused_once(self):
        for fallback in [[self.SPARE, self.SPARE],
                         [self.SPARE, dict(self.SPARE, model="openai/gpt-5.5")],
                         [self.SPARE, {"via": "antigravity", "protocol": "acp"}, self.SPARE]]:
            with self.subTest(fallback=fallback):
                self.assertEqual(self.refused({"via": "codex", "protocol": "acp",
                                               "fallback": fallback}), ["NIKA-PARSE"])

    def test_a_run_list_is_judged_for_each_task_it_serves_and_reported_once(self):
        named = dict(self.SPARE, via="codex", model="openai/gpt-5.4")
        access = {"via": "codex", "protocol": "acp", "fallback": [named]}
        doc = {"model": "openai/gpt-5.5", "run": {"access": access},
               "tasks": {"a": {"agent": {"prompt": "p"}},
                         "b": {"agent": {"prompt": "p", "model": "openai/gpt-5.4"}},
                         "c": {"infer": {"prompt": "p", "model": "openai/gpt-5.4"}}}}
        # Equal for the tasks that ask gpt-5.4, distinct for the one that asks gpt-5.5.
        self.assertEqual(len(list_errors(doc)), 1)
        doc["tasks"] = {"a": {"exec": {"command": ["true"]}}}
        # A list no model task uses is still read: its routes are compared with each other.
        access["fallback"] = [self.SPARE, self.SPARE]
        self.assertEqual(len(list_errors(doc)), 1)

    def test_a_tasks_own_list_is_its_own(self):
        own = {"via": "openai", "protocol": "api", "fallback": [
            {"via": "openai", "protocol": "api"}]}
        for verb in MODEL_VERBS:
            doc = {"tasks": {"t": {verb: {"prompt": "p", "access": own}}}}
            with self.subTest(verb=verb):
                self.assertEqual([e["detail"].split(" · ")[0] for e in access_errors(doc)],
                                 [f"tasks.t.{verb}.access.fallback[0]"])

    def test_one_protocol_across_a_list(self):
        """Every alternative states the selection's protocol, a profile reading acp: an
        alternative never turns an API call into an agent application's session, nor the
        reverse. A selection whose protocol the schema refuses is not judged here."""
        for head, alternative, want in [
                ({"via": "codex", "protocol": "acp"}, {"via": "claude-code", "protocol": "acp"}, 0),
                ({"via": "codex", "protocol": "acp"}, {"via": "antigravity", "profile": "b"}, 0),
                ({"via": "antigravity", "profile": "b"}, {"via": "codex", "protocol": "acp"}, 0),
                ({"via": "openai", "protocol": "api"}, {"via": "openrouter", "protocol": "api"}, 0),
                ({"via": "codex", "protocol": "acp"}, {"via": "openai", "protocol": "api"}, 1),
                ({"via": "openai", "protocol": "api"}, {"via": "codex", "protocol": "acp"}, 1),
                ({"via": "openai", "protocol": "api"}, {"via": "antigravity", "profile": "b"}, 1),
                ({"via": SEAT, "protocol": "acp"}, {"via": "openai", "protocol": "api"}, 1),
                ({"via": "codex"}, {"via": "openai", "protocol": "api"}, 0),
                ({"via": "codex", "protocol": "acp"}, {"via": "openai"}, 0)]:
            for place, doc in places(dict(head, fallback=[alternative])):
                with self.subTest(head=head, alternative=alternative, place=place):
                    self.assertEqual(len(protocol_errors(doc)), want)
                    self.assertEqual(len([e for e in access_errors(doc)
                                          if "protocol" in e["detail"]]), want)

    def test_a_malformed_list_is_the_schemas_to_refuse(self):
        for fallback in [None, "none", "api", [], [None, 3, "codex"], {"via": "codex"}]:
            with self.subTest(fallback=fallback):
                self.assertEqual(list_errors(self.doc({"via": "codex", "fallback": fallback})),
                                 [])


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

    def test_each_alternative_is_judged_as_if_it_were_the_selection(self):
        """01 §run · Declared alternatives: what a route can carry is judged on every route
        of the list, whatever the selection carries."""
        refused = ["NIKA-INFER-006"]

        def listed(head, *alts):
            return dict(head, fallback=list(alts))

        seat_a, seat_b = {"via": "codex", "protocol": "acp"}, {"via": "antigravity",
                                                              "protocol": "acp"}
        api, claude = {"via": "openai", "protocol": "api"}, {"via": "claude-code",
                                                            "protocol": "acp"}
        for body, run, own, want in [
                (self.VISION, None, listed(seat_a, seat_b), []),
                (self.VISION, None, listed(seat_a, api), refused),
                (self.VISION, listed(seat_a, api), None, refused),
                (self.VISION, listed(seat_a, api), seat_b, []),       # the task's own replaces it
                (self.VISION, None, listed(api, api | {"model": "openai/gpt-5.4"}), refused * 2),
                (self.VISION, None, listed(seat_a, {"via": "antigravity", "profile": "b"}), []),
                (self.URL, None, listed({"via": "codex"}, seat_b), refused),
                (self.URL, None, listed({"via": "codex"}, {"via": "x", "profile": "b"}), [])]:
            with self.subTest(body=body, run=run, own=own):
                self.assertEqual(self.errors(agent_vision_route_errors, body, run, own), want)
        for run, own, want in [
                (None, listed(claude, claude | {"model": "anthropic/claude-haiku-4-5"}), []),
                (None, listed(claude, seat_a), refused),
                (listed(claude, seat_a, seat_b), None, refused * 2),
                (listed(claude, seat_a), claude, []),
                (None, listed({"via": SEAT, "protocol": "acp"}, seat_a), refused * 2)]:
            with self.subTest(run=run, own=own):
                self.assertEqual(self.errors(agent_draw_route_errors, self.DRAW, run, own,
                                             seat("claude-code", "antigravity")), want)


if __name__ == "__main__":
    unittest.main()
