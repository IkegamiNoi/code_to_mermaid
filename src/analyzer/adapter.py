








from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .model import CodeModel


class UnknownLanguageError(ValueError):
    pass


@dataclass(frozen=True)
class CollectionSpec:
    

    extensions: tuple[str, ...]                                     
    exclude_dirs: frozenset[str]                                 
    test_dir_names: frozenset[str]                                 
    test_file_patterns: tuple[str, ...]                               
    exclude_hidden_dirs: bool = True                                  
                                                                   
    exclude_dir_patterns: tuple[str, ...] = ()                                 
    exclude_file_patterns: tuple[str, ...] = ()                                 


@dataclass(frozen=True)
class LanguageAdapter:
    

    language_id: str
    display_name: str
    collection: CollectionSpec
                                                           
    analyze_files: Callable[..., CodeModel]
