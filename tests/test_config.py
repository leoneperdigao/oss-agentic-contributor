"""Tests for configuration module."""

import tempfile
from pathlib import Path

import pytest
import yaml

from oss_orchestrator.config import (
    BranchConfig,
    Config,
    ConfigError,
    GlobalConfig,
    PRConfig,
    RepoConfig,
    create_default_config,
    load_config,
)


class TestBranchConfig:
    """Tests for BranchConfig."""

    def test_default_pattern(self):
        """Test default branch pattern."""
        config = BranchConfig()
        assert config.pattern == "{repo_key}/{issue}-{slug}"

    def test_format_branch_name(self):
        """Test branch name formatting."""
        config = BranchConfig(pattern="{repo_key}/{issue}-{slug}")
        name = config.format_branch_name("lc", 123, "fix-bug")
        assert name == "lc/123-fix-bug"

    def test_custom_pattern(self):
        """Test custom branch pattern."""
        config = BranchConfig(pattern="feature/{repo_key}-{issue}")
        name = config.format_branch_name("garak", 456, "ignored")
        assert name == "feature/garak-456"


class TestPRConfig:
    """Tests for PRConfig."""

    def test_default_values(self):
        """Test default PR config values."""
        config = PRConfig()
        assert config.mode == "artifacts_only"
        assert config.allow_pr_to_upstream is False

    def test_safe_defaults(self):
        """Ensure safe defaults are enforced."""
        config = PRConfig()
        # These defaults are critical for safety
        assert config.allow_pr_to_upstream is False
        assert config.mode == "artifacts_only"


class TestRepoConfig:
    """Tests for RepoConfig."""

    def test_from_dict_minimal(self):
        """Test creating RepoConfig with minimal data."""
        data = {
            "key": "test",
            "name": "test-repo",
            "upstream": "owner/repo",
        }
        config = RepoConfig.from_dict(data)
        assert config.key == "test"
        assert config.name == "test-repo"
        assert config.upstream == "owner/repo"
        assert config.checkout_branch == "main"

    def test_from_dict_full(self):
        """Test creating RepoConfig with all fields."""
        data = {
            "key": "lc",
            "name": "langchain-community",
            "upstream": "langchain-ai/langchain-community",
            "default_labels": ["bug", "enhancement"],
            "checkout_branch": "develop",
            "commands": {
                "lint": ["ruff", "check", "."],
                "test": ["pytest"],
            },
            "prompts": {
                "template": "templates/custom.md",
            },
        }
        config = RepoConfig.from_dict(data)
        assert config.key == "lc"
        assert config.default_labels == ["bug", "enhancement"]
        assert config.checkout_branch == "develop"
        assert config.commands.lint == ["ruff", "check", "."]
        assert config.prompts.template == "templates/custom.md"

    def test_from_dict_missing_key(self):
        """Test error on missing required key field."""
        data = {"name": "test", "upstream": "owner/repo"}
        with pytest.raises(ConfigError, match="must have a 'key' field"):
            RepoConfig.from_dict(data)

    def test_from_dict_missing_upstream(self):
        """Test error on missing required upstream field."""
        data = {"key": "test", "name": "test"}
        with pytest.raises(ConfigError, match="must have an 'upstream' field"):
            RepoConfig.from_dict(data)

    def test_upstream_owner_and_repo(self):
        """Test upstream owner and repo properties."""
        config = RepoConfig.from_dict(
            {
                "key": "test",
                "name": "test",
                "upstream": "langchain-ai/langchain-community",
            }
        )
        assert config.upstream_owner == "langchain-ai"
        assert config.upstream_repo == "langchain-community"


