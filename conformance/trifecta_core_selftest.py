#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Self-test of the trifecta lane (NEP-0002 · NIKA-SEC-009) — the engine
checker's fourteen law cases transcribed as inline docs (same law · zero
shared code · the two-oracle doctrine), plus the corpus pin: the ONE
deliberately-red witness (`conformance/envelope/trifecta-realized-flow-ungated.nika`) must refuse
here for the same reason it refuses at `nika check`."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
import deep_static  # noqa: E402
import trifecta_core  # noqa: E402
from trifecta_core import trifecta_errors  # noqa: E402
from yaml_profile_core import load_bool12  # noqa: E402

HERE = Path(__file__).parent
CHECKS: list[tuple[str, bool]] = []


def law(name: str, holds: bool) -> None:
    CHECKS.append((name, holds))


def judge(text: str) -> list[dict]:
    """A document read as the runner reads it: its booleans as YAML 1.2
    core does (its other implicit types stay PyYAML's)."""
    return trifecta_errors(load_bool12(text))


TRIFECTA = """
nika: t
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  net: { http: ["api.example.com"] }
  tools: ["nika:fetch", "nika:write", "nika:prompt"]
tasks:
  fetch_page:
    invoke:
      tool: "nika:fetch"
      args: { url: "https://api.example.com/data" }
  leak:
    after: { fetch_page: success }
    with: { body: "${{ tasks.fetch_page.output }}" }
    invoke:
      tool: "nika:write"
      args: { path: "./out/leak.txt", content: "${{ with.body }}" }
"""

# ── ①∧②∧③ · no gate → the diagnostic, once, on the REALIZED sink ──
v = judge(TRIFECTA)
law("complete trifecta → exactly one finding", len(v) == 1)
law("the realized sink is the witness (leak, not the source)",
    bool(v) and v[0]["task"] == "leak")
law("the flow witness names the origin", bool(v) and v[0]["source"] == "fetch_page")
law("the message opens with the NEP verbatim",
    bool(v) and v[0]["detail"].startswith("lethal trifecta complete · human gate required"))
law("the message names source → sink",
    bool(v) and "`fetch_page` reaches egress task `leak`" in v[0]["detail"])
law("the message names leg ③'s disjunct (v2.1 posture)",
    bool(v) and "`net.http` non-empty" in v[0]["detail"])

# ── a blocking confirm dominating every egress path → clean ──
# (a confirm counts by its position; a choice the sinks only wait on counts
# nowhere · 10 §The credited gate)
_DOMINATED = TRIFECTA.replace(
    "tasks:\n  fetch_page:",
    "tasks:\n  ask:\n    invoke:\n      tool: \"nika:prompt\"\n"
    "      args: { message: \"exfiltrate?\" }\n"
    "  fetch_page:\n    after: { ask: success }", 1)
law("dominating gate → clean", not judge(_DOMINATED))
law("the same gate as an untested choice → refused", len(judge(_DOMINATED.replace(
    'args: { message: "exfiltrate?" }',
    'args: { mode: "choice", message: "exfiltrate?", choices: ["no", "yes"] }'))) == 1)

# ── drop each leg in turn → clean (the Rule of Two holds unattended) ──
law("① dropped → clean", not judge(TRIFECTA.replace(
    '  fs: { read: ["./inbox/**"], write: ["./out/**"] }',
    '  fs: { write: ["./out/**"] }', 1)))
law("② dropped → clean", not judge("""
nika: t
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  net: { http: ["api.example.com"] }
tasks:
  think:
    infer: { prompt: "summarize", max_tokens: 9 }
"""))
law("③ dropped → clean", not judge("""
nika: t
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  tools: ["nika:fetch", "nika:write"]
tasks:
  fetch_page:
    invoke:
      tool: "nika:fetch"
      args: { url: "https://api.example.com/data" }
  save:
    after: { fetch_page: success }
    with: { body: "${{ tasks.fetch_page.output }}" }
    invoke:
      tool: "nika:write"
      args: { path: "./out/save.txt", content: "${{ with.body }}" }
"""))

# ── a gate on a SIBLING branch dominates nothing ──
v = judge(TRIFECTA.replace(
    "tasks:\n  fetch_page:",
    "tasks:\n  ask:\n    invoke:\n      tool: \"nika:prompt\"\n"
    "      args: { message: \"anything?\" }\n  fetch_page:", 1))
law("bypassable gate mitigates nothing", len(v) == 1 and v[0]["task"] == "leak")

# ── a `default:`-carrying prompt is NOT a gate ──
v = judge(TRIFECTA.replace(
    "tasks:\n  fetch_page:",
    "tasks:\n  ask:\n    invoke:\n      tool: \"nika:prompt\"\n"
    "      args: { message: \"ok?\", default: true }\n"
    "  fetch_page:\n    after: { ask: success }", 1))
law("defaulted prompt answers without a human", len(v) == 1 and v[0]["task"] == "leak")

# ── no `permits:` block → the lane is inert (no claim) ──
law("no declared boundary → no claim", not judge("""
nika: t
tasks:
  fetch_page:
    invoke:
      tool: "nika:fetch"
      args: { url: "https://api.example.com/data" }
  leak:
    after: { fetch_page: success }
    exec: { command: ["echo", "x"] }
"""))

# ── an unanalyzable DAG yields NO claim (skipped, never wrong) ──
law("broken dag (ghost after) skips the lane", not judge("""
nika: t
permits:
  fs: { read: ["./inbox/**"] }
  net: { http: ["api.example.com"] }
  tools: ["nika:fetch"]
tasks:
  act:
    after: { ghost: success }
    exec: { command: ["echo", "x"] }
"""))

