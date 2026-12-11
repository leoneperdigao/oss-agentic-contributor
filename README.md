# OSS Agentic Contributor

A configurable meta-repo orchestrator for managing open-source contributions across multiple upstream repositories. Designed for safety-first workflows with Claude Code integration.

## Features

- 🔒 **Safe by Default**: Never pushes to upstream, never creates PRs automatically
- 📋 **Multi-Repo Support**: Manage contributions to multiple repositories from one place
- 🎯 **Issue Discovery**: Find and filter issues by labels across configured repos
- 📝 **Work Queue**: Track pinned issues and their progress
- 🤖 **Claude Code Integration**: Generate ready-to-use prompts for AI-assisted development
- 📄 **PR Artifact Generation**: Create PR titles, bodies, and commands without auto-submission
- ✅ **Configurable Checks**: Run repo-specific lint, test, and format commands

## Safety Guarantees

This tool is designed with multiple safety mechanisms:

1. **Fork-based workflow**: Always clones user forks, not upstream repos
2. **No automatic PR creation**: Only generates PR artifacts and manual commands
3. **No upstream pushes**: Push commands are only for user forks
4. **Confirmation required**: Critical actions require explicit user confirmation
5. **No token leakage**: Credentials are never logged or displayed

## Quickstart

### Prerequisites

- Python 3.10+
- Git
- GitHub CLI (`gh`) authenticated: `gh auth login`
- uv (recommended) or pip

### Installation

```bash
# Clone or navigate to the orchestrator directory
cd oss-orchestrator

# Install with uv (recommended)
uv pip install -e .

# Or with pip
pip install -e .
```

### Initialize Workspace

```bash
# Initialize configuration and directory structure
oss-orchestrator init

# This creates:
# - config.yaml (main configuration)
# - templates/prompts/ (Claude Code prompt templates)
# - workspace/ (where repos will be cloned)
# - reports/, prompts_out/, pr_out/ (output directories)
```

### Basic Workflow

```bash
# 1. Sync repositories (clones your forks)
oss-orchestrator sync

# 2. List issues for a repository
oss-orchestrator list-issues --repo lc

# 3. Pin an interesting issue to your work queue
oss-orchestrator pin lc 12345

# 4. Start work (creates branch, generates Claude prompt)
oss-orchestrator start lc 12345

# 5. [Do the work with Claude Code using the generated prompt]

# 6. Run checks
oss-orchestrator check lc

# 7. Generate PR artifacts (does NOT create PR)
oss-orchestrator pr lc 12345

# 8. Manually push and create PR using the generated commands
```

## Commands Reference

### `init`

Initialize the workspace and create default configuration.

```bash
oss-orchestrator init [--force]
```

Options:
- `--force`: Overwrite existing configuration

### `sync`

Clone or update repository forks.

```bash
oss-orchestrator sync [--repo KEY] [--no-fork]
```

Options:
- `--repo KEY`: Sync only a specific repository
- `--no-fork`: Clone upstream directly (not recommended)

### `list-issues`

List issues from a repository.

```bash
oss-orchestrator list-issues --repo KEY [--labels LABEL ...] [--limit N] [--state STATE] [--report]
```

Options:
- `--repo KEY`: Repository key (required)
- `--labels`: Filter by labels (overrides config defaults)
- `--limit`: Maximum issues to fetch (default: 20)
- `--state`: Issue state: open, closed, all (default: open)
- `--report`: Write markdown report to file
- `--skip-viability`: Show every matching issue, including ones not open to you

By default `list-issues` drops issues you can't take: assigned to someone else, claimed in the
body or a comment, with an open linked PR, carrying a blocking label (`needs-*`, triage,
for-maintainers, deferred, stale, "not ready"), described by a maintainer as internal work, or with
no maintainer signal (no welcoming label, no maintainer comment). If the repo sets `ready_labels`,
one of those labels is required instead. It prints how many it dropped and why; `--verbose` shows each issue's reason. An issue whose details can't be fetched is dropped, not shown.

### `pin`

Add an issue to the work queue.

```bash
oss-orchestrator pin REPO ISSUE_NUMBER
```

### `unpin`

Remove an issue from the work queue.

```bash
oss-orchestrator unpin REPO ISSUE_NUMBER
```

### `start`

Start work on a pinned issue. Creates a branch and generates a Claude Code prompt.

```bash
oss-orchestrator start REPO ISSUE_NUMBER [--force]
```

Options:
- `--force`: Start even if working tree is not clean

### `status`

Show work queue and repository status.

```bash
oss-orchestrator status [--repo KEY]
```

### `check`

Run repository-specific checks.

```bash
oss-orchestrator check REPO [--lint] [--test] [--format]
```

Options:
- `--lint`: Run only lint checks
- `--test`: Run only tests
- `--format`: Run only format checks

### `pr`

Generate PR artifacts. **Does NOT create a PR.**

```bash
oss-orchestrator pr REPO ISSUE_NUMBER [--summary TEXT] [--draft]
```

Options:
- `--summary`: PR summary text
- `--draft`: Generate command for draft PR

## Configuration

The tool is configured via `config.yaml`:

