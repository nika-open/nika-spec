# SPDX-License-Identifier: Apache-2.0
"""Independent static oracle for `infer.classify:` (02 §Classification).

The shape is closed: `options` (required · a mapping of 1 to 32 entries when `none` is offered,
the default, 2 to 32 under `none: false`, or one whole `${{ }}` expression), `none` (a literal boolean) and `min_confidence` (a
literal number, 0 < x <= 1). An option key matches the task-id pattern and is
never `none`, the key the engine reserves; a criterion is a non-empty string
and may interpolate. A key present with null is refused like a wrong type.

Beside `classify:`, `schema:` is refused (the classification is the answer's
shape) and a task-level `returns:` is NIKA-TYPE-003 (one contract, one
spelling). A decision model answers only a bounded question: named on an
`infer:` without `classify:` or on an `agent:`, or beside `temperature:`,
`thinking:` or `vision:`, it is NIKA-INFER-008. The reference catalog knows
the test provider's `mock/decision` and every model of `typesafe/`: a model
the catalog does not list takes its provider's interface when every model the
catalog lists for that provider shares one interface, so
`typesafe/jev-1.15.0` is a decision model too. A
model this oracle cannot read (a `${{ }}`) is judged at run. Options read through a whole bare
`${{ const.<name> }}` are judged here on the constant's value, with the code
the run gives a rendered value that breaks the law (NIKA-INFER-008); any
other expression is the run's.
"""

import re

from access_core import route_list

