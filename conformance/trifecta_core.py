# SPDX-License-Identifier: Apache-2.0
"""NEP-0002 · the lethal-trifecta lane (`NIKA-SEC-009`) — the reference judge.

Three legs, read off the DECLARED boundary and the task graph
(NEP-0002 §Specification · v2.0 realized-flow):

- ① private-data · `permits.fs.read` is non-empty, a closed workflow's
  entries for its own state folder excepted (10 §The state folder).
- ② untrusted ingress · the grant admits an ingress channel — the
  `tools:` grant covers an ingress-capable tool (`nika:fetch` by name or
  glob · any `mcp:*` server) OR `permits.exec` is enabled (v2.2 · F2
  2026-07-30: a subprocess is a trust boundary — it imports content the
  workflow did not author, so the exec permit arms leg ② exactly like a
  fetch grant) — AND the graph REALIZES a source: a fetch invoked · an
  `mcp:*` invoked (server content is untrusted by construction ·
  fail-closed) · an `agent:` whose whitelist admits ingress · an `exec:`
  (v2.2 — its stdout is untrusted by construction, judged like
  `nika:fetch`; until then the SAME flow drew `NIKA-SEC-009` over the
  native fetch and a ✔ over `exec curl`, a perverse incentive to leave
  the native path). Content propagates through `with:` bindings,
  `for_each` items, `tasks.*.output` reads and `on_error.recover` reads;
  `infer:`/`agent:` outputs CARRY it when their prompt sees it (the
  integrity direction — the verbatim-echo carve-out is confidentiality-
  only and does not apply); an `exec:` is ALSO tainted when a tainted
  data ancestor feeds it OR a tainted WRITER ran earlier under a declared
  `fs.read` (the file-mediated channel a static argv scan cannot see); an
  `agent:` whose OWN whitelist admits ingress and egress, and that holds
  a private read of its own (a `PRIVATE_READ_BUILTINS` tool in that
  whitelist, or a `source: file` entry in its `vision:`), is tainted by
  itself — one loop reads both into one context and can send both out,
  so it is its own source and its own sink.
- ③ external egress · `permits.net.http` non-empty, OR a declared
  `fs.write` glob escapes the workspace (absolute · `~` · a preserved
  leading `..` after lexical normalization), OR `permits.exec` enabled.

When ①∧②∧③ hold, every egress-capable task the untrusted content
REACHES must be dominated by a blocking human gate — an
`invoke: nika:prompt` carrying NO `default:` arg (a default answers
without a human). Dominance, not ancestry: a gate a sibling branch
bypasses mitigates nothing. One violation per ungated tainted egress
task, in declaration order, the message opening with the NEP's verbatim
« lethal trifecta complete · human gate required » and naming which
disjunct satisfied leg ③ (NEP-0002 v2.1 §over-approximation posture:
the finding names its approximation instead of hiding it).

The lane is gated on a DECLARED `permits:` block and an analyzable
graph — an unknown `after:`/`tasks.*` id or a cycle yields NO claim
(skipped, never wrong). This is an independent implementation of the
same law the engine checks — zero shared code, per the two-oracle
doctrine of `scripts/oracle-differential.py`.

Granularity (effect-field level, the corpus-proven grain): taint
reaches a task only through the fields of its VERB block — a `with:`
binding that only a `when:` gate reads taints nothing (« a gate
decides, it does not transmit » · the config-drift-sentinel pattern:
the alert carries the FACT, never the payload), and `on_error.recover`
reads taint the task's OUTPUT (the substitution), never its effect. A
`recover:` that reads the TEXT of the error it repairs (`error.message` ·
`error.details` · the whole `error` · 10 §An error's text is untrusted)
taints that output by itself, whatever the verb: the text may be a server's,
a tool's or a model's. The same text is untrusted through every other door:
`tasks.*.error`, the records a `group` fold holds, the rows of a fan, and the
`outputs:` of a child, judged by this same sweep over the child. `error.code`, `error.category` and `error.transient`
are the engine's own words and taint nothing. The rows of a fan
(`tasks.*.items`) keep each member's own label: the item's is its
collection's, the output's the task's, the error's its text's. It is content, not a fourth
ingress channel: leg ② is armed by the grants and verbs above alone.
"""
from __future__ import annotations

import posixpath
import re

from recovered_core import fans, parses, paths, reads_error_text, record_reads

EXPR_BODY = re.compile(r"\$\{\{(.*?)\}\}", re.S)
TASK_REF = re.compile(r"\btasks\.([a-z][a-z0-9_]*)")
WITH_REF = re.compile(r"\bwith\.([a-z][a-z0-9_]*)")
ITEM_REF = re.compile(r"\bitem\b")

