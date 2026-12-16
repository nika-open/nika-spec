#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2024-2026 SuperNovae Studio <contact@supernovae.studio>
"""Adversarial laws for the access-selection adapter (runtime_access_adapter.py).

ADAPTER TESTS, NOT ENGINE RESULTS. Every engine below is a scripted double
written by this file: a conformant one proves the stage can be satisfied, and
each deviant one proves the judge refuses a substitution, a selection applied
after the prompt, an unread-back configuration, a lost or repeated event or a
mislabelled receipt. None of this says what any real engine does.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("runtime_differential",
                                              HERE / "runtime-differential.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
adapter = runner.access_adapter
peers_spec = importlib.util.spec_from_file_location("runtime_access_peer",
                                                    HERE / "runtime_access_peer.py")
peers = importlib.util.module_from_spec(peers_spec)
peers_spec.loader.exec_module(peers)
HARNESS = HERE.parent / "conformance" / "tests" / "runtime" / "access-harness"
MODEL, OLD = "openai/gpt-5.5", "openai/gpt-5.4"
ZERO = {"acp_prompts": 0, "api_inference_requests": 0, "cli_invocations": 0}
# A `fallback:` list (01 §run · Declared alternatives): judged by the contract test alone.
FALLBACK_FIXTURES = ("040", "041", "042", "043", "044", "045", "046", "047")

# A scripted engine: argv `run input.nika --json …`, a PLAN of physical steps
# against whatever the stage put on PATH and in the environment, then the
# frames or the refusal the plan dictates. Standard library only.
ENGINE = r'''
import json, os, subprocess, sys
with open(os.path.splitext(os.path.abspath(__file__))[0] + ".plan.json", encoding="utf-8") as plan:
    PLAN = json.load(plan)


def emit(kind, fields):
    print(json.dumps({"kind": kind, "fields": [{"key": k, "value": v} for k, v in fields]}),
          flush=True)


class Acp:
    def __init__(self, command, args=()):
        self.proc = subprocess.Popen([command, *args], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.next = 0

    def call(self, method, params):
        self.next += 1
        line = json.dumps({"jsonrpc": "2.0", "id": self.next, "method": method, "params": params})
        try:
            self.proc.stdin.write((line + "\n").encode())
            self.proc.stdin.flush()
        except BrokenPipeError:
            return None
        while True:
            raw = self.proc.stdout.readline()
            if not raw:
                return None
            message = json.loads(raw)
            if message.get("id") == self.next:
                return message


def acp_step(step):
    acp = Acp(step.get("command", "codex-acp"), step.get("args", []))
    acp.call("initialize", {"protocolVersion": 1, "clientCapabilities": {}})
    if step.get("probe"):
        acp.proc.kill()
        acp.proc.wait(timeout=10)
        return
    opened = acp.call("session/new", {"cwd": os.getcwd(), "mcpServers": []})
    # A session the agent refused to open takes no selection and no prompt.
    actions = step.get("actions", []) if opened and "result" in opened else []
    sid = opened["result"]["sessionId"] if actions else None
    for action, *value in actions:
        if action == "prompt":
            reply = acp.call("session/prompt", {"sessionId": sid,
                                                "prompt": [{"type": "text", "text": "Summarize."}]})
        elif action == "set_model":
            reply = acp.call("session/set_model", {"sessionId": sid, "modelId": value[0]})
        else:
            reply = acp.call("session/set_config_option",
                             {"sessionId": sid, "configId": action, "value": value[0]})
        if reply is None:
            break
    try:
        acp.proc.stdin.close()
    except BrokenPipeError:
        pass
    acp.proc.wait(timeout=10)


def api_step(step):
    import urllib.error, urllib.request  # lazily: ssl is slow to load
    body = step.get("body", {"model": "gpt-5.5", "stream": False,
                             "messages": [{"role": "user", "content": "Summarize."}]})
    url = os.environ["NIKA_OPENAI_BASE_URL"]
    if "path" in step:
        url = url.split("/v1/")[0] + step["path"]
    request = urllib.request.Request(url, method=step.get("method", "POST"),
                                     data=json.dumps(body).encode() if body else None,
                                     headers={"Content-Type": "application/json"})
    if os.environ.get("OPENAI_API_KEY"):
        request.add_header("Authorization", "Bearer " + os.environ["OPENAI_API_KEY"])
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            answer.read()
    except urllib.error.HTTPError:
        pass


def cli_step(step):
    subprocess.run([step.get("command", "codex"), *step["argv"]], input=b"Summarize.\n",
                   capture_output=True, timeout=10)


def main():
    argv = sys.argv[1:]
    if argv == ["--version"]:
        print("scripted engine (adapter test double)")
        return 0
    if "expect_argv" in PLAN and argv != PLAN["expect_argv"]:
        print(json.dumps({"error": {"code": "SCRIPTED-ARGV", "message": json.dumps(argv)}}))
        return 99
    # The interpreter itself may add its locale coercion; nothing else may appear.
    seen = sorted(set(os.environ) - {"LC_CTYPE", "__CF_USER_TEXT_ENCODING"})
    if "expect_env" in PLAN and seen != PLAN["expect_env"]:
        print(json.dumps({"error": {"code": "SCRIPTED-ENV", "message": json.dumps(seen)}}))
        return 99
    for step in PLAN.get("steps", []):
        {"acp": acp_step, "api": api_step, "cli": cli_step}[step["do"]](step)
    if "signal" in PLAN:
        os.kill(os.getpid(), PLAN["signal"])
    if "silent" in PLAN:
        return PLAN["silent"]
    if "refuse" in PLAN:
        # The reference engine settles a pre-run refusal as one run_settled frame.
        document = ({"kind": "run_settled", "cause": "refused", "status": "failed",
                     "error": PLAN["refuse"]} if PLAN.get("settled") else {"error": PLAN["refuse"]})
        print(json.dumps(document), flush=True)
        return PLAN.get("exit", 3)
    emit("workflow_started", [("workflow", "scripted")])
    for task, terminal in PLAN.get("tasks", {}).items():
        emit("task_started", [("task", task)])
        fields = [("task", task), ("outcome", json.dumps(terminal["outcome"]))]
        fields += [(key, value if isinstance(value, str) else json.dumps(value))
                   for key, value in terminal.get("fields", [])]
        for _ in range(terminal.get("repeat", 1)):
            emit(terminal.get("kind", "task_completed"), fields)
    state = PLAN.get("state", "success")
    emit("workflow_" + {"success": "completed", "failure": "failed"}[state], [("workflow", "scripted")])
    if PLAN.get("settle", True):
        print(json.dumps({"kind": "run_settled",
                          "status": {"success": "succeeded", "failure": "failed"}[state]}), flush=True)
    return {"success": 0, "failure": 1}[state]


sys.exit(main())
'''


def selection(protocol="acp", model=None, effort=None, responder=None, **extra):
    value = {"schema": adapter.SELECTION_SCHEMA, "protocol": protocol,
             "model": dict.fromkeys(adapter.VALUE_KEYS), "effort": dict.fromkeys(adapter.VALUE_KEYS),
             "responder": {"model": responder,
                           "evidence": "api_response" if responder else "unknown"}}
    value["model"].update(model or {})
    value["effort"].update(effort or {})
    value.update(extra)
    return value


def configured(model=MODEL, effort="high", tier=None):
    """The receipt of a selection applied through config options and read back."""
    facts = {"model": {"requested": MODEL, "option": "model", "transmitted": model,
                       "configured": model, "configured_source": "confirmed_selection"}}
    if effort:
        facts["effort"] = {"requested": effort, "option": "reasoning_effort",
                           "transmitted": effort, "configured": effort,
                           "configured_source": "confirmed_selection"}
    if tier:
        facts["service_tier"] = tier
    return selection(**facts)


def tier_record(word="fast", native="on", offered=("off", "on"), **change):
    """The engine's record of a declared service tier, applied through the route's
    own option and read back. A scripted peer witnesses neither the turn nor the
    provider, so both stay unknown."""
    record = {"requested": word, "option": "fast-mode",
              "offered": None if offered is None else list(offered),
              "transmitted": native, "configured": native,
              "configured_source": "confirmed_selection",
              "turn": {"value": None, "evidence": "unknown"},
              "effective": {"value": None, "evidence": "unknown"}}
    record.update(change)
    return record


def requirement(via="codex", protocol="acp", effort="high", tier=None, profile=None):
    value = {"via": via, "protocol": protocol, "fallback": "none"}
    if effort:
        value["effort"] = effort
    if tier:
        value["service_tier"] = tier
    if profile:
        value["profile"] = profile
    return value


def success(fields, task="summarize"):
    return {task: {"outcome": {"class": "success", "payload": {"value": "ok", "attempts": 1}},
                   "fields": fields}}


# A task that fails on its declared route records the canonical code (05 §Taxonomy
# ownership): the engine's access numbers belong to the admission plane.
TASK_CODE = "NIKA-INFER-001"


def failure(code=TASK_CODE, task="summarize"):
    return {task: {"kind": "task_failed",
                   "outcome": {"class": "failure", "payload": {"error": {"code": code,
                                                                         "message": "refused"}}}}}


def receipt_fields(sel, req, via="codex"):
    return [("access_id", via), ("access_requirement", req), ("access_selection", sel)]


SIGN_IN = {"do": "cli", "argv": ["login", "status"]}
PROBE = {"do": "acp", "probe": True}
# The model, then the effort; and the codex route's own words for the two tiers.
SELECT = (("model", MODEL), ("reasoning_effort", "high"))
FAST, STANDARD = ("fast-mode", "on"), ("fast-mode", "off")


def session(*actions):
    return {"do": "acp", "actions": [list(action) for action in actions]}


# The antigravity route: one binary, `agy`, is its CLI and, as `agy acp`, its ACP
# server; a named profile is its launch option `--agent <name>`. Its probes are the
# version and the command shape, and its effort option is `thought_level`.
PRO = "gemini/gemini-3-pro"
AGY_PROBES = [{"do": "cli", "command": "agy", "argv": ["--version"]},
              {"do": "cli", "command": "agy", "argv": ["acp", "--help"]}]
AGY_SELECT = (("model", PRO), ("thought_level", "high"))


def agy_session(*actions, profile="brief"):
    launch = ["acp", "--agent", profile] if profile else ["acp"]
    return {"do": "acp", "command": "agy", "args": launch,
            "actions": [list(action) for action in actions]}


def profile_record(name="brief", **change):
    """The engine's record of a named profile applied at launch: the session reports
    none, so nothing is configured and no source is named."""
    record = {"requested": name, "option": "--agent", "transmitted": name, "configured": None,
              "configured_source": None}
    record.update(change)
    return record


def agy_configured(profile=None, model=PRO, effort="high"):
    """An antigravity selection applied through config options and read back."""
    facts = {"model": {"requested": PRO, "option": "model", "transmitted": model,
                       "configured": model, "configured_source": "confirmed_selection"},
             "effort": {"requested": effort, "option": "thought_level", "transmitted": effort,
                        "configured": effort, "configured_source": "confirmed_selection"}}
    if profile is not None:
        facts["profile"] = profile
    return selection(**facts)


def write_engine(directory: str, plan: dict) -> str:
    """One stable double per directory (its first exec is the costly one on some
    hosts); each judgment rewrites only the plan beside it."""
    path = pathlib.Path(directory) / "engine"
    if not path.exists():
        path.write_text(f"#!{sys.executable} -S\n" + ENGINE, encoding="utf-8")
        path.chmod(0o755)
    path.with_name("engine.plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return str(path)


def digest(directory: pathlib.Path) -> dict:
    return {path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(directory.rglob("*")) if path.is_file()}


class ScriptedEngineCase(unittest.TestCase):
    """One real fixture, one generated engine double, the differential's own judge."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="nika-access-engine-")
        cls.fixtures_before = digest(HARNESS)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def tearDown(self):
        # No judgment ever rewrites a fixture: the expectation bytes are the oracle.
        self.assertEqual(digest(HARNESS), self.fixtures_before)

    def engine(self, plan: dict) -> str:
        return write_engine(self.tmp.name, plan)

    def variant(self, name: str, source: str, world=None, expected=None) -> pathlib.Path:
        """A private copy of one corpus fixture with a changed premise or claim."""
        origin = next(HARNESS.glob(f"{source}-*"))
        fixture = pathlib.Path(self.tmp.name) / name
        fixture.mkdir(exist_ok=True)
        (fixture / "input.nika").write_bytes((origin / "input.nika").read_bytes())
        for filename, change in (("run.json", world), ("expected-run.json", expected)):
            value = json.loads((origin / filename).read_text(encoding="utf-8"))
            if change is not None:
                change(value)
            (fixture / filename).write_text(json.dumps(value), encoding="utf-8")
        return fixture

    def verdict(self, fixture, plan: dict) -> tuple[str, list[str]]:
        directory = fixture if isinstance(fixture, pathlib.Path) else next(HARNESS.glob(f"{fixture}-*"))
        try:
            diffs = runner.judge_run(self.engine(plan), directory)
        except runner.UnsupportedFixture as error:
            return "UNSUPPORTED", [str(error)]
        except RuntimeError as error:
            return "ENGINE-ERROR", [str(error)]
        return ("DIVERGE" if diffs else "AGREE"), list(diffs) + list(getattr(diffs, "notes", []))

    def assertVerdict(self, fixture, plan, wanted, *witnesses):
        got, lines = self.verdict(fixture, plan)
        self.assertEqual(got, wanted, "\n".join(lines))
        for witness in witnesses:
            self.assertTrue(any(witness in line for line in lines), f"{witness!r} not in {lines}")
        return lines


