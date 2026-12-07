#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2024-2026 SuperNovae Studio <contact@supernovae.studio>
"""Adversarial command-runner laws, using output doubles (no engine claim)."""
import contextlib
import importlib.util
import io
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "runtime_differential", pathlib.Path(__file__).with_name("runtime-differential.py"))
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def event(kind, **fields):
    return {"kind": kind, "fields": [{"key": k, "value": v} for k, v in fields.items()]}


def stream(value=1, attempts=1, status="success"):
    return [event("workflow_started"), event("task_completed" if status == "success" else "task_failed",
            task="a", outcome=json.dumps({"class": status, "payload": {
                "value": value, "attempts": attempts}})),
            event("workflow_completed" if status == "success" else "workflow_failed"),
            {"kind": "run_settled", "status": "succeeded" if status == "success" else "failed"}]


UNSEALED = "UNSEALED — no run_sealed frame: the run was not signed"
WITNESS = runner.WITNESS + ": the\n  permit witness is absent (NEP-0007)"
SEALED = {"tier": "sealed", "key_id": "k1", "source": "a trusted signer"}
FORGED_SEAL = {"tier": "forged", "reason": "the run_sealed signature does not verify"}
ANCHORED = {"tier": "anchored", "log_index": "17", "tree_size": "42",
            "gen_time": "2026-10-01T00:00:00Z"}
GAP = {"tier": "gap", "reason": "the checkpoint does not cover the head"}
UNRECORDED = "COST-REPLAY — unrecorded · the boot frame pins no pricing table"
REFUSED = "COST-REPLAY — REFUSED · the pinned pricing table is not this engine's"
REPLAYED = ("COST-REPLAY — the pinned pricing table is this engine's (pin)\n"
            "  the budget verdict re-judged from the journaled dollars (re-pricing)")
BROKEN = ["BROKEN at line 4 — recorded chain 0123 · computed 4567",
          "  every line from here on is unverified"]
BURIED = ["TAMPERED — 9 events · chain intact · head 0123abcd",
          "  the chain covers every line, and one of them is a SEAL with lines after it",
          "SEAL BURIED — the journal carries a run_sealed frame at line 8 with 1 line after it"]
LINE_BOUND = ["line 2 is 1048890 bytes — beyond the verifier's line bound (1048576 bytes)",
              "  the DoS class, refused before any parse (F-P1)"]
ROWS = [{"index": 0, "item": "a", "status": "failed"},
        {"index": 1, "item": "b", "status": "cancelled"}]
CLAIMS = ["clean", "finding", "incomplete", "forged", "refused"]


def ladder(trace, lines=(UNSEALED,), code=0, headline="intact", liveness=None, tier="ok",
           seal=None, anchor=None, replay=None, **extra):
    """A verify v1 ladder report, shaped as the reference engine projects it."""
    document = {"verify_version": 1, "trace": trace, "tier": tier, "exit": code,
                "chain": {"events": 9, "head": "0123abcd", "headline": headline,
                          "liveness": liveness},
                "seal": seal or {"tier": "unsealed"},
                "anchor": anchor or {"tier": "not-present"},
                "replay": replay or {"tier": "not-asked"}, "lines": list(lines)}
    document.update(extra)
    return document


def finish(trace, tier, code, lines, **extra):
    """A verify v1 non-ladder report: the base fields only."""
    document = {"verify_version": 1, "trace": trace, "tier": tier, "exit": code,
                "lines": list(lines)}
    document.update(extra)
    return document


def file_bound(trace, size=268435457, bound=268435456):
    return (f"{trace}: {size} bytes — over the journal bound ({bound} bytes · NEP-0012 law 1 · "
            "a file beyond it is not a run this engine produced)")


def projection(trace, items=ROWS, version=2, **extra):
    """A `trace outputs --json` document whose task `fan` carries `items`."""
    document = {"outputs_version": version, "trace": trace, "state": "completed",
                "liveness": None,
                "tasks": [{"id": "fan", "verb": "invoke", "status": "ok", "cause": "normal",
                           "error_code": None, "error_message": None, "recovered_from": None,
                           "integrity_source": None, "warning": None, "items": items}]}
    document.update(extra)
    return document


class RunJudgeLaws(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="nika-judge-law-")
        self.addCleanup(self.tmp.cleanup)
        self.fixture = pathlib.Path(self.tmp.name) / "case"
        self.fixture.mkdir()
        (self.fixture / "input.nika").write_text("nika: judge-law\n")

    def judge(self, output, expected=None, code=0):
        expected = expected or {"workflow_state": "success", "tasks": {
            "a": {"status": "success", "output": 1}}}
        (self.fixture / "expected-run.json").write_text(json.dumps(expected))
        raw = output if isinstance(output, str) else "\n".join(json.dumps(e) for e in output)
        with patch.object(runner.subprocess, "run") as invoke:
            invoke.return_value = subprocess.CompletedProcess([], code, raw, "")
            return runner.judge_run("output-double", self.fixture)

    def assert_rejected(self, *args, **kwargs):
        try:
            differences = self.judge(*args, **kwargs)
        except (ValueError, RuntimeError):
            return
        self.assertTrue(differences, "ambiguous or contradictory evidence agreed")

    def test_typed_json_equality_and_numeric_equivalence(self):
        for wanted, actual in [(1, True), (0, False), ({"x": [1]}, {"x": [True]}),
                               ([1, 2], [2, 1]), ("1", 1)]:
            with self.subTest(wanted=wanted, actual=actual):
                self.assert_rejected(stream(actual), {"tasks": {"a": {
                    "status": "success", "output": wanted}}})
        for wanted, actual in [(1, 1.0), ({"x": 1, "y": [2]}, {"y": [2.0], "x": 1.0})]:
            self.assertEqual(self.judge(stream(actual), {"tasks": {"a": {
                "status": "success", "output": wanted}}}), [])

    def test_attempts_are_integer_counts(self):
        for attempts in [True, 1.0, "1", -1]:
            with self.subTest(attempts=attempts):
                self.assert_rejected(stream(attempts=attempts), {"tasks": {
                    "a": {"status": "success", "attempts": 1}}})
        self.assertEqual(self.judge(stream(attempts=1)), [])

    def test_decimal_comparison_does_not_round_the_evidence(self):
        rows = stream()
        rows[1]["fields"][1]["value"] = (
            '{"class":"success","payload":{"value":1.00000000000000001,"attempts":1}}')
        self.assert_rejected(rows)
        for a, b in [("1.00000000000000001", "1"), ("1e-999", "0")]:
            self.assertFalse(runner.json_equal(runner.strict_json(a), runner.strict_json(b)))
        self.assertEqual(runner.json_text(runner.strict_json('{"x":[1.00000000000000001]}')),
                         '{"x":[1.00000000000000001]}')

    def test_contains_uses_json_for_non_strings(self):
        for value, text in [(True, "true"), ({"ok": True}, '"ok":true'), ([None], "null")]:
            self.assertEqual(self.judge(stream(value), {"tasks": {
                "a": {"status": "success", "output_contains": text}}}), [])
        self.assert_rejected(stream(True), {"tasks": {
            "a": {"status": "success", "output_contains": "True"}}})
        self.assertEqual(self.judge(stream("True"), {"tasks": {
            "a": {"status": "success", "output_contains": "True"}}}), [])

    def test_ambiguous_json_and_event_fields_never_overwrite(self):
        raw = "\n".join(json.dumps(e) for e in stream())
        for altered in [raw.replace('"kind": "task_completed"',
                                    '"kind": "task_failed", "kind": "task_completed"'),
                        raw + '\n{"kind":', raw + '\nnot-json',
                        raw.replace('"value": "a"', '"value": "b", "value": "a"')]:
            with self.subTest(raw=altered):
                self.assert_rejected(altered)
        for outcome in ['{"class":"failure","class":"success","payload":{"value":1}}',
                        '{"class":"success","payload":{"value":NaN}}',
                        '{"class":"success","payload":{"value":1e999}}', "{"]:
            rows = stream()
            rows[1]["fields"][1]["value"] = outcome
            self.assert_rejected(rows)
        rows = stream()
        rows[1]["fields"].insert(0, {"key": "task", "value": "other"})
        self.assert_rejected(rows)

    def test_terminal_claims_cannot_conflict_or_repeat(self):
        for index in [1, 2, 3]:
            rows = stream()
            rows.insert(index, rows[index])
            self.assert_rejected(rows)
        rows = stream()
        rows[1]["kind"] = "task_failed"
        self.assert_rejected(rows)
        rows = stream()
        rows[-1]["status"] = "failed"
        self.assert_rejected(rows)
        rows = stream()
        rows[1], rows[2] = rows[2], rows[1]
        self.assert_rejected(rows)
        self.assert_rejected(stream() + [{"error": {"code": "NIKA-X"}}])

    def test_exit_and_settlement_are_part_of_the_claim(self):
        for code in [-9, 139, 1]:
            self.assert_rejected(stream(), code=code)
        self.assert_rejected(stream()[:-1])
        self.assert_rejected(stream()[1:])
        failure = {"workflow_state": "failure", "tasks": {"a": {"status": "failure"}}}
        self.assert_rejected(stream(status="failure"), failure, code=0)
        self.assertEqual(self.judge(stream(status="failure"), failure, code=1), [])

    def test_invalid_layout_is_rejected_before_engine_call(self):
        (self.fixture / "expected-run.json").write_text('{"workflow_state":"success"}')
        for missing_input in [False, True]:
            extra = self.fixture / "expected-verify.json"
            if missing_input:
                extra.unlink()
                (self.fixture / "input.nika").unlink()
            else:
                extra.write_text('{"verdict":"forged"}')
            with patch.object(runner.subprocess, "run") as invoke:
                with self.assertRaises(runner.InvalidFixture):
                    runner.judge_run("output-double", self.fixture)
                invoke.assert_not_called()

    def test_misnamed_fixture_does_not_disappear_beside_valid_fixture(self):
        (self.fixture / "expected-run.json").write_text('{"workflow_state":"success"}')
        broken = self.fixture.parent / "misspelled"
        broken.mkdir()
        (broken / "input.nika").write_text("nika: misspelled\n")
        (broken / "expected-runs.json").write_text('{"workflow_state":"success"}')
        with patch.object(runner, "RUNTIME", self.fixture.parent), \
                patch.object(runner, "judge_run", return_value=[]), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(runner.main(["runner"]), 1)
        self.assertIn("FIXTURE-ERROR", output.getvalue())
        self.assertIn("misspelled", output.getvalue())

    def test_trace_assertion_names_cannot_be_silently_ignored(self):
        (self.fixture / "trace.ndjson").write_text("{}\n")
        for key, value in [("prolouge", {"absent": ["inputs"]}),
                           ("costReplay", "refused"), ("item", {"fan": []}),
                           ("route_identity", "unsupported-claim")]:
            with self.subTest(key=key):
                (self.fixture / "expected-verify.json").write_text(
                    json.dumps({"verdict": "clean", key: value}))
                with patch.object(runner.subprocess, "run") as invoke:
                    invoke.return_value = subprocess.CompletedProcess([], 0, "OK", "")
                    with self.assertRaises(runner.InvalidFixture):
                        runner.judge_trace("output-double", self.fixture)
                    invoke.assert_not_called()
        expected = {"verdict": "clean", "note": "descriptive only"}
        (self.fixture / "expected-verify.json").write_text(json.dumps(expected))
        report = ladder(str((self.fixture / "trace.ndjson").resolve()))
        with patch.object(runner.subprocess, "run") as invoke:
            invoke.return_value = subprocess.CompletedProcess([], 0, json.dumps(report), "")
            self.assertEqual(runner.judge_trace("output-double", self.fixture), [])
            invoke.assert_called_once()


class TraceDoorCase(unittest.TestCase):
    """One staged journal; every engine reply is an output double (no engine claim)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="nika-trace-door-")
        self.addCleanup(self.tmp.cleanup)
        self.fixture = pathlib.Path(self.tmp.name) / "case"
        self.fixture.mkdir()
        self.journal = self.fixture / "trace.ndjson"
        self.journal.write_text('{"kind":"workflow_started","fields":[]}\n')
        self.trace = str(self.journal.resolve())
        self.calls = []

    def reply(self, code, stdout="", stderr=""):
        """A command's output double: a dict is one compact document, and a dict on
        stderr is wrapped in the exact ENV frame."""
        if isinstance(stdout, dict):
            stdout = json.dumps(stdout)
        if isinstance(stderr, dict):
            stderr = "nika: " + json.dumps(stderr)
        return subprocess.CompletedProcess([], code, stdout, stderr)

    def outcome(self, expected, *replies):
        """The runner's class for this fixture; the issued commands land in self.calls."""
        (self.fixture / "expected-verify.json").write_text(json.dumps(expected))
        with patch.object(runner.subprocess, "run", side_effect=list(replies)) as invoke:
            try:
                differences = runner.judge_trace("output-double", self.fixture)
                result = "DIVERGE" if differences else "AGREE"
            except runner.UnsupportedFixture:
                result = "UNSUPPORTED"
            finally:
                self.calls = [call.args[0] for call in invoke.call_args_list]
        return result

    def verdict(self, verdict, code, stdout="", stderr="", **expected):
        return self.outcome({"verdict": verdict, **expected}, self.reply(code, stdout, stderr))

    def framed(self, verdict, code, document, **expected):
        """The P1 frame for this exit: stdout for 0, 2 and 5; `nika: ` on stderr for 3."""
        if code == 3:
            return self.verdict(verdict, code, "", document, **expected)
        return self.verdict(verdict, code, document, **expected)