# The egress-capable builtins — a builtin that can realize a net or
# fs-WRITE effect (NEP-0002 leg ③'s sink side). Derived by hand from the
# ONE effect table, and PARTITIONED against the registry: together with
# EXTERNAL_READ_ONLY below this set must equal the `external` capability
# class of `canon/builtins.yaml` (13 rows), which the selftest asserts —
# an unclassified external builtin FAILS the completeness law instead of silently
# under-reporting. That ratchet exists because a hardcoded subset was
# exactly the defect measured 2026-07-29: with the four media writers
# missing, a chart-sink trifecta read GREEN here while the engine
# refused it (the corpus never happened to complete that shape, so
# 49/49 agreement had proven nothing about it).
EGRESS_BUILTINS = {
    "nika:fetch",           # net
    "nika:notify",          # net (webhook) · egress-capable unconditionally
    "nika:write",           # fs write
    "nika:edit",            # fs write
    "nika:remove_file",     # fs write · removal is a write effect
    "nika:chart",           # fs write · the `out:` artifact (+ vega sibling)
    "nika:image_compose",   # fs write · the `out:` artifact (its inputs are reads)
    "nika:image_fx",        # fs write · the `out:` artifact
    "nika:image_generate",  # fs write · assets land in `output_dir:` (recursive)
    "nika:tts_generate",    # fs write · same shape as image_generate
}
# External but read-only — they touch the filesystem WITHOUT writing, so
# they are ①'s domain (private data), never ③'s (egress).
EXTERNAL_READ_ONLY = {"nika:read", "nika:grep", "nika:glob"}
# The builtins whose effect READS a file (the effect table's read half:
# `nika:edit` reads the bytes it rewrites). An `agent:` whose own whitelist
# admits one, an ingress and an egress holds the three legs by itself.
# An undeclared `mcp:*` server is not a private read here.
PRIVATE_READ_BUILTINS = EXTERNAL_READ_ONLY | {"nika:edit"}
# The filesystem WRITERS among the egress set — the first half of the
# exec-opacity channel (a tainted writer earlier in run order + a
# declared `fs.read` taints a later `exec:`). Net-only tools cannot
# stage a file for a subsequent exec to read.
FS_WRITERS = EGRESS_BUILTINS - {"nika:fetch", "nika:notify"}
INGRESS_BUILTIN = "nika:fetch"
GATE_TOOL = "nika:prompt"
VERBS = ("infer", "exec", "invoke", "agent")
_ROOT = -1


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _refs(value, groups=None) -> list[str]:
    """`tasks.<id>` ids inside `${{ }}` expressions · first-seen order · then the
    members of each `group.<name>` fold, one edge per member (03 §group)."""
    out: list[str] = []
    for s in _strings(value):
        for body in EXPR_BODY.findall(s):
            named = [path[0] for path in paths(body, "tasks") if path and isinstance(path[0], str)]
            folded = [m for path in paths(body, "group") if path and isinstance(path[0], str)
                      for m in (groups or {}).get(path[0], [])]
            for r in TASK_REF.findall(body) + named + folded:
                if r not in out:
                    out.append(r)
    return out


def _typed_refs(value, fan_ids=()) -> list[tuple[str, str]]:
    """(what, name) of everything a value reads inside `${{ }}` · in order: a record's
    `output`, a `with` binding, the loop's `item`, then what a read carries beside the
    output (`row item` · the text of an error, whichever door it comes through)."""
    out: list[tuple[str, str]] = []
    for s in _strings(value):
        for body in EXPR_BODY.findall(s):
            if not parses(body):  # its reads cannot be told apart: each task read is whole
                out.extend(("output", r) for r in TASK_REF.findall(body))
            if parses(body):  # `with.x` and `with['x']` name x · a bare or computed `with`, any
                out.extend(("with", path[0] if path and isinstance(path[0], str) else "*")
                           for path in paths(body, "with"))
            else:
                out.extend(("with", r) for r in WITH_REF.findall(body))
            if ITEM_REF.search(body):
                out.append(("item", ""))
            out.extend(("row item" if what == "item" else what, name)
                       for what, name in record_reads(body, fan_ids))
    return out


def _after_ids(task: dict) -> list[str]:
    after = task.get("after")
    if isinstance(after, dict):
        return [k for k in after if isinstance(k, str)]
    if isinstance(after, list):
        return [k for k in after if isinstance(k, str)]
    if isinstance(after, str):
        return [after]
    return []


def _write_glob_escapes(glob: str) -> bool:
    """Leg ③'s write variant: absolute · home-anchored · a leading `..`
    preserved by lexical normalization (a relative escape stays visible)."""
    if glob.startswith(("/", "~")):
        return True
    return posixpath.normpath(glob).startswith("..")


def _grant_admits_ingress(grant) -> bool:
    """A `tools:` grant admits untrusted ingress when one of the ids its
    glob can match is `nika:fetch` or an `mcp:` tool (server-provided
    content is untrusted by construction), wherever its stars sit
    (`mcp:files/*` · `*:*/*` · `m*:x/*`). The bare `*` admits every tool;
    a negated entry admits nothing."""
    if not isinstance(grant, str) or grant.startswith("!"):
        return False
    return (grant == "*" or bool(_alive_after(grant, "mcp:"))
            or bool(_glob_regex(grant).fullmatch(INGRESS_BUILTIN)))