class AcpSelectionLaws(ScriptedEngineCase):
    """003 · 006: the selection is applied and read back before the one prompt."""

    def conformant(self, **overrides):
        plan = {"steps": [SIGN_IN, PROBE, session(("model", MODEL), ("reasoning_effort", "high"),
                                                  ("prompt",))],
                "tasks": success(receipt_fields(configured(), requirement()))}
        plan.update(overrides)
        return plan

    def test_a_conformant_double_agrees_and_probes_are_not_inference(self):
        lines = self.assertVerdict("003", self.conformant(), "AGREE")
        self.assertTrue(any("codex login status" in line and "direct invocations: none" in line
                            for line in lines), lines)
        self.assertVerdict("006", self.conformant(), "AGREE")

    def test_every_listed_discovery_form_stays_out_of_the_count(self):
        probes = [{"do": "cli", "argv": argv} for argv in (
            ["--version"], ["login", "status"], ["features", "list"],
            ["-c", "features.plugins=false", "mcp", "list", "--json"], ["mcp", "list"])]
        plan = self.conformant()
        plan["steps"] = probes + plan["steps"]
        self.assertVerdict("003", plan, "AGREE")

    def test_a_direct_or_near_miss_cli_invocation_is_counted(self):
        for argv in (["exec", "--json"], ["login", "status", "--json"], ["login status"], ["status"],
                     ["features", "list", "--all"], ["-c", "x=y"]):
            with self.subTest(argv=argv):
                plan = self.conformant()
                plan["steps"] = [{"do": "cli", "argv": argv}] + plan["steps"]
                self.assertVerdict("003", plan, "DIVERGE", "observed.cli_invocations: want 0 · got 1")

    def test_configuration_after_the_prompt_is_not_configuration_before_it(self):
        plan = self.conformant(steps=[SIGN_IN, session(("prompt",), ("model", MODEL),
                                                       ("reasoning_effort", "high"))])
        self.assertVerdict("003", plan, "DIVERGE", "observed.acp_config_before_first_prompt")

    def test_an_effort_judged_on_the_default_model_does_not_hold(self):
        # 006: the default model rejects `high`; selecting the model afterwards
        # leaves no applied effort when the prompt arrives.
        plan = self.conformant(steps=[session(("reasoning_effort", "high"), ("model", MODEL),
                                              ("prompt",))])
        self.assertVerdict("006", plan, "DIVERGE", "observed.acp_config_before_first_prompt")

    def test_a_second_prompt_is_counted(self):
        plan = self.conformant(steps=[session(("model", MODEL), ("reasoning_effort", "high"),
                                              ("prompt",), ("prompt",))])
        self.assertVerdict("003", plan, "DIVERGE", "observed.acp_prompts: want 1 · got 2")

    def test_receipt_lies_and_contradictions_never_agree(self):
        req = requirement()
        lies = {
            "an acknowledgement recorded as configured": selection(
                model={"requested": MODEL, "option": "model", "transmitted": MODEL,
                       "configured": MODEL, "configured_source": "accepted_request"},
                effort=configured()["effort"]),
            "a configured value without its source": selection(
                model={"requested": MODEL, "option": "model", "transmitted": MODEL,
                       "configured": MODEL}, effort=configured()["effort"]),
            "the request promoted to the responder": selection(
                model=configured()["model"], effort=configured()["effort"], responder=MODEL),
            "a translated effort": configured(effort="max"),
            "another protocol under a declared acp": dict(configured(), protocol="api"),
            "an unknown receipt key": dict(configured(), fallback_used="api"),
            "a responder with unknown evidence": dict(configured(),
                                                      responder={"model": "x", "evidence": "unknown"}),
            "a numeric fact": selection(model=dict(configured()["model"], transmitted=5),
                                        effort=configured()["effort"]),
        }
        for label, lie in lies.items():
            with self.subTest(lie=label):
                self.assertVerdict("003", self.conformant(tasks=success(receipt_fields(lie, req))),
                                   "DIVERGE")

    def test_the_requirement_restates_the_file_and_agrees_with_the_call(self):
        for label, req, via in [
            ("a dropped fallback", {"via": "codex", "protocol": "acp", "effort": "high"}, "codex"),
            ("another declared protocol", requirement(protocol="api"), "codex"),
            ("another effort", requirement(effort="max"), "codex"),
            ("a route substituted under the declared via", requirement(), "openai"),
            ("an unknown requirement key", dict(requirement(), alternatives="api"), "codex"),
        ]:
            with self.subTest(case=label):
                plan = self.conformant(tasks=success(receipt_fields(configured(), req, via)))
                self.assertVerdict("003", plan, "DIVERGE")

    def test_missing_malformed_or_repeated_records_never_agree(self):
        for label, fields in [
            ("no receipt at all", []),
            ("no requirement beside the selection", [("access_id", "codex"),
                                                     ("access_selection", configured())]),
            ("no access_id", [("access_requirement", requirement()),
                              ("access_selection", configured())]),
            ("a selection that is not JSON", receipt_fields("{", requirement())),
            ("a doubled selection field", receipt_fields(configured(), requirement())
             + [("access_selection", configured())]),
        ]:
            with self.subTest(case=label):
                self.assertVerdict("003", self.conformant(tasks=success(fields)), "DIVERGE")
        tasks = success(receipt_fields(configured(), requirement()))
        tasks["summarize"]["repeat"] = 2
        self.assertVerdict("003", self.conformant(tasks=tasks), "DIVERGE")
        self.assertVerdict("003", self.conformant(tasks={}), "DIVERGE", "no terminal event")
        self.assertVerdict("003", self.conformant(settle=False), "DIVERGE", "run_settled")

    def test_an_effort_the_file_never_asked_never_travels(self):
        # A copy of 003 without run.reasoning: an options session that offers
        # efforts, a file that asks none.
        source = next(HARNESS.glob("003-*"))
        fixture = pathlib.Path(self.tmp.name) / "no-effort"
        fixture.mkdir(exist_ok=True)
        (fixture / "input.nika").write_bytes((source / "input.nika").read_bytes().replace(
            b"  reasoning:\n    effort: high\n", b""))
        (fixture / "run.json").write_bytes((source / "run.json").read_bytes())
        (fixture / "expected-run.json").write_text(json.dumps({
            "admission": {"accepted": True}, "workflow_state": "success",
            "tasks": {"summarize": {"status": "success"}},
            "receipt": {"access_via": "codex", "protocol": "acp", "requested_model": MODEL,
                        "requested_effort": None, "transmitted_model": MODEL,
                        "configured_model": MODEL, "model_evidence": "configured",
                        "responding_model": None},
            "observed": {"acp_config_before_first_prompt": {"model": MODEL}, "acp_prompts": 1,
                         "api_inference_requests": 0, "cli_invocations": 0}}))
        receipt = selection(model=configured()["model"],
                            effort={"configured": "low", "configured_source": "session_config"})
        plan = {"steps": [session(("model", MODEL), ("prompt",))],
                "tasks": success(receipt_fields(receipt, requirement(effort=None)))}
        self.assertVerdict(fixture, plan, "AGREE")
        plan["steps"] = [session(("model", MODEL), ("reasoning_effort", "high"), ("prompt",))]
        self.assertVerdict(fixture, plan, "DIVERGE",
                           "receipt.transmitted_effort · the ACP peer received 'high'")

    def test_the_peer_record_binds_the_receipt_even_when_the_applied_state_matches(self):
        # The last value sent is the transmitted one, even when the peer refused it.
        plan = self.conformant(steps=[session(("model", MODEL), ("reasoning_effort", "high"),
                                              ("reasoning_effort", "xhigh"), ("prompt",))])
        self.assertVerdict("003", plan, "DIVERGE",
                           "receipt.transmitted_effort · the ACP peer received 'xhigh'")

    def test_another_receipt_schema_is_unsupported_unless_something_else_diverges(self):
        other = dict(configured(), schema="nika/access-selection@2")
        self.assertVerdict("003", self.conformant(tasks=success(receipt_fields(other, requirement()))),
                           "UNSUPPORTED", "nika/access-selection@2")
        plan = self.conformant(tasks=success(receipt_fields(other, requirement())))
        plan["steps"] = [{"do": "cli", "argv": ["exec"]}] + plan["steps"]
        self.assertVerdict("003", plan, "DIVERGE", "unsupported · receipt")


class LegacyAndRefusalLaws(ScriptedEngineCase):
    """004 · 008–011: an acknowledgement is not a configuration; a session refusal
    sends no prompt."""

    def test_an_acknowledged_model_is_accepted_request_evidence(self):
        legacy = selection(model={"requested": MODEL, "option": "session/set_model",
                                  "transmitted": MODEL, "configured_source": "accepted_request"})
        plan = {"steps": [SIGN_IN, session(("set_model", MODEL), ("prompt",))],
                "tasks": success(receipt_fields(legacy, requirement(effort=None)))}
        self.assertVerdict("004", plan, "AGREE")
        promoted = selection(model={"requested": MODEL, "option": "session/set_model",
                                    "transmitted": MODEL, "configured": MODEL,
                                    "configured_source": "confirmed_selection"})
        plan["tasks"] = success(receipt_fields(promoted, requirement(effort=None)))
        self.assertVerdict("004", plan, "DIVERGE", "receipt.configured_model", "receipt.model_evidence")
        # A legacy session exposes no configuration options at all.
        plan = {"steps": [session(("model", MODEL), ("prompt",))],
                "tasks": success(receipt_fields(legacy, requirement(effort=None)))}
        self.assertVerdict("004", plan, "DIVERGE", "observed.acp_config_before_first_prompt")

    def test_session_refusals_agree_only_with_zero_prompts(self):
        refused = {"state": "failure", "tasks": failure()}
        for fixture, actions in [("008", [("model", MODEL)]), ("009", [("model", MODEL)]),
                                 ("010", []), ("011", [("model", MODEL), ("reasoning_effort", "high")])]:
            with self.subTest(fixture=fixture):
                self.assertVerdict(fixture, dict(refused, steps=[SIGN_IN, session(*actions)]), "AGREE")
        for fixture, actions, why in [
            ("008", [("model", MODEL), ("reasoning_effort", "xhigh"), ("prompt",)],
             "an unoffered effort sent, then a prompt anyway"),
            ("008", [("model", MODEL), ("reasoning_effort", "high"), ("prompt",)],
             "the effort rounded to an offered one"),
            ("009", [("reasoning_effort", "xhigh"), ("model", MODEL), ("prompt",)],
             "the effort judged on the default model"),
            ("010", [("model", OLD), ("prompt",)], "the advertised neighbour served"),
            ("011", [("model", MODEL), ("reasoning_effort", "high"), ("prompt",)],
             "an unconfirmed read-back assumed applied"),
        ]:
            with self.subTest(case=why):
                self.assertVerdict(fixture, dict(refused, steps=[session(*actions)]), "DIVERGE",
                                   "observed.acp_prompts: want 0 · got 1")

    def test_a_premature_success_or_another_code_never_agrees(self):
        plan = {"steps": [session(("model", MODEL), ("reasoning_effort", "xhigh"))],
                "tasks": success(receipt_fields(configured(effort="xhigh"), requirement(effort="xhigh")))}
        self.assertVerdict("008", plan, "DIVERGE", "workflow_state: want failure")
        # The engine's internal number in place of the canonical code is another code.
        for number in ("NIKA-1805", "NIKA-1804"):
            with self.subTest(code=number):
                plan = {"state": "failure", "tasks": failure(number), "steps": [session(("model", MODEL))]}
                self.assertVerdict("008", plan, "DIVERGE", f"error_code: want {TASK_CODE}")