class VerifyFamilyLaws(TraceDoorCase):
    """Each admitted family agrees with its own verdict and with no other."""

    def assert_only(self, verdict, code, document):
        for claim in CLAIMS:
            with self.subTest(tier=document["tier"], claim=claim):
                self.assertEqual(self.framed(claim, code, document),
                                 "AGREE" if claim == verdict else "DIVERGE")

    def test_passing_ladders_are_clean_or_finding(self):
        t = self.trace
        sealed = ["SEALED — the run_sealed signature verifies · key k1 (trusted)",
                  "ANCHORED — no sidecar (`nika trace anchor` notarizes the head)",
                  "REPLAYED — not attempted (pass --replay <fresh.ndjson>)"]
        anchored = ["SEALED — the run_sealed signature verifies · key k1 (trusted)",
                    "ANCHORED — rekor index 17 · checkpoint + inclusion proof verified offline\n"
                    "  rfc3161 gen_time 2026-10-01T00:00:00Z (the trusted time)",
                    "REPLAYED — not attempted (pass --replay <fresh.ndjson>)"]
        self.assert_only("clean", 0, ladder(t))
        self.assert_only("clean", 0, ladder(t, sealed, tier="sealed", seal=SEALED))
        self.assert_only("clean", 0, ladder(t, anchored, tier="anchored", seal=SEALED,
                                            anchor=ANCHORED))
        self.assert_only("finding", 0, ladder(t, [UNSEALED, WITNESS, UNRECORDED]))

    def test_incomplete_has_its_own_exit_and_a_liveness(self):
        for liveness in ["alive", "dead", "unknown"]:
            self.assert_only("incomplete", 5, ladder(
                self.trace, [UNSEALED, "the writer lease is no longer held (recorded pid 7)"], 5,
                headline="incomplete", liveness=liveness))

    def test_positive_forgery_reports(self):
        t = self.trace
        for document in [
            ladder(t, ["SEAL FORGED — the signature does not verify"], 2, seal=FORGED_SEAL),
            ladder(t, ["SEAL FORGED — the signature does not verify", "no liveness record"], 2,
                   headline="incomplete", liveness="unknown", seal=FORGED_SEAL),
            ladder(t, ["SEALED — the run_sealed signature verifies · key k1 (trusted)",
                       "ANCHOR FORGED — the checkpoint does not cover the head",
                       "  reported tier: SEALED (the anchor vouches for nothing)"], 2,
                   tier="sealed", seal=SEALED, anchor=GAP),
            finish(t, "broken", 2, BROKEN),
            finish(t, "buried-seal", 2, BURIED),
        ]:
            self.assert_only("forged", 2, document)

    def test_decode_bound_refusals(self):
        self.assert_only("refused", 2, finish(self.trace, "line-over-long", 2, LINE_BOUND))
        self.assert_only("refused", 3, finish(self.trace, "refused", 3, [file_bound(self.trace)]))


class EnvControlLaws(TraceDoorCase):
    """Known missing or unusable evidence agrees with no fixture verdict."""

    def test_env_classes_are_never_forged_or_refused(self):
        t = self.trace
        for document in [
            finish(t, "refused", 3, ["no trusted key: the keyring is unreadable"]),
            finish(t, "refused", 3, [file_bound(t, 10, 20)]),
            finish(t, "refused", 3, [file_bound("/elsewhere/trace.ndjson")]),
            finish(t, "refused", 3, [file_bound(t), "  a second line"]),
            finish(t, "unchained", 3, [f"unchained — {t} predates the chain (pre-0.96 journal)"]),
            finish(t, "empty", 3, [f"{t}: no events"]),
            finish(t, "unreadable", 3, [f"{t}:1: not a journal — the line is not valid JSON"]),
            ladder(t, ["SEAL UNATTRIBUTABLE — no trusted key"], 3,
                   seal={"tier": "unattributable", "reason": "no trusted key"}),
        ]:
            for claim in CLAIMS:
                with self.subTest(tier=document["tier"], lines=document["lines"], claim=claim):
                    self.assertEqual(self.framed(claim, 3, document), "DIVERGE")


class TransportLaws(TraceDoorCase):
    """One report in the frame its exit selects; nothing else is evidence."""

    def test_no_single_framed_report_is_never_a_verdict(self):
        report = json.dumps(finish(self.trace, "broken", 2, BROKEN))
        self.assertEqual(self.verdict("forged", 2, report), "AGREE")
        for code, stdout, stderr in [
            (2, "", ""), (2, " \n", ""), (2, "error: unexpected argument '--json'", ""),
            (2, "\n".join(BROKEN), ""), (2, report + report, ""), (2, report + "\ntrailer", ""),
            (2, "", report), (2, "", "nika: " + report), (2, report, "warning: a newer engine"),
            (2, "log: start\n" + report, ""), (1, report, ""), (4, report, ""),
            (139, report, ""),
        ]:
            with self.subTest(code=code, stdout=stdout[:30], stderr=stderr[:30]):
                self.assertEqual(self.verdict("forged", code, stdout, stderr), "DIVERGE")

    def test_the_env_frame_is_exact(self):
        report = json.dumps(finish(self.trace, "refused", 3, [file_bound(self.trace)]))
        for stdout, stderr in [("", "nika: " + report), ("", "nika: " + report + "\n\n"),
                               ("\n", "nika: " + report)]:
            with self.subTest(stdout=stdout, stderr=stderr[:20]):
                self.assertEqual(self.verdict("refused", 3, stdout, stderr), "AGREE")
        for stdout, stderr in [("", report), ("", "nika:" + report),
                               ("", "nika: nika: " + report), ("", " nika: " + report),
                               ("", "NIKA: " + report), ("", "warning\nnika: " + report),
                               ("", "nika: " + report + " tail"), (report, ""),
                               (report, "nika: " + report)]:
            with self.subTest(stdout=stdout[:20], stderr=stderr[:20]):
                self.assertEqual(self.verdict("refused", 3, stdout, stderr), "DIVERGE")

    def test_outer_whitespace_is_not_a_second_document(self):
        self.assertEqual(self.verdict("clean", 0, "\n " + json.dumps(ladder(self.trace)) + "\n\n"),
                         "AGREE")

    def test_signals_and_missing_engines_are_engine_errors(self):
        with self.assertRaises(RuntimeError):
            self.verdict("forged", -9, json.dumps(finish(self.trace, "broken", 2, BROKEN)))
        (self.fixture / "expected-verify.json").write_text('{"verdict":"clean"}')
        for failure in [FileNotFoundError("nika"), subprocess.TimeoutExpired(["nika"], 120)]:
            with self.subTest(failure=type(failure).__name__):
                with patch.object(runner.subprocess, "run", side_effect=failure):
                    with self.assertRaises(type(failure)):
                        runner.judge_trace("output-double", self.fixture)


class JsonEvidenceLaws(TraceDoorCase):
    """Strict JSON: one object, unique members at every depth, finite numbers, UTF-8."""

    def test_ambiguous_or_non_object_documents_never_agree(self):
        clean = json.dumps(ladder(self.trace))
        for stdout in [
            clean.replace('"tier": "ok"', '"tier": "broken", "tier": "ok"'),
            clean.replace('"headline": "intact"', '"headline": "torn", "headline": "intact"'),
            "[" + clean + "]", '"clean"', "null", "1",
            clean.replace('"events": 9', '"events": NaN'),
            clean.replace('"events": 9', '"events": Infinity'),
            clean.replace('"events": 9', '"events": 1e999'),
            clean.replace('"verify_version": 1', '"verify_version": true'),
            clean.replace('"verify_version": 1', '"verify_version": 1.0'),
            clean.replace('"verify_version": 1', '"verify_version": "1"'),
        ]:
            with self.subTest(stdout=stdout[:60]):
                self.assertEqual(self.verdict("clean", 0, stdout), "DIVERGE")
        for raw in [clean.encode() + b"\xff", b"\xef\xbb\xbf" + clean.encode()]:
            with self.subTest(raw=raw[:8]):
                self.assertEqual(self.verdict("clean", 0, raw), "DIVERGE")

    def test_another_version_is_unsupported_and_new_fields_are_additive(self):
        t = self.trace
        self.assertEqual(self.verdict("clean", 0, ladder(t, verify_version=2)), "UNSUPPORTED")
        self.assertEqual(self.verdict("clean", 0, ladder(t, producer={"build": "x"})), "AGREE")
        chain = {**ladder(t)["chain"], "head_full": "0123abcd" * 8}
        self.assertEqual(self.verdict("clean", 0, ladder(t, chain=chain)), "AGREE")


class IdentityAndTypeLaws(TraceDoorCase):
    """The report binds this journal and this exit, with every known field typed."""

    def test_subject_exit_and_fields_are_bound(self):
        t = self.trace
        base = ladder(t)
        other = str(pathlib.Path(self.tmp.name) / "other" / "trace.ndjson")
        for label, document in [
            ("same basename, another journal", ladder(other)),
            ("relative subject", ladder("trace.ndjson")),
            ("absent subject", {k: v for k, v in base.items() if k != "trace"}),
            ("boolean exit", ladder(t, code=False)),
            ("decimal exit", {**base, "exit": 0.0}),
            ("string exit", ladder(t, code="0")),
            ("another exit", ladder(t, code=2)),
            ("empty tier", ladder(t, tier="")),
            ("missing chain", {k: v for k, v in base.items() if k != "chain"}),
            ("missing seal", {k: v for k, v in base.items() if k != "seal"}),
            ("boolean events", {**base, "chain": {**base["chain"], "events": True}}),
            ("negative events", {**base, "chain": {**base["chain"], "events": -1}}),
            ("empty head", {**base, "chain": {**base["chain"], "head": ""}}),
            ("liveness on an intact chain", ladder(t, liveness="alive")),
            ("missing liveness", {**base, "chain": {k: v for k, v in base["chain"].items()
                                                    if k != "liveness"}}),
            ("scalar line", ladder(t, [UNSEALED, 1])),
            ("string lines", {**base, "lines": UNSEALED}),
            ("numeric tree size", ladder(t, tier="anchored", seal=SEALED,
                                         anchor={**ANCHORED, "tree_size": 42})),
            ("untyped seal key", ladder(t, tier="sealed",
                                        seal={"tier": "sealed", "key_id": 1, "source": "x"})),
        ]:
            with self.subTest(label=label):
                self.assertEqual(self.framed("clean", 0, document), "DIVERGE")


class ContradictionLaws(TraceDoorCase):
    """Typed legs, exit and owned lines must tell one story."""

    def test_contradictory_reports_never_agree(self):
        t = self.trace
        for label, code, document in [
            ("intact chain at exit 5", 5, ladder(t, code=5)),
            ("incomplete chain at exit 0", 0, ladder(t, headline="incomplete", liveness="dead")),
            ("incomplete sealed chain", 5, ladder(t, code=5, headline="incomplete",
                                                  liveness="dead", tier="sealed", seal=SEALED)),
            ("forged leg at exit 0", 0, ladder(t, ["SEAL FORGED — x"], seal=FORGED_SEAL)),
            ("forged leg without its line", 2, ladder(t, [UNSEALED], 2, seal=FORGED_SEAL)),
            ("refusing line beside a clean ladder", 0, ladder(t, [UNSEALED, "ANCHOR FORGED — x"])),
            ("headline line in a ladder", 0, ladder(t, [UNSEALED, "OK — 9 events · chain intact"])),
            ("bound report in a ladder", 0, ladder(t, [LINE_BOUND[0]])),
            ("attained tier above its seal", 0, ladder(t, tier="sealed")),
            ("required anchor", 3, ladder(t, code=3, tier="sealed", seal=SEALED,
                                          anchor={"tier": "required"})),
            ("replayed without --replay", 0, ladder(t, replay={"tier": "replayed"})),
            ("diverged without --replay", 2, ladder(t, code=2,
                                                    replay={"tier": "diverged", "reason": "x"})),
            ("not attempted without --replay", 0,
             ladder(t, replay={"tier": "not-attempted", "reason": "x"})),
            ("replayed top tier", 0, ladder(t, tier="replayed")),
            ("buried leg in a ladder", 2, ladder(t, ["SEAL BURIED — x"], 2,
                                                 seal={"tier": "buried", "line": 8, "trailing": 1})),
            ("broken report with a ladder", 2, finish(t, "broken", 2, BROKEN,
                                                      chain=ladder(t)["chain"])),
            ("broken report with an OK line", 2,
             finish(t, "broken", 2, BROKEN + ["OK — 9 events · chain intact"])),
            ("tampered report as an OK headline", 2,
             finish(t, "buried-seal", 2, ["OK — 9 events · chain intact", *BURIED[1:]])),
            ("buried report without its seal line", 2, finish(t, "buried-seal", 2, BURIED[:2])),
            ("broken family at exit 0", 0, finish(t, "broken", 0, BROKEN)),
            ("line bound within its bound", 2, finish(
                t, "line-over-long", 2,
                ["line 2 is 10 bytes — beyond the verifier's line bound (20 bytes)"])),
        ]:
            for claim in CLAIMS:
                with self.subTest(label=label, claim=claim):
                    self.assertEqual(self.framed(claim, code, document), "DIVERGE")

    def test_unknown_values_are_unsupported_never_guessed(self):
        t = self.trace
        for code, document in [
            (3, finish(t, "unknown", 3, [f"{t}: unknown verdict class"])),
            (3, finish(t, "a-newer-class", 3, ["?"])),
            (0, ladder(t, tier="unknown")),
            (0, ladder(t, replay={"tier": "unknown"})),
            (0, ladder(t, headline="frayed")),
            (5, ladder(t, code=5, headline="incomplete", liveness="dormant")),
            (0, ladder(t, seal={"tier": "half-sealed"})),
        ]:
            with self.subTest(document=document):
                self.assertEqual(self.framed("clean", code, document), "UNSUPPORTED")


class TornLaws(TraceDoorCase):
    """A torn tail is a valid observation that attests no lifecycle end."""

    def test_torn_never_discharges_a_lifecycle_claim(self):
        torn = ladder(self.trace, headline="torn")
        for journal in ['{"kind":"workflow_started"}\n{"kind":"workflow_completed"}\n{"kind":"ta',
                        '{"kind":"workflow_started"}\n{"kind":"ta']:
            self.journal.write_text(journal)
            for claim in CLAIMS:
                with self.subTest(journal=journal[-30:], claim=claim):
                    self.assertEqual(self.framed(claim, 0, torn),
                                     "UNSUPPORTED" if claim in ("clean", "finding", "incomplete")
                                     else "DIVERGE")

    def test_a_forged_seal_on_a_torn_chain_is_forged(self):
        self.assertEqual(self.framed("forged", 2, ladder(
            self.trace, ["SEAL FORGED — x"], 2, headline="torn", seal=FORGED_SEAL)), "AGREE")