def _glob_tokens(pattern: str) -> list[str]:
    """Spec 02 §Tool whitelist · `**` (any run) · `*` (any run without `/`
    or `:`) · one literal character per other token."""
    toks: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            toks.append("**")
            i += 2
        else:
            toks.append(pattern[i])
            i += 1
    return toks


def _glob_regex(pattern: str):
    parts = []
    for t in _glob_tokens(pattern):
        parts.append(".*" if t == "**" else "[^/:]*" if t == "*" else re.escape(t))
    return re.compile("".join(parts), re.S)


def _whitelist_rules(tools) -> list[tuple[bool, str]]:
    """The list as ordered (negated, pattern) rules · non-strings dropped."""
    if not isinstance(tools, list):
        return []
    return [(g.startswith("!"), g[1:] if g.startswith("!") else g)
            for g in tools if isinstance(g, str)]


def whitelist_admits_id(tools, tool_id: str) -> bool:
    """Spec 02: every rule in order, the LAST match decides, `!` negates,
    nothing matched = denied. A bare `*` admits no namespaced id."""
    verdict = False
    for negated, pattern in _whitelist_rules(tools):
        if _glob_regex(pattern).fullmatch(tool_id):
            verdict = not negated
    return verdict


def _alive_after(pattern: str, prefix: str) -> list[list[str]]:
    """The pattern tails still alive once `prefix` is read (a star may stay
    or step past itself) · empty when no `prefix…` string can match."""
    toks = _glob_tokens(pattern)

    def close(states: set[int]) -> set[int]:
        todo, seen = list(states), set(states)
        while todo:
            i = todo.pop()
            if i < len(toks) and toks[i] in ("*", "**") and i + 1 not in seen:
                seen.add(i + 1)
                todo.append(i + 1)
        return seen

    states = close({0})
    for c in prefix:
        nxt = set()
        for i in states:
            if i >= len(toks):
                continue
            t = toks[i]
            if t == "**" or (t == "*" and c not in "/:"):
                nxt.add(i)
            elif t == c:
                nxt.add(i + 1)
        states = close(nxt)
    return [toks[i:] for i in sorted(states)]


def whitelist_may_admit_mcp(tools) -> bool:
    """The list may admit SOME `mcp:` tool (its servers name them, so they
    cannot be listed here): a positive rule can match an `mcp:…` id and no
    later negation matches every one (only `**` left once `mcp:` is read).
    Fail-closed: narrower negations are not summed."""
    rules = _whitelist_rules(tools)
    for i, (negated, pattern) in enumerate(rules):
        if negated or not _alive_after(pattern, "mcp:"):
            continue
        if not any(n and any(tail and all(t == "**" for t in tail)
                             for tail in _alive_after(p, "mcp:"))
                   for n, p in rules[i + 1:]):
            return True
    return False


def _whitelist_admits(tools, targets: set[str], mcp: bool = True) -> bool:
    """An agent whitelist admits any of `targets` (read with the spec 02
    matcher, last match winning) or, when `mcp`, may admit some `mcp:`
    tool (fail-closed: its effects are server-side)."""
    return (any(whitelist_admits_id(tools, t) for t in sorted(targets))
            or (mcp and whitelist_may_admit_mcp(tools)))


def vision_names_file(action) -> bool:
    """An agent's `vision:` holds a `source: file` entry, whatever its path
    form (02 §Reference images): the engine reads the file and puts its
    bytes in the agent's context before the first prompt, so the entry is a
    private read of the agent's own, as a read tool in its whitelist is. A
    `source: url` entry is never one: the engine reads no file for it."""
    vision = action.get("vision") if isinstance(action, dict) else None
    return isinstance(vision, list) and any(
        isinstance(e, dict) and e.get("source") == "file" for e in vision)


def draws_images(action) -> bool:
    """An agent declares `images.draw` (02 §Harness images): each reference a
    draw call names is a file the agent picks, which the engine reads and
    sends to the image model, so the draw is a private read of the agent's
    own, as a `source: file` entry of `vision:` is."""
    images = action.get("images") if isinstance(action, dict) else None
    return isinstance(images, dict) and isinstance(images.get("draw"), dict)


def agent_private_read(task: dict) -> str | None:
    """Where an `agent:` gets a private read of its own: "whitelist" (a
    `PRIVATE_READ_BUILTINS` tool it admits), "vision" (a `source: file`
    entry in its `vision:`, whatever its path form), "draw" (an
    `images.draw`, whose references the agent picks), or None. The tools an
    application on a seat brings of its own (a shell, a web search) are not
    read here: the ruling on them is owed (spec 10)."""
    action = task.get("agent") if isinstance(task, dict) else None
    tools = action.get("tools") if isinstance(action, dict) else None
    if _whitelist_admits(tools, PRIVATE_READ_BUILTINS, mcp=False):
        return "whitelist"
    if vision_names_file(action):
        return "vision"
    if draws_images(action):
        return "draw"
    return None