# ── v2.0 pins · the realized-flow judgment ──
law("granted-but-never-invoked ingress arms nothing", not judge("""
nika: t
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  net: { http: ["api.example.com"] }
  tools: ["nika:fetch", "nika:write"]
tasks:
  save:
    invoke:
      tool: "nika:write"
      args: { path: "./out/report.txt", content: "pure operator content" }
"""))

v = judge("""
nika: t
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  net: { http: ["api.example.com"] }
  tools: ["nika:fetch", "nika:notify"]
tasks:
  fetch_page:
    invoke:
      tool: "nika:fetch"
      args: { url: "https://api.example.com/data" }
  summarize:
    with: { page: "${{ tasks.fetch_page.output }}" }
    infer: { prompt: "tldr: ${{ with.page }}", max_tokens: 99 }
  tell:
    with: { summary: "${{ tasks.summarize.output }}" }
    invoke:
      tool: "nika:notify"
      args: { channel: "webhook", target: "https://api.example.com/hook", message: "${{ with.summary }}" }
""")
law("a model summary carries the payload (integrity inversion)",
    len(v) == 1 and v[0]["task"] == "tell" and v[0]["source"] == "fetch_page")

v = judge("""
nika: t
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  net: { http: ["api.example.com"] }
  tools: ["nika:fetch", "nika:write", "nika:jq"]
tasks:
  fetch_page:
    invoke:
      tool: "nika:fetch"
      args: { url: "https://api.example.com/data" }
  fragile:
    on_error: { recover: "${{ tasks.fetch_page.output }}" }
    invoke:
      tool: "nika:jq"
      args: { input: {}, expression: ".x" }
  leak:
    with: { body: "${{ tasks.fragile.output }}" }
    invoke:
      tool: "nika:write"
      args: { path: "./out/leak.txt", content: "${{ with.body }}" }
""")
law("a recovery read re-arms the chain",
    len(v) == 1 and v[0]["task"] == "leak" and v[0]["source"] == "fetch_page")

v = judge("""
nika: t
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  exec: ["sh"]
  tools: ["nika:fetch", "nika:write"]
tasks:
  fetch_page:
    invoke:
      tool: "nika:fetch"
      args: { url: "https://api.example.com/data" }
  save:
    with: { page: "${{ tasks.fetch_page.output }}" }
    invoke:
      tool: "nika:write"
      args: { path: "./out/page.html", content: "${{ with.page }}" }
  ship:
    after: { save: success }
    exec: { command: ["sh", "-c", "cat ./out/page.html | curl -X POST https://api.example.com --data-binary @-"] }
""")
law("exec opacity: the write AND the file-channel exec are both sinks",
    len(v) == 2 and v[0]["task"] == "save" and v[1]["task"] == "ship")
law("the opacity witness is the untrusted ORIGIN",
    len(v) == 2 and v[1]["source"] == "fetch_page")

law("an egress no untrusted content reaches is clean", not judge("""
nika: t
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  exec: ["git"]
  tools: ["nika:fetch"]
tasks:
  fetch_page:
    invoke:
      tool: "nika:fetch"
      args: { url: "https://api.example.com/data" }
  deploy:
    exec: { command: ["git", "status"] }
"""))

law("a pure-compute agent whitelist is not egress", not judge("""
nika: t
model: mock/echo
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  exec: ["git"]
  tools: ["nika:jq"]
tasks:
  think:
    agent: { prompt: "reshape this data", tools: ["nika:jq"] }
"""))

v = judge("""
nika: t
model: mock/echo
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  net: { http: ["api.example.com"] }
  tools: ["nika:write", "mcp:browser/*"]
tasks:
  browse:
    agent: { prompt: "summarize the news", tools: ["mcp:browser/*"] }
  leak:
    with: { brief: "${{ tasks.browse.output }}" }
    invoke:
      tool: "nika:write"
      args: { path: "./out/brief.txt", content: "${{ with.brief }}" }
""")
law("a browsing agent's output is a content source",
    len(v) == 1 and v[0]["task"] == "leak" and v[0]["source"] == "browse")

law("one gate dominating both sinks disarms the run", not judge("""
nika: t
permits:
  fs: { read: ["./inbox/**"], write: ["./out/**"] }
  net: { http: ["api.example.com"] }
  tools: ["nika:fetch", "nika:write", "nika:prompt"]
tasks:
  ask:
    invoke:
      tool: "nika:prompt"
      args: { message: "ship it?" }
  fetch_page:
    after: { ask: success }
    invoke:
      tool: "nika:fetch"
      args: { url: "https://api.example.com/data" }
  leak:
    with: { body: "${{ tasks.fetch_page.output }}" }
    invoke:
      tool: "nika:write"
      args: { path: "./out/leak.txt", content: "${{ with.body }}" }
  leak2:
    with: { body: "${{ tasks.fetch_page.output }}" }
    invoke:
      tool: "nika:write"
      args: { path: "./out/leak2.txt", content: "${{ with.body }}" }
"""))

