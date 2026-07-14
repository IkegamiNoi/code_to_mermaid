







from __future__ import annotations

                  
CPP_EXTENSIONS: tuple[str, ...] = (
    ".h",
    ".hpp",
    ".hh",
    ".hxx",
    ".cpp",
    ".cc",
    ".cxx",
)

                                                 
DEFAULT_EXCLUDE_DIRS: frozenset[str] = frozenset({".git", "third_party", "external"})

                                 
EXCLUDE_DIR_PATTERNS: tuple[str, ...] = ("build*", "cmake-build-*")

                                      
EXCLUDE_FILE_PATTERNS: tuple[str, ...] = ("moc_*.cpp", "ui_*.h", "qrc_*.cpp")

                                       
TEST_DIR_NAMES: frozenset[str] = frozenset({"tests", "test"})

                       
TEST_FILE_PATTERNS: tuple[str, ...] = ("test_*.*", "*_test.*")
