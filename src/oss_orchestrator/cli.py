"""
Command-line interface for OSS Orchestrator.

Provides commands for managing open-source contributions across multiple repositories.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .config import (
    Config,
    ConfigError,
    RepoConfig,
    create_default_config,
    load_config,
)
from .gh import (
    GitHubError,
    Issue,
    check_auth,
    create_fork,
    generate_pr_create_command,
    get_authenticated_user,
    get_fork,
    get_issue,
    get_issue_viability_data,
    get_issues_with_linked_prs,
    get_repo_clone_url,
    list_issues,
)
from .git import (
    GitError,
    add_remote,
    branch_exists,
    checkout,
    clone,
    fetch,
    get_current_branch,
    get_remotes,
    get_status,
    is_clean,
    is_git_repo,
    set_remote_url,
)
from .queue import (
    IssueStatus,
    QueueError,
    create_queue_item,
    load_queue,
    save_queue,
)
from .render import (
    render_issues_report,
    render_pr_body,
    render_pr_title,
    render_prompt,
    save_rendered_output,
)
from .utils import (
    confirm,
    format_table,
    log_debug,
    log_error,
    print_error,
    print_info,
    print_success,
    print_warning,
    setup_logging,
    slugify,
    truncate,
)
from .viability import assess


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="oss-orchestrator",
        description="Meta-repo orchestrator for open-source contributions",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Examples:
  oss-orchestrator init                    # Initialize workspace
  oss-orchestrator sync                    # Clone/update all repos
  oss-orchestrator list-issues --repo lc   # List issues for langchain-community
  oss-orchestrator pin lc 123              # Pin issue #123 to work queue
  oss-orchestrator start lc 123            # Start work on pinned issue
  oss-orchestrator status                  # Show work queue status
  oss-orchestrator check lc                # Run checks for langchain-community
  oss-orchestrator pr lc 123               # Generate PR artifacts (no auto-create)
""",
    )

    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose output",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress non-error output",
    )
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        help="Path to configuration file",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # init command
    init_parser = subparsers.add_parser(
        "init",
        help="Initialize workspace and configuration",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing configuration",
    )

    # sync command
    sync_parser = subparsers.add_parser(
        "sync",
        help="Clone/update repository forks",
    )
    sync_parser.add_argument(
        "--repo",
        help="Sync only this repository (by key)",
    )
    sync_parser.add_argument(
        "--no-fork",
        action="store_true",
        help="Clone upstream directly (not recommended)",
    )

    # list-issues command
    list_parser = subparsers.add_parser(
        "list-issues",
        help="List issues from repositories",
    )
    list_parser.add_argument(
        "--repo",
        "-r",
        required=True,
        help="Repository key",
    )
    list_parser.add_argument(
        "--labels",
        "-l",
        nargs="*",
        help="Filter by labels (overrides config defaults)",
    )
    list_parser.add_argument(
        "--limit",
        "-n",
        type=int,
        default=20,
        help="Maximum number of issues (default: 20)",
    )
    list_parser.add_argument(
        "--state",
        choices=["open", "closed", "all"],
        default="open",
        help="Issue state filter (default: open)",
    )
    list_parser.add_argument(
        "--report",
        action="store_true",
        help="Write markdown report to file",
    )
    list_parser.add_argument(
        "--sort",
        "-s",
        choices=["updated", "created", "popularity", "comments"],
        default="updated",
        help="Sort issues by field (default: updated). 'popularity' uses a weighted score of reactions, comments, and age.",
    )
    list_parser.add_argument(
        "--min-score",
        type=float,
        default=0,
        help="Minimum popularity score to display (default: 0, show all). Use with --sort popularity.",
    )
    list_parser.add_argument(
        "--exclude-with-pr",
        action="store_true",
        help="Exclude issues that already have linked pull requests",
    )
    list_parser.add_argument(
        "--skip-viability",
        action="store_true",
        help="Skip the viability check (assigned, claimed, open PR, blocking labels, "
        "maintainer-only work, no maintainer signal)",
    )

    # pin command
    pin_parser = subparsers.add_parser(
        "pin",
        help="Pin an issue to the work queue",
    )
    pin_parser.add_argument(
        "repo",
        help="Repository key",
    )
    pin_parser.add_argument(
        "issue",
        type=int,
        help="Issue number",
    )

    # unpin command
    unpin_parser = subparsers.add_parser(
        "unpin",
        help="Remove an issue from the work queue",
    )
    unpin_parser.add_argument(
        "repo",
        help="Repository key",
    )
    unpin_parser.add_argument(
        "issue",
        type=int,
        help="Issue number",
    )

    # start command
    start_parser = subparsers.add_parser(
        "start",
        help="Start work on a pinned issue",
    )
    start_parser.add_argument(
        "repo",
        help="Repository key",
    )
    start_parser.add_argument(
        "issue",
        type=int,
        help="Issue number",
    )
    start_parser.add_argument(
        "--force",
        action="store_true",
        help="Force start even if working tree is not clean",
    )

    # status command
    status_parser = subparsers.add_parser(
        "status",
        help="Show work queue and repository status",
    )
    status_parser.add_argument(
        "--repo",
        "-r",
        help="Show status for specific repository only",
    )

    # check command
    check_parser = subparsers.add_parser(
        "check",
        help="Run repository checks (lint, test, format)",
    )
    check_parser.add_argument(
        "repo",
        help="Repository key",
    )
    check_parser.add_argument(
        "--lint",
        action="store_true",
        help="Run only lint checks",
    )
    check_parser.add_argument(
        "--test",
        action="store_true",
        help="Run only tests",
    )
    check_parser.add_argument(
        "--format",
        action="store_true",
        help="Run only format checks",
    )

    # pr command
    pr_parser = subparsers.add_parser(
        "pr",
        help="Generate PR artifacts (does NOT create PR)",
    )
    pr_parser.add_argument(
        "repo",
        help="Repository key",
    )
    pr_parser.add_argument(
        "issue",
        type=int,
        help="Issue number",
    )
    pr_parser.add_argument(
        "--summary",
        help="PR summary text (brief description of changes)",
    )
    pr_parser.add_argument(
        "--solution",
        help="Solution description (how the problem was solved)",
    )
    pr_parser.add_argument(
        "--tests",
        help="Tests description (what tests were added/modified)",
    )
    pr_parser.add_argument(
        "--draft",
        action="store_true",
        help="Generate command for draft PR",
    )

    return parser


