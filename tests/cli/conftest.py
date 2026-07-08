"""CLI tests conftest - handles weasyprint import issues for testing."""

import sys
from unittest.mock import MagicMock

# Mock weasyprint to avoid system dependency issues during testing
sys.modules["weasyprint"] = MagicMock()
