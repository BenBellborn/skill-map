"""Tests for harnessmap.py: `python -m pytest -q skills/harness-map/scripts`."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harnessmap  # noqa: E402

DISPATCHER = "~/.claude/hooks/run.py"
DATA_START = '<script id="data" type="application/json">'


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def hook(event: str, command: str, matcher: str = "") -> dict:
    return {event: [{"matcher": matcher, "hooks": [{"type": "command", "command": command}]}]}


def make_tree(tmp: Path, settings: dict | None = None) -> tuple[Path, Path]:
    root, cache = tmp / "claude", tmp / "cache"
    write(root / "CLAUDE.md", "global rules")
    write(root / "reference/codemap.md", "x" * 400)
    write(root / "output-styles/brief.md", "---\nname: Brief\n---\nshort")
    write(root / "output-styles/long.md", "---\nname: Long\n---\nlong")
    write(root / "agents/fix-worker.md", "---\nname: fix-worker\ntools: Bash, Read, mcp__codemap__a, mcp__codemap__b\n"
                                         "model: opus\ncolor: red\n---\nwork the batch")
    write(root / "hooks/run.py", 'for name in ("guard_a.py", "guard_b.py"): run(name)')
    write(root / "hooks/guard_a.py", "deny")
    write(root / "hooks/guard_b.py", "nudge")
    base = {"outputStyle": "Brief", "hooks": {**hook("PreToolUse", f"python {DISPATCHER}", "Bash"),
                                              **hook("Stop", "python ~/.claude/hooks/guard_b.py")}}
    write(root / "settings.json", json.dumps({**base, **(settings or {})}))
    return root, cache


def scan_lines(root: Path, cache: Path, capsys) -> dict[str, list[str]]:
    assert harnessmap.run_cli(["scan", "--root", str(root), "--cache", str(cache)]) == 0
    return {line.split("\t")[0]: line.split("\t") for line in capsys.readouterr().out.splitlines()}


def fragment(cache: Path, unit: str, **fields) -> None:
    write(cache / "skills" / f"{unit}.json", json.dumps({"unit": unit, "summary": "", "applies": [], "rules": [],
                                                         "loads": [], **fields}))


def render(root: Path, cache: Path, capsys) -> tuple[int, dict, str]:
    code = harnessmap.run_cli(["render", "--root", str(root), "--cache", str(cache), "--no-open"])
    out = capsys.readouterr().out
    page = (cache / "harness-map.html").read_text(encoding="utf-8")
    data = json.loads(page.split(DATA_START, 1)[1].split("</script>", 1)[0])
    return code, data, out


def edges_of(data: dict) -> set[tuple[str, str, str]]:
    return {(e["src"], e["dst"], e["kind"]) for e in data["edges"]}


def node(data: dict, node_id: str) -> dict:
    return next(n for n in data["nodes"] if n["id"] == node_id)


def all_fragments(cache: Path) -> None:
    for unit in ("rules-CLAUDE.md", "rules-output-styles--brief.md", "rules-reference--codemap.md",
                 "actor-agents--fix-worker.md", "hook-guard_a", "hook-guard_b"):
        fragment(cache, unit)


def test_scan_lists_rules_files_active_style_and_agent_types(tmp_path, capsys):
    # HARNESSMAP-1.1, HARNESSMAP-1.2
    root, cache = make_tree(tmp_path)
    lines = scan_lines(root, cache, capsys)
    assert {"rules-CLAUDE.md", "rules-output-styles--brief.md", "rules-reference--codemap.md",
            "actor-agents--fix-worker.md"} <= lines.keys()
    assert "rules-output-styles--long.md" not in lines


def test_scan_splits_dispatcher_into_one_unit_per_script_it_runs(tmp_path, capsys):
    # HARNESSMAP-1.3
    root, cache = make_tree(tmp_path)
    lines = scan_lines(root, cache, capsys)
    assert "hook-run" not in lines
    assert lines["hook-guard_a"][2] == "guard_a.py,run.py"
    assert lines["hook-guard_a"][-1] == "PreToolUse"


def test_scan_merges_events_of_script_run_alone_and_by_dispatcher(tmp_path, capsys):
    # HARNESSMAP-1.4
    root, cache = make_tree(tmp_path)
    assert set(scan_lines(root, cache, capsys)["hook-guard_b"][-1].split(",")) == {"PreToolUse", "Stop"}


def test_scan_lists_only_hook_files_of_a_mod(tmp_path, capsys):
    # HARNESSMAP-1.5
    root, cache = make_tree(tmp_path)
    write(root / "mods/pane/.claude-plugin/plugin.json", "{}")
    write(root / "mods/pane/hooks/guard.py", "deny")
    write(root / "mods/pane/ui/panel.py", "draw")
    assert scan_lines(root, cache, capsys)["mod-pane"][2] == "hooks/guard.py"


def test_scan_skips_fresh_fragments(tmp_path, capsys):
    root, cache = make_tree(tmp_path)
    all_fragments(cache)
    assert capsys.readouterr().out == "" and scan_lines(root, cache, capsys) == {"none": ["none"]}


def test_render_builds_limit_cards_enforced_on_both_actors(tmp_path, capsys):
    # HARNESSMAP-2.5, HARNESSMAP-3.1, HARNESSMAP-3.2
    permissions = {"defaultMode": "plan", "deny": ["Bash(rm:*)"], "allow": ["mcp__mem__a", "mcp__mem__b", "Read"]}
    root, cache = make_tree(tmp_path, {"permissions": permissions, "model": "opus"})
    write(root / "policy-limits.json", json.dumps({"restrictions": {"allow_web_fetch": {"allowed": False}}}))
    all_fragments(cache)
    code, data, _ = render(root, cache, capsys)
    assert code == 0
    texts = [md["name"] for md in node(data, "limit:permissions")["mds"]]
    assert texts == ["mode plan", "deny Bash(rm:*)", "allow mcp mem (2)", "allow Read"]
    assert [md["name"] for md in node(data, "limit:policy")["mds"]] == ["no web fetch"]
    assert {("actor:main", "limit:settings", "enforce"), ("actor:subagent", "limit:settings", "enforce")} <= edges_of(data)


def test_render_draws_applies_loads_and_actor_limits(tmp_path, capsys):
    # HARNESSMAP-2.1, HARNESSMAP-2.2, HARNESSMAP-2.3, HARNESSMAP-2.4, HARNESSMAP-2.6, HARNESSMAP-3.2
    root, cache = make_tree(tmp_path)
    all_fragments(cache)
    fragment(cache, "hook-guard_a", applies=[{"to": "all", "when": "PreToolUse Bash"}],
             rules=[{"text": "deny sed -i", "how": "enforce", "when": ""}],
             loads=[{"md": "~/.claude/reference/codemap.md", "when": "deny names it"}])
    fragment(cache, "rules-CLAUDE.md", applies=[{"to": "fix-worker"}],
             rules=[{"text": "read questions.md", "how": "suggest", "when": ""}])
    code, data, _ = render(root, cache, capsys)
    assert code == 0
    hook_id, rules_id, actor_id = (node(data, n)["id"] for n in
                                   ("hook:guard_a", "rules:CLAUDE.md", "actor:agents--fix-worker.md"))
    assert {("actor:main", hook_id, "enforce"), ("actor:subagent", hook_id, "enforce"),
            (hook_id, "rules:reference--codemap.md", "load"), (actor_id, rules_id, "suggest"),
            (actor_id, "actor:subagent", "inherit"), ("actor:main", "rules:output-styles--brief.md", "suggest"),
            ("actor:main", rules_id, "suggest"), ("actor:subagent", rules_id, "suggest")} \
        <= edges_of(data)
    assert [md["name"] for md in node(data, actor_id)["mds"]] == ["tools: Bash, Read, mcp codemap (2)", "model: opus"]
    assert node(data, hook_id)["tag"] == "1 enforced"
    assert not {"limit:permissions", "limit:policy"} & {n["id"] for n in data["nodes"]}


def test_render_reports_bad_fragment_shape_and_unknown_targets(tmp_path, capsys):
    # HARNESSMAP-5.1, HARNESSMAP-5.2
    root, cache = make_tree(tmp_path)
    all_fragments(cache)
    fragment(cache, "hook-guard_a", rules=[{"text": "x", "how": "maybe"}])
    fragment(cache, "hook-guard_b", applies=[{"to": "nobody"}], loads=[{"md": "~/.claude/gone.md"}])
    code, data, out = render(root, cache, capsys)
    assert code == 1
    assert "problem: hook-guard_a: rule how maybe" in out
    assert {"problem: hook-guard_b: unknown actor nobody", "problem: hook-guard_b: unknown md ~/.claude/gone.md"} \
        <= set(out.splitlines())
    assert "hook:guard_a" not in {n["id"] for n in data["nodes"]}


def test_render_draws_builtin_agent_type_named_by_fragment(tmp_path, capsys):
    # HARNESSMAP-2.7
    root, cache = make_tree(tmp_path)
    all_fragments(cache)
    fragment(cache, "hook-guard_a", applies=[{"to": "Explore"}, {"to": "Explore", "when": "Stop"}])
    code, data, _ = render(root, cache, capsys)
    assert code == 0
    assert sorted(e for e in edges_of(data) if e[0] == "actor:builtin-Explore") == [("actor:builtin-Explore", "actor:subagent", "inherit"), ("actor:builtin-Explore", "hook:guard_a", "suggest")]
    assert sum(e["src"] == "actor:builtin-Explore" and e["kind"] == "inherit" for e in data["edges"]) == 1


def test_render_links_bare_tool_hook_to_actor_its_event_fires_for(tmp_path, capsys):
    # HARNESSMAP-4.1
    root, cache = make_tree(tmp_path)
    settings = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    settings["hooks"].update(hook("SubagentStart", "command -v python >/dev/null && python -V"))
    write(root / "settings.json", json.dumps(settings))
    all_fragments(cache)
    _, data, _ = render(root, cache, capsys)
    bare = [(s, d) for s, d, k in edges_of(data) if d == "hook:python"]
    assert bare == [("actor:subagent", "hook:python")]


def test_render_page_has_harness_title_and_actor_legend(tmp_path, capsys):
    # HARNESSMAP-6.1
    root, cache = make_tree(tmp_path)
    all_fragments(cache)
    render(root, cache, capsys)
    page = (cache / "harness-map.html").read_text(encoding="utf-8")
    assert "<title>Harness Map</title>" in page and 'data-kind="k-actor"' in page
    assert "/*HINT*/" not in page and "<!--LEGEND-->" not in page