def cmd_init(args: argparse.Namespace, config_path: Path | None) -> int:
    """Initialize workspace and configuration."""
    target_path = config_path or Path.cwd() / "config.yaml"

    if target_path.exists() and not args.force:
        print_error(f"Configuration already exists: {target_path}")
        print_info("Use --force to overwrite")
        return 1

    # Create directory structure
    base_dir = target_path.parent

    dirs_to_create = [
        base_dir / "workspace",
        base_dir / "templates" / "prompts",
        base_dir / "templates" / "pr",
        base_dir / "reports",
        base_dir / "prompts_out",
        base_dir / "pr_out",
    ]

    for d in dirs_to_create:
        d.mkdir(parents=True, exist_ok=True)
        log_debug("Created directory: %s", d)

    # Create default config
    create_default_config(target_path)
    print_success(f"Created configuration: {target_path}")

    # Create template files
    create_default_templates(base_dir)

    # Check GitHub CLI
    if check_auth():
        user = get_authenticated_user()
        print_success(f"GitHub CLI authenticated as: {user}")
    else:
        print_warning("GitHub CLI not authenticated. Run: gh auth login")

    print_info("\nNext steps:")
    print_info("  1. Edit config.yaml to customize repositories and settings")
    print_info("  2. Run: oss-orchestrator sync")
    print_info("  3. Run: oss-orchestrator list-issues --repo <key>")

    return 0


