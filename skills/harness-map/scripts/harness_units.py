"""Finds the harness sources around an agent: rule md files, agent type files, hook scripts, and mod and plugin hooks."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skill-map" / "scripts"))
from units import Unit, find_hook_units, find_mod_units, find_plugin_units, read_json  # noqa: E402

# rule: a hook script that names sibling scripts in quotes runs them: each gets its own card, read with the dispatcher.
SCRIPT_NAME = re.compile(r"""["']([\w.-]+\.(?:py|sh|js|ts))["']""")
FRONTMATTER_NAME = re.compile(r"^name:\s*(.+?)\s*$", re.MULTILINE)
HOOK_FOLDER = "hooks"


def find_harness_units(root: Path) -> dict[str, Unit]:
    units = find_rule_units(root) + find_actor_units(root) + find_guard_units(root)
    return {u.name: u for u in units}


def find_rule_units(root: Path) -> list[Unit]:
    """Global CLAUDE.md, the active output style, and every md under `reference/`."""
    style = find_style_file(root)
    files = [root / "CLAUDE.md"] + ([style] if style else []) + sorted((root / "reference").rglob("*.md"))
    return [build_file_unit(root, "rules", p) for p in files if p.is_file()]


def find_style_file(root: Path) -> Path | None:
    """Style file whose name, or frontmatter `name:`, is the `outputStyle` of settings.json."""
    name = read_json(root / "settings.json").get("outputStyle")
    for path in sorted((root / "output-styles").glob("*.md")):
        found = FRONTMATTER_NAME.search(path.read_text(encoding="utf-8", errors="replace"))
        if name in (path.stem, found and found.group(1).strip("'\"")):
            return path
    return None


def find_actor_units(root: Path) -> list[Unit]:
    return [build_file_unit(root, "actor", p) for p in sorted((root / "agents").glob("*.md"))]


def build_file_unit(root: Path, kind: str, path: Path) -> Unit:
    """Name holds the path below root, `/` as `--`, so each file has its own fragment file."""
    rel = path.relative_to(root).as_posix()
    label = path.stem if kind == "actor" else rel
    return Unit(f"{kind}-{rel.replace('/', '--')}", kind, root, [path], label)


def find_guard_units(root: Path) -> list[Unit]:
    others = [u for u in find_mod_units(root) + find_plugin_units(root) if u.kind in ("mod", "plugin")]
    return merge_hook_units(root) + [u for u in map(strip_to_hook_files, others) if u.files or u.missing]


def merge_hook_units(root: Path) -> list[Unit]:
    """Script run both alone and through the dispatcher: one card, both events lists."""
    hooks: dict[str, Unit] = {}
    for unit in (u for hook in find_hook_units(root) for u in build_dispatcher_units(hook)):
        kept = hooks.setdefault(unit.name, unit)
        kept.events += [e for e in unit.events if e not in kept.events]
    return list(hooks.values())


def build_dispatcher_units(unit: Unit) -> list[Unit]:
    """A dispatcher's card is replaced by one card per script it runs; each unit reads that script and the dispatcher."""
    if not unit.files:
        return [unit]
    script = unit.files[0]
    names = dict.fromkeys(SCRIPT_NAME.findall(script.read_text(encoding="utf-8", errors="replace")))
    children = [script.parent / n for n in names if n != script.name and (script.parent / n).is_file()]
    if not children:
        return [unit]
    return [Unit(f"hook-{c.stem}", "hook", c.parent, [c, script], c.name, list(unit.events), list(unit.mcp)) for c in children]


def strip_to_hook_files(unit: Unit) -> Unit:
    """A mod or plugin guards agents only through its hooks; its other code is /skill-map's."""
    files = [p for p in unit.files if p.relative_to(unit.folder).parts[0] == HOOK_FOLDER]
    return Unit(unit.name, unit.kind, unit.folder, files, unit.label, unit.events, unit.mcp, unit.missing)