class TestGlobalConfig:
    """Tests for GlobalConfig."""

    def test_from_dict_defaults(self):
        """Test creating GlobalConfig with defaults."""
        config = GlobalConfig.from_dict({})
        assert config.workspace_dir == "workspace"
        assert "good first issue" in config.default_labels
        assert config.queue_path == "queue.yaml"
        assert config.pr.mode == "artifacts_only"
        assert config.pr.allow_pr_to_upstream is False

    def test_from_dict_custom(self):
        """Test creating GlobalConfig with custom values."""
        data = {
            "workspace_dir": "custom_workspace",
            "default_labels": ["custom-label"],
            "queue_path": "custom_queue.yaml",
            "branch": {"pattern": "custom/{issue}"},
            "pr": {"mode": "draft_to_fork"},
        }
        config = GlobalConfig.from_dict(data)
        assert config.workspace_dir == "custom_workspace"
        assert config.default_labels == ["custom-label"]
        assert config.queue_path == "custom_queue.yaml"
        assert config.branch.pattern == "custom/{issue}"
        assert config.pr.mode == "draft_to_fork"


class TestConfig:
    """Tests for Config."""

    def test_get_repo(self):
        """Test getting a repo by key."""
        config = Config(
            global_config=GlobalConfig.from_dict({}),
            repos={
                "lc": RepoConfig.from_dict(
                    {
                        "key": "lc",
                        "name": "langchain-community",
                        "upstream": "langchain-ai/langchain-community",
                    }
                ),
            },
            config_path=Path("/test/config.yaml"),
        )
        repo = config.get_repo("lc")
        assert repo.name == "langchain-community"

    def test_get_repo_not_found(self):
        """Test error when repo not found."""
        config = Config(
            global_config=GlobalConfig.from_dict({}),
            repos={},
            config_path=Path("/test/config.yaml"),
        )
        with pytest.raises(ConfigError, match="not found"):
            config.get_repo("nonexistent")

    def test_get_workspace_path(self):
        """Test getting workspace paths."""
        config = Config(
            global_config=GlobalConfig.from_dict({"workspace_dir": "workspace"}),
            repos={
                "lc": RepoConfig.from_dict(
                    {
                        "key": "lc",
                        "name": "langchain-community",
                        "upstream": "langchain-ai/langchain-community",
                    }
                ),
            },
            config_path=Path("/project/config.yaml"),
        )
        # Base workspace
        assert config.get_workspace_path() == Path("/project/workspace")
        # Repo-specific workspace
        assert config.get_workspace_path("lc") == Path("/project/workspace/langchain-community")


class TestLoadConfig:
    """Tests for load_config function."""

    def test_load_valid_config(self):
        """Test loading a valid config file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "config.yaml"
            config_data = {
                "global": {
                    "workspace_dir": "workspace",
                },
                "repos": [
                    {
                        "key": "test",
                        "name": "test-repo",
                        "upstream": "owner/repo",
                    }
                ],
            }
            with open(config_path, "w") as f:
                yaml.dump(config_data, f)

            config = load_config(config_path)
            assert "test" in config.repos
            assert config.repos["test"].upstream == "owner/repo"

    def test_load_nonexistent_config(self):
        """Test error on nonexistent config."""
        with pytest.raises(ConfigError, match="not found"):
            load_config(Path("/nonexistent/config.yaml"))

    def test_load_invalid_yaml(self):
        """Test error on invalid YAML."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "config.yaml"
            with open(config_path, "w") as f:
                f.write("invalid: yaml: content: [")

            with pytest.raises(ConfigError, match="Invalid YAML"):
                load_config(config_path)


class TestCreateDefaultConfig:
    """Tests for create_default_config function."""

    def test_creates_config_file(self):
        """Test that default config is created."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "config.yaml"
            create_default_config(config_path)

            assert config_path.exists()

            # Verify it's valid YAML
            with open(config_path) as f:
                data = yaml.safe_load(f)

            assert "global" in data
            assert "repos" in data
            assert data["global"]["pr"]["mode"] == "artifacts_only"
            assert data["global"]["pr"]["allow_pr_to_upstream"] is False

    def test_creates_parent_directories(self):
        """Test that parent directories are created."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "nested" / "dir" / "config.yaml"
            create_default_config(config_path)

            assert config_path.exists()


def test_ready_labels_must_be_a_list():
    """A bare string would be split into single characters and drop every issue."""
    data = {"key": "k", "name": "n", "upstream": "o/r", "ready_labels": "accepted"}
    with pytest.raises(ConfigError, match="ready_labels must be a list"):
        RepoConfig.from_dict(data)