def create_default_templates(base_dir: Path) -> None:
    """Create default template files."""
    templates_dir = base_dir / "templates" / "prompts"

    # Generic template
    generic_template = templates_dir / "generic.md"
    if not generic_template.exists():
        generic_template.write_text("""\
# Claude Code Task: $repo_name Issue #$issue_number

## Context
You are working on the **$repo_name** repository (upstream: $upstream).
Working directory: `$workspace_path`
Branch: `$branch_name`

## Issue Details
- **Title:** $issue_title
- **URL:** $issue_url
- **Labels:** $issue_labels
- **Author:** $issue_author

### Issue Description
$issue_body

## Instructions
1. Analyze the issue carefully and understand the requirements
2. Explore the relevant code in the repository
3. Implement a solution that addresses the issue
4. Follow the project's coding style and conventions
5. Add or update tests as appropriate
6. Run all checks before finishing

## Commands to Run
```bash
# Format code
$format_command

# Lint code
$lint_command

# Run tests
$test_command
```

## Acceptance Criteria
- [ ] Issue requirements are addressed
- [ ] Code follows project conventions
- [ ] Tests pass
- [ ] Linting passes
- [ ] No unrelated changes included

## Notes
- Work only on this specific issue
- Keep changes minimal and focused
- If unclear about requirements, note your assumptions
""")
        log_debug("Created generic prompt template")

    # LangChain Community template
    lc_template = templates_dir / "langchain_community.md"
    if not lc_template.exists():
        lc_template.write_text("""\
# Claude Code Task: LangChain Community Issue #$issue_number

## Context
You are contributing to **langchain-community**, a package containing community-maintained integrations for LangChain.

- **Repository:** $upstream
- **Working Directory:** `$workspace_path`
- **Branch:** `$branch_name`
- **Default Branch:** $checkout_branch

## Issue Details
- **Title:** $issue_title
- **URL:** $issue_url
- **Labels:** $issue_labels
- **Author:** $issue_author

### Issue Description
$issue_body

## LangChain-Specific Guidelines
1. **Follow the existing patterns** in the codebase for similar integrations
2. **Add proper type hints** - LangChain uses strict typing
3. **Write unit tests** using pytest - see existing tests for patterns
4. **Update documentation** if adding new features
5. **Use async patterns** where appropriate (LangChain supports async)
6. **Handle errors gracefully** with informative error messages

## Code Quality Requirements
- Use Ruff for formatting and linting
- All functions/methods need docstrings (Google style)
- Type hints are required
- Tests must pass

## Commands to Run
```bash
# Navigate to workspace
cd $workspace_path

# Format code
$format_command

# Lint code
$lint_command

# Run tests (full suite or specific file)
$test_command

# Run specific test file
python -m pytest tests/integration_tests/... -v
```

## Acceptance Criteria
- [ ] Implementation matches issue requirements
- [ ] Code follows LangChain patterns and conventions
- [ ] Type hints added for all public APIs
- [ ] Unit tests added with good coverage
- [ ] Documentation updated (docstrings at minimum)
- [ ] Linting passes (`ruff check .`)
- [ ] Tests pass (`pytest`)
- [ ] No breaking changes to existing APIs

## Additional Notes
- Check `libs/community/langchain_community/` for the main code
- Tests go in corresponding `tests/` directory
- If adding a new integration, check similar ones for patterns
- Keep dependencies minimal
""")
        log_debug("Created langchain_community prompt template")

    # Garak template
    garak_template = templates_dir / "garak.md"
    if not garak_template.exists():
        garak_template.write_text("""\
# Claude Code Task: Garak Issue #$issue_number

## Context
You are contributing to **Garak**, an LLM vulnerability scanner from NVIDIA.

- **Repository:** $upstream
- **Working Directory:** `$workspace_path`
- **Branch:** `$branch_name`
- **Default Branch:** $checkout_branch

## Issue Details
- **Title:** $issue_title
- **URL:** $issue_url
- **Labels:** $issue_labels
- **Author:** $issue_author

### Issue Description
$issue_body

## Garak-Specific Guidelines
1. **Understand the probe/detector/generator architecture**
   - Probes: Test prompts for vulnerabilities
   - Detectors: Analyze model responses
   - Generators: Interface with LLMs
2. **Follow existing patterns** in similar probes/detectors
3. **Write comprehensive tests** - security tools need thorough testing
4. **Document the vulnerability** being tested
5. **Consider edge cases** - LLM responses vary widely

## Code Structure
- `garak/probes/` - Vulnerability test definitions
- `garak/detectors/` - Response analyzers
- `garak/generators/` - LLM interfaces
- `tests/` - Test files

## Commands to Run
```bash
# Navigate to workspace
cd $workspace_path

# Lint code
$lint_command

# Run tests
$test_command

# Run specific test
python -m pytest tests/test_probes.py -v -k "test_name"
```

## Acceptance Criteria
- [ ] Implementation addresses the issue
- [ ] Code follows Garak's architecture patterns
- [ ] Tests added with meaningful coverage
- [ ] Documentation for new probes/detectors
- [ ] Linting passes
- [ ] All tests pass
- [ ] No security anti-patterns introduced

## Additional Notes
- Review existing probes/detectors for patterns
- Security-sensitive code requires extra care
- Test with multiple LLM responses if applicable
""")
        log_debug("Created garak prompt template")