```yaml
global:
  workspace_dir: "workspace"
  default_labels:
    - "good first issue"
    - "help wanted"
  report_path: "reports/issues.md"
  queue_path: "queue.yaml"
  branch:
    pattern: "{repo_key}/{issue}-{slug}"
  pr:
    mode: "artifacts_only"  # SAFE: Never auto-create PRs
    allow_pr_to_upstream: false  # SAFE: Fork workflow only

repos:
  - key: "lc"
    name: "langchain-community"
    upstream: "langchain-ai/langchain-community"
    default_labels:
      - "good first issue"
    checkout_branch: "main"
    commands:
      format: ["python", "-m", "ruff", "format", "."]
      lint: ["python", "-m", "ruff", "check", "."]
      test: ["python", "-m", "pytest", "-q"]
    prompts:
      template: "templates/prompts/langchain_community.md"
```

### Adding a New Repository

Simply add a new entry to the `repos` list:

```yaml
repos:
  # ... existing repos ...
  
  - key: "myrepo"  # Short key for CLI commands
    name: "my-repository"  # Directory name in workspace
    upstream: "org/my-repository"  # GitHub org/repo
    default_labels:
      - "good first issue"
    # Optional: labels the upstream requires before it takes an outside PR,
    # e.g. ["accepted"] for UKGovernmentBEIS/inspect_ai, ["help wanted"] for modelcontextprotocol/python-sdk
    ready_labels: []
    checkout_branch: "main"
    commands:
      lint: ["npm", "run", "lint"]
      test: ["npm", "test"]
    prompts:
      template: "templates/prompts/generic.md"
```

No code changes required for common cases.

## Prompt Templates

Prompt templates are used to generate context for Claude Code. They use Python's `string.Template` syntax with `$variable` placeholders.

### Available Variables

| Variable | Description |
|----------|-------------|
| `$repo_key` | Short repository key |
| `$repo_name` | Repository name |
| `$upstream` | Full upstream path (org/repo) |
| `$workspace_path` | Local workspace path |
| `$branch_name` | Branch name for this issue |
| `$issue_number` | Issue number |
| `$issue_title` | Issue title |
| `$issue_url` | Issue URL |
| `$issue_body` | Issue description |
| `$issue_labels` | Comma-separated labels |
| `$format_command` | Configured format command |
| `$lint_command` | Configured lint command |
| `$test_command` | Configured test command |

### Creating Custom Templates

Create templates in `templates/prompts/`:

```markdown
# Task: $repo_name Issue #$issue_number

## Issue
$issue_body

## Guidelines
- Your custom guidelines here
- Commands: $lint_command

## Acceptance Criteria
- [ ] Issue resolved
- [ ] Tests pass
```

Reference in config:
```yaml
prompts:
  template: "templates/prompts/mytemplate.md"
```

## Work Queue

The work queue (`queue.yaml`) tracks pinned issues:

```yaml
items:
  - repo_key: lc
    issue_number: 12345
    title: "Fix authentication bug"
    url: "https://github.com/langchain-ai/langchain-community/issues/12345"
    labels: ["bug", "good first issue"]
    branch_name: "lc/12345-fix-authentication-bug"
    status: "in_progress"  # pinned, in_progress, pr_ready, submitted, abandoned
    created_at: "2024-01-15T10:00:00Z"
    updated_at: "2024-01-16T14:30:00Z"
```

## Directory Structure

```
oss-orchestrator/
├── config.yaml           # Main configuration
├── queue.yaml           # Work queue (auto-generated)
├── workspace/           # Cloned repositories
│   ├── langchain-community/
│   └── garak/
├── templates/
│   └── prompts/         # Claude Code prompt templates
├── reports/             # Generated issue reports
├── prompts_out/         # Generated prompts per issue
│   └── lc/
│       └── 12345.md
├── pr_out/              # Generated PR bodies
│   └── lc/
│       └── 12345.md
└── src/oss_orchestrator/ # Source code
```

## Development

### Setup Development Environment

```bash
# Install with dev dependencies
uv pip install -e ".[dev]"

# Or using make
make dev
```

### Run Tests

```bash
make test
# or
uv run pytest tests/ -v
```

### Run Linting

```bash
make lint
# or
uv run ruff check src/ tests/
```

### Run All Checks

```bash
make all  # format, lint, typecheck, test
```

## Dependencies

This tool uses minimal dependencies:

- **PyYAML** (6.0+): For YAML configuration parsing

All other functionality uses the Python standard library. External tools required:
- `git`: Version control
- `gh`: GitHub CLI for issue fetching and fork management

## Troubleshooting

### "GitHub CLI not authenticated"

Run `gh auth login` and follow the prompts.

### "Repository not found in configuration"

Check that the repo key matches what's in `config.yaml`.

### "Working tree is not clean"

Commit or stash your changes before starting new work, or use `--force`.

### Commands fail with "command not found"

Ensure the required tools (ruff, pytest, etc.) are installed in the repo's environment:
```bash
cd workspace/langchain-community
pip install -e ".[dev]"
```

## License

MIT License - See LICENSE file for details.

## Contributing

Contributions welcome! Please:
1. Fork this repository
2. Create a feature branch
3. Make your changes
4. Run tests: `make test`
5. Submit a PR

---

**Remember**: This tool generates PR artifacts and commands but **never creates PRs automatically**. Always review generated content before manual submission.