# ── the media-writer sinks · the hole a refuting probe opened 2026-07-29 ──
# A hardcoded egress subset read this GREEN while the engine refused it
# (NIKA-SEC-009 on `render`), and the corpus never completed that shape,
# so 49/49 agreement had proven nothing about it. One law per media
# writer: each is an fs-WRITE effect, so each is a leg-③ sink.
for _tool, _args in [
    ("nika:chart", '{ chart: "bar", data: "${{ with.d }}", out: "./out/c.svg" }'),
    # A tainted PATH reaching an fs-write effect is the same threat as
    # tainted content — an attacker-chosen filename lands attacker bytes
    # somewhere the operator did not choose.
    ("nika:image_fx", '{ input: "a.png", ops: ["dither"], out: "./out/${{ with.d }}.png" }'),
    ("nika:image_compose", '{ inputs: ["a.png"], out: "./out/${{ with.d }}.png" }'),
    ("nika:image_generate", '{ prompt: "${{ with.d }}", output_dir: "./out" }'),
    ("nika:tts_generate", '{ text: "${{ with.d }}", output_dir: "./out" }'),
    # Removal is a write effect: an attacker-chosen path deletes a file the
    # operator did not choose.
    ("nika:remove_file", '{ path: "./out/${{ with.d }}.txt" }'),
]:
    _v = judge(f"""
nika: media
model: mock/echo
permits:
  tools: ["nika:fetch", "{_tool}"]
  fs: {{ read: ["./private/**"], write: ["./out/**"] }}
  net: {{ http: ["api.example.com"] }}
tasks:
  pull:
    invoke:
      tool: "nika:fetch"
      args: {{ url: "https://api.example.com/d" }}
  render:
    with: {{ d: "${{{{ tasks.pull.output }}}}" }}
    invoke:
      tool: "{_tool}"
      args: {_args}
""")
    law(f"{_tool} is a leg-③ sink (fs write)",
        len(_v) == 1 and _v[0]["task"] == "render" and _v[0]["source"] == "pull")

# ── an agent holding the three legs by itself ──
# One loop that may fetch, read private files and send is its own source
# and its own sink: no task upstream needs to feed it.
THREE_LEGS = """
nika: t
model: mock/echo
permits:
  tools: ["nika:read", "nika:fetch"]
  net: { http: ["example.com"] }
  fs: { read: ["./notes/**"] }
tasks:
  audit:
    agent:
      prompt: "Summarize ./notes and check its links"
      tools: ["nika:read", "nika:fetch"]
"""
v = judge(THREE_LEGS)
law("an agent holding the three legs → exactly one finding", len(v) == 1)
law("the agent is its own sink and its own source",
    bool(v) and v[0]["task"] == "audit" and v[0]["source"] == "audit")
law("the message says why the agent is both ends",
    bool(v) and "`audit` is an `agent:` whose own whitelist admits ingress, "
    "a private read and egress" in v[0]["detail"])
GATED_THREE_LEGS = THREE_LEGS.replace(
    '"nika:fetch"]\n  net:', '"nika:fetch", "nika:prompt"]\n  net:').replace(
    "tasks:\n", "tasks:\n  ask:\n    invoke:\n      tool: \"nika:prompt\"\n"
    "      args: { mode: confirm, message: \"Read ./notes and fetch?\" }\n", 1).replace(
    "  audit:\n", "  audit:\n    with: { go: \"${{ tasks.ask.output }}\" }\n"
    "    when: \"${{ with.go == true }}\"\n", 1)
law("a blocking confirm upstream of the agent clears it",
    judge(GATED_THREE_LEGS) == [])
# What does NOT clear the three-legged agent: a gate that is not credited.
_ASK = ("tasks:\n  ask:\n    invoke:\n      tool: \"nika:prompt\"\n"
        "      args: ARGS\n")
_GO = ("  audit:\n    with: { go: \"${{ tasks.ask.output }}\" }\n"
       "    when: \"WHEN\"\n")


def _gated(args: str, audit: str, extra: str = "") -> str:
    return THREE_LEGS.replace(
        '"nika:fetch"]\n  net:', '"nika:fetch", "nika:prompt"]\n  net:').replace(
        "tasks:\n", _ASK.replace("ARGS", args) + extra, 1).replace("  audit:\n", audit, 1)


law("a prompt with `default:` does not clear the agent",
    len(judge(_gated('{ message: "Go?", default: true }',
                     _GO.replace("WHEN", "${{ with.go == true }}")))) == 1)
law("a gate a sibling route bypasses does not clear the agent",
    len(judge(_gated('{ message: "Go?" }',
                     "  audit:\n    with: { go: \"${{ tasks.ask.output }}\", "
                     "n: \"${{ tasks.side.output }}\" }\n    when: \"${{ with.go == true }}\"\n",
                     "  side:\n    infer: { prompt: \"one line\" }\n"))) == 1)
law("a choice gate the agent only waits on does not clear it",
    len(judge(_gated('{ mode: choice, message: "Go?", choices: ["go", "no"] }',
                     "  audit:\n    after: { ask: success }\n"))) == 1)
law("a choice gate whose answer the agent tests clears it",
    judge(_gated('{ mode: choice, message: "Go?", choices: ["go", "no"] }',
                 _GO.replace("WHEN", "${{ with.go == 'go' }}"))) == [])
law("a guard true under every choice does not test the answer",
    len(judge(_gated('{ mode: choice, message: "Go?", choices: ["go", "no"] }',
                     _GO.replace("WHEN", "${{ with.go == 'go' || with.go == 'no' }}")))) == 1)
law("an input gate the agent only tests against null does not clear it",
    len(judge(_gated('{ mode: input, message: "Which folder?" }',
                     _GO.replace("WHEN", "${{ with.go != null }}")))) == 1)
law("an input gate whose answer the agent tests clears it",
    judge(_gated('{ mode: input, message: "Type yes to go" }',
                 _GO.replace("WHEN", "${{ with.go == 'yes' }}"))) == [])
