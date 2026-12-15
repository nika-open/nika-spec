#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The classification law (02 §Classification · §Decision models), pinned
executable: every refusal fires, every admitted shape stays admitted, and a
value the check cannot read is left to the run."""

import unittest

from classify_core import (answer_schema, classify_errors, findings, offered_keys,
                           options_findings, output_schema)

TWO = {"invoice": "asks for payment", "receipt": "confirms a payment"}


def codes(doc):
    return [e["code"] for e in classify_errors(doc)]


def task(**infer):
    return {"tasks": {"kind": {"infer": {"prompt": "p", **infer}}}}


class ShapeTests(unittest.TestCase):
    def test_admitted_shapes(self):
        for value in [{"options": TWO}, {"options": TWO, "none": False},
                      {"options": TWO, "none": True, "min_confidence": 0.7},
                      {"options": TWO, "min_confidence": 1},
                      {"options": {f"k{i}": "c" for i in range(32)}},
                      {"options": "${{ inputs.labels }}"},
                      {"options": {"ours": "sold by ${{ inputs.brand }}", "theirs": "x"}}]:
            with self.subTest(value=value):
                self.assertEqual(findings(value), [])

    def test_refused_shapes(self):
        for value, code in [
                (None, "NIKA-PARSE-019"), ([], "NIKA-PARSE-019"), ({}, "NIKA-PARSE-019"),
                ({"options": {"a": "x"}}, "NIKA-PARSE-019"),
                ({"options": {f"k{i}": "c" for i in range(33)}}, "NIKA-PARSE-019"),
                ({"options": {"Invoice": "x", "b": "y"}}, "NIKA-PARSE-019"),
                ({"options": {"product-page": "x", "b": "y"}}, "NIKA-PARSE-019"),
                ({"options": {1: "x", "b": "y"}}, "NIKA-PARSE-019"),
                ({"options": {"none": "x", "b": "y"}, "none": False}, "NIKA-PARSE-019"),
                ({"options": {"a": "", "b": "y"}}, "NIKA-PARSE-019"),
                ({"options": {"a": None, "b": "y"}}, "NIKA-PARSE-019"),
                ({"options": {"a": 3, "b": "y"}}, "NIKA-PARSE-019"),
                ({"options": None}, "NIKA-PARSE-019"),
                ({"options": "invoice, receipt"}, "NIKA-PARSE-019"),
                ({"options": "kinds: ${{ inputs.labels }}"}, "NIKA-PARSE-019"),
                ({"options": TWO, "none": "yes"}, "NIKA-PARSE-019"),
                ({"options": TWO, "none": None}, "NIKA-PARSE-019"),
                ({"options": TWO, "none": 1}, "NIKA-PARSE-019"),
                ({"options": TWO, "min_confidence": 0}, "NIKA-PARSE-019"),
                ({"options": TWO, "min_confidence": -0.1}, "NIKA-PARSE-019"),
                ({"options": TWO, "min_confidence": 1.01}, "NIKA-PARSE-019"),
                ({"options": TWO, "min_confidence": None}, "NIKA-PARSE-019"),
                ({"options": TWO, "min_confidence": True}, "NIKA-PARSE-019"),
                ({"options": TWO, "min_confidence": "0.7"}, "NIKA-PARSE-019"),
                ({"options": TWO, "min_confidence": "${{ inputs.floor }}"}, "NIKA-PARSE-019"),
                ({"options": TWO, "multi": True}, "NIKA-PARSE-005")]:
            with self.subTest(value=value):
                self.assertIn(code, [c for c, _ in findings(value)])

    def test_literal_siblings_judged_beside_a_template(self):
        found = findings({"options": "${{ inputs.labels }}", "none": "no", "extra": 1})
        self.assertEqual(sorted(c for c, _ in found), ["NIKA-PARSE-005", "NIKA-PARSE-019"])


class TaskTests(unittest.TestCase):
    def test_exclusive_contracts(self):
        self.assertIn("NIKA-PARSE-019",
                      codes(task(classify={"options": TWO}, schema={"type": "object"})))
        doc = task(classify={"options": TWO})
        doc["tasks"]["kind"]["returns"] = {"object": {"choice": "string"}}
        self.assertEqual(codes(doc), ["NIKA-TYPE-003"])
        self.assertEqual(codes(task(classify={"options": TWO})), [])

    def test_decision_model_answers_only_a_bounded_question(self):
        self.assertEqual(codes(task(model="mock/decision")), ["NIKA-INFER-008"])
        self.assertEqual(codes({"model": "mock/decision", **task()}), ["NIKA-INFER-008"])
        agent = {"tasks": {"loop": {"agent": {"prompt": "p", "model": "mock/decision"}}}}
        self.assertEqual(codes(agent), ["NIKA-INFER-008"])
        self.assertEqual(codes(task(model="mock/decision", classify={"options": TWO},
                                    system="s", max_tokens=64)), [])
        self.assertEqual(codes({"model": "mock/decision",
                                **task(model="mock/echo")}), [])

    def test_decision_model_refuses_what_its_interface_cannot_do(self):
        for field, value in [("temperature", 0.2), ("thinking", {"enabled": True}),
                             ("vision", [{"source": "url", "url": "https://example.com/a.png"}])]:
            with self.subTest(field=field):
                self.assertEqual(codes(task(model="mock/decision", classify={"options": TWO},
                                            **{field: value})), ["NIKA-INFER-008"])
                self.assertEqual(codes(task(model="mock/echo", classify={"options": TWO},
                                            **{field: value})), [])

    def test_a_model_that_renders_is_the_runs(self):
        self.assertEqual(codes(task(model="${{ inputs.model }}")), [])
        self.assertEqual(codes(task(model="${{ inputs.model }}", temperature=0.2,
                                    classify={"options": TWO})), [])

    def test_options_through_a_constant(self):
        one = {"const": {"labels": {"a": "x"}},
               **task(classify={"options": "${{ const.labels }}"})}
        self.assertEqual(codes(one), ["NIKA-INFER-008"])
        typed = {"const": {"labels": {"type": {"map": "string"}, "value": TWO}},
                 **task(classify={"options": "${{ const.labels }}"})}
        self.assertEqual(codes(typed), [])
        bare = {"const": {"labels": TWO}, **task(classify={"options": "${{ const.labels }}"})}
        self.assertEqual(codes(bare), [])
        self.assertEqual(codes(task(classify={"options": "${{ inputs.labels }}"})), [])


class ContractTests(unittest.TestCase):
    def test_offered_keys_in_code_point_order_none_last(self):
        self.assertEqual(offered_keys({"options": {"receipt": "x", "invoice": "y"}}),
                         ["invoice", "receipt", "none"])
        self.assertEqual(offered_keys({"options": TWO, "none": False}), ["invoice", "receipt"])
        self.assertIsNone(offered_keys({"options": "${{ inputs.labels }}"}))

    def test_the_closed_schema_a_generative_model_is_asked_with(self):
        self.assertEqual(answer_schema({"options": TWO, "none": False}), {
            "type": "object", "additionalProperties": False, "required": ["choice"],
            "properties": {"choice": {"type": "string", "enum": ["invoice", "receipt"]}}})
        self.assertIsNone(answer_schema({"options": "${{ inputs.labels }}"}))

    def test_output_shape_is_closed(self):
        shape = output_schema({"options": TWO})
        self.assertEqual(sorted(shape["properties"]), ["choice", "confidence", "probabilities"])
        self.assertIs(shape["additionalProperties"], False)
        self.assertEqual(sorted(shape["properties"]["probabilities"]["properties"]),
                         ["invoice", "none", "receipt"])
        rendered = output_schema({"options": "${{ inputs.labels }}"})
        self.assertNotIn("properties", rendered["properties"]["probabilities"])

    def test_rendered_options_meet_the_same_law(self):
        self.assertEqual(options_findings(TWO), [])
        for value in [None, "x", [], {"a": "x"}, {"none": "x", "b": "y"}, {"a": "", "b": "y"}]:
            with self.subTest(value=value):
                self.assertTrue(options_findings(value))


if __name__ == "__main__":
    unittest.main()
