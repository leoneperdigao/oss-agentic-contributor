"""
Template rendering for OSS Orchestrator.

Handles rendering of prompts, PR bodies, and reports.
"""

from __future__ import annotations

from pathlib import Path
from string import Template
from typing import Any

from .config import Config, RepoConfig
from .gh import Issue
from .queue import QueueItem
from .utils import log_debug, truncate


class RenderError(Exception):
    """Raised when template rendering fails."""

    pass


def load_template(path: Path) -> str:
    """
    Load a template file.

    Args:
        path: Path to the template file.

    Returns:
        Template content.

    Raises:
        RenderError: If the template cannot be loaded.
    """
    if not path.exists():
        raise RenderError(f"Template file not found: {path}")

    try:
        return path.read_text()
    except OSError as e:
        raise RenderError(f"Failed to read template: {e}")


def render_template(template: str, context: dict[str, Any]) -> str:
    """
    Render a template with the given context.

    Uses Python's string.Template for safe substitution.

    Args:
        template: Template string.
        context: Dictionary of variables to substitute.

    Returns:
        Rendered template.
    """
    # Convert all values to strings
    str_context = {k: str(v) if v is not None else "" for k, v in context.items()}

    # Use safe_substitute to avoid KeyError on missing keys
    t = Template(template)
    return t.safe_substitute(str_context)


def build_prompt_context(
    config: Config,
    repo: RepoConfig,
    issue: Issue,
    queue_item: QueueItem | None = None,
) -> dict[str, Any]:
    """
    Build the context dictionary for prompt rendering.

    Args:
        config: Application configuration.
        repo: Repository configuration.
        issue: GitHub issue.
        queue_item: Queue item if available.

    Returns:
        Context dictionary for template rendering.
    """
    # Build commands as formatted strings
    format_cmd = (
        " ".join(repo.commands.format) if repo.commands.format else "# No format command configured"
    )
    lint_cmd = (
        " ".join(repo.commands.lint) if repo.commands.lint else "# No lint command configured"
    )
    test_cmd = (
        " ".join(repo.commands.test) if repo.commands.test else "# No test command configured"
    )
    typecheck_cmd = (
        " ".join(repo.commands.typecheck)
        if repo.commands.typecheck
        else "# No typecheck command configured"
    )

    # Format labels
    labels_str = ", ".join(issue.labels) if issue.labels else "none"

    return {
        # Repo info
        "repo_key": repo.key,
        "repo_name": repo.name,
        "upstream": repo.upstream,
        "upstream_owner": repo.upstream_owner,
        "upstream_repo": repo.upstream_repo,
        "checkout_branch": repo.checkout_branch,
        # Issue info
        "issue_number": issue.number,
        "issue_title": issue.title,
        "issue_url": issue.url,
        "issue_body": issue.body,
        "issue_state": issue.state,
        "issue_labels": labels_str,
        "issue_author": issue.author,
        "issue_created": issue.created_at,
        "issue_updated": issue.updated_at,
        # Commands
        "format_command": format_cmd,
        "lint_command": lint_cmd,
        "test_command": test_cmd,
        "typecheck_command": typecheck_cmd,
        # Branch info
        "branch_name": queue_item.branch_name if queue_item else "",
        # Workspace path
        "workspace_path": str(config.get_workspace_path(repo.key)),
    }


def render_prompt(
    config: Config,
    repo: RepoConfig,
    issue: Issue,
    queue_item: QueueItem | None = None,
) -> str:
    """
    Render a Claude Code prompt for an issue.

    Args:
        config: Application configuration.
        repo: Repository configuration.
        issue: GitHub issue.
        queue_item: Queue item if available.

    Returns:
        Rendered prompt string.
    """
    # Load the template
    template_path = config.config_path.parent / repo.prompts.template

    # Fall back to generic template if repo-specific not found
    if not template_path.exists():
        template_path = config.config_path.parent / "templates/prompts/generic.md"

    if not template_path.exists():
        # Use built-in fallback
        template = get_fallback_prompt_template()
    else:
        template = load_template(template_path)

    context = build_prompt_context(config, repo, issue, queue_item)
    return render_template(template, context)


def render_pr_body(
    config: Config,
    repo: RepoConfig,
    issue: Issue,
    queue_item: QueueItem,
    summary: str = "",
    solution: str = "",
    tests: str = "",
    notes: str = "",
) -> str:
    """
    Render a PR body for an issue.

    Args:
        config: Application configuration.
        repo: Repository configuration.
        issue: GitHub issue.
        queue_item: Queue item.
        summary: Brief summary of changes.
        solution: Description of the solution.
        tests: Description of tests added/modified.
        notes: Additional notes.

    Returns:
        Rendered PR body string.
    """
    template = get_pr_body_template()

    context = build_prompt_context(config, repo, issue, queue_item)
    context.update(
        {
            "summary": summary or "<!-- Add a brief summary of changes -->",
            "solution": solution or "<!-- Describe your solution -->",
            "tests": tests or "<!-- Describe tests added/modified -->",
            "notes": notes or "<!-- Any additional notes -->",
        }
    )

    return render_template(template, context)


