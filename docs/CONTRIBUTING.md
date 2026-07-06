# Contributing to Agentic QA Platform

## How to Contribute

1. **Fork** the repository
2. **Create** a feature branch (`git checkout -b feature/new-adapter`)
3. **Make** your changes
4. **Test** locally
5. **Submit** a pull request

## Adding a New Adapter

The easiest way to contribute is adding support for a new tool:

### Test Management Adapter
1. Create `adapters/your_tool.py`
2. Implement `TestManagementAdapter` interface from `adapters/base.py`
3. Add an example config to `examples/`

### Bug Tracker Adapter
1. Create `adapters/your_tracker.py`
2. Implement `BugTrackerAdapter` interface from `adapters/base.py`

### Notification Adapter
1. Create `adapters/your_platform.py`
2. Implement `NotificationAdapter` interface from `adapters/base.py`

## Code Style

- Python 3.12+
- Type hints on all public methods
- Docstrings on classes and public methods
- No external dependencies beyond `boto3` (keep it lightweight for Lambda)

## Testing

```bash
python -m pytest tests/
```

## Reporting Issues

Open a GitHub issue with:
- What you expected
- What happened
- Steps to reproduce
- Your configuration (redact secrets)