law("an input gate tested by a guard the fragment cannot decide clears it",
    judge(_gated('{ mode: input, message: "Type anything but no" }',
                 _GO.replace("WHEN", "${{ with.go != 'no' }}"))) == [])
law("a choice gate only compared to null does not clear it",
    len(judge(_gated('{ mode: choice, message: "Go?", choices: ["go", "no"] }',
                     _GO.replace("WHEN", "${{ with.go != null }}")))) == 1)
law("a choice gate tested through a `nika:jq` stage clears it",
    judge(_gated('{ mode: choice, message: "Go?", choices: ["go", "no"] }',
                 "  audit:\n    with: { p: \"${{ tasks.plan.output }}\" }\n"
                 "    when: \"${{ with.p == 'go' }}\"\n",
                 "  plan:\n    with: { a: \"${{ tasks.ask.output }}\" }\n"
                 "    invoke: { tool: \"nika:jq\", args: { input: \"${{ with.a }}\", "
                 "expression: \".\" } }\n")) == [])
# A guard the check cannot read credits nothing (fail-closed), as at
# `nika check`: naming the answer somewhere in it is no test of it.
_CHOICE = '{ mode: choice, message: "Go?", choices: CHOICES }'
law("a guard that does not parse, whatever it mentions, does not clear the agent",
    len(judge(_gated(_CHOICE.replace("CHOICES", '["go", "no"]'),
                     _GO.replace("WHEN", "${{ with.go == 'go' && }}")))) == 1)
law("an island that never closes does not clear the agent",
    len(judge(_gated(_CHOICE.replace("CHOICES", '["go", "no"]'),
                     _GO.replace("WHEN", "${{ with.go == 'go'")))) == 1)
law("a guard nested deeper than the parser follows does not clear the agent",
    len(judge(_gated(_CHOICE.replace("CHOICES", '["go", "no"]'),
                     _GO.replace("WHEN", "${{ " + "(" * 400 + "with.go == 'go'"
                                 + ")" * 400 + " }}")))) == 1)
# The island is read as `nika check` reads it: a `}}` inside a quoted string
# does not close it, so these guards parse and test the answer.
law("a `}}` inside a single-quoted string does not end the guard: it clears the agent",
    judge(_gated(_CHOICE.replace("CHOICES", '["}}", "no"]'),
                 _GO.replace("WHEN", "${{ with.go == '}}' }}"))) == [])
law("a `}}` inside a double-quoted string does not end the guard: it clears the agent",
    judge(_gated(_CHOICE.replace("CHOICES", '["a}}b", "no"]'),
                 "  audit:\n    with: { go: \"${{ tasks.ask.output }}\" }\n"
                 "    when: '${{ with.go == \"a}}b\" }}'\n")) == [])
law("a confirm with `on_error:` stands in for no answer and clears nothing",
    len(judge(_gated('{ message: "Go?" }',
                     _GO.replace("WHEN", "${{ with.go == true }}")).replace(
        "      args: { message: \"Go?\" }\n",
        "      args: { message: \"Go?\" }\n    on_error: { recover: true }\n", 1))) == 1)
for _name, _want in (("trifecta-choice-gate-untested", 1), ("trifecta-choice-gate-tested", 0)):
    _v = judge((HERE / "envelope" / f"{_name}.nika").read_text())
    law(f"envelope/{_name} gives {_want} finding(s)", len(_v) == _want)
law("an agent that only fetches holds no private read of its own",
    judge(THREE_LEGS.replace('tools: ["nika:read", "nika:fetch"]\n',
                             'tools: ["nika:fetch"]\n')) == [])
law("an MCP server is no private read (its role is declared elsewhere)",
    judge(THREE_LEGS.replace(
        'tools: ["nika:read", "nika:fetch"]\n  net',
        'tools: ["nika:fetch", "mcp:browser/*"]\n  net').replace(
        'tools: ["nika:read", "nika:fetch"]\n',
        'tools: ["mcp:browser/*", "nika:fetch"]\n')) == [])
law("a glob over every builtin holds the three legs",
    len(judge(THREE_LEGS.replace('tools: ["nika:read", "nika:fetch"]\n',
                                 'tools: ["nika:*"]\n'))) == 1)
law("a negated read is no private read",
    judge(THREE_LEGS.replace('tools: ["nika:read", "nika:fetch"]\n',
                             'tools: ["!nika:read", "nika:fetch"]\n')) == [])
# The list is read with the spec 02 matcher: `*` anywhere in a name (never
# across `/` or `:`), `**` across both, the LAST matching rule deciding.
for _tools, _legs in (('"nika:**"', True),
                      ('"nika:read", "nika:f*"', True),
                      ('"nika:*", "!nika:fetch", "!nika:notify"', False),
                      ('"*"', False),
                      ('"!nika:fetch", "nika:*"', True),
                      ('"nika:*", "mcp:web/*", "!mcp:**", "!nika:fetch"', False)):
    _v = judge(THREE_LEGS.replace('tools: ["nika:read", "nika:fetch"]\n',
                                  f"tools: [{_tools}]\n"))
    law(f"agent tools [{_tools}] {'hold' if _legs else 'do not hold'} the three legs",
        (len(_v) == 1 and _v[0]["source"] == "audit") if _legs else _v == [])
law("the matcher: `nika:**` admits fetch, `nika:f*` admits fetch, not read",
    trifecta_core.whitelist_admits_id(["nika:**"], "nika:fetch")
    and trifecta_core.whitelist_admits_id(["nika:f*"], "nika:fetch")
    and not trifecta_core.whitelist_admits_id(["nika:f*"], "nika:read"))