def cmd_sync(args: argparse.Namespace, config: Config) -> int:
    """Clone/update repository forks."""
    if not check_auth():
        print_error("GitHub CLI not authenticated. Run: gh auth login")
        return 1

    user = get_authenticated_user()
    print_info(f"Authenticated as: {user}")

    repos_to_sync = []
    if args.repo:
        try:
            repos_to_sync = [config.get_repo(args.repo)]
        except ConfigError as e:
            print_error(str(e))
            return 1
    else:
        repos_to_sync = list(config.repos.values())

    if not repos_to_sync:
        print_warning("No repositories configured")
        return 0

    workspace = config.get_workspace_path()
    workspace.mkdir(parents=True, exist_ok=True)

    success_count = 0
    for repo in repos_to_sync:
        print_info(f"\nSyncing {repo.name} ({repo.upstream})...")

        try:
            success = sync_repo(config, repo, user, no_fork=args.no_fork)
            if success:
                success_count += 1
        except (GitHubError, GitError) as e:
            print_error(f"  Failed: {e}")

    print_info(f"\nSynced {success_count}/{len(repos_to_sync)} repositories")
    return 0 if success_count == len(repos_to_sync) else 1


def sync_repo(config: Config, repo: RepoConfig, user: str, no_fork: bool = False) -> bool:
    """Sync a single repository."""
    repo_path = config.get_workspace_path(repo.key)

    if no_fork:
        # Clone upstream directly (not recommended)
        print_warning("  Cloning upstream directly (--no-fork mode)")
        clone_url = get_repo_clone_url(repo.upstream)
        upstream_url = clone_url
    else:
        # Get or create fork
        fork = get_fork(repo.upstream)
        if not fork:
            print_info(f"  Creating fork of {repo.upstream}...")
            fork = create_fork(repo.upstream)
            print_success(f"  Created fork: {fork.full_name}")
        else:
            print_info(f"  Using existing fork: {fork.full_name}")

        clone_url = fork.ssh_url or get_repo_clone_url(fork.full_name)
        upstream_url = get_repo_clone_url(repo.upstream)

    if not repo_path.exists():
        # Clone the repository
        print_info(f"  Cloning to {repo_path}...")
        clone(clone_url, repo_path, branch=repo.checkout_branch)
        print_success("  Cloned successfully")

        # Add upstream remote
        if not no_fork:
            print_info("  Adding upstream remote...")
            add_remote(repo_path, "upstream", upstream_url)
    else:
        # Update existing repository
        print_info(f"  Updating existing clone at {repo_path}...")

        # Check and fix remotes
        remotes = get_remotes(repo_path)

        if "origin" not in remotes:
            print_warning("  No origin remote, adding...")
            add_remote(repo_path, "origin", clone_url)
        elif remotes["origin"] != clone_url:
            log_debug("  Updating origin URL")
            set_remote_url(repo_path, "origin", clone_url)

        if not no_fork and "upstream" not in remotes:
            print_info("  Adding upstream remote...")
            add_remote(repo_path, "upstream", upstream_url)

        # Fetch updates
        print_info("  Fetching updates...")
        fetch(repo_path, "origin")
        if not no_fork and "upstream" in get_remotes(repo_path):
            fetch(repo_path, "upstream")

        print_success("  Updated successfully")

    return True


