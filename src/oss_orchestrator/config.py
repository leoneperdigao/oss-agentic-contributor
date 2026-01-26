"""
Configuration management for OSS Orchestrator.

Handles loading, validating, and accessing configuration from YAML files.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Raised when configuration is invalid or missing."""

    pass


@dataclass
class BranchConfig:
    """Branch naming configuration."""

    pattern: str = "{repo_key}/{issue}-{slug}"

    def format_branch_name(self, repo_key: str, issue: int | str, slug: str = "work") -> str:
        """Format a branch name using the configured pattern."""
        return self.pattern.format(repo_key=repo_key, issue=issue, slug=slug)


@dataclass
class PRConfig:
    """Pull request configuration."""

    mode: str = "artifacts_only"  # "artifacts_only" | "draft_to_fork" | "interactive"
    allow_pr_to_upstream: bool = False
    template: str = "templates/pr/default.md"


@dataclass
class GlobalConfig:
    """Global configuration settings."""

    workspace_dir: str = "workspace"
    default_labels: list[str] = field(default_factory=lambda: ["good first issue", "help wanted"])
    report_path: str = "reports/issues.md"
    queue_path: str = "queue.yaml"
    branch: BranchConfig = field(default_factory=BranchConfig)
    pr: PRConfig = field(default_factory=PRConfig)
    prompts_out_dir: str = "prompts_out"
    pr_out_dir: str = "pr_out"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GlobalConfig:
        """Create GlobalConfig from dictionary."""
        branch_data = data.get("branch", {})
        pr_data = data.get("pr", {})

        return cls(
            workspace_dir=data.get("workspace_dir", "workspace"),
            default_labels=data.get("default_labels", ["good first issue", "help wanted"]),
            report_path=data.get("report_path", "reports/issues.md"),
            queue_path=data.get("queue_path", "queue.yaml"),
            branch=BranchConfig(pattern=branch_data.get("pattern", "{repo_key}/{issue}-{slug}")),
            pr=PRConfig(
                mode=pr_data.get("mode", "artifacts_only"),
                allow_pr_to_upstream=pr_data.get("allow_pr_to_upstream", False),
                template=pr_data.get("template", "templates/pr/default.md"),
            ),
            prompts_out_dir=data.get("prompts_out_dir", "prompts_out"),
            pr_out_dir=data.get("pr_out_dir", "pr_out"),
        )


@dataclass
class RepoCommands:
    """Repository-specific commands."""

    format: list[str] = field(default_factory=list)
    lint: list[str] = field(default_factory=list)
    test: list[str] = field(default_factory=list)
    typecheck: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RepoCommands:
        """Create RepoCommands from dictionary."""
        return cls(
            format=data.get("format", []),
            lint=data.get("lint", []),
            test=data.get("test", []),
            typecheck=data.get("typecheck", []),
        )


@dataclass
class RepoPromptsConfig:
    """Repository-specific prompt configuration."""

    template: str = "templates/prompts/generic.md"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RepoPromptsConfig:
        """Create RepoPromptsConfig from dictionary."""
        return cls(template=data.get("template", "templates/prompts/generic.md"))


@dataclass
class RepoConfig:
    """Configuration for a single repository."""

    key: str
    name: str
    upstream: str
    default_labels: list[str] = field(default_factory=lambda: ["good first issue", "help wanted"])
    checkout_branch: str = "main"
    commands: RepoCommands = field(default_factory=RepoCommands)
    prompts: RepoPromptsConfig = field(default_factory=RepoPromptsConfig)
    fork: str | None = None  # If None, will be resolved via gh

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RepoConfig:
        """Create RepoConfig from dictionary."""
        if "key" not in data:
            raise ConfigError("Repository configuration must have a 'key' field")
        if "name" not in data:
            raise ConfigError("Repository configuration must have a 'name' field")
        if "upstream" not in data:
            raise ConfigError("Repository configuration must have an 'upstream' field")

        commands_data = data.get("commands", {})
        prompts_data = data.get("prompts", {})

        return cls(
            key=data["key"],
            name=data["name"],
            upstream=data["upstream"],
            default_labels=data.get("default_labels", ["good first issue", "help wanted"]),
            checkout_branch=data.get("checkout_branch", "main"),
            commands=RepoCommands.from_dict(commands_data),
            prompts=RepoPromptsConfig.from_dict(prompts_data),
            fork=data.get("fork"),
        )

    @property
    def upstream_owner(self) -> str:
        """Get the upstream repository owner."""
        return self.upstream.split("/")[0]

    @property
    def upstream_repo(self) -> str:
        """Get the upstream repository name."""
        return self.upstream.split("/")[1]