KEY = re.compile(r"[a-z][a-z0-9_]*")
NONE_KEY = "none"
MAX_OPTIONS = 32
FIELDS = ("options", "none", "min_confidence")
# The reference catalog's decision models: the interface is a catalog fact
# (02 §Decision models), and the test provider's decision model is the one
# every engine knows (stdlib/providers-v0.1.md §mock).
DECISION_MODELS = frozenset({"mock/decision"})
# Providers whose every model is a decision model (stdlib/providers-v0.1.md
# §typesafe): a model the catalog does not list takes its provider's interface
# when every model the catalog lists for that provider shares one interface
# (02 §Decision models).
DECISION_PROVIDERS = frozenset({"typesafe"})
# Fields that ask a decision model for what its choice interface cannot do.
DECISION_REFUSED = ("temperature", "thinking", "vision")
WHOLE_CONST = re.compile(r"\$\{\{\s*const\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def is_decision_model(model):
    """A model the reference catalog knows answers through the decision interface."""
    if not isinstance(model, str) or "${{" in model:
        return False
    provider, sep, name = model.partition("/")
    return model in DECISION_MODELS or (bool(sep) and bool(name)
                                        and provider in DECISION_PROVIDERS)


def _expression(value):
    return isinstance(value, str) and "${{" in value


def _whole_expression(value):
    """One `${{ }}` island and nothing around it: the form that renders to a mapping.

    It begins with `${{`, ends with `}}` and holds no `}}` before its end, a
    CEL string included: the line the schema pattern draws, drawn the same way
    (`${{ a }} ${{ b }}` is two islands, `${{ "}}" }}` closes early)."""
    return (isinstance(value, str) and value.startswith("${{") and value.endswith("}}")
            and value.find("}}") == len(value) - 2)


def options_findings(options, offers_none=True):
    """The options law over a value · a literal mapping or a rendered one.

    One option is a question when `none` is offered (« is this X? »); under
    `none: false` a classification needs two.

    Templated criteria are left to the run (they render per call); their
    literal siblings are still judged. Returns detail strings."""
    if not isinstance(options, dict):
        return ["classify.options: must be a mapping of option key to criterion"]
    errors = []
    least = 1 if offers_none else 2
    if not least <= len(options) <= MAX_OPTIONS:
        count = f"{len(options)} entr{'y' if len(options) == 1 else 'ies'}"
        why = ("with none offered" if offers_none
               else "under none: false, where one option asks no question")
        errors.append(f"classify.options: holds {count} · a classification offers "
                      f"{least} to {MAX_OPTIONS} {why}")
    for key, criterion in options.items():
        if not isinstance(key, str) or not KEY.fullmatch(key):
            errors.append(f"classify.options.{key}: an option key matches "
                          "^[a-z][a-z0-9_]*$ (the task-id pattern)")
        elif key == NONE_KEY:
            errors.append("classify.options.none: `none` is the key the engine reserves "
                          "for « none of the options fits » · use none: true")
        if not isinstance(criterion, str) or not criterion:
            errors.append(f"classify.options.{key}: a criterion is a non-empty string")
    return errors


def findings(classify):
    """The closed shape of `classify:` · (code, detail) pairs, literal parts only."""
    if not isinstance(classify, dict):
        return [("NIKA-PARSE-019", "classify: must be a mapping { options, none?, "
                                   "min_confidence? }")]
    out = []
    for key in classify:
        if key not in FIELDS:
            out.append(("NIKA-PARSE-005", f"classify.{key}: unknown field · the shape is "
                                          "closed: options · none · min_confidence"))
    if "options" not in classify:
        out.append(("NIKA-PARSE-019", "classify.options: required"))
    else:
        options = classify["options"]
        if isinstance(options, str):
            if not _whole_expression(options):
                out.append(("NIKA-PARSE-019", "classify.options: a string must be one whole "
                                              "${{ }} expression that renders to a mapping"))
        else:
            out.extend(("NIKA-PARSE-019", detail)
                       for detail in options_findings(options, offers_none(classify)))
    if "none" in classify and type(classify["none"]) is not bool:
        out.append(("NIKA-PARSE-019", "classify.none: a literal boolean (default true)"))
    if "min_confidence" in classify:
        floor = classify["min_confidence"]
        if type(floor) not in (int, float) or not 0 < floor <= 1:
            out.append(("NIKA-PARSE-019", "classify.min_confidence: a literal number, "
                                          "0 < x <= 1"))
    return out


def offers_none(classify):
    """`none` is offered unless the task writes the literal `none: false`."""
    return classify.get("none") is not False


def offered_keys(classify):
    """The offered keys in code-point order, `none` last when offered · None when
    the options are not a literal mapping (they render at run)."""
    if not isinstance(classify, dict) or not isinstance(classify.get("options"), dict):
        return None
    keys = sorted(k for k in classify["options"] if isinstance(k, str))
    if offers_none(classify):
        keys.append(NONE_KEY)
    return keys


def output_schema(classify):
    """The closed shape `.output` holds (02 §Classification · 04 §Static binding
    validation): `probabilities` lists the offered keys when they are literal."""
    keys = offered_keys(classify)
    probabilities = {"type": ["object", "null"]}
    if keys is not None:
        probabilities.update({"additionalProperties": False,
                              "properties": {k: {"type": "number"} for k in keys}})
    return {"type": "object", "additionalProperties": False,
            "properties": {"choice": {"type": "string"},
                           "probabilities": probabilities,
                           "confidence": {"type": ["number", "null"]}}}


def answer_schema(classify):
    """The closed JSON Schema a generative model is asked with · None when the
    options render at run."""
    keys = offered_keys(classify)
    if keys is None:
        return None
    return {"type": "object", "additionalProperties": False, "required": ["choice"],
            "properties": {"choice": {"type": "string", "enum": keys}}}


def _const_value(doc, name):
    consts = doc.get("const")
    if not isinstance(consts, dict) or name not in consts:
        return None, False
    value = consts[name]
    if isinstance(value, dict) and set(value) == {"type", "value"}:
        value = value["value"]
    return value, True


def _err(code, detail):
    namespace = "-".join(code.split("-")[:2])
    return {"code": code, "namespace": namespace, "category": "validation_error",
            "detail": detail}


def _models(doc, body, verb):
    """Each model the task can be served with, with the field that names it: its own (or the
    workflow's), then each alternative of its route's `fallback:` list (01 §run), once each."""
    seen = []
    for index, (_, model, _) in enumerate(route_list(doc, body)):
        if model not in [m for m, _ in seen]:
            seen.append((model, f"{verb}.model" if index == 0
                         else f"the model of its fallback[{index - 1}] alternative"))
    return seen


def classify_errors(doc):
    """Every classification law the check can judge, over one workflow. A route of a
    `fallback:` list is judged as if it were the selection: each model it names is."""
    if not isinstance(doc, dict):
        return []
    tasks = doc.get("tasks")
    if not isinstance(tasks, dict):
        return []
    errs = []
    for tid, task in tasks.items():
        if not isinstance(task, dict):
            continue
        where = f"task '{tid}'"
        agent = task.get("agent")
        if isinstance(agent, dict):
            for model, field in _models(doc, agent, "agent"):
                if is_decision_model(model):
                    errs.append(_err("NIKA-INFER-008",
                                     f"{where} · {field} {model} is a decision model · it "
                                     "answers a bounded choice, never an agent loop · ask it "
                                     "from an infer: with classify: (02 §Decision models)"))
        body = task.get("infer")
        if not isinstance(body, dict):
            continue
        models = _models(doc, body, "infer")
        if "classify" not in body:
            for model, field in models:
                if is_decision_model(model):
                    errs.append(_err("NIKA-INFER-008",
                                     f"{where} · {field} {model} is a decision model · it "
                                     "answers only a bounded question · add classify: with "
                                     "the options it chooses among (02 §Classification)"))
            continue
        classify = body["classify"]
        errs.extend(_err(code, f"{where} · {detail}") for code, detail in findings(classify))
        if "schema" in body:
            errs.append(_err("NIKA-PARSE-019",
                             f"{where} · infer.classify: and infer.schema: both shape the "
                             "answer · keep one (02 §Classification)"))
        if "returns" in task:
            errs.append(_err("NIKA-TYPE-003",
                             f"tasks.{tid} · returns: and infer.classify: are two spellings "
                             "of one contract · the classification is the output's shape"))
        for model, _ in models:
            if not is_decision_model(model):
                continue
            for field in DECISION_REFUSED:
                if field in body:
                    errs.append(_err("NIKA-INFER-008",
                                     f"{where} · infer.{field}: asks the decision model "
                                     f"{model} for what its choice interface cannot do · "
                                     "drop it, or ask a generative model "
                                     "(02 §Decision models)"))
        options = classify.get("options") if isinstance(classify, dict) else None
        match = WHOLE_CONST.fullmatch(options) if isinstance(options, str) else None
        if match:
            value, declared = _const_value(doc, match.group(1))
            if declared:
                errs.extend(_err("NIKA-INFER-008",
                                 f"{where} · const.{match.group(1)} as {detail}")
                            for detail in options_findings(value, offers_none(classify)))
    return errs