def cmd_list_issues(args: argparse.Namespace, config: Config) -> int:
    """List issues from a repository."""
    try:
        repo = config.get_repo(args.repo)
    except ConfigError as e:
        print_error(str(e))
        return 1

    # Determine labels to filter by
    labels = args.labels if args.labels is not None else repo.default_labels

    print_info(f"Fetching issues from {repo.upstream}...")
    if labels:
        print_info(f"  Labels: {', '.join(labels)}")

    try:
        issues = list_issues(
            repo.upstream,
            labels=labels,
            state=args.state,
            limit=args.limit,
        )
    except GitHubError as e:
        print_error(f"Failed to fetch issues: {e}")
        return 1

    if not issues:
        print_warning("No issues found matching criteria")
        return 0

    # Filter out issues with linked PRs if requested
    if args.exclude_with_pr:
        print_info("Checking for linked pull requests...")
        issue_numbers = [i.number for i in issues]
        issues_with_prs = get_issues_with_linked_prs(repo.upstream, issue_numbers)
        original_count = len(issues)
        issues = [i for i in issues if i.number not in issues_with_prs]
        filtered_count = original_count - len(issues)
        if filtered_count > 0:
            print_info(f"  Filtered out {filtered_count} issues with linked PRs")
        if not issues:
            print_warning("No issues without linked PRs found")
            return 0

    if not args.skip_viability:
        print_info("Checking viability (assignees, claims, open PRs, labels, maintainer signal)...")
        try:
            me = get_authenticated_user()
        except GitHubError as e:
            print_error(
                f"Viability check needs your GitHub login ({e}); use --skip-viability to list without it"
            )
            return 1
        data = get_issue_viability_data(repo.upstream, [i.number for i in issues])
        dropped: dict[str, int] = {}
        viable = []
        for issue in issues:
            # Fail closed: an issue we couldn't fetch is not shown as open to take
            reason = (
                assess(data[issue.number], me, repo.ready_labels)
                if issue.number in data
                else "unchecked"
            )
            if reason is None:
                viable.append(issue)
            else:
                log_debug("#%s not viable: %s", issue.number, reason)
                kind = " ".join(reason.split()[:2])  # "claimed by", "open PR", "label needs-triage"
                dropped[kind] = dropped.get(kind, 0) + 1
        issues = viable
        if dropped:
            summary = ", ".join(
                f"{k} {v}" for k, v in sorted(dropped.items(), key=lambda kv: -kv[1])
            )
            print_info(f"  Dropped {sum(dropped.values())} not open to you: {summary}")
        if not issues:
            print_warning("No viable issues found")
            return 0

    # Apply sorting
    if args.sort == "popularity":
        issues.sort(key=lambda i: i.popularity_score(), reverse=True)
    elif args.sort == "comments":
        issues.sort(key=lambda i: i.comments, reverse=True)
    elif args.sort == "created":
        issues.sort(key=lambda i: i.created_at, reverse=True)
    # Default "updated" is already sorted by GitHub API

    # Filter by minimum score if specified
    if args.min_score > 0:
        issues = [i for i in issues if i.popularity_score() >= args.min_score]
        if not issues:
            print_warning(f"No issues found with popularity score >= {args.min_score}")
            return 0

    # Display as table - include score column if sorting by popularity
    if args.sort == "popularity":
        headers = ["#", "Title", "Score", "👍", "💬", "Updated"]
        rows = []
        for issue in issues:
            rows.append(
                [
                    str(issue.number),
                    truncate(issue.title, 42),
                    f"{issue.popularity_score():.1f}",
                    str(issue.reactions_plus1),
                    str(issue.comments),
                    issue.updated_at[:10],
                ]
            )
    else:
        headers = ["#", "Title", "Labels", "Updated"]
        rows = []
        for issue in issues:
            labels_display = ", ".join(issue.labels[:2])
            if len(issue.labels) > 2:
                labels_display += f" (+{len(issue.labels) - 2})"
            rows.append(
                [
                    str(issue.number),
                    truncate(issue.title, 50),
                    labels_display,
                    issue.updated_at[:10],
                ]
            )

    print()
    print(format_table(headers, rows, max_width=50))
    print()
    print_info(f"Total: {len(issues)} issues")

    # Write report if requested
    if args.report:
        report_path = config.get_report_path()
        report = render_issues_report(issues, repo.name, labels)
        save_rendered_output(report, report_path)
        print_success(f"Report written to: {report_path}")

    return 0


