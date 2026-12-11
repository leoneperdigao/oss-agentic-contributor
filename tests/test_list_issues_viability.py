"""The viability check fails closed in list-issues and in the GraphQL fetch."""

import argparse
import subprocess

from oss_orchestrator import cli, gh
from oss_orchestrator.config import RepoConfig
from oss_orchestrator.gh import Issue


def _issue(n):
    return Issue(n, f"issue {n}", "", "open", ["help wanted"], "a", "2026-12-01", "2026-12-01")


class _Config:
    def get_repo(self, key):
        return RepoConfig(key="r", name="r", upstream="o/r")


def _args():
    return argparse.Namespace(
        repo="r",
        labels=None,
        state="open",
        limit=20,
        report=False,
        sort="updated",
        min_score=0,
        exclude_with_pr=False,
        skip_viability=False,
    )


def test_issue_without_viability_data_is_dropped(monkeypatch, capsys):
    monkeypatch.setattr(cli, "list_issues", lambda *a, **k: [_issue(1), _issue(2)])
    monkeypatch.setattr(cli, "get_authenticated_user", lambda: "me")
    welcoming = {"labels": {"nodes": [{"name": "help wanted"}]}}
    monkeypatch.setattr(cli, "get_issue_viability_data", lambda repo, nums: {1: welcoming})
    assert cli.cmd_list_issues(_args(), _Config()) == 0
    captured = capsys.readouterr()
    out = captured.out + captured.err
    assert "unchecked 1" in out, "an issue with no viability data must be dropped as unchecked"
    assert "Total: 1 issues" in out


def test_auth_failure_is_reported_not_crashed(monkeypatch):
    monkeypatch.setattr(cli, "list_issues", lambda *a, **k: [_issue(1)])

    def no_user():
        raise gh.GitHubAuthError("GitHub CLI authentication required")

    monkeypatch.setattr(cli, "get_authenticated_user", no_user)
    assert cli.cmd_list_issues(_args(), _Config()) == 1, "auth failure exits 1 with a message"


def _completed(stdout):
    return subprocess.CompletedProcess(["gh"], 0, stdout=stdout, stderr="")


def test_failed_batch_is_left_out(monkeypatch):
    def boom(args, **k):
        raise gh.GitHubError("rate limited")

    monkeypatch.setattr(gh, "run_gh", boom)
    assert gh.get_issue_viability_data("o/r", [1, 2]) == {}, "a failed batch returns no data"


def test_null_data_is_left_out(monkeypatch):
    monkeypatch.setattr(gh, "run_gh", lambda args, **k: _completed('{"data": null, "errors": []}'))
    assert gh.get_issue_viability_data("o/r", [1]) == {}, "data: null must not crash"
