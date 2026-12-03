#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Self-test of the order law (NIKA-SEC-015 · 10 §the unconditional laws):
a shell may not sit downstream of a net-effecting task. Agents and child
calls take part as the tasks they stand for: an `agent:` whose
whitelist admits a net tool is a source, a child call is a source or a
shell through its closure (spec 14), a closure that breaks the law by
itself is refused at its call, and a child the reader cannot resolve is
both ends. Inline docs, reader laws via a temp tree."""
from __future__ import annotations

import signal
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
import deep_static  # noqa: E402
from deep_static import net_before_exec_errors  # noqa: E402

CHECKS: list[tuple[str, bool]] = []


def law(name: str, holds: bool) -> None:
    CHECKS.append((name, holds))


def judge(text: str, base: Path | None = None) -> list[dict]:
    return net_before_exec_errors(yaml.safe_load(text), base)


def refused(errs: list[dict], task: str) -> bool:
    return any(e["code"] == "NIKA-SEC-015" and f"task '{task}'" in e["detail"]
               for e in errs)


AGENT_THEN_SHELL = """
nika: t
model: mock/echo
permits:
  exec: ["echo"]
  tools: [TOOLS]
  net: { http: ["example.com"] }
tasks:
  browse:
    agent: { prompt: "read https://example.com/data", tools: [TOOLS] }
  act:
    with: { page: "${{ tasks.browse.output }}" }
    exec: { command: ["echo", "${{ with.page }}"] }
"""


def agent_then_shell(tools: str) -> list[dict]:
    return judge(AGENT_THEN_SHELL.replace("TOOLS", tools))


# ── an agent is a source when its whitelist reaches the network ──
v = agent_then_shell('"nika:fetch"')
law("an agent that can fetch → exactly one finding", len(v) == 1)
law("the shell downstream of it is the witness", refused(v, "act"))
law("the path names the agent", bool(v) and "browse → act" in v[0]["detail"])
law("a notify in the whitelist reaches the network", len(agent_then_shell('"nika:notify"')) == 1)
law("a glob covering a net tool reaches it", len(agent_then_shell('"nika:*"')) == 1)
law("an MCP server reaches it (fail-closed)", len(agent_then_shell('"mcp:browser/*"')) == 1)
law("a pure-compute whitelist reaches nothing", agent_then_shell('"nika:jq"') == [])
law("a negated net tool reaches nothing",
    agent_then_shell('"!nika:fetch", "nika:jq"') == [])

# ── the whitelist is read with the spec 02 matcher (last match wins) ──
for tools, source in (('"nika:**"', True), ('"nika:f*"', True), ('"**"', True),
                      ('"nika:*", "!nika:fetch", "!nika:notify"', False),
                      ('"*"', False), ('"!nika:fetch", "nika:*"', True)):
    law(f"an agent with tools [{tools}] {'is' if source else 'is not'} a net source",
        refused(agent_then_shell(tools), "act") == source)

# ── an invoked MCP tool is net-effecting (fail-closed: its server's effects) ──
v = judge("""
nika: t
permits: { exec: ["echo"], tools: ["mcp:search/query"] }
tasks:
  search:
    invoke: { tool: "mcp:search/query", args: { q: "nika release notes" } }
  act:
    with: { hits: "${{ tasks.search.output }}" }
    exec: { command: ["echo", "${{ with.hits }}"] }
""")
law("a shell downstream of an invoked MCP tool is refused",
    len(v) == 1 and refused(v, "act") and "search → act" in v[0]["detail"])

# ── a notify is net-effecting on the webhook channel, and a channel that ──
# ── is not a literal counts as the webhook (fail-closed) ──
NOTIFY_THEN_SHELL = """
nika: t
inputs:
  ch: { type: string, default: "webhook" }