class FindingLaws(TraceDoorCase):
    """The witness finding is a whole physical line of the report's own lines."""

    def test_finding_markers(self):
        t = self.trace
        for claim, code, document, stderr, result in [
            ("clean", 0, ladder(t), "", "AGREE"),
            ("finding", 0, ladder(t), "", "DIVERGE"),
            ("finding", 0, ladder(t, [UNSEALED, WITNESS]), "", "AGREE"),
            ("clean", 0, ladder(t, [UNSEALED, WITNESS]), "", "DIVERGE"),
            ("finding", 0, ladder(t, [UNSEALED + " · FINDING — inside"]), "", "DIVERGE"),
            ("clean", 0, ladder(t, [UNSEALED + " · FINDING — inside"]), "", "AGREE"),
            ("finding", 0, ladder(t), WITNESS, "DIVERGE"),
            ("finding", 0, ladder(t, [WITNESS, WITNESS]), "", "DIVERGE"),
            ("clean", 0, ladder(t, [UNSEALED, "FINDING — a newer requirement"]), "",
             "UNSUPPORTED"),
            ("forged", 2, ladder(t, ["SEAL FORGED — x", WITNESS], 2, seal=FORGED_SEAL), "",
             "AGREE"),
        ]:
            with self.subTest(claim=claim, lines=document["lines"], stderr=stderr[:10]):
                self.assertEqual(self.verdict(claim, code, document, stderr), result)


class CostReplayLaws(TraceDoorCase):
    """The budget leg is one marker of the report's own lines, its continuation in the
    same entry."""

    def test_three_classes_agree_only_with_themselves(self):
        legs = {"unrecorded": UNRECORDED, "refused": REFUSED, "replayed": REPLAYED}
        for wanted in legs:
            for actual, line in legs.items():
                with self.subTest(wanted=wanted, actual=actual):
                    self.assertEqual(self.framed("clean", 0, ladder(self.trace, [UNSEALED, line]),
                                                 cost_replay=wanted),
                                     "AGREE" if wanted == actual else "DIVERGE")

    def test_broken_or_foreign_cost_evidence_never_agrees(self):
        marker, phrase = REPLAYED.split("\n")
        for lines in [[UNSEALED], [marker], [marker, phrase], [marker + "\n\n" + phrase],
                      [phrase + "\n" + marker], [REPLAYED, REFUSED], [REPLAYED, REPLAYED],
                      ["COST-REPLAY — a newer class"], ["  " + REPLAYED],
                      [marker + "\n" + phrase.strip()]]:
            with self.subTest(lines=lines):
                self.assertEqual(self.framed("clean", 0, ladder(self.trace, lines),
                                             cost_replay="replayed"), "DIVERGE")
        self.assertEqual(self.verdict("clean", 0, ladder(self.trace, [UNSEALED, marker]), phrase,
                                      cost_replay="replayed"), "DIVERGE")
        self.assertEqual(self.framed("forged", 2, finish(self.trace, "broken", 2, BROKEN),
                                     cost_replay="unrecorded"), "DIVERGE")

    def test_a_refused_cost_leg_leaves_a_clean_chain_clean(self):
        self.assertEqual(self.framed("clean", 0, ladder(self.trace, [UNSEALED, REFUSED]),
                                     cost_replay="refused"), "AGREE")


class ItemProjectionLaws(TraceDoorCase):
    """Item tables come from `trace outputs` version 2; only `id` and `items` are read."""

    def judge_items(self, wanted, reply):
        return self.outcome({"verdict": "clean", "items": {"fan": wanted}},
                            self.reply(0, ladder(self.trace)), reply)

    def test_exact_rows_and_tables(self):
        t = self.trace
        swapped = [{"status": row["status"], "item": row["item"], "index": row["index"]}
                   for row in ROWS]
        for wanted, items in [(ROWS, ROWS), (None, None), ([], []), (ROWS, swapped)]:
            with self.subTest(wanted=wanted, items=items):
                self.assertEqual(self.judge_items(wanted, self.reply(0, projection(t, items))),
                                 "AGREE")
        for label, wanted, items in [
            ("an empty table is not an unrecorded one", None, []),
            ("an unrecorded table is not an empty one", [], None),
            ("a dropped row", ROWS, ROWS[:1]),
            ("reordered rows", ROWS, ROWS[::-1]),
            ("a boolean index", ROWS, [{**ROWS[0], "index": False}, ROWS[1]]),
            ("a string index", ROWS, [{**ROWS[0], "index": "0"}, ROWS[1]]),
            ("a relabelled status", ROWS, [ROWS[0], {**ROWS[1], "status": "never_started"}]),
        ]:
            with self.subTest(label=label):
                self.assertEqual(self.judge_items(wanted, self.reply(0, projection(t, items))),
                                 "DIVERGE")

    def test_only_a_bound_version_2_projection_is_read(self):
        t = self.trace
        self.assertEqual(self.judge_items(ROWS, self.reply(0, projection(t, version=1))),
                         "UNSUPPORTED")
        absent = projection(t)
        del absent["tasks"][0]["items"]
        doubled = projection(t)
        doubled["tasks"] = doubled["tasks"] * 2
        for label, wanted, reply in [
            ("a boolean version", ROWS, self.reply(0, projection(t, version=True))),
            ("a string version", ROWS, self.reply(0, projection(t, version="2"))),
            ("another journal", ROWS, self.reply(0, projection(self.tmp.name + "/trace.ndjson"))),
            ("a nonzero exit", ROWS, self.reply(3, "", "nika: cannot read the trace")),
            ("a warning beside it", ROWS, self.reply(0, projection(t), "warning: x")),
            ("a duplicate task", ROWS, self.reply(0, doubled)),
            ("an absent item field", None, self.reply(0, absent)),
            ("an absent task", ROWS, self.reply(0, projection(t, tasks=[]))),
            ("a scalar projection", ROWS, self.reply(0, "[]")),
        ]:
            with self.subTest(label=label):
                self.assertEqual(self.judge_items(wanted, reply), "DIVERGE")


class ItemEvidenceLaws(TraceDoorCase):
    """17 §Per-item evidence: a row keeps its own iteration's evidence, and an absent
    field is never zero. Fixtures 034 to 036 are synthetic; no engine claim."""

    ROOT = pathlib.Path(__file__).resolve().parents[1] / "conformance/tests/runtime/trace"
    EVIDENCE = ("duration_ms", "model_reported", "model_reported_source")

    def fixture_rows(self, name):
        path = next(self.ROOT.glob(f"{name}-*/expected-verify.json"))
        return runner.trace_expectation(path.read_text())["items"]["think"]

    def judge_items(self, wanted, items):
        return self.outcome({"verdict": "clean", "items": {"fan": wanted}},
                            self.reply(0, ladder(self.trace)),
                            self.reply(0, projection(self.trace, items)))

    def test_the_door_compares_each_rows_own_evidence(self):
        own, absent, failed = (self.fixture_rows(n) for n in ("034", "035", "036"))
        self.assertEqual(self.judge_items(absent, absent), "AGREE")
        for label, wanted, items in [
            ("a zero for an iteration that never started", absent,
             [*absent[:2], {**absent[2], "duration_ms": 0}]),
            ("an empty model for an iteration no session reported", absent,
             [absent[0], {**absent[1], "model_reported": "", "model_reported_source": "unspecified"},
              absent[2]]),
            ("a sibling's model copied onto a row", own,
             [own[0], {**own[1], "model_reported": own[0]["model_reported"]}]),
            ("the evidence of a failed row dropped", failed,
             [failed[0], {k: v for k, v in failed[1].items() if k not in self.EVIDENCE}]),
            ("the older row shape", own,
             [{k: v for k, v in row.items() if k not in self.EVIDENCE} for row in own]),
        ]:
            with self.subTest(label=label):
                self.assertEqual(self.judge_items(wanted, items), "DIVERGE")

    def test_the_item_evidence_fixtures_hold_their_rows(self):
        import hashlib
        fixtures = sorted(self.ROOT.glob("0[0-9][0-9]-item-seat-evidence-*/expected-verify.json"))
        self.assertEqual(len(fixtures), 3)
        for path in fixtures:
            with self.subTest(fixture=path.parent.name):
                expected = runner.trace_expectation(path.read_text())
                raw = path.with_name("trace.ndjson").read_bytes()
                previous = hashlib.sha256(b"nika-trace-v1").hexdigest()
                for line in raw.splitlines():
                    self.assertEqual(json.loads(line)["chain"], previous)
                    previous = hashlib.sha256(line).hexdigest()
                provenance = json.loads(path.with_name("provenance.json").read_text())
                self.assertEqual(provenance["trace_sha256"], hashlib.sha256(raw).hexdigest())
                self.assertIn("NOT an engine-produced", provenance["construction"])
                verify = provenance["derived_by"]["verify"]
                self.assertEqual((verify["argv"][1:3], verify["exit"]), (["trace", "verify"], 0))
                self.assertEqual(verify["verdict"], expected["verdict"])
                terminals = [
                    {f["key"]: f["value"] for f in event["fields"]}
                    for event in map(json.loads, raw.splitlines())
                    if event["kind"] in ("task_completed", "task_failed")
                    and {"key": "task", "value": "think"} in event["fields"]]
                self.assertEqual(len(terminals), 1)
                terminal = terminals[0]
                # The claim is the journal's own table, and the terminal folds no item's model.
                rows = json.loads(terminal["items"])
                self.assertEqual(rows, expected["items"]["think"])
                self.assertFalse({"model_reported", "model_reported_source"} & set(terminal))
                # A seat's terminal carries no numeric meter (02 bars them on subscription
                # inference), so none rides beside the rows either.
                self.assertFalse({"tokens", "cost_unpriced"} & set(terminal))
                for row in rows:
                    held = {key: row[key] for key in self.EVIDENCE if key in row}
                    # Absent is never zero: a row that never started holds none of the
                    # fields, and no row holds a placeholder for a fact it lacks.
                    if row["status"] == "never_started":
                        self.assertEqual(held, {})
                    # An abandoned iteration measured no time of its own.
                    if row["status"] == "cancelled":
                        self.assertNotIn("duration_ms", row)
                    self.assertEqual("model_reported" in row, "model_reported_source" in row)
                    if "model_reported" in row:
                        self.assertIsInstance(row["model_reported"], str)
                        self.assertTrue(row["model_reported"])
                        # The terminal's vocabulary, as the harness_media reader holds it.
                        self.assertIn(row["model_reported_source"], runner.trace_media.SOURCE)
                    if "duration_ms" in row:
                        self.assertIs(type(row["duration_ms"]), int)
                        self.assertGreaterEqual(row["duration_ms"], 0)
        own, absent, failed = (self.fixture_rows(n) for n in ("034", "035", "036"))
        self.assertTrue(all(set(self.EVIDENCE) <= set(row) for row in own))
        self.assertNotEqual(own[0]["model_reported"], own[1]["model_reported"])
        self.assertEqual([sorted(set(self.EVIDENCE) & set(row)) for row in absent],
                         [sorted(self.EVIDENCE), ["duration_ms"], []])
        self.assertEqual([row["status"] for row in absent], ["ok", "failed", "never_started"])
        self.assertEqual(failed[1]["status"], "failed")
        self.assertTrue(set(self.EVIDENCE) | {"code", "message"} <= set(failed[1]))


class SecondaryAssertionLaws(TraceDoorCase):
    """Independent assertions keep their own failures; none hides another."""

    def test_a_divergence_keeps_its_unsupported_notes(self):
        expected = {"verdict": "forged", "items": {"fan": ROWS}}
        (self.fixture / "expected-verify.json").write_text(json.dumps(expected))
        replies = [self.reply(0, ladder(self.trace)), self.reply(0, projection(self.trace,
                                                                               version=1))]
        with patch.object(runner.subprocess, "run", side_effect=replies):
            differences = runner.judge_trace("output-double", self.fixture)
        self.assertTrue(any(line.startswith("verdict:") for line in differences), differences)
        self.assertTrue(any(line.startswith("unsupported · items") for line in differences),
                        differences)

    def test_the_prologue_reads_the_frozen_journal(self):
        boot = {"kind": "workflow_started",
                "fields": [{"key": "inputs", "value": '{"qui":"cli-operator"}'}]}
        self.journal.write_text(json.dumps(boot) + "\n")
        report = self.reply(0, ladder(self.trace))
        for origins, result in [({"qui": "cli-operator"}, "AGREE"),
                                ({"qui": "api-caller"}, "DIVERGE")]:
            with self.subTest(origins=origins):
                self.assertEqual(self.outcome({"verdict": "clean",
                                               "prologue": {"input_origins": origins}}, report),
                                 result)


class InvocationLaws(TraceDoorCase):
    """Fixture errors issue no command; the doors are exactly the two JSON commands."""

    def test_invalid_expectations_issue_no_command(self):
        for raw in ['{"verdict":"clean","verdict":"forged"}', '{"verdict":"torn"}',
                    '{"verdict":"clean","items":{}}', '{"verdict":"clean","cost_replay":"maybe"}']:
            (self.fixture / "expected-verify.json").write_text(raw)
            with self.subTest(raw=raw), patch.object(runner.subprocess, "run") as invoke:
                with self.assertRaises(runner.InvalidFixture):
                    runner.judge_trace("output-double", self.fixture)
                invoke.assert_not_called()

    def test_exact_argv_on_one_canonical_path(self):
        t = self.trace
        self.assertTrue(pathlib.Path(t).is_absolute())
        self.assertEqual(self.outcome({"verdict": "clean"}, self.reply(0, ladder(t))), "AGREE")
        self.assertEqual(self.calls,
                         [["output-double", "trace", "verify", t, "--json", "--color", "never"]])
        self.assertEqual(self.outcome({"verdict": "clean", "items": {"fan": ROWS}},
                                      self.reply(0, ladder(t)), self.reply(0, projection(t))),
                         "AGREE")
        self.assertEqual(self.calls[1],
                         ["output-double", "trace", "outputs", t, "--json", "--color", "never"])