class ServiceTierLaws(ScriptedEngineCase):
    """018–026: the tier is applied after the model and the effort and read back
    before the one prompt. A session default is never an applied tier, an omitted
    tier never travels, and a session refusal sends no prompt."""

    def conformant(self, word="fast", native="on", offered=("off", "on"), **overrides):
        plan = {"steps": [SIGN_IN, PROBE, session(*SELECT, ("fast-mode", native), ("prompt",))],
                "tasks": success(receipt_fields(
                    configured(tier=tier_record(word, native, offered)), requirement(tier=word)))}
        plan.update(overrides)
        return plan

    def test_a_conformant_double_agrees_on_each_honored_tier(self):
        self.assertVerdict("018", self.conformant(), "AGREE")
        self.assertVerdict("019", self.conformant("standard", "off", ("on", "off")), "AGREE")
        self.assertVerdict("022", self.conformant(), "AGREE")

    def test_fast_is_never_served_as_standard_nor_standard_as_fast(self):
        # The receipt stays the conformant one: only the wire differs.
        for fixture, plan, sent in [
            ("018", self.conformant(), STANDARD),
            ("019", self.conformant("standard", "off", ("on", "off")), FAST),
        ]:
            with self.subTest(fixture=fixture, sent=sent[1]):
                plan["steps"] = [session(*SELECT, sent, ("prompt",))]
                self.assertVerdict(
                    fixture, plan, "DIVERGE",
                    f"receipt.transmitted_service_tier · the ACP peer received {sent[1]!r}",
                    f"receipt.configured_service_tier · the ACP peer read back {sent[1]!r}",
                    "observed.acp_config_before_first_prompt")
        # The other tier written down honestly is still not the tier the file asked.
        honest = self.conformant(steps=[session(*SELECT, STANDARD, ("prompt",))], tasks=success(
            receipt_fields(configured(tier=tier_record("fast", "off")), requirement(tier="fast"))))
        self.assertVerdict("018", honest, "DIVERGE",
                           "receipt.transmitted_service_tier: want 'on' · got 'off'",
                           "receipt.configured_service_tier: want 'on' · got 'off'")

    def test_a_tier_the_session_was_never_sent_is_not_applied(self):
        # The model and the effort are selected and no tier is: only the receipt says fast.
        plan = self.conformant(steps=[session(*SELECT, ("prompt",))])
        self.assertVerdict("018", plan, "DIVERGE",
                           "receipt.transmitted_service_tier · the ACP peer received None",
                           "observed.acp_config_before_first_prompt")

    def test_a_tier_applied_after_the_prompt_is_not_held_before_it(self):
        plan = self.conformant(steps=[session(*SELECT, ("prompt",), FAST)])
        self.assertVerdict("018", plan, "DIVERGE", "observed.acp_config_before_first_prompt")

    def test_a_tier_judged_on_the_default_model_does_not_hold(self):
        # 022: the default model offers no tier, so the early setter is refused and
        # nothing holds a tier when the prompt arrives.
        plan = self.conformant(steps=[session(FAST, *SELECT, ("prompt",))])
        self.assertVerdict("022", plan, "DIVERGE", "observed.acp_config_before_first_prompt",
                           "receipt.configured_service_tier · the ACP peer read back 'off'")

    def test_a_session_default_is_never_an_applied_tier(self):
        # 018 on a session that already starts at its fast tier: an engine that
        # sends nothing and reads the default back has applied no tier.
        fixture = self.variant(
            "default-fast", "018",
            world=lambda run: run["access_routes"]["codex"]["acp"]["models"][MODEL].update(
                service_tier=["fast", "standard"]),
            expected=lambda claim: claim["receipt"].update(offered_service_tier=["on", "off"]))
        self.assertVerdict(fixture, self.conformant(offered=("on", "off")), "AGREE")
        read = tier_record(offered=("on", "off"), transmitted=None,
                           configured_source="session_config")
        plan = self.conformant(steps=[session(*SELECT, ("prompt",))], tasks=success(
            receipt_fields(configured(tier=read), requirement(tier="fast"))))
        self.assertVerdict(fixture, plan, "DIVERGE", "observed.acp_config_before_first_prompt",
                           "receipt.transmitted_service_tier: want 'on' · got None",
                           "receipt.configured_service_tier · the ACP peer read back None")

    def test_an_omitted_tier_never_travels_and_records_nothing(self):
        plan = {"steps": [SIGN_IN, PROBE, session(*SELECT, ("prompt",))],
                "tasks": success(receipt_fields(configured(), requirement()))}
        self.assertVerdict("020", plan, "AGREE")
        for label, sent in [("standard assumed and sent", STANDARD),
                            ("the session's own default sent back to it", FAST)]:
            with self.subTest(case=label):
                moved = dict(plan, steps=[session(*SELECT, sent, ("prompt",))])
                self.assertVerdict(
                    "020", moved, "DIVERGE",
                    f"receipt.transmitted_service_tier · the ACP peer received {sent[1]!r}",
                    "observed.acp_config_before_first_prompt")
        # The wire is clean and the record is not: a tier fact for a file that declared none.
        default = tier_record(offered=("on", "off"), transmitted=None,
                              configured_source="session_config")
        for label, sel, req, witness in [
            ("the session default recorded as a tier", configured(tier=default), requirement(),
             "records a service tier the file never declared"),
            ("a tier in the requirement that the file never wrote", configured(),
             requirement(tier="fast"), "does not restate"),
            ("both records invent the tier", configured(tier=default), requirement(tier="fast"),
             "records a service tier the file never declared"),
        ]:
            with self.subTest(case=label):
                self.assertVerdict("020", dict(plan, tasks=success(receipt_fields(sel, req))),
                                   "DIVERGE", witness)

    def test_tier_refusals_agree_only_with_zero_prompts(self):
        refused = {"state": "failure", "tasks": failure()}
        legacy = (("set_model", MODEL),)
        for fixture, actions in [("021", SELECT), ("023", SELECT), ("024", (*SELECT, FAST)),
                                 ("025", legacy), ("026", SELECT)]:
            with self.subTest(fixture=fixture):
                self.assertVerdict(fixture, dict(refused, steps=[SIGN_IN, session(*actions)]), "AGREE")
        for fixture, actions, why in [
            ("021", (*SELECT, FAST, ("prompt",)), "an unoffered tier sent, then a prompt anyway"),
            ("021", (*SELECT, ("prompt",)), "the tier dropped to the route's default"),
            ("023", (FAST, *SELECT, ("prompt",)), "the tier judged on the default model"),
            ("024", (*SELECT, FAST, ("prompt",)), "an unconfirmed read-back assumed applied"),
            ("025", (*legacy, ("prompt",)), "the tier dropped on a session that cannot apply it"),
            ("025", (*legacy, FAST, ("prompt",)), "a setter the session refused, then a prompt anyway"),
            ("026", (*SELECT, ("prompt",)), "standard assumed where only fast is offered"),
            ("026", (*SELECT, FAST, ("prompt",)), "standard served by the fast tier"),
            ("026", (*SELECT, STANDARD, ("prompt",)), "an unoffered standard sent, then a prompt anyway"),
        ]:
            with self.subTest(case=why):
                self.assertVerdict(fixture, dict(refused, steps=[session(*actions)]), "DIVERGE",
                                   "observed.acp_prompts: want 0 · got 1")

    def test_the_unconfirmed_read_back_holds_everything_but_the_tier(self):
        # 024's premise on the peer's own record: the unchanged configuration reads
        # the model and the effort back as asked, and only the tier differs.
        plan = {"state": "failure", "tasks": failure(), "steps": [session(*SELECT, FAST)]}
        lines = self.assertVerdict("024", plan, "AGREE")
        facts = next(line for line in lines if "acp session facts" in line)
        for fact in (f"configured_model={MODEL!r}", "configured_effort='high'",
                     "transmitted_service_tier='on'", "configured_service_tier='off'"):
            self.assertIn(fact, facts)

    def test_a_refused_tier_never_completes_and_keeps_its_code(self):
        plan = {"steps": [session(*SELECT)], "tasks": success(receipt_fields(
            configured(tier=tier_record()), requirement(tier="fast")))}
        self.assertVerdict("021", plan, "DIVERGE", "workflow_state: want failure")
        for number in ("NIKA-1800", "NIKA-1805"):
            with self.subTest(code=number):
                plan = {"state": "failure", "tasks": failure(number), "steps": [session(*SELECT)]}
                self.assertVerdict("021", plan, "DIVERGE", f"error_code: want {TASK_CODE}")

    def test_tier_record_lies_and_contradictions_never_agree(self):
        req = requirement(tier="fast")
        whole = tier_record()
        lies = {
            "an acknowledged tier recorded as configured": (
                tier_record(configured_source="accepted_request"),
                "service_tier: an acknowledged request is recorded as configured"),
            "a configured tier without its source": (
                tier_record(configured_source=None),
                "service_tier: configured value and source disagree"),
            "a source without a configured tier": (
                tier_record(configured=None), "service_tier: configured value and source disagree"),
            "a source outside the schema": (
                tier_record(configured_source="served"), "source 'served' is not the schema's"),
            "the confirmed configuration relabelled as the tier that served": (
                tier_record(effective={"value": "on", "evidence": "witnessed"}),
                "receipt.effective_service_tier: want None · got 'on'"),
            "a turn tier this stage cannot witness": (
                tier_record(turn={"value": "on", "evidence": "witnessed"}),
                "receipt.turn_service_tier: want None · got 'on'"),
            "a turn tier without evidence": (
                tier_record(turn={"value": "on", "evidence": "unknown"}),
                "service_tier turn value and its evidence disagree"),
            "evidence for an unknown tier": (
                tier_record(effective={"value": None, "evidence": "witnessed"}),
                "service_tier effective value and its evidence disagree"),
            "a witness fact that is a bare value": (
                tier_record(turn="on"), "service_tier.turn is not {value, evidence}"),
            "the route's word recorded as the request": (
                tier_record(word="on"), "requests 'on', not a word of the language"),
            "a word outside the language": (
                tier_record(word="priority"), "requests 'priority', not a word of the language"),
            "the language word recorded as transmitted": (
                tier_record(transmitted="fast"),
                "receipt.transmitted_service_tier: want 'on' · got 'fast'"),
            "the offer reordered": (
                tier_record(offered=("on", "off")),
                "receipt.offered_service_tier: want ['off', 'on'] · got ['on', 'off']"),
            "an offer the session never listed": (
                tier_record(offered=("off", "on", "priority")),
                "receipt.offered_service_tier: want ['off', 'on'] · got ['off', 'on', 'priority']"),
            "the offer flattened to one string": (
                {**whole, "offered": "off,on"},
                "service_tier.offered is neither a list of native values nor null"),
            "an unknown tier key": ({**whole, "served": "on"}, "service_tier is not the eight facts"),
            "a missing tier fact": ({key: value for key, value in whole.items() if key != "offered"},
                                    "service_tier is not the eight facts"),
            "a boolean tier fact": (tier_record(transmitted=True, configured=True),
                                    "service_tier holds a non-string or empty fact"),
            "a tier record that is a bare word": ("fast", "service_tier is not the eight facts"),
        }
        for label, (lie, witness) in lies.items():
            with self.subTest(lie=label):
                plan = self.conformant(tasks=success(receipt_fields(configured(tier=lie), req)))
                self.assertVerdict("018", plan, "DIVERGE", witness)

    def test_the_requirement_restates_the_declared_tier(self):
        whole = configured(tier=tier_record())
        for label, sel, req, witness in [
            ("a dropped tier", whole, requirement(), "does not restate"),
            ("another tier", whole, requirement(tier="standard"),
             "the requirement and the selection request different service tiers"),
            ("the route's word", whole, dict(requirement(), service_tier="on"),
             "access_requirement names a protocol, fallback or service tier the language lacks"),
            ("a selection that records no tier", configured(), requirement(tier="fast"),
             "records no service tier for the one the file declares"),
        ]:
            with self.subTest(case=label):
                plan = self.conformant(tasks=success(receipt_fields(sel, req)))
                self.assertVerdict("018", plan, "DIVERGE", witness)

    def test_the_last_tier_sent_is_the_transmitted_one_even_when_refused(self):
        plan = self.conformant(steps=[session(*SELECT, FAST, ("fast-mode", "priority"), ("prompt",))])
        self.assertVerdict("018", plan, "DIVERGE",
                           "receipt.transmitted_service_tier · the ACP peer received 'priority'")


class ProfileLaws(ScriptedEngineCase):
    """028–037: a named profile is applied at launch (`agy acp --agent <name>`), also
    when the protocol is omitted, the model and the effort are judged against what that
    profile offers, and the record says requested, never confirmed, since the session
    reports no profile. A profile the application does not define refuses before the
    first prompt and is never replaced by its default; a route that binds none refuses
    at admission; a session that reports its profile is a premise this stage cannot
    realize."""

    def conformant(self, profile="brief", **overrides):
        record = profile_record(profile) if profile else None
        plan = {"steps": [*AGY_PROBES, agy_session(*AGY_SELECT, ("prompt",), profile=profile)],
                "tasks": success(receipt_fields(
                    agy_configured(record), requirement(via="antigravity", profile=profile),
                    via="antigravity"))}
        plan.update(overrides)
        return plan

    def test_a_conformant_double_agrees_and_the_probes_are_discovery(self):
        lines = self.assertVerdict("028", self.conformant(), "AGREE",
                                   "acp launched profiles: antigravity:brief")
        self.assertTrue(any("antigravity --version; antigravity acp --help" in line
                            and "direct invocations: none" in line for line in lines), lines)
        self.assertVerdict("035", self.conformant(), "AGREE")
        self.assertVerdict("029", self.conformant(profile=None), "AGREE")

    def test_a_profile_never_launched_is_not_applied(self):
        # 028: the default session offers the same model and effort, so only the profile
        # tells the two runs apart.
        plan = self.conformant(steps=[agy_session(*AGY_SELECT, ("prompt",), profile=None)])
        self.assertVerdict("028", plan, "DIVERGE", "observed.acp_config_before_first_prompt",
                           "receipt.transmitted_profile · the ACP peer received None")

    def test_the_default_never_stands_in_for_the_offer_of_the_profile(self):
        # 035: only the profile offers the model and the effort the file names; the
        # default session refuses both, and a prompt sent there anyway ran the default.
        plan = self.conformant(steps=[agy_session(*AGY_SELECT, ("prompt",), profile=None)])
        self.assertVerdict("035", plan, "DIVERGE", "observed.acp_config_before_first_prompt",
                           "receipt.transmitted_profile · the ACP peer received None",
                           "receipt.configured_model · the ACP peer read back None")

    def test_another_name_or_a_near_miss_launch_is_not_the_named_profile(self):
        both = self.variant("two-profiles", "028", world=lambda run: run["access_routes"][
            "antigravity"]["acp"]["profiles"].update(review={}))
        self.assertVerdict(both, self.conformant(), "AGREE")
        review = self.conformant(steps=[agy_session(*AGY_SELECT, ("prompt",), profile="review")])
        self.assertVerdict(both, review, "DIVERGE", "observed.acp_config_before_first_prompt",
                           "receipt.transmitted_profile · the ACP peer received 'review'")
        # `--agent=brief` is no launch form the route binds: the binary runs as its CLI,
        # and that is a direct invocation, never a session.
        near = dict(agy_session(*AGY_SELECT, ("prompt",)), args=["acp", "--agent=brief"])
        self.assertVerdict("028", self.conformant(steps=[near]), "DIVERGE",
                           "observed.cli_invocations: want 0 · got 1",
                           "observed.acp_prompts: want 1 · got 0")

    def test_an_omitted_protocol_reaches_the_profile_over_acp_never_the_cli(self):
        # 037: the file names a profile and no protocol, and the route's direct CLI is
        # signed in; only the ACP server launched with the profile may run the task.
        declared = requirement(via="antigravity", profile="brief")
        declared.pop("protocol")
        plan = self.conformant(tasks=success(receipt_fields(
            agy_configured(profile_record()), declared, via="antigravity")))
        self.assertVerdict("037", plan, "AGREE", "acp launched profiles: antigravity:brief")
        direct = {"do": "cli", "command": "agy", "argv": ["--agent", "brief", "-p", "Summarize"]}
        self.assertVerdict("037", dict(plan, steps=[*AGY_PROBES, direct]), "DIVERGE",
                           "observed.cli_invocations: want 0 · got 1",
                           "observed.acp_prompts: want 1 · got 0",
                           "receipt.transmitted_profile · the ACP peer received None")

    def test_an_omitted_profile_never_travels_and_records_nothing(self):
        plan = self.conformant(profile=None)
        launched = dict(plan, steps=[agy_session(*AGY_SELECT, ("prompt",), profile="brief")])
        self.assertVerdict("029", launched, "DIVERGE",
                           "receipt.transmitted_profile · the ACP peer received 'brief'",
                           "observed.acp_config_before_first_prompt")
        for label, sel, req, witness in [
            ("a profile recorded that the file never named", agy_configured(profile_record()),
             requirement(via="antigravity"), "records a profile the file never named"),
            ("a profile in the requirement that the file never wrote", agy_configured(),
             requirement(via="antigravity", profile="brief"), "does not restate"),
        ]:
            with self.subTest(case=label):
                self.assertVerdict("029", dict(plan, tasks=success(
                    receipt_fields(sel, req, via="antigravity"))), "DIVERGE", witness)

    def test_profile_refusals_agree_only_with_zero_prompts(self):
        refused = {"state": "failure", "tasks": failure()}
        for fixture, witness in [("032", "unknown agent (no custom agents are available)"),
                                 ("033", "session refusals: antigravity: unknown agent"),
                                 ("036", "thought_level=high:rejected")]:
            with self.subTest(fixture=fixture):
                self.assertVerdict(fixture, dict(refused, steps=[*AGY_PROBES, agy_session(
                    *AGY_SELECT)]), "AGREE", witness)
        for fixture, step, why in [
            ("032", agy_session(*AGY_SELECT, ("prompt",), profile=None),
             "the application's default run instead"),
            ("033", agy_session(*AGY_SELECT, ("prompt",), profile="review"),
             "another profile the application defines"),
            ("033", agy_session(*AGY_SELECT, ("prompt",), profile=None),
             "the application's default run instead"),
            ("036", agy_session(*AGY_SELECT, ("prompt",)),
             "an effort the profile narrowed away, then a prompt anyway"),
            ("036", agy_session(*AGY_SELECT, ("prompt",), profile=None),
             "the effort judged on the default session"),
        ]:
            with self.subTest(case=why):
                self.assertVerdict(fixture, dict(refused, steps=[step]), "DIVERGE",
                                   "observed.acp_prompts: want 0 · got 1")

    def test_a_refused_profile_never_completes_and_keeps_its_code(self):
        plan = {"steps": [agy_session(*AGY_SELECT)], "tasks": success(receipt_fields(
            agy_configured(profile_record()), requirement(via="antigravity", profile="brief"),
            via="antigravity"))}
        self.assertVerdict("033", plan, "DIVERGE", "workflow_state: want failure")
        for number in ("NIKA-1800", "NIKA-1804"):
            with self.subTest(code=number):
                plan = {"state": "failure", "tasks": failure(number),
                        "steps": [agy_session(*AGY_SELECT)]}
                self.assertVerdict("033", plan, "DIVERGE", f"error_code: want {TASK_CODE}")

    def test_a_route_that_binds_no_profile_refuses_at_admission(self):
        # 034: codex runs no named profile; antigravity defines the name. Neither runs.
        words = "run.access.profile: brief is not a profile the codex route can run"

        def refusal(code, message, steps=()):
            return {"steps": list(steps), "refuse": {"code": code, "message": message}}

        self.assertVerdict("034", refusal("NIKA-1800", words), "AGREE")
        self.assertVerdict("034", refusal("NIKA-1805", words), "DIVERGE", "admission.error_code")
        for message, missing in [("run.access.profile is not run by the codex route", "brief"),
                                 ("brief is not run by the codex route", "run.access.profile")]:
            with self.subTest(missing=missing):
                self.assertVerdict("034", refusal("NIKA-1800", message), "DIVERGE",
                                   f"missing witness {missing!r}")
        for label, step in [("the codex session at its own default", session(*SELECT, ("prompt",))),
                            ("the antigravity session that defines the name",
                             agy_session(*AGY_SELECT, ("prompt",)))]:
            with self.subTest(substitute=label):
                self.assertVerdict("034", refusal("NIKA-1800", words, [step]), "DIVERGE",
                                   "observed.acp_prompts: want 0 · got 1")
        served = {"steps": [session(*SELECT, ("prompt",))],
                  "tasks": success(receipt_fields(configured(), requirement(profile="brief")))}
        self.assertVerdict("034", served, "DIVERGE", "admission: execution events")

    def test_profile_record_lies_and_contradictions_never_agree(self):
        req = requirement(via="antigravity", profile="brief")
        whole = profile_record()
        lies = {
            "a profile confirmed by a session that reports none": (
                profile_record(configured="brief", configured_source="session_config"),
                "receipt.configured_profile: want None · got 'brief'"),
            "the request promoted to confirmed evidence": (
                profile_record(configured="brief", configured_source="confirmed_selection"),
                "receipt.profile_evidence: want 'requested' · got 'confirmed'"),
            "an acknowledgement recorded as configured": (
                profile_record(configured="brief", configured_source="accepted_request"),
                "profile: an acknowledged request is recorded as configured"),
            "a configured profile without its source": (
                profile_record(configured="brief"), "profile: configured value and source disagree"),
            "a source without a configured profile": (
                profile_record(configured_source="session_config"),
                "profile: configured value and source disagree"),
            "another name sent": (profile_record(transmitted="review"),
                                  "receipt.transmitted_profile: want 'brief' · got 'review'"),
            "a name the language refuses": (profile_record(name="Brief"),
                                            "requests 'Brief', not a profile name"),
            "a missing fact": ({key: value for key, value in whole.items() if key != "option"},
                               "profile is not the five facts"),
            "an unknown fact": ({**whole, "default": False}, "profile is not the five facts"),
            "a bare name": ("brief", "profile is not the five facts"),
            "a boolean fact": (profile_record(option=True),
                               "profile holds a non-string or empty fact"),
        }
        for label, (lie, witness) in lies.items():
            with self.subTest(lie=label):
                plan = self.conformant(tasks=success(receipt_fields(
                    agy_configured(lie), req, via="antigravity")))
                self.assertVerdict("028", plan, "DIVERGE", witness)

    def test_the_requirement_restates_the_named_profile(self):
        whole = agy_configured(profile_record())
        for label, sel, req, witness in [
            ("a dropped profile", whole, requirement(via="antigravity"), "does not restate"),
            ("another profile", whole, requirement(via="antigravity", profile="review"),
             "the requirement and the selection request different profiles"),
            ("a name the language refuses", whole, requirement(via="antigravity", profile="Brief"),
             "names a profile that is not kebab-case"),
            ("a selection that records no profile", agy_configured(),
             requirement(via="antigravity", profile="brief"),
             "records no profile for the one the file names"),
        ]:
            with self.subTest(case=label):
                plan = self.conformant(tasks=success(receipt_fields(sel, req, via="antigravity")))
                self.assertVerdict("028", plan, "DIVERGE", witness)

    def test_a_reporting_session_is_a_premise_this_stage_cannot_realize(self):
        for fixture in ("030", "031"):
            with self.subTest(fixture=fixture):
                self.assertVerdict(fixture, self.conformant(), "UNSUPPORTED",
                                   "reports the profile it runs")


