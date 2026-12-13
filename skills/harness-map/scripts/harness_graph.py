"""Turns harness fragments and settings facts into the actor, limit, hook and rules cards of the harness map."""
from dataclasses import dataclass, field
from pathlib import Path

from harness_limits import build_limit_cards, read_actor_limits
from harness_units import Unit, read_json

MAIN, SUBAGENT = "actor:main", "actor:subagent"
HOME_PREFIX = "~/.claude/"
OUTSIDE_KINDS = {"mcp:": "mcp", "tool:": "tool", "skill:": "shared"}
HOWS = ("enforce", "suggest")
TOKEN_BYTES = 4
# rule: who a bare hook (no file to read) guards, by its event; other events fire in the main session only.
EVENT_ACTORS = {"SubagentStart": (SUBAGENT,), "SubagentStop": (SUBAGENT,), "PreToolUse": (MAIN, SUBAGENT),
                "PostToolUse": (MAIN, SUBAGENT)}
# rule: agent types Claude Code ships with no file in agents/; a fragment may name them
BUILTIN_AGENTS = ("general-purpose", "Explore", "Plan", "statusline-setup", "claude-code-guide")
SHAPES = (("applies", ("to",)), ("rules", ("text", "how")), ("loads", ("md",)))


def build_harness(root: Path, units: dict[str, Unit], fragments: dict[str, dict]) -> dict:
    builder = HarnessBuilder(root, units)
    for name, data in fragments.items():
        builder.add_fragment(name, data)
    builder.add_settings_facts()
    edges = [e for e in builder.edges if e["src"] in builder.nodes and e["dst"] in builder.nodes]
    for k, edge in enumerate(edges):
        edge["id"] = k
    return {"nodes": list(builder.nodes.values()), "edges": edges, "problems": builder.problems, "missing": builder.missing}