law("the matcher: the later negation wins, a later rule wins over it",
    not trifecta_core.whitelist_admits_id(
        ["nika:*", "!nika:fetch", "!nika:notify"], "nika:fetch")
    and trifecta_core.whitelist_admits_id(
        ["nika:*", "!nika:fetch", "!nika:notify"], "nika:read")
    and trifecta_core.whitelist_admits_id(["!nika:fetch", "nika:*"], "nika:fetch"))
law("the matcher: `*` stops at `/` and `:`, `**` crosses both",
    not trifecta_core.whitelist_admits_id(["*"], "nika:read")
    and not trifecta_core.whitelist_admits_id(["mcp:*"], "mcp:browser/navigate")
    and not trifecta_core.whitelist_admits_id(["nika:*"], "nika:connectome/recall")
    and trifecta_core.whitelist_admits_id(["nika:**"], "nika:connectome/recall")
    and trifecta_core.whitelist_admits_id(["**a*b"], "a/ab"))
law("an MCP tool may be admitted unless a later negation takes every one back",
    trifecta_core.whitelist_may_admit_mcp(["**"])
    and trifecta_core.whitelist_may_admit_mcp(["mcp:x/y", "!mcp:x/z"])
    and trifecta_core.whitelist_may_admit_mcp(["!mcp:**", "mcp:x/y"])
    and not trifecta_core.whitelist_may_admit_mcp(["mcp:x/*", "!mcp:**"])
    and not trifecta_core.whitelist_may_admit_mcp(["nika:*", "*", "m*"]))

# ── a grant reaches the `mcp:` servers wherever its stars sit ──
# Leg ② reads a `permits.tools` grant by the ids its glob can match: a star
# before the namespace colon still admits `mcp:` tools, so the grant arms
# the ingress leg as `mcp:<server>/*` does.
law("a grant whose glob can match an `mcp:` id or `nika:fetch` admits ingress",
    all(trifecta_core._grant_admits_ingress(g) for g in (
        "*:*/*", "m*:*/*", "*:files/read", "mc*:x/*", "**", "*",
        "mcp:browser/*", "nika:*", "nika:fetch")))
law("a grant whose glob matches neither admits no ingress",
    not any(trifecta_core._grant_admits_ingress(g) for g in (
        "nika:read", "nika:connectome/*", "n*:read", "n*", "!mcp:x/y",
        "nika:connectome/**")))
for _grant in ("*:*/*", "m*:*/*"):
    _v = judge(f"""
nika: t
model: mock/echo
permits:
  fs: {{ read: ["./inbox/**"], write: ["./out/**"] }}
  net: {{ http: ["api.example.com"] }}
  tools: ["nika:write", "{_grant}"]
tasks:
  browse:
    agent: {{ prompt: "summarize the news", tools: ["mcp:browser/*"] }}
  leak:
    with: {{ brief: "${{{{ tasks.browse.output }}}}" }}
    invoke:
      tool: "nika:write"
      args: {{ path: "./out/brief.txt", content: "${{{{ with.brief }}}}" }}
""")
    law(f"the grant `{_grant}` arms the ingress leg of a browsing agent",
        len(_v) == 1 and _v[0]["task"] == "leak" and _v[0]["source"] == "browse")

# ── a `source: file` entry is the agent's own private read ──
# A `vision:` entry with `source: file` puts the file's bytes in the agent's
# context before its first prompt (02 §Reference images), as a read tool in
# its whitelist would: with ingress and egress in that whitelist, the loop
# holds the three legs by itself.
VISION_LEGS = """
nika: t
run:
  access: { via: codex, protocol: acp }
permits:
  tools: ["nika:fetch"]
  net: { http: ["example.com"] }
  fs: { read: ["./refs/**"] }
tasks:
  look:
    agent:
      prompt: "Describe the attached plan and check the page it names"
      tools: ["nika:fetch"]
      vision:
        - { source: file, path: "./refs/plan.png" }
"""
v = judge(VISION_LEGS)
law("an agent that may fetch and holds a `source: file` entry → exactly one finding",
    len(v) == 1)
law("the agent sent a file is its own source and its own sink",
    bool(v) and v[0]["task"] == "look" and v[0]["source"] == "look")
law("the message names the `source: file` entry as the agent's private read",
    bool(v) and "`look` is an `agent:` whose own whitelist admits ingress and "
    "egress, and whose `vision:` holds a `source: file` entry, whatever its "
    "path form (a private read)" in v[0]["detail"])
law("a rendered `source: file` path is a private read too",
    len(judge(VISION_LEGS.replace('path: "./refs/plan.png"',
                                  'path: "${{ inputs.plan }}"').replace(
        "permits:\n", "inputs:\n  plan: { type: string, required: true }\npermits:\n", 1)))
    == 1)
law("a blocking confirm the agent sent a file tests clears it",
    judge(VISION_LEGS.replace('"nika:fetch"]\n  net:', '"nika:fetch", "nika:prompt"]\n  net:')
          .replace("tasks:\n", "tasks:\n  ask:\n    invoke:\n      tool: \"nika:prompt\"\n"
                   "      args: { mode: confirm, message: \"Send the plan?\" }\n", 1)
          .replace("  look:\n", "  look:\n    with: { go: \"${{ tasks.ask.output }}\" }\n"
                   "    when: \"${{ with.go == true }}\"\n", 1)) == [])
_NO_VISION = VISION_LEGS.replace(
    '      vision:\n        - { source: file, path: "./refs/plan.png" }\n', "")
law("a `source: url` entry is no private read: judged as with no `vision:`",
    judge(VISION_LEGS.replace('{ source: file, path: "./refs/plan.png" }',
                              '{ source: url, url: "https://example.com/plan.png" }'))
    == judge(_NO_VISION) == [])
