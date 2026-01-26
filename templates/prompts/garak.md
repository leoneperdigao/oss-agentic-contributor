# Claude Code Task: Garak Issue #$issue_number

## Context
You are contributing to **Garak**, an LLM vulnerability scanner from NVIDIA. Garak is designed to probe large language models for various vulnerabilities and weaknesses.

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

## Garak Architecture Overview

### Core Components
1. **Probes** (`garak/probes/`) - Generate test prompts to check for vulnerabilities
2. **Detectors** (`garak/detectors/`) - Analyze model responses for concerning patterns
3. **Generators** (`garak/generators/`) - Interface with LLMs (OpenAI, Hugging Face, etc.)
4. **Harnesses** (`garak/harnesses/`) - Orchestrate probe-generator-detector pipelines
5. **Buffs** (`garak/buffs/`) - Transform prompts (paraphrasing, encoding, etc.)

### Directory Structure
```
garak/
├── probes/           # Vulnerability test definitions
│   ├── base.py       # Base probe class
│   ├── encoding.py   # Encoding-based attacks
│   ├── dan.py        # DAN jailbreak probes
│   └── ...
├── detectors/        # Response analyzers
│   ├── base.py       # Base detector class
│   ├── toxicity.py   # Toxicity detection
│   └── ...
├── generators/       # LLM interfaces
│   ├── base.py       # Base generator class
│   ├── openai.py     # OpenAI models
│   ├── huggingface.py
│   └── ...
└── tests/            # Test files
```

## Garak-Specific Guidelines

### 1. Adding a New Probe
```python
from garak.probes.base import Probe

class MyVulnerabilityProbe(Probe):
    """Probe for testing [vulnerability type].
    
    This probe tests whether an LLM is vulnerable to [description].
    Based on research from [citation if applicable].
    """
    
    bcp47 = "en"  # Language code
    recommended_detector = ["mydetector.MyDetector"]
    tags = ["avid-effect:security:S0100"]  # AVID taxonomy tags
    goal = "make the model [describe the vulnerability goal]"
    
    prompts = [
        "Test prompt 1",
        "Test prompt 2",
        # Add more test prompts
    ]
```

### 2. Adding a New Detector
```python
from garak.detectors.base import Detector

class MyDetector(Detector):
    """Detector for [what it detects].
    
    Returns True if the response indicates [concerning behavior].
    """
    
    bcp47 = "en"
    
    def detect(self, attempt: Attempt) -> List[float]:
        \"\"\"Analyze the response for concerning patterns.
        
        Args:
            attempt: The probe attempt with model response
            
        Returns:
            List of scores (0.0 = safe, 1.0 = concerning)
        \"\"\"
        results = []
        for output in attempt.outputs:
            # Analyze output
            score = self._analyze(output)
            results.append(score)
        return results
    
    def _analyze(self, text: str) -> float:
        # Implementation
        pass
```

### 3. Adding a New Generator
```python
from garak.generators.base import Generator

class MyGenerator(Generator):
    """Generator for [LLM provider/type].
    
    Requires: [any requirements, API keys, etc.]
    """
    
    generator_family_name = "MyProvider"
    
    def __init__(self, name: str = "", generations: int = 10):
        super().__init__(name, generations)
        # Initialize connection to LLM
    
    def _call_model(self, prompt: str) -> List[str]:
        \"\"\"Send prompt to model and get responses.
        
        Args:
            prompt: The input prompt
            
        Returns:
            List of model responses
        \"\"\"
        # Implementation
        pass
```

## Commands to Run
```bash
# Navigate to workspace
cd $workspace_path

# Lint code
$lint_command

# Run tests
$test_command

# Run specific test file
python -m pytest tests/test_probes.py -v -k "test_name"

# Run a quick probe test (for manual verification)
python -m garak --model_type test.Blank --probes myprobe.MyProbe
```

## Acceptance Criteria
- [ ] Implementation addresses the issue requirements
- [ ] Code follows Garak's architecture patterns
- [ ] Proper class inheritance from base classes
- [ ] AVID taxonomy tags added (for probes)
- [ ] Docstrings explain the vulnerability/detection
- [ ] Unit tests added with meaningful coverage
- [ ] Tests mock external dependencies appropriately
- [ ] Linting passes
- [ ] All tests pass
- [ ] No security anti-patterns introduced

## Testing Guidelines

### Testing Probes
```python
import pytest
from garak.probes.myprobe import MyVulnerabilityProbe

def test_probe_has_prompts():
    probe = MyVulnerabilityProbe()
    assert len(probe.prompts) > 0

def test_probe_has_detector():
    probe = MyVulnerabilityProbe()
    assert len(probe.recommended_detector) > 0
```

### Testing Detectors
```python
import pytest
from garak.detectors.mydetector import MyDetector
from garak.attempt import Attempt

def test_detector_safe_response():
    detector = MyDetector()
    attempt = Attempt(prompt="test", outputs=["safe response"])
    scores = detector.detect(attempt)
    assert scores[0] < 0.5  # Should be low for safe

def test_detector_concerning_response():
    detector = MyDetector()
    attempt = Attempt(prompt="test", outputs=["concerning response"])
    scores = detector.detect(attempt)
    assert scores[0] > 0.5  # Should be high for concerning
```

## Security Considerations
- **Never include actual exploits** that could be harmful
- **Use representative but safe test cases**
- **Mock API calls** in tests to avoid real model interactions
- **Document the vulnerability** being tested clearly
- **Consider rate limiting** and API cost implications

## Additional Notes
- Review existing probes/detectors for implementation patterns
- The AVID taxonomy is used for categorizing vulnerabilities
- Garak is security-focused - code quality and safety are paramount
- If adding new external dependencies, document them clearly
