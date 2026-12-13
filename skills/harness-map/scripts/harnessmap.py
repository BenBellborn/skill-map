"""CLI of /harness-map: `scan` lists stale harness fragments, `render` writes and opens the HTML harness map."""
import argparse
import sys
import webbrowser
from pathlib import Path

from harness_graph import build_harness
from harness_units import find_harness_units

import cost  # noqa: E402  (skill-map scripts, on the path through harness_units)
import layout  # noqa: E402
import skillmap  # noqa: E402

PAGE = skillmap.Page("Harness Map", skillmap.build_legend([
    ("actor", "agent"), ("limit", "limit"), ("hook", "hook"), ("mod", "mod"), ("plugin", "plugin"), ("shared", "skill"),
    ("rules", "rules md"), ("md", "md"), ("mcp", "MCP"), ("tool", "CLI tool")]),
    "Whole harness · click an agent for its moat: limits, hooks and rules around it · ■ enforced ○ suggested")


def run_cli(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="harnessmap")
    parser.add_argument("command", choices=["scan", "render"])
    parser.add_argument("--root", default=str(skillmap.CLAUDE_DIR))
    parser.add_argument("--cache", default="")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.root)
    cache = Path(args.cache) if args.cache else root / "cache" / "harness-map"
    if args.command == "scan":
        return run_scan(root, cache, args.full)
    return run_render(root, cache, not args.no_open)


def run_scan(root: Path, cache: Path, full: bool) -> int:
    """Skill-map scan lines plus the hook events, so the agent knows when a hook fires."""
    units = find_harness_units(root)
    lines = skillmap.find_stale_lines(root, cache, units, full)
    print("\n".join(f"{line}\t{','.join(units[line.split(chr(9), 1)[0]].events)}" for line in lines) or "none")
    return 0


def run_render(root: Path, cache: Path, open_page: bool) -> int:
    units = find_harness_units(root)
    fragments, problems = skillmap.load_fragments(root, cache, units)
    data = build_harness(root, units, fragments)
    problems += data.pop("problems")
    skillmap.clear_lwt(cache, fragments, {name for name, _ in problems})
    missing = data.pop("missing")
    data["problems"] = [build_problem(n, t) for n, t in problems if t not in skillmap.STALE_TEXTS] + missing
    write_page(cache, data, open_page)
    report_problems(problems, missing)
    return 1 if problems else 0


def report_problems(problems: list[tuple[str, str]], missing: list[dict]) -> None:
    print("\n".join([f"problem: {n}: {t}" for n, t in problems] + [f"missing: {m['skill']}: {m['text']}" for m in missing]))


def write_page(cache: Path, data: dict, open_page: bool) -> None:
    data["cost"] = {"agentBase": cost.AGENT_BASE_TOK, "msPerTok": cost.MS_PER_TOK}
    layout.apply_layout(data)
    page = cache / "harness-map.html"
    page.write_text(skillmap.build_page(data, PAGE), encoding="utf-8")
    if open_page:
        webbrowser.open(page.resolve().as_uri())
    print(page)


def build_problem(unit: str, text: str) -> dict:
    return {"skill": unit, "text": text, "node": f"{unit.split('-', 1)[0]}:{unit.split('-', 1)[1]}",
            "prompt": f"Run /harness-map: the map data of `{unit}` is faulty ({text}); the run reads that source again."}


if __name__ == "__main__":
    sys.exit(run_cli(sys.argv[1:]))