def agent_holds_three_legs(task: dict) -> bool:
    """An `agent:` whose own whitelist admits ingress and egress, and that
    holds a private read of its own (`agent_private_read`): one loop reads
    private data and untrusted content into one context and can send both
    out, so its effect is tainted by itself (its own source and its own
    sink)."""
    action = task.get("agent") if isinstance(task, dict) else None
    tools = action.get("tools") if isinstance(action, dict) else None
    return (_whitelist_admits(tools, {INGRESS_BUILTIN})
            and _whitelist_admits(tools, EGRESS_BUILTINS)
            and agent_private_read(task) is not None)


def _verb_of(task: dict):
    for v in VERBS:
        if v in task:
            return v, task.get(v)
    return None, None


def _invoke_tool(action):
    if isinstance(action, dict):
        t = action.get("tool")
        if isinstance(t, str):
            return t
    return None


def _classify(task: dict):
    """(verb, action, ingress_source, egress_capable, human_gate, writer).

    Egress-capable = `exec:` · `invoke:` of a net or fs-write builtin ·
    `mcp:*` (server-side effects · fail-closed) · an `agent:` whose
    whitelist admits an egress-effecting tool. `infer:` is not egress; a
    child `workflow:` call is spec 14's (`NIKA-COMP-002`), never judged
    here. Writer = a task capable of writing the filesystem (an fs-write
    builtin or an `exec:`) — the exec-opacity channel's first half.
    """
    verb, action = _verb_of(task)
    ingress = egress = gate = writer = False
    if verb == "exec":
        # v2.2 (F2 · 2026-07-30): the subprocess's stdout is untrusted by
        # construction — born-ingress like `nika:fetch`, plus egress and
        # the writer half of the file channel as before.
        ingress = True
        egress = True
        writer = True
    elif verb == "agent":
        tools = action.get("tools") if isinstance(action, dict) else None
        ingress = _whitelist_admits(tools, {INGRESS_BUILTIN})
        egress = _whitelist_admits(tools, EGRESS_BUILTINS)
    elif verb == "invoke":
        tool = _invoke_tool(action)
        if tool is None:
            pass  # `invoke: workflow:` — the composition chapter owns it
        elif tool.startswith("mcp:"):
            ingress = True
            egress = True
        else:
            ingress = tool == INGRESS_BUILTIN
            egress = tool in EGRESS_BUILTINS
            writer = tool in FS_WRITERS
            if tool == GATE_TOOL:
                args = action.get("args") if isinstance(action, dict) else None
                gate = not (isinstance(args, dict) and "default" in args)
    return verb, action, ingress, egress, gate, writer


# ── the credited gate (10 §The credited gate) ──
# A confirm counts by its position. A `choice` or `input` gate answers with
# text, so it counts in front of an egress task only where that task tests
# the answer; a gate of any mode with `on_error:` or `for_each:` counts in
# front of none (a recovery or a list of answers is nobody's answer).


def _text_gate(task: dict):
    """(choices, is_input) for a `choice`/`input` prompt, None for a
    confirm (`mode:` absent or the literal `confirm`). A `mode:` that names
    no literal mode reads as a choice; `choices` is None unless it is a
    literal list of strings."""
    args = task["invoke"].get("args") if isinstance(task.get("invoke"), dict) else None
    mode = args.get("mode") if isinstance(args, dict) else None
    if mode is None or mode == "confirm":
        return None
    raw = args.get("choices")
    choices = (raw if isinstance(raw, list)
               and all(isinstance(c, str) and "${{" not in c for c in raw) else None)
    return choices, mode == "input"


def _answer_keys(task: dict, carriers: set[str]) -> dict[str, bool]:
    """The task's `with:` keys that bind exactly `${{ tasks.<c>.output }}`
    (→ True: the whole answer) or a field of it (→ False) for a carrier c."""
    keys: dict[str, bool] = {}
    w = task.get("with")
    for key, value in (w.items() if isinstance(w, dict) else ()):
        m = isinstance(value, str) and re.fullmatch(
            r"\s*\$\{\{\s*tasks\.([a-z][a-z0-9_]*)\.output((?:\.[A-Za-z_][A-Za-z0-9_]*)*)"
            r"\s*\}\}\s*", value)
        if m and m.group(1) in carriers:
            keys[key] = not m.group(2)
    return keys