@dataclass
class HarnessBuilder:
    root: Path
    units: dict[str, Unit]
    nodes: dict[str, dict] = field(default_factory=dict)
    edges: list[dict] = field(default_factory=list)
    problems: list[tuple[str, str]] = field(default_factory=list)
    missing: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.paths = {f"{HOME_PREFIX}{u.files[0].relative_to(self.root).as_posix()}": u
                      for u in self.units.values() if u.kind in ("rules", "actor")}
        self._add_node(MAIN, "actor", "main session", "the agent you talk to")
        self._add_node(SUBAGENT, "actor", "every subagent", "any agent the main session starts")

    def add_fragment(self, name: str, data: dict) -> None:
        shape = find_shape_problems(data)
        if shape:
            self.problems += [(name, text) for text in shape]
            return
        unit = self.units[name]
        rules = data.get("rules", []) + (read_actor_limits(unit.files[0]) if unit.kind == "actor" else [])
        tok = unit.files[0].stat().st_size // TOKEN_BYTES if unit.kind in ("rules", "actor") else 0
        node = self._add_node(unit.node_id, unit.kind, unit.label, data.get("summary", ""), rules, tok)
        self._add_fragment_edges(name, node, data)

    def _add_fragment_edges(self, name: str, node: dict, data: dict) -> None:
        if node["kind"] == "actor":
            self._add_edge(node["id"], SUBAGENT, "inherit")
        for entry in data.get("applies", []):
            self._add_applies(name, node, entry)
        for entry in data.get("loads", []):
            self._add_load(name, node["id"], entry)

    def _add_applies(self, owner: str, node: dict, entry: dict) -> None:
        kind = "enforce" if any(md["how"] == "enforce" for md in node["mds"]) else "suggest"
        for actor in self._resolve_actors(owner, entry["to"]):
            self._add_edge(actor, node["id"], kind, entry.get("when", ""))

    def _resolve_actors(self, owner: str, to: str) -> list[str]:
        if to in ("all", "main", "subagent"):
            return [MAIN, SUBAGENT] if to == "all" else [f"actor:{to}"]
        unit = next((u for u in self.units.values() if u.kind == "actor" and u.label == to), None)
        if unit:
            return [unit.node_id]
        if to in BUILTIN_AGENTS:
            return [self._ensure_builtin_actor(to)]
        self.problems.append((owner, f"unknown actor {to}"))
        return []

    def _ensure_builtin_actor(self, name: str) -> str:
        node_id = f"actor:builtin-{name}"
        if node_id not in self.nodes:
            self._add_node(node_id, "actor", name, "built-in agent type")
            self._add_edge(node_id, SUBAGENT, "inherit")
        return node_id

    def _add_load(self, owner: str, loader: str, entry: dict) -> None:
        target = self._resolve_target(owner, entry["md"])
        if target:
            self._add_edge(loader, target, "load", entry.get("when", ""))

    def _resolve_target(self, owner: str, ref: str) -> str | None:
        """A rules or actor file is its own card; a skill, MCP server or tool gets its own kind of card."""
        prefix = next((p for p in OUTSIDE_KINDS if ref.startswith(p)), None)
        if prefix:
            return self._ensure_node(f"{OUTSIDE_KINDS[prefix]}:{ref[len(prefix):]}", OUTSIDE_KINDS[prefix], ref[len(prefix):])
        if ref in self.paths:
            return self.paths[ref].node_id
        return self._resolve_md(owner, ref)

    def _resolve_md(self, owner: str, ref: str) -> str | None:
        """Any other file under the root gets a plain md card."""
        path = self.root / ref[len(HOME_PREFIX):] if ref.startswith(HOME_PREFIX) else None
        if path is None or not path.is_file():
            self.problems.append((owner, f"unknown md {ref}"))
            return None
        rel = ref[len(HOME_PREFIX):]
        return self._ensure_node(f"md:{rel}", "md", rel, path.stat().st_size // TOKEN_BYTES)

    def _ensure_node(self, node_id: str, kind: str, label: str, tok: int = 0) -> str:
        if node_id not in self.nodes:
            self._add_node(node_id, kind, label, tok=tok)
        return node_id

    def add_settings_facts(self) -> None:
        """Facts no agent reads: limit cards, files the harness loads itself, bare hooks, missing targets."""
        self._add_limit_cards()
        for unit in self.units.values():
            self._add_harness_loads(unit)
            self._add_unit_facts(unit)

    def _add_harness_loads(self, unit: Unit) -> None:
        """The harness loads global CLAUDE.md into each agent, and the output style into the main session."""
        if unit.kind != "rules" or unit.node_id not in self.nodes:
            return
        if unit.files[0] == self.root / "CLAUDE.md":
            self._add_edge(MAIN, unit.node_id, "suggest", "session start")
            self._add_edge(SUBAGENT, unit.node_id, "suggest", "agent start")
        elif unit.files[0].parent.name == "output-styles":
            self._add_edge(MAIN, unit.node_id, "suggest", "output style")

    def _add_limit_cards(self) -> None:
        settings, policy = read_json(self.root / "settings.json"), read_json(self.root / "policy-limits.json")
        for node_id, label, rules in build_limit_cards(settings, policy):
            self._add_node(node_id, "limit", label, "", rules)
            self._add_edge(MAIN, node_id, "enforce")
            self._add_edge(SUBAGENT, node_id, "enforce")

    def _add_unit_facts(self, unit: Unit) -> None:
        self.missing += [{"skill": unit.name, "text": t, "prompt": p.replace("/skill-map", "/harness-map"),
                          "node": unit.node_id} for t, p in unit.missing]
        if unit.files:
            return
        self._add_node(unit.node_id, unit.kind, unit.label, " · ".join(unit.events))
        for actor_id in dict.fromkeys(a for e in unit.events for a in EVENT_ACTORS.get(e, (MAIN,))):
            self._add_edge(actor_id, unit.node_id, "suggest", "")

    def _add_node(self, node_id: str, kind: str, label: str, summary: str = "", rules: list[dict] | None = None,
                 tok: int = 0) -> dict:
        mds = _build_md_rows(rules or [])
        node = {"id": node_id, "kind": kind, "label": label, "summary": summary, "tag": _format_tag(mds) or kind,
                "args": [], "mds": mds, "tok": tok, "shared": False, "x": 0, "y": 0, "hints": []}
        self.nodes[node_id] = node
        return node

    def _add_edge(self, src: str, dst: str, kind: str, when: str = "") -> None:
        self.edges.append({"id": len(self.edges), "src": src, "dst": dst, "kind": kind, "when": when, "args": [],
                           "callArgs": "", "loop": "", "count": "", "back": False})


def find_shape_problems(data: dict) -> list[str]:
    problems = [p for key, fields in SHAPES for p in _find_entry_problems(key, data.get(key, []), fields)]
    return problems + [f"rule how {r['how']}" for r in data.get("rules", []) if isinstance(r, dict)
                       and isinstance(r.get("how"), str) and r["how"] and r["how"] not in HOWS]


def _find_entry_problems(key: str, entries: object, fields: tuple[str, ...]) -> list[str]:
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        return [f"{key} is no list of objects"]
    return [f"{key} entry without {f}" for e in entries for f in fields if not isinstance(e.get(f), str) or not e[f]]


def _build_md_rows(rules: list[dict]) -> list[dict]:
    return [{"name": r["text"], "when": r.get("when", ""), "how": r["how"], "args": [], "tok": 0, "hints": []} for r in rules]


def _format_tag(mds: list[dict]) -> str:
    counts = [sum(md["how"] == how for md in mds) for how in HOWS]
    return " · ".join(f"{n} {how}d" for n, how in zip(counts, HOWS) if n)