class MeasurementIntegrityLaws(TraceDoorCase):
    """Observations are joined only over the journal bytes they all read."""

    def changing(self, action):
        def double(argv, **kwargs):
            action()
            return self.reply(0, ladder(self.trace))
        return double

    def test_a_journal_changed_or_removed_is_no_measurement(self):
        (self.fixture / "expected-verify.json").write_text('{"verdict":"clean"}')
        for action in [lambda: self.journal.write_text('{"kind":"workflow_started"}\n{}\n'),
                       lambda: self.journal.unlink()]:
            self.journal.write_text('{"kind":"workflow_started","fields":[]}\n')
            with self.subTest(action=action), \
                    patch.object(runner.subprocess, "run", side_effect=self.changing(action)):
                with self.assertRaises(runner.InvalidMeasurement):
                    runner.judge_trace("output-double", self.fixture)

    def test_the_sweep_reports_an_invalid_measurement_loudly(self):
        (self.fixture / "expected-verify.json").write_text('{"verdict":"clean"}')
        rewrite = self.changing(lambda: self.journal.write_text("{}\n{}\n"))
        with patch.object(runner, "RUNTIME", self.fixture.parent), \
                patch.object(runner.subprocess, "run", side_effect=rewrite), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(runner.main(["runner"]), 1)
        self.assertIn("ENGINE-ERROR", output.getvalue())
        self.assertIn("changed", output.getvalue())


class LegMarkerLaws(TraceDoorCase):
    """A line that begins with a leg marker states that leg: it agrees with the typed leg, and a
    finish family states no leg but a buried seal's own."""

    def test_a_stated_leg_agrees_with_its_typed_leg(self):
        t = self.trace
        sealed = ["SEALED — the run_sealed signature verifies · key k1 (trusted)",
                  "ANCHORED — no sidecar (`nika trace anchor` notarizes the head)",
                  "REPLAYED — not attempted (pass --replay <fresh.ndjson>)"]
        for document in [
            ladder(t, ["SEALED — the run_sealed signature verifies · key k1 (trusted)"]),
            ladder(t, [UNSEALED, *sealed[1:]], tier="sealed", seal=SEALED),
            ladder(t, [sealed[0], "ANCHORED — rekor index 17 · checkpoint verified offline"],
                   tier="sealed", seal=SEALED),
            ladder(t, [UNSEALED, "REPLAYED — the journal re-executes identically"]),
            ladder(t, [UNSEALED, "ANCHORED — REQUIRED but no <trace>.anchor.json sidecar exists"]),
        ]:
            with self.subTest(lines=document["lines"]):
                self.assertEqual(self.framed("clean", 0, document), "DIVERGE")
        for document in [
            ladder(t),
            ladder(t, sealed, tier="sealed", seal=SEALED),
            ladder(t, [UNSEALED, "REPLAYED — not attempted (pass --replay <fresh.ndjson>)"]),
            ladder(t, []),
        ]:
            with self.subTest(lines=document["lines"]):
                self.assertEqual(self.framed("clean", 0, document), "AGREE")

    def test_a_finish_family_states_no_leg_but_its_own(self):
        t = self.trace
        for claim, document in [
            ("forged", finish(t, "broken", 2, [*BROKEN, "ANCHOR FORGED — contradictory diagnostic"])),
            ("forged", finish(t, "broken", 2, [*BROKEN, UNSEALED])),
            ("forged", finish(t, "buried-seal", 2, [*BURIED, "ANCHOR FORGED — x"])),
            ("forged", finish(t, "buried-seal", 2, [*BURIED, BURIED[2]])),
            ("refused", finish(t, "line-over-long", 2, [*LINE_BOUND, "SEAL FORGED — x"])),
        ]:
            with self.subTest(tier=document["tier"], lines=document["lines"]):
                self.assertEqual(self.framed(claim, 2, document), "DIVERGE")
        self.assertEqual(self.framed("forged", 2, finish(t, "broken", 2, BROKEN)), "AGREE")
        self.assertEqual(self.framed("forged", 2, finish(t, "buried-seal", 2, BURIED)), "AGREE")