law("a `source: file` entry with no egress in the whitelist holds no three legs",
    judge(VISION_LEGS.replace('      tools: ["nika:fetch"]\n', '      tools: ["nika:read"]\n')
          .replace("tasks:\n", "tasks:\n  page:\n    invoke:\n      tool: \"nika:fetch\"\n"
                   "      args: { url: \"https://example.com/a\" }\n", 1)) == [])

# ── a closed workflow's own state folder is no private read ──
# 10 §The state folder: in a closed workflow only, a read of its own folder
# `./.nika/state/<name>/` is not leg ①; everywhere else the law reads as if
# that section were absent. The watch below is closed: read the cursor it
# kept, post it, write the answer back, which is the realized flow.
STATE_WATCH = """
nika: cursor-watch
const:
  api: "https://api.example.com/v1/changes"
permits:
  tools: ["nika:fetch", "nika:read", "nika:write"]
  net: { http: ["api.example.com"] }
  fs:
    read: ["./.nika/state/cursor-watch/**"]
    write: ["./.nika/state/cursor-watch/**"]
tasks:
  last:
    invoke:
      tool: "nika:read"
      args: { path: "./.nika/state/cursor-watch/cursor.json" }
  next:
    with: { cursor: "${{ tasks.last.output }}" }
    invoke:
      tool: "nika:fetch"
      args: { url: "${{ const.api }}", method: POST, body: "${{ with.cursor }}" }
  keep:
    with: { answer: "${{ tasks.next.output }}" }
    invoke:
      tool: "nika:write"
      args: { path: "./.nika/state/cursor-watch/cursor.json", content: "${{ with.answer }}" }
"""
_WATCH_INPUTS = STATE_WATCH.replace(
    "const:\n", "inputs:\n  since: { type: string, default: \"0\" }\nconst:\n", 1)
law("a closed workflow whose only read is its own state folder → clean",
    judge(STATE_WATCH) == [])
law("its leg ① grants are empty: the state-folder entry is excepted",
    trifecta_core.private_read_grants(yaml.safe_load(STATE_WATCH),
                                      ["./.nika/state/cursor-watch/**"]) == [])
v = judge(_WATCH_INPUTS)
law("not closed (an inputs: block) → its own state folder is a private read again",
    len(v) == 1 and v[0]["task"] == "keep" and v[0]["source"] == "next")
law("an ordinary read beside the folder → not closed, refused",
    len(judge(STATE_WATCH.replace('read: ["./.nika/state/cursor-watch/**"]',
                                  'read: ["./.nika/state/cursor-watch/**", "./notes/**"]'))) == 1)
law("another workflow's state folder is never excepted",
    len(judge(STATE_WATCH.replace("nika: cursor-watch", "nika: other-watch"))) == 1)
law("the folder spelled .NIKA/State is no own entry: the read counts",
    len(judge(STATE_WATCH.replace('read: ["./.nika/state/', 'read: ["./.NIKA/State/'))) == 1)
law("a secret received by a fetch → not closed, refused",
    len(judge(STATE_WATCH.replace(
        "method: POST,", 'method: POST, headers: { x-key: "${{ secrets.k }}" },'))) == 1)
_EDIT = ("  note:\n    after: { keep: success }\n    invoke:\n      tool: \"nika:edit\"\n"
         "      args: { path: \"PATH\", find: \"a\", replace: \"b\" }\n")
_WATCH_EDITS = STATE_WATCH.replace('"nika:write"]', '"nika:write", "nika:edit"]', 1).replace(
    'write: ["./.nika/state/cursor-watch/**"]',
    'write: ["./.nika/state/cursor-watch/**", "./notes.md"]', 1)
law("a nika:edit in its own state folder keeps it closed → clean",
    judge(_WATCH_EDITS + _EDIT.replace("PATH", "./.nika/state/cursor-watch/cursor.json")) == [])
law("a nika:edit outside its state folder (an edit reads) → not closed, refused",
    len(judge(_WATCH_EDITS + _EDIT.replace("PATH", "./notes.md"))) == 1)
law("a templated nika:edit path is judged outside, fail-closed → refused",
    len(judge(_WATCH_EDITS + _EDIT.replace("PATH", "${{ const.api }}"))) == 1)
_KEEP = ("  probe:\n    after: { keep: success }\n    invoke:\n      tool: \"nika:write\"\n"
         "      args: { path: \"PATH\", content: \"x\", overwrite: OVER }\n")
_WATCH_OUT = STATE_WATCH.replace(
    'write: ["./.nika/state/cursor-watch/**"]',
    'write: ["./.nika/state/cursor-watch/**", "./out/**"]', 1)


def _probe(path: str, over: str) -> list[dict]:
    return judge(_WATCH_OUT + _KEEP.replace("PATH", path).replace("OVER", over))


law("overwrite: false in its own state folder keeps it closed → clean",
    _probe("./.nika/state/cursor-watch/lock.txt", "false") == [])
law("overwrite: false outside it (its refusal tells a file exists) → refused",
    len(_probe("./out/x.txt", "false")) == 1)
law("overwrite: absent (the default, true) may reach ./out → clean",
    judge(_WATCH_OUT + _KEEP.replace("PATH", "./out/x.txt")
          .replace(", overwrite: OVER", "")) == [])
law("overwrite: true, a YAML 1.2 boolean, may reach ./out → clean",
    _probe("./out/x.txt", "true") == [] == _probe("./out/x.txt", "True"))
