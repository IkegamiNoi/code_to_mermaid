








from __future__ import annotations

                                                 
DEFAULT_EXCLUDE_DIRS: frozenset[str] = frozenset(
    {"__pycache__", ".git", ".venv", "venv", "env", "node_modules", ".claude"}
)

                           
TEST_DIR_NAMES: frozenset[str] = frozenset({"tests", "test"})

                       
TEST_FILE_PATTERNS: tuple[str, ...] = ("test_*.py", "*_test.py")