def cmd_pin(args: argparse.Namespace, config: Config) -> int:
    """Pin an issue to the work queue."""
    try:
        repo = config.get_repo(args.repo)
    except ConfigError as e:
        print_error(str(e))
        return 1

    # Fetch issue details
    print_info(f"Fetching issue #{args.issue} from {repo.upstream}...")
    try:
        issue = get_issue(repo.upstream, args.issue)
    except GitHubError as e:
        print_error(f"Failed to fetch issue: {e}")
        return 1

    # Generate branch name
    slug = slugify(issue.title)
    branch_name = config.global_config.branch.format_branch_name(repo.key, args.issue, slug)

    # Load queue and add item
    queue_path = config.get_queue_path()
    queue = load_queue(queue_path)

    try:
        item = create_queue_item(
            repo_key=repo.key,
            issue_number=args.issue,
            title=issue.title,
            url=issue.url,
            labels=issue.labels,
            branch_name=branch_name,
        )
        queue.add(item)
        save_queue(queue, queue_path)
    except QueueError as e:
        print_error(str(e))
        return 1

    print_success(f"Pinned issue #{args.issue} to work queue")
    print_info(f"  Title: {issue.title}")
    print_info(f"  Branch: {branch_name}")
    print_info(f"\nNext: oss-orchestrator start {args.repo} {args.issue}")

    return 0


def cmd_unpin(args: argparse.Namespace, config: Config) -> int:
    """Remove an issue from the work queue."""
    queue_path = config.get_queue_path()
    queue = load_queue(queue_path)

    try:
        item = queue.remove(args.repo, args.issue)
        save_queue(queue, queue_path)
        print_success(f"Removed issue #{args.issue} from work queue")
        print_info(f"  Title: {item.title}")
    except QueueError as e:
        print_error(str(e))
        return 1

    return 0


def cmd_start(args: argparse.Namespace, config: Config) -> int:
    """Start work on a pinned issue."""
    try:
        repo = config.get_repo(args.repo)
    except ConfigError as e:
        print_error(str(e))
        return 1

    # Load queue and find item
    queue_path = config.get_queue_path()
    queue = load_queue(queue_path)
    item = queue.get(args.repo, args.issue)

    if not item:
        print_error(f"Issue #{args.issue} not in work queue")
        print_info(f"First pin it: oss-orchestrator pin {args.repo} {args.issue}")
        return 1

    # Check repository state
    repo_path = config.get_workspace_path(repo.key)
    if not repo_path.exists():
        print_error(f"Repository not cloned: {repo_path}")
        print_info("Run: oss-orchestrator sync")
        return 1

    if not is_git_repo(repo_path):
        print_error(f"Not a git repository: {repo_path}")
        return 1

    # Check for clean working tree
    if not is_clean(repo_path) and not args.force:
        print_error("Working tree is not clean")
        print_info("Commit or stash changes, or use --force")
        return 1

    # Fetch latest and create branch
    print_info("Fetching latest from upstream...")
    try:
        if "upstream" in get_remotes(repo_path):
            fetch(repo_path, "upstream")
            start_point = f"upstream/{repo.checkout_branch}"
        else:
            fetch(repo_path, "origin")
            start_point = f"origin/{repo.checkout_branch}"
    except GitError as e:
        print_warning(f"Fetch failed: {e}")
        start_point = repo.checkout_branch

    # Create and checkout branch
    print_info(f"Creating branch: {item.branch_name}")
    try:
        if branch_exists(repo_path, item.branch_name):
            print_info("Branch already exists, checking out...")
            checkout(repo_path, item.branch_name)
        else:
            checkout(repo_path, item.branch_name, create=True, start_point=start_point)
    except GitError as e:
        print_error(f"Failed to create branch: {e}")
        return 1

    # Update queue status
    queue.update_status(args.repo, args.issue, IssueStatus.IN_PROGRESS)
    save_queue(queue, queue_path)

    # Fetch fresh issue details for prompt
    try:
        issue = get_issue(repo.upstream, args.issue)
    except GitHubError as e:
        print_warning(f"Could not refresh issue details: {e}")
        issue = Issue(
            number=item.issue_number,
            title=item.title,
            url=item.url,
            state="open",
            labels=item.labels,
            author="",
            created_at="",
            updated_at="",
            body="",
        )

    # Generate Claude prompt
    prompt = render_prompt(config, repo, issue, item)
    prompt_path = config.get_prompts_out_path(repo.key, args.issue)
    save_rendered_output(prompt, prompt_path)

    print_success(f"Started work on issue #{args.issue}")
    print_info(f"  Branch: {item.branch_name}")
    print_info(f"  Workspace: {repo_path}")
    print_info(f"  Prompt saved to: {prompt_path}")

    print()
    print("=" * 60)
    print("CLAUDE CODE PROMPT")
    print("=" * 60)
    print(prompt)
    print("=" * 60)

    print()
    print_info("Next steps:")
    print_info(f"  1. cd {repo_path}")
    print_info("  2. Copy the prompt above to Claude Code")
    print_info(f"  3. When done: oss-orchestrator check {args.repo}")
    print_info(f"  4. Then: oss-orchestrator pr {args.repo} {args.issue}")

    return 0


