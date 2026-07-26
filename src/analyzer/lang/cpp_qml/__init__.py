









from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from ...adapter import CollectionSpec, LanguageAdapter
from ...model import BaseRef, CodeModel
from ..cpp import resolver as cpp_resolver
from ..cpp.collector import (
    CPP_EXTENSIONS,
    DEFAULT_EXCLUDE_DIRS,
    EXCLUDE_DIR_PATTERNS,
    EXCLUDE_FILE_PATTERNS,
    TEST_DIR_NAMES,
    TEST_FILE_PATTERNS,
)
from ..qml import resolver as qml_resolver
from ..qml.collector import QML_EXTENSIONS
from . import registration

                                                
                                                            
                                                      
_QML_MODULE_SUFFIX = "__qml"

                                                                
_CPP_QML_COLLECTION = CollectionSpec(
    extensions=CPP_EXTENSIONS + QML_EXTENSIONS,
    exclude_dirs=DEFAULT_EXCLUDE_DIRS,
    test_dir_names=TEST_DIR_NAMES,
    test_file_patterns=TEST_FILE_PATTERNS,
    exclude_hidden_dirs=True,
    exclude_dir_patterns=EXCLUDE_DIR_PATTERNS,
    exclude_file_patterns=EXCLUDE_FILE_PATTERNS,
)


def _is_qml(path: Path) -> bool:
    return path.name.endswith(QML_EXTENSIONS)


def _registered_module_map(
    cpp_model: CodeModel, registrations: dict[str, str]
) -> dict[str, tuple[str, str]]:
    





    qualname_to_module: dict[str, str] = {}
    for ci in sorted(cpp_model.classes, key=lambda c: c.module):
        qualname_to_module.setdefault(ci.name, ci.module)
    external: dict[str, tuple[str, str]] = {}
    for qml_name, qualname in registrations.items():
        module = qualname_to_module.get(qualname)
        if module is not None:
            external[qml_name] = (module, qualname)
    return external


def _resolve_collision_map(cpp_model: CodeModel, qml_model: CodeModel) -> dict[str, str]:
    
    cpp_names = {m.name for m in cpp_model.modules}
    rename: dict[str, str] = {}
    for m in qml_model.modules:
        if m.name in cpp_names:
            rename[m.name] = m.name + _QML_MODULE_SUFFIX
    return rename


def _apply_rename(qml_model: CodeModel, rename: dict[str, str]) -> CodeModel:
    
    if not rename:
        return qml_model

    def r(name: str) -> str:
        return rename.get(name, name)

    def rmod(name: str | None) -> str | None:
        return name if name is None else rename.get(name, name)

                                                       
    ordered_olds = sorted(rename, key=len, reverse=True)

    def rid(fid: str) -> str:
        
        for old in ordered_olds:
            if fid == old or fid.startswith(old + "."):
                return rename[old] + fid[len(old):]
        return fid

    def rbases(bases: tuple[BaseRef, ...]) -> tuple[BaseRef, ...]:
        return tuple(replace(b, base_module=rmod(b.base_module)) for b in bases)

    qml_model.modules = [replace(m, name=r(m.name)) for m in qml_model.modules]
    qml_model.classes = [
        replace(c, module=r(c.module), bases=rbases(c.bases))
        for c in qml_model.classes
    ]
    qml_model.functions = [replace(f, module=r(f.module)) for f in qml_model.functions]
    qml_model.calls = [
        replace(e, caller=rid(e.caller), callee=rid(e.callee))
        for e in qml_model.calls
    ]
    qml_model.imports = [
        replace(e, from_module=r(e.from_module), to_module=r(e.to_module))
        for e in qml_model.imports
    ]
    qml_model.compositions = [
        replace(e, holder_module=rmod(e.holder_module), held_module=rmod(e.held_module))
        for e in qml_model.compositions
    ]
    return qml_model


def _merge(cpp_model: CodeModel, qml_model: CodeModel) -> CodeModel:
    
    return CodeModel(
        modules=cpp_model.modules + qml_model.modules,
        classes=cpp_model.classes + qml_model.classes,
        functions=cpp_model.functions + qml_model.functions,
        calls=cpp_model.calls + qml_model.calls,
        imports=cpp_model.imports + qml_model.imports,
        compositions=cpp_model.compositions + qml_model.compositions,
        skipped_files=sorted(cpp_model.skipped_files + qml_model.skipped_files),
        unresolved_call_count=cpp_model.unresolved_call_count
        + qml_model.unresolved_call_count,
        self_recursive_call_count=cpp_model.self_recursive_call_count
        + qml_model.self_recursive_call_count,
    )


def analyze_files(
    root: Path,
    files: Sequence[Path],
    *,
    encoding: str = "utf-8",
    strip_prefix: bool = False,
) -> CodeModel:
    
    root = Path(root)
    cpp_files = [p for p in files if not _is_qml(p)]
    qml_files = [p for p in files if _is_qml(p)]

    cpp_model = cpp_resolver.analyze_files(
        root, cpp_files, encoding=encoding, strip_prefix=strip_prefix, qt_profile=True
    )
                                                                       
                                                                    
                                                             
    registrations = registration.extract_registrations(root, cpp_files, encoding=encoding)
    external_types = _registered_module_map(cpp_model, registrations)
    qml_model = qml_resolver.analyze_files(
        root,
        qml_files,
        encoding=encoding,
        strip_prefix=strip_prefix,
        external_types=external_types,
    )

    rename = _resolve_collision_map(cpp_model, qml_model)
    qml_model = _apply_rename(qml_model, rename)
    return _merge(cpp_model, qml_model)


CPP_QML_ADAPTER = LanguageAdapter(
    language_id="cpp_qml",
    display_name="C++ & QML",
    collection=_CPP_QML_COLLECTION,
    analyze_files=analyze_files,
)

__all__ = ["CPP_QML_ADAPTER", "analyze_files"]
