"""Tests for utility functions."""

from oss_orchestrator.utils import (
    format_markdown_table,
    format_table,
    mask_token,
    sanitize_for_log,
    slugify,
    truncate,
)


class TestSlugify:
    """Tests for slugify function."""

    def test_basic_slugify(self):
        """Test basic text slugification."""
        assert slugify("Hello World") == "hello-world"
        assert slugify("Fix Bug #123") == "fix-bug-123"

    def test_special_characters(self):
        """Test removal of special characters."""
        assert slugify("feat: add feature!") == "feat-add-feature"
        assert slugify("fix(core): bug [urgent]") == "fixcore-bug-urgent"

    def test_max_length(self):
        """Test max length truncation."""
        long_text = "this is a very long title that should be truncated"
        result = slugify(long_text, max_length=20)
        assert len(result) <= 20
        # Should not cut in middle of word
        assert not result.endswith("-")

    def test_empty_result(self):
        """Test fallback for empty result."""
        assert slugify("!!!") == "work"
        assert slugify("") == "work"


class TestTruncate:
    """Tests for truncate function."""

    def test_no_truncation_needed(self):
        """Test when text is short enough."""
        assert truncate("short", 10) == "short"

    def test_truncation(self):
        """Test truncation with suffix."""
        assert truncate("this is too long", 10) == "this is..."

    def test_custom_suffix(self):
        """Test custom truncation suffix."""
        assert truncate("this is too long", 12, suffix=">>") == "this is to>>"


class TestFormatTable:
    """Tests for format_table function."""

    def test_basic_table(self):
        """Test basic table formatting."""
        headers = ["Name", "Value"]
        rows = [["foo", "1"], ["bar", "2"]]
        result = format_table(headers, rows)

        assert "Name" in result
        assert "Value" in result
        assert "foo" in result
        assert "bar" in result

    def test_empty_rows(self):
        """Test empty table."""
        headers = ["Col1", "Col2"]
        result = format_table(headers, [])
        assert result == "(no data)"

    def test_max_width(self):
        """Test max width constraint."""
        headers = ["Column"]
        rows = [["very long content here"]]
        result = format_table(headers, rows, max_width=10)

        lines = result.split("\n")
        # Content should be truncated
        assert len(lines[2]) <= 15  # Some padding allowed


class TestFormatMarkdownTable:
    """Tests for format_markdown_table function."""

    def test_basic_markdown_table(self):
        """Test basic markdown table."""
        headers = ["Name", "Value"]
        rows = [["foo", "1"], ["bar", "2"]]
        result = format_markdown_table(headers, rows)

        assert "| Name | Value |" in result
        assert "| --- | --- |" in result  # Has spaces around ---
        assert "| foo | 1 |" in result

    def test_empty_rows(self):
        """Test empty markdown table."""
        headers = ["Col"]
        result = format_markdown_table(headers, [])
        assert "_No data_" in result

    def test_escapes_pipes(self):
        """Test that pipe characters are escaped."""
        headers = ["Data"]
        rows = [["value|with|pipes"]]
        result = format_markdown_table(headers, rows)

        assert "\\|" in result


class TestSanitizeForLog:
    """Tests for sanitize_for_log function."""

    def test_sanitizes_github_token(self):
        """Test GitHub token sanitization."""
        text = "Using token ghp_1234567890abcdefghijklmnopqrstuvwxyz"
        result = sanitize_for_log(text)

        assert "ghp_" not in result
        assert "[REDACTED]" in result

    def test_sanitizes_bearer_token(self):
        """Test Bearer token sanitization."""
        text = "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
        result = sanitize_for_log(text)

        assert "eyJ" not in result
        assert "[REDACTED]" in result

    def test_preserves_safe_text(self):
        """Test that safe text is preserved."""
        text = "This is a normal log message"
        result = sanitize_for_log(text)

        assert result == text


class TestMaskToken:
    """Tests for mask_token function."""

    def test_short_token(self):
        """Test masking short tokens."""
        assert mask_token("abcd") == "****"
        assert mask_token("12345678") == "********"

    def test_long_token(self):
        """Test masking long tokens."""
        result = mask_token("ghp_1234567890abcdefghijklmnopqrstuvwxyz")

        assert result.startswith("ghp_")
        assert result.endswith("wxyz")
        assert "*" in result