def cmd_status(args: argparse.Namespace, config: Config) -> int:
    """Show work queue and repository status."""
    queue_path = config.get_queue_path()
    queue = load_queue(queue_path)

    # Filter by repo if specified
    items = queue.items
    if args.repo:
        try:
            config.get_repo(args.repo)  # Validate repo exists
        except ConfigError as e:
            print_error(str(e))
            return 1
        items = queue.filter_by_repo(args.repo)

    print("\n=== Work Queue ===\n")

    if not items:
        print_info("No items in work queue")
    else:
        headers = ["Repo", "Issue", "Status", "Branch", "Title"]
        rows = []
        for item in items:
            rows.append(
                [
                    item.repo_key,
                    str(item.issue_number),
                    str(item.status),
                    truncate(item.branch_name, 30),
                    truncate(item.title, 40),
                ]
            )
        print(format_table(headers, rows, max_width=40))

    print("\n=== Repository Status ===\n")

    repos_to_check = [config.get_repo(args.repo)] if args.repo else list(config.repos.values())

    for repo in repos_to_check:
        repo_path = config.get_workspace_path(repo.key)
        print(f"[{repo.key}] {repo.name}")

        if not repo_path.exists():
            print_warning("  Not cloned")
            continue

        if not is_git_repo(repo_path):
            print_error("  Not a git repository")
            continue

        try:
            status = get_status(repo_path)
            print(f"  Branch: {status.branch}")
            print(f"  Clean: {'Yes' if status.is_clean else 'No'}")
            if not status.is_clean:
                if status.has_staged:
                    print_warning("    Has staged changes")
                if status.has_unstaged:
                    print_warning("    Has unstaged changes")
                if status.has_untracked:
                    print_warning("    Has untracked files")
            print(f"  Remotes: {', '.join(status.remotes)}")
        except GitError as e:
            print_error(f"  Error: {e}")

        print()

    return 0


def cmd_check(args: argparse.Namespace, config: Config) -> int:
    """Run repository checks."""
    try:
        repo = config.get_repo(args.repo)
    except ConfigError as e:
        print_error(str(e))
        return 1

    repo_path = config.get_workspace_path(repo.key)
    if not repo_path.exists():
        print_error(f"Repository not cloned: {repo_path}")
        return 1

    # Determine which checks to run
    run_all = not (args.lint or args.test or args.format)
    checks_to_run = []

    if run_all or args.format:
        if repo.commands.format:
            checks_to_run.append(("format", repo.commands.format))
        else:
            print_warning("No format command configured")

    if run_all or args.lint:
        if repo.commands.lint:
            checks_to_run.append(("lint", repo.commands.lint))
        else:
            print_warning("No lint command configured")

    if run_all or args.test:
        if repo.commands.test:
            checks_to_run.append(("test", repo.commands.test))
        else:
            print_warning("No test command configured")

    if not checks_to_run:
        print_error("No checks configured for this repository")
        return 1

    all_passed = True
    for name, cmd in checks_to_run:
        print_info(f"\nRunning {name}: {' '.join(cmd)}")
        try:
            result = subprocess.run(
                cmd,
                cwd=repo_path,
                capture_output=False,
            )
            if result.returncode == 0:
                print_success(f"{name.capitalize()} passed")
            else:
                print_error(f"{name.capitalize()} failed (exit code {result.returncode})")
                all_passed = False
        except FileNotFoundError:
            print_error(f"Command not found: {cmd[0]}")
            print_info(f"  Make sure {cmd[0]} is installed and in PATH")
            all_passed = False
        except Exception as e:
            print_error(f"Error running {name}: {e}")
            all_passed = False

    print()
    if all_passed:
        print_success("All checks passed!")
    else:
        print_error("Some checks failed")

    return 0 if all_passed else 1


