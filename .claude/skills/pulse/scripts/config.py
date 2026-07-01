#!/usr/bin/env python3
"""Load pulse-config.json and build a scoped X search query for a project.

Usage:
    config.py list                 print available project names as JSON
    config.py query <project>      print {"query": ..., "github": ..., ...} as JSON
"""
import json
import os
import sys
from pathlib import Path


def find_config_path() -> Path:
    env_path = os.environ.get("PULSE_CONFIG")
    if env_path:
        return Path(env_path)

    candidates = [Path.cwd()] + list(Path(__file__).resolve().parents)
    for d in candidates:
        p = d / "pulse-config.json"
        if p.is_file():
            return p

    raise FileNotFoundError(
        "Could not find pulse-config.json in the current directory or any "
        "parent of this script. Set PULSE_CONFIG=/path/to/pulse-config.json "
        "or run pulse from the project root."
    )


def load_config() -> dict:
    path = find_config_path()
    try:
        with path.open() as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} is not valid JSON: {e}") from e

    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object at the top level")

    return {k: v for k, v in data.items() if not k.startswith("_")}


def build_query(project: str, project_cfg: dict) -> str:
    if not isinstance(project_cfg, dict):
        raise ValueError(f"project '{project}' must be a JSON object")

    search_terms = project_cfg.get("search_terms")
    if not isinstance(search_terms, list) or not search_terms:
        raise ValueError(f"project '{project}' needs a non-empty 'search_terms' list")

    term_clause = "(" + " OR ".join(search_terms) + ")"

    if project_cfg.get("require_context"):
        context_terms = project_cfg.get("context_terms") or []
        if not context_terms:
            raise ValueError(
                f"project '{project}' has require_context=true but no context_terms"
            )
        context_clause = "(" + " OR ".join(context_terms) + ")"
        return f"{term_clause} {context_clause} -is:retweet"

    return f"{term_clause} -is:retweet"


def fail(message: str):
    print(json.dumps({"error": message}))
    sys.exit(1)


def main():
    if len(sys.argv) < 2:
        print("usage: config.py list | config.py query <project>", file=sys.stderr)
        sys.exit(2)

    try:
        cfg = load_config()
    except (FileNotFoundError, ValueError) as e:
        fail(str(e))
        return

    cmd = sys.argv[1]

    if cmd == "list":
        print(json.dumps(sorted(cfg.keys())))
        return

    if cmd == "query":
        if len(sys.argv) < 3:
            print("usage: config.py query <project>", file=sys.stderr)
            sys.exit(2)
        project = sys.argv[2]
        if project not in cfg:
            print(json.dumps({
                "error": f"unknown project '{project}'",
                "available": sorted(cfg.keys()),
            }))
            sys.exit(1)
        project_cfg = cfg[project]
        try:
            query = build_query(project, project_cfg)
        except ValueError as e:
            fail(str(e))
            return
        print(json.dumps({
            "project": project,
            "query": query,
            "context_terms": project_cfg.get("context_terms", []),
            "require_context": bool(project_cfg.get("require_context", False)),
            "github": project_cfg.get("github"),
        }))
        return

    print(f"unknown command '{cmd}'", file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    main()
