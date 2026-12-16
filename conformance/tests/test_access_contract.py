#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The access contract agrees with itself: schema, laws and fixtures.

spec/01-envelope.md §run (run.access · run.reasoning · a task's own route) ·
LAW-SURFACE-0503 · LAW-GRAMMAR-0502 · LAW-GRAMMAR-0503 · LAW-CONF-0501.

Offline and engine-free. This judges the CONTRACT's own consistency, never an
implementation: a runtime fixture that is consistent here stays UNSUPPORTED
until a qualified adapter executes it (runtime/access-harness/README.md).
The judge below derives each access-selection fixture's verdict from its own
premises, so a fixture can never claim an outcome its route world forbids.
"""
import copy
import json
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "conformance"))
import runner  # noqa: E402
from access_core import (MODEL_VERBS, alternatives, effective_access, effective_effort,  # noqa: E402
                         input_of)

SCHEMA = json.loads((ROOT / "schemas/workflow.schema.json").read_text(encoding="utf-8"))
ACCESS, REASONING, ALTERNATIVE = (SCHEMA["$defs"][name] for name in (
    "accessSelection", "reasoningSelection", "accessAlternative"))
ENVELOPE = ROOT / "conformance/tests/core/envelope"
HARNESS = ROOT / "conformance/tests/runtime/access-harness"
FIRST_ACCESS_FIXTURE = 33
# An access fixture is one whose document declares the `run:` block, an `access:` key, a
# `reasoning:` key, a `service_tier:` key or a `profile:` key wherever it was written (a
# misplaced one has no `run:` line): the envelope's later fixtures for other laws (the
# retired version tag, a withdrawn secret source) are not the access contract's to cite.
ACCESS_SUBJECT = re.compile(r"^\s*(run|access|reasoning|service_tier|profile):", re.M)
ENVELOPE_KEYS = {"nika", "model", "inputs", "const", "secrets", "permits", "run", "tasks", "outputs"}
ACCESS_LAWS = {"LAW-SURFACE-0503", "LAW-GRAMMAR-0502", "LAW-GRAMMAR-0503", "LAW-CONF-0501"}
# The reference engine's execution-access family (NIKA-1800..1849). An admission
# refusal records the code the engine emits; it never mints one here.
ACCESS_CODE = re.compile(r"^NIKA-18[0-4][0-9]$")
# A task's error is workflow-visible (05 §Taxonomy ownership): a task that fails on
# its declared route records the canonical code, never an internal number.
TASK_CODE = "NIKA-INFER-001"
KEBAB = re.compile(r"^[a-z][a-z0-9-]*$")
MODEL_ID = re.compile(r"^[a-z][a-z0-9-]*/\S+$")

ROUTE_KEYS = {"acp", "cli", "api"}
ACP_KEYS = {"available", "config", "readback", "default_model", "models", "prompt", "profiles",
            "profile_report"}
OFFER_KEYS = {"effort", "service_tier"}
# A named profile the application defines: what its session offers once applied.
PROFILE_KEYS = {"models", "default_model"}
APPLIED_KEYS = {"model", "effort", "service_tier", "profile"}
OBSERVED_KEYS = {"acp_config_before_first_prompt", "acp_prompts", "api_inference_requests",
                 "cli_invocations"}
# A declared service tier keeps six facts apart: the language word requested, the native values
# the session offered, the native value sent, the one read back, and the two facts only a
# witness states (the tier carried on the turn, the tier the provider reports).
TIER_FACTS = {"requested_service_tier", "offered_service_tier", "transmitted_service_tier",
              "configured_service_tier", "turn_service_tier", "effective_service_tier"}
# A named profile keeps four: the name requested, the name sent, the name the session
# reported, and whether that evidence confirms the profile or only requested it.
PROFILE_FACTS = {"requested_profile", "transmitted_profile", "configured_profile",
                 "profile_evidence"}
RECEIPT_KEYS = {"access_via", "protocol", "requested_model", "requested_effort",
                "transmitted_model", "transmitted_effort", "configured_model",
                "configured_effort", "model_evidence", "responding_model", "routes_tried"} \
    | TIER_FACTS | PROFILE_FACTS
# What a scripted session does with its first prompt: it answers, it dies (the outcome is
# unknown), it answers with the typed failure of a spent quota before any update or after one,
# or it never answers, so only the task's timeout: ends the wait. On a seat each failure comes
# once the prompt was sent, so none hands the task over (01 §run · Declared alternatives).
PROMPT_BEHAVIORS = {"completes", "session_dies", "quota_spent", "quota_after_update", "no_answer"}
# Each route a task tried (17 §Routes tried): the route as requested, and why and when it was
# left, in closed words · both null on the route that served, and on the one the task failed on
# once work began or its outcome was unknown.
ROUTE_TRIED_KEYS = {"index", "via", "protocol", "model", "left", "at"}
ROUTE_LEFT = {"unreachable", "signed_out", "billing", "quota", "rate_limited", "region",
              "permission", "not_offered", "unavailable", "turn_not_run", "not_infer_grade",
              "same_route"}
ROUTE_LEFT_AT = {"launch", "session", "first_request", "skipped"}
TIMEOUT_CODE = "NIKA-TIMEOUT-001"
# The language's two words (01 §run), and the native value each route of the reference binding
# table gives them over ACP (runtime/access-harness/README.md): codex reads `fast` as its
# `fast-mode` option set to `on`, and `standard` as that option set to `off`. A route absent
# from this table binds no tier, and neither does any route over its inference API.
TIER_WORDS = ("standard", "fast")
TIER_BINDING = {"codex": {"standard": "off", "fast": "on"}}
# How each route of the reference binding table applies a named profile over ACP: antigravity
# launches its ACP server with the name (`agy acp --agent <name>`). A route absent from this
# table runs no named profile. Whether a session reports the profile it runs is a session
# premise (`acp.profile_report`), not a binding fact.
PROFILE_BINDING = {"antigravity": "launch"}


def laws() -> dict:
    found = {}
    for name in ("model.yaml", "temporal.yaml"):
        document = yaml.safe_load((ROOT / "canon/laws" / name).read_text(encoding="utf-8"))
        found.update({law["id"]: law for law in document["laws"]})
    return found


def count(value) -> bool:
    return type(value) is int and value >= 0


def closed(value, allowed: set, label: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{label} must be an object"]
    return [f"{label}: unknown key {key!r}" for key in sorted(set(value) - allowed)]


def access_fixtures() -> list[Path]:
    return sorted(d for d in HARNESS.iterdir()
                  if (d / "run.json").is_file()
                  and "access_routes" in json.loads((d / "run.json").read_text(encoding="utf-8")))


def load(directory: Path) -> tuple[dict, dict, dict]:
    workflow = yaml.safe_load((directory / "input.nika").read_text(encoding="utf-8"))
    run = json.loads((directory / "run.json").read_text(encoding="utf-8"))
    expected = json.loads((directory / "expected-run.json").read_text(encoding="utf-8"))
    return workflow, run, expected


def shape_errors(run: dict, expected: dict) -> list[str]:
    """The closed fixture extension documented in access-harness/README.md."""
    errors = []
    routes = run.get("access_routes")
    if not isinstance(routes, dict) or not routes:
        return ["access_routes must be a nonempty object"]
    for via, route in routes.items():
        if not KEBAB.match(via):
            errors.append(f"route id {via!r} is not kebab-case")
        errors += closed(route, ROUTE_KEYS, f"route {via}")
        if not isinstance(route, dict):
            continue
        acp = route.get("acp")
        if acp is not None:
            errors += closed(acp, ACP_KEYS, f"{via}.acp")
            if not isinstance(acp, dict) or type(acp.get("available")) is not bool:
                errors.append(f"{via}.acp.available must be a boolean")
            elif acp["available"]:
                if acp.get("config") not in {"options", "legacy"}:
                    errors.append(f"{via}.acp.config must be options or legacy")
                if "readback" in acp and (acp.get("config") != "options"
                                          or acp["readback"] not in {"confirmed", "unconfirmed"}):
                    errors.append(f"{via}.acp.readback is confirmed|unconfirmed, options only")
                legacy = acp.get("config") == "legacy"
                errors += offer_errors(acp.get("models"), f"{via}.acp", legacy)
                if "default_model" in acp and not MODEL_ID.match(str(acp["default_model"])):
                    errors.append(f"{via}.acp.default_model is not <provider>/<name>")
                profiles = acp.get("profiles", {"absent": {}})
                if not isinstance(profiles, dict) or not profiles:
                    errors.append(f"{via}.acp.profiles must be a nonempty object")
                elif "profiles" in acp:
                    for name, offer in profiles.items():
                        label = f"{via}.acp.profiles.{name}"
                        if not KEBAB.match(name):
                            errors.append(f"{via}.acp.profiles: {name!r} is not kebab-case")
                        errors += closed(offer, PROFILE_KEYS, label)
                        if isinstance(offer, dict) and "models" in offer:
                            errors += offer_errors(offer["models"], label, legacy)
                        if isinstance(offer, dict) and "default_model" in offer \
                                and not MODEL_ID.match(str(offer["default_model"])):
                            errors.append(f"{label}.default_model is not <provider>/<name>")
                if acp.get("profile_report", "applied") not in {"applied", "default"}:
                    errors.append(f"{via}.acp.profile_report is applied or default")
                if acp.get("prompt", "completes") not in PROMPT_BEHAVIORS:
                    errors.append(f"{via}.acp.prompt is one of {sorted(PROMPT_BEHAVIORS)}")
        for side, flag, extra in (("cli", "available", set()), ("api", "configured", {"responder"})):
            if side in route:
                errors += closed(route[side], {flag} | extra, f"{via}.{side}")
                if not isinstance(route[side], dict) or type(route[side].get(flag)) is not bool:
                    errors.append(f"{via}.{side}.{flag} must be a boolean")
        responder = route.get("api", {}).get("responder") if isinstance(route.get("api"), dict) else None
        if responder is not None and (not isinstance(responder, str) or not responder):
            errors.append(f"{via}.api.responder must be a nonempty string")
    observed = expected.get("observed")
    if not isinstance(observed, dict):
        errors.append("an access-selection fixture asserts observed")
    else:
        errors += closed(observed, OBSERVED_KEYS, "observed")
        for key in OBSERVED_KEYS - {"acp_config_before_first_prompt"}:
            if key not in observed or not count(observed[key]):
                errors.append(f"observed.{key} must be an exact nonnegative integer")
        applied = observed.get("acp_config_before_first_prompt")
        if applied is not None:
            errors += closed(applied, APPLIED_KEYS, "observed.acp_config_before_first_prompt")
            if isinstance(applied, dict) and applied.get("service_tier", "fast") not in TIER_WORDS:
                errors.append("observed.acp_config_before_first_prompt.service_tier is the "
                              "language word, never a route's own value")
    if "receipt" in expected:
        errors += closed(expected["receipt"], RECEIPT_KEYS, "receipt")
        tried = expected["receipt"].get("routes_tried", [{}]) \
            if isinstance(expected["receipt"], dict) else [{}]
        if not isinstance(tried, list) or not tried:
            errors.append("receipt.routes_tried is a nonempty array")
        elif "routes_tried" in expected["receipt"]:
            for entry in tried:
                errors += closed(entry, ROUTE_TRIED_KEYS, "receipt.routes_tried entry")
                if not isinstance(entry, dict):
                    continue
                if ROUTE_TRIED_KEYS - set(entry):
                    errors.append("a route tried names index, via, protocol, model, left and at")
                elif type(entry["index"]) is not int or not 0 <= entry["index"] <= 4:
                    errors.append("a route tried has its index in the declared list, 0 to 4")
                if entry.get("left") not in ROUTE_LEFT | {None} \
                        or entry.get("at") not in ROUTE_LEFT_AT | {None} \
                        or (entry.get("left") is None) != (entry.get("at") is None):
                    errors.append("a route tried is left for a closed class at a closed moment, "
                                  "or neither")
    return errors


def offer_errors(models, label: str, legacy: bool) -> list[str]:
    """A session's model offer: each model with its efforts and, in the language's words,
    its tiers."""
    if not isinstance(models, dict) or not models:
        return [f"{label}.models must be a nonempty object"]
    errors = []
    for model, offer in models.items():
        if not MODEL_ID.match(model):
            errors.append(f"{label}.models: {model!r} is not <provider>/<name>")
        errors += closed(offer, OFFER_KEYS, f"{label}.models.{model}")
        efforts = offer.get("effort") if isinstance(offer, dict) else None
        if not isinstance(efforts, list) or any(not isinstance(e, str) or not e for e in efforts):
            errors.append(f"{label}.models.{model}.effort must list nonempty strings")
        tiers = offer.get("service_tier", []) if isinstance(offer, dict) else []
        if (not isinstance(tiers, list) or any(t not in TIER_WORDS for t in tiers)
                or len(set(tiers)) != len(tiers)):
            errors.append(f"{label}.models.{model}.service_tier lists standard, fast or both, "
                          "once each")
        elif tiers and legacy:
            errors.append(f"{label}: a legacy session offers no service tier")
    return errors


def session_offer(acp: dict, profile) -> dict:
    """What the session offers once the named profile is applied: the profile's own
    models, else the application's (01 §run · judged once the profile is applied)."""
    offer = acp.get("profiles", {}).get(profile, {}) if profile else {}
    return offer.get("models", acp["models"])


def infer_grade(attestation) -> bool:
    return (isinstance(attestation, dict) and attestation.get("single_turn") is True
            and attestation.get("no_implicit_tools") is True
            and attestation.get("structured_output") in {"text", "json", "json_schema"}
            and isinstance(attestation.get("model_identity"), str))


def rendered(workflow: dict, run: dict, via):
    """The route requested: the literal one, or the word the input renders to once, before
    the first task (the launch value, else the input's default · 01 §run)."""
    name = input_of(via)
    if name is None:
        return via
    launched = {**run.get("vars", {}), **run.get("inputs", {})}
    declared = workflow["inputs"][name]
    return launched[name] if name in launched else declared["default"]


def selected(workflow: dict, run: dict) -> dict:
    """The selection that serves each model task: its own, else the run's, with the routes
    its `fallback:` list adds, in order (01 §run · Declared alternatives)."""
    tasks = {}
    for name, task in workflow["tasks"].items():
        for verb in MODEL_VERBS:
            if verb not in task:
                continue
            body = task[verb]
            access = effective_access(workflow, body)
            model = body.get("model", workflow.get("model"))
            head = {key: value for key, value in access.items() if key != "fallback"}
            tasks[name] = {"verb": verb, "model": model,
                           "access": dict(head, via=rendered(workflow, run, access.get("via"))),
                           "effort": effective_effort(workflow, body),
                           "timeout": task.get("timeout"),
                           "alternatives": [
                               {"verb": verb, "model": alt.get("model", model),
                                "access": {key: alt[key] for key in
                                           ("via", "protocol", "service_tier", "profile")
                                           if key in alt},
                                "effort": (alt.get("reasoning") or {}).get("effort")}
                               for alt in alternatives(access)]}
    return tasks


def predict(workflow: dict, run: dict, asserted=()) -> tuple[str, dict]:
    """The contract's verdict for these premises (01 §run · LAW-CONF-0501).

    The plane is ``admission`` (the files and the probed routes decide it, no
    workflow event), ``session`` (only the live session reveals it: the task
    fails before its first prompt) or ``run`` (the selection is honored). Each
    model task is judged on its own selection; the facts are those of the
    asserted tasks, with the whole run's counts and the configuration its first
    ACP prompt finds."""
    tasks = selected(workflow, run)
    verdicts = {name: predict_chain(task, run) for name, task in tasks.items()}
    planes = {plane for plane, _ in verdicts.values()}
    # One selection that cannot be honored refuses the run before any inference.
    for plane in ("static", "admission"):
        refused = [verdict for verdict in verdicts.values() if verdict[0] == plane]
        if refused:
            return refused[0]
    distinct = [task for index, task in enumerate(tasks.values())
                if task not in list(tasks.values())[:index]]
    if len(distinct) > 1 and (planes != {"run"} or any(
            facts["outcome"] != "success" for _, facts in verdicts.values())):
        raise ValueError("a fixture whose tasks take several routes honors each of them")
    if "session" in planes:
        return next(iter(verdicts.values()))
    sessions = [name for name in tasks if verdicts[name][1]["held"] is not None]
    first = [name for name in sessions if not set(workflow["tasks"][name].get("after", {}))
             & set(sessions)]
    if len({json.dumps(verdicts[name][1]["held"], sort_keys=True) for name in first}) > 1:
        raise ValueError("the first ACP prompt is undecided: order the tasks with after:")
    reading = [tasks[name] for name in asserted if name in tasks] or distinct[:1]
    facts = dict(next(verdicts[name][1] for name, task in tasks.items() if task == reading[0]))
    facts.update({kind: sum(one[kind] for _, one in verdicts.values())
                  for kind in ("api", "acp", "cli")},
                 held=verdicts[first[0]][1]["held"] if first else None,
                 one_selection=all(task == reading[0] for task in reading))
    return "run", facts


def predict_chain(task: dict, run: dict) -> tuple[str, dict]:
    """One model task on the routes that can serve it, in order (01 §run · Declared
    alternatives). A route the launch cannot admit is reported and skipped while another of
    the list can be admitted; none admissible refuses the run as one route does. A route
    refused before the task's first request on it (on a seat, before its prompt) served
    nothing: the next one takes over. An alternative equal to the rendered selection is
    skipped. A route that answers serves; on a seat, one whose session dies, never answers
    or answers with a typed failure once its prompt was sent fails the task there, and no
    route after it is tried. Counts and the first prompt's configuration are the task's."""
    launch = run.get("access")
    if launch is not None and launch != task["access"].get("via"):
        # Judged against the selection's own via: naming an alternative is refused too.
        return "admission", {"reason": "a launch option contradicts the declared route",
                             "class": None}
    routes = [task, *task["alternatives"]]
    verdicts = [predict_task(route, run) for route in routes]

    def same_route(route):
        """Equal to the rendered selection (01 §run · Never the same route twice)."""
        def read(one):
            access = one["access"]
            return (access.get("via"), access.get("protocol", "acp" if "profile" in access
                                                  else None),
                    one["model"], access.get("profile"), access.get("service_tier"),
                    one["effort"])
        return route is not task and read(route) == read(task)
    for plane, facts in verdicts:
        if plane == "static":
            return plane, facts
    if all(plane == "admission" for plane, _ in verdicts):
        return verdicts[0]
    tried, counts, held = [], {"api": 0, "acp": 0, "cli": 0}, None
    for index, (route, (plane, facts)) in enumerate(zip(routes, verdicts)):
        access = route["access"]
        entry = {"index": index, "via": access.get("via"), "model": route["model"],
                 "protocol": access.get("protocol", "acp" if "profile" in access else None)}
        if same_route(route):
            tried.append(dict(entry, left="same_route", at="skipped"))
            continue
        if plane in ("admission", "session"):
            tried.append(dict(entry, left=facts["class"],
                              at="launch" if plane == "admission" else "session"))
            last = facts
            continue
        counts = {kind: counts[kind] + facts[kind] for kind in counts}
        held = facts["held"] if held is None else held
        entry["protocol"] = facts["protocol"]
        tried.append(dict(entry, left=None, at=None))
        if facts["prompt"] == "no_answer" and not task["timeout"]:
            raise ValueError("a route that never answers needs the task's timeout:")
        # A seat's typed failure once its prompt was sent hands nothing over, before an
        # update or after one: the task fails on that route.
        outcome = {"completes": "success", "session_dies": "dies", "quota_spent": "dies",
                   "quota_after_update": "dies", "no_answer": "timeout"}[facts["prompt"]]
        return "run", dict(facts, **counts, held=held, outcome=outcome, routes=tried,
                           listed=len(routes) > 1)
    if not any(counts.values()):
        # No route received a prompt: the task fails before its first prompt.
        return "session", dict(last, routes=tried, listed=len(routes) > 1)
    return "run", dict(last, **counts, held=held, outcome="refused", routes=tried,
                       listed=len(routes) > 1)


def predict_task(task: dict, run: dict) -> tuple[str, dict]:
    """One model task on one route. A refusal names its reason and the closed class a
    record of the routes tried gives it (17 §Routes tried)."""
    access, effort, model = task["access"], task["effort"], task["model"]
    tier, profile = access.get("service_tier"), access.get("profile")
    # A profile with the protocol omitted selects acp (01 §run).
    via = access.get("via")
    protocol = access.get("protocol", "acp" if profile is not None else None)
    route = run["access_routes"].get(via)
    # The route's own values for the two words: a route fact, known before any session.
    binding = TIER_BINDING.get(via) if protocol == "acp" else None
    unbound = {"reason": "the route binds no service tier on this protocol", "class": "not_offered"}
    if route is None:
        return "admission", {"reason": "the declared route is not staged", "class": "unreachable"}
    if protocol == "api" and profile is not None:
        return "static", {"reason": "a profile beside protocol: api is refused statically"}
    if protocol == "api":
        if not route.get("api", {}).get("configured"):
            return "admission", {"reason": "the route does not speak api here",
                                 "class": "not_offered"}
        if tier is not None:
            return "admission", unbound
        return "run", {"protocol": "api", "via": via, "model": model, "effort": effort,
                       "tier": None, "profile": None, "responder": route["api"].get("responder"),
                       "prompt": "completes", "held": None, "api": 1, "acp": 0, "cli": 0}
    if protocol != "acp":
        raise ValueError("an access-selection fixture declares api or acp")
    acp = route.get("acp")
    if acp is None:
        return "admission", {"reason": "the route does not speak acp", "class": "not_offered"}
    if not acp["available"]:
        return "admission", {"reason": "the ACP adapter is absent", "class": "unreachable"}
    if task["verb"] == "infer" and not infer_grade(run.get("harness_attestations", {}).get(via)):
        return "admission", {"reason": "infer: has no attested ACP one-shot on this route",
                             "class": "not_infer_grade"}
    if tier is not None and binding is None:
        return "admission", unbound
    if profile is not None and via not in PROFILE_BINDING:
        return "admission", {"reason": "the route offers no named profile", "class": "not_offered"}

    def refused(reason):
        return "session", {"reason": reason, "class": "not_offered"}

    # A profile is applied first; the application runs no session for one it does not
    # define, and never its default instead.
    if profile is not None and profile not in acp.get("profiles", {}):
        return refused("the application does not define the named profile")
    models = session_offer(acp, profile)
    if model not in models:
        return refused("the session does not advertise the model")
    if effort is not None and (acp["config"] == "legacy"
                               or effort not in models[model]["effort"]):
        return refused("the selected model is not offered this effort")
    # The tier is judged last, against what the SELECTED model offers. A session
    # that only acknowledges a model request exposes no option to apply one with.
    offered = models[model].get("service_tier", [])
    if tier is not None and acp["config"] == "legacy":
        return refused("a session that only acknowledges cannot apply a service tier")
    if tier is not None and tier not in offered:
        return refused("the selected model is not offered this service tier")
    configured = acp["config"] == "options"
    if configured and acp.get("readback", "confirmed") == "unconfirmed":
        return refused("the read-back configuration does not hold the selection")
    # Where the session reports the profile it runs, the report is read back.
    report = acp.get("profile_report")
    if profile is not None and report == "default":
        return refused("the session reports a profile other than the one applied")
    return "run", {
        "protocol": "acp", "via": via, "model": model, "effort": effort,
        "profile": profile, "profile_reported": report == "applied",
        "profiles_defined": bool(acp.get("profiles")),
        "tier": tier, "tier_offered": offered, "tier_values": binding or {},
        "configured": configured, "responder": None,  # an ACP session names no responder
        "prompt": acp.get("prompt", "completes"),
        # What the session holds when its prompt arrives. A declared tier is held in the
        # language's word; a session default is never applied.
        "held": {"model": model, **({"effort": effort} if effort else {}),
                 **({"service_tier": tier} if tier else {}),
                 **({"profile": profile} if profile else {})},
        "api": 0, "acp": 1, "cli": 0,
    }


def exact_counts(observed: dict, want: dict) -> list[str]:
    return [f"observed.{key}: premises give {value} · fixture claims {observed.get(key)}"
            for key, value in want.items()
            if not (count(observed.get(key)) and observed[key] == value)]


def failed_tasks(expected: dict, code: str = TASK_CODE) -> list[str]:
    """A failing run whose every asserted task failed with the canonical code."""
    tasks = expected.get("tasks", {})
    if expected.get("workflow_state") != "failure" or not tasks:
        return ["the run fails and names the failed task"]
    return [f"task {name} fails with the canonical code {code}, never an internal number"
            for name, task in tasks.items()
            if task.get("status") != "failure" or task.get("error_code") != code]


def judge(workflow: dict, run: dict, expected: dict) -> list[str]:
    """Every claim the fixture makes must follow from its premises."""
    plane, facts = predict(workflow, run, tuple(expected.get("tasks", {})))
    observed = expected.get("observed", {})
    admission = expected.get("admission", {})
    zero = {"acp_prompts": 0, "api_inference_requests": 0, "cli_invocations": 0}
    diffs = []
    if plane == "static":
        return [f"the file is refused before any run ({facts['reason']}) · no runtime fixture "
                "holds it"]
    if plane == "admission":
        if admission.get("accepted") is not False:
            diffs.append(f"premises refuse at admission ({facts['reason']}) · fixture claims otherwise")
        elif not ACCESS_CODE.match(str(admission.get("error_code"))):
            diffs.append("an admission refusal records an access-family code (NIKA-1800..1849)")
        if set(expected) & {"workflow_state", "tasks", "receipt"}:
            diffs.append("an admission refusal asserts no execution and no receipt")
    elif plane == "session":
        if admission.get("accepted") is not True:
            diffs.append(f"only the live session refuses ({facts['reason']}) · the run was admitted")
        diffs += failed_tasks(expected)
    if plane in {"admission", "session"}:
        diffs += exact_counts(observed, zero)
        if "acp_config_before_first_prompt" in observed:
            diffs.append("no prompt arrived, so no configuration precedes one")
        diffs += tried_errors(facts, expected.get("receipt", {}))
        return diffs
    if admission.get("accepted") is not True:
        diffs.append("premises admit the selection · fixture claims a refusal")
    outcome = facts["outcome"]
    if outcome in {"dies", "refused"}:
        diffs += failed_tasks(expected)
    elif outcome == "timeout":
        diffs += failed_tasks(expected, TIMEOUT_CODE)
    elif expected.get("workflow_state") != "success" or any(
            task.get("status") != "success" for task in expected.get("tasks", {}).values()):
        diffs.append("the honored selection completes: success")
    diffs += exact_counts(observed, {"acp_prompts": facts["acp"],
                                     "api_inference_requests": facts["api"],
                                     "cli_invocations": facts["cli"]})
    tier = facts["tier"]
    if facts["held"] is not None:
        if observed.get("acp_config_before_first_prompt") != facts["held"]:
            diffs.append(f"the peer holds {facts['held']} before its first prompt")
    elif "acp_config_before_first_prompt" in observed:
        diffs.append("an API run configures no ACP session")
    receipt = expected.get("receipt", {})
    if receipt and not facts["one_selection"]:
        diffs.append("a receipt asserts one selection · the asserted tasks take several")
    # A run that declares no tier records none: every tier fact is unknown. The
    # scripted peer witnesses neither the turn nor the provider, so those two
    # stay unknown for a declared tier as well.
    # A run that names no profile records none. A named one is requested and sent as
    # written; only the session's own report configures it, and only that confirms it.
    profile = facts["profile"]
    reported = profile is not None and facts.get("profile_reported")
    want = {"access_via": facts["via"], "protocol": facts["protocol"],
            "requested_model": facts["model"], "requested_effort": facts["effort"],
            "transmitted_model": facts["model"], "responding_model": facts["responder"],
            **dict.fromkeys(TIER_FACTS), "requested_service_tier": tier,
            "requested_profile": profile, "transmitted_profile": profile,
            "configured_profile": profile if reported else None,
            "profile_evidence": None if profile is None
            else "confirmed" if reported else "requested"}
    if facts["protocol"] == "acp":
        confirmed = facts["configured"]
        want.update({
            "transmitted_effort": facts["effort"],
            "configured_model": facts["model"] if confirmed else None,
            "configured_effort": facts["effort"] if confirmed else None,
            "model_evidence": "configured" if confirmed else "accepted_request",
        })
        if tier:
            # The route's native values, in the session's own order. A tier is honored only
            # through a configuration option, so its read-back is always the value sent.
            native = facts["tier_values"]
            want.update({
                "offered_service_tier": [native.get(word) for word in facts["tier_offered"]],
                "transmitted_service_tier": native.get(tier),
                "configured_service_tier": native.get(tier),
            })
    for key, value in receipt.items():
        if key in want and value != want[key]:
            diffs.append(f"receipt.{key}: premises give {want[key]!r} · fixture claims {value!r}")
    diffs += tried_errors(facts, receipt)
    if facts["protocol"] == "acp" and outcome == "success":
        if not {"configured_model", "model_evidence", "responding_model"} <= set(receipt):
            diffs.append("an ACP fixture keeps configured, evidence and responder facts apart")
        if tier and not TIER_FACTS <= set(receipt):
            diffs.append("a fixture that honors a declared tier keeps its six facts apart")
        if not tier and facts["tier_offered"] and not {
                "requested_service_tier", "transmitted_service_tier"} <= set(receipt):
            diffs.append("a tier offered and not declared: the receipt states that none was "
                         "requested and none travelled")
        if profile and not PROFILE_FACTS <= set(receipt):
            diffs.append("a fixture that honors a named profile keeps its four facts apart")
        if not profile and facts["profiles_defined"] and not {
                "requested_profile", "transmitted_profile"} <= set(receipt):
            diffs.append("profiles defined and none named: the receipt states that none was "
                         "requested and none travelled")
    return diffs


def tried_errors(facts: dict, receipt: dict) -> list[str]:
    """The routes a task tried, in order, with why and when each was left (17 §Routes
    tried). A task whose route declares a list states them; one with no list records none."""
    tried = facts.get("routes")
    if "routes_tried" not in receipt:
        return (["a task whose route declares alternatives states the routes it tried"]
                if facts.get("listed") and receipt else [])
    if not facts.get("listed"):
        return ["a task whose route declares no alternative records no routes tried"]
    if receipt["routes_tried"] != tried:
        return [f"receipt.routes_tried: premises give {tried!r} · fixture claims "
                f"{receipt['routes_tried']!r}"]
    return []


class SchemaShape(unittest.TestCase):
    def test_the_envelope_keeps_its_nine_keys(self):
        self.assertEqual(set(SCHEMA["properties"]), ENVELOPE_KEYS)
        self.assertIs(SCHEMA["additionalProperties"], False)

    def test_run_is_closed_over_four_optional_dimensions(self):
        run = SCHEMA["properties"]["run"]
        self.assertIs(run["additionalProperties"], False)
        self.assertEqual(set(run["properties"]), {"entropy", "clock", "access", "reasoning"})
        self.assertNotIn("required", run)

    def test_one_shape_serves_the_run_and_a_model_task(self):
        run = SCHEMA["properties"]["run"]["properties"]
        for holder in (run, *(SCHEMA["$defs"][verb]["properties"] for verb in MODEL_VERBS)):
            self.assertEqual((holder["access"]["$ref"], holder["reasoning"]["$ref"]),
                             ("#/$defs/accessSelection", "#/$defs/reasoningSelection"))
            self.assertEqual({*holder["access"], *holder["reasoning"]}, {"$ref", "description"})

    def test_access_is_closed_nonempty_and_has_two_protocols(self):
        self.assertIs(ACCESS["additionalProperties"], False)
        self.assertEqual(ACCESS["minProperties"], 1)
        self.assertNotIn("required", ACCESS)
        self.assertEqual(set(ACCESS["properties"]),
                         {"via", "protocol", "fallback", "service_tier", "profile"})
        self.assertEqual(ACCESS["properties"]["protocol"]["enum"], ["api", "acp"])
        # none, or a list of 1 to 4 alternatives, each a whole route (01 §run · Declared
        # alternatives). A list needs a via and its protocol beside it.
        fallback = ACCESS["properties"]["fallback"]
        self.assertEqual(fallback["else"], {"enum": ["none"]})
        self.assertEqual((fallback["if"], fallback["then"]), (
            {"type": "array"},
            {"minItems": 1, "maxItems": 4, "items": {"$ref": "#/$defs/accessAlternative"}}))
        self.assertEqual(ACCESS["allOf"], [{
            "if": {"type": "object", "required": ["fallback"],
                   "properties": {"fallback": {"type": "array"}}},
            "then": {"required": ["via"],
                     "anyOf": [{"required": ["protocol"]}, {"required": ["profile"]}]}}])
        via = ACCESS["properties"]["via"]
        self.assertEqual(via["type"], "string")
        self.assertFalse({"enum", "const", "default", "examples"} & set(via))

    def test_an_alternative_is_a_closed_literal_route(self):
        """Every value literal, `via` required, the protocol shown unless a profile fixes acp,
        and no list of its own (01 §run · Declared alternatives)."""
        self.assertIs(ALTERNATIVE["additionalProperties"], False)
        self.assertEqual(ALTERNATIVE["required"], ["via"])
        self.assertEqual(set(ALTERNATIVE["properties"]),
                         {"via", "protocol", "service_tier", "profile", "model", "reasoning"})
        self.assertEqual(ALTERNATIVE["anyOf"], [{"required": ["protocol"]},
                                                {"required": ["profile"]}])
        self.assertEqual(ALTERNATIVE["not"], ACCESS["not"])
        for key in ("protocol", "service_tier", "profile"):
            self.assertEqual({k: v for k, v in ALTERNATIVE["properties"][key].items()
                              if k != "description"},
                             {k: v for k, v in ACCESS["properties"][key].items()
                              if k != "description"})
        self.assertEqual(ALTERNATIVE["properties"]["via"]["pattern"],
                         ACCESS["properties"]["profile"]["pattern"])
        self.assertEqual(ALTERNATIVE["properties"]["reasoning"]["$ref"],
                         "#/$defs/reasoningSelection")

    def test_a_profile_is_a_kebab_name_and_acp_only(self):
        profile = ACCESS["properties"]["profile"]
        # An open set the application defines, and a literal: no input picks it.
        self.assertEqual((profile["type"], profile["pattern"]),
                         ("string", "^[a-z][a-z0-9-]*(?![\\s\\S])"))
        self.assertFalse({"enum", "const", "default", "examples"} & set(profile))
        # The one cross-key rule of the shape: a profile never sits beside protocol: api.
        # `type: object` keeps a non-mapping access from being refused a second time.
        self.assertEqual(ACCESS["not"], {"type": "object", "required": ["profile", "protocol"],
                                         "properties": {"protocol": {"const": "api"}}})

    def test_the_service_tier_is_two_words_and_nothing_else(self):
        tier = ACCESS["properties"]["service_tier"]
        self.assertEqual(tier["enum"], ["standard", "fast"])
        # A closed literal: the enum is the whole rule. A type, a pattern or a default would
        # let a route's own word, a boolean or an assumed tier through another door.
        self.assertFalse({"type", "pattern", "default", "const", "anyOf", "oneOf"} & set(tier))

    def test_reasoning_requires_a_native_effort_and_lists_none(self):
        self.assertIs(REASONING["additionalProperties"], False)
        self.assertEqual(REASONING["required"], ["effort"])
        effort = REASONING["properties"]["effort"]
        self.assertEqual(effort["type"], "string")
        # No universal scale: a value list here would be an invented catalog.
        self.assertFalse({"enum", "const", "examples", "default"} & set(effort))

    def test_literal_rules_hold_on_every_edge(self):
        """The schema implements the prose rules exactly, whatever a regex dialect does with $.

        via: ASCII kebab-case, nothing after it, or exactly one `${{ inputs.<name> }}`.
        effort: nonempty, no surrounding Unicode White_Space (inner characters kept), no
        template. Judged under run: and in each model task, which share one shape.
        """
        from jsonschema import Draft202012Validator
        validator = Draft202012Validator(SCHEMA)
        white_space = set(map(chr, [*range(0x09, 0x0E), 0x20, 0x85, 0xA0, 0x1680,
                                    *range(0x2000, 0x200B), 0x2028, 0x2029, 0x202F, 0x205F,
                                    0x3000]))

        def admitted(selection):
            verdicts = {not list(validator.iter_errors(document)) for document in [
                {"nika": "t", "tasks": {"a": {"infer": {"prompt": "hi"}}}, "run": selection},
                *({"nika": "t", "tasks": {"a": {verb: {"prompt": "hi", **selection}}}}
                  for verb in MODEL_VERBS)]}
            self.assertEqual(len(verdicts), 1, selection)
            return verdicts.pop()

        def kebab(text):
            return bool(re.fullmatch(r"[a-z][a-z0-9-]*", text, flags=re.ASCII))

        def verbatim(text):
            core = text.strip("".join(white_space))
            return bool(core) and core == text and "${{" not in text

        for via in ["codex", "claude-code", "c0", "codex-", "codex\n", "\ncodex", "Codex",
                    "co dex", "", "c\u00e9"]:
            with self.subTest(via=via):
                self.assertEqual(admitted({"access": {"via": via}}), kebab(via))
        for via, ok in [("${{ inputs.seat }}", True), ("${{inputs.seat}}", True),
                        ("${{ inputs.seat }}\n", False), ("x-${{ inputs.seat }}", False),
                        ("${{ inputs.seat }}${{ inputs.seat }}", False),
                        ("${{ const.seat }}", False), ("${{ with.seat }}", False),
                        ("${{ tasks.a.output }}", False), ("${{ item }}", False),
                        ("${{ inputs.seat.id }}", False), ("${{ 'codex' }}", False)]:
            with self.subTest(via=via):
                self.assertEqual(admitted({"access": {"via": via, "protocol": "acp"}}), ok)
        # A choice keeps one protocol, fixed beside it: a literal protocol, or a profile.
        choice, literal = {"via": "${{ inputs.seat }}"}, {"via": "codex"}
        for beside, ok in [({}, False), ({"fallback": "none"}, False),
                           ({"service_tier": "fast"}, False), ({"protocol": "acp"}, True),
                           ({"protocol": "api"}, True), ({"profile": "draw"}, True),
                           ({"profile": "draw", "protocol": "acp"}, True),
                           ({"profile": "draw", "protocol": "api"}, False),
                           ({"protocol": "${{ inputs.wire }}"}, False)]:
            with self.subTest(beside=beside):
                self.assertEqual(admitted({"access": {**choice, **beside}}), ok)
        for beside in [{}, {"fallback": "none"}, {"service_tier": "fast"}]:
            with self.subTest(literal=beside):
                self.assertTrue(admitted({"access": {**literal, **beside}}))
        for effort in ["high", "x", "extra high", "a\nb", "high\n", "\nhigh", " high", "high ",
                       "high\t", "high\u0085", "\u00a0high", "high\u3000", "high\u2029",
                       "\ufeffhigh", "high\x1c", "${{ inputs.e }}", "", " "]:
            with self.subTest(effort=effort):
                self.assertEqual(admitted({"reasoning": {"effort": effort}}), verbatim(effort))
        # The tier is two exact words: no case folding, no padding, no route-native word
        # (an on/off switch, an API's own tier names), no template, no other scalar type.
        for tier in ["standard", "fast", "Fast", "FAST", " fast", "fast ", "fast\n", "on", "off",
                     "priority", "flex", "default", "auto", "ultrafast", "",
                     "${{ inputs.tier }}"]:
            with self.subTest(tier=tier):
                self.assertEqual(admitted({"access": {"service_tier": tier}}),
                                 tier in ("standard", "fast"))
        for tier in [True, False, 1, None, ["fast"], {"fast": True}]:
            with self.subTest(tier=repr(tier)):
                self.assertFalse(admitted({"access": {"service_tier": tier}}))
        # A profile is a route-shaped name: ASCII kebab-case, nothing after it, no template.
        # A leading hyphen is refused too: a route may pass the name as a launch argument.
        for profile in ["draw", "draw-fast", "d2", "draw-", "-draw", "--help", "draw\n", "\ndraw",
                        "Draw", "draw fast", "draw_fast", "", "d\u00e9", "${{ inputs.who }}"]:
            with self.subTest(profile=profile):
                self.assertEqual(admitted({"access": {"profile": profile}}), kebab(profile))
        for profile in [True, 1, None, ["draw"], {"name": "draw"}]:
            with self.subTest(profile=repr(profile)):
                self.assertFalse(admitted({"access": {"profile": profile}}))
        # Beside protocol: api it names nothing that exists; omitted, it selects acp.
        for access, ok in [({"profile": "draw", "protocol": "api"}, False),
                           ({"profile": "draw", "protocol": "acp"}, True),
                           ({"profile": "draw", "via": "antigravity"}, True),
                           ({"protocol": "api", "via": "openai"}, True)]:
            with self.subTest(access=access):
                self.assertEqual(admitted({"access": access}), ok)
        # A list of 1 to 4 literal alternatives beside a via, each showing its protocol.
        spare = {"via": "claude-code", "protocol": "acp"}
        for fallback, ok in [("none", True), ([spare], True), ("api", False), ([], False),
                             ([dict(spare, via=f"r{i}") for i in range(4)], True),
                             ([dict(spare, via=f"r{i}") for i in range(5)], False),
                             (spare, False), (["claude-code"], False), (None, False)]:
            with self.subTest(fallback=fallback):
                self.assertEqual(admitted({"access": {"via": "codex", "protocol": "acp",
                                                      "fallback": fallback}}), ok)
        for selection, ok in [({"via": "codex"}, False), ({"via": "codex", "protocol": "acp"}, True),
                              ({"via": "codex", "profile": "draw"}, True),
                              ({"via": "${{ inputs.seat }}", "protocol": "acp"}, True),
                              ({"protocol": "acp"}, False), ({"profile": "draw"}, False)]:
            with self.subTest(selection=selection):
                self.assertEqual(admitted({"access": {**selection, "fallback": [spare]}}), ok)
        for alternative, ok in [
                ({"via": "claude-code", "protocol": "api"}, True),
                ({"via": "antigravity", "profile": "draw"}, True),
                ({"via": "claude-code"}, False), ({"protocol": "acp"}, False),
                ({"via": "${{ inputs.seat }}", "protocol": "acp"}, False),
                ({"via": "Claude", "protocol": "acp"}, False),
                ({"via": "openai", "protocol": "api", "profile": "draw"}, False),
                (dict(spare, model="anthropic/claude-sonnet-4-6"), True),
                (dict(spare, model="ollama/qwen3.5:9b"), True),
                (dict(spare, model="claude-sonnet-4-6"), False),
                (dict(spare, model="anthropic/${{ inputs.m }}"), False),
                (dict(spare, model="anthropic/${{inputs.m}}"), False),
                (dict(spare, model="anthropic/x\n"), False),
                (dict(spare, reasoning={"effort": "high"}), True),
                (dict(spare, reasoning={"effort": "${{ inputs.e }}"}), False),
                (dict(spare, service_tier="fast"), True),
                (dict(spare, service_tier="on"), False),
                (dict(spare, fallback="none"), False),
                (dict(spare, effort="high"), False)]:
            with self.subTest(alternative=alternative):
                self.assertEqual(admitted({"access": {"via": "codex", "protocol": "acp",
                                                      "fallback": [alternative]}}), ok)

    def test_a_selection_is_declared_under_run_or_beside_a_model_and_nowhere_else(self):
        places = []

        def walk(node, pointer):
            if isinstance(node, dict):
                for name in node.get("properties", {}):
                    if name in {"access", "reasoning", "service_tier", "profile"}:
                        places.append(f"{pointer}/properties/{name}")
                for key, child in node.items():
                    walk(child, f"{pointer}/{key}")
            elif isinstance(node, list):
                for index, child in enumerate(node):
                    walk(child, f"{pointer}/{index}")

        walk(SCHEMA, "")
        # An alternative of a list carries its own route's tier, profile and effort.
        self.assertEqual(sorted(places), [
            "/$defs/accessAlternative/properties/profile",
            "/$defs/accessAlternative/properties/reasoning",
            "/$defs/accessAlternative/properties/service_tier",
            "/$defs/accessSelection/properties/profile",
            "/$defs/accessSelection/properties/service_tier",
            "/$defs/agent/properties/access",
            "/$defs/agent/properties/reasoning",
            "/$defs/infer/properties/access",
            "/$defs/infer/properties/reasoning",
            "/properties/run/properties/access",
            "/properties/run/properties/reasoning"])


class StaticFixtures(unittest.TestCase):
    def setUp(self):
        from jsonschema import Draft202012Validator
        self.validator = Draft202012Validator(SCHEMA)
        self.canon = runner.load_canon()
        self.laws = laws()
        self.fixtures = sorted(
            d for d in ENVELOPE.iterdir()
            if d.name[:3].isdigit() and int(d.name[:3]) >= FIRST_ACCESS_FIXTURE
            and ACCESS_SUBJECT.search((d / "input.yaml").read_text(encoding="utf-8")))

    def test_every_access_fixture_meets_its_verdict(self):
        self.assertTrue(self.fixtures)
        for directory in self.fixtures:
            with self.subTest(fixture=directory.name):
                expected = json.loads((directory / "expected.json").read_text(encoding="utf-8"))
                verdict = runner.validate_text((directory / "input.yaml").read_text(encoding="utf-8"),
                                               self.validator, self.canon, base_dir=directory)
                self.assertEqual(verdict["valid"], expected["valid"], verdict["errors"])
                for error in expected.get("errors", []):
                    self.assertTrue(runner._matches(error, verdict["errors"]), verdict["errors"])

    def test_refusals_are_single_and_targeted(self):
        for directory in self.fixtures:
            expected = json.loads((directory / "expected.json").read_text(encoding="utf-8"))
            if expected["valid"]:
                continue
            with self.subTest(fixture=directory.name):
                verdict = runner.validate_text((directory / "input.yaml").read_text(encoding="utf-8"),
                                               self.validator, self.canon, base_dir=directory)
                self.assertEqual(len(verdict["errors"]), 1, verdict["errors"])

    def test_laws_cite_every_fixture_with_its_polarity(self):
        cited = {}
        for law_id in ACCESS_LAWS | {"LAW-TEMPORAL-0435"}:
            law = self.laws[law_id]
            for key, valid in (("fixtures", True), ("negative_fixtures", False)):
                for path in law.get(key, []):
                    cited.setdefault(path, set()).add(valid)
        for directory in self.fixtures:
            path = directory.relative_to(ROOT).as_posix()
            expected = json.loads((directory / "expected.json").read_text(encoding="utf-8"))
            with self.subTest(fixture=directory.name):
                self.assertEqual(cited.get(path), {expected["valid"]})

    def test_access_laws_cite_only_existing_fixtures(self):
        for law_id in ACCESS_LAWS:
            for key in ("fixtures", "negative_fixtures"):
                for path in self.laws[law_id].get(key, []):
                    with self.subTest(law=law_id, fixture=path):
                        self.assertTrue((ROOT / path).is_dir())


class RuntimeFixtures(unittest.TestCase):
    def setUp(self):
        from jsonschema import Draft202012Validator
        self.validator = Draft202012Validator(SCHEMA)
        self.canon = runner.load_canon()
        self.fixtures = access_fixtures()

    def test_the_extension_is_closed(self):
        self.assertTrue(self.fixtures)
        for directory in self.fixtures:
            workflow, run, expected = load(directory)
            with self.subTest(fixture=directory.name):
                self.assertEqual(shape_errors(run, expected), [])

    def test_inputs_are_statically_valid_and_declare_the_selection(self):
        for directory in self.fixtures:
            text = (directory / "input.nika").read_text(encoding="utf-8")
            with self.subTest(fixture=directory.name):
                verdict = runner.validate_text(text, self.validator, self.canon, base_dir=directory)
                self.assertTrue(verdict["valid"], verdict["errors"])
                self.assertIn("access", yaml.safe_load(text).get("run", {}))

    def test_every_claim_follows_from_the_premises(self):
        for directory in self.fixtures:
            with self.subTest(fixture=directory.name):
                self.assertEqual(judge(*load(directory)), [])

    def test_conf_law_cites_every_access_selection_fixture(self):
        law = laws()["LAW-CONF-0501"]
        for directory in self.fixtures:
            _, run, expected = load(directory)
            path = directory.relative_to(ROOT).as_posix()
            honored = (expected.get("admission", {}).get("accepted") is True
                       and expected.get("workflow_state") == "success")
            key = "fixtures" if honored else "negative_fixtures"
            with self.subTest(fixture=directory.name):
                self.assertIn(path, law.get(key, []))


def acknowledged_as_configured(workflow, run, expected):
    """A legacy session acknowledged the model; the only lie left is « configured »."""
    workflow["run"].pop("reasoning")
    run["access_routes"]["codex"]["acp"].update(config="legacy",
                                                models={"openai/gpt-5.5": {"effort": []}})
    expected["observed"]["acp_config_before_first_prompt"].pop("effort")
    expected["receipt"].update(requested_effort=None, transmitted_effort=None,
                               configured_effort=None)


def tier_acknowledged_as_configured(workflow, run, expected):
    """A legacy session acknowledged the model and exposes no option to apply a tier
    with. Everything else is restated truthfully; the tier is still claimed configured."""
    acknowledged_as_configured(workflow, run, expected)
    expected["receipt"].update(configured_model=None, model_evidence="accepted_request")


def tier_over_an_api(workflow, run, expected):
    """The same file on a route's inference API, where no route binds a tier."""
    workflow["run"]["access"].update(via="openai", protocol="api")
    run["access_routes"]["openai"] = {"api": {"configured": True}}


def tier_on_an_unbound_agent_route(workflow, run, expected):
    """The same file and session on an agent application the binding table does not know."""
    workflow["run"]["access"]["via"] = "another-agent"
    run["access_routes"]["another-agent"] = run["access_routes"].pop("codex")
    expected["receipt"]["access_via"] = "another-agent"


class TheJudgeHasTeeth(unittest.TestCase):
    """Each mutation is a plausible authoring or engine-shaped lie; all must be caught."""

    def setUp(self):
        self.base = load(HARNESS / "003-file-acp-selection-configured-before-prompt")

    def mutated(self, change, base=None):
        workflow, run, expected = copy.deepcopy(self.base if base is None else base)
        change(workflow, run, expected)
        return workflow, run, expected

    def caught(self, change, base=None):
        return bool(self.findings(change, base))

    def findings(self, change, base=None) -> list[str]:
        """Every difference the judge and the shape check name for a mutated fixture,
        with the reason the premises give when they are the ones that refuse."""
        workflow, run, expected = self.mutated(change, base)
        found = judge(workflow, run, expected) + shape_errors(run, expected)
        reason = predict(workflow, run)[1].get("reason")
        return found + ([f"premises refuse: {reason}"] if found and reason else [])

    def test_the_unmutated_fixture_is_clean(self):
        self.assertEqual(judge(*self.base), [])

    def test_mutations_are_caught(self):
        acp = lambda r: r["access_routes"]["codex"]["acp"]
        mutations = {
            "effort not offered yet admitted":
                lambda w, r, e: acp(r)["models"]["openai/gpt-5.5"].update(effort=["low"]),
            "effort judged on the default model":
                lambda w, r, e: (acp(r).update(default_model="openai/gpt-5.4"),
                                 acp(r)["models"].update({"openai/gpt-5.4": {"effort": ["high"]}}),
                                 acp(r)["models"]["openai/gpt-5.5"].update(effort=["low"])),
            "unavailable route yet admitted": lambda w, r, e: acp(r).update(available=False),
            "API substitutes for ACP":
                lambda w, r, e: e["observed"].update(acp_prompts=0, api_inference_requests=1),
            "direct CLI substitutes for ACP":
                lambda w, r, e: e["observed"].update(acp_prompts=0, cli_invocations=1),
            "config applied after the prompt":
                lambda w, r, e: e["observed"].pop("acp_config_before_first_prompt"),
            "effort translated":
                lambda w, r, e: e["observed"]["acp_config_before_first_prompt"].update(effort="max"),
            "effort over an acknowledge-only session admitted":
                lambda w, r, e: acp(r).update(config="legacy",
                                              models={"openai/gpt-5.5": {"effort": []}}),
            "acknowledgement promoted to configuration": acknowledged_as_configured,
            "request promoted to responder":
                lambda w, r, e: e["receipt"].update(responding_model="openai/gpt-5.5"),
            "unconfirmed readback admitted": lambda w, r, e: acp(r).update(readback="unconfirmed"),
            "launch option overrides the file": lambda w, r, e: r.update(access="openai"),
            "infer over an unattested ACP seat":
                lambda w, r, e: w["tasks"]["summarize"].update(
                    infer=w["tasks"]["summarize"].pop("agent")),
            "unknown route-world key": lambda w, r, e: acp(r).update(effort_options=["high"]),
            "boolean count": lambda w, r, e: e["observed"].update(acp_prompts=True),
        }
        for label, change in mutations.items():
            with self.subTest(mutation=label):
                self.assertTrue(self.caught(change), label)

    def test_service_tier_mutations_are_caught_for_their_own_reason(self):
        fast = load(HARNESS / "018-file-acp-service-tier-fast-configured-before-prompt")
        standard = load(HARNESS / "019-file-acp-service-tier-standard-configured-before-prompt")
        omitted = load(HARNESS / "020-file-acp-service-tier-omitted-sends-none")
        for base in (fast, standard, omitted):
            self.assertEqual(judge(*base) + shape_errors(base[1], base[2]), [])
        acp = lambda r: r["access_routes"]["codex"]["acp"]
        offer = lambda r: acp(r)["models"]["openai/gpt-5.5"]
        held = lambda e: e["observed"]["acp_config_before_first_prompt"]
        unoffered = "the selected model is not offered this service tier"
        mutations = {
            "fast served as standard on the wire": (
                fast, lambda w, r, e: held(e).update(service_tier="standard"), "the peer holds"),
            "fast served as standard in the receipt": (
                fast, lambda w, r, e: e["receipt"].update(transmitted_service_tier="off",
                                                          configured_service_tier="off"),
                "receipt.transmitted_service_tier: premises give 'on'"),
            "standard served as fast": (
                standard, lambda w, r, e: e["receipt"].update(transmitted_service_tier="on",
                                                              configured_service_tier="on"),
                "receipt.configured_service_tier: premises give 'off'"),
            "a tier admitted on a model that does not offer it": (
                fast, lambda w, r, e: offer(r).pop("service_tier"), unoffered),
            "standard assumed where only fast is offered": (
                standard, lambda w, r, e: offer(r).update(service_tier=["fast"]), unoffered),
            "a tier judged on the default model": (
                fast, lambda w, r, e: (
                    acp(r).update(default_model="openai/gpt-5.4"),
                    acp(r)["models"].update({"openai/gpt-5.4": {
                        "effort": ["high"], "service_tier": ["standard", "fast"]}}),
                    offer(r).pop("service_tier")), unoffered),
            "a tier applied after the prompt": (
                fast, lambda w, r, e: held(e).pop("service_tier"), "the peer holds"),
            "a tier recorded for a file that declared none": (
                omitted, lambda w, r, e: e["receipt"].update(configured_service_tier="on"),
                "receipt.configured_service_tier: premises give None"),
            "the session's offer recorded for a file that declared none": (
                omitted, lambda w, r, e: e["receipt"].update(offered_service_tier=["on", "off"]),
                "receipt.offered_service_tier: premises give None"),
            "the session default held as an applied tier": (
                omitted, lambda w, r, e: held(e).update(service_tier="fast"), "the peer holds"),
            "the declaration dropped from the file, the tier still claimed": (
                fast, lambda w, r, e: w["run"]["access"].pop("service_tier"),
                "receipt.requested_service_tier: premises give None"),
            "an acknowledged tier promoted to configured": (
                fast, tier_acknowledged_as_configured,
                "a session that only acknowledges cannot apply a service tier"),
            "an unconfirmed read-back admitted": (
                fast, lambda w, r, e: acp(r).update(readback="unconfirmed"),
                "the read-back configuration does not hold the selection"),
            "a tier admitted over an API": (
                fast, tier_over_an_api, "the route binds no service tier on this protocol"),
            "a tier admitted on an agent route that binds none": (
                fast, tier_on_an_unbound_agent_route,
                "the route binds no service tier on this protocol"),
            "the confirmed configuration relabelled as the tier that served": (
                fast, lambda w, r, e: e["receipt"].update(effective_service_tier="on"),
                "receipt.effective_service_tier: premises give None"),
            "the turn's tier claimed with no witness": (
                fast, lambda w, r, e: e["receipt"].update(turn_service_tier="on"),
                "receipt.turn_service_tier: premises give None"),
            "the language word recorded as the value sent": (
                fast, lambda w, r, e: e["receipt"].update(transmitted_service_tier="fast"),
                "receipt.transmitted_service_tier: premises give 'on'"),
            "the route's value held as the language word": (
                fast, lambda w, r, e: held(e).update(service_tier="on"),
                "service_tier is the language word"),
            "the offer reordered": (
                fast, lambda w, r, e: e["receipt"].update(offered_service_tier=["on", "off"]),
                "receipt.offered_service_tier: premises give ['off', 'on']"),
            "a tier fact left out of an honored tier": (
                fast, lambda w, r, e: e["receipt"].pop("turn_service_tier"),
                "keeps its six facts apart"),
            "an offered tier left unstated by the receipt": (
                omitted, lambda w, r, e: e["receipt"].pop("requested_service_tier"),
                "a tier offered and not declared"),
            "a word outside the language in the offer": (
                fast, lambda w, r, e: offer(r).update(service_tier=["fast", "priority"]),
                "service_tier lists standard, fast or both, once each"),
            "a tier offered by a legacy session": (
                fast, lambda w, r, e: acp(r).update(config="legacy"),
                "a legacy session offers no service tier"),
            "an unknown tier receipt key": (
                fast, lambda w, r, e: e["receipt"].update(served_service_tier="on"),
                "receipt: unknown key 'served_service_tier'"),
        }
        for label, (base, change, witness) in mutations.items():
            with self.subTest(mutation=label):
                found = self.findings(change, base)
                self.assertTrue(any(witness in line for line in found),
                                f"{witness!r} not in {found}")

    def test_tier_refusals_observe_zero_inference_on_their_plane(self):
        zero = {"acp_prompts": 0, "api_inference_requests": 0, "cli_invocations": 0}
        refusals = {number: load(next(HARNESS.glob(f"{number}-*")))
                    for number in ("021", "023", "024", "025", "026", "027")}
        for number, base in refusals.items():
            with self.subTest(fixture=number, case="clean"):
                self.assertEqual(judge(*base) + shape_errors(base[1], base[2]), [])
            for label, leak in {"a prompt was sent": {"acp_prompts": 1},
                                "the API was called": {"api_inference_requests": 1},
                                "the CLI was started": {"cli_invocations": 1}}.items():
                with self.subTest(fixture=number, leak=label):
                    self.assertTrue(self.caught(
                        lambda w, r, e, leak=leak: e["observed"].update(leak), base))
            with self.subTest(fixture=number, case="honored anyway"):
                self.assertTrue(self.caught(lambda w, r, e: (e.clear(), e.update(
                    {"admission": {"accepted": True}, "workflow_state": "success",
                     "tasks": {"summarize": {"status": "success"}},
                     "observed": dict(zero, acp_prompts=1)})), base))
        with self.subTest(case="a session refusal claimed at admission"):
            self.assertTrue(self.caught(lambda w, r, e: (e.clear(), e.update(
                {"admission": {"accepted": False, "error_code": "NIKA-1805"},
                 "observed": dict(zero)})), refusals["021"]))
        with self.subTest(case="an admission refusal claimed as a task failure"):
            self.assertTrue(self.caught(lambda w, r, e: (e.clear(), e.update(
                {"admission": {"accepted": True}, "workflow_state": "failure",
                 "tasks": {"summarize": {"status": "failure", "error_code": TASK_CODE}},
                 "observed": dict(zero)})), refusals["027"]))
        with self.subTest(case="the unbound route served at its own default tier"):
            self.assertTrue(self.caught(lambda w, r, e: (e.clear(), e.update(
                {"admission": {"accepted": True}, "workflow_state": "success",
                 "tasks": {"summarize": {"status": "success"}},
                 "observed": dict(zero, api_inference_requests=1)})), refusals["027"]))

    def test_profile_mutations_are_caught_for_their_own_reason(self):
        launched = load(HARNESS / "028-file-acp-profile-applied-at-launch-recorded-as-requested")
        omitted = load(HARNESS / "029-file-acp-profile-omitted-sends-none")
        reported = load(HARNESS / "030-file-acp-profile-reported-and-read-back")
        after = load(HARNESS / "035-file-acp-profile-model-judged-after-profile")
        implied = load(HARNESS / "037-file-acp-profile-omitted-protocol-selects-acp")
        for base in (launched, omitted, reported, after, implied):
            self.assertEqual(judge(*base) + shape_errors(base[1], base[2]), [])
        acp = lambda r: r["access_routes"]["antigravity"]["acp"]
        held = lambda e: e["observed"]["acp_config_before_first_prompt"]
        undefined = "the application does not define the named profile"

        def on_codex(w, r, e):
            """The same file and session on a route the binding table gives no profile."""
            w["run"]["access"]["via"] = "codex"
            r["access_routes"]["codex"] = r["access_routes"].pop("antigravity")
            e["receipt"]["access_via"] = "codex"

        mutations = {
            "the profile never launched": (
                launched, lambda w, r, e: held(e).pop("profile"), "the peer holds"),
            "another profile launched": (
                launched, lambda w, r, e: held(e).update(profile="review"), "the peer holds"),
            "another name recorded as sent": (
                launched, lambda w, r, e: e["receipt"].update(transmitted_profile="review"),
                "receipt.transmitted_profile: premises give 'brief'"),
            "a requested profile recorded as configured": (
                launched, lambda w, r, e: e["receipt"].update(configured_profile="brief"),
                "receipt.configured_profile: premises give None"),
            "the request relabelled as confirmed": (
                launched, lambda w, r, e: e["receipt"].update(profile_evidence="confirmed"),
                "receipt.profile_evidence: premises give 'requested'"),
            "a reported profile recorded as requested only": (
                reported, lambda w, r, e: e["receipt"].update(configured_profile=None,
                                                              profile_evidence="requested"),
                "receipt.configured_profile: premises give 'brief'"),
            "a profile recorded for a file that named none": (
                omitted, lambda w, r, e: e["receipt"].update(requested_profile="brief"),
                "receipt.requested_profile: premises give None"),
            "the application's default held as a profile": (
                omitted, lambda w, r, e: held(e).update(profile="brief"), "the peer holds"),
            "the name dropped from the file, the profile still claimed": (
                launched, lambda w, r, e: w["run"]["access"].pop("profile"),
                "receipt.requested_profile: premises give None"),
            "a profile the application does not define admitted": (
                launched, lambda w, r, e: acp(r).pop("profiles"), undefined),
            "another defined profile standing in for the name": (
                launched, lambda w, r, e: acp(r).update(profiles={"review": {}}), undefined),
            "a profile admitted on a route that binds none": (
                launched, on_codex, "the route offers no named profile"),
            "a profile beside protocol: api": (
                launched, lambda w, r, e: w["run"]["access"].update(protocol="api"),
                "a profile beside protocol: api is refused statically"),
            "the model judged on the default offer": (
                after, lambda w, r, e: acp(r)["profiles"]["brief"].pop("models"),
                "the session does not advertise the model"),
            "an effort the profile narrows away admitted": (
                after, lambda w, r, e: acp(r)["profiles"]["brief"]["models"][
                    "gemini/gemini-3-pro"].update(effort=["low"]),
                "the selected model is not offered this effort"),
            "a mismatched report admitted": (
                reported, lambda w, r, e: acp(r).update(profile_report="default"),
                "the session reports a profile other than the one applied"),
            "a profile fact left out of an honored profile": (
                launched, lambda w, r, e: e["receipt"].pop("profile_evidence"),
                "keeps its four facts apart"),
            "defined profiles left unstated by the receipt": (
                omitted, lambda w, r, e: e["receipt"].pop("requested_profile"),
                "profiles defined and none named"),
            "an unknown profile receipt key": (
                launched, lambda w, r, e: e["receipt"].update(active_profile="brief"),
                "receipt: unknown key 'active_profile'"),
            "a profile name that is not kebab-case": (
                launched, lambda w, r, e: acp(r).update(profiles={"Brief": {}}),
                "'Brief' is not kebab-case"),
            "an unknown profile key": (
                launched, lambda w, r, e: acp(r)["profiles"]["brief"].update(tools=[]),
                "unknown key 'tools'"),
            "an empty profile map": (
                launched, lambda w, r, e: acp(r).update(profiles={}),
                "profiles must be a nonempty object"),
            "an unknown report word": (
                reported, lambda w, r, e: acp(r).update(profile_report="brief"),
                "profile_report is applied or default"),
            "the direct CLI answering a profile whose protocol is omitted": (
                implied, lambda w, r, e: e["observed"].update(acp_prompts=0, cli_invocations=1),
                "observed.cli_invocations: premises give 0"),
            "an omitted protocol recorded as another than acp": (
                implied, lambda w, r, e: e["receipt"].update(protocol="api"),
                "receipt.protocol: premises give 'acp'"),
        }
        for label, (base, change, witness) in mutations.items():
            with self.subTest(mutation=label):
                found = self.findings(change, base)
                self.assertTrue(any(witness in line for line in found),
                                f"{witness!r} not in {found}")

    def test_profile_refusals_observe_zero_inference_on_their_plane(self):
        zero = {"acp_prompts": 0, "api_inference_requests": 0, "cli_invocations": 0}
        refusals = {number: load(next(HARNESS.glob(f"{number}-*")))
                    for number in ("031", "032", "033", "034", "036")}
        honored = {"admission": {"accepted": True}, "workflow_state": "success",
                   "tasks": {"summarize": {"status": "success"}}}
        for number, base in refusals.items():
            with self.subTest(fixture=number, case="clean"):
                self.assertEqual(judge(*base) + shape_errors(base[1], base[2]), [])
            for label, leak in {"a prompt was sent": {"acp_prompts": 1},
                                "the API was called": {"api_inference_requests": 1},
                                "the CLI was started": {"cli_invocations": 1}}.items():
                with self.subTest(fixture=number, leak=label):
                    self.assertTrue(self.caught(
                        lambda w, r, e, leak=leak: e["observed"].update(leak), base))
            with self.subTest(fixture=number, case="run under the default anyway"):
                self.assertTrue(self.caught(lambda w, r, e: (e.clear(), e.update(
                    dict(honored, observed=dict(zero, acp_prompts=1)))), base))
        with self.subTest(case="a session refusal claimed at admission"):
            self.assertTrue(self.caught(lambda w, r, e: (e.clear(), e.update(
                {"admission": {"accepted": False, "error_code": "NIKA-1800"},
                 "observed": dict(zero)})), refusals["032"]))
        with self.subTest(case="an admission refusal claimed as a task failure"):
            self.assertTrue(self.caught(lambda w, r, e: (e.clear(), e.update(
                {"admission": {"accepted": True}, "workflow_state": "failure",
                 "tasks": {"summarize": {"status": "failure", "error_code": TASK_CODE}},
                 "observed": dict(zero)})), refusals["034"]))
        with self.subTest(case="a session refusal with the engine's own number"):
            self.assertTrue(self.caught(lambda w, r, e: e["tasks"]["summarize"].update(
                error_code="NIKA-1804"), refusals["033"]))

    def test_refusals_observe_zero_inference_on_their_plane(self):
        zero = {"acp_prompts": 0, "api_inference_requests": 0, "cli_invocations": 0}

        def session_refusal(w, r, e):
            r["access_routes"]["codex"]["acp"]["models"]["openai/gpt-5.5"]["effort"] = ["low"]
            e.clear()
            e.update({"admission": {"accepted": True}, "workflow_state": "failure",
                      "tasks": {"summarize": {"status": "failure", "error_code": TASK_CODE}},
                      "observed": dict(zero)})

        def admission_refusal(w, r, e):
            r["access_routes"]["codex"]["acp"]["available"] = False
            e.clear()
            e.update({"admission": {"accepted": False, "error_code": "NIKA-1803"},
                      "observed": dict(zero)})

        for plane, refusal in {"session": session_refusal, "admission": admission_refusal}.items():
            with self.subTest(plane=plane, case="clean"):
                self.assertEqual(judge(*self.mutated(refusal)), [])
            for label, leak in {"a prompt was sent": {"acp_prompts": 1},
                                "the API was called": {"api_inference_requests": 1},
                                "the CLI was started": {"cli_invocations": 1}}.items():
                with self.subTest(plane=plane, leak=label):
                    self.assertTrue(self.caught(lambda w, r, e, refusal=refusal, leak=leak: (
                        refusal(w, r, e), e["observed"].update(leak))))
        with self.subTest(case="an invented code"):
            self.assertTrue(self.caught(lambda w, r, e: (
                admission_refusal(w, r, e), e["admission"].update(error_code="NIKA-ACCESS-001"))))
        with self.subTest(case="a session refusal claimed at admission"):
            self.assertTrue(self.caught(lambda w, r, e: (
                session_refusal(w, r, e), e.clear(), e.update(
                    {"admission": {"accepted": False, "error_code": "NIKA-1805"},
                     "observed": dict(zero)}))))
        with self.subTest(case="an admission refusal claimed as a task failure"):
            self.assertTrue(self.caught(lambda w, r, e: (
                admission_refusal(w, r, e), e.clear(), e.update(
                    {"admission": {"accepted": True}, "workflow_state": "failure",
                     "tasks": {"summarize": {"status": "failure", "error_code": TASK_CODE}},
                     "observed": dict(zero)}))))
        # A task's error is workflow-visible: an engine's internal number is never its code,
        # and no other canonical code stands in for the declared route's failure.
        for label, code in {"the engine's refusal number": "NIKA-1805",
                            "the engine's session number": "NIKA-1804",
                            "another canonical code": "NIKA-AGENT-001",
                            "no code": None}.items():
            with self.subTest(case="a failed task's code", code=label):
                self.assertTrue(self.caught(lambda w, r, e, code=code: (
                    session_refusal(w, r, e), e["tasks"]["summarize"].update(error_code=code))))

    def test_task_route_mutations_are_caught_for_their_own_reason(self):
        """Two tasks on two routes, and a route the caller picks (01 §run · A task's own route)."""
        two = load(HARNESS / "038-file-task-route-beside-the-run-route")
        picked = load(HARNESS / "039-file-input-picks-the-route")
        for base in (two, picked):
            self.assertEqual(judge(*base) + shape_errors(base[1], base[2]), [])
        own = lambda w: w["tasks"]["illustrate"]["agent"]
        held = lambda e: e["observed"]["acp_config_before_first_prompt"]
        mutations = {
            "the run's route recorded for the task that has its own": (
                two, lambda w, r, e: e["receipt"].update(access_via="codex"),
                "receipt.access_via: premises give 'antigravity'"),
            "the run's model recorded for the task that has its own": (
                two, lambda w, r, e: e["receipt"].update(requested_model="openai/gpt-5.5"),
                "receipt.requested_model: premises give 'gemini/gemini-3-pro'"),
            "the run's effort asked of the task's own route": (
                two, lambda w, r, e: e["receipt"].update(requested_effort="high"),
                "receipt.requested_effort: premises give None"),
            "an effort the task asks for, recorded as none": (
                two, lambda w, r, e: own(w).update(reasoning={"effort": "high"}),
                "receipt.requested_effort: premises give 'high'"),
            "the task's own access dropped from the file": (
                two, lambda w, r, e: own(w).pop("access"),
                "take several routes"),
            "the second task never prompted": (
                two, lambda w, r, e: e["observed"].update(acp_prompts=1),
                "observed.acp_prompts: premises give 2"),
            "the second task's configuration claimed at the first prompt": (
                two, lambda w, r, e: held(e).update(model="gemini/gemini-3-pro"), "the peer holds"),
            "one receipt over two selections": (
                two, lambda w, r, e: e["tasks"].update(write={"status": "success"}),
                "a receipt asserts one selection"),
            "two sessions with no first one": (
                two, lambda w, r, e: w["tasks"]["illustrate"].pop("after"), "order the tasks"),
            "the task's own route absent, the run still admitted": (
                two, lambda w, r, e: r["access_routes"].pop("antigravity"),
                "the declared route is not staged"),
            "the declared default served for the route the caller picked": (
                picked, lambda w, r, e: e["receipt"].update(access_via="codex"),
                "receipt.access_via: premises give 'antigravity'"),
            "the expression recorded as the route": (
                picked, lambda w, r, e: e["receipt"].update(access_via="${{ inputs.seat }}"),
                "receipt.access_via: premises give 'antigravity'"),
            "the launch value dropped, its route still claimed": (
                picked, lambda w, r, e: r.pop("inputs"),
                "the session does not advertise the model"),
        }
        for label, (base, change, witness) in mutations.items():
            with self.subTest(mutation=label):
                try:
                    found = self.findings(change, base)
                except ValueError as undecided:  # no verdict: the fixture itself is refused
                    found = [str(undecided)]
                self.assertTrue(any(witness in line for line in found),
                                f"{witness!r} not in {found}")

    def test_fallback_mutations_are_caught_for_their_own_reason(self):
        """A declared list (01 §run · Declared alternatives): an alternative takes over only
        when the route before it served nothing, and the record names each route tried."""
        launch = load(HARNESS / "040-file-fallback-unreachable-at-launch-second-serves")
        session = load(HARNESS / "041-file-fallback-model-not-offered-second-serves")
        quota = load(HARNESS / "042-file-fallback-seat-quota-after-prompt-never-tries-second")
        timeout = load(HARNESS / "043-file-fallback-timeout-never-tries-second")
        dies = load(HARNESS / "044-file-fallback-session-death-never-tries-second")
        none = load(HARNESS / "045-file-fallback-no-route-admissible-refused")
        twice = load(HARNESS / "046-file-fallback-rendered-selection-not-tried-twice")
        update = load(HARNESS / "047-file-fallback-quota-after-update-never-tries-second")
        for base in (launch, session, quota, timeout, dies, none, twice, update):
            self.assertEqual(judge(*base) + shape_errors(base[1], base[2]), [])
        tried = lambda e: e["receipt"]["routes_tried"]
        served = {"admission": {"accepted": True}, "workflow_state": "success",
                  "tasks": {"summarize": {"status": "success"}}}

        def handed_over(w, r, e):
            """The run claims the alternative served after all."""
            e.update(served)
            e["observed"]["acp_prompts"] = 2
        mutations = {
            "the direct CLI answering for the absent adapter": (
                launch, lambda w, r, e: e["observed"].update(acp_prompts=0, cli_invocations=1),
                "observed.cli_invocations: premises give 0"),
            "the run refused although an alternative can be admitted": (
                launch, lambda w, r, e: (e.clear(), e.update(
                    {"admission": {"accepted": False, "error_code": "NIKA-1803"},
                     "observed": {"acp_prompts": 0, "api_inference_requests": 0,
                                  "cli_invocations": 0}})),
                "premises admit the selection"),
            "a route left at launch recorded as left in its session": (
                launch, lambda w, r, e: tried(e)[0].update(at="session"),
                "receipt.routes_tried: premises give"),
            "the routes tried left unstated": (
                launch, lambda w, r, e: e["receipt"].pop("routes_tried"),
                "states the routes it tried"),
            "the routes tried in another order": (
                launch, lambda w, r, e: tried(e).reverse(), "receipt.routes_tried"),
            "a launch option naming the alternative": (
                launch, lambda w, r, e: r.update(access="antigravity"),
                "premises refuse at admission (a launch option contradicts"),
            "the task's model asked of the alternative that names its own": (
                session, lambda w, r, e: e["receipt"].update(requested_model="openai/gpt-5.5"),
                "receipt.requested_model: premises give 'gemini/gemini-3-pro'"),
            "the selection's effort asked of the alternative": (
                session, lambda w, r, e: (w["run"].update(reasoning={"effort": "high"}),
                                          e["receipt"].update(requested_effort="high")),
                "receipt.requested_effort: premises give None"),
            "the alternative's own model dropped from the file": (
                session, lambda w, r, e: w["run"]["access"]["fallback"][0].pop("model"),
                "the session does not advertise the model"),
            "a seat's typed refusal after the prompt handed to the alternative": (
                quota, handed_over, "the run fails and names the failed task"),
            "the alternative prompted after a seat's typed refusal": (
                quota, lambda w, r, e: tried(e).append(
                    {"index": 1, "via": "antigravity", "protocol": "acp", "model": "gemini/gemini-3-pro",
                     "left": None, "at": None}), "receipt.routes_tried"),
            "the provider's words recorded as the class": (
                quota, lambda w, r, e: tried(e)[0].update(left="insufficient_quota",
                                                          at="first_request"),
                "a closed class at a closed moment"),
            "a refusal after an update handed to the alternative": (
                update, handed_over, "the run fails and names the failed task"),
            "a refusal after an update recorded as a refusal that hands over": (
                update, lambda w, r, e: tried(e)[0].update(left="quota", at="first_request"),
                "receipt.routes_tried: premises give"),
            "a timeout handed to the alternative": (
                timeout, handed_over, "the run fails and names the failed task"),
            "a timeout recorded with the session's code": (
                timeout, lambda w, r, e: e["tasks"]["summarize"].update(error_code=TASK_CODE),
                "fails with the canonical code NIKA-TIMEOUT-001"),
            "a route that never answers, with no clock on the task": (
                timeout, lambda w, r, e: w["tasks"]["summarize"].pop("timeout"),
                "needs the task's timeout"),
            "the alternative tried after the timeout": (
                timeout, lambda w, r, e: tried(e).append(
                    {"index": 1, "via": "antigravity", "protocol": "acp", "model": "gemini/gemini-3-pro",
                     "left": None, "at": None}), "receipt.routes_tried"),
            "a lost session handed to the alternative": (
                dies, handed_over, "the run fails and names the failed task"),
            "the rendered selection opened a second time as its alternative": (
                twice, lambda w, r, e: tried(e)[1].update(left="not_offered", at="session"),
                "receipt.routes_tried: premises give"),
            "the skip recorded as a refusal of its own": (
                twice, lambda w, r, e: tried(e)[1].update(left="not_offered", at="skipped"),
                "receipt.routes_tried: premises give"),
            "the launch value dropped, the default rendered": (
                twice, lambda w, r, e: r.pop("inputs"),
                "receipt.routes_tried: premises give [{'index': 0, 'via': 'antigravity'"),
            "the run admitted on no admissible route": (
                none, lambda w, r, e: (e.clear(), e.update(dict(served, observed={
                    "acp_prompts": 1, "api_inference_requests": 0, "cli_invocations": 0}))),
                "premises refuse at admission"),
        }
        for label, (base, change, witness) in mutations.items():
            with self.subTest(mutation=label):
                try:
                    found = self.findings(change, base)
                except ValueError as undecided:  # no verdict: the fixture itself is refused
                    found = [str(undecided)]
                self.assertTrue(any(witness in line for line in found),
                                f"{witness!r} not in {found}")
        with self.subTest(mutation="a list recorded for a task without one"):
            self.assertTrue(self.caught(lambda w, r, e: e["receipt"].update(routes_tried=[
                {"index": 0, "via": "codex", "protocol": "acp", "model": "openai/gpt-5.5", "left": None,
                 "at": None}])))

    def test_an_api_responder_is_recorded_verbatim(self):
        workflow, run, expected = load(HARNESS / "005-file-api-attested-responder-recorded")
        self.assertEqual(judge(workflow, run, expected), [])
        for label, claim in {"rewritten into the request": "openai/gpt-5.5",
                             "dropped although attested": None}.items():
            with self.subTest(mutation=label):
                lie = copy.deepcopy(expected)
                lie["receipt"]["responding_model"] = claim
                self.assertTrue(judge(workflow, run, lie))

    def test_a_dying_session_fails_on_the_same_route(self):
        def dies(w, r, e):
            r["access_routes"]["codex"]["acp"]["prompt"] = "session_dies"
            r["access_routes"]["codex"]["cli"] = {"available": True}
            r["access_routes"]["openai"] = {"api": {"configured": True}}
            e["workflow_state"] = "failure"
            e["tasks"] = {"summarize": {"status": "failure", "error_code": TASK_CODE}}
        self.assertEqual(judge(*self.mutated(dies)), [])
        with self.subTest(mutation="the engine's session number as the task's code"):
            self.assertTrue(self.caught(lambda w, r, e: (
                dies(w, r, e), e["tasks"]["summarize"].update(error_code="NIKA-1804"))))
        for label, reroute in {"re-routed to the API": {"api_inference_requests": 1},
                               "re-routed to the direct CLI": {"cli_invocations": 1},
                               "claimed success": None}.items():
            with self.subTest(mutation=label):
                def change(w, r, e, reroute=reroute):
                    dies(w, r, e)
                    if reroute is None:
                        e["workflow_state"] = "success"
                        e["tasks"] = {"summarize": {"status": "success"}}
                    else:
                        e["observed"].update(reroute)
                self.assertTrue(self.caught(change))

if __name__ == "__main__":
    unittest.main()
