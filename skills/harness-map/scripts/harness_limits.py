"""Limits the harness enforces with no agent read: settings, permissions, policy, and agent type frontmatter."""
import re
from pathlib import Path

FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---", re.DOTALL)
LIMIT_KEYS = ("tools", "disallowedTools", "model", "effort", "permissionMode", "maxTurns")
SERVER_TOOL = re.compile(r"^mcp__((?:[A-Za-z0-9-]|_(?!_))+)__")


def build_limit_cards(settings: dict, policy: dict) -> list[tuple[str, str, list[dict]]]:
    cards = [("limit:permissions", "permissions", build_permission_rules(settings.get("permissions"))),
             ("limit:settings", "settings", build_model_rules(settings) + build_setting_rules(settings)),
             ("limit:policy", "policy limits", build_policy_rules(policy))]
    return [card for card in cards if card[2]]


def read_actor_limits(path: Path) -> list[dict]:
    """Agent type frontmatter the harness enforces: its tool list, model, effort and permission mode."""
    found = FRONTMATTER.match(path.read_text(encoding="utf-8", errors="replace"))
    lines = found.group(1).splitlines() if found else []
    pairs = (line.split(":", 1) for line in lines if ":" in line)
    return [build_rule(f"{key}: {format_tools(value.strip())}", "frontmatter")
            for key, value in ((k.strip(), v) for k, v in pairs) if key in LIMIT_KEYS]


def format_tools(value: str) -> str:
    return ", ".join(merge_server_tools([t.strip() for t in value.split(",")]))


def build_permission_rules(permissions: object) -> list[dict]:
    if not isinstance(permissions, dict):
        return []
    mode = permissions.get("defaultMode")
    rules = [build_rule(f"mode {mode}", "defaultMode")] if isinstance(mode, str) else []
    for key, how in (("deny", "enforce"), ("ask", "enforce"), ("allow", "allow")):
        entries = permissions.get(key)
        if isinstance(entries, list):
            rules += [{"text": f"{key} {text}", "how": how, "when": ""} for text in merge_server_tools([str(e) for e in entries])]
    return rules


def merge_server_tools(entries: list[str]) -> list[str]:
    """Two or more tools of one MCP server fold into `mcp <server> (<n>)`."""
    groups: dict[str, list[str]] = {}
    for entry in entries:
        found = SERVER_TOOL.match(entry)
        groups.setdefault(found.group(1) if found else entry, []).append(entry)
    return [f"mcp {key} ({len(group)})" if len(group) > 1 else group[0] for key, group in groups.items()]


def build_model_rules(settings: dict) -> list[dict]:
    rules = [build_rule(f"model {settings['model']}", "main session")] if "model" in settings else []
    for model, values in get_dict(settings, "modelSettings").items():
        rules += [build_rule(f"{model} {k} {v}", "modelSettings") for k, v in (values.items() if isinstance(values, dict) else [])]
    return rules


def build_setting_rules(settings: dict) -> list[dict]:
    rules = [build_rule(f"compact at {settings['autoCompactWindow']} tok", "autoCompactWindow")] \
        if "autoCompactWindow" in settings else []
    off = [k for k, v in get_dict(settings, "skillOverrides").items() if v == "off"]
    if off:
        rules.append(build_rule(f"{len(off)} skills off", "skillOverrides"))
    return rules + [build_rule(f"{k}={v}", "env") for k, v in get_dict(settings, "env").items()]


def build_policy_rules(policy: dict) -> list[dict]:
    return [build_rule(f"no {name.removeprefix('allow_').replace('_', ' ')}", "organization")
            for name, value in get_dict(policy, "restrictions").items() if isinstance(value, dict) and value.get("allowed") is False]


def get_dict(data: dict, key: str) -> dict:
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def build_rule(text: str, when: str) -> dict:
    return {"text": text, "how": "enforce", "when": when}
