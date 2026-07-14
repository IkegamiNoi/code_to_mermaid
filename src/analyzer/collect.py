










from __future__ import annotations

import fnmatch
import os
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from .adapter import CollectionSpec


def _matches_any_glob(name: str, patterns: Sequence[str]) -> bool:
    
    return any(fnmatch.fnmatch(name, pat) for pat in patterns)


def _is_excluded_dir(name: str, spec: CollectionSpec) -> bool:
    
    if name in spec.exclude_dirs:
        return True
    if _matches_any_glob(name, spec.exclude_dir_patterns):
        return True
    return spec.exclude_hidden_dirs and name.startswith(".")


def _has_target_ext(name: str, extensions: Sequence[str]) -> bool:
    return any(name.endswith(ext) for ext in extensions)


def _is_test_file(name: str, patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatch(name, pat) for pat in patterns)


def _matches_extra(rel_posix: str, name: str, patterns: Sequence[str]) -> bool:
    
    for pat in patterns:
        if fnmatch.fnmatch(rel_posix, pat) or fnmatch.fnmatch(name, pat):
            return True
    return False


def collect_files(
    root: Path,
    spec: CollectionSpec,
    *,
    exclude_tests: bool = True,
    extra_excludes: Sequence[str] = (),
) -> list[Path]:
    










    root = Path(root)
    collected: list[tuple[str, Path]] = []

    for dirpath, dirnames, filenames in os.walk(root):
                                    
        pruned: list[str] = []
        for d in dirnames:
            if _is_excluded_dir(d, spec):
                continue
            if exclude_tests and d in spec.test_dir_names:
                continue
            pruned.append(d)
        dirnames[:] = sorted(pruned)

        for fname in filenames:
            if not _has_target_ext(fname, spec.extensions):
                continue
            if _matches_any_glob(fname, spec.exclude_file_patterns):
                continue                            
            if exclude_tests and _is_test_file(fname, spec.test_file_patterns):
                continue
            abs_path = Path(dirpath) / fname
            rel_posix = PurePosixPath(abs_path.relative_to(root).as_posix())
            rel_str = str(rel_posix)
            if extra_excludes and _matches_extra(rel_str, fname, extra_excludes):
                continue
            collected.append((rel_str, abs_path))

    collected.sort(key=lambda item: item[0])
    return [path for _, path in collected]