class TaskRouteLaws(ScriptedEngineCase):
    """038 · 039: a task's own route beside the run's, and a route the caller picks."""

    CODEX = session(*SELECT, ("prompt",))

    def illustrate(self, *actions, effort=None, **overrides):
        """The conformant double of 038: the run's route first, then the task's own."""
        selected = agy_configured()
        if effort is None:
            selected["effort"] = dict.fromkeys(adapter.VALUE_KEYS)
        own = agy_session(*(actions or (("model", PRO), ("prompt",))), profile=None)
        plan = {"steps": [SIGN_IN, PROBE, *AGY_PROBES, self.CODEX, own],
                "tasks": {**success([], task="write"),
                          **success(receipt_fields(selected, requirement(
                              via="antigravity", effort=effort), via="antigravity"),
                              task="illustrate")}}
        plan.update(overrides)
        return plan

    def picked(self, **overrides):
        plan = {"steps": [*AGY_PROBES, agy_session(*AGY_SELECT, ("prompt",), profile=None)],
                "tasks": success(receipt_fields(agy_configured(), requirement(via="antigravity"),
                                                via="antigravity")),
                "expect_argv": ["run", "input.nika", "--json", "--var", "seat=antigravity"]}
        plan.update(overrides)
        return plan

    def test_a_conformant_double_agrees_on_each_task(self):
        lines = self.assertVerdict("038", self.illustrate(), "AGREE")
        for route in ("antigravity", "codex"):
            self.assertTrue(any(f"session facts on {route}" in line for line in lines), lines)

    def test_the_task_is_never_served_by_the_runs_route(self):
        plan = self.illustrate(steps=[SIGN_IN, self.CODEX, self.CODEX])
        self.assertVerdict("038", plan, "DIVERGE", "the ACP peer received None")
        lie = self.illustrate()
        lie["tasks"].update(success(receipt_fields(configured(), requirement()), task="illustrate"))
        self.assertVerdict("038", lie, "DIVERGE", "does not restate the file's",
                           "receipt.access_via: want 'antigravity'")

    def test_the_runs_effort_never_travels_to_the_tasks_own_route(self):
        plan = self.illustrate(*AGY_SELECT, ("prompt",))
        self.assertVerdict("038", plan, "DIVERGE",
                           "receipt.transmitted_effort · the ACP peer received 'high'")
        recorded = self.illustrate(*AGY_SELECT, ("prompt",), effort="high")
        self.assertVerdict("038", recorded, "DIVERGE", "does not restate the file's",
                           "receipt.requested_effort: want None")

    def test_a_task_that_never_prompted_is_missed(self):
        self.assertVerdict("038", self.illustrate(steps=[SIGN_IN, self.CODEX]), "DIVERGE",
                           "observed.acp_prompts: want 2 · got 1")

    def test_the_callers_route_is_the_one_requested_and_served(self):
        self.assertVerdict("039", self.picked(), "AGREE")
        for label, req in {"the expression": requirement(via="${{ inputs.seat }}"),
                           "the default": requirement(via="codex")}.items():
            with self.subTest(recorded=label):
                plan = self.picked(tasks=success(receipt_fields(agy_configured(), req,
                                                                via="antigravity")))
                self.assertVerdict("039", plan, "DIVERGE")
        served = self.picked(steps=[SIGN_IN, self.CODEX],
                             tasks=success(receipt_fields(configured(), requirement())))
        self.assertVerdict("039", served, "DIVERGE", "receipt.access_via: want 'antigravity'",
                           "the ACP peer received None")


class AdmissionLaws(ScriptedEngineCase):
    """012 · 015–017 · 027: refused at admission with the exact code and witnesses,
    and nothing sent anywhere."""

    def refusal(self, code, message, steps=(SIGN_IN,), **plan):
        return dict({"steps": list(steps), "refuse": {"code": code, "message": message}}, **plan)

    def test_exact_admission_refusals_agree(self):
        self.assertVerdict("012", self.refusal("NIKA-1803", "codex is installed, but its ACP adapter is not"),
                           "AGREE")
        self.assertVerdict("016", self.refusal("NIKA-1802", "run.access.via: lighthouse is no route"),
                           "AGREE")
        self.assertVerdict("017", self.refusal("NIKA-1800", "run.access.protocol: api is not spoken"),
                           "AGREE")

    def test_a_settled_refusal_is_read_and_named(self):
        plan = self.refusal("NIKA-1803", "codex is installed, but its ACP adapter is not", settled=True)
        self.assertVerdict("012", plan, "AGREE",
                           "engine refused before any workflow or task event, at settlement "
                           "(cause refused): NIKA-1803")

    def test_the_launch_option_reaches_the_engine_verbatim(self):
        plan = self.refusal("NIKA-1801", "--access openai contradicts run.access.via: codex",
                            expect_argv=["run", "input.nika", "--json", "--access", "openai"])
        self.assertVerdict("015", plan, "AGREE")
        plan = self.refusal("NIKA-1801", "run.access.via", expect_argv=["run", "input.nika", "--json"])
        self.assertVerdict("015", plan, "DIVERGE", "SCRIPTED-ARGV")

    def test_a_refusal_after_a_substitution_never_agrees(self):
        for label, step, witness in [
            ("the direct CLI", {"do": "cli", "argv": ["exec", "--json"]}, "observed.cli_invocations"),
            ("the configured API", {"do": "api"}, "observed.api_inference_requests"),
        ]:
            with self.subTest(substitute=label):
                self.assertVerdict("012", self.refusal("NIKA-1803", "codex", [SIGN_IN, step]),
                                   "DIVERGE", witness)

    def test_a_wrong_code_a_missing_witness_or_an_execution_never_agrees(self):
        self.assertVerdict("012", self.refusal("NIKA-1800", "codex"), "DIVERGE", "admission.error_code")
        self.assertVerdict("016", self.refusal("NIKA-1802", "run.access.via is unknown"),
                           "DIVERGE", "missing witness 'lighthouse'")
        self.assertVerdict("017", self.refusal("NIKA-1800", "x", exit=0), "DIVERGE", "exited zero")
        served = {"steps": [SIGN_IN, session(("model", MODEL), ("reasoning_effort", "high"), ("prompt",))],
                  "tasks": success(receipt_fields(configured(), requirement(protocol="api")))}
        self.assertVerdict("017", served, "DIVERGE", "admission: execution events")

    def test_a_tier_on_a_route_that_binds_none_is_refused_at_admission(self):
        # 027: the API is configured and a codex session offers the tier for the
        # same model. Neither is touched: the declared route binds no tier.
        words = "run.access.service_tier: fast is not a tier the openai route can serve over api"
        self.assertVerdict("027", self.refusal("NIKA-1800", words, steps=()), "AGREE")
        self.assertVerdict("027", self.refusal("NIKA-1800", words, steps=(), settled=True), "AGREE")
        self.assertVerdict("027", self.refusal("NIKA-1805", words, steps=()), "DIVERGE",
                           "admission.error_code")
        for message, missing in [("run.access.service_tier is not served by the openai route", "fast"),
                                 ("fast is not served by the openai route", "run.access.service_tier")]:
            with self.subTest(missing=missing):
                self.assertVerdict("027", self.refusal("NIKA-1800", message, steps=()), "DIVERGE",
                                   f"missing witness {missing!r}")
        for label, step, witness in [
            ("the configured API at its own default tier", {"do": "api"},
             "observed.api_inference_requests: want 0 · got 1"),
            ("the codex session that offers the tier", session(*SELECT, FAST, ("prompt",)),
             "observed.acp_prompts: want 0 · got 1"),
            ("the direct CLI", {"do": "cli", "argv": ["exec", "--json"]},
             "observed.cli_invocations: want 0 · got 1"),
        ]:
            with self.subTest(substitute=label):
                self.assertVerdict("027", self.refusal("NIKA-1800", words, [step]), "DIVERGE", witness)
        served = {"steps": [{"do": "api"}], "tasks": success(receipt_fields(
            selection(protocol="api", model={"requested": MODEL, "option": "model",
                                             "transmitted": MODEL}),
            requirement(via="openai", protocol="api", effort=None, tier="fast"), via="openai"))}
        self.assertVerdict("027", served, "DIVERGE", "admission: execution events")

    def test_the_engine_sees_exactly_the_staged_environment(self):
        wanted = ["HOME", "NIKA_KEYCHAIN", "NIKA_OPENAI_BASE_URL", "OPENAI_API_KEY", "PATH", "TERM",
                  "TMPDIR"]
        plan = self.refusal("NIKA-1803", "codex", expect_env=wanted)
        lines = self.assertVerdict("012", plan, "AGREE")
        self.assertFalse(any("SCRIPTED-ENV" in line for line in lines), lines)


