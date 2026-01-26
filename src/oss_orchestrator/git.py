"""
Git operations for OSS Orchestrator.

Provides safe wrappers around git commands.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .utils import log_debug, sanitize_for_log


class GitError(Exception):
    """Raised when a git operation fails."""

    pass


@dataclass
class RepoStatus:
    """Status information for a git repository."""

    branch: str
    is_clean: bool
    has_staged: bool
    has_unstaged: bool
    has_untracked: bool
    ahead: int
    behind: int
    remotes: list[str]
    upstream_branch: str | None

    @property
    def is_synced(self) -> bool:
        """Check if the repo is synced with upstream."""
        return self.ahead == 0 and self.behind == 0


def run_git(
    args: list[str],
    cwd: Path | None = None,
    capture_output: bool = True,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """
    Run a git command safely.

    Args:
        args: Command arguments (without 'git' prefix).
        cwd: Working directory for the command.
        capture_output: Whether to capture stdout/stderr.
        check: Whether to raise on non-zero exit code.

    Returns:
        CompletedProcess with command results.

    Raises:
        GitError: If the command fails.
    """
    cmd = ["git"] + args
    log_debug("Running: git %s (cwd=%s)", " ".join(args), cwd or ".")

    # Ensure we don't leak any credentials
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"

    try:
        result = subprocess.run(
            cmd,
            capture_output=capture_output,
            text=True,
            check=False,
            cwd=cwd,
            env=env,
        )

        if result.returncode != 0 and check:
            stderr = sanitize_for_log(result.stderr) if result.stderr else ""
            raise GitError(f"Git command failed: {stderr}")

        return result

    except FileNotFoundError:
        raise GitError("Git not found. Please install git.")


def is_git_repo(path: Path) -> bool:
    """
    Check if a path is inside a git repository.

    Args:
        path: Path to check.

    Returns:
        True if the path is in a git repository.
    """
    try:
        result = run_git(
            ["rev-parse", "--is-inside-work-tree"],
            cwd=path,
            check=False,
        )
        return result.returncode == 0 and result.stdout.strip() == "true"
    except GitError:
        return False


def get_repo_root(path: Path) -> Path | None:
    """
    Get the root directory of a git repository.

    Args:
        path: Path inside the repository.

    Returns:
        Path to repository root, or None if not in a repo.
    """
    try:
        result = run_git(["rev-parse", "--show-toplevel"], cwd=path, check=False)
        if result.returncode == 0:
            return Path(result.stdout.strip())
        return None
    except GitError:
        return None


def clone(
    url: str,
    dest: Path,
    branch: str | None = None,
    depth: int | None = None,
) -> None:
    """
    Clone a git repository.

    Args:
        url: Repository URL.
        dest: Destination directory.
        branch: Branch to checkout (optional).
        depth: Clone depth for shallow clone (optional).

    Raises:
        GitError: If clone fails.
    """
    args = ["clone", url, str(dest)]

    if branch:
        args.extend(["--branch", branch])

    if depth:
        args.extend(["--depth", str(depth)])

    run_git(args)


def fetch(
    repo_path: Path,
    remote: str = "origin",
    prune: bool = True,
) -> None:
    """
    Fetch updates from a remote.

    Args:
        repo_path: Path to the repository.
        remote: Remote name to fetch from.
        prune: Whether to prune deleted branches.
    """
    args = ["fetch", remote]
    if prune:
        args.append("--prune")

    run_git(args, cwd=repo_path)


def pull(
    repo_path: Path,
    remote: str = "origin",
    branch: str | None = None,
    rebase: bool = False,
) -> None:
    """
    Pull updates from a remote.

    Args:
        repo_path: Path to the repository.
        remote: Remote name to pull from.
        branch: Branch to pull (uses current if not specified).
        rebase: Whether to rebase instead of merge.
    """
    args = ["pull", remote]

    if branch:
        args.append(branch)

    if rebase:
        args.append("--rebase")

    run_git(args, cwd=repo_path)


def get_current_branch(repo_path: Path) -> str:
    """
    Get the current branch name.

    Args:
        repo_path: Path to the repository.

    Returns:
        Current branch name.
    """
    result = run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_path)
    return result.stdout.strip()


def get_remotes(repo_path: Path) -> dict[str, str]:
    """
    Get all configured remotes.

    Args:
        repo_path: Path to the repository.

    Returns:
        Dictionary mapping remote names to URLs.
    """
    result = run_git(["remote", "-v"], cwd=repo_path)
    remotes = {}

    for line in result.stdout.strip().split("\n"):
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 2 and "(fetch)" in line:
            remotes[parts[0]] = parts[1]

    return remotes


def add_remote(repo_path: Path, name: str, url: str) -> None:
    """
    Add a remote to a repository.

    Args:
        repo_path: Path to the repository.
        name: Remote name.
        url: Remote URL.
    """
    run_git(["remote", "add", name, url], cwd=repo_path)


def set_remote_url(repo_path: Path, name: str, url: str) -> None:
    """
    Set the URL for an existing remote.

    Args:
        repo_path: Path to the repository.
        name: Remote name.
        url: New remote URL.
    """
    run_git(["remote", "set-url", name, url], cwd=repo_path)


def checkout(
    repo_path: Path,
    branch: str,
    create: bool = False,
    start_point: str | None = None,
) -> None:
    """
    Checkout a branch.

    Args:
        repo_path: Path to the repository.
        branch: Branch to checkout.
        create: Whether to create the branch.
        start_point: Starting point for new branch.
    """
    args = ["checkout"]

    if create:
        args.append("-b")

    args.append(branch)

    if start_point:
        args.append(start_point)

    run_git(args, cwd=repo_path)


def branch_exists(repo_path: Path, branch: str, remote: str | None = None) -> bool:
    """
    Check if a branch exists.

    Args:
        repo_path: Path to the repository.
        branch: Branch name.
        remote: Remote name (if checking remote branch).

    Returns:
        True if the branch exists.
    """
    ref = f"refs/remotes/{remote}/{branch}" if remote else f"refs/heads/{branch}"
    result = run_git(
        ["show-ref", "--verify", "--quiet", ref],
        cwd=repo_path,
        check=False,
    )
    return result.returncode == 0


def get_status(repo_path: Path) -> RepoStatus:
    """
    Get the status of a repository.

    Args:
        repo_path: Path to the repository.

    Returns:
        RepoStatus object with repository state.
    """
    # Get current branch
    branch = get_current_branch(repo_path)

    # Get porcelain status
    status_result = run_git(["status", "--porcelain", "-b"], cwd=repo_path)
    lines = status_result.stdout.strip().split("\n")

    has_staged = False
    has_unstaged = False
    has_untracked = False
    ahead = 0
    behind = 0
    upstream_branch = None

    for line in lines:
        if line.startswith("##"):
            # Parse branch line for ahead/behind info
            if "..." in line:
                parts = line.split("...")
                if len(parts) > 1:
                    upstream_part = parts[1].split()[0] if parts[1] else None
                    upstream_branch = upstream_part

                    if "[" in line:
                        tracking = line[line.index("[") + 1 : line.index("]")]
                        if "ahead" in tracking:
                            ahead = int(tracking.split("ahead ")[1].split(",")[0].split("]")[0])
                        if "behind" in tracking:
                            behind = int(tracking.split("behind ")[1].split(",")[0].split("]")[0])
        elif line:
            # Parse file status
            if line.startswith("??"):
                has_untracked = True
            elif line[0] != " " and line[0] != "?":
                has_staged = True
            if line[1] != " " and line[1] != "?":
                has_unstaged = True

    # Get remotes
    remotes = list(get_remotes(repo_path).keys())

    return RepoStatus(
        branch=branch,
        is_clean=not (has_staged or has_unstaged or has_untracked),
        has_staged=has_staged,
        has_unstaged=has_unstaged,
        has_untracked=has_untracked,
        ahead=ahead,
        behind=behind,
        remotes=remotes,
        upstream_branch=upstream_branch,
    )


def is_clean(repo_path: Path) -> bool:
    """
    Check if the working tree is clean.

    Args:
        repo_path: Path to the repository.

    Returns:
        True if there are no uncommitted changes.
    """
    status = get_status(repo_path)
    return status.is_clean


def stash(repo_path: Path, message: str | None = None) -> bool:
    """
    Stash uncommitted changes.

    Args:
        repo_path: Path to the repository.
        message: Optional stash message.

    Returns:
        True if changes were stashed, False if nothing to stash.
    """
    args = ["stash", "push"]
    if message:
        args.extend(["-m", message])

    result = run_git(args, cwd=repo_path)
    return "No local changes to save" not in result.stdout


def stash_pop(repo_path: Path) -> None:
    """
    Pop the latest stash.

    Args:
        repo_path: Path to the repository.
    """
    run_git(["stash", "pop"], cwd=repo_path)


def get_commit_hash(repo_path: Path, ref: str = "HEAD") -> str:
    """
    Get the commit hash for a reference.

    Args:
        repo_path: Path to the repository.
        ref: Git reference (default: HEAD).

    Returns:
        Full commit hash.
    """
    result = run_git(["rev-parse", ref], cwd=repo_path)
    return result.stdout.strip()


def push(
    repo_path: Path,
    remote: str = "origin",
    branch: str | None = None,
    set_upstream: bool = False,
    force: bool = False,
) -> None:
    """
    Push to a remote.

    Args:
        repo_path: Path to the repository.
        remote: Remote name.
        branch: Branch to push (uses current if not specified).
        set_upstream: Whether to set upstream tracking.
        force: Whether to force push.
    """
    args = ["push", remote]

    if branch:
        args.append(branch)

    if set_upstream:
        args.append("--set-upstream")

    if force:
        args.append("--force-with-lease")

    run_git(args, cwd=repo_path)