permits: { exec: ["echo"], tools: ["nika:notify"] }
tasks:
  ping:
    invoke:
      tool: "nika:notify"
      args: { CHANNEL target: "https://hooks.example.com/run", message: "started" }
  act:
    after: { ping: success }
    exec: { command: ["echo", "done"] }
"""
for channel, source in (("", True), ("channel: webhook, ", True),
                        ('channel: "${{ inputs.ch }}", ', True),
                        ('channel: "web${{ inputs.ch }}", ', True), ("channel: 5, ", True),
                        ("channel: slack, ", False), ("channel: desktop, ", False)):
    law(f"a notify with [{channel.strip(', ') or 'no channel'}] "
        f"{'is' if source else 'is not'} a net source",
        refused(judge(NOTIFY_THEN_SHELL.replace("CHANNEL ", channel)), "act") == source)

# ── an agent is never a shell for this law (a seat that runs commands is owed) ──
v = judge("""
nika: t
model: mock/echo
permits: { tools: ["nika:fetch"], net: { http: ["example.com"] } }
tasks:
  page:
    invoke: { tool: "nika:fetch", args: { url: "https://example.com/data" } }
  think:
    with: { body: "${{ tasks.page.output }}" }
    agent: { prompt: "summarize ${{ with.body }}", tools: ["nika:fetch"] }
""")
law("an agent downstream of a fetch is not a shell", v == [])

# ── child calls stand for their closures (spec 14) ──
SHELL_CHILD = """
nika: shell
permits: { exec: ["echo"] }
inputs:
  body: { type: string, required: true }
tasks:
  act:
    exec: { command: ["echo", "${{ inputs.body }}"] }
"""
FETCH_CHILD = """
nika: fetcher
permits: { tools: ["nika:fetch"], net: { http: ["example.com"] } }
tasks:
  page:
    invoke: { tool: "nika:fetch", args: { url: "https://example.com/data" } }
outputs:
  text: { value: "${{ tasks.page.output }}", type: string }
"""
FETCH_SHELL_CHILD = """
nika: fetch-shell
permits: { exec: ["echo"], tools: ["nika:fetch"], net: { http: ["example.com"] } }
tasks:
  page:
    invoke: { tool: "nika:fetch", args: { url: "https://example.com/data" } }
  act:
    with: { body: "${{ tasks.page.output }}" }
    exec: { command: ["echo", "${{ with.body }}"] }
"""
PURE_CHILD = """
nika: pure
model: mock/echo
permits: {}
inputs:
  body: { type: string, required: true }
tasks:
  brief:
    infer: { prompt: "two sentences on ${{ inputs.body }}", max_tokens: 64 }
"""
MCP_CHILD = """
nika: searcher
permits: { tools: ["mcp:search/query"] }
tasks:
  search:
    invoke: { tool: "mcp:search/query", args: { q: "nika release notes" } }
outputs:
  hits: { value: "${{ tasks.search.output }}", type: string }
"""
# Children the check cannot resolve although they read and load as YAML:
# their own check refuses them, so nothing about their closure is derived.
SELF_CYCLE_CHILD = """
nika: bad
model: mock/echo
tasks:
  brief:
    after: { brief: success }
    infer: { prompt: "Two sentences on the release." }
"""
GHOST_CHILD = SELF_CYCLE_CHILD.replace("after: { brief: success }",
                                       "after: { ghost: success }")
LOOSE_CHILD = SELF_CYCLE_CHILD.replace("    after: { brief: success }\n",
                                       "    bogus: true\n")
DUP_CHILD = SELF_CYCLE_CHILD.replace("    after: { brief: success }\n", "") + (
    "  brief:\n    infer: { prompt: \"Again.\" }\n")
FETCH_THEN_CALL = """
nika: parent
permits:
  exec: ["echo"]
  tools: ["nika:fetch"]
  net: { http: ["example.com"] }
