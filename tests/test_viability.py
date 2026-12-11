"""Tests for the issue viability filter."""

from oss_orchestrator.viability import assess

ME = "me"


def node(
    labels=(),
    body="",
    author="reporter",
    author_assoc="NONE",
    assignees=(),
    comments=(),
    prs=(),
):
    """Build an issue node shaped like the GraphQL response."""
    return {
        "number": 1,
        "author": {"login": author},
        "authorAssociation": author_assoc,
        "body": body,
        "assignees": {"nodes": [{"login": a} for a in assignees]},
        "labels": {"nodes": [{"name": n} for n in labels]},
        "comments": {
            "nodes": [
                {
                    "author": {"login": who},
                    "authorAssociation": assoc,
                    "body": text,
                    "createdAt": "2026-12-01T00:00:00Z",
                }
                for who, assoc, text in comments
            ]
        },
        "timelineItems": {"nodes": [{"source": {"number": n, "state": s}} for n, s in prs]},
    }


class TestAssess:
    """Each rule drops what it should and lets the rest through."""

    def test_welcoming_label_with_nothing_else_is_viable(self):
        assert assess(node(labels=["good first issue"]), ME) is None

    def test_assigned_to_someone_else_is_dropped(self):
        assert assess(node(labels=["help wanted"], assignees=["bob"]), ME) == "assigned to bob"

    def test_assigned_to_me_is_viable(self):
        assert assess(node(labels=["help wanted"], assignees=[ME]), ME) is None

    def test_blocking_labels_are_dropped(self):
        for label in ["needs-triage", "for-maintainers", "deferred", "not ready yet", "stale"]:
            assert assess(node(labels=["help wanted", label]), ME) == f"label {label}", label

    def test_open_linked_pr_is_dropped(self):
        assert assess(node(labels=["help wanted"], prs=[(9, "OPEN")]), ME) == "open PR #9"

    def test_closed_or_merged_pr_does_not_block(self):
        assert assess(node(labels=["help wanted"], prs=[(9, "CLOSED"), (10, "MERGED")]), ME) is None

    def test_reporter_claim_in_body_is_dropped(self):
        body = (
            "Steps...\n\nI have a fix with a test ready and will open the PR once this is triaged."
        )
        assert assess(node(labels=["help wanted"], body=body), ME) == "claimed by reporter"

    def test_commenter_claims_are_dropped(self):
        claims = [
            "Happy to open a PR once the issue is accepted.",
            "Yes, I'm still planning to open the PR.",
            "Hi, I would like to take this on.",
            "I have started a branch for this.",
            "Working on it!",
            "I'm on it",
            "I'll fix the bug",
            "I'll open PR",
            "I can take this",
        ]
        for text in claims:
            got = assess(node(labels=["help wanted"], comments=[("al", "NONE", text)]), ME)
            assert got == "claimed by al on 2026-12-01", text

    def test_my_own_claim_does_not_block(self):
        assert (
            assess(node(labels=["help wanted"], comments=[(ME, "NONE", "I'll take this")]), ME)
            is None
        )

    def test_maintainer_saying_work_is_internal_is_dropped(self):
        text = "The for-maintainers tag means an internal team member is already working on the design."
        got = assess(node(labels=["help wanted"], comments=[("m", "MEMBER", text)]), ME)
        assert got == "maintainer: internal"

    def test_no_maintainer_signal_is_dropped(self):
        assert assess(node(labels=["bug"]), ME) == "no maintainer signal"

    def test_maintainer_comment_counts_as_signal(self):
        got = assess(
            node(labels=["bug"], comments=[("m", "COLLABORATOR", "Confirmed, thanks.")]), ME
        )
        assert got is None

    def test_configured_ready_labels_are_strict(self):
        """Repos like inspect_ai only take PRs on `accepted`; a maintainer comment is not enough."""
        commented = node(labels=["bug"], comments=[("m", "MEMBER", "Thanks for the report.")])
        assert assess(commented, ME, ready_labels=["accepted"]) == "missing label accepted"
        assert assess(node(labels=["Accepted"]), ME, ready_labels=["accepted"]) is None

    def test_ready_labels_are_not_treated_as_blocking(self):
        """`triaged` / `triage/accepted` mean triage is done; configured ready labels never block."""
        assert assess(node(labels=["triaged"]), ME, ready_labels=["triaged"]) is None
        got = assess(node(labels=["triage/accepted"]), ME, ready_labels=["triage/accepted"])
        assert got is None
        assert assess(node(labels=["needs-design"]), ME, ready_labels=["needs-design"]) is None
        assert assess(node(labels=["help wanted", "triage/accepted"]), ME) is None

    def test_labels_that_invite_contributors_do_not_block(self):
        for label in [
            "needs contributor",
            "status: needs PR",
            "area: internals",
            "maintainer approved",
        ]:
            assert assess(node(labels=["help wanted", label]), ME) is None, label

    def test_ready_labels_match_case_insensitively_both_ways(self):
        assert assess(node(labels=["help wanted"]), ME, ready_labels=["Help Wanted"]) is None

    def test_my_own_issue_body_claim_does_not_block(self):
        assert assess(node(labels=["help wanted"], author=ME, body="I'll fix this."), ME) is None

    def test_maintainer_authored_issue_counts_as_signal(self):
        assert assess(node(labels=["bug"], author_assoc="MEMBER"), ME) is None

    def test_non_maintainer_saying_already_working_is_not_internal(self):
        text = "Someone is already working on X"
        got = assess(node(labels=["bug"], comments=[("x", "NONE", text)]), ME)
        assert got == "no maintainer signal"

    def test_questions_and_unrelated_first_person_lines_are_not_claims(self):
        for text in [
            "Is anyone working on this?",
            "I can't reproduce; I'll take a look at logs",
            "Thanks, I will fix my config",
            "Don't assign this to me please",
        ]:
            got = assess(node(labels=["help wanted"], comments=[("al", "NONE", text)]), ME)
            assert got is None, text