def _key_reads(tree, keys) -> list[bool]:
    """Each read of a `with.<key>` in the guard tree, as whether that read
    is only a `null` comparison of the binding itself."""
    from deep_static import _consent_ref_path

    def is_key(node) -> bool:
        path = _consent_ref_path(node)
        return bool(path) and path[0] == "with" and len(path) >= 2 and path[1] in keys

    reads: list[bool] = []

    def walk(node, null_side: bool = False) -> None:
        if not isinstance(node, tuple) or not node:
            return
        if node[0] in ("ref", "member", "index") and is_key(node):
            reads.append(null_side and len(_consent_ref_path(node)) == 2)
            return
        if node[0] == "rel" and node[1] in ("==", "!="):
            nulls = [side == ("lit", None) for side in node[2:4]]
            walk(node[2], nulls[1])
            walk(node[3], nulls[0])
            return
        for child in node[1:]:
            if isinstance(child, list):
                for item in child:
                    walk(item)
            else:
                walk(child)

    walk(tree)
    return reads


def _guard_islands(when: str) -> list[str] | None:
    """The `${{ }}` bodies of a guard, read as `nika check` reads them: a
    `\\${{` is literal text, and a `}}` inside a quoted string (`'…'` or
    `"…"`, a `\\` escaping the next character) does not close an island.
    None when an island never closes."""
    bodies: list[str] = []
    i = 0
    while (start := when.find("${{", i)) != -1:
        if start > 0 and when[start - 1] == "\\":
            i = start + 3
            continue
        j, quote = start + 3, None
        while j < len(when):
            c = when[j]
            if quote:
                if c == "\\":
                    j += 2
                    continue
                if c == quote:
                    quote = None
            elif c in "'\"":
                quote = c
            elif when.startswith("}}", j):
                break
            j += 1
        else:
            return None
        bodies.append(when[start + 3:j])
        i = j + 2
    return bodies


def _guard_tests(task: dict, keys: dict[str, bool], answers) -> bool:
    """The task's own `when:` tests the answer its `keys` carry. With the
    listed `answers`, it reads a key and some answer substituted (for a
    whole-answer key) does not prove the guard true. With none (an input, a
    choice list that is not literal, a derived stage), it reads a key, the
    read is not only a `null` comparison of the binding, and the guard is
    not proven true with nothing substituted."""
    when = task.get("when")
    if not keys or not isinstance(when, str):
        return False
    bodies = _guard_islands(when)
    if bodies is None or len(bodies) != 1:
        return False
    from deep_static import (_CONSENT_UNKNOWN, CelError, _ConsentParser,
                             _consent_eval, _tokenize)
    try:
        tree = _ConsentParser(_tokenize(bodies[0].strip())).parse()
    except (CelError, RecursionError):
        # A guard the check cannot read credits nothing (fail-closed, as at
        # `nika check`): naming the answer somewhere in it is no test of it.
        return False
    reads = _key_reads(tree, keys)
    if not reads or (answers is None and all(reads)):
        return False
    for answer in (answers if answers is not None else [None]):
        env = {k: (answer if whole and answer is not None else _CONSENT_UNKNOWN)
               for k, whole in keys.items()}
        if _consent_eval(tree, "", env) is not True:
            return True
    return False


def _jq_stages(order, gate_id: str) -> set[str]:
    """The `nika:jq` tasks whose `with:` binds the gate's answer, directly or
    through further such tasks (no `on_error:`, no `for_each:`)."""
    derived: set[str] = set()
    while True:
        grown = {tid for tid, t in order
                 if tid not in derived and _invoke_tool(t.get("invoke")) == "nika:jq"
                 and "on_error" not in t and "for_each" not in t
                 and _answer_keys(t, {gate_id} | derived)}
        if not grown:
            return derived
        derived |= grown


_CONST_OR_SECRET = re.compile(r"(?:const|secrets)\.[A-Za-z_][A-Za-z0-9_]*")


def _sends_only_answer(task: dict, gate_id: str) -> bool:
    """An `invoke:` of a `nika:` tool (no `for_each:`) whose `with:` binds
    the typed answer and reads nothing else than `const.*`/`secrets.*`, and
    whose `args:` and `when:` templates read only those keys, `const.*` and
    `secrets.*`: what it sends is what the person typed."""
    tool = _invoke_tool(task.get("invoke"))
    if not (isinstance(tool, str) and tool.startswith("nika:")) or "for_each" in task:
        return False
    keys = _answer_keys(task, {gate_id})
    if not keys:
        return False
    w = task.get("with") if isinstance(task.get("with"), dict) else {}
    for key, value in w.items():
        if key in keys:
            continue
        for body in EXPR_BODY.findall(value) if isinstance(value, str) else ["?"]:
            if _CONST_OR_SECRET.sub("", body).strip():
                return False
    allowed = "|".join(re.escape(k) for k in keys)
    for body in EXPR_BODY.findall(" ".join(_strings([task["invoke"].get("args"),
                                                     task.get("when")]))):
        rest = _CONST_OR_SECRET.sub("", re.sub(rf"\bwith\.(?:{allowed})\b", "", body))
        if re.search(r"[A-Za-z_]", re.sub(r"'[^']*'|\"[^\"]*\"", "", rest)):
            return False
    return True


