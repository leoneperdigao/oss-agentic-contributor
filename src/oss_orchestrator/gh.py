"""
GitHub CLI wrapper for OSS Orchestrator.

Provides safe, typed wrappers around the `gh` CLI tool.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Any

from .utils import log_debug, sanitize_for_log


class GitHubError(Exception):
    """Raised when a GitHub CLI operation fails."""

    pass


class GitHubAuthError(GitHubError):
    """Raised when GitHub authentication is missing or invalid."""

    pass


@dataclass
class Issue:
    """Represents a GitHub issue."""

    number: int
    title: str
    url: str
    state: str
    labels: list[str]
    author: str
    created_at: str
    updated_at: str
    body: str = ""
    comments: int = 0
    reactions_total: int = 0
    reactions_plus1: int = 0
    reactions_heart: int = 0

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Issue:
        """Create Issue from GitHub API JSON response."""
        labels = []
        for label in data.get("labels", []):
            if isinstance(label, dict):
                labels.append(label.get("name", ""))
            else:
                labels.append(str(label))

        # Parse reactions - can be dict with counts or totalCount
        reactions = data.get("reactionGroups", []) or data.get("reactions", {})
        reactions_total = 0
        reactions_plus1 = 0
        reactions_heart = 0

        if isinstance(reactions, list):
            # reactionGroups format: [{"content": "THUMBS_UP", "users": {"totalCount": N}}, ...]
            for group in reactions:
                count = group.get("users", {}).get("totalCount", 0)
                reactions_total += count
                if group.get("content") == "THUMBS_UP":
                    reactions_plus1 = count
                elif group.get("content") == "HEART":
                    reactions_heart = count
        elif isinstance(reactions, dict):
            # Simple format: {"totalCount": N} or {"+1": N, "heart": N, ...}
            reactions_total = reactions.get("totalCount", 0)
            reactions_plus1 = reactions.get("+1", 0)
            reactions_heart = reactions.get("heart", 0)

        # Parse comments - can be list of comment objects or an integer count
        comments_data = data.get("comments", 0)
        if isinstance(comments_data, list):
            comments_count = len(comments_data)
        else:
            comments_count = int(comments_data) if comments_data else 0

        return cls(
            number=data.get("number", 0),
            title=data.get("title", ""),
            url=data.get("url", data.get("html_url", "")),
            state=data.get("state", ""),
            labels=labels,
            author=data.get("author", {}).get("login", "")
            if isinstance(data.get("author"), dict)
            else str(data.get("author", "")),
            created_at=data.get("createdAt", data.get("created_at", "")),
            updated_at=data.get("updatedAt", data.get("updated_at", "")),
            body=data.get("body", ""),
            comments=comments_count,
            reactions_total=reactions_total,
            reactions_plus1=reactions_plus1,
            reactions_heart=reactions_heart,
        )

    def popularity_score(self) -> float:
        """Calculate a popularity score for the issue.

        Higher scores indicate more community interest/attention needed.

        Factors:
        - Reactions (👍, ❤️) weighted 2x
        - Comments weighted 1x
        - Age bonus: older unresolved issues get slight boost
        """
        from datetime import datetime

        score = 0.0

        # Reactions are strong signals of interest
        score += int(self.reactions_plus1 or 0) * 2.0
        score += int(self.reactions_heart or 0) * 2.0
        other_reactions = int(self.reactions_total or 0) - int(self.reactions_plus1 or 0) - int(self.reactions_heart or 0)
        score += max(0, other_reactions) * 1.0

        # Comments indicate discussion/interest
        score += int(self.comments or 0) * 1.0

        # Age bonus: older issues that are still open need attention
        try:
            created = datetime.fromisoformat(self.created_at.replace("Z", "+00:00"))
            age_days = (datetime.now(created.tzinfo) - created).days
            score += min(age_days / 30, 6)  # Up to 6 points for 6+ months old
        except (ValueError, AttributeError):
            pass

        return round(score, 1)


@dataclass
class Fork:
    """Represents a GitHub fork."""

    owner: str
    name: str
    full_name: str
    clone_url: str
    ssh_url: str
    parent_owner: str
    parent_name: str

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Fork:
        """Create Fork from GitHub API JSON response."""
        parent = data.get("parent", {})
        owner_data = data.get("owner", {})

        return cls(
            owner=owner_data.get("login", "") if isinstance(owner_data, dict) else str(owner_data),
            name=data.get("name", ""),
            full_name=data.get("full_name", data.get("nameWithOwner", "")),
            clone_url=data.get("clone_url", data.get("url", "")),
            ssh_url=data.get("ssh_url", data.get("sshUrl", "")),
            parent_owner=parent.get("owner", {}).get("login", "") if parent else "",
            parent_name=parent.get("name", "") if parent else "",
        )


def run_gh(
    args: list[str],
    capture_output: bool = True,
    check: bool = True,
    cwd: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """
    Run a GitHub CLI command safely.

    Args:
        args: Command arguments (without 'gh' prefix).
        capture_output: Whether to capture stdout/stderr.
        check: Whether to raise on non-zero exit code.
        cwd: Working directory for the command.

    Returns:
        CompletedProcess with command results.

    Raises:
        GitHubAuthError: If authentication is required but missing.
        GitHubError: If the command fails.
    """
    cmd = ["gh"] + args
    log_debug("Running: gh %s", " ".join(args))

    try:
        result = subprocess.run(
            cmd,
            capture_output=capture_output,
            text=True,
            check=False,
            cwd=cwd,
        )

        if result.returncode != 0:
            stderr = sanitize_for_log(result.stderr) if result.stderr else ""

            # Check for auth errors
            if "authentication" in stderr.lower() or "gh auth login" in stderr.lower():
                raise GitHubAuthError("GitHub CLI authentication required. Run: gh auth login")

            if check:
                raise GitHubError(f"GitHub CLI command failed: {stderr}")

        return result

    except FileNotFoundError:
        raise GitHubError("GitHub CLI (gh) not found. Please install it: https://cli.github.com/")


def check_auth() -> bool:
    """
    Check if the GitHub CLI is authenticated.

    Returns:
        True if authenticated, False otherwise.
    """
    try:
        result = run_gh(["auth", "status"], check=False)
        return result.returncode == 0
    except GitHubError:
        return False


def get_authenticated_user() -> str:
    """
    Get the username of the authenticated GitHub user.

    Returns:
        GitHub username.

    Raises:
        GitHubAuthError: If not authenticated.
    """
    try:
        result = run_gh(["api", "user", "--jq", ".login"])
        return result.stdout.strip()
    except GitHubError as e:
        raise GitHubAuthError(f"Failed to get authenticated user: {e}")


def get_issues_with_linked_prs(repo: str, issue_numbers: list[int]) -> set[int]:
    """
    Check which issues have linked pull requests.

    Uses GitHub GraphQL API to check for cross-referenced PRs.

    Args:
        repo: Repository in "owner/repo" format.
        issue_numbers: List of issue numbers to check.

    Returns:
        Set of issue numbers that have linked PRs.
    """
    if not issue_numbers:
        return set()

    owner, name = repo.split("/")
    issues_with_prs: set[int] = set()

    # Process in batches to avoid query size limits
    batch_size = 20
    for i in range(0, len(issue_numbers), batch_size):
        batch = issue_numbers[i : i + batch_size]

        # Build GraphQL query for batch
        issue_queries = []
        for idx, num in enumerate(batch):
            issue_queries.append(
                f"""
                issue{idx}: issue(number: {num}) {{
                    number
                    timelineItems(itemTypes: [CROSS_REFERENCED_EVENT], first: 5) {{
                        nodes {{
                            ... on CrossReferencedEvent {{
                                source {{
                                    ... on PullRequest {{
                                        number
                                        state
                                    }}
                                }}
                            }}
                        }}
                    }}
                }}
                """
            )

        query = f"""
        query {{
            repository(owner: "{owner}", name: "{name}") {{
                {"".join(issue_queries)}
            }}
        }}
        """

        try:
            result = run_gh(["api", "graphql", "-f", f"query={query}"])
            data = json.loads(result.stdout)

            repo_data = data.get("data", {}).get("repository", {})
            for idx in range(len(batch)):
                issue_data = repo_data.get(f"issue{idx}", {})
                if not issue_data:
                    continue

                issue_num = issue_data.get("number")
                timeline = issue_data.get("timelineItems", {}).get("nodes", [])

                for event in timeline:
                    source = event.get("source", {})
                    if source and source.get("number"):
                        # Has a linked PR
                        issues_with_prs.add(issue_num)
                        break

        except (GitHubError, json.JSONDecodeError) as e:
            log_debug(f"Failed to check linked PRs for batch: {e}")
            # Continue with other batches

    return issues_with_prs


VIABILITY_FIELDS = """
    number
    author { login }
    authorAssociation
    body
    assignees(first: 10) { nodes { login } }
    labels(first: 30) { nodes { name } }
    comments(last: 50) { nodes { author { login } authorAssociation body createdAt } }
    timelineItems(itemTypes: [CROSS_REFERENCED_EVENT], last: 50) {
        nodes { ... on CrossReferencedEvent { source { ... on PullRequest { number state } } } }
    }