tasks:
  fetch_page:
    invoke: { tool: "nika:fetch", args: { url: "https://example.com/data" } }
  run_child:
    with: { body: "${{ tasks.fetch_page.output }}" }
    invoke: { workflow: "TARGET", args: { body: "${{ with.body }}" } }
"""
CALL_THEN_SHELL = """
nika: parent
permits: { exec: ["echo"], tools: ["nika:fetch"], net: { http: ["example.com"] } }
tasks:
  run_child:
    invoke: { workflow: "./fetcher.nika" }
  act:
    with: { page: "${{ tasks.run_child.output.text }}" }
    exec: { command: ["echo", "${{ with.page }}"] }
"""
CALL_ALONE = """
nika: parent
permits: { exec: ["echo"], tools: ["nika:fetch"], net: { http: ["example.com"] } }
tasks:
  run_child:
    invoke: { workflow: "TARGET" }
"""
DIAMOND_DEPTH = 20
DIAMOND_SECONDS = 10
LEVEL = """
nika: {side}{i}
permits: {{}}
inputs:
  body: {{ type: string, required: true }}
tasks:
{calls}"""
CALL_NEXT = """  {task}:
    invoke: {{ workflow: "./{side}{n}.nika", args: {{ body: "${{{{ inputs.body }}}}" }} }}