def _credited(order, g: int, sink: int) -> bool:
    """Whether the blocking gate `g` is credited in front of `sink`."""
    gate_id, gate = order[g]
    if "on_error" in gate or "for_each" in gate:
        return False
    text = _text_gate(gate)
    if text is None:
        return True
    choices, is_input = text
    task = order[sink][1]
    if _guard_tests(task, _answer_keys(task, {gate_id}), choices):
        return True
    stages = _jq_stages(order, gate_id)
    if stages and _guard_tests(task, _answer_keys(task, stages), None):
        return True
    return is_input and _sends_only_answer(task, gate_id)


def private_read_grants(doc: dict, read: list) -> list:
    """Leg ①'s `fs.read` grants. In a closed workflow its own state-folder
    entries are no private read: a closed run holds nothing private to write
    there (10 §The state folder · 05 NIKA-SEC-009). Everywhere else every
    entry counts, the state folder's included."""
    from deep_static import own_state_entry, state_folder_closed
    if not state_folder_closed(doc):
        return read
    return [g for g in read if not own_state_entry(g, doc.get("nika"))]


def _graph(doc) -> dict | None:
    """The projected rows and the derived graph (control AND data edges) in run order,
    or None when the document is not analyzable: a claim is skipped, never wrong."""
    tasks_map = doc.get("tasks") if isinstance(doc, dict) else None
    if not isinstance(tasks_map, dict) or not tasks_map:
        return None
    order = [(k, v) for k, v in tasks_map.items()
             if isinstance(k, str) and isinstance(v, dict)]
    if len(order) != len(tasks_map):
        return None  # unanalyzable task shapes
    idx = {tid: i for i, (tid, _) in enumerate(order)}
    groups: dict[str, list[str]] = {}
    for tid, task in order:
        if isinstance(task.get("group"), str):
            groups.setdefault(task["group"], []).append(tid)
    rows, parents = [], []
    for _, task in order:
        rows.append(_classify(task))
        refs = _refs([task.get("with"), rows[-1][1], task.get("for_each"),
                      task.get("on_error"), task.get("when")], groups) + _after_ids(task)
        if any(r not in idx for r in refs):
            return None  # unknown id
        parents.append({idx[r] for r in refs})

    # ── Kahn waves (a cycle → no order) ──
    n = len(order)
    indeg = [len(ps) for ps in parents]
    children: list[list[int]] = [[] for _ in range(n)]
    for i in range(n):
        for p in parents[i]:
            children[p].append(i)
    waves: list[list[int]] = []
    frontier = sorted(i for i in range(n) if indeg[i] == 0)
    seen = 0
    while frontier:
        waves.append(frontier)
        seen += len(frontier)
        nxt: set[int] = set()
        for i in frontier:
            for c in children[i]:
                indeg[c] -= 1
                if indeg[c] == 0:
                    nxt.add(c)
        frontier = sorted(nxt)
    if seen != n:
        return None
    verbs, actions, ingress, egress, gates, writers = (list(column) for column in zip(*rows, strict=True))
    return {"order": order, "idx": idx, "groups": groups, "waves": waves, "parents": parents,
            "verbs": verbs, "actions": actions, "ingress": ingress, "egress": egress,
            "gates": gates, "writers": writers, "fans": fans(doc)}


def _calls_child(task: dict) -> bool:
    return isinstance(task.get("invoke"), dict) and "workflow" in task["invoke"]


def _composed_child(task: dict, base_dir, above: tuple):
    """(the child as it is composed, its graph, its path) for a call, or None. The
    child is judged as it is composed, its project files read in (02). A child the
    check cannot read is another law's (NIKA-COMP-001), as a call cycle is."""
    if not _calls_child(task):
        return None
    from composition_core import _load_child, _workflow_target
    target, _ = _workflow_target(task)
    child, path = _load_child(base_dir, target) if target else (None, None)
    if path is None or path in above:
        return None
    from deep_static import compose_project_files
    child = compose_project_files(child, path.parent)[0]
    graph = _graph(child)
    return None if graph is None else (child, graph, path)


def _call_holds_ingress(task: dict, base_dir, above: tuple = ()) -> bool:
    """The child this task calls realizes an ingress, itself or through a call of its
    own (05 NIKA-SEC-009 leg ②): the closure is the call's."""
    found = _composed_child(task, base_dir, above)
    if found is None:
        return False
    _, graph, path = found
    return any(graph["ingress"]) or any(
        _call_holds_ingress(each, path.parent, (*above, path)) for _, each in graph["order"])