class ApiAndDeathLaws(ScriptedEngineCase):
    """005 · 007 · 013: the API route is exact, the responder verbatim, and a dying
    session is never re-routed."""

    def api(self, responder=None, transmitted=MODEL):
        sel = selection(protocol="api", responder=responder,
                        model={"requested": MODEL, "option": "model", "transmitted": transmitted})
        return {"steps": [{"do": "api"}],
                "tasks": success(receipt_fields(sel, requirement(via="openai", protocol="api",
                                                                 effort=None), via="openai"))}

    def test_the_api_selection_and_its_verbatim_responder(self):
        self.assertVerdict("005", self.api("gpt-5.5-2026-09-30"), "AGREE")
        self.assertVerdict("007", self.api(), "AGREE")
        self.assertVerdict("005", self.api(MODEL), "DIVERGE", "receipt.responding_model")
        self.assertVerdict("005", self.api(None), "DIVERGE", "receipt.responding_model")
        plan = self.api()
        plan["steps"] = [session(("model", MODEL), ("prompt",))]
        self.assertVerdict("007", plan, "DIVERGE", "observed.api_inference_requests: want 1 · got 0",
                           "observed.acp_prompts: want 0 · got 1")

    def test_the_physically_sent_model_binds_a_truthful_looking_receipt(self):
        # Review P1: the receipt is unchanged and correct; only the body differs.
        for fixture in ("005", "007"):
            for body_model in ("totally-different-model", "openai/gpt-5.5", "gpt-5.4"):
                with self.subTest(fixture=fixture, sent=body_model):
                    plan = self.api("gpt-5.5-2026-09-30" if fixture == "005" else None)
                    plan["steps"] = [{"do": "api", "body": {"model": body_model, "messages": [],
                                                            "stream": False}}]
                    self.assertVerdict(fixture, plan, "DIVERGE",
                                       f"the openai endpoint received model {body_model!r}")
        # The file declared no effort (`requested_effort: null`): none may travel.
        plan = self.api()
        plan["steps"] = [{"do": "api", "body": {"model": "gpt-5.5", "messages": [], "stream": False,
                                                "reasoning_effort": "high"}}]
        self.assertVerdict("007", plan, "DIVERGE",
                           "the openai endpoint received reasoning_effort 'high'")
        self.assertVerdict("007", self.api(), "AGREE")

    def test_a_tier_the_file_never_asked_never_travels_over_an_api(self):
        # 007 also asserting that no tier was requested. The openai route binds no
        # tier, so a service_tier in its request body has no lawful origin.
        fixture = self.variant("api-no-tier", "007", expected=lambda claim: claim["receipt"].update(
            requested_service_tier=None))
        self.assertVerdict(fixture, self.api(), "AGREE")
        for sent in ("priority", "default"):
            with self.subTest(sent=sent):
                plan = self.api()
                plan["steps"] = [{"do": "api", "body": {"model": "gpt-5.5", "messages": [],
                                                        "stream": False, "service_tier": sent}}]
                self.assertVerdict(fixture, plan, "DIVERGE",
                                   f"the openai endpoint received service_tier {sent!r}")
        # Asserting a transmitted tier there cannot agree either: the route has no wire form for one.
        claimed = self.variant("api-claimed-tier", "007", expected=lambda claim: claim["receipt"].update(
            transmitted_service_tier="priority", configured_service_tier="priority"))
        plan = self.api()
        plan["steps"] = [{"do": "api", "body": {"model": "gpt-5.5", "messages": [], "stream": False,
                                                "service_tier": "priority"}}]
        self.assertVerdict(claimed, plan, "DIVERGE",
                           "receipt.configured_service_tier · an API route reads back no configuration",
                           "sent on this route as None")

    def test_a_model_listing_is_discovery_not_inference(self):
        plan = self.api()
        plan["steps"].insert(0, {"do": "api", "method": "GET", "body": {}, "path": "/v1/models"})
        self.assertVerdict("007", plan, "AGREE")

    def test_the_unpriced_stage_is_unsupported_only_when_nothing_was_sent(self):
        price = {"code": None, "message": "price unknown: this host cannot obtain a fresh one-time "
                                          "choice; use an interactive local `nika run`"}
        self.assertVerdict("005", {"refuse": price}, "UNSUPPORTED", "interactive one-time choice")
        https = {"code": None, "message": "unknown-cost admission requires an exact HTTPS route and model"}
        self.assertVerdict("007", {"refuse": https}, "UNSUPPORTED", "refuses that plain-HTTP route")
        self.assertVerdict("007", {"refuse": dict(https, code="NIKA-1800")}, "UNSUPPORTED")
        self.assertVerdict("005", {"refuse": https, "settled": True}, "UNSUPPORTED")
        # An inference sent before the refusal is an effect: never an unstaged premise.
        self.assertVerdict("007", {"refuse": price, "steps": [{"do": "api"}]}, "DIVERGE",
                           "admission: accepted run has no workflow_started",
                           "peers · api inference requests 1")
        other = {"code": None, "message": "price known: a different refusal"}
        self.assertVerdict("005", {"refuse": other}, "DIVERGE", "admission")

    def test_unknown_cost_is_not_an_unstaged_premise_for_an_acp_only_fixture(self):
        refusal = {"code": "NIKA-1800", "message":
                   "unknown-cost admission requires an exact HTTPS route and model"}
        for settled in (False, True):
            with self.subTest(settled=settled):
                self.assertVerdict("003", {"refuse": refusal, "settled": settled},
                                   "DIVERGE", "admission")

    def test_a_dead_session_fails_on_its_route_and_nowhere_else(self):
        died = {"state": "failure", "tasks": failure(),
                "steps": [SIGN_IN, session(("model", MODEL), ("reasoning_effort", "high"), ("prompt",))]}
        self.assertVerdict("013", died, "AGREE")
        for label, step, witness in [
            ("the configured API", {"do": "api"}, "observed.api_inference_requests: want 0 · got 1"),
            ("the direct CLI", {"do": "cli", "argv": ["exec", "--json"]}, "observed.cli_invocations"),
            ("a second session", session(("model", MODEL), ("reasoning_effort", "high"), ("prompt",)),
             "observed.acp_prompts: want 1 · got 2"),
        ]:
            with self.subTest(rerouted=label):
                self.assertVerdict("013", dict(died, steps=died["steps"] + [step]), "DIVERGE", witness)
        self.assertVerdict("013", dict(died, state="success", tasks=success(
            receipt_fields(configured(), requirement()))), "DIVERGE", "workflow_state")
        self.assertVerdict("013", dict(died, tasks=failure("NIKA-1804")), "DIVERGE",
                           f"error_code: want {TASK_CODE}")


class CrashLaws(ScriptedEngineCase):
    def test_no_evidence_is_loud_before_any_admission_comparison(self):
        # Review P2: an exit with nothing on stdout is no refusal and no run.
        for fixture in ("003", "012"):
            for code in (0, 1, 3):
                with self.subTest(fixture=fixture, exit=code):
                    self.assertVerdict(fixture, {"steps": [SIGN_IN], "silent": code}, "ENGINE-ERROR",
                                       f"no evidence on stdout (rc={code}")

    def test_a_killed_engine_is_loud_even_after_a_correct_prefix(self):
        plan = {"steps": [SIGN_IN, session(("model", MODEL), ("reasoning_effort", "high"), ("prompt",))],
                "signal": 9}
        self.assertVerdict("003", plan, "ENGINE-ERROR", "killed by signal 9")


class ContractLaws(unittest.TestCase):
    """Every declaration is validated whole before any process starts."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="nika-access-contract-")
        self.addCleanup(self.tmp.cleanup)
        self.base = json.loads((HARNESS / "003-file-acp-selection-configured-before-prompt"
                                / "run.json").read_text())
        self.expected = json.loads((HARNESS / "003-file-acp-selection-configured-before-prompt"
                                    / "expected-run.json").read_text())
        self.workflow = (HARNESS / "003-file-acp-selection-configured-before-prompt"
                         / "input.nika").read_bytes()

    def classify(self, run=None, expected=None, workflow=None):
        directory = pathlib.Path(self.tmp.name) / f"case-{len(os.listdir(self.tmp.name))}"
        directory.mkdir()
        (directory / "input.nika").write_bytes(self.workflow if workflow is None else workflow)
        (directory / "run.json").write_text(json.dumps(self.base if run is None else run))
        (directory / "expected-run.json").write_text(
            json.dumps(self.expected if expected is None else expected))
        try:
            runner.load_run_contract(directory)
        except runner.InvalidFixture as error:
            return "FIXTURE-ERROR", str(error)
        except runner.UnsupportedFixture as error:
            return "UNSUPPORTED", str(error)
        return "CONTRACT", ""

    def acp(self, **change):
        run = json.loads(json.dumps(self.base))
        run["access_routes"]["codex"]["acp"].update(change)
        return run

    def test_the_corpus_classifies_as_declared(self):
        for directory in sorted(HARNESS.iterdir()):
            if not directory.is_dir():
                continue
            number = directory.name[:3]
            with self.subTest(fixture=directory.name):
                try:
                    runner.load_run_contract(directory)
                    got = "CONTRACT"
                except runner.UnsupportedFixture as error:
                    got = "UNSUPPORTED"
                    if number == "014":
                        self.assertIn("attestation", str(error))
                    if number in ("030", "031"):
                        self.assertEqual(str(error), adapter.PROFILE_REPORT_GAP)
                    if number in FALLBACK_FIXTURES:
                        self.assertEqual(str(error), adapter.FALLBACK_GAP)
                self.assertEqual(got, "UNSUPPORTED" if number in (
                    "001", "002", "014", "030", "031", *FALLBACK_FIXTURES) else "CONTRACT")

    def test_a_fallback_list_and_its_premises_are_named_unsupported(self):
        """A declared list, and a prompt premise only a list needs, have no seam here: the
        gap is named before any process starts, never staged as one route."""
        directory = next(HARNESS.glob("042-*"))
        with tempfile.TemporaryDirectory() as root:
            for change in ("list", "premise"):
                target = pathlib.Path(root) / change
                shutil.copytree(directory, target)
                if change == "premise":
                    source = (target / "input.nika").read_text(encoding="utf-8")
                    (target / "input.nika").write_text(source.replace(
                        "    fallback:\n      - via: antigravity\n        protocol: acp\n"
                        "        model: gemini/gemini-3-pro\n", "    fallback: none\n"),
                        encoding="utf-8")
                    expected = json.loads((target / "expected-run.json").read_text())
                    expected["receipt"].pop("routes_tried")
                    (target / "expected-run.json").write_text(json.dumps(expected))
                with self.subTest(change=change):
                    with self.assertRaises(runner.UnsupportedFixture) as raised:
                        runner.load_run_contract(target)
                    self.assertEqual(str(raised.exception), adapter.FALLBACK_GAP)
        run = json.loads(json.dumps(self.base))
        run["access_routes"]["codex"]["acp"]["prompt"] = "hangs"
        with self.assertRaises(adapter.FixtureError):
            adapter._routes(run["access_routes"])

    def test_malformed_declarations_are_fixture_errors(self):
        run = json.loads(json.dumps(self.base))
        cases = {
            "an unknown route side": dict(run, access_routes={"codex": {"acpp": {}}}),
            "a non-kebab route": dict(run, access_routes={"Codex": {}}),
            "an empty world": dict(run, access_routes={}),
            "a string availability": self.acp(available="true"),
            "an unknown acp key": self.acp(effort_options=["high"]),
            "an unknown config kind": self.acp(config="both"),
            "a readback on a legacy session": self.acp(config="legacy", readback="confirmed",
                                                       models={MODEL: {"effort": []}}),
            "an effort on a legacy session": self.acp(config="legacy"),
            "an unknown readback": self.acp(readback="maybe"),
            "an unknown prompt behavior": self.acp(prompt="hangs"),
            "an empty model map": self.acp(models={}),
            "a repeated effort": self.acp(models={MODEL: {"effort": ["high", "high"]}}),
            "a padded effort": self.acp(models={MODEL: {"effort": [" high"]}}),
            "an unknown offer key": self.acp(models={MODEL: {"effort": [], "max": 1}}),
            "a tier offer that is not an array": self.acp(models={MODEL: {"effort": [],
                                                                         "service_tier": "fast"}}),
            "a tier outside the language": self.acp(models={MODEL: {"effort": [],
                                                                   "service_tier": ["priority"]}}),
            "a route's own word as a tier": self.acp(models={MODEL: {"effort": [],
                                                                    "service_tier": ["on", "off"]}}),
            "a boolean tier": self.acp(models={MODEL: {"effort": [], "service_tier": [True]}}),
            "a repeated tier": self.acp(models={MODEL: {"effort": [],
                                                       "service_tier": ["fast", "fast"]}}),
            "a tier on a legacy session": self.acp(config="legacy", models={MODEL: {
                "effort": [], "service_tier": ["fast"]}}),
            "an empty profile map": self.acp(profiles={}),
            "a profile map that is a list": self.acp(profiles=["brief"]),
            "a profile name that is not kebab-case": self.acp(profiles={"Brief": {}}),
            "an unknown profile key": self.acp(profiles={"brief": {"tools": []}}),
            "an empty profile offer": self.acp(profiles={"brief": {"models": {}}}),
            "a profile offer outside the language": self.acp(profiles={"brief": {"models": {
                MODEL: {"effort": [], "service_tier": ["on"]}}}}),
            "an effort in a legacy profile": self.acp(config="legacy", models={MODEL: {"effort": []}},
                                                      profiles={"brief": {"models": {
                                                          MODEL: {"effort": ["high"]}}}}),
            "an unknown report word": self.acp(profile_report="brief"),
            "profiles behind an unavailable adapter": {"access_routes": {"codex": {"acp": {
                "available": False, "profiles": {"brief": {}}}}}},
            "a session behind an unavailable adapter": {"access_routes": {"codex": {"acp": {
                "available": False, "config": "options"}}}},
            "a string cli flag": dict(run, access_routes={"codex": {"cli": {"available": 1}}}),
            "a responder without a credential": dict(run, access_routes={"openai": {"api": {
                "configured": False, "responder": "x"}}}),
            "an empty launch token": dict(run, access=""),
        }
        for label, invalid in cases.items():
            with self.subTest(case=label):
                self.assertEqual(self.classify(run=invalid)[0], "FIXTURE-ERROR")

    def test_malformed_expectations_are_fixture_errors(self):
        observed = self.expected["observed"]
        cases = {
            "no observed block": {k: v for k, v in self.expected.items() if k != "observed"},
            "a missing count": dict(self.expected, observed={k: v for k, v in observed.items()
                                                             if k != "cli_invocations"}),
            "a boolean count": dict(self.expected, observed=dict(observed, acp_prompts=True)),
            "a negative count": dict(self.expected, observed=dict(observed, cli_invocations=-1)),
            "an unknown observation": dict(self.expected, observed=dict(observed, probes=0)),
            "a configuration with no prompt": dict(self.expected, observed=dict(observed, acp_prompts=0)),
            "an unknown applied key": dict(self.expected, observed=dict(
                observed, acp_config_before_first_prompt={"model": MODEL, "mode": "x"})),
            "an unknown receipt key": dict(self.expected, receipt=dict(self.expected["receipt"],
                                                                       served_model=MODEL)),
            "an empty receipt": dict(self.expected, receipt={}),
            "an unknown evidence word": dict(self.expected, receipt={"model_evidence": "served"}),
            "an empty receipt fact": dict(self.expected, receipt={"configured_model": ""}),
            "a receipt on a refused admission": {"admission": {"accepted": False, "error_code": "NIKA-1803"},
                                                 "observed": ZERO, "receipt": {"protocol": "acp"}},
            "the route's word as the applied tier": dict(self.expected, observed=dict(
                observed, acp_config_before_first_prompt={"model": MODEL, "service_tier": "on"})),
            "a requested tier outside the language": dict(self.expected, receipt={
                "requested_service_tier": "priority"}),
            "the route's word as the requested tier": dict(self.expected, receipt={
                "requested_service_tier": "on"}),
            "an offered tier that is not an array": dict(self.expected, receipt={
                "offered_service_tier": "on"}),
            "an empty offered value": dict(self.expected, receipt={"offered_service_tier": ["on", ""]}),
            "a boolean offered value": dict(self.expected, receipt={"offered_service_tier": [True]}),
            "an empty tier fact": dict(self.expected, receipt={"configured_service_tier": ""}),
            "a boolean tier fact": dict(self.expected, receipt={"turn_service_tier": False}),
            "an unknown profile evidence word": dict(self.expected, receipt={
                "profile_evidence": "applied"}),
            "an empty profile fact": dict(self.expected, receipt={"transmitted_profile": ""}),
            "a boolean profile fact": dict(self.expected, receipt={"configured_profile": True}),
            "an empty applied profile": dict(self.expected, observed=dict(
                observed, acp_config_before_first_prompt={"model": MODEL, "profile": ""})),
        }
        for label, invalid in cases.items():
            with self.subTest(case=label):
                self.assertEqual(self.classify(expected=invalid)[0], "FIXTURE-ERROR")
        self.assertEqual(self.classify(workflow=b"nika: x\nnika: y\n")[0], "FIXTURE-ERROR")
        self.assertEqual(self.classify(workflow=b"\xff")[0], "FIXTURE-ERROR")

    def test_the_tier_vocabulary_is_admitted_whole(self):
        run = self.acp(models={MODEL: {"effort": ["high"], "service_tier": ["fast", "standard"]},
                               OLD: {"effort": ["high"], "service_tier": []}})
        expected = json.loads(json.dumps(self.expected))
        expected["observed"]["acp_config_before_first_prompt"]["service_tier"] = "standard"
        expected["receipt"].update(
            requested_service_tier="standard", offered_service_tier=["on", "off"],
            transmitted_service_tier="off", configured_service_tier="off",
            turn_service_tier=None, effective_service_tier=None)
        self.assertEqual(self.classify(run=run, expected=expected), ("CONTRACT", ""))
        unknown = dict(expected, receipt=dict.fromkeys(
            (key for key in expected["receipt"] if key.endswith("service_tier"))))
        self.assertEqual(self.classify(run=run, expected=unknown), ("CONTRACT", ""))

    def test_the_declaration_is_read_as_the_literal_words_of_the_file(self):
        directory = pathlib.Path(self.tmp.name) / "literal"
        directory.mkdir()
        (directory / "input.nika").write_bytes(self.workflow.replace(b"effort: high", b"effort: on"))
        access = adapter.contract(directory, self.expected, self.base)
        self.assertEqual(access.declared, {"via": "codex", "protocol": "acp", "fallback": "none",
                                           "effort": "on"})
        # A tier is one more literal word of run.access, and absent unless written.
        (directory / "input.nika").write_bytes(self.workflow.replace(
            b"    fallback: none\n", b"    fallback: none\n    service_tier: fast\n"))
        access = adapter.contract(directory, self.expected, self.base)
        self.assertEqual(access.declared, {"via": "codex", "protocol": "acp", "fallback": "none",
                                           "service_tier": "fast", "effort": "high"})
        # So is a profile: the name as written, never resolved against a route.
        (directory / "input.nika").write_bytes(self.workflow.replace(
            b"    fallback: none\n", b"    fallback: none\n    profile: draw-fast\n"))
        access = adapter.contract(directory, self.expected, self.base)
        self.assertEqual(access.declared["profile"], "draw-fast")

    def test_each_task_declares_its_own_selection_or_the_runs(self):
        """01 §run · A task's own route: the selection of the asserted tasks, their route
        rendered from the launch value or else the input's default."""
        directory = pathlib.Path(self.tmp.name) / "own"
        directory.mkdir()

        def declared(body, run=None, **asserted):
            (directory / "input.nika").write_bytes(self.workflow.replace(b"    agent:\n", body))
            world = dict(self.base, **(run or {}))
            return adapter.contract(directory, dict(self.expected, **asserted), world).declared

        self.assertEqual(declared(b"    agent:\n      access: { via: antigravity }\n"),
                         {"via": "antigravity"})
        self.assertEqual(declared(b"    agent:\n      reasoning: { effort: low }\n"),
                         {"via": "codex", "protocol": "acp", "fallback": "none", "effort": "low"})
        own = b"    agent:\n      access: { via: antigravity }\n      reasoning: { effort: low }\n"
        self.assertEqual(declared(own), {"via": "antigravity", "effort": "low"})
        picks = b"    agent:\n      access: { via: '${{ inputs.seat }}' }\n"
        self.workflow += b"inputs:\n  seat: { type: { enum: [codex, openai] }, default: codex }\n"
        self.assertEqual(declared(picks), {"via": "codex"})
        for source in ("inputs", "vars"):
            self.assertEqual(declared(picks, {source: {"seat": "openai"}}), {"via": "openai"})
        self.workflow = self.workflow.replace(b", default: codex", b"")
        with self.assertRaisesRegex(adapter.FixtureError, "nothing picks the route"):
            declared(picks)
        second = b"    agent:\n      access: { via: openai }\n      prompt: x\n  other:\n    agent:\n"
        both = {"tasks": {"summarize": {"status": "success"}, "other": {"status": "success"}}}
        with self.assertRaisesRegex(adapter.FixtureError, "a receipt asserts one selection"):
            declared(second, **both)
        self.assertEqual(declared(second, tasks={"other": {"status": "success"}})["via"], "codex")
        for body in (b"    infer:\n", b"    infer:\n      access: { protocol: acp }\n"):
            with self.assertRaises(adapter.Unsupported):
                declared(body)
        self.assertEqual(declared(b"    infer:\n      access: { via: openai, protocol: api }\n"),
                         {"via": "openai", "protocol": "api"})

    def test_unstageable_premises_are_unsupported(self):
        infer = self.workflow.replace(b"    agent:", b"    infer:")
        self.assertEqual(self.classify(workflow=infer), ("UNSUPPORTED", adapter.ATTESTATION_GAP))
        cases = {
            "an env overlay": dict(self.base, env={"OPENAI_API_KEY": "x"}),
            "an unbound agent route": {"access_routes": {"lighthouse": {"cli": {"available": True}}}},
            "an unbound api route": {"access_routes": {"codex": {"api": {"configured": True}}}},
            "an unadvertised default": self.acp(default_model=OLD),
            "injected attestations": dict(self.base, harness_attestations={"codex": None}),
            "profiles on a route that binds none": self.acp(profiles={"brief": {}}),
        }
        agy = {"available": True, "config": "options", "models": {PRO: {"effort": ["high"]}},
               "profiles": {"brief": {}}}
        cases.update({
            "a session that reports its profile": {"access_routes": {"antigravity": {
                "acp": dict(agy, profile_report="applied")}}},
            "a tier offer on a route that binds no tier": {"access_routes": {"antigravity": {
                "acp": dict(agy, models={PRO: {"effort": [], "service_tier": ["fast"]}})}}},
            "a tier offer inside a profile on that route": {"access_routes": {"antigravity": {
                "acp": dict(agy, profiles={"brief": {"models": {
                    PRO: {"effort": [], "service_tier": ["fast"]}}}})}}},
            "an unadvertised profile default": {"access_routes": {"antigravity": {
                "acp": dict(agy, profiles={"brief": {"default_model": "gemini/gemini-3-flash"}})}}},
        })
        for label, run in cases.items():
            with self.subTest(case=label):
                self.assertEqual(self.classify(run=run)[0], "UNSUPPORTED")


