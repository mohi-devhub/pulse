#!/usr/bin/env python3
"""Render a /pulse digest from structured JSON and save it to digests/.

Usage:
    digest.py < payload.json
    cat payload.json | python3 digest.py

Expects a JSON object on stdin shaped like:
{
  "project": "myproject",
  "date": "2026-07-01",                 # optional, defaults to today (UTC)
  "search_mode": "full_archive",        # or "recent", or a fallback note string
  "query": "(myproject OR \"my project\") -is:retweet",
  "influential_threshold": 10000,       # optional, default 10000 followers
  "mentions": [
    {
      "author_handle": "someuser",
      "author_followers": 12000,
      "author_verified": false,
      "category": "bug_report",         # bug_report | feature_request | praise |
                                         # question | noise | spam
      "paraphrase": "short third-person summary of what they said",
      "url": "https://x.com/someuser/status/123",
      "is_reply": true
    }
  ]
}

Writes digests/<project>-<date>.md and also prints the digest to stdout.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

CATEGORY_LABELS = {
    "bug_report": "Problems raised",
    "feature_request": "Suggestions",
    "question": "Questions",
    "praise": "Praise",
    "noise": "Noise / irrelevant",
    "spam": "Spam / promotional",
}
# Singular count-phrases for the one-line summary. Kept generic on purpose: a
# "problem raised" is a bug for a software project, a factual correction for a
# topic; a "suggestion" is a feature request for a project, an idea/ask for a topic.
SUMMARY_COUNT_LABELS = {
    "bug_report": "problem(s) raised",
    "feature_request": "suggestion(s)",
}
CATEGORY_ORDER = ["bug_report", "feature_request", "question", "praise", "noise", "spam"]
DEFAULT_INFLUENTIAL_THRESHOLD = 10000


def find_project_root() -> Path:
    for d in [Path.cwd()] + list(Path(__file__).resolve().parents):
        if (d / "pulse-config.json").is_file():
            return d
    return Path.cwd()


def fmt_followers(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M".replace(".0M", "M")
    if n >= 1000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return str(n)


def render_entry(m: dict) -> str:
    handle = m.get("author_handle", "unknown")
    followers = fmt_followers(m.get("author_followers", 0))
    verified = " (verified)" if m.get("author_verified") else ""
    paraphrase = m.get("paraphrase", "").strip()
    url = m.get("url", "")
    reply_tag = " [reply]" if m.get("is_reply") else ""
    return f"- **@{handle}** ({followers} followers{verified}){reply_tag}: {paraphrase} — {url}"


def render_digest(payload: dict) -> str:
    project = payload["project"]
    date = payload.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    search_mode = payload.get("search_mode", "unknown")
    query = payload.get("query", "")
    threshold = payload.get("influential_threshold", DEFAULT_INFLUENTIAL_THRESHOLD)
    mentions = payload.get("mentions") or []

    for m in mentions:
        m.setdefault("author_followers", 0)
        if m.get("category") not in CATEGORY_LABELS:
            m["category"] = "noise"
    mentions_sorted = sorted(mentions, key=lambda m: -m["author_followers"])

    counts = {c: 0 for c in CATEGORY_ORDER}
    for m in mentions:
        counts[m.get("category", "noise")] = counts.get(m.get("category", "noise"), 0) + 1

    influential = [
        m for m in mentions_sorted
        if m["author_followers"] >= threshold or m.get("author_verified")
    ]
    needs_attention = [
        m for m in mentions_sorted
        if m.get("category") in ("bug_report", "feature_request")
    ]

    lines = []
    lines.append(f"# /pulse digest: {project} — {date}")
    lines.append("")
    summary = (
        f"{len(mentions)} mentions found, "
        f"{counts.get('bug_report', 0)} {SUMMARY_COUNT_LABELS['bug_report']}, "
        f"{counts.get('feature_request', 0)} {SUMMARY_COUNT_LABELS['feature_request']}, "
        f"{len(influential)} from accounts with {fmt_followers(threshold)}+ followers "
        f"or verified"
    )
    lines.append(summary)
    lines.append("")
    lines.append(f"_Search mode: {search_mode}. Query: `{query}`_")
    lines.append("")

    lines.append("## Needs attention")
    lines.append("")
    if needs_attention:
        for m in needs_attention:
            lines.append(render_entry(m))
    else:
        lines.append("_Nothing here — no problems or suggestions raised this run._")
    lines.append("")

    lines.append("## Influential mentions")
    lines.append("")
    if influential:
        for m in influential:
            lines.append(render_entry(m))
    else:
        lines.append(f"_No mentions from accounts with {fmt_followers(threshold)}+ followers this run._")
    lines.append("")

    lines.append("## Full list")
    lines.append("")
    any_category = False
    for cat in CATEGORY_ORDER:
        cat_mentions = [m for m in mentions_sorted if m.get("category") == cat]
        if not cat_mentions:
            continue
        any_category = True
        lines.append(f"### {CATEGORY_LABELS[cat]} ({len(cat_mentions)})")
        lines.append("")
        for m in cat_mentions:
            lines.append(render_entry(m))
        lines.append("")
    if not any_category:
        lines.append("_No mentions found this run._")
        lines.append("")

    return "\n".join(lines)


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"error: stdin is not valid JSON: {e}", file=sys.stderr)
        sys.exit(1)

    if not isinstance(payload, dict) or not payload.get("project"):
        print('error: payload must be a JSON object with a non-empty "project" field', file=sys.stderr)
        sys.exit(1)

    if not isinstance(payload.get("mentions", []), list):
        print('error: "mentions" must be a list if present', file=sys.stderr)
        sys.exit(1)

    digest_md = render_digest(payload)

    project = payload["project"]
    date = payload.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    out_dir_override = os.environ.get("PULSE_DIGESTS_DIR")
    out_dir = Path(out_dir_override) if out_dir_override else find_project_root() / "digests"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{project}-{date}.md"
    out_path.write_text(digest_md)

    print(digest_md)
    print(f"\n[saved to {out_path}]", file=sys.stderr)


if __name__ == "__main__":
    main()