@dataclass
class Config:
    """Main configuration container."""

    global_config: GlobalConfig
    repos: dict[str, RepoConfig]
    config_path: Path

    @classmethod
    def from_dict(cls, data: dict[str, Any], config_path: Path) -> Config:
        """Create Config from dictionary."""
        global_data = data.get("global", {})
        repos_data = data.get("repos", [])

        repos = {}
        for repo_data in repos_data:
            repo = RepoConfig.from_dict(repo_data)
            repos[repo.key] = repo

        return cls(
            global_config=GlobalConfig.from_dict(global_data),
            repos=repos,
            config_path=config_path,
        )

    def get_repo(self, key: str) -> RepoConfig:
        """Get repository configuration by key."""
        if key not in self.repos:
            available = ", ".join(self.repos.keys()) or "(none configured)"
            raise ConfigError(
                f"Repository '{key}' not found in configuration. Available repos: {available}"
            )
        return self.repos[key]

    def get_workspace_path(self, repo_key: str | None = None) -> Path:
        """Get the workspace directory path, optionally for a specific repo."""
        base = self.config_path.parent / self.global_config.workspace_dir
        if repo_key:
            repo = self.get_repo(repo_key)
            return base / repo.name
        return base

    def get_prompts_out_path(self, repo_key: str, issue: int | str) -> Path:
        """Get the output path for a generated prompt."""
        base = self.config_path.parent / self.global_config.prompts_out_dir
        return base / repo_key / f"{issue}.md"

    def get_pr_out_path(self, repo_key: str, issue: int | str) -> Path:
        """Get the output path for a generated PR body."""
        base = self.config_path.parent / self.global_config.pr_out_dir
        return base / repo_key / f"{issue}.md"

    def get_queue_path(self) -> Path:
        """Get the queue file path."""
        return self.config_path.parent / self.global_config.queue_path

    def get_report_path(self) -> Path:
        """Get the report file path."""
        return self.config_path.parent / self.global_config.report_path


def load_config(config_path: Path | None = None) -> Config:
    """
    Load configuration from a YAML file.

    Args:
        config_path: Path to the configuration file. If None, searches for
                    config.yaml in the current directory and parent directories.

    Returns:
        Config object with loaded configuration.

    Raises:
        ConfigError: If the configuration file is not found or invalid.
    """
    if config_path is None:
        config_path = find_config_file()

    if not config_path.exists():
        raise ConfigError(f"Configuration file not found: {config_path}")

    try:
        with open(config_path) as f:
            data = yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in configuration file: {e}")

    return Config.from_dict(data, config_path)


def find_config_file() -> Path:
    """
    Find the configuration file by searching current and parent directories.

    Returns:
        Path to the configuration file.

    Raises:
        ConfigError: If no configuration file is found.
    """
    search_names = ["config.yaml", "config.yml", ".oss-orchestrator.yaml"]
    current = Path.cwd()

    # Search up the directory tree
    for _ in range(10):  # Limit search depth
        for name in search_names:
            candidate = current / name
            if candidate.exists():
                return candidate
        parent = current.parent
        if parent == current:
            break
        current = parent

    raise ConfigError(
        "No configuration file found. Run 'oss-orchestrator init' to create one, "
        "or create config.yaml in your project directory."
    )


def create_default_config(path: Path) -> None:
    """
    Create a default configuration file.

    Args:
        path: Path where the configuration file should be created.
    """
    default_config = """\
# OSS Contribution Orchestrator Configuration
# See README.md for full documentation

global:
  workspace_dir: "workspace"
  default_labels:
    - "good first issue"
    - "help wanted"
  report_path: "reports/issues.md"
  queue_path: "queue.yaml"
  prompts_out_dir: "prompts_out"
  pr_out_dir: "pr_out"
  branch:
    pattern: "{repo_key}/{issue}-{slug}"
  pr:
    # SAFE DEFAULT: Only generate PR artifacts, never create PRs automatically
    mode: "artifacts_only"
    # SAFE DEFAULT: Never allow PRs to upstream repos
    allow_pr_to_upstream: false

repos:
  - key: "lc"
    name: "langchain-community"
    upstream: "langchain-ai/langchain-community"
    default_labels:
      - "good first issue"
      - "help wanted"
    checkout_branch: "main"
    commands:
      format:
        - "python"
        - "-m"
        - "ruff"
        - "format"
        - "."
      lint:
        - "python"
        - "-m"
        - "ruff"
        - "check"
        - "."
      test:
        - "python"
        - "-m"
        - "pytest"
        - "-q"
    prompts:
      template: "templates/prompts/langchain_community.md"

  - key: "garak"
    name: "garak"
    upstream: "NVIDIA/garak"
    default_labels:
      - "good first issue"
    checkout_branch: "main"
    commands:
      lint:
        - "python"
        - "-m"
        - "ruff"
        - "check"
        - "."
      test:
        - "python"
        - "-m"
        - "pytest"
        - "-q"
    prompts:
      template: "templates/prompts/garak.md"
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        f.write(default_config)
