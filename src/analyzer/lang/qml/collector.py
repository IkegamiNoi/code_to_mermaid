











from __future__ import annotations

                                      
QML_EXTENSIONS: tuple[str, ...] = (".qml",)

                                 
DEFAULT_EXCLUDE_DIRS: frozenset[str] = frozenset({".git", "third_party", "external"})

                                    
TEST_DIR_NAMES: frozenset[str] = frozenset({"tests", "test"})

                                
TEST_FILE_PATTERNS: tuple[str, ...] = ("test_*.*", "*_test.*")