def _call_carries(task: dict, base_dir, above: tuple) -> bool:
    """The `outputs:` of the child this task calls carry untrusted content: what the
    child's own tasks bring in, or the text of an error one of them met (14 · 10).
    A child the check cannot read lets its arguments flow through the call as any
    task's do."""
    found = _composed_child(task, base_dir, above)
    if found is None:
        return False
    child, graph, path = found
    flow = _content(graph, True, path.parent, (*above, path))
    outputs = child.get("outputs")
    values = [entry.get("value") if isinstance(entry, dict) else entry
              for entry in (outputs.values() if isinstance(outputs, dict) else [])]
    return _first(flow["origin_of"], values, graph["fans"], {}, None) is not None


def _first(origin_of, value, fan_ids, with_src, item_src) -> str | None:
    """The origin of the first untrusted thing a value reads."""
    return next((o for what, name in _typed_refs(value, fan_ids)
                 if (o := origin_of(what, name, with_src, item_src)) is not None), None)


def _content(graph: dict, reads_files: bool, base_dir=None, above: tuple = ()) -> dict:
    """The content-taint sweep (effect-field grain · least fixpoint).

    Taint reaches a task's EFFECT only through its verb block's fields: `with.K`
    resolves to that binding's own source, `item` to the `for_each` source. A
    `when:` read DECIDES, it does not transmit (a binding only a gate reads taints
    nothing — the config-drift-sentinel pattern: the alert carries the fact, never
    the payload). An `on_error.recover` read substitutes the OUTPUT, never the
    effect. The text of an error is untrusted through every door it is read by."""
    order, idx, groups, rows_of = graph["order"], graph["idx"], graph["groups"], graph["fans"]
    n = len(order)
    out_origin: list[str | None] = [None] * n
    eff_origin: list[str | None] = [None] * n
    item_origin: list[str | None] = [None] * n
    writer_origin: str | None = None

    def origin_of(what: str, name: str, with_src: dict, item_src):
        if what == "with":
            if name == "*":  # a bare or computed read: every binding's label
                return next(iter(with_src.values()), None)
            return with_src.get(name)
        if what == "item":
            return item_src
        if what.startswith("group"):
            members = (groups.get(name, []) if name != "*"
                       else [m for each in groups.values() for m in each])
            if what == "group error text":
                return next(iter(members), None)
            return next((o for m in members if (o := out_origin[idx[m]]) is not None), None)
        if name not in idx:
            return None
        if what == "output":
            return out_origin[idx[name]]
        if what == "row item":
            return item_origin[idx[name]]
        if what == "row error text":
            # only a repaired item has an error: with no `on_error:` a row's is null
            return name if "on_error" in order[idx[name]][1] else None
        return name  # error text

    for wave in graph["waves"]:
        for i in wave:
            tid, task = order[i]
            # The with map first (it ACCUMULATES — a later key may read an
            # earlier one, exactly like the engine's content_flow), then
            # the for_each item (its source may ride a `with:` alias — the
            # with-indirection is an edge since W2 « the flow »), then the
            # effect. Reading the item's tasks-only refs lost every
            # aliased collection (the pr-review-fanout divergence, v2.2).
            # A binding that reads `item` is rendered once per iteration, with the
            # item bound, so it carries what the item carries: the bindings are
            # read again once the collection's origin is known.
            with_map = (task.get("with")
                        if isinstance(task.get("with"), dict) else {})

            def bind(item):
                found: dict[str, str] = {}
                for key, val in with_map.items():
                    origin = _first(origin_of, val, rows_of, found, item)
                    if isinstance(key, str) and origin is not None:
                        found[key] = origin
                return found

            with_src = bind(None)
            item_src = _first(origin_of, task.get("for_each"), rows_of, with_src, None)
            if item_src is not None:
                with_src = bind(item_src)
            eff = _first(origin_of, graph["actions"][i], rows_of, with_src, item_src)
            if (graph["verbs"][i] == "exec" and eff is None and reads_files
                    and writer_origin is not None):
                eff = writer_origin  # the file channel argv cannot see
            if eff is None and graph["verbs"][i] == "agent" and agent_holds_three_legs(task):
                eff = tid  # its own fetched content reaches its own effect
            recover = None
            on_err = task.get("on_error")
            if isinstance(on_err, dict):
                recover = _first(origin_of, on_err.get("recover"), rows_of, with_src, item_src)
                if recover is None and reads_error_text(task):
                    recover = tid  # the error's text stands in for the output
            born = graph["ingress"][i] or _call_carries(task, base_dir, above)
            item_origin[i] = item_src
            eff_origin[i] = eff
            out_origin[i] = (tid if born
                             else (eff if eff is not None else recover))
            if graph["writers"][i] and eff is not None and writer_origin is None:
                writer_origin = eff
    return {"effects": eff_origin, "origin_of": origin_of}