def cmd_pr(args: argparse.Namespace, config: Config) -> int:
    """Generate PR artifacts (does NOT create PR)."""
    try:
        repo = config.get_repo(args.repo)
    except ConfigError as e:
        print_error(str(e))
        return 1

    # Load queue and find item
    queue_path = config.get_queue_path()
    queue = load_queue(queue_path)
    item = queue.get(args.repo, args.issue)

    if not item:
        print_error(f"Issue #{args.issue} not in work queue")
        return 1

    # Verify we're on the right branch
    repo_path = config.get_workspace_path(repo.key)
    if not repo_path.exists():
        print_error(f"Repository not cloned: {repo_path}")
        return 1

    current = get_current_branch(repo_path)
    if current != item.branch_name:
        print_warning(f"Not on expected branch: {current} (expected: {item.branch_name})")
        if not confirm("Continue anyway?"):
            return 1

    # Fetch issue details
    try:
        issue = get_issue(repo.upstream, args.issue)
    except GitHubError as e:
        print_warning(f"Could not fetch issue details: {e}")
        issue = Issue(
            number=item.issue_number,
            title=item.title,
            url=item.url,
            state="open",
            labels=item.labels,
            author="",
            created_at="",
            updated_at="",
            body="",
        )

    # Generate PR title and body
    pr_title = render_pr_title(issue, config=config)
    pr_body = render_pr_body(
        config,
        repo,
        issue,
        item,
        summary=args.summary or "",
        solution=args.solution or "",
        tests=args.tests or "",
    )

    # Save PR body to file
    pr_body_path = config.get_pr_out_path(repo.key, args.issue)
    save_rendered_output(pr_body, pr_body_path)

    # Get fork info for command generation
    try:
        user = get_authenticated_user()
        fork_name = f"{user}/{repo.upstream_repo}"
    except GitHubError:
        fork_name = f"<your-username>/{repo.upstream_repo}"

    # Generate the PR creation command (but DO NOT run it)
    pr_command = generate_pr_create_command(
        upstream=repo.upstream,
        fork=fork_name,
        branch=item.branch_name,
        base=repo.checkout_branch,
        title=pr_title,
        body_file=str(pr_body_path),
        draft=args.draft,
    )

    # Update queue status
    queue.update_status(args.repo, args.issue, IssueStatus.PR_READY)
    save_queue(queue, queue_path)

    # Output
    print()
    print("=" * 60)
    print("PR ARTIFACTS GENERATED")
    print("=" * 60)
    print()
    print(f"Title: {pr_title}")
    print(f"Body file: {pr_body_path}")
    print()
    print("PR Body Preview:")
    print("-" * 40)
    print(pr_body[:500] + ("..." if len(pr_body) > 500 else ""))
    print("-" * 40)
    print()

    print("=" * 60)
    print("⚠️  MANUAL STEPS REQUIRED")
    print("=" * 60)
    print()
    print("1. First, push your branch to your fork:")
    print()
    print(f"   cd {repo_path}")
    print(f"   git push -u origin {item.branch_name}")
    print()
    print("2. Review the PR body file and edit if needed:")
    print()
    print(f"   $EDITOR {pr_body_path}")
    print()
    print("3. When ready, create the PR by running:")
    print()
    print(f"   {pr_command}")
    print()
    print("=" * 60)
    print("⚠️  The orchestrator will NOT create the PR automatically.")
    print("    This is by design to prevent accidental PR spam.")
    print("=" * 60)

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Main entry point."""
    parser = create_parser()
    args = parser.parse_args(argv)

    # Setup logging
    setup_logging(verbose=args.verbose, quiet=args.quiet)

    # Handle no command
    if not args.command:
        parser.print_help()
        return 0

    # Handle init (doesn't need existing config)
    if args.command == "init":
        return cmd_init(args, args.config)

    # Load config for other commands
    try:
        config = load_config(args.config)
    except ConfigError as e:
        print_error(str(e))
        print_info("Run 'oss-orchestrator init' to create a configuration")
        return 1

    # Dispatch to command handlers
    commands = {
        "sync": cmd_sync,
        "list-issues": cmd_list_issues,
        "pin": cmd_pin,
        "unpin": cmd_unpin,
        "start": cmd_start,
        "status": cmd_status,
        "check": cmd_check,
        "pr": cmd_pr,
    }

    handler = commands.get(args.command)
    if handler:
        try:
            return handler(args, config)
        except KeyboardInterrupt:
            print()
            return 130
        except Exception as e:
            log_error("Unexpected error: %s", e)
            if args.verbose:
                raise
            return 1
    else:
        print_error(f"Unknown command: {args.command}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