"""


class _Overran(Exception):
    pass


def within(seconds: float, run):
    """`run()` under a wall-clock bound: its result, or None when it overruns."""
    def stop(*_):
        raise _Overran

    previous = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return run()
    except _Overran:
        return None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    for name, text in [("shell.nika", SHELL_CHILD), ("fetcher.nika", FETCH_CHILD),
                       ("fetch-shell.nika", FETCH_SHELL_CHILD), ("pure.nika", PURE_CHILD),
                       ("a.nika", CALL_ALONE.replace("TARGET", "./b.nika")),
                       ("b.nika", CALL_ALONE.replace("TARGET", "./a.nika")),
                       ("middle.nika", CALL_ALONE.replace("TARGET", "./fetch-shell.nika")),
                       ("searcher.nika", MCP_CHILD), ("bad.nika", SELF_CYCLE_CHILD),
                       ("ghost.nika", GHOST_CHILD), ("loose.nika", LOOSE_CHILD),
                       ("dup.nika", DUP_CHILD),
                       *[(f"p{i}.nika", PURE_CHILD) for i in range(65)]]:
        (base / name).write_text(text)

    v = judge(FETCH_THEN_CALL.replace("TARGET", "./shell.nika"), base)
    law("a child shell downstream of a fetch is refused at the call",
        len(v) == 1 and refused(v, "run_child"))
    law("the call sink says its closure holds an exec",
        bool(v) and "closure holds an `exec:`" in v[0]["detail"])
    v = judge(CALL_THEN_SHELL, base)
    law("a shell downstream of a fetching child is refused",
        len(v) == 1 and refused(v, "act") and "run_child → act" in v[0]["detail"])
    v = judge(CALL_ALONE.replace("TARGET", "./fetch-shell.nika"), base)
    law("a child that breaks the law by itself refuses its call",
        len(v) == 1 and refused(v, "run_child"))
    v = judge(CALL_ALONE.replace("TARGET", "./middle.nika"), base)
    law("a grandchild that breaks the law refuses the outer call",
        len(v) == 1 and refused(v, "run_child"))
    v = judge(FETCH_THEN_CALL.replace("TARGET", "./missing.nika"), base)
    law("an unresolvable child is both ends (fail-closed)",
        len(v) == 2 and all(refused([e], "run_child") for e in v))
    v = judge(CALL_ALONE.replace("TARGET", "./a.nika"), base)
    law("a cycle is unresolved and the walk terminates", refused(v, "run_child"))
    v = judge(FETCH_THEN_CALL.replace("TARGET", "./pure.nika"), base)
    law("a child with neither end is clean", v == [])
    v = judge(FETCH_THEN_CALL.replace("TARGET", "${{ inputs.which }}"), base)
    law("a templated target is unresolved (fail-closed)", refused(v, "run_child"))
    v = judge(CALL_THEN_SHELL.replace("./fetcher.nika", "./searcher.nika")
              .replace("output.text", "output.hits"), base)
    law("a shell downstream of a child that invokes an MCP tool is refused",
        len(v) == 1 and refused(v, "act") and "run_child → act" in v[0]["detail"])
    for name, why in (("./bad.nika", "a task `after:` itself"),
                      ("./ghost.nika", "an `after:` naming no task"),
                      ("./loose.nika", "a key the schema does not know"),
                      ("./dup.nika", "a duplicate key")):
        v = judge(CALL_ALONE.replace("TARGET", name), base)
        law(f"a child with {why} cannot be resolved: refused at its call",
            len(v) == 1 and refused(v, "run_child"))
    v = judge(CALL_ALONE.replace("TARGET", str(base / "pure.nika")), base)
    law("an absolute target cannot be resolved", refused(v, "run_child"))
    v = judge(CALL_ALONE.replace("TARGET", "./pure.nika"), base)
    law("a child its own check accepts is resolved (the control)", v == [])
    fan = "nika: parent\npermits: {}\ntasks:\n" + "".join(
        f"  c{i}:\n    invoke: {{ workflow: \"./p{i}.nika\" }}\n" for i in range(65))
    v = judge(fan, base)
    law("the walk reads 64 child files and refuses the 65th (fail-closed)",
        len(v) == 1 and refused(v, "c64"))
    law("the reader-less check stays blind to children",
        judge(FETCH_THEN_CALL.replace("TARGET", "./shell.nika")) == []
        and judge(CALL_ALONE.replace("TARGET", "./missing.nika")) == [])

    # A diamond: each of 20 levels calls the next twice, so a walk that
    # re-reads a child at every call reaches the shell 2^20 times. The cap
    # counts distinct files (21 here), so only judging each file once keeps
    # the walk linear. A chain of the same files gives the same verdict.
    for i in range(DIAMOND_DEPTH):
        (base / f"d{i}.nika").write_text(LEVEL.format(i=i, side="d", calls=(
            CALL_NEXT.format(task="left", side="d", n=i + 1)
            + CALL_NEXT.format(task="right", side="d", n=i + 1))))
        (base / f"c{i}.nika").write_text(LEVEL.format(i=i, side="c", calls=(
            CALL_NEXT.format(task="only", side="c", n=i + 1))))
    for side in "dc":
        (base / f"{side}{DIAMOND_DEPTH}.nika").write_text(SHELL_CHILD)
    judged: list[str] = []
    _core_refuses = deep_static._core_refuses
    deep_static._core_refuses = (
        lambda text, doc: judged.append(doc.get("nika")) or _core_refuses(text, doc))
    try:
        diamond = within(DIAMOND_SECONDS, lambda: judge(
            FETCH_THEN_CALL.replace("TARGET", "./d0.nika"), base))
        diamond_reads = len(judged)
        judged.clear()
        chain = judge(FETCH_THEN_CALL.replace("TARGET", "./c0.nika"), base)
    finally:
        deep_static._core_refuses = _core_refuses
    law(f"a diamond {DIAMOND_DEPTH} levels deep is judged within {DIAMOND_SECONDS} s",
        diamond is not None)
    law("each file of the diamond is judged once",
        diamond is not None and diamond_reads == DIAMOND_DEPTH + 1)
    law("the diamond gives the verdict of a chain of the same depth",
        diamond is not None and diamond == chain and len(chain) == 1
        and refused(chain, "run_child"))

bad = [n for n, ok in CHECKS if not ok]
print(f"order-law selftest · {len(CHECKS) - len(bad)}/{len(CHECKS)} laws hold")
for n in bad:
    print(f"  ✗ {n}")
sys.exit(1 if bad else 0)