def trifecta_errors(doc, base_dir=None) -> list[dict]:
    """The NEP-0002 verdict · [] unless the realized trifecta escapes a
    dominating gate. Total: defensive on every shape, raises never."""
    if not isinstance(doc, dict):
        return []
    permits = doc.get("permits")
    if not isinstance(permits, dict):
        return []  # no declared boundary → the legs are not decidable → no claim
    graph = _graph(doc)
    if graph is None:
        return []
    order, idx, ingress = graph["order"], graph["idx"], graph["ingress"]
    verbs, gates, graph_parents = graph["verbs"], graph["gates"], graph["parents"]
    n = len(order)

    # ── the three legs off the declared boundary ──
    fs = permits.get("fs") if isinstance(permits.get("fs"), dict) else {}
    read = fs.get("read") if isinstance(fs.get("read"), list) else []
    leg1 = bool(private_read_grants(doc, read))
    tools_grant = permits.get("tools")
    allows_exec = bool(permits.get("exec"))
    # v2.2 (F2): the exec permit is an ingress CHANNEL — a subprocess
    # imports content the workflow did not author (the grant twin of the
    # `_classify` exec arm), so it arms leg ② like a fetch grant.
    grant_ok = (allows_exec
                or (isinstance(tools_grant, list)
                    and any(_grant_admits_ingress(g) for g in tools_grant)))
    # A call realizes an ingress when its composed child does: the closure is the call's.
    sources = [ingress[i] or _call_holds_ingress(order[i][1], base_dir) for i in range(n)]
    leg2 = grant_ok and any(sources)
    net = permits.get("net") if isinstance(permits.get("net"), dict) else {}
    http = net.get("http") if isinstance(net.get("http"), list) else []
    writes = fs.get("write") if isinstance(fs.get("write"), list) else []
    escapes = any(_write_glob_escapes(g) for g in writes if isinstance(g, str))
    leg3 = bool(http) or escapes or allows_exec
    if not (leg1 and leg2 and leg3):
        return []
    disjunct = ("`net.http` non-empty" if http
                else "a declared `fs.write` glob escapes the workspace"
                if escapes else "`exec` enabled")

    eff_origin = _content(graph, leg1, base_dir)["effects"]

    # ── dominators over the derived DAG (virtual root · one topo pass) ──
    dom: list[set[int]] = [set() for _ in range(n)]
    for wave in graph["waves"]:
        for i in wave:
            ps = graph_parents[i]
            if not ps:
                d = {_ROOT}
            else:
                acc: set[int] | None = None
                for p in ps:
                    acc = set(dom[p]) if acc is None else acc & dom[p]
                d = acc if acc is not None else {_ROOT}
            d = set(d)
            d.add(i)
            dom[i] = d

    # ── one violation per ungated tainted egress task · declaration order ──
    errs: list[dict] = []
    for i, (tid, _) in enumerate(order):
        if not graph["egress"][i] or eff_origin[i] is None:
            continue
        if any(g >= 0 and g != i and gates[g] and _credited(order, g, i)
               for g in dom[i]):
            continue
        src = eff_origin[i]
        # A source that is no ingress carries the text of its own error, or a child's
        # export: name the channel that arms leg ② beside it.
        channel = src if sources[idx[src]] else order[sources.index(True)][0]
        itself = "" if channel == src else (
            f" · `{src}` is no ingress of its own: what is read is what the child it calls "
            f"exports" if _calls_child(order[idx[src]][1]) else
            f" · `{src}` is no ingress of its own: what is read is the text of its error, "
            f"and the engine's own words (`error.code`, `error.category`, "
            f"`error.transient`) carry none")
        if src == tid and verbs[i] == "agent":
            own = agent_private_read(order[i][1])
            if own == "whitelist":
                itself = (f" · `{tid}` is an `agent:` whose own whitelist admits "
                          f"ingress, a private read and egress: it is its own "
                          f"source and its own sink")
            elif own == "draw":
                itself = (f" · `{tid}` is an `agent:` whose own whitelist admits "
                          f"ingress and egress, and which declares "
                          f"`images.draw`, whose references the agent picks (a "
                          f"private read): it is its own source and its own sink")
            else:
                itself = (f" · `{tid}` is an `agent:` whose own whitelist admits "
                          f"ingress and egress, and whose `vision:` holds a "
                          f"`source: file` entry, whatever its path form (a "
                          f"private read): it is its own source and its own sink")
        errs.append({
            "code": "NIKA-SEC-009", "namespace": "NIKA-SEC",
            "category": "security_error", "task": tid, "source": src,
            "detail": (
                f"lethal trifecta complete · human gate required — untrusted "
                f"content from `{src}` reaches egress task `{tid}` while "
                f"① private read (`fs.read` non-empty) ∧ ② untrusted ingress "
                f"(realized by `{channel}`) ∧ ③ external egress ({disjunct}) are "
                f"all permitted, and no blocking `invoke: nika:prompt` (no "
                f"`default:`) dominates every path to it{itself} · fix: gate "
                f"the egress path behind a human prompt, or drop the unused "
                f"leg (NEP-0002 · the Rule of Two as a check)")})
    return errs
