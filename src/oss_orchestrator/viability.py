"""
Issue viability filter.

A welcoming label is not enough: busy upstreams get claimed within days, gate outside PRs behind
specific labels, and keep some work internal. `assess` says why an issue is not open to you, or
None when it is.
"""

from __future__ import annotations

import re
from typing import Any

MAINTAINERS = {"OWNER", "MEMBER", "COLLABORATOR"}

BLOCKING_LABEL = re.compile(
    # "needs contributor/PR/help/fix" invite outside work; "triaged" and "triage/accepted" mean done
    r"needs(?!.?(contributor|pr\b|help|fix))|\btriage\b(?!/)|untriaged|for.?maintainers|\binternal\b"
    r"|deferred|blocked|wont.?fix|won't|duplicate|stale|question|discussion|on.?hold|not.?ready",
    re.IGNORECASE,
)
WELCOMING_LABEL = re.compile(
    r"good.?first|help.?wanted|accepted|ready.?for|contributions?.?welcome|bug.?verified|confirmed|easy",
    re.IGNORECASE,
)
CLAIM = re.compile(
    r"(i('m| am)|i'?ve been|we('re| are)) (now |currently |already )?working on (this|it)"
    r"|(?<!anyone )(?<!someone )(?<!anybody )working on (this|it)\b(?!\s*\?)|i('m| am) on (it|this)"
    r"|i('ll| will) (take (this|it)|pick (this|it) up|work on (this|it)|fix (this|it|the (bug|issue))"
    r"|(open|submit|send|raise) (a |the )?pr|implement (this|it))|can (take|pick up|work on) (this|it)"
    r"|(happy|planning|going) to (open|submit|send|pick|take|work|fix|implement)"
    r"|(would|'d) (like|love) to (take|work|pick|fix|tackle|implement|add|submit|open)"
    r"|take (this|it) on|(?<!n't )assign (this |it )?to me|can i (work|take|pick)"
    r"|started (a branch|on (this|it)|working on)|have a (fix|patch|pr|branch)|fix (is )?ready"
    r"|pr (is )?(incoming|coming|up)|opened a pr",
    re.IGNORECASE,
)
INTERNAL = re.compile(
    r"internal (team|member)|already working|(we('re| are)|team is) working on|handled internally"
    r"|not accepting",
    re.IGNORECASE,
)


def _nodes(issue: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return (issue.get(key) or {}).get("nodes") or []


def _login(item: dict[str, Any]) -> str:
    return (item.get("author") or {}).get("login", "")


def assess(issue: dict[str, Any], me: str, ready_labels: list[str] | None = None) -> str | None:
    """
    Say why an issue is not open to `me`, or return None if it is.

    Args:
        issue: Issue node from `gh.get_issue_viability_data`.
        me: Login of the authenticated user; their own claims and assignments don't block.
        ready_labels: Labels the repo requires before it takes outside PRs (e.g. inspect_ai's
            `accepted`). When set, one of them is required; otherwise a welcoming label or any
            maintainer involvement is enough.

    Returns:
        A short reason the issue is not viable, or None.
    """
    for assignee in _nodes(issue, "assignees"):
        if assignee.get("login") != me:
            return f"assigned to {assignee.get('login')}"

    labels = [label.get("name", "") for label in _nodes(issue, "labels")]
    ready = {label.lower() for label in ready_labels or []}
    for label in labels:
        if label.lower() not in ready and BLOCKING_LABEL.search(label):
            return f"label {label}"

    for event in _nodes(issue, "timelineItems"):
        pr = event.get("source") or {}
        if pr.get("state") == "OPEN":
            return f"open PR #{pr.get('number')}"

    author = _login(issue)
    if author != me and CLAIM.search(issue.get("body") or ""):
        return f"claimed by {author}"

    comments = _nodes(issue, "comments")
    for comment in comments:
        who, text = _login(comment), comment.get("body") or ""
        if comment.get("authorAssociation") in MAINTAINERS and INTERNAL.search(text):
            return "maintainer: internal"
        if who != me and CLAIM.search(text):
            return f"claimed by {who} on {(comment.get('createdAt') or '')[:10]}"

    if ready_labels:
        if ready & {label.lower() for label in labels}:
            return None
        return f"missing label {' or '.join(ready_labels)}"

    engaged = issue.get("authorAssociation") in MAINTAINERS or any(
        c.get("authorAssociation") in MAINTAINERS for c in comments
    )
    if engaged or any(WELCOMING_LABEL.search(label) for label in labels):
        return None
    return "no maintainer signal"