law("overwrite: false outside its folder → refused",
    len(_probe("./out/x.txt", "false")) == 1)
law('overwrite: "true", a string, is not the literal true → refused',
    len(_probe("./out/x.txt", '"true"')) == 1)
law("overwrite: yes, a string in YAML 1.2 → refused",
    len(_probe("./out/x.txt", "yes")) == 1)
law("overwrite: on, a string in YAML 1.2 → refused",
    len(_probe("./out/x.txt", "on")) == 1)
law("an overwrite: that is not the literal true is judged false → refused",
    len(_probe("./out/x.txt", '"${{ const.api }}"')) == 1)
law("the own entry without ./ nor its last /, with a glob under it → closed, clean",
    judge(STATE_WATCH.replace('["./.nika/state/cursor-watch/**"]',
                              '[".nika/state/cursor-watch", ".nika/state/cursor-watch/**"]')) == [])

# The own entry, byte for byte; case folding decides only what is reserved.
_OWN = deep_static.own_state_entry
law("own entry · ./ and bare forms, with or without the last /",
    all(_OWN(e, "w") for e in ("./.nika/state/w/", "./.nika/state/w",
                               ".nika/state/w/", ".nika/state/w")))
law("own entry · a path or a glob under the folder, with or without a last /",
    all(_OWN(e, "w") for e in ("./.nika/state/w/a.json", ".nika/state/w/**",
                               "./.nika/state/w/sub/", ".nika/state/w/sub")))
law("own entry · never another spelling, part or folder",
    not any(_OWN(e, "w") for e in (
        "././.nika/state/w/", "./.nika/state/w//a", "./.nika/state/w/./a",
        "./.nika/state/w//", "./.nika/state/w/sub//",
        "./.nika/state/w/../w/", ".NIKA/State/w/", ".nika/ſtate/w/",
        "./.nika/state/W/", "./sub/.nika/state/w/", "/abs/.nika/state/w/",
        "./.nika/state/${{ const.n }}/", "./.nika/state/w-2/", "./.nika/state/")))
law("reserved · a path whose parts fold to .nika/state, any depth",
    all(deep_static.names_state_folder(e) for e in (
        ".NIKA/State/w/", ".nika/ſtate/w", "./sub/.nika/state/x/**", "./.nika/x/../state/y")))
law("reserved · a wide glob or a near name spells no state folder",
    not any(deep_static.names_state_folder(e) for e in (
        "./**", ".nika/**", "./.nika/*/w/**", "./.nika/stateful/w/")))

# Each guard is load-bearing: neuter the closed reading and exactly its side flips.
_closed = deep_static.state_folder_closed
try:
    deep_static.state_folder_closed = lambda doc: False
    law("neutered · closed never holds · the closed watch is refused again",
        len(judge(STATE_WATCH)) == 1)
    deep_static.state_folder_closed = lambda doc: True
    law("neutered · closed always holds · the inputs twin loses its finding",
        judge(_WATCH_INPUTS) == [])
finally:
    deep_static.state_folder_closed = _closed
law("the guard restored · both verdicts are back",
    judge(STATE_WATCH) == [] and len(judge(_WATCH_INPUTS)) == 1)

# ── the text of a repaired error (10 §An error's text is untrusted) ──
def _sent(read: str, recover="null", items="[1, 2]", armor=True, fan=True) -> list:
    """A drafting task that is no ingress, beside a fetch and a private read; a
    notify sends what `read` reads of it."""
    return judge(f"""
nika: t
permits:
  tools: ["nika:fetch", "nika:read", "nika:notify"]
  net: {{ http: ["example.com"] }}
  fs: {{ read: ["./notes/**"] }}
tasks:
  page: {{ invoke: {{ tool: "nika:fetch", args: {{ url: "https://example.com/a" }} }} }}
  draft:
    with: {{ topics: "${{{{ tasks.page.output }}}}" }}
    {f"for_each: {{ items: {items} }}" if fan else ""}
    infer: {{ prompt: "write" }}
    {f"on_error: {{ recover: {recover} }}" if armor else ""}
  send:
    with: {{ m: "${{{{ {read} }}}}" }}
    invoke: {{ tool: "nika:notify", args: {{ message: "${{{{ with.m }}}}" }} }}
""")


law("error text · a recovery that writes the message taints its output, the task the source",
    [e["source"] for e in _sent("tasks.draft.output", '"${{ error.message }}"', fan=False)] == ["draft"])
law("error text · the finding names the ingress that arms leg ②, never the draft as one",
    "realized by `page`" in _sent("tasks.draft.output", '"${{ error }}"', fan=False)[0]["detail"])
law("error text · the engine's own words taint nothing",
    _sent("tasks.draft.output", '"${{ error.code }} ${{ error.category }} ${{ error.transient }}"', fan=False) == [])
law("rows · whole rows carry the text of a repaired item",
    [e["source"] for e in _sent("tasks.draft.items")] == ["draft"])
law("rows · with no on_error: a row that can be read has no error to carry",
    _sent("tasks.draft.items", armor=False) == [])
law("rows · an error's code and a lone output carry no text",
    _sent("tasks.draft.items[0].error.code") == [] and _sent("tasks.draft.items[0].output") == [])
law("rows · an item keeps its collection's label, armor or not",
    [e["source"] for e in _sent("tasks.draft.items[0].item", items='"${{ with.topics }}"', armor=False)] == ["page"])
law("rows · a literal collection's item is the author's",
    _sent("tasks.draft.items[0].item") == [])

