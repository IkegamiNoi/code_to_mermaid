




from __future__ import annotations

from ...adapter import CollectionSpec, LanguageAdapter
from .collector import DEFAULT_EXCLUDE_DIRS, TEST_DIR_NAMES, TEST_FILE_PATTERNS
from .resolver import analyze_files

PYTHON_ADAPTER = LanguageAdapter(
    language_id="python",
    display_name="Python",
    collection=CollectionSpec(
        extensions=(".py",),
        exclude_dirs=DEFAULT_EXCLUDE_DIRS,
        test_dir_names=TEST_DIR_NAMES,
        test_file_patterns=TEST_FILE_PATTERNS,
        exclude_hidden_dirs=True,
    ),
    analyze_files=analyze_files,
)