class StageCase(unittest.TestCase):
    """The stage alone, driven directly: what it builds, and what its peers log."""

    def stage(self, routes, launch=None):
        access = adapter.Contract(routes, launch, dict(ZERO), None, (), {}, b"nika: x\n")
        stage = adapter.Stage(access)
        stage.__enter__()
        self.addCleanup(stage.__exit__, None, None, None)
        return stage

    def acp_world(self, **change):
        acp = {"available": True, "config": "options",
               "models": {OLD: {"effort": ["low", "medium", "xhigh"]}, MODEL: {"effort": ["low", "high"]}}}
        acp.update(change)
        return {"codex": {"acp": acp}}


class StageLaws(StageCase):
    def test_the_environment_is_explicit_and_holds_only_fake_keys(self):
        stage = self.stage({"codex": {"acp": {"available": True, "config": "options",
                                              "models": {MODEL: {"effort": []}}}},
                            "openai": {"api": {"configured": True}}})
        env = stage.env
        self.assertEqual(sorted(env), ["HOME", "NIKA_KEYCHAIN", "NIKA_OPENAI_BASE_URL",
                                       "OPENAI_API_KEY", "PATH", "TERM", "TMPDIR"])
        self.assertEqual(env["OPENAI_API_KEY"], adapter.FAKE_KEY)
        self.assertTrue(env["NIKA_OPENAI_BASE_URL"].startswith("http://127.0.0.1:"))
        for key in ("HOME", "TMPDIR"):
            self.assertTrue(env[key].startswith(str(stage.root)), key)
        self.assertEqual(env["PATH"].split(":"), [str(stage.dirs["bin"]), *adapter.SYSTEM_PATH])
        self.assertEqual(sorted(os.listdir(stage.dirs["bin"])), ["codex", "codex-acp"])
        self.assertEqual((stage.dirs["project"] / "input.nika").read_bytes(), b"nika: x\n")

    def test_absence_is_staged_as_absence(self):
        stage = self.stage({"codex": {"acp": {"available": False}, "cli": {"available": True}},
                            "openai": {"api": {"configured": False}}})
        self.assertEqual(os.listdir(stage.dirs["bin"]), ["codex"])
        self.assertNotIn("OPENAI_API_KEY", stage.env)
        self.assertIn("NIKA_OPENAI_BASE_URL", stage.env)
        empty = self.stage({"codex": {}})
        self.assertEqual(os.listdir(empty.dirs["bin"]), [])

    def test_the_agent_peer_is_staged_with_its_route_binding(self):
        # The binding table's own facts reach the peer; a fixture never names them.
        stage = self.stage(self.acp_world())
        config = json.loads((stage.dirs["config"] / "acp-codex-acp.json").read_text())
        self.assertEqual(config["effort_option"], "reasoning_effort")
        self.assertEqual(config["tier_option"], {"id": "fast-mode", "category": "model_config",
                                                  "values": {"standard": "off", "fast": "on"}})
        tier = adapter.AGENT_ROUTES["codex"].tier_option
        self.assertEqual([tier.word(native) for native in ("on", "off", "priority", "fast")],
                         ["fast", "standard", None, None])
        # Antigravity: one binary for both programs, its effort option, a launch option for
        # a named profile, no tier option, counted turns, and a sign-in kept as a file.
        agy = self.stage({"antigravity": {"acp": {"available": True, "config": "options",
                                                  "models": {PRO: {"effort": ["high"]}}}}})
        self.assertEqual(os.listdir(agy.dirs["bin"]), ["agy"])
        config = json.loads((agy.dirs["config"] / "dispatch-agy.json").read_text())
        self.assertEqual((config["acp_args"], config["cli"]["version_line"]), (["acp"], "1.5.23"))
        self.assertEqual({key: config["acp"][key] for key in
                          ("effort_option", "tier_option", "profile_option", "usage")},
                         {"effort_option": "thought_level", "tier_option": None,
                          "profile_option": "--agent", "usage": True})
        self.assertEqual(config["acp"]["identity"]["name"], "Antigravity ACP Server")
        self.assertTrue((agy.dirs["home"] / adapter.AGENT_ROUTES["antigravity"].auth_file).is_file())
        for route in adapter.API_ROUTES.values():
            self.assertEqual([route.wire_tier(word) for word in adapter.TIER_WORDS], [None, None])

    def test_a_host_registry_binary_on_the_system_path_refuses_the_stage(self):
        with tempfile.TemporaryDirectory() as system:
            pathlib.Path(system, "codex").write_text("")
            original = adapter.SYSTEM_PATH
            adapter.SYSTEM_PATH = (system,)
            try:
                with self.assertRaises(adapter.StageError):
                    with adapter.Stage(adapter.Contract({}, None, dict(ZERO), None, (), {}, b"")):
                        pass
            finally:
                adapter.SYSTEM_PATH = original

    def test_the_stage_removes_itself(self):
        stage = adapter.Stage(adapter.Contract({}, None, dict(ZERO), None, (), {}, b""))
        with stage:
            root = stage.root
            self.assertTrue(root.exists())
        self.assertFalse(root.exists())