def render_pr_title(
    issue: Issue,
    config: Config | None = None,
    commit_type: str | None = None,
    scope: str | None = None,
    breaking: bool = False,
) -> str:
    """
    Generate a PR title from an issue using conventional commits format.

    Args:
        issue: GitHub issue.
        config: Application configuration (for commit settings).
        commit_type: Type of commit (fix, feat, etc.). If None, inferred from labels.
        scope: Optional scope for the PR.
        breaking: Whether this is a breaking change.

    Returns:
        PR title string.
    """
    title = issue.title

    # If no config, return simple title
    if config is None:
        return truncate(title, 72)

    commit_config = config.global_config.commit

    # If conventional commits disabled, return simple title
    if not commit_config.use_conventional:
        return truncate(title, 72)

    # Infer commit type from issue labels if not provided
    if commit_type is None:
        commit_type = infer_commit_type_from_labels(issue.labels, commit_config.default_type)

    # Format using conventional commits
    formatted = commit_config.format_pr_title(
        message=title,
        commit_type=commit_type,
        scope=scope,
        breaking=breaking,
    )

    return truncate(formatted, 72)


def infer_commit_type_from_labels(labels: list[str], default: str = "fix") -> str:
    """
    Infer commit type from issue labels.

    Args:
        labels: List of issue labels.
        default: Default type if no match found.

    Returns:
        Inferred commit type.
    """
    labels_lower = [label.lower() for label in labels]

    # Map common labels to commit types
    label_mappings = {
        "bug": "fix",
        "fix": "fix",
        "bugfix": "fix",
        "feature": "feat",
        "enhancement": "feat",
        "feat": "feat",
        "documentation": "docs",
        "docs": "docs",
        "style": "style",
        "refactor": "refactor",
        "refactoring": "refactor",
        "performance": "perf",
        "perf": "perf",
        "test": "test",
        "tests": "test",
        "testing": "test",
        "chore": "chore",
        "maintenance": "chore",
        "ci": "ci",
        "build": "build",
    }

    for label in labels_lower:
        for key, commit_type in label_mappings.items():
            if key in label:
                return commit_type

    return default


def render_issues_report(
    issues: list[Issue],
    repo_name: str,
    labels: list[str],
) -> str:
    """
    Render a markdown report of issues.

    Args:
        issues: List of issues.
        repo_name: Repository name.
        labels: Labels used for filtering.

    Returns:
        Markdown report string.
    """
    lines = [
        f"# Issues Report: {repo_name}",
        "",
        f"**Labels:** {', '.join(labels) if labels else 'all'}",
        f"**Count:** {len(issues)}",
        "",
        "## Issues",
        "",
    ]

    if not issues:
        lines.append("_No issues found matching the criteria._")
    else:
        lines.append("| # | Title | Labels | Updated |")
        lines.append("|---|-------|--------|---------|")

        for issue in issues:
            labels_str = ", ".join(issue.labels[:3])  # Limit labels shown
            if len(issue.labels) > 3:
                labels_str += f" (+{len(issue.labels) - 3})"

            title_display = truncate(issue.title, 60)
            lines.append(
                f"| [{issue.number}]({issue.url}) | {title_display} | {labels_str} | {issue.updated_at[:10]} |"
            )

    lines.extend(["", "---", "_Generated by OSS Orchestrator_"])

    return "\n".join(lines)


def get_fallback_prompt_template() -> str:
    """Get the built-in fallback prompt template."""
    return """\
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
"""


def get_pr_body_template() -> str:
    """Get the built-in PR body template."""
    return """\
## Summary
$summary

## Related Issue
Fixes #$issue_number

**Issue:** $issue_title
**URL:** $issue_url

## Problem
$issue_body

## Solution
$solution

## Tests
$tests

## Checklist
- [ ] Code follows project style guidelines
- [ ] Tests added/updated and passing
- [ ] Documentation updated (if applicable)
- [ ] Self-review completed

## Additional Notes
$notes
"""


def save_rendered_output(content: str, path: Path) -> None:
    """
    Save rendered content to a file.

    Args:
        content: Content to save.
        path: Output file path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    log_debug("Saved rendered output to %s", path)