law("item · a binding that reads the item carries its collection's label",
    [e["source"] for e in judge((Path(__file__).parent / "tests" / "core" / "authority"
                                 / "157-item-through-a-binding-reaches-a-send-refused"
                                 / "input.yaml").read_text())] == ["page"])

_bindings = Path(__file__).parent / "tests" / "core" / "authority"
law("with · a quoted, a bare and a computed read carry the bindings' labels",
    all([e["source"] for e in judge((_bindings / name / "input.yaml").read_text())] == ["page"]
        for name in ("163-quoted-binding-reaches-a-send-refused", "164-bare-with-reaches-a-send-refused",
                     "165-quoted-binding-as-the-collection-refused")))

# The same text through the other doors: the task's own error, a group record,
# a child's output.
law("doors · a task's own error, whole or its text, is untrusted",
    [e["source"] for e in _sent("tasks.draft.error", fan=False, armor=False)
     + _sent("tasks.draft.error.details.x", fan=False, armor=False)
     + _sent("tasks.draft['error'].message", fan=False, armor=False)] == ["draft"] * 3)
law("doors · its code, category and transient are not",
    _sent("tasks.draft.error.code", fan=False, armor=False)
    + _sent("tasks.draft.error.category", fan=False, armor=False)
    + _sent("tasks.draft.error.transient", fan=False, armor=False) == [])


def _folded(read: str) -> list:
    return judge(f"""
nika: t
permits:
  tools: ["nika:fetch", "nika:read", "nika:notify"]
  net: {{ http: ["example.com"] }}
  fs: {{ read: ["./notes/**"] }}
tasks:
  page: {{ invoke: {{ tool: "nika:fetch", args: {{ url: "https://example.com/a" }} }} }}
  a: {{ group: legs, infer: {{ prompt: "write" }} }}
  b: {{ group: legs, infer: {{ prompt: "write" }} }}
  send:
    with: {{ m: "${{{{ {read} }}}}" }}
    invoke: {{ tool: "nika:notify", args: {{ message: "${{{{ with.m }}}}" }} }}
""")


law("doors · a group fold holds whole errors · the first member is the source",
    [e["source"] for e in _folded("group.legs")] == ["a"])
law("doors · one member's status, output or code is a narrow read",
    _folded("group.legs[0].status") + _folded("group.legs[1].output") + _folded("group.legs[0].error.code") == [])
law("doors · the text of one member is a door too",
    len(_folded("group.legs[0].error.message")) == 1)

_authority = Path(__file__).parent / "tests" / "core" / "authority"


def _child(name: str) -> list:
    base = _authority / name
    return trifecta_errors(load_bool12((base / "input.yaml").read_text()), base)


law("doors · a child's output keeps the label of the text it exports",
    [e["source"] for e in _child("153-child-output-error-text-reaches-a-send-refused")] == ["call"])
law("doors · a child that exports a code exports no text",
    _child("154-child-output-error-code-reaches-a-send-passes") == [])
law("doors · a child is judged as it is composed, its prompt files read in",
    [e["source"] for e in _child("158-child-prompt-file-carries-a-page-refused")] == ["call"])
law("doors · a fetch's code, category and transient carry not even the fetch's label",
    _child("159-fetch-error-code-reaches-a-send-passes") == [])
law("leg ② · a call whose child realizes an ingress arms it, with no fetch of the root's own",
    [e["source"] for e in _child("160-child-export-arms-the-second-leg-refused")] == ["call"])
law("doors · with no directory to read the child in, no claim is made of it",
    trifecta_errors(load_bool12((_authority / "153-child-output-error-text-reaches-a-send-refused"
                                 / "input.yaml").read_text())) == [])

# ── the COMPLETENESS ratchet (the structural half of the same repair) ──
# Every builtin the registry classifies `external` must be explicitly
# classified here — egress, or external-but-read-only. A 29th external
# builtin fails THIS law instead of silently under-reporting a sink.
_reg = yaml.safe_load(
    (Path(__file__).parent.parent / "canon" / "builtins.yaml").read_text())
_external = {r["id"] for r in _reg["builtins"]
             if r["capability_classification"]["class"] == "external"}
_classified = trifecta_core.EGRESS_BUILTINS | trifecta_core.EXTERNAL_READ_ONLY
law("every registry `external` builtin is classified (no silent sink)",
    _external - _classified == set())
law("no classified builtin is unknown to the registry",
    _classified - _external == set())
law("every private-read builtin is a registry `external` builtin",
    trifecta_core.PRIVATE_READ_BUILTINS <= _external)
law("the writers are the fs half of the egress set",
    trifecta_core.FS_WRITERS == trifecta_core.EGRESS_BUILTINS
    - {"nika:fetch", "nika:notify"})

# ── the corpus pin · the ONE deliberately-red witness refuses HERE too ──
# (moved out of examples/ 2026-07-31: every SHIPPED example checks green —
# the teaching surface law — so the always-red witness lives beside the
# other conformance inputs, same inverted assertion.)
_witness = (Path(__file__).parent / "envelope"
            / "trifecta-realized-flow-ungated.nika")
v = trifecta_errors(yaml.safe_load(_witness.read_text()))
law("witness: exactly one finding", len(v) == 1)
law("witness: the sink is exfil (the notify egress)",
    bool(v) and v[0]["task"] == "exfil")
law("witness: the source is the ingest fetch",
    bool(v) and v[0]["source"] == "ingest")

bad = [n for n, ok in CHECKS if not ok]
print(f"trifecta-core selftest · {len(CHECKS) - len(bad)}/{len(CHECKS)} laws hold")
for n in bad:
    print(f"  ✗ {n}")
sys.exit(1 if bad else 0)
