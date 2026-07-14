








from __future__ import annotations

import functools

from ...adapter import CollectionSpec, LanguageAdapter
from .collector import (
    CPP_EXTENSIONS,
    DEFAULT_EXCLUDE_DIRS,
    EXCLUDE_DIR_PATTERNS,
    EXCLUDE_FILE_PATTERNS,
    TEST_DIR_NAMES,
    TEST_FILE_PATTERNS,
)
from .resolver import analyze_files

                                     
_CPP_COLLECTION = CollectionSpec(
    extensions=CPP_EXTENSIONS,
    exclude_dirs=DEFAULT_EXCLUDE_DIRS,
    test_dir_names=TEST_DIR_NAMES,
    test_file_patterns=TEST_FILE_PATTERNS,
    exclude_hidden_dirs=True,
    exclude_dir_patterns=EXCLUDE_DIR_PATTERNS,
    exclude_file_patterns=EXCLUDE_FILE_PATTERNS,
)

                                                     
analyze_files_qt = functools.partial(analyze_files, qt_profile=True)

CPP_ADAPTER = LanguageAdapter(
    language_id="cpp",
    display_name="C++",
    collection=_CPP_COLLECTION,
    analyze_files=analyze_files,
)

CPP_QT_ADAPTER = LanguageAdapter(
    language_id="cpp_qt",
    display_name="C++ & Qt",
    collection=_CPP_COLLECTION,
    analyze_files=analyze_files_qt,
)
