








from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from .adapter import LanguageAdapter, UnknownLanguageError
from .collect import collect_files
from .model import CodeModel

                              
_ADAPTERS: dict[str, LanguageAdapter] = {}


def register_adapter(adapter: LanguageAdapter) -> None:
    
    _ADAPTERS[adapter.language_id] = adapter


def available_languages() -> list[str]:
    
    return sorted(_ADAPTERS)


def get_adapter(language: str) -> LanguageAdapter:
    
    adapter = _ADAPTERS.get(language)
    if adapter is None:
        available = ", ".join(available_languages()) or "(なし)"
        raise UnknownLanguageError(
            f"未知の言語 ID: {language!r}。利用可能な言語: {available}"
        )
    return adapter


def analyze(
    root: Path,
    *,
    language: str = "python",
    encoding: str = "utf-8",
    exclude_tests: bool = True,
    extra_excludes: Sequence[str] = (),
    strip_prefix: bool = False,
) -> CodeModel:
    




    root = Path(root)
    adapter = get_adapter(language)
    files = collect_files(
        root,
        adapter.collection,
        exclude_tests=exclude_tests,
        extra_excludes=extra_excludes,
    )
    return adapter.analyze_files(
        root, files, encoding=encoding, strip_prefix=strip_prefix
    )