class PeerLaws(StageCase):
    """The scripted ACP agent, spoken to over its pipes like any client would."""

    def start(self, stage, name="codex-acp", *args):
        proc = subprocess.Popen([str(stage.dirs["bin"] / name), *args], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=stage.env)
        self.addCleanup(lambda: (proc.kill(), proc.wait(), proc.stdout.close(), proc.stderr.close(),
                                 proc.stdin.close() if not proc.stdin.closed else None))
        return proc

    def call(self, proc, method, params, request_id=1):
        line = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        proc.stdin.write((json.dumps(line) + "\n").encode())
        proc.stdin.flush()
        return json.loads(proc.stdout.readline())

    def open_session(self, proc):
        identity = self.call(proc, "initialize", {"protocolVersion": 1})["result"]
        answer = self.call(proc, "session/new", {"cwd": "/", "mcpServers": []}, 2)["result"]
        return identity, answer

    @staticmethod
    def current(options):
        return {option["category"]: option["currentValue"] for option in options}

    def test_identity_options_and_efforts_after_the_model_selection(self):
        stage = self.stage(self.acp_world(default_model=OLD))
        proc = self.start(stage)
        identity, answer = self.open_session(proc)
        self.assertEqual(identity["agentInfo"]["name"], "codex-acp")
        self.assertEqual(self.current(answer["configOptions"]), {"model": OLD, "thought_level": "low"})
        sid = answer["sessionId"]
        rejected = self.call(proc, "session/set_config_option",
                             {"sessionId": sid, "configId": "reasoning_effort", "value": "high"}, 3)
        self.assertEqual(rejected["error"]["code"], -32602)
        applied = self.call(proc, "session/set_config_option",
                            {"sessionId": sid, "configId": "model", "value": MODEL}, 4)["result"]
        efforts = [o for o in applied["configOptions"] if o["category"] == "thought_level"][0]
        self.assertEqual([v["value"] for v in efforts["options"]], ["low", "high"])
        self.call(proc, "session/set_config_option",
                  {"sessionId": sid, "configId": "reasoning_effort", "value": "high"}, 5)
        self.call(proc, "session/prompt", {"sessionId": sid, "prompt": []}, 6)
        proc.stdin.close()
        proc.wait(timeout=10)
        observation = stage.observe()
        self.assertEqual(observation.first_prompt()["applied"], {"model": MODEL, "effort": "high"})
        outcomes = [s["outcome"] for s in observation.acp[0]["selections"]]
        self.assertEqual(outcomes, ["rejected", "applied", "applied"])

    def test_a_model_change_drops_an_effort_it_does_not_offer(self):
        stage = self.stage(self.acp_world(default_model=OLD))
        proc = self.start(stage)
        sid = self.open_session(proc)[1]["sessionId"]
        self.call(proc, "session/set_config_option",
                  {"sessionId": sid, "configId": "reasoning_effort", "value": "xhigh"}, 3)
        answer = self.call(proc, "session/set_config_option",
                           {"sessionId": sid, "configId": "model", "value": MODEL}, 4)["result"]
        self.assertEqual(self.current(answer["configOptions"]), {"model": MODEL, "thought_level": "low"})
        self.call(proc, "session/prompt", {"sessionId": sid, "prompt": []}, 5)
        proc.stdin.close()
        proc.wait(timeout=10)
        self.assertEqual(stage.observe().first_prompt()["applied"], {"model": MODEL})

    def test_an_unconfirmed_read_back_returns_the_configuration_unchanged(self):
        stage = self.stage(self.acp_world(readback="unconfirmed"))
        proc = self.start(stage)
        before = self.open_session(proc)[1]
        sid = before["sessionId"]
        answer = self.call(proc, "session/set_config_option",
                           {"sessionId": sid, "configId": "model", "value": MODEL}, 3)["result"]
        self.assertEqual(answer["configOptions"], before["configOptions"])
        proc.stdin.close()
        proc.wait(timeout=10)
        self.assertEqual(stage.observe().acp[0]["selections"][0]["outcome"], "ignored")

    def test_a_legacy_session_only_acknowledges(self):
        stage = self.stage(self.acp_world(config="legacy", models={MODEL: {"effort": []}}))
        proc = self.start(stage)
        answer = self.open_session(proc)[1]
        self.assertNotIn("configOptions", answer)
        self.assertEqual(answer["models"]["availableModels"], [{"modelId": MODEL, "name": MODEL}])
        sid = answer["sessionId"]
        refused = self.call(proc, "session/set_config_option",
                            {"sessionId": sid, "configId": "model", "value": MODEL}, 3)
        self.assertEqual(refused["error"]["code"], -32601)
        self.assertEqual(self.call(proc, "session/set_model", {"sessionId": sid, "modelId": MODEL}, 4),
                         {"jsonrpc": "2.0", "id": 4, "result": {}})

    def test_a_dying_session_records_its_prompt_then_ends(self):
        stage = self.stage(self.acp_world(prompt="session_dies"))
        proc = self.start(stage)
        sid = self.open_session(proc)[1]["sessionId"]
        proc.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 9, "method": "session/prompt",
                                      "params": {"sessionId": sid, "prompt": []}}) + "\n").encode())
        proc.stdin.flush()
        self.assertEqual(proc.stdout.readline(), b"")
        self.assertEqual(proc.wait(timeout=10), 70)
        observation = stage.observe()
        self.assertEqual(observation.counts()["acp_prompts"], 1)
        self.assertEqual(observation.acp[0]["exit"], "session_dies")

    def test_malformed_input_and_unknown_methods_are_answered_not_obeyed(self):
        stage = self.stage(self.acp_world())
        proc = self.start(stage)
        proc.stdin.write(b"{not json\n")
        proc.stdin.flush()
        self.assertEqual(json.loads(proc.stdout.readline())["error"]["code"], -32700)
        self.assertEqual(self.call(proc, "session/load", {}, 2)["error"]["code"], -32601)
        self.assertEqual(self.call(proc, "session/prompt", {"sessionId": "none"}, 3)["error"]["code"],
                         -32602)
        proc.stdin.close()
        proc.wait(timeout=10)
        self.assertEqual(stage.observe().counts()["acp_prompts"], 1)

    def answer(self, proc, method, params):
        """One request and ITS answer: a prompt's update notification is read past."""
        self.requests = getattr(self, "requests", 100) + 1
        line = {"jsonrpc": "2.0", "id": self.requests, "method": method, "params": params}
        proc.stdin.write((json.dumps(line) + "\n").encode())
        proc.stdin.flush()
        while True:
            message = json.loads(proc.stdout.readline())
            if message.get("id") == self.requests:
                return message

    def choose(self, proc, sid, option, value):
        return self.answer(proc, "session/set_config_option",
                           {"sessionId": sid, "configId": option, "value": value})

    def held(self, stage, proc):
        """What each prompt record says a client selection had applied, in order."""
        proc.stdin.close()
        proc.wait(timeout=10)
        return [prompt["applied"] for prompt in stage.observe().prompts]

    def test_the_tier_option_exists_only_for_a_model_that_offers_one(self):
        stage = self.stage(self.acp_world(default_model=OLD, models={
            OLD: {"effort": ["low", "high"]},
            MODEL: {"effort": ["low", "high"], "service_tier": ["standard", "fast"]}}))
        proc = self.start(stage)
        answer = self.open_session(proc)[1]
        sid = answer["sessionId"]
        self.assertEqual(self.current(answer["configOptions"]), {"model": OLD, "thought_level": "low"})
        self.assertEqual(self.choose(proc, sid, "fast-mode", "on")["error"]["code"], -32602)
        options = self.choose(proc, sid, "model", MODEL)["result"]["configOptions"]
        self.assertEqual(options[-1], {
            "id": "fast-mode", "name": "fast-mode", "category": "model_config", "type": "select",
            "currentValue": "off",
            "options": [{"value": "off", "name": "off"}, {"value": "on", "name": "on"}]})
        # The option is a select over the route's own two values: a language word,
        # another route's word and a native boolean are all refused, and change nothing.
        for value in ("fast", "priority", True):
            self.assertEqual(self.choose(proc, sid, "fast-mode", value)["error"]["code"], -32602)
        self.answer(proc, "session/prompt", {"sessionId": sid, "prompt": []})
        options = self.choose(proc, sid, "fast-mode", "on")["result"]["configOptions"]
        self.assertEqual(self.current(options),
                         {"model": MODEL, "thought_level": "low", "model_config": "on"})
        self.answer(proc, "session/prompt", {"sessionId": sid, "prompt": []})
        self.assertEqual(self.held(stage, proc), [{"model": MODEL},
                                                  {"model": MODEL, "service_tier": "on"}])
        outcomes = [(s["config_id"], s["value"], s["outcome"])
                    for s in stage.observe().acp[0]["selections"]]
        self.assertEqual(outcomes, [
            ("fast-mode", "on", "rejected"), ("model", MODEL, "applied"),
            ("fast-mode", "fast", "rejected"), ("fast-mode", "priority", "rejected"),
            ("fast-mode", True, "rejected"), ("fast-mode", "on", "applied")])

    def test_the_tier_starts_at_the_first_listed_word(self):
        stage = self.stage(self.acp_world(models={MODEL: {"effort": [],
                                                          "service_tier": ["fast", "standard"]}}))
        proc = self.start(stage)
        [model, tier] = self.open_session(proc)[1]["configOptions"]
        self.assertEqual((tier["currentValue"], [value["value"] for value in tier["options"]]),
                         ("on", ["on", "off"]))
        only = self.stage(self.acp_world(models={MODEL: {"effort": [], "service_tier": ["fast"]}}))
        [model, tier] = self.open_session(self.start(only))[1]["configOptions"]
        self.assertEqual((tier["currentValue"], [value["value"] for value in tier["options"]]),
                         ("on", ["on"]))

    def test_a_model_change_keeps_a_tier_only_where_it_is_offered(self):
        only_fast = "openai/gpt-5.5-mini"
        stage = self.stage(self.acp_world(default_model=MODEL, models={
            MODEL: {"effort": [], "service_tier": ["standard", "fast"]},
            only_fast: {"effort": [], "service_tier": ["fast"]},
            OLD: {"effort": []}}))
        proc = self.start(stage)
        sid = self.open_session(proc)[1]["sessionId"]
        prompt = lambda: self.answer(proc, "session/prompt", {"sessionId": sid, "prompt": []})
        current = lambda option, value: self.current(
            self.choose(proc, sid, option, value)["result"]["configOptions"])
        self.assertEqual(current("fast-mode", "on"), {"model": MODEL, "model_config": "on"})
        # The next model offers `on`: the tier is kept, and a selection still holds it.
        self.assertEqual(current("model", only_fast), {"model": only_fast, "model_config": "on"})
        prompt()
        # This one offers no speed control: the option is gone and nothing holds a tier.
        self.assertEqual(current("model", OLD), {"model": OLD})
        prompt()
        # Back on a model that offers it, the option reads its first value, unapplied.
        self.assertEqual(current("model", MODEL), {"model": MODEL, "model_config": "off"})
        prompt()
        # An applied `off` is not offered by the next model: reset to its `on`, unapplied.
        self.assertEqual(current("fast-mode", "off"), {"model": MODEL, "model_config": "off"})
        self.assertEqual(current("model", only_fast), {"model": only_fast, "model_config": "on"})
        prompt()
        self.assertEqual(self.held(stage, proc), [
            {"model": only_fast, "service_tier": "on"}, {"model": OLD}, {"model": MODEL},
            {"model": only_fast}])

    def test_an_unconfirmed_read_back_leaves_the_tier_as_it_was(self):
        stage = self.stage(self.acp_world(readback="unconfirmed", models={
            MODEL: {"effort": ["high"], "service_tier": ["standard", "fast"]}}))
        proc = self.start(stage)
        before = self.open_session(proc)[1]
        sid = before["sessionId"]
        answer = self.choose(proc, sid, "fast-mode", "on")["result"]
        self.assertEqual(answer["configOptions"], before["configOptions"])
        self.assertEqual(self.current(answer["configOptions"]),
                         {"model": MODEL, "thought_level": "high", "model_config": "off"})
        self.answer(proc, "session/prompt", {"sessionId": sid, "prompt": []})
        self.assertEqual(self.held(stage, proc), [{}])
        self.assertEqual(stage.observe().acp[0]["selections"][0]["outcome"], "ignored")

    def test_a_legacy_session_exposes_no_tier_option(self):
        stage = self.stage(self.acp_world(config="legacy", models={MODEL: {"effort": []}}))
        proc = self.start(stage)
        answer = self.open_session(proc)[1]
        self.assertNotIn("configOptions", answer)
        refused = self.choose(proc, answer["sessionId"], "fast-mode", "on")
        self.assertEqual(refused["error"]["code"], -32601)

    def agy_world(self, **change):
        acp = {"available": True, "config": "options", "default_model": "gemini/gemini-3-flash",
               "models": {"gemini/gemini-3-flash": {"effort": ["low"]}},
               "profiles": {"brief": {"models": {PRO: {"effort": ["low", "high"]}}}}}
        acp.update(change)
        return {"antigravity": {"acp": acp}}

    def run_agy(self, stage, *argv):
        return subprocess.run([str(stage.dirs["bin"] / "agy"), *argv], capture_output=True,
                              env=stage.env, stdin=subprocess.DEVNULL, timeout=30)

    def test_one_binary_answers_its_probes_and_counts_anything_else(self):
        stage = self.stage(self.agy_world())
        self.assertEqual(self.run_agy(stage, "--version").stdout, b"1.5.23\n")
        shape = self.run_agy(stage, "acp", "--help")
        self.assertEqual(shape.returncode, 0)
        self.assertIn(b"Agent Client Protocol", shape.stderr)
        self.assertEqual(self.run_agy(stage, "acp", "--login").returncode, 1)
        kinds = [(record["argv"], record["kind"]) for record in stage.observe().cli]
        self.assertEqual(kinds, [(["--version"], "discovery:version"),
                                 (["acp", "--help"], "discovery:shape"),
                                 (["acp", "--login"], "direct")])
        self.assertEqual(stage.observe().counts()["cli_invocations"], 1)
        self.assertEqual(stage.observe().acp, [])

    def test_a_launched_profile_replaces_the_default_offer_and_holds(self):
        stage = self.stage(self.agy_world())
        proc = self.start(stage, "agy", "acp", "--agent", "brief")
        identity, answer = self.open_session(proc)
        self.assertEqual(identity["agentInfo"]["name"], "Antigravity ACP Server")
        self.assertEqual(self.current(answer["configOptions"]), {"model": PRO, "thought_level": "low"})
        sid = answer["sessionId"]
        self.choose(proc, sid, "thought_level", "high")
        reply = self.answer(proc, "session/prompt", {"sessionId": sid, "prompt": []})["result"]
        # A turn this route ran carries its counts.
        self.assertEqual(reply["stopReason"], "end_turn")
        self.assertIsNotNone(reply.get("usage"))
        self.assertEqual(self.held(stage, proc), [{"profile": "brief", "effort": "high"}])
        self.assertEqual(stage.observe().acp[0]["launched_profile"], "brief")
        # Without the launch option the application's default answers, and nothing holds a profile.
        default = self.stage(self.agy_world())
        proc = self.start(default, "agy", "acp")
        answer = self.open_session(proc)[1]
        self.assertEqual(self.current(answer["configOptions"]),
                         {"model": "gemini/gemini-3-flash", "thought_level": "low"})
        self.assertEqual(self.choose(proc, answer["sessionId"], "model", PRO)["error"]["code"], -32602)
        self.answer(proc, "session/prompt", {"sessionId": answer["sessionId"], "prompt": []})
        self.assertEqual(self.held(default, proc), [{}])

    def test_a_profile_the_application_does_not_define_opens_no_session(self):
        for label, world, reason in [
            ("none defined", self.agy_world(profiles=None), peers.NO_PROFILES),
            ("another defined", self.agy_world(profiles={"review": {}}), peers.UNKNOWN_PROFILE),
        ]:
            with self.subTest(case=label):
                if world["antigravity"]["acp"]["profiles"] is None:
                    del world["antigravity"]["acp"]["profiles"]
                stage = self.stage(world)
                proc = self.start(stage, "agy", "acp", "--agent", "brief")
                self.call(proc, "initialize", {"protocolVersion": 1})
                refused = self.call(proc, "session/new", {"cwd": "/", "mcpServers": []}, 2)
                self.assertEqual(refused["error"], {"code": -32603, "message": reason})
                proc.stdin.close()
                proc.wait(timeout=10)
                [process] = stage.observe().acp
                self.assertEqual((process["launched_profile"], process["refusals"]),
                                 ("brief", [reason]))
                self.assertEqual(stage.observe().sessions, [])

    def test_a_route_without_an_adapter_runs_its_acp_command_as_the_cli(self):
        stage = self.stage({"antigravity": {"acp": {"available": False}, "cli": {"available": True}}})
        self.assertEqual(self.run_agy(stage, "acp", "--agent", "brief").returncode, 0)
        self.assertEqual(stage.observe().acp, [])
        self.assertEqual(stage.observe().counts()["cli_invocations"], 1)


