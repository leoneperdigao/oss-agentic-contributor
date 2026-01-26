# Claude Code Task: Hugging Face Transformers Issue #{{ issue_number }}

## Context
You are contributing to **Hugging Face Transformers**, the leading library for state-of-the-art machine learning models.

- **Repository:** huggingface/transformers
- **Working Directory:** `{{ workspace_path }}`
- **Branch:** `{{ branch_name }}`
- **Default Branch:** {{ default_branch }}

## Issue Details
- **Title:** {{ issue_title }}
- **URL:** {{ issue_url }}
- **Labels:** {{ issue_labels }}
- **Author:** {{ issue_author }}

### Issue Description
{{ issue_body }}

## Transformers Architecture Overview

### Core Components
1. **Models** (`src/transformers/models/`) - Model implementations (BERT, GPT, T5, etc.)
2. **Tokenizers** (`src/transformers/tokenization_*`) - Text tokenization
3. **Configuration** (`src/transformers/configuration_*`) - Model configs
4. **Pipelines** (`src/transformers/pipelines/`) - High-level inference APIs
5. **Trainer** (`src/transformers/trainer*.py`) - Training utilities

### Directory Structure
```
transformers/
├── src/transformers/
│   ├── models/           # All model implementations
│   │   ├── bert/         # BERT family
│   │   ├── gpt2/         # GPT-2
│   │   ├── llama/        # LLaMA
│   │   └── ...
│   ├── pipelines/        # Inference pipelines
│   ├── tokenization_*.py # Tokenizers
│   ├── configuration_*.py # Configs
│   ├── modeling_*.py     # Base modeling utilities
│   └── trainer*.py       # Training code
├── tests/                # Test files
│   ├── models/           # Model-specific tests
│   └── ...
└── docs/                 # Documentation
```

## Transformers-Specific Guidelines

### 1. Adding/Modifying Models
```python
from transformers import PreTrainedModel, PretrainedConfig

class MyConfig(PretrainedConfig):
    model_type = "my_model"
    
    def __init__(self, vocab_size=30522, hidden_size=768, **kwargs):
        super().__init__(**kwargs)
        self.vocab_size = vocab_size
        self.hidden_size = hidden_size

class MyModel(PreTrainedModel):
    config_class = MyConfig
    base_model_prefix = "my_model"
    
    def __init__(self, config):
        super().__init__(config)
        # Initialize layers
        
    def forward(self, input_ids, attention_mask=None, **kwargs):
        # Implementation
        pass
```

### 2. Testing Requirements
- Add tests in `tests/models/my_model/` for new models
- Use `@require_torch`, `@require_tf` decorators for framework-specific tests
- Mock heavy operations in unit tests
- Integration tests should be marked appropriately

### 3. Documentation
- Add docstrings following NumPy style
- Update model card if adding new model
- Add examples in docstrings

## Commands to Run
```bash
# Navigate to workspace
cd {{ workspace_path }}

# Install in development mode
pip install -e ".[dev]"

# Run linting
make fixup  # or: ruff check src tests --fix

# Run specific tests
pytest tests/models/bert/test_modeling_bert.py -v

# Run tests for a specific file you modified
pytest tests/path/to/test_file.py -v -k "test_name"

# Type checking
mypy src/transformers/
```

## Acceptance Criteria
- [ ] Implementation matches issue requirements
- [ ] Code follows Transformers patterns and conventions
- [ ] Type hints added for all public APIs
- [ ] Docstrings with examples added (NumPy style)
- [ ] Unit tests added with good coverage
- [ ] Tests use appropriate decorators (@require_torch, etc.)
- [ ] Linting passes (`ruff check`)
- [ ] Tests pass (`pytest`)
- [ ] No breaking changes to existing APIs
- [ ] Documentation updated if needed

## Common Patterns

### Device-Agnostic Code
```python
# Get device from model
device = next(self.parameters()).device

# Move tensors to device
input_ids = input_ids.to(device)
```

### Optional Dependencies
```python
from transformers.utils import is_torch_available, is_tf_available

if is_torch_available():
    import torch
```

### Test Decorators
```python
from transformers.testing_utils import require_torch, slow

@require_torch
def test_model_forward():
    # Test that requires PyTorch
    pass

@slow
def test_model_from_pretrained():
    # Slow test (downloads model)
    pass
```

## Additional Notes
- Check similar existing models for implementation patterns
- Follow the existing code style strictly
- Keep backwards compatibility in mind
- Run the slow tests locally before submitting if you modify core functionality
- The CI will run extensive tests, but local testing helps catch issues early