"""


def get_issue_viability_data(repo: str, issue_numbers: list[int]) -> dict[int, dict[str, Any]]:
    """
    Fetch what `viability.assess` needs for each issue: assignees, labels, comments, linked PRs.

    Args:
        repo: Repository in "owner/repo" format.
        issue_numbers: Issue numbers to fetch.

    Returns:
        Issue nodes keyed by number. A batch that fails is left out, so callers can fail closed.
    """
    owner, name = repo.split("/")
    found: dict[int, dict[str, Any]] = {}
    batch_size = 10  # 50 comments and 50 events per issue; keeps each query well under GitHub's limits
    for i in range(0, len(issue_numbers), batch_size):
        batch = issue_numbers[i : i + batch_size]
        parts = "".join(f"i{num}: issue(number: {num}) {{ {VIABILITY_FIELDS} }}\n" for num in batch)
        query = f'query {{ repository(owner: "{owner}", name: "{name}") {{ {parts} }} }}'
        try:
            result = run_gh(["api", "graphql", "-f", f"query={query}"])
            repo_data = (json.loads(result.stdout).get("data") or {}).get("repository") or {}
        except (GitHubError, json.JSONDecodeError) as e:
            log_debug(f"Failed to fetch viability data for batch: {e}")
            continue
        for num in batch:
            if repo_data.get(f"i{num}"):
                found[num] = repo_data[f"i{num}"]
    return found


def list_issues(
    repo: str,
    labels: list[str] | None = None,
    state: str = "open",
    limit: int = 30,
    sort: str = "updated",
) -> list[Issue]:
    """
    List issues from a GitHub repository.

    Args:
        repo: Repository in "owner/repo" format.
        labels: Filter by labels.
        state: Issue state ("open", "closed", "all").
        limit: Maximum number of issues to return.
        sort: Sort field ("created", "updated", "comments").

    Returns:
        List of Issue objects.
    """
    args = [
        "issue",
        "list",
        "-R",
        repo,
        "--state",
        state,
        "--limit",
        str(limit),
        "--json",
        "number,title,url,state,labels,author,createdAt,updatedAt,body,comments,reactionGroups",
    ]

    if labels:
        for label in labels:
            args.extend(["--label", label])

    result = run_gh(args)

    try:
        data = json.loads(result.stdout)
        return [Issue.from_json(item) for item in data]
    except json.JSONDecodeError as e:
        raise GitHubError(f"Failed to parse issue list: {e}")


def get_issue(repo: str, number: int) -> Issue:
    """
    Get details of a specific issue.

    Args:
        repo: Repository in "owner/repo" format.
        number: Issue number.

    Returns:
        Issue object.
    """
    args = [
        "issue",
        "view",
        str(number),
        "-R",
        repo,
        "--json",
        "number,title,url,state,labels,author,createdAt,updatedAt,body,comments",
    ]

    result = run_gh(args)

    try:
        data = json.loads(result.stdout)
        return Issue.from_json(data)
    except json.JSONDecodeError as e:
        raise GitHubError(f"Failed to parse issue: {e}")


def get_fork(upstream: str) -> Fork | None:
    """
    Get the authenticated user's fork of a repository.

    Args:
        upstream: Upstream repository in "owner/repo" format.

    Returns:
        Fork object if found, None otherwise.
    """
    user = get_authenticated_user()
    repo_name = upstream.split("/")[1]
    fork_repo = f"{user}/{repo_name}"

    try:
        result = run_gh(
            [
                "repo",
                "view",
                fork_repo,
                "--json",
                "owner,name,nameWithOwner,url,sshUrl,parent",
            ],
            check=False,
        )

        if result.returncode != 0:
            return None

        data = json.loads(result.stdout)

        # Verify it's actually a fork of the upstream
        parent = data.get("parent")
        if parent:
            parent_full = f"{parent.get('owner', {}).get('login', '')}/{parent.get('name', '')}"
            if parent_full.lower() != upstream.lower():
                log_debug(
                    "Found repo %s but it's a fork of %s, not %s",
                    fork_repo,
                    parent_full,
                    upstream,
                )
                return None

        return Fork.from_json(data)

    except (GitHubError, json.JSONDecodeError) as e:
        log_debug("Failed to get fork info: %s", e)
        return None


def create_fork(upstream: str) -> Fork:
    """
    Create a fork of a repository.

    Args:
        upstream: Repository to fork in "owner/repo" format.

    Returns:
        Fork object for the created fork.

    Raises:
        GitHubError: If fork creation fails.
    """
    # Check if fork already exists
    existing = get_fork(upstream)
    if existing:
        log_debug("Fork already exists: %s", existing.full_name)
        return existing

    # Create the fork (gh repo fork doesn't support --json)
    run_gh(
        [
            "repo",
            "fork",
            upstream,
            "--clone=false",
        ],
        check=True,
    )

    # Wait a moment and fetch the fork info
    import time

    time.sleep(2)  # Give GitHub a moment to create the fork

    fork = get_fork(upstream)
    if fork:
        return fork
    raise GitHubError(f"Failed to create or find fork of {upstream}")


def get_repo_clone_url(repo: str, use_ssh: bool = True) -> str:
    """
    Get the clone URL for a repository.

    Args:
        repo: Repository in "owner/repo" format.
        use_ssh: Whether to return SSH URL (True) or HTTPS URL (False).

    Returns:
        Clone URL string.
    """
    field = "sshUrl" if use_ssh else "url"
    result = run_gh(["repo", "view", repo, "--json", field, "--jq", f".{field}"])
    return result.stdout.strip()


def get_default_branch(repo: str) -> str:
    """
    Get the default branch of a repository.

    Args:
        repo: Repository in "owner/repo" format.

    Returns:
        Default branch name.
    """
    result = run_gh(
        ["repo", "view", repo, "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"]
    )
    return result.stdout.strip() or "main"


def generate_pr_create_command(
    upstream: str,
    fork: str,
    branch: str,
    base: str,
    title: str,
    body_file: str,
    draft: bool = False,
) -> str:
    """
    Generate a PR creation command (but do NOT execute it).

    This function only returns the command string that the user
    should run manually. It never executes the command.

    Args:
        upstream: Upstream repository in "owner/repo" format.
        fork: Fork repository in "owner/repo" format.
        branch: Branch name in the fork.
        base: Base branch in upstream.
        title: PR title.
        body_file: Path to file containing PR body.
        draft: Whether to create as draft PR.

    Returns:
        Command string for manual execution.
    """
    fork_owner = fork.split("/")[0]
    head = f"{fork_owner}:{branch}"

    cmd_parts = [
        "gh",
        "pr",
        "create",
        "-R",
        upstream,
        "--title",
        f'"{title}"',
        "--body-file",
        body_file,
        "--head",
        head,
        "--base",
        base,
    ]

    if draft:
        cmd_parts.append("--draft")

    return " ".join(cmd_parts)
