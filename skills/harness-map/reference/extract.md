# harness-map: fragment extraction
`/harness-map` agent brief. Each brief line: `<unit>\t<lwt>\t<files>\t<kind>\t<folder>\t<output>\t<events>`. Files: paths under
`<folder>`, comma-separated. Read each with the Read tool.

Write one JSON fragment per unit to its output path. Never edit harness files. One reply line per unit.

## What to list
Harness = what keeps an agent on task: rule told, block, nudge, limit.
- `enforce`: harness stops or forces it: hook denies tool call (exit 2, `permissionDecision: deny`), blocks stop
  (`decision: block`), rewrites input; tool list, model, limit fixed by file.
- `suggest`: text agent reads and may skip: md rule, injected context, warning, reminder.
- Hook unit, files script then dispatcher: list only what first file does. Dispatcher gives event and tool match.
- Code that only logs, caches, counts or formats output for user: no rule.
- One rule per distinct check or instruction group. Max 12 rules per unit: merge small ones.

## Fields
- `applies`: who unit guards. `to`: `all`, `main`, `subagent`, or agent type name (`fix-worker`, built-in `Explore`).
  - `when`: hook event and tool match (`PreToolUse Bash`), or condition.
  - Rules file only other file loads, global `CLAUDE.md`, output style: `[]` (script adds who loads them).
  - Hook checks `agent_id` or agent type: `subagent` or that type. Stop, UserPromptSubmit, SessionStart: `main`.
- `rules`: `text` ≤10 words, outcome first (`deny sed -i without -b`, `read questions.md before options`). `how`: `enforce`
  or `suggest`. `when`: trigger ≤6 words, `""` always.
- `loads`: md file unit tells agent to read, or hook injects. `md`: `~/.claude/<path>`; skill: `skill:<name>`; MCP server:
  `mcp:<server>`; CLI tool: `tool:<name>`. `when`: ≤8 words.
- Actor unit (agent type file): rules from its body; frontmatter tools and model come from script, skip them. `applies`: `[]`.
- `summary`: ≤8 words. `lwt`: copy from brief exactly.
- Only facts files state. Never guess.

## Schema
```json
{
  "unit": "hook-enforce_tools", "kind": "hook", "summary": "routes C# lookups to CodeMap", "lwt": "<from brief>",
  "applies": [{"to": "all", "when": "PreToolUse Read|Grep|Bash"}],
  "rules": [{"text": "deny grep on .cs files", "how": "enforce", "when": "Grep, Bash grep"}],
  "loads": [{"md": "~/.claude/reference/codemap.md", "when": "deny message names it"}]
}
```

## Check before reply
- `python -c "import json,sys;json.load(open(sys.argv[1]))" <output>` passes.
- Every `~/.claude/` path exists.
- `lwt` = brief field 2, char for char; never `lwt` of old fragment. Proof: `python ../scripts/harnessmap.py scan` (path from this file)
  lists none of brief's units.
- Reply: one line per unit, `ok <unit>` or `failed <unit>: <reason>`.
