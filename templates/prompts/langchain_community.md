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

### 1. Repository Structure
The langchain-community package is organized as follows:
- `libs/community/langchain_community/` - Main source code
  - `chat_models/` - Chat model integrations
  - `llms/` - LLM integrations
  - `embeddings/` - Embedding model integrations
  - `vectorstores/` - Vector store integrations
  - `document_loaders/` - Document loader integrations
  - `tools/` - Tool integrations
  - `retrievers/` - Retriever implementations
- `libs/community/tests/` - Test files

### 2. Coding Standards
- **Type hints are required** - LangChain uses strict typing with Pydantic
- **Docstrings are required** - Use Google-style docstrings
- **Follow existing patterns** - Look at similar integrations for guidance
- **Async support** - Implement async methods where appropriate
- **Error handling** - Use informative error messages

### 3. Integration Patterns
When adding a new integration:
```python
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, AIMessage
from pydantic import Field

class MyChatModel(BaseChatModel):
    """My custom chat model.
    
    Setup:
        Install the required package:
        ```bash
        pip install my-package
        ```
    
    Example:
        ```python
        from langchain_community.chat_models import MyChatModel
        
        model = MyChatModel(api_key="...")
        response = model.invoke("Hello!")
        ```
    """
    
    api_key: str = Field(..., description="API key for authentication")
    
    def _generate(self, messages: list[BaseMessage], **kwargs) -> ChatResult:
        # Implementation
        pass
```

### 4. Testing Requirements
- Add unit tests in `tests/unit_tests/`
- Add integration tests in `tests/integration_tests/` (if applicable)
- Use pytest fixtures and mocking appropriately
- Test both sync and async methods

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
python -m pytest tests/unit_tests/chat_models/test_mymodel.py -v

# Type check (optional but recommended)
python -m mypy libs/community/langchain_community/
```

## Acceptance Criteria
- [ ] Implementation matches issue requirements
- [ ] Code follows LangChain patterns and conventions
- [ ] Type hints added for all public APIs
- [ ] Pydantic model validation works correctly
- [ ] Docstrings with examples added
- [ ] Unit tests added with good coverage
- [ ] Integration tests added (if applicable)
- [ ] Linting passes (`ruff check .`)
- [ ] Tests pass (`pytest`)
- [ ] No breaking changes to existing APIs

## Common Patterns

### Pydantic V2 Migration
LangChain uses Pydantic V2. Key differences:
```python
# Use model_config instead of Config class
model_config = ConfigDict(arbitrary_types_allowed=True)

# Use Field instead of validator for simple cases
api_key: str = Field(default=..., description="...")

# Use field_validator for complex validation
@field_validator("api_key")
@classmethod
def validate_api_key(cls, v: str) -> str:
    if not v.startswith("sk-"):
        raise ValueError("Invalid API key format")
    return v
```

### Async Implementation
```python
async def _agenerate(self, messages: list[BaseMessage], **kwargs) -> ChatResult:
    # Async implementation
    pass

# If wrapping sync code:
async def _agenerate(self, messages: list[BaseMessage], **kwargs) -> ChatResult:
    return await asyncio.get_event_loop().run_in_executor(
        None, lambda: self._generate(messages, **kwargs)
    )
```

## Additional Notes
- Check similar existing integrations for patterns
- Keep dependencies minimal
- Document any new dependencies in the PR
- If adding a new provider, update the __init__.py exports
