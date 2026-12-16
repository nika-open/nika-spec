#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Observation policy refusal and deferred-expression negative controls."""

import json
import re
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from http_response_core import CLASSES, accepts, findings

STDLIB = Path(__file__).resolve().parent.parent / "stdlib" / "builtins-v0.1.md"


def published_schema():
    """The JSON Schema of `response` the text publishes under « Accepted classes »."""
    text = STDLIB.read_text(encoding="utf-8").partition("**Accepted classes (normative)**")[2]
    return json.loads(re.search(r"```json\n(.*?)```", text, re.S)[1])


class ResponsePolicyTests(unittest.TestCase):
    def test_exact_named_statuses(self):
        self.assertEqual(findings({"accept": [200, 404]}), [])
        self.assertEqual(findings({"accept": [599]}), [])
        self.assertEqual(findings({"accept": list(range(200, 216))}), [])

    def test_malformed_policies(self):
        for value in [None, True, [], {}, {"accept": []}, {"accept": 404},
                      {"accept": [404, 404]}, {"accept": [404.0]}, {"accept": [True]},
                      {"accept": ["404"]}, {"accept": [199]}, {"accept": [600]},
                      {"accept": [-1]}, {"accept": [404], "headers": []},
                      {"accept": [404], "cookies": True},
                      {"accept": list(range(200, 217))}]:
            with self.subTest(value=value):
                self.assertTrue(findings(value))

    def test_classes(self):
        for accepted in [["2xx"], list(CLASSES), [200, "4xx"], ["4xx", 200, 399, 500],
                         [*range(200, 215), "4xx"]]:
            with self.subTest(accepted=accepted):
                self.assertEqual(findings({"accept": accepted}), [])
        for accepted in [["1xx"], ["0xx"], ["6xx"], ["4XX"], ["4xX"], ["40x"], ["xx"], ["4"], [""],
                         [" 4xx"], ["4xx\n"], ["400-499"], ["404"], "4xx", [["4xx"]],
                         [{"from": 400, "to": 599}], [{"from": 500, "to": 400}], ["4xx", "4xx"],
                         [404, "4xx"], ["4xx", 400], ["4xx", 499], ["2xx", "5xx", 503],
                         [*range(200, 216), "4xx"]]:
            with self.subTest(accepted=accepted):
                self.assertTrue(findings({"accept": accepted}))

    def test_a_class_accepts_its_hundred(self):
        # An invalid status, past 599, is processed as a 5xx; an interim one is in no class.
        for name, first, after in zip(CLASSES, (200, 300, 400, 500), (300, 400, 500, 1000)):
            accepted = [status for status in range(100, 1000) if accepts([name], status)]
            self.assertEqual(accepted, list(range(first, after)))
        self.assertTrue(findings({"accept": [999]}))
        self.assertTrue(accepts([404, "5xx"], 404))
        self.assertFalse(accepts([404, "5xx"], 405))

    def test_headers_and_tls_are_optional_booleans_beside_accept(self):
        for key in ("headers", "tls"):
            for value in [{"accept": [200], key: True}, {"accept": [200], key: False},
                          {"accept": [301, 200], key: True}]:
                with self.subTest(value=value):
                    self.assertEqual(findings(value), [])
            for value in [{"accept": [200], key: "yes"}, {"accept": [200], key: 1},
                          {"accept": [200], key: 0}, {"accept": [200], key: None},
                          {"accept": [200], key: {}}, {key: True}]:
                with self.subTest(value=value):
                    self.assertTrue(findings(value))
        self.assertEqual(len(findings({"accept": [200], "headers": 1, "tls": None})), 2)

    def test_the_published_schema_agrees(self):
        schema = published_schema()
        Draft202012Validator.check_schema(schema)
        valid = Draft202012Validator(schema).is_valid
        entries = [200, 404, 599, 199, 600, -1, 404.5, True, None, "404", "1xx", "6xx", "4XX", "40x",
                   "400-499", {"from": 400, "to": 499}, *CLASSES]
        policies = [None, True, [], {}, {"accept": []}, {"accept": 404}, {"accept": "4xx"},
                    {"accept": list(range(200, 216))}, {"accept": list(range(200, 217))},
                    {"accept": [200], "cookies": True}, {"tls": True},
                    *({"accept": [entry]} for entry in entries),
                    *({"accept": [404, entry]} for entry in entries if entry != "4xx"),
                    *({"accept": [200], key: value} for key in ("headers", "tls")
                      for value in (True, False, None, 0, 1, "yes", {}))]
        for policy in policies:
            with self.subTest(policy=policy):
                self.assertEqual(valid(policy), not findings(policy))
        # The two rules the text places beyond the schema.
        for policy in [{"accept": [404, "4xx"]}, {"accept": [404.0]}]:
            with self.subTest(policy=policy):
                self.assertTrue(valid(policy) and findings(policy))

    def test_dynamic_parts_are_unknown(self):
        for value in ["${{ inputs.response }}", {"accept": "${{ inputs.codes }}"},
                      {"accept": [200, "${{ inputs.code }}"]},
                      {"accept": [200], "headers": "${{ inputs.headers }}"},
                      {"accept": "${{ inputs.codes }}", "headers": True},
                      {"accept": ["4xx", "${{ inputs.code }}"], "tls": "${{ inputs.tls }}"}]:
            with self.subTest(value=value):
                self.assertEqual(findings(value), [])

    def test_unknown_never_hides_bad_literal_siblings(self):
        for value in [{"accept": ["${{ inputs.code }}", 99]},
                      {"accept": ["${{ inputs.code }}", 404, 404]},
                      {"accept": "${{ inputs.codes }}", "unknown": True},
                      {"accept": "${{ inputs.codes }}", "headers": "yes"},
                      {"accept": "${{ inputs.codes }}", "tls": "yes"},
                      {"accept": ["${{ inputs.code }}", "5xx", 503]},
                      {"accept": ["${{ inputs.code }}", "6xx"]},
                      {"accept": [200, 200], "headers": "${{ inputs.headers }}"}]:
            with self.subTest(value=value):
                self.assertTrue(findings(value))


if __name__ == "__main__":
    unittest.main()
