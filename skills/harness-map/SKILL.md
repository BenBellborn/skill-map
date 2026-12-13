---
name: harness-map
description: Draws a zoomable HTML map of the harness around each agent - the rules it is told (CLAUDE.md, output style, reference md), the hooks that block or nudge it, and the limits it cannot pass (permissions, settings, policy, agent type tools) - and opens it in the default browser. Same look as /skill-map. Caches each source's LWT, so only changed sources are read again. Use for /harness-map, "show harness map", "what keeps an agent on task", "which rules does a subagent get". Arg `full` re-reads every source.
argument-hint: "[full]"
disable-model-invocation: true
---

Read-only on harness files. Scripts do scan, cache, layout, HTML; agents read changed sources; main session never reads them.
Script: `python ${CLAUDE_SKILL_DIR}/scripts/harnessmap.py`.
Cache: `~/.claude/cache/harness-map/` (`skills/<unit>.json`, `harness-map.html`).

## Steps
1. `harnessmap.py scan` (`full` arg: add `--full`). Prints `<unit>\t<lwt>\t<files>\t<kind>\t<folder>\t<output>\t<events>` per stale
   unit, or `none`.
   - Units: `rules` (global `CLAUDE.md`, active output style, `reference/**/*.md`), `actor` (`agents/*.md`), `hook` (each hook
     script; dispatcher split per script it runs), `mod`, `plugin` (their `hooks/` files).
2. Stale lines go to agents, `subagent_type: "general-purpose"`, `model: "sonnet"`, `effort: "medium"`.
   - Each agent takes up to 6 units; at most 3 agents per message; next 3 after those finish.
   - Brief: the scan lines, then "Read `${CLAUDE_SKILL_DIR}/reference/extract.md` and follow it."
3. `harnessmap.py render`: checks fragments, writes and opens `harness-map.html`, prints path, then one
   `problem: <unit>: <text>` line per fault (exit 1) and one `missing: <unit>: <text>` line per gone target.
4. Problem lines: rerun that unit's agent once, its problems added to brief; render again. Still failing: reply names it.
5. Reply: page path, units re-read, problems left.