class SeparateDoorLaws(unittest.TestCase):
    """Resume, receipt-explanation and energy expectations are validated as JSON
    before they are recognized as unsupported."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="nika-door-law-")
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.cases = 0

    def fixture(self, claim, text):
        # One fresh directory per case: an empty text must not reuse a parent.
        self.cases += 1
        directory = self.root / f"case-{self.cases:02d}"
        directory.mkdir()
        (directory / claim).write_text(text)
        return directory

    def test_malformed_expectations_are_fixture_errors(self):
        for claim in ["expected-resume.json", "expected-explain.json", "expected-energy.json"]:
            for text in ["{", '{"a": 1, "a": 2}', "[1]", '"text"', '{"x": NaN}', ""]:
                with self.subTest(claim=claim, text=text):
                    with self.assertRaises(runner.InvalidFixture):
                        runner.fixture_door(self.fixture(claim, text))

    def test_well_formed_expectations_are_unsupported_not_agreement(self):
        for claim in ["expected-resume.json", "expected-explain.json", "expected-energy.json"]:
            with self.subTest(claim=claim):
                with self.assertRaises(runner.UnsupportedFixture):
                    runner.fixture_door(self.fixture(claim, '{"note": "well-formed"}'))

    def test_the_sweep_reports_the_two_classes_apart(self):
        self.fixture("expected-resume.json", "{")
        self.fixture("expected-energy.json", "{}")
        with patch.object(runner, "RUNTIME", self.root), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(runner.main(["runner"]), 1)
        report = output.getvalue()
        self.assertIn("FIXTURE-ERROR", report)
        self.assertIn("UNSUPPORTED", report)


class HarnessMediaLaws(TraceDoorCase):
    """Journal receipt assertions only: doubled verifier, no model or storage call."""

    def image(self, storage="none"):
        value = {"schema": "nika/harness-image-observation@1", "source": "harness_reported",
                 "tool_call_id": "op", "mime_type": None, "received_bytes": None,
                 "blob": None, "storage": storage, "storage_failure": None,
                 "received_sha256": None, "reported_saved_path": "/must/not/be/opened.png",
                 "file_verified": False, "permission_evidence": "separate permit_checked frames"}
        if storage != "none":
            value.update(mime_type="image/png", received_bytes=3, received_sha256="a" * 64)
        if storage == "stored":
            value["blob"] = {"hash": "blake3:" + "b" * 64, "mime_type": "image/png", "size": 3}
        if storage == "failed":
            value["storage_failure"] = "store refused"
        return value

    def claim(self, image, count=1, complete=True):
        return {"a": {"observations": [{"attempt": 1, "iteration": None, "image": image}],
                      "terminal_count": count, "complete": complete,
                      "model": dict.fromkeys(runner.trace_media.MODEL_KEYS)}}

    def frames(self, image, count=1, **model):
        fields = {"task": "a", **model}
        if count is not None:
            fields["harness_media_count"] = count
        return [event("workflow_started"), event("task_started", task="a", attempt=1),
                event("agent_image_observed", task="a", attempt=1,
                      harness_image=json.dumps(image)), event("task_completed", **fields)]

    def read(self, frames, wanted):
        raw = ("\n".join(json.dumps(row) for row in frames) + "\n").encode()
        return runner.trace_media.compare_journal(raw, wanted, runner.strict_json, runner.json_equal)

    def test_path_only_is_observed_without_any_storage_or_file_claim(self):
        image = self.image()
        wanted = self.claim(image)
        runner.trace_media.validate_expected(wanted)
        with patch("builtins.open", side_effect=AssertionError("must not open paths")), \
                patch.object(pathlib.Path, "read_bytes", side_effect=AssertionError("must not open blobs")):
            self.assertEqual(self.read(self.frames(image), wanted), [])
        self.assertIsNone(wanted["a"]["observations"][0]["image"]["blob"])

    def test_receipt_states_remain_distinct_and_linked(self):
        for state in ["none", "unconfirmed", "failed", "stored"]:
            with self.subTest(state=state):
                image = self.image(state)
                wanted = self.claim(image)
                runner.trace_media.validate_expected(wanted)
                self.assertEqual(self.read(self.frames(image), wanted), [])
        self.assertTrue(self.read(self.frames(self.image("unconfirmed")),
                                  self.claim(self.image("stored"))))

    def test_missing_blob_never_supports_stored_evidence(self):
        bad = self.image("stored")
        bad["blob"] = None
        self.assertFalse(runner.trace_media.image_valid(bad))
        self.assertTrue(self.read(self.frames(bad), self.claim(self.image("stored"))))
        wanted = self.claim(bad, complete=False)
        wanted["a"]["observations"] = [None]
        runner.trace_media.validate_expected(wanted)
        self.assertEqual(self.read(self.frames(bad), wanted), [])

    def test_failed_or_skipped_terminal_can_close_observations_without_claiming_success(self):
        for terminal in ["task_failed", "task_skipped"]:
            with self.subTest(terminal=terminal):
                frames = self.frames(self.image("failed"))
                frames[-1]["kind"] = terminal
                self.assertEqual(self.read(frames, self.claim(self.image("failed"))), [])

    def test_storage_link_requires_size_digest_and_mime_consistency(self):
        for key, value in [("hash", "a" * 64), ("size", 4), ("size", True),
                           ("mime_type", "image/jpeg")]:
            with self.subTest(key=key, value=value):
                bad = self.image("stored")
                bad["blob"][key] = value
                self.assertFalse(runner.trace_media.image_valid(bad))
        for key, value in [("received_bytes", True), ("received_sha256", "xyz"),
                           ("file_verified", True), ("source", "file_verified"),
                           ("inline_bytes", "forbidden")]:
            bad = self.image("stored")
            bad[key] = value
            self.assertFalse(runner.trace_media.image_valid(bad))

    def folder_image(self, storage="stored"):
        value = self.image(storage)
        value.update(source="seat_session_folder", tool_call_id=None, mime_type="image/jpeg",
                     reported_saved_path=None, file_verified=True, seat="antigravity",
                     folder_entry="boat_1784808566588.jpg", file_mtime_ms=1784808566588,
                     request_tool_call_id="brief-1")
        if value["blob"] is not None:
            value["blob"]["mime_type"] = "image/jpeg"
        return value

    def test_a_saved_image_names_the_path_it_was_written_at(self):
        for source in [self.image("stored"), self.folder_image()]:
            with self.subTest(source=source["source"]):
                for declared in ["/abs/out/boat.jpg", "~/out/boat.jpg", "./out/boat-2.jpg"]:
                    self.assertTrue(runner.trace_media.image_valid(dict(source, saved_path=declared)))
                image = dict(source, saved_path="out/boat.jpg")
                self.assertTrue(runner.trace_media.image_valid(image))
                wanted = self.claim(image)
                runner.trace_media.validate_expected(wanted)
                self.assertEqual(self.read(self.frames(image), wanted), [])
                for path in ["", "out/a\x00b.jpg", None, 3, ["out/boat.jpg"]]:
                    self.assertFalse(runner.trace_media.image_valid(dict(image, saved_path=path)))
        self.assertFalse(runner.trace_media.image_valid(dict(self.image(), saved_path="out/a.png")))

    def test_a_session_folder_image_is_its_own_closed_receipt(self):
        for storage in ["stored", "failed", "unconfirmed"]:
            with self.subTest(storage=storage):
                image = self.folder_image(storage)
                self.assertTrue(runner.trace_media.image_valid(image))
                wanted = self.claim(image)
                runner.trace_media.validate_expected(wanted)
                self.assertEqual(self.read(self.frames(image), wanted), [])
        self.assertTrue(runner.trace_media.image_valid(
            dict(self.folder_image(), request_tool_call_id=None)))
        self.assertFalse(runner.trace_media.image_valid(self.folder_image("none")))
        for key, value in [("tool_call_id", "op"), ("reported_saved_path", "/x.jpg"),
                           ("file_verified", False), ("seat", "codex"), ("seat", None),
                           ("seat", ["antigravity"]), ("mime_type", ["image/jpeg"]),
                           ("mime_type", "image/gif"), ("mime_type", None),
                           ("received_bytes", 0), ("received_bytes", 6 * 1024 * 1024 + 1),
                           ("folder_entry", ""), ("folder_entry", "."), ("folder_entry", ".."),
                           ("folder_entry", "sub/boat.jpg"), ("folder_entry", "a\x00b"),
                           ("folder_entry", "x" * 766), ("file_mtime_ms", -1),
                           ("file_mtime_ms", True), ("file_mtime_ms", 2 ** 64),
                           ("request_tool_call_id", 7), ("request_tool_call_id", ""),
                           ("request_tool_call_id", "x" * 769), ("source", "seat_folder")]:
            with self.subTest(key=key, value=value):
                bad = self.folder_image()
                bad[key] = value
                self.assertFalse(runner.trace_media.image_valid(bad))
        for key in ["seat", "folder_entry", "file_mtime_ms", "request_tool_call_id"]:
            bad = self.folder_image()
            del bad[key]
            self.assertFalse(runner.trace_media.image_valid(bad))
            self.assertFalse(runner.trace_media.image_valid(dict(self.image("stored"),
                                                                **{key: self.folder_image()[key]})))
        self.assertEqual(self.folder_image()["received_bytes"], 3)
        self.assertEqual(self.read(self.frames(self.folder_image(), count=1),
                                   self.claim(self.folder_image(), count=1)), [])

    def drawn_image(self, storage="stored"):
        value = self.image(storage)
        value.update(schema="nika/harness-image-observation@2", source="engine_draw",
                     tool_call_id="nika-draw-1", mime_type="image/png",
                     reported_saved_path=None, file_verified=False, model="openai/gpt-image-2")
        return value

    def test_an_image_the_engine_drew_is_its_own_closed_receipt(self):
        # 17 §Harness image observations: an image the engine drew through its own tool
        # (02 §Harness images `draw:`) carries the id of its request record and its model.
        for storage in ["stored", "failed", "unconfirmed"]:
            with self.subTest(storage=storage):
                image = self.drawn_image(storage)
                self.assertTrue(runner.trace_media.image_valid(image))
                wanted = self.claim(image)
                runner.trace_media.validate_expected(wanted)
                self.assertEqual(self.read(self.frames(image), wanted), [])
        self.assertTrue(runner.trace_media.image_valid(
            dict(self.drawn_image(), saved_path="./out/banner.png")))
        self.assertFalse(runner.trace_media.image_valid(self.drawn_image("none")))
        for key, value in [("tool_call_id", None), ("tool_call_id", "op"),
                           ("tool_call_id", "nika-draw-0"), ("tool_call_id", "nika-draw-"),
                           ("reported_saved_path", "/x.png"), ("file_verified", True),
                           ("mime_type", None), ("mime_type", "image/svg+xml"),
                           ("received_bytes", 0), ("model", None), ("model", "gpt-image-2"),
                           ("model", "acme/gpt-image-2"), ("model", "openai/"),
                           ("model", "openai/gpt image"), ("model", "openai/gpt$x"),
                           ("source", "engine"),
                           ("schema", "nika/harness-image-observation@1")]:
            with self.subTest(key=key, value=value):
                bad = self.drawn_image()
                bad[key] = value
                self.assertFalse(runner.trace_media.image_valid(bad))
        bad = self.drawn_image()
        del bad["model"]
        self.assertFalse(runner.trace_media.image_valid(bad))
        self.assertFalse(runner.trace_media.image_valid(dict(self.image("stored"),
                                                            model="openai/gpt-image-2")))

    def test_absent_or_mismatched_terminal_count_is_incomplete(self):
        for count in [None, 0, 2]:
            with self.subTest(count=count):
                wanted = self.claim(self.image(), count=count, complete=False)
                runner.trace_media.validate_expected(wanted)
                self.assertEqual(self.read(self.frames(self.image(), count=count), wanted), [])
                self.assertTrue(self.read(self.frames(self.image(), count=count),
                                          self.claim(self.image())))

    def test_malformed_and_oversized_observations_cannot_be_complete(self):
        for raw in ["{", '[]', '{"source":"x","source":"y"}', " " * (64 * 1024 + 1)]:
            with self.subTest(raw=raw[:30]):
                frames = self.frames(self.image())
                frames[2] = event("agent_image_observed", task="a", attempt=1, harness_image=raw)
                wanted = self.claim(self.image(), complete=False)
                wanted["a"]["observations"] = [None]
                self.assertEqual(self.read(frames, wanted), [])
                self.assertTrue(self.read(frames, self.claim(self.image())))

    def test_new_attempt_resets_the_observation_leg(self):
        frames = self.frames(self.image("failed"))
        frames += self.frames(self.image("stored"))[1:]
        frames[4] = event("task_started", task="a", attempt=2)
        frames[5] = event("agent_image_observed", task="a", attempt=2,
                          harness_image=json.dumps(self.image("stored")))
        wanted = self.claim(self.image("stored"))
        wanted["a"]["observations"][0]["attempt"] = 2
        self.assertEqual(self.read(frames, wanted), [])

    def test_image_after_terminal_and_duplicate_terminal_leave_incomplete(self):
        frames = self.frames(self.image())
        frames.append(frames[-1])
        self.assertEqual(self.read(frames, self.claim(self.image(), complete=False)), [])
        frames = self.frames(self.image())
        frames[2], frames[3] = frames[3], frames[2]
        self.assertEqual(self.read(frames, self.claim(self.image(), complete=False)), [])

    def test_model_selection_is_not_served_identity(self):
        wanted = self.claim(self.image())
        wanted["a"]["model"].update(model_reported="selected-model", model_reported_source="confirmed_selection")
        frames = self.frames(self.image(), model_reported="selected-model",
                             model_reported_source="confirmed_selection")
        self.assertEqual(self.read(frames, wanted), [])
        frames[-1]["fields"].append({"key": "model_served", "value": "selected-model"})
        self.assertTrue(self.read(frames, wanted))

    def test_unknown_and_mistyped_expectations_refuse_before_any_engine_call(self):
        mutations = [lambda x: x["a"].update(complte=True),
                     lambda x: x["a"].update(terminal_count=True),
                     lambda x: x["a"].update(complete=1),
                     lambda x: x["a"].update(terminal_count=None),
                     lambda x: x["a"]["model"].update(model_served="selected-model"),
                     lambda x: x["a"]["model"].update(model_reported_source="guessed"),
                     lambda x: x["a"]["observations"][0].update(attempt=0),
                     lambda x: x["a"]["observations"][0].update(iteration=True)]
        for mutate in mutations:
            wanted = self.claim(self.image())
            mutate(wanted)
            with self.assertRaises(runner.InvalidFixture):
                self.outcome({"verdict": "clean", "harness_media": wanted})
            self.assertEqual(self.calls, [])

    def test_duplicate_fields_and_absent_task_do_not_agree(self):
        frames = self.frames(self.image())
        frames[2]["fields"].append({"key": "task", "value": "a"})
        self.assertTrue(self.read(frames, self.claim(self.image())))
        self.assertTrue(self.read([event("workflow_started")], self.claim(self.image())))

    def test_full_command_door_still_requires_native_verifier(self):
        self.journal.write_text("\n".join(json.dumps(x) for x in self.frames(self.image())) + "\n")
        expected = {"verdict": "clean", "harness_media": self.claim(self.image())}
        self.assertEqual(self.outcome(expected, self.reply(0, ladder(self.trace))), "AGREE")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][1:3], ["trace", "verify"])
        self.assertEqual(self.outcome(expected, self.reply(0, {})), "DIVERGE")
        self.assertEqual(self.outcome(expected, self.reply(2, finish(self.trace, "broken", 2, BROKEN))), "DIVERGE")

    def test_media_fixtures_have_exact_receipt_expectations_and_valid_link_bytes(self):
        import hashlib
        root = pathlib.Path(__file__).resolve().parents[1] / "conformance/tests/runtime/trace"
        fixtures = sorted(root.glob("0[0-9][0-9]-image-*/expected-verify.json"))
        self.assertGreaterEqual(len(fixtures), 9)
        for path in fixtures:
            with self.subTest(fixture=path.parent.name):
                expected = runner.trace_expectation(path.read_text())
                raw = path.with_name("trace.ndjson").read_bytes()
                self.assertEqual(runner.trace_media.compare_journal(
                    raw, expected["harness_media"], runner.strict_json, runner.json_equal), [])
                previous = hashlib.sha256(b"nika-trace-v1").hexdigest()
                for line in raw.splitlines():
                    self.assertEqual(json.loads(line)["chain"], previous)
                    previous = hashlib.sha256(line).hexdigest()
                provenance = json.loads(path.with_name("provenance.json").read_text())
                self.assertEqual(provenance["trace_sha256"], hashlib.sha256(raw).hexdigest())
                self.assertIn("NOT an engine-produced", provenance["construction"])

    def test_the_session_folder_fixture_carries_the_frames_17_requires(self):
        # 17 §Harness image folder reads, §Harness image requests, §Harness sessions: the
        # folder image of an agent task follows its session frame and its folder read, and
        # its request id joins a record written right after that call's row.
        import hashlib
        root = pathlib.Path(__file__).resolve().parents[1] / "conformance/tests/runtime/trace"
        fixture = root / "033-image-session-folder"
        events = [json.loads(line) for line in (fixture / "trace.ndjson").read_bytes().splitlines()]
        think = [(index, event["kind"], {f["key"]: f["value"] for f in event["fields"]})
                 for index, event in enumerate(events)
                 if any(f == {"key": "task", "value": "think"} for f in event["fields"])]
        kinds = [kind for _, kind, _ in think]
        self.assertEqual(kinds, ["task_scheduled", "task_started", "agent_session_opened",
                                 "agent_tool_call_observed", "agent_image_request_observed",
                                 "agent_image_folder_read", "agent_image_observed",
                                 "task_completed"])
        fields = {kind: values for _, kind, values in think}
        self.assertTrue(fields["task_started"]["note"].startswith("agent · "))
        self.assertTrue(all(fields[kind]["attempt"] == 1 for kind in kinds[2:7]))
        session = json.loads(fields["agent_session_opened"]["harness_session"])
        self.assertEqual(set(session), {"schema", "session_id"})
        self.assertEqual(session["schema"], "nika/harness-session@1")
        self.assertRegex(session["session_id"], r"^[A-Za-z0-9._-]{1,128}$")
        row = json.loads(fields["agent_tool_call_observed"]["harness_tool_call"])
        claim = {"think": {"calls": [{"attempt": 1, "iteration": None, "call": row}],
                           "not_recorded": None, "decisions": []}}
        raw = (fixture / "trace.ndjson").read_bytes()
        self.assertEqual(runner.trace_tool_calls.compare_journal(
            raw, claim, runner.strict_json, runner.json_equal), [])
        request = json.loads(fields["agent_image_request_observed"]["harness_image_request"])
        self.assertEqual(set(request), {"schema", "source", "tool_call_id", "recognizer",
                                        "prompt_role", "prompt", "prompt_bytes", "prompt_cut",
                                        "in_sent_prompt", "status"})
        self.assertEqual((request["recognizer"], request["prompt_role"]),
                         ("antigravity.image_subagent", "subagent_brief"))
        self.assertEqual(request["prompt_bytes"], len(request["prompt"].encode("utf-8")))
        self.assertEqual((request["tool_call_id"], request["status"]),
                         (row["tool_call_id"], row["status"]))
        folder = json.loads(fields["agent_image_folder_read"]["harness_image_folder"])
        self.assertEqual(set(folder), {"schema", "seat", "state", "listed", "new_entries",
                                       "stale", "images", "not_examined", "skipped",
                                       "skipped_more"})
        self.assertEqual((folder["schema"], folder["seat"], folder["state"]),
                         ("nika/harness-image-folder@1", "antigravity", "read"))
        self.assertEqual(folder["images"] + folder["not_examined"] + len(folder["skipped"])
                         + folder["skipped_more"], folder["new_entries"])
        self.assertGreaterEqual(folder["listed"], folder["new_entries"] + folder["stale"])
        image = json.loads(fields["agent_image_observed"]["harness_image"])
        self.assertEqual(image["request_tool_call_id"], request["tool_call_id"])
        self.assertEqual(folder["images"], fields["task_completed"]["harness_media_count"])
        # The receipt digests complete image bytes: a JPEG from its start marker to its end
        # marker, with a frame header (02 §Harness images).
        provenance = json.loads((fixture / "provenance.json").read_text())
        data = bytes.fromhex(provenance["image_bytes"]["hex"])
        self.assertEqual((image["received_bytes"], image["received_sha256"]),
                         (len(data), hashlib.sha256(data).hexdigest()))
        self.assertEqual((data[:2], data[-2:]), (b"\xff\xd8", b"\xff\xd9"))
        self.assertIn(b"\xff\xc0", data)
        self.assertEqual(image["mime_type"], "image/jpeg")
        self.assertTrue(image["saved_path"].endswith(".jpg"))

    def test_the_second_request_record_says_reported_references_apart_from_unreported(self):
        # 17 §Harness image requests: an @2 record holds fifteen keys; its references are
        # session paths, at most 16, or null with both counts when its recognizer reads none;
        # every judgement is recomputed from the inputs the fixture's provenance records.
        root = pathlib.Path(__file__).resolve().parents[1] / "conformance/tests/runtime/trace"
        keys = {"schema", "source", "tool_call_id", "recognizer", "prompt_role", "prompt",
                "prompt_bytes", "prompt_cut", "in_sent_prompt", "status", "verbatim",
                "matched_prefix_bytes", "references", "references_more", "references_outside"}
        roles = {"codex.image_generation": "revised_prompt",
                 "antigravity.image_subagent": "subagent_brief",
                 "antigravity.generate_image": "tool_prompt"}
        seen = {}
        for name in ("037-image-request-references", "038-image-request-references-unreported"):
            with self.subTest(fixture=name):
                events = [json.loads(line)
                          for line in (root / name / "trace.ndjson").read_bytes().splitlines()]
                fields = {event["kind"]: {f["key"]: f["value"] for f in event["fields"]}
                          for event in events}
                row = json.loads(fields["agent_tool_call_observed"]["harness_tool_call"])
                request = json.loads(
                    fields["agent_image_request_observed"]["harness_image_request"])
                image = json.loads(fields["agent_image_observed"]["harness_image"])
                inputs = json.loads((root / name / "provenance.json").read_text())["inputs"]
                self.assertEqual(set(request), keys)
                self.assertEqual(request["schema"], "nika/harness-image-request-observation@2")
                self.assertEqual(roles[request["recognizer"]], request["prompt_role"])
                self.assertEqual((request["tool_call_id"], request["status"]),
                                 (row["tool_call_id"], row["status"]))
                self.assertEqual(image["request_tool_call_id"], request["tool_call_id"])
                text, sent = request["prompt"], inputs["sent_prompts"]
                self.assertFalse(request["prompt_cut"])
                self.assertEqual(request["prompt_bytes"], len(text.encode("utf-8")))
                self.assertEqual(
                    (request["in_sent_prompt"], request["verbatim"],
                     request["matched_prefix_bytes"]),
                    (bool(text) and any(text in prompt for prompt in sent),
                     request_verbatim(text, sent), request_matched_prefix(text, sent)))
                self.assertLessEqual(request["matched_prefix_bytes"], request["prompt_bytes"])
                judged = (request["references"], request["references_more"],
                          request["references_outside"])
                raw_input = inputs["raw_input"]
                if request["recognizer"] == "antigravity.generate_image":
                    self.assertEqual(row["title"], "Run generate_image")
                    self.assertEqual(raw_input["Prompt"], text)
                    self.assertEqual(row["raw_input_bytes"], len(json.dumps(
                        raw_input, separators=(",", ":"), sort_keys=True,
                        ensure_ascii=False).encode("utf-8")))
                    self.assertEqual(judged, request_references(
                        raw_input["ImagePaths"], inputs["session_directory"]))
                else:
                    self.assertIsNone(raw_input)
                    self.assertEqual(judged, (None, None, None))
                seen[request["recognizer"]] = request
        tool = seen["antigravity.generate_image"]
        self.assertEqual(tool["references"],
                         ["style/boat.png", "refs/sea.png", "refs/waves/crest.png"])
        self.assertEqual((tool["references_more"], tool["references_outside"]), (0, 2))
        self.assertEqual((tool["verbatim"], tool["matched_prefix_bytes"]), (False, 61))
        self.assertEqual(seen["antigravity.image_subagent"]["verbatim"], True)

    def test_an_engine_draw_records_each_call_it_answers_and_observes_each_image_it_drew(self):
        # 02 §Harness images `draw:` · 17 §Harness image requests and observations: each call
        # of the engine's own tool writes one @3 nika.draw record, drawn or refused; each drawn
        # image one engine_draw observation joined to its record; a call past `max:` and a call
        # whose reference is no session path are refused with no image; a seat that refuses
        # the server fails the task NIKA-INFER-001 before any session frame. 17 §Harness
        # tool-call observations: a seat's ask about the engine's tool has its decision, the
        # one permit_checked frame of the task, and the seat's asked row joins it.
        root = pathlib.Path(__file__).resolve().parents[1] / "conformance/tests/runtime/trace"
        keys = {"schema", "source", "tool_call_id", "recognizer", "prompt_role", "prompt",
                "prompt_bytes", "prompt_cut", "in_sent_prompt", "status", "verbatim",
                "matched_prefix_bytes", "references", "references_more", "references_outside",
                "request_sent"}
        seen, reads_of = {}, {}
        for name in ("039-image-engine-draw", "040-image-engine-draw-past-max",
                     "041-image-engine-draw-reference-outside",
                     "042-image-engine-draw-mount-refused", "043-image-engine-draw-asked",
                     "044-image-engine-draw-reference-denied",
                     "045-image-engine-draw-reference-admitted"):
            with self.subTest(fixture=name):
                events = [json.loads(line)
                          for line in (root / name / "trace.ndjson").read_bytes().splitlines()]
                think = [(event["kind"], {f["key"]: f["value"] for f in event["fields"]})
                         for event in events
                         if any(f == {"key": "task", "value": "think"} for f in event["fields"])]
                inputs = json.loads((root / name / "provenance.json").read_text())["inputs"]
                draw, sent = inputs["draw"], inputs["sent_prompts"]
                self.assertEqual(set(draw), {"model", "max", "save"})
                boot = {f["key"]: f["value"] for f in events[0]["fields"]}
                self.assertIn("nika:image_generate", json.loads(boot["permits_json"])["tools"])
                records, images, drawn, decisions, rows, reads = [], [], {}, [], [], []
                for kind, values in think:
                    if kind == "agent_image_request_observed":
                        record = json.loads(values["harness_image_request"])
                        self.assertEqual(set(record), keys)
                        self.assertTrue(runner.trace_media.request_valid(record))
                        # a drawn call's request was sent; a refused one says whether it was
                        if record["status"] == "completed":
                            self.assertTrue(record["request_sent"])
                        self.assertEqual(
                            (record["schema"], record["source"], record["recognizer"],
                             record["prompt_role"]),
                            ("nika/harness-image-request-observation@3", "engine_served",
                             "nika.draw", "tool_prompt"))
                        self.assertEqual(record["tool_call_id"],
                                         f"nika-draw-{len(records) + 1}")
                        self.assertIn(record["status"], {"completed", "failed"})
                        text = record["prompt"]
                        self.assertFalse(record["prompt_cut"])
                        self.assertEqual(record["prompt_bytes"], len(text.encode("utf-8")))
                        self.assertEqual(
                            (record["in_sent_prompt"], record["verbatim"],
                             record["matched_prefix_bytes"]),
                            (bool(text) and any(text in prompt for prompt in sent),
                             request_verbatim(text, sent), request_matched_prefix(text, sent)))
                        self.assertEqual(values["attempt"], 1)
                        records.append(record)
                    elif kind == "agent_image_observed":
                        image = json.loads(values["harness_image"])
                        self.assertTrue(runner.trace_media.image_valid(image))
                        self.assertEqual((image["source"], image["model"]),
                                         ("engine_draw", draw["model"]))
                        # an image follows the record of the call that drew it
                        self.assertEqual(image["tool_call_id"], records[-1]["tool_call_id"])
                        self.assertEqual(records[-1]["status"], "completed")
                        self.assertEqual(image.get("saved_path"), draw["save"])
                        drawn[image["tool_call_id"]] = image
                        images.append(image)
                    elif kind == "permit_checked" and values["plane"] == "fs":
                        # a reference read judged against permits.fs.read, before its record
                        self.assertEqual(set(values), {"task", "plane", "gate", "decision", "why",
                                                       "attempt"})
                        self.assertTrue(values["gate"].startswith("fs.read "))
                        self.assertIn(values["decision"], {"allow", "deny"})
                        reads.append(values)
                    elif kind == "permit_checked":
                        # the engine's answer to an ask about its own tool: its decision names
                        # the rule that serves the tool, never a path or a prompt
                        self.assertEqual(set(values), {"task", "plane", "gate", "decision", "why",
                                                       "tool_call_id", "attempt"})
                        self.assertEqual((values["plane"], values["gate"], values["decision"],
                                          values["attempt"]),
                                         ("tool", "nika:image_generate", "allow", 1))
                        self.assertIn("images.draw", values["why"])
                        self.assertNotIn("/", values["why"])
                        self.assertFalse(any(line in values["why"] for prompt in sent
                                             for line in prompt.splitlines() if line))
                        decisions.append(values)
                    elif kind == "agent_tool_call_observed":
                        row = json.loads(values["harness_tool_call"])
                        # a row joins the decisions written before it by attempt, item and id
                        key = (values["attempt"], values.get("iteration"), row["tool_call_id"])
                        joined = [d for d in decisions
                                  if (d["attempt"], d.get("iteration"), d["tool_call_id"]) == key]
                        self.assertEqual(len(joined), 1 if row["asked"] else 0)
                        rows.append(row)
                    self.assertNotEqual(kind, "agent_image_folder_read")
                # every decision is joined by one asked row, and every asked row has one
                self.assertEqual(len(decisions), sum(1 for row in rows if row["asked"]))
                completed = [r for r in records if r["status"] == "completed"]
                self.assertEqual([r["tool_call_id"] for r in completed], list(drawn))
                self.assertLessEqual(len(completed), draw["max"])
                # max: bounds the calls whose request was sent, as their records say
                self.assertLessEqual(sum(1 for r in records if r["request_sent"]), draw["max"])
                if any(read["decision"] == "deny" for read in reads):
                    self.assertEqual([(r["status"], r["request_sent"]) for r in records[-1:]],
                                     [("failed", False)])
                for record in records:
                    if record["references"] is not None:
                        self.assertEqual(
                            (record["references"], record["references_more"],
                             record["references_outside"]),
                            request_references(inputs["references"][record["tool_call_id"]],
                                               inputs["session_directory"]))
                    if record["references_outside"]:
                        self.assertEqual(record["status"], "failed")
                kind, terminal = think[-1]
                self.assertEqual(terminal["harness_media_count"], len(images))
                if kind == "task_completed":
                    output = json.loads(terminal["output"])
                    self.assertEqual([(e["index"], e["sha256"], e["path"])
                                      for e in output["images"]],
                                     [(n, i["received_sha256"], i.get("saved_path"))
                                      for n, i in enumerate(images)])
                seen[name] = ([k for k, _ in think], records)
                reads_of[name] = reads
        self.assertEqual([(r["status"], r["request_sent"])
                          for r in seen["040-image-engine-draw-past-max"][1]],
                         [("completed", True), ("failed", False)])
        outside = seen["041-image-engine-draw-reference-outside"][1]
        self.assertEqual([(r["references"], r["references_outside"]) for r in outside],
                         [([], 1)])
        kinds, records = seen["042-image-engine-draw-mount-refused"]
        self.assertEqual((kinds, records), (["task_scheduled", "task_started", "task_failed"], []))
        lines = (root / "042-image-engine-draw-mount-refused" / "trace.ndjson").read_bytes()
        failed = [{f["key"]: f["value"] for f in event["fields"]}
                  for event in map(json.loads, lines.splitlines())
                  if event["kind"] == "task_failed"]
        self.assertEqual(len(failed), 1)
        error = json.loads(failed[0]["outcome"])["payload"]["error"]
        self.assertEqual((error["code"], error["transient"]), ("NIKA-INFER-001", False))
        asked = root / "043-image-engine-draw-asked"
        kinds, records = seen[asked.name]
        self.assertEqual(kinds, ["task_scheduled", "task_started", "agent_session_opened",
                                 "permit_checked", "agent_image_request_observed",
                                 "agent_image_observed", "agent_tool_call_observed",
                                 "task_completed"])
        self.assertEqual([r["status"] for r in records], ["completed"])
        claim = runner.trace_expectation(
            (asked / "expected-verify.json").read_text())["harness_tool_calls"]
        self.assertEqual(runner.trace_tool_calls.compare_journal(
            (asked / "trace.ndjson").read_bytes(), claim, runner.strict_json, runner.json_equal),
            [])
        think = claim["think"]
        self.assertEqual([row["call"]["asked"] for row in think["calls"]], [True])
        self.assertEqual([(d["plane"], d["decision"], d["rows"]) for d in think["decisions"]],
                         [("tool", "allow", [0])])
        # 044: a reference outside permits.fs.read is a security boundary: its read's deny frame,
        # the call's record (no request sent), then the task fails NIKA-SEC-004
        denied = "044-image-engine-draw-reference-denied"
        kinds, records = seen[denied]
        self.assertEqual(kinds, ["task_scheduled", "task_started", "agent_session_opened",
                                 "permit_checked", "agent_image_request_observed", "task_failed"])
        self.assertEqual([r["decision"] for r in reads_of[denied]], ["deny"])
        self.assertEqual([(r["status"], r["request_sent"], r["references"]) for r in records],
                         [("failed", False, ["other/palette.png"])])
        lines = (root / denied / "trace.ndjson").read_bytes()
        failed = [{f["key"]: f["value"] for f in event["fields"]}
                  for event in map(json.loads, lines.splitlines())
                  if event["kind"] == "task_failed"]
        error = json.loads(failed[0]["outcome"])["payload"]["error"]
        self.assertEqual((error["code"], error["transient"]), ("NIKA-SEC-004", False))
        # 045: an admitted reference: its read's allow frame before the record, the image drawn
        admitted = "045-image-engine-draw-reference-admitted"
        kinds, records = seen[admitted]
        self.assertEqual(kinds, ["task_scheduled", "task_started", "agent_session_opened",
                                 "permit_checked", "agent_image_request_observed",
                                 "agent_image_observed", "task_completed"])
        self.assertEqual([r["decision"] for r in reads_of[admitted]], ["allow"])
        self.assertEqual([(r["status"], r["request_sent"], r["references"]) for r in records],
                         [("completed", True, ["refs/palette.png"])])

    def test_an_image_request_record_carries_its_version_s_keys_and_sources(self):
        # 17 §Harness image requests: a record a harness reported is @2 (or an earlier @1); a
        # nika.draw record is @3 alone, with request_sent; any other pairing is malformed.
        base = {"source": "harness_reported", "tool_call_id": "c", "recognizer":
                "codex.image_generation", "prompt_role": "revised_prompt", "prompt": "",
                "prompt_bytes": None, "prompt_cut": False, "in_sent_prompt": False,
                "status": "completed", "verbatim": False, "matched_prefix_bytes": None,
                "references": None, "references_more": None, "references_outside": None}
        two = {**base, "schema": "nika/harness-image-request-observation@2"}
        drawn = {**base, "schema": "nika/harness-image-request-observation@3",
                 "source": "engine_served", "recognizer": "nika.draw",
                 "prompt_role": "tool_prompt", "tool_call_id": "nika-draw-1",
                 "request_sent": True}
        valid = runner.trace_media.request_valid
        self.assertTrue(valid(two))
        self.assertTrue(valid(drawn))
        self.assertFalse(valid({**two, "source": "engine_served"}))
        self.assertFalse(valid({**two, "recognizer": "nika.draw"}))
        self.assertFalse(valid({**drawn, "schema": "nika/harness-image-request-observation@2"}))
        self.assertFalse(valid({**drawn, "source": "harness_reported"}))
        self.assertFalse(valid({k: v for k, v in drawn.items() if k != "request_sent"}))
        self.assertFalse(valid({**drawn, "request_sent": "yes"}))
        self.assertFalse(valid({**two, "request_sent": True}))

    def test_an_engine_draw_observation_is_its_own_version(self):
        # 17 §Harness image observations: an image the engine drew is the @2 observation, the
        # only one that names engine_draw and holds model; a @1 one naming either is malformed.
        root = pathlib.Path(__file__).resolve().parents[1] / "conformance/tests/runtime/trace"
        expected = json.loads((root / "039-image-engine-draw" / "expected-verify.json")
                              .read_text())
        image = expected["harness_media"]["think"]["observations"][0]["image"]
        self.assertTrue(runner.trace_media.image_valid(image))
        self.assertFalse(runner.trace_media.image_valid(
            {**image, "schema": "nika/harness-image-observation@1"}))
        self.assertFalse(runner.trace_media.image_valid({**image, "model": "mock/m$x"}))

    def test_a_link_below_the_session_directory_counts_its_references_outside(self):
        # 17 §Session paths: a component a later `..` drops is read too, since the image tool
        # resolves through it, and a read that fails but for absence counts outside.
        paths = ["/work/project/style/boat.png", "/work/project/style/../refs/sea.png",
                 "/srv/shared/palette.png", "refs//waves/./crest.png",
                 "/work/project/../project/rope.png", 7, "", "/work/project", "."]
        absent = request_references(paths, "/work/project")
        self.assertEqual(absent, (["style/boat.png", "refs/sea.png", "refs/waves/crest.png"],
                                  0, 6))
        linked = request_references(paths, "/work/project",
                                    lambda path: "link" if path == "/work/project/style"
                                    else "absent")
        self.assertEqual(linked, (["refs/waves/crest.png"], 0, 8))
        present = {"/work/project/refs": "dir", "/work/project/refs/a.png": "file",
                   "/work/project/style": "dir"}
        found = request_references(["refs/a.png", "/work/project/style/../refs/a.png"],
                                   "/work/project", lambda path: present.get(path, "absent"))
        self.assertEqual(found, (["refs/a.png", "refs/a.png"], 0, 0))
        self.assertEqual(request_references(["/work/project/a.png"], "/work/./x/../project/"),
                         (["a.png"], 0, 0))
        refused = request_references(["refs/a.png"], "/work/project",
                                     lambda path: "error" if path == "/work/project/refs"
                                     else "absent")
        self.assertEqual(refused, ([], 0, 1))
        many = request_references([f"r/{n}.png" for n in range(18)] + ["x" * 513],
                                  "/work/project")
        self.assertEqual((len(many[0]), many[1], many[2]), (16, 3, 0))

    def test_only_the_references_17_bounds_are_judged_and_the_counts_add_up(self):
        # 17 §Session paths: the first 64 references, each string of at most 1,024 bytes as
        # named, are judged; any other is counted in references_more, never outside, and no
        # path of it is read.
        reads = []

        def lstat(path):
            reads.append(path)
            return "absent"

        paths = [f"r/{n}.png" for n in range(63)] + ["/srv/x.png", "/srv/past.png",
                                                     "r/past.png", 7]
        got = request_references(paths, "/work/project", lstat)
        self.assertEqual((len(got[0]), got[1], got[2]), (16, 47 + 3, 1))
        self.assertEqual(len(got[0]) + got[1] + got[2], len(paths))
        self.assertNotIn("/work/project/r/past.png", reads)
        self.assertEqual(len(reads), 63 * 2)
        reads.clear()
        long_named = "a/../" * 205 + "b.png"
        self.assertEqual(len(long_named.encode("utf-8")), 1030)
        under = "a/../" * 203 + "b.png"
        got = request_references([long_named, under], "/work/project", lstat)
        self.assertEqual(got, (["b.png"], 1, 0))
        self.assertEqual(len(reads), 203 + 1)
        wide = "x/../" * 120 + "c" * 400 + ".png"
        self.assertGreater(len(wide.encode("utf-8")), 512)
        self.assertEqual(request_references([wide], "/work/project"), (["c" * 400 + ".png"], 0, 0))

    def test_lines_and_bytes_judge_the_text_as_17_defines_them(self):
        # 17 §Lines and bytes: a final line feed opens no line, a blank text is verbatim
        # nowhere, and the matched prefix ends on a scalar boundary of the text.
        self.assertTrue(request_verbatim("abc\n", ["abc\nmore"]))
        self.assertTrue(request_verbatim("b  \r\nc", ["a\nb\nc\t\n"]))
        self.assertFalse(request_verbatim("  ", ["  \nx"]))
        self.assertFalse(request_verbatim("\n", ["\n\n"]))
        self.assertFalse(request_verbatim("", [""]))
        self.assertFalse(request_verbatim("b", ["ab"]))
        self.assertEqual(request_matched_prefix("café", ["cafè"]), 3)
        self.assertEqual(request_matched_prefix("b c", ["a b\nb d"]), 2)
        self.assertEqual(request_matched_prefix("x", ["ax"]), 0)
        # Neither judgement implies the other.
        self.assertEqual((request_verbatim("abc\n", ["abc"]),
                          request_matched_prefix("abc\n", ["abc"])), (True, 3))
        self.assertEqual((request_verbatim("A small", ["A small boat"]),
                          request_matched_prefix("A small", ["A small boat"])), (False, 7))

def request_lines(text):
    """17 §Lines and bytes: the lines of a text; a final line feed opens no further line."""
    if text == "":
        return []
    parts = text.split("\n")
    return parts[:-1] if text.endswith("\n") else parts


def request_trimmed(text):
    return [line.rstrip(" \t\r") for line in request_lines(text)]


def request_verbatim(text, sent):
    want = request_trimmed(text)
    if not any(want):
        return False
    return any(have[i:i + len(want)] == want
               for have in map(request_trimmed, sent)
               for i in range(len(have) - len(want) + 1))


def request_matched_prefix(text, sent):
    data, best = text.encode("utf-8"), 0
    for prompt in sent:
        held = prompt.encode("utf-8")
        for start in [0] + [i + 1 for i, byte in enumerate(held) if byte == 0x0A]:
            common = 0
            for a, b in zip(data, held[start:]):
                if a != b:
                    break
                common += 1
            while common < len(data) and data[common] & 0xC0 == 0x80:
                common -= 1
            best = max(best, common)
    return best


def request_session_path(reference, session, lstat):
    """17 §Session paths: the session path a reference is, or None when it counts outside."""
    if not isinstance(reference, str):
        return None
    base = []
    for part in session.split("/"):
        if part == "..":
            base = base[:-1]
        elif part not in ("", "."):
            base.append(part)
    so_far = [] if reference.startswith("/") else list(base)

    def inside(parts):
        return len(parts) > len(base) and parts[:len(base)] == base

    for part in reference.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if so_far:
                so_far.pop()
            if so_far[:len(base)] != base:
                return None
            continue
        so_far.append(part)
        if inside(so_far) and lstat("/" + "/".join(so_far)) in ("link", "error"):
            return None
    return "/".join(so_far[len(base):]) if inside(so_far) else None


REQUEST_JUDGED = 64
REQUEST_NAMED_BYTES = 1024


def request_references(paths, session, lstat=lambda path: "absent"):
    """The references, references_more and references_outside a list of paths gives: only the
    first 64, each string of at most 1,024 bytes as named, are judged (17 §Session paths)."""
    listed, more, outside = [], 0, 0
    for index, path in enumerate(paths):
        if index >= REQUEST_JUDGED or (isinstance(path, str)
                                       and len(path.encode("utf-8")) > REQUEST_NAMED_BYTES):
            more += 1
            continue
        kept = request_session_path(path, session, lstat)
        if kept is None:
            outside += 1
        elif len(kept.encode("utf-8")) <= 512 and len(listed) < 16:
            listed.append(kept)
        else:
            more += 1
    return listed, more, outside


class HarnessToolCallLaws(TraceDoorCase):
    """The seat's own tool-call rows: doubled verifier, no seat, adapter or path access."""

    def call(self, **changes):
        value = {"schema": "nika/harness-tool-call-observation@1", "source": "harness_reported",
                 "tool_call_id": "cmd-1", "kind": "execute", "title": "git status",
                 "title_bytes": 10, "title_cut": False, "status": "completed",
                 "locations": ["src/a.rs"], "locations_more": 0, "raw_input_bytes": 27,
                 "raw_output_bytes": None, "updates": 1, "asked": False}
        value.update(changes)
        return value

    def claim(self, calls, not_recorded=None, decisions=(), iteration=None):
        return {"a": {"calls": [call if call is None or call == "withheld" else
                                {"attempt": 1, "iteration": iteration, "call": call}
                                for call in calls],
                      "not_recorded": not_recorded, "decisions": list(decisions)}}

    def row(self, call, **fields):
        value = call if isinstance(call, str) else json.dumps(call)
        fields.setdefault("attempt", 1)
        return event("agent_tool_call_observed", task="a", harness_tool_call=value, **fields)

    def count(self, left_out=44, **fields):
        fields.setdefault("attempt", 1)
        return event("agent_tool_call_observed", task="a",
                     harness_tool_calls_not_recorded=left_out, **fields)

    def frames(self, *rows):
        return [event("workflow_started"), event("task_started", task="a"), *rows,
                event("task_completed", task="a")]

    def read(self, frames, wanted):
        raw = ("\n".join(json.dumps(row) for row in frames) + "\n").encode()
        return runner.trace_tool_calls.compare_journal(raw, wanted, runner.strict_json,
                                                       runner.json_equal)

    def broken(self, frames, wanted):
        differences = self.read(frames, wanted)
        return any("breaks the rows' law" in line for line in differences)

    def full(self):
        return [self.row(self.call(tool_call_id=f"r{n}")) for n in range(256)]

    def test_a_reported_call_is_read_without_opening_its_paths(self):
        wanted = self.claim([self.call()])
        runner.trace_tool_calls.validate_expected(wanted)
        with patch("builtins.open", side_effect=AssertionError("must not open paths")):
            self.assertEqual(self.read(self.frames(self.row(self.call())), wanted), [])
        self.assertTrue(self.read(self.frames(self.row(self.call(status="failed"))), wanted))

    def test_the_count_frame_is_last_after_256_rows_and_never_a_call(self):
        rows = [self.call(tool_call_id=f"r{n}") for n in range(256)]
        frames = self.frames(*self.full(), self.count())
        self.assertEqual(self.read(frames, self.claim(rows, not_recorded=44)), [])
        self.assertTrue(self.read(frames, self.claim(rows)))
        self.assertTrue(self.read(frames, self.claim(rows, not_recorded=43)))
        early = self.frames(self.row(self.call()), self.count())
        zero = self.frames(*self.full(), self.count(0))
        second = self.frames(*self.full(), self.count(), self.count(1))
        after = self.frames(*self.full(), self.count(), self.row(self.call()))
        past = self.frames(*self.full(), self.row(self.call()))
        unstamped = self.frames(*self.full(), self.count(attempt=None))
        for case, bad in enumerate([early, zero, second, after, past, unstamped]):
            with self.subTest(case=case):
                self.assertTrue(self.broken(bad, self.claim(rows, not_recorded=44)))

    def test_a_frame_with_both_keys_or_neither_breaks_the_law(self):
        both = event("agent_tool_call_observed", task="a", attempt=1,
                     harness_tool_call=json.dumps(self.call()),
                     harness_tool_calls_not_recorded=1)
        neither = event("agent_tool_call_observed", task="a", attempt=1)
        for frame in (both, neither):
            with self.subTest(frame=len(frame["fields"])):
                self.assertTrue(self.broken(self.frames(frame), self.claim([self.call()])))

    def test_a_row_after_the_terminal_or_before_the_start_breaks_the_law(self):
        late = self.frames(self.row(self.call()))
        late.append(self.row(self.call(tool_call_id="late")))
        self.assertTrue(self.broken(late, self.claim([self.call()])))
        unstarted = [event("workflow_started"), self.row(self.call())]
        self.assertTrue(self.broken(unstarted, self.claim([self.call()])))
        for terminal in ("task_completed", "task_failed", "task_skipped", "task_cancelled"):
            with self.subTest(terminal=terminal):
                frames = [event("workflow_started"), event("task_started", task="a"),
                          event(terminal, task="a"), self.row(self.call())]
                self.assertTrue(self.broken(frames, self.claim([self.call()])))
        for terminal in ("workflow_completed", "workflow_failed", "workflow_cancelled"):
            with self.subTest(terminal=terminal):
                frames = [event("workflow_started"), event("task_started", task="a"),
                          event(terminal), self.row(self.call())]
                self.assertTrue(self.broken(frames, self.claim([self.call()])))
        paused = [event("workflow_started"), event("task_started", task="a"),
                  self.row(self.call()), event("workflow_paused", task="a"),
                  self.row(self.call(tool_call_id="late"))]
        self.assertTrue(self.broken(paused, self.claim([self.call()])))
        self.assertEqual(self.read(paused[:-1], self.claim([self.call()])), [],
                         "rows before the pause frame are read")

    def test_a_broken_law_stays_named_after_a_later_start(self):
        early = [event("workflow_started"), self.row(self.call()), event("task_started", task="a"),
                 event("task_completed", task="a")]
        self.assertTrue(self.broken(early, self.claim([])), "a start does not clear it")
        legs = self.frames(*self.full(), self.count(), self.count(1))
        legs[-1:-1] = [event("task_started", task="a"), self.row(self.call())]
        self.assertTrue(self.broken(legs, self.claim([self.call()])),
                        "an earlier leg's violation survives the next leg")
        again = self.frames(self.row(self.call()))
        again += [event("workflow_started"), event("task_started", task="a"),
                  self.row(self.call()), event("task_completed", task="a")]
        again.insert(4, self.row(self.call(tool_call_id="late")))
        self.assertTrue(self.broken(again, self.claim([self.call()])),
                        "nor does a later run in the same journal")

    def test_an_ask_joins_its_row_by_attempt_item_and_id(self):
        decision = event("permit_checked", task="a", plane="exec", gate="execute · git",
                         decision="allow", why="permits.exec covers `git`",
                         tool_call_id="cmd-1", attempt=1)
        other = event("permit_checked", task="a", plane="agent", gate="session", decision="allow",
                      why="confined", attempt=1)
        frames = self.frames(other, decision, self.row(self.call(asked=True)))
        joined = {"tool_call_id": "cmd-1", "plane": "exec", "decision": "allow", "attempt": 1,
                  "iteration": None, "rows": [0]}
        wanted = self.claim([self.call(asked=True)], decisions=[joined])
        self.assertEqual(self.read(frames, wanted), [])
        self.assertTrue(self.read(frames, self.claim([self.call(asked=True)])))
        unjoined = dict(joined, rows=[])
        self.assertTrue(self.read(frames, self.claim([self.call(asked=True)],
                                                     decisions=[unjoined])))
        retried = self.frames(dict(decision, fields=[*decision["fields"][:-1],
                                                     {"key": "attempt", "value": 2}]),
                              self.row(self.call(asked=True)))
        self.assertEqual(self.read(retried, self.claim(
            [self.call(asked=True)], decisions=[dict(joined, attempt=2, rows=[])])), [],
            "a decision of another attempt joins no row of this one")

    def test_two_items_naming_the_same_id_never_join_across(self):
        frames = self.frames(*[frame for item in (0, 1) for frame in (
            event("permit_checked", task="a", plane="exec", gate="execute · git",
                  decision="allow" if item == 0 else "deny", why="permits.exec",
                  tool_call_id="call_0", attempt=1, iteration=item),
            self.row(self.call(tool_call_id="call_0", asked=True), iteration=item))])
        rows = [{"attempt": 1, "iteration": item,
                 "call": self.call(tool_call_id="call_0", asked=True)} for item in (0, 1)]
        decisions = [{"tool_call_id": "call_0", "plane": "exec",
                      "decision": "allow" if item == 0 else "deny", "attempt": 1,
                      "iteration": item, "rows": [item]} for item in (0, 1)]
        wanted = {"a": {"calls": rows, "not_recorded": None, "decisions": decisions}}
        runner.trace_tool_calls.validate_expected(wanted)
        self.assertEqual(self.read(frames, wanted), [])
        crossed = {"a": {"calls": rows, "not_recorded": None,
                         "decisions": [dict(d, rows=[0, 1]) for d in decisions]}}
        self.assertTrue(self.read(frames, crossed))

    def test_a_cut_title_must_say_so_and_fit_its_bound(self):
        cut = "a" * 512 + " … [979 bytes not shown] … " + "z" * 512
        wide = "é" * 255 + " … [976 bytes not shown] … " + "é" * 255
        good = [self.call(title=cut, title_cut=True, title_bytes=2003),
                self.call(title=wide, title_cut=True, title_bytes=2000),
                self.call(title="git …", title_cut=True, title_bytes=20000),
                self.call(kind="think", title="", title_bytes=44),
                self.call(kind="switch_mode", title="Switch to ***"),
                self.call(tool_call_id="x" * 253 + "…"),
                self.call(locations=["p"] * 8, locations_more=3)]
        for case, call in enumerate(good):
            with self.subTest(good=case):
                self.assertTrue(runner.trace_tool_calls.call_valid(call))
        bad = [self.call(title=cut, title_cut=False), self.call(title="a" * 1025),
               self.call(title="a" * 600 + " … [979 bytes not shown] … " + "z" * 424,
                         title_cut=True),
               self.call(title=cut.replace("979", "0979"), title_cut=True),
               self.call(title=cut.replace("979", "1,979"), title_cut=True),
               self.call(title="two\nlines"), self.call(title=" git"), self.call(title="git\t"),
               self.call(title="git", title_cut=True), self.call(title_bytes=20000),
               self.call(kind="think", title="weighing it", title_bytes=11),
               self.call(kind="think", title="", title_cut=True),
               self.call(tool_call_id="x" * 769), self.call(locations=["a\nb"]),
               self.call(locations=["p" * 12289]), self.call(locations=["p"], locations_more=1),
               self.call(locations=["p"] * 9),
               self.call(kind="shell"), self.call(status="done"), self.call(updates=-1),
               self.call(updates=2 ** 64), self.call(asked=0), self.call(raw_input_bytes=True),
               self.call(raw_input={"command": "git"}), self.call(source="verified")]
        for case, call in enumerate(bad):
            with self.subTest(bad=case):
                self.assertFalse(runner.trace_tool_calls.call_valid(call))

    def test_a_withheld_row_is_named_and_malformed_or_oversized_rows_are_null(self):
        frames = self.frames(self.row("***"))
        self.assertEqual(self.read(frames, self.claim(["withheld"])), [])
        self.assertTrue(self.read(frames, self.claim([None])), "withheld is not malformed")
        for stamp in ({"attempt": None}, {"attempt": 0}, {"iteration": -1}):
            with self.subTest(stamp=stamp):
                unstamped = self.frames(self.row("***", **stamp))
                self.assertEqual(self.read(unstamped, self.claim([None])), [],
                                 "a withheld frame without its stamp is unreadable")
        for raw in ["{", "[]", "****", json.dumps({"schema": "other@1"}),
                    " " * (128 * 1024 + 1)]:
            with self.subTest(raw=raw[:20]):
                frames = self.frames(self.row(raw))
                self.assertEqual(self.read(frames, self.claim([None])), [])
                self.assertTrue(self.read(frames, self.claim([self.call()])))
        largest = self.call(tool_call_id="\u0001" * 256, kind="edit",
                            locations=['"' * 4096] * 8, title_bytes=2 ** 64 - 1, title_cut=True)
        self.assertGreater(len(json.dumps(largest, separators=(",", ":"))), 64 * 1024)
        self.assertEqual(self.read(self.frames(self.row(largest)), self.claim([largest])), [],
                         "a legal row past 64 KiB is read")
        u64, marker = 2 ** 64 - 1, " \u2026 [48128 bytes not shown] \u2026 "
        widest = self.call(tool_call_id="\u0001" * 256, kind="switch_mode", status="in_progress",
                           title='"' * 512 + marker + '"' * 512, title_bytes=u64, title_cut=True,
                           locations=["***" * 4096] * 8, locations_more=u64, raw_input_bytes=u64,
                           raw_output_bytes=u64, updates=u64)
        text = json.dumps(widest, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        self.assertEqual(len(text.encode()), 102_323, "the chapter's largest legal row")
        self.assertEqual(self.read(self.frames(self.row(text)), self.claim([widest])), [],
                         "the largest legal row is read")

    def test_a_new_start_resets_the_task_rows(self):
        frames = self.frames(self.row(self.call(tool_call_id="old")))
        frames.insert(-1, event("task_started", task="a"))
        frames.insert(-1, self.row(self.call()))
        self.assertEqual(self.read(frames, self.claim([self.call()])), [])

    def test_unknown_and_mistyped_expectations_refuse_before_any_engine_call(self):
        decision = {"tool_call_id": "cmd-1", "plane": "exec", "decision": "allow",
                    "attempt": 1, "iteration": None, "rows": [0]}
        mutations = [lambda x: x["a"].update(complete=True),
                     lambda x: x["a"].update(not_recorded=0),
                     lambda x: x["a"].update(not_recorded=True),
                     lambda x: x["a"].update(not_recorded=4),
                     lambda x: x["a"].update(calls=["withheld"] * 257),
                     lambda x: x["a"].update(calls=["hidden"]),
                     lambda x: x["a"].update(decisions=[{"tool_call_id": "cmd-1"}]),
                     lambda x: x["a"].update(decisions=[dict(decision, attempt=None)]),
                     lambda x: x["a"].update(decisions=[dict(decision, rows=[1])]),
                     lambda x: x["a"].update(decisions=[dict(decision, rows=[0, 0])]),
                     lambda x: x["a"]["calls"][0].update(attempt=0),
                     lambda x: x["a"]["calls"][0]["call"].update(kind="shell"),
                     lambda x: x.update({"": x["a"]})]
        self.assertEqual(runner.trace_tool_calls.validate_expected(
            self.claim([self.call()], decisions=[decision])), None)
        for mutate in mutations:
            wanted = self.claim([self.call()])
            mutate(wanted)
            with self.assertRaises(runner.InvalidFixture):
                self.outcome({"verdict": "clean", "harness_tool_calls": wanted})
            self.assertEqual(self.calls, [])

    def test_absent_task_and_duplicate_fields_do_not_agree(self):
        frames = self.frames(self.row(self.call()))
        frames[2]["fields"].append({"key": "task", "value": "a"})
        self.assertTrue(self.read(frames, self.claim([self.call()])))
        self.assertTrue(self.read([event("workflow_started")], self.claim([])))

    def test_full_command_door_still_requires_native_verifier(self):
        self.journal.write_text("\n".join(json.dumps(x) for x in
                                          self.frames(self.row(self.call()))) + "\n")
        expected = {"verdict": "clean", "harness_tool_calls": self.claim([self.call()])}
        self.assertEqual(self.outcome(expected, self.reply(0, ladder(self.trace))), "AGREE")
        self.assertEqual(self.calls[0][1:3], ["trace", "verify"])
        self.assertEqual(self.outcome(expected, self.reply(0, {})), "DIVERGE")

    def test_tool_call_fixtures_hold_exact_rows_and_valid_link_bytes(self):
        import hashlib
        root = pathlib.Path(__file__).resolve().parents[1] / "conformance/tests/runtime/trace"
        fixtures = sorted(root.glob("0[0-9][0-9]-tool-call-*/expected-verify.json"))
        self.assertEqual(len(fixtures), 7)
        for path in fixtures:
            with self.subTest(fixture=path.parent.name):
                expected = runner.trace_expectation(path.read_text())
                raw = path.with_name("trace.ndjson").read_bytes()
                self.assertEqual(runner.trace_tool_calls.compare_journal(
                    raw, expected["harness_tool_calls"], runner.strict_json, runner.json_equal), [])
                previous = hashlib.sha256(b"nika-trace-v1").hexdigest()
                for line in raw.splitlines():
                    self.assertEqual(json.loads(line)["chain"], previous)
                    previous = hashlib.sha256(line).hexdigest()
                provenance = json.loads(path.with_name("provenance.json").read_text())
                self.assertEqual(provenance["trace_sha256"], hashlib.sha256(raw).hexdigest())
                self.assertIn("NOT an engine-produced", provenance["construction"])
                verify = provenance["derived_by"]["verify"]
                self.assertEqual((verify["argv"][1:3], verify["exit"]), (["trace", "verify"], 0))
                self.assertIn("--json", verify["argv"])
                self.assertEqual(verify["verdict"], expected["verdict"])
                self.assertIs(provenance["engine"]["released"], False)
                self.assertIn("pin includes them", provenance["durable_proof"])
        cap = root / "029-tool-call-cap-row/expected-verify.json"
        claim = runner.trace_expectation(cap.read_text())["harness_tool_calls"]["think"]
        self.assertEqual((len(claim["calls"]), claim["not_recorded"]), (256, 44))


class AccessDispatchLaws(unittest.TestCase):
    """An injected route world is judged by the access adapter, never by the plain run door."""

    HARNESS = pathlib.Path(__file__).resolve().parents[1] / "conformance/tests/runtime/access-harness"

    def test_a_route_world_goes_through_the_adapter_only(self):
        fixture = next(self.HARNESS.glob("003-*"))
        verdict = runner.Differences([], ["stage · note"])
        with patch.object(runner, "judge_access", return_value=verdict) as access, \
                patch.object(runner.subprocess, "run") as plain:
            self.assertEqual(runner.judge_run("output-double", fixture), [])
        plain.assert_not_called()
        contract = access.call_args.args[4]
        self.assertEqual(contract.declared, {"via": "codex", "protocol": "acp", "fallback": "none",
                                             "effort": "high"})
        self.assertEqual(contract.observed["acp_prompts"], 1)

    def test_the_sweep_prints_notes_beside_the_verdict(self):
        verdict = runner.Differences([], ["peers · acp 2 process(es)"])
        fixture = next(self.HARNESS.glob("003-*"))
        with patch.object(runner, "RUNTIME", fixture.parent), \
                patch.object(runner, "judge_access", return_value=verdict), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(runner.main(["runner", "runtime/access-harness/" + fixture.name]), 0)
        self.assertIn("note · peers · acp 2 process(es)", output.getvalue())

    def test_attestation_premises_stay_unsupported_before_any_call(self):
        for number in ("001", "002", "014"):
            fixture = next(self.HARNESS.glob(f"{number}-*"))
            with self.subTest(fixture=fixture.name), patch.object(runner.subprocess, "run") as plain:
                with self.assertRaises(runner.UnsupportedFixture):
                    runner.judge_run("output-double", fixture)
                plain.assert_not_called()


# Run on a python with no site-packages (-S) and no PYTHON* variables (-E): the reader and every
# module it loads, the media and tool-call judges over each trace fixture's claims, and the draw
# provider list. Prints the fixtures judged and the providers, as JSON.
BARE_READER = r"""
import importlib.util, json, pathlib, sys
# Refused outright, even where a path holds it.
sys.modules["yaml"] = None
scripts = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(scripts))
spec = importlib.util.spec_from_file_location("reader", scripts / "runtime-differential.py")
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
judged, diffs = [], []
trace = scripts.parent / "conformance/tests/runtime/trace"
for fixture in sorted(path for path in trace.iterdir() if path.is_dir()):
    expected = json.loads((fixture / "expected-verify.json").read_text())
    journal = (fixture / "trace.ndjson").read_bytes()
    for key, judge in (("harness_media", reader.trace_media),
                       ("harness_tool_calls", reader.trace_tool_calls)):
        if key in expected:
            judge.validate_expected(expected[key])
            found = judge.compare_journal(journal, expected[key], reader.strict_json,
                                          reader.json_equal)
            diffs += [f"{fixture.name}: {diff}" for diff in found]
            judged.append(f"{fixture.name}:{key}")
print(json.dumps({"judged": judged, "diffs": diffs,
                  "providers": sorted(reader.trace_media.draw_providers())}))
"""


class ReaderOnBarePython(unittest.TestCase):
    """An engine's trace conformance test runs this reader with the python3 it finds, which may
    hold no package: the reader and its trace judges need the standard library alone."""

    def test_the_trace_judges_need_no_installed_package(self):
        scripts = pathlib.Path(__file__).resolve().parent
        done = subprocess.run([sys.executable, "-E", "-S", "-c", BARE_READER, str(scripts)],
                              capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        seen = json.loads(done.stdout)
        self.assertEqual(seen["diffs"], [])
        drawn = [name for name in seen["judged"] if "image-engine-draw" in name]
        self.assertGreaterEqual(len(drawn), 7, seen["judged"])
        self.assertEqual(seen["providers"], self.canon_providers())

    @staticmethod
    def canon_providers():
        import yaml
        root = pathlib.Path(__file__).resolve().parents[1]
        listed = yaml.safe_load((root / "canon/model-providers.yaml").read_text())
        return sorted(listed["model_providers"]["nika:image_generate"])

    def test_the_draw_providers_are_the_canon_list(self):
        self.assertEqual(sorted(runner.trace_media.draw_providers()), self.canon_providers())

    def test_a_draw_pattern_of_another_shape_names_its_schema_node(self):
        node = "schemas/workflow.schema.json#/" + "/".join(runner.trace_media.DRAW_MODEL_PATH)
        for pattern in (None, 7, "", "^(openai|)/.+$", "^[a-z]+/.+$", "openai/.+"):
            with self.subTest(pattern=pattern):
                with self.assertRaisesRegex(ValueError, "^" + re.escape(node) + " "):
                    runner.trace_media.providers_from_pattern(pattern)
        self.assertEqual(runner.trace_media.providers_from_pattern("^(local|openai)/[^\\s$]+$"),
                         frozenset({"local", "openai"}))


class TraceFrameIds(unittest.TestCase):
    """A trace fixture's frames carry an id of the UUID text form (8-4-4-4-12 hexadecimal
    digits): a reader that keys frames by id drops a frame whose id has another shape."""

    def test_every_trace_fixture_frame_id_is_a_uuid(self):
        import re
        uuid = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
        trace = pathlib.Path(__file__).resolve().parents[1] / "conformance/tests/runtime/trace"
        malformed = []
        for journal in sorted(trace.glob("*/trace.ndjson")):
            for number, line in enumerate(journal.read_bytes().splitlines(), 1):
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                frame = event.get("id") if isinstance(event, dict) else None
                value = frame.get("uuid") if isinstance(frame, dict) else None
                if not (isinstance(value, str) and uuid.fullmatch(value)):
                    malformed.append(f"{journal.parent.name}:{number}")
        self.assertEqual(malformed, [])


def load_tests(loader, tests, pattern):
    """CI runs this file: the access adapter's own laws ride along when it is run
    directly (discovery already finds test_runtime_access_adapter.py itself)."""
    if pattern is None:
        adapter_spec = importlib.util.spec_from_file_location(
            "test_runtime_access_adapter", pathlib.Path(__file__).with_name("test_runtime_access_adapter.py"))
        module = importlib.util.module_from_spec(adapter_spec)
        adapter_spec.loader.exec_module(module)
        tests.addTests(loader.loadTestsFromModule(module))
    return tests


if __name__ == "__main__":
    unittest.main()
