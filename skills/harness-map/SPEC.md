---
spec: HARNESSMAP
domain-terms: [sonnet, general-purpose]
---

# Harness map

## Purpose

The harness map shows the user one zoomable page with the harness around each agent. The harness is each rule, hook
and limit that keeps an agent on its task. The page has the look and the layout of the skill map (`skills/skill-map`).
A scan step lists the sources that changed. Agents read those sources and write one fragment for each source. A render
step checks the fragments, adds the facts that settings files state, and writes and opens the page. The skill never
changes a harness file.

## Glossary

- **Root:** the Claude config folder, default `~/.claude`.
- **Actor:** an agent that the harness guards. The page always has the actors `main session` and `every subagent`.
  Each agent type file `<root>/agents/<type>.md` is one more actor.
- **Unit:** one source that an agent reads into one fragment. Kinds: `rules`, `actor`, `hook`, `mod`, `plugin`.
- **Rule:** one line on a card. `how` is `enforce` (the harness stops or forces it) or `suggest` (text that the agent
  can skip). The page shows `■` for `enforce` and `○` for `suggest`.
- **Limit card:** a card that settings files fill with no agent: `permissions`, `settings` and `policy limits`.
- **Fragment:** JSON file `<cache>/skills/<unit>.json`. Its format is in `reference/extract.md`.

## Interfaces

- `harnessmap.py scan [--root <path>] [--cache <path>] [--full]`: prints one line for each stale unit, or `none`. A
  line is the skill map scan line, then a tab, then the hook events of the unit, comma-separated.
- `harnessmap.py render [--root <path>] [--cache <path>] [--no-open]`: writes `<cache>/harness-map.html`, prints its
  path, then one `problem:` line for each fault and one `missing:` line for each target that is gone. Exit code 1 when
  a fault exists, else 0.
- Default cache: `<root>/cache/harness-map`.

## Behavior rules

### R1 Units

- **HARNESSMAP-1.1:** `rules` units are `<root>/CLAUDE.md`, the output style file that `outputStyle` in `settings.json`
  names (by file name or by frontmatter `name:`), and each md file under `<root>/reference`. Other output styles are
  no units.
- **HARNESSMAP-1.2:** Each agent type file is one `actor` unit.
- **HARNESSMAP-1.3:** A hook script that names other scripts of its folder in quotes is a dispatcher. Each script that
  it names becomes one `hook` unit with two files: that script, then the dispatcher. The dispatcher gets no unit.
- **HARNESSMAP-1.4:** A script that a hook runs alone and that a dispatcher runs too is one unit. Its events are the
  events of both.
- **HARNESSMAP-1.5:** A mod or plugin unit holds only its files under `hooks/`.

### R2 Fragment edges

- **HARNESSMAP-2.1:** Each `applies` entry draws one edge from each actor it names to the unit card. `all` names both
  fixed actors. The edge kind is `enforce` when the card has one or more `enforce` rules, else `suggest`.
- **HARNESSMAP-2.2:** Each `loads` entry draws a `load` edge to the card of the md file, skill, MCP server or tool.
- **HARNESSMAP-2.3:** Each agent type card has an `inherit` edge to `every subagent`. Its frontmatter `tools`, `model`,
  `effort`, `permissionMode`, `maxTurns` and `disallowedTools` become `enforce` rules.
- **HARNESSMAP-2.4:** The active output style card gets a `suggest` edge from `main session`.
- **HARNESSMAP-2.6:** The global `CLAUDE.md` card gets a `suggest` edge from both fixed actors.
- **HARNESSMAP-2.5:** Two or more tools of one MCP server show as one rule `mcp <server> (<n>)`.
- **HARNESSMAP-2.7:** An `applies` name of a built-in agent type (`general-purpose`, `Explore`, `Plan`,
  `statusline-setup`, `claude-code-guide`) draws one actor card for that type, with an `inherit` edge.

### R3 Limit cards

- **HARNESSMAP-3.1:** `permissions` holds the default mode and the `deny`, `ask` and `allow` lists. `settings` holds the
  model, model settings, compact window, skills set to `off`, and `env`. `policy limits` holds each restriction of
  `policy-limits.json` with `allowed: false`.
- **HARNESSMAP-3.2:** A limit card with no rules is not drawn. Each drawn limit card gets an `enforce` edge from both
  fixed actors.

### R4 Hooks with no file

- **HARNESSMAP-4.1:** A hook that runs a tool, not a script, gets a card with no fragment. `SubagentStart` and
  `SubagentStop` link it to `every subagent`. `PreToolUse` and `PostToolUse` link it to both fixed actors. Other events
  link it to `main session`.

### R5 Faults

- **HARNESSMAP-5.1:** A fragment with a bad shape, or a rule `how` other than `enforce` or `suggest`, gives a `problem:`
  line and gets no card.
- **HARNESSMAP-5.2:** An unknown actor name or an md path that does not exist gives a `problem:` line.

### R6 Page

- **HARNESSMAP-6.1:** The page title is `Harness Map`. The legend has a button for each card kind, `actor` first.

## Non-goals

- The skill does not check if a hook really blocks. It shows what the fragments state.
- The skill does not show project `CLAUDE.md` files or project settings.