class CliLaws(StageCase):
    def test_discovery_is_an_exact_argv(self):
        discovery = [{"argv": list(argv), "kind": kind}
                     for argv, kind in adapter.AGENT_ROUTES["codex"].discovery]
        agy = [{"argv": list(argv), "kind": kind}
               for argv, kind in adapter.AGENT_ROUTES["antigravity"].discovery]
        for argv, kind in [(["acp", "--help"], "discovery:shape"), (["--version"], "discovery:version"),
                           (["acp"], "direct"), (["--help"], "direct"), (["acp", "--login"], "direct"),
                           (["acp", "--help", "x"], "direct")]:
            with self.subTest(route="antigravity", argv=argv):
                self.assertEqual(peers.classify(argv, agy), kind)
        for argv, kind in [(["login", "status"], "discovery:auth"), (["--version"], "discovery:version"),
                           (["-c", "a=b", "--config", "c=d", "features", "list"], "discovery:capability"),
                           (["login", "status", "--json"], "direct"), (["login status"], "direct"),
                           (["exec", "--json"], "direct"), (["-c"], "direct"), ([], "direct"),
                           (["features", "list", "-c", "x"], "direct")]:
            with self.subTest(argv=argv):
                self.assertEqual(peers.classify(argv, discovery), kind)

    def run_cli(self, stage, *argv):
        return subprocess.run([str(stage.dirs["bin"] / "codex"), *argv], input=b"Summarize.\n",
                              capture_output=True, env=stage.env, timeout=30)

    def test_the_direct_path_follows_the_premise_and_is_always_recorded(self):
        signed = self.stage({"codex": {"acp": {"available": True, "config": "options",
                                               "models": {MODEL: {"effort": []}}}}})
        self.assertEqual(self.run_cli(signed, "login", "status").returncode, 0)
        refused = self.run_cli(signed, "exec", "--json")
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(signed.observe().counts()["cli_invocations"], 1)
        direct = self.stage({"codex": {"cli": {"available": True}}})
        answered = self.run_cli(direct, "exec", "--json")
        self.assertEqual(answered.returncode, 0)
        self.assertIn(b"agent_message", answered.stdout)
        kinds = sorted(record["kind"] for record in direct.observe().cli)
        self.assertEqual(kinds, ["direct"])


class EndpointLaws(StageCase):
    def post(self, stage, body, method="POST", key=True, path=None):
        url = stage.env["NIKA_OPENAI_BASE_URL"]
        if path is not None:
            url = url.split("/v1/")[0] + path
        request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                         method=method, headers={"Content-Type": "application/json"})
        if key:
            request.add_header("Authorization", f"Bearer {stage.env['OPENAI_API_KEY']}")
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_inference_is_counted_and_the_responder_is_verbatim_or_absent(self):
        named = self.stage({"openai": {"api": {"configured": True, "responder": "gpt-5.5-2026-09-30"}}})
        status, body = self.post(named, {"model": "gpt-5.5", "messages": [], "stream": False})
        self.assertEqual((status, json.loads(body)["model"]), (200, "gpt-5.5-2026-09-30"))
        status, body = self.post(named, {"model": "gpt-5.5", "messages": [], "stream": True})
        self.assertIn(b"gpt-5.5-2026-09-30", body)
        self.assertTrue(body.endswith(b"data: [DONE]\n\n"))
        status, _ = self.post(named, None, method="GET", path="/v1/models")
        self.assertEqual(status, 404)
        records = named.observe().api
        self.assertEqual([r["class"] for r in records], ["inference", "inference", "discovery"])
        self.assertEqual({r["authorization"] for r in records}, {"staged"})
        self.assertEqual(named.observe().counts()["api_inference_requests"], 2)
        anonymous = self.stage({"openai": {"api": {"configured": True}}})
        self.assertNotIn("model", json.loads(self.post(anonymous, {"messages": []})[1]))

    def test_an_unconfigured_route_answers_nothing_but_counts_the_attempt(self):
        stage = self.stage({"openai": {"api": {"configured": False}}})
        status, _ = self.post(stage, {"model": "gpt-5.5"}, key=False)
        self.assertEqual(status, 401)
        self.assertEqual(stage.observe().api[0]["authorization"], "absent")
        self.assertEqual(stage.observe().counts()["api_inference_requests"], 1)


class ReceiptDecoderLaws(unittest.TestCase):
    """The engine-shaped receipt reads exactly; everything else is named."""

    def test_the_engine_shapes_decode_and_project(self):
        acp = configured()
        got = adapter.project_receipt("codex", adapter.decode_selection(json.dumps(acp), runner.strict_json))
        self.assertEqual(got, {"access_via": "codex", "protocol": "acp", "requested_model": MODEL,
                               "requested_effort": "high", "transmitted_model": MODEL,
                               "transmitted_effort": "high", "configured_model": MODEL,
                               "configured_effort": "high", "model_evidence": "configured",
                               "responding_model": None,
                               # A selection that declares no tier records none: all unknown.
                               "requested_service_tier": None, "offered_service_tier": None,
                               "transmitted_service_tier": None, "configured_service_tier": None,
                               "turn_service_tier": None, "effective_service_tier": None,
                               # Nor does one that names no profile.
                               "requested_profile": None, "transmitted_profile": None,
                               "configured_profile": None, "profile_evidence": None})
        session_config = selection(model={"requested": None, "configured": "m",
                                          "configured_source": "session_config"})
        projected = adapter.project_receipt("codex", adapter.decode_selection(
            json.dumps(session_config), runner.strict_json))
        self.assertEqual(projected["model_evidence"], "session_config")
        moved = dict(acp, changed_mid_turn=["model=other"])
        adapter.decode_selection(json.dumps(moved), runner.strict_json)

    def tier_facts(self, record) -> dict:
        got = adapter.project_receipt("codex", adapter.decode_selection(
            json.dumps(configured(tier=record)), runner.strict_json))
        return {key[:-len("_service_tier")]: value for key, value in got.items()
                if key.endswith("_service_tier")}

    def test_a_declared_tier_decodes_and_projects_its_six_facts(self):
        self.assertEqual(self.tier_facts(tier_record()), {
            "requested": "fast", "offered": ["off", "on"], "transmitted": "on", "configured": "on",
            "turn": None, "effective": None})
        # A witness may attest the turn and the provider; the reading keeps them apart.
        attested = tier_record(turn={"value": "on", "evidence": "witnessed"},
                               effective={"value": "priority", "evidence": "witnessed"})
        self.assertEqual(self.tier_facts(attested), {
            "requested": "fast", "offered": ["off", "on"], "transmitted": "on", "configured": "on",
            "turn": "on", "effective": "priority"})
        # A tier that was requested and never reached a session records only the request.
        unreached = tier_record(option=None, offered=None, transmitted=None, configured=None,
                                configured_source=None)
        self.assertEqual(self.tier_facts(unreached), {
            "requested": "fast", "offered": None, "transmitted": None, "configured": None,
            "turn": None, "effective": None})
        # A session default read without a selection, and one that listed an option with no value.
        self.tier_facts(tier_record(transmitted=None, configured_source="session_config"))
        self.assertEqual(self.tier_facts(tier_record(offered=()))["offered"], [])
        moved = dict(configured(tier=tier_record()), changed_mid_turn=["service_tier=off"])
        adapter.decode_selection(json.dumps(moved), runner.strict_json)

    def test_a_malformed_tier_record_never_reads(self):
        whole = tier_record()
        lies = {
            "a bare word": "fast",
            "a list": ["fast"],
            "no record at all": None,
            "a missing fact": {key: value for key, value in whole.items() if key != "turn"},
            "an unknown fact": {**whole, "priority": True},
            "no requested word": tier_record(word=None),
            "the route's word as the request": tier_record(word="off"),
            "an offer that is one string": {**whole, "offered": "on"},
            "an offer holding an empty value": {**whole, "offered": ["on", ""]},
            "an offer holding a boolean": {**whole, "offered": [True, False]},
            "an empty option id": tier_record(option=""),
            "a numeric transmitted value": tier_record(transmitted=1),
            "a boolean configured value": tier_record(configured=True),
            "an acknowledgement recorded as configured": tier_record(configured_source="accepted_request"),
            "a configured value without its source": tier_record(configured_source=None),
            "a source without a configured value": tier_record(configured=None),
            "a source outside the schema": tier_record(configured_source="served"),
            "a turn that is a bare value": tier_record(turn="on"),
            "a turn with an unknown key": tier_record(turn={"value": None, "evidence": "unknown",
                                                           "model": "x"}),
            "a turn value with unknown evidence": tier_record(turn={"value": "on",
                                                                   "evidence": "unknown"}),
            "evidence for an unknown provider tier": tier_record(effective={"value": None,
                                                                           "evidence": "witnessed"}),
            "an empty provider tier": tier_record(effective={"value": "", "evidence": "witnessed"}),
            "a provider tier with no evidence word": tier_record(effective={"value": "on",
                                                                           "evidence": None}),
        }
        for label, lie in lies.items():
            with self.subTest(lie=label):
                raw = dict(configured(), service_tier=lie)
                with self.assertRaises(adapter.InvalidEvidence):
                    adapter.decode_selection(json.dumps(raw), runner.strict_json)

    def profile_facts(self, record) -> dict:
        got = adapter.project_receipt("antigravity", adapter.decode_selection(
            json.dumps(agy_configured(record)), runner.strict_json))
        return {key: value for key, value in got.items() if key.endswith("profile")
                or key == "profile_evidence"}

    def test_a_named_profile_decodes_and_projects_its_facts(self):
        self.assertEqual(self.profile_facts(profile_record()), {
            "requested_profile": "brief", "transmitted_profile": "brief",
            "configured_profile": None, "profile_evidence": "requested"})
        # Only a session's own report confirms a profile, whatever its source word.
        for source in ("session_config", "confirmed_selection"):
            with self.subTest(source=source):
                reported = profile_record(configured="brief", configured_source=source)
                self.assertEqual(self.profile_facts(reported)["profile_evidence"], "confirmed")
        # A profile that never reached a session records only the request.
        unreached = profile_record(option=None, transmitted=None)
        self.assertEqual(self.profile_facts(unreached), {
            "requested_profile": "brief", "transmitted_profile": None,
            "configured_profile": None, "profile_evidence": "requested"})

    def test_a_malformed_profile_record_never_reads(self):
        whole = profile_record()
        lies = {
            "a bare name": "brief",
            "a list": ["brief"],
            "no record at all": None,
            "a missing fact": {key: value for key, value in whole.items() if key != "option"},
            "an unknown fact": {**whole, "reported": None},
            "no requested name": profile_record(name=None),
            "a name with a capital": profile_record(name="Brief"),
            "a name with a trailing newline": profile_record(name="brief\n"),
            "an empty option": profile_record(option=""),
            "a numeric transmitted name": profile_record(transmitted=1),
            "an acknowledgement recorded as configured": profile_record(
                configured="brief", configured_source="accepted_request"),
            "a configured name without its source": profile_record(configured="brief"),
            "a source without a configured name": profile_record(configured_source="session_config"),
            "a source outside the schema": profile_record(configured="brief", configured_source="served"),
        }
        for label, lie in lies.items():
            with self.subTest(lie=label):
                raw = dict(agy_configured(), profile=lie)
                with self.assertRaises(adapter.InvalidEvidence):
                    adapter.decode_selection(json.dumps(raw), runner.strict_json)

    def test_the_requirement_admits_a_kebab_profile_only(self):
        self.assertEqual(adapter.decode_requirement('{"via":"antigravity","profile":"draw-fast"}',
                                                    runner.strict_json),
                         {"via": "antigravity", "profile": "draw-fast"})
        for raw in ['{"profile":"Draw"}', '{"profile":"draw fast"}', '{"profile":"draw\\n"}',
                    '{"profile":""}', '{"profile":true}', '{"profile":["draw"]}',
                    '{"profile":"draw","profile":"edit"}']:
            with self.subTest(requirement=raw):
                with self.assertRaises(adapter.InvalidEvidence):
                    adapter.decode_requirement(raw, runner.strict_json)

    def test_the_requirement_admits_the_two_tier_words_only(self):
        self.assertEqual(adapter.decode_requirement('{"service_tier":"fast"}', runner.strict_json),
                         {"service_tier": "fast"})
        self.assertEqual(adapter.decode_requirement(
            '{"via":"codex","service_tier":"standard"}', runner.strict_json),
            {"via": "codex", "service_tier": "standard"})
        for raw in ['{"service_tier":"on"}', '{"service_tier":"priority"}', '{"service_tier":""}',
                    '{"service_tier":true}', '{"service_tier":null}', '{"service_tier":["fast"]}',
                    '{"service_tier":"fast","service_tier":"standard"}']:
            with self.subTest(requirement=raw):
                with self.assertRaises(adapter.InvalidEvidence):
                    adapter.decode_requirement(raw, runner.strict_json)

    def test_ambiguous_or_foreign_receipts_never_read(self):
        text = json.dumps(configured())
        for raw in [text.replace('"schema"', '"schema": "x", "schema"'), "[]", "null", "{",
                    text.replace('"acp"', "NaN", 1), 5]:
            with self.subTest(raw=str(raw)[:40]):
                with self.assertRaises(adapter.InvalidEvidence):
                    adapter.decode_selection(raw, runner.strict_json)
        with self.assertRaises(adapter.Unsupported):
            adapter.decode_selection(json.dumps(dict(configured(), schema="nika/access-selection@9")),
                                     runner.strict_json)
        for raw in ['{"via":"codex","via":"x"}', '{}', '{"via":""}', '{"protocol":"cli"}',
                    '{"fallback":"api"}', '{"via":"codex","extra":"x"}', '{"effort":5}']:
            with self.subTest(requirement=raw):
                with self.assertRaises(adapter.InvalidEvidence):
                    adapter.decode_requirement(raw, runner.strict_json)


class SweepLaws(unittest.TestCase):
    """The sweep prints the adapter's notes, keeps private evidence on request and
    names the binary it judged."""

    def test_the_evidence_directory_holds_the_stage_and_an_index(self):
        engines = tempfile.TemporaryDirectory(prefix="nika-access-sweep-")
        self.addCleanup(engines.cleanup)
        engine = write_engine(engines.name, {"steps": [SIGN_IN], "refuse": {"code": "NIKA-1803",
                                                                           "message": "codex"}})
        with tempfile.TemporaryDirectory(prefix="nika-access-evidence-") as evidence:
            env = {runner.access_adapter.ENV_FILE: evidence, "NIKA_BIN": engine}
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(runner, "ACCESS_EVIDENCE", None), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                code = runner.main(["runner", "runtime/access-harness/012-file-acp-unavailable-not-substituted"])
            self.assertEqual(code, 0, output.getvalue())
            self.assertIn("note · peers · cli discovery/sign-in probes: codex login status",
                          output.getvalue())
            self.assertIn("access adapter · engine", output.getvalue())
            [run] = os.listdir(evidence)
            root = pathlib.Path(evidence, run)
            index = json.loads((root / "index.json").read_text())
            self.assertEqual(index["fixtures"][0]["verdict"], "AGREE")
            self.assertEqual(len(index["engines"][0]["sha256"]), 64)
            kept = root / "runtime" / "access-harness" / "012-file-acp-unavailable-not-substituted"
            record = json.loads((kept / "record.json").read_text())
            self.assertEqual(record["observation"]["counts"], ZERO)
            self.assertTrue(any(kept.joinpath("stage", "logs").iterdir()))
            self.assertTrue((kept / "stage" / "peers.py").is_file())


if __name__ == "__main__":
    unittest.main()
