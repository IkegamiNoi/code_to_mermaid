










from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from ...model import (
    BaseRef,
    CallEdge,
    CallResolution,
    ClassInfo,
    CodeModel,
    CompositionEdge,
    FunctionInfo,
    ImportEdge,
    Module,
)
from .collector import CPP_EXTENSIONS
from .lexer import (
    Token,
    extract_includes,
    strip_comments_and_literals,
    strip_preprocessor_lines,
    tokenize,
)
from .parser import CppCall, CppClass, CppFuncDef, parse_module_tokens
from .qt import QtConnect, QtEndpoint, resolve_qt_edges


@dataclass
class _ModuleParse:
    

    name: str
    path: str
    dir: str                                                                   
    classes: list[CppClass] = field(default_factory=list)
    functions: list[CppFuncDef] = field(default_factory=list)
    includes: list[str] = field(default_factory=list)                        


def _combine(*parts: str | None) -> str:
    return ".".join(p for p in parts if p)


def _full_id(module: str, qualname: str) -> str:
    return f"{module}.{qualname}"


def derive_module_name(rel_posix: str) -> str:
    
    parts = list(PurePosixPath(rel_posix).parts)
    stem = parts[-1]
    for ext in CPP_EXTENSIONS:
        if stem.endswith(ext):
            stem = stem[: -len(ext)]
            break
    parts[-1] = stem
    return ".".join(parts)


def _normalize_posix(base_dir: str, target: str) -> str:
    
    combined = target if not base_dir else f"{base_dir}/{target}"
    segs: list[str] = []
    for seg in combined.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if segs:
                segs.pop()
            continue
        segs.append(seg)
    return "/".join(segs)


def analyze_files(
    root: Path,
    files: Sequence[Path],
    *,
    encoding: str = "utf-8",
    strip_prefix: bool = False,
    qt_profile: bool = False,
) -> CodeModel:
    




    root = Path(root)
                                        
    groups: dict[str, list[Path]] = {}
    rel_to_module: dict[str, str] = {}
    for path in files:
        rel = path.relative_to(root).as_posix()
        mod = derive_module_name(rel)
        rel_to_module[rel] = mod
        groups.setdefault(mod, []).append(path)

    parsed: list[_ModuleParse] = []
    skipped: list[str] = []
    for mod, paths in groups.items():
        mp = _parse_module(
            root, mod, paths, encoding=encoding, skipped=skipped, qt_profile=qt_profile
        )
        if mp is not None:
            parsed.append(mp)

    if strip_prefix:
        _apply_strip_prefix(parsed, rel_to_module)

    model = _Resolver(parsed, rel_to_module, qt_profile=qt_profile).build()
    model.skipped_files = sorted(skipped)
    return model


def _parse_module(
    root: Path,
    mod: str,
    paths: list[Path],
    *,
    encoding: str,
    skipped: list[str],
    qt_profile: bool = False,
) -> _ModuleParse | None:
    
    merged: list[Token] = []
    includes: list[str] = []
    line_offset = 0
    representative: str | None = None
    read_any = False
                                       
    ordered = sorted(paths, key=lambda p: (0 if _is_header(p.name) else 1, p.as_posix()))
    for path in ordered:
        rel = path.relative_to(root).as_posix()
        try:
            source = path.read_text(encoding=encoding)
        except (OSError, UnicodeDecodeError):
            skipped.append(rel)
            continue
        read_any = True
                                           
        if representative is None or (
            _is_header(rel) and not _is_header(representative)
        ):
            representative = rel
        for inc in extract_includes(source):
            if inc.quoted:
                includes.append(inc.target)
        cleaned = strip_comments_and_literals(source)
        body = strip_preprocessor_lines(cleaned)
        toks = tokenize(body)
        merged.extend(Token(text=t.text, line=t.line + line_offset) for t in toks)
        line_offset += body.count("\n") + 1
    if not read_any or representative is None:
        return None
    classes, functions = parse_module_tokens(merged, qt_profile=qt_profile)
    module_dir = PurePosixPath(representative).parent.as_posix()
    if module_dir == ".":
        module_dir = ""
    return _ModuleParse(
        name=mod,
        path=representative,
        dir=module_dir,
        classes=classes,
        functions=functions,
        includes=includes,
    )


def _is_header(rel: str) -> bool:
    return rel.endswith((".h", ".hpp", ".hh", ".hxx"))


                                                                             
                                        
                                                                             
def common_strip_segments(names: Sequence[str]) -> list[str]:
    
    split = [n.split(".") for n in names if n]
    if not split:
        return []
    strip: list[str] = []
    i = 0
    while True:
        head = split[0]
        if i >= len(head):
            break
        seg = head[i]
        if all(len(s) > i + 1 and s[i] == seg for s in split):
            strip.append(seg)
            i += 1
        else:
            break
    return strip


def _strip_module(name: str, strip: list[str]) -> str:
    if not strip or not name:
        return name
    segs = name.split(".")
    if segs[: len(strip)] == strip and len(segs) > len(strip):
        return ".".join(segs[len(strip):])
    return name


def _apply_strip_prefix(
    parsed: list[_ModuleParse], rel_to_module: dict[str, str]
) -> None:
    
    strip = common_strip_segments([mp.name for mp in parsed])
    if not strip:
        return
    for mp in parsed:
        mp.name = _strip_module(mp.name, strip)
    for rel in list(rel_to_module):
        rel_to_module[rel] = _strip_module(rel_to_module[rel], strip)


                                                                             
                   
                                                                             
@dataclass
class _Folded:
    

    qualname: str
    class_name: str | None
    lineno: int
    has_body: bool
    calls: list[CppCall] = field(default_factory=list)
    ctor_types: list[str] = field(default_factory=list)
    qt_connects: list[QtConnect] = field(default_factory=list)
    qt_emits: list[QtEndpoint] = field(default_factory=list)


class _Resolver:
    

    def __init__(
        self,
        parsed: Sequence[_ModuleParse],
        rel_to_module: dict[str, str],
        *,
        qt_profile: bool = False,
    ) -> None:
        self._parsed = list(parsed)
        self._rel_to_module = rel_to_module
        self._qt_profile = qt_profile
        self._module_names = {mp.name for mp in self._parsed}

                               
        self._folded: dict[str, list[_Folded]] = {}
        self._topfuncs: dict[str, dict[str, str]] = {}
        self._methods: dict[tuple[str, str], dict[str, str]] = {}

                
        self._class_info: dict[tuple[str, str], ClassInfo] = {}
        self._class_members: dict[tuple[str, str], dict[str, str]] = {}
        self._inheritance: dict[tuple[str, str], list[tuple[str, str]]] = {}

                                         
        self._node_order: dict[str, tuple[str, int]] = {}

        self._unresolved = 0

                                                                        
    def _index_functions(self) -> list[FunctionInfo]:
        functions: list[FunctionInfo] = []
        for mp in self._parsed:
            fold: dict[str, _Folded] = {}
            for rec in mp.functions:
                qualname, class_name = self._qualify_func(rec)
                entry = fold.get(qualname)
                if entry is None:
                    entry = _Folded(
                        qualname=qualname,
                        class_name=class_name,
                        lineno=rec.lineno,
                        has_body=rec.has_body,
                    )
                    fold[qualname] = entry
                elif rec.has_body and not entry.has_body:
                    entry.lineno = rec.lineno
                    entry.has_body = True
                entry.calls.extend(rec.calls)
                entry.ctor_types.extend(rec.ctor_types)
                entry.qt_connects.extend(rec.qt_connects)
                entry.qt_emits.extend(rec.qt_emits)
            self._folded[mp.name] = list(fold.values())
            for entry in fold.values():
                fid = _full_id(mp.name, entry.qualname)
                self._node_order[fid] = (mp.name, entry.lineno)
                simple = entry.qualname.rsplit(".", 1)[-1]
                if entry.class_name is None:
                    self._topfuncs.setdefault(mp.name, {}).setdefault(simple, fid)
                else:
                    self._methods.setdefault(
                        (mp.name, entry.class_name), {}
                    ).setdefault(simple, fid)
                functions.append(
                    FunctionInfo(
                        qualname=entry.qualname,
                        module=mp.name,
                        class_name=entry.class_name,
                        lineno=entry.lineno,
                    )
                )
        return functions

    def _qualify_func(self, rec: CppFuncDef) -> tuple[str, str | None]:
        if rec.class_qual is not None:
            return (f"{rec.class_qual}.{rec.name}", rec.class_qual)
        return (_combine(rec.ns_prefix, rec.name), None)

    def _index_classes(self) -> None:
        for mp in self._parsed:
            for cls in mp.classes:
                key = (mp.name, cls.qualname)
                if key in self._class_info:
                    continue                                    
                self._class_info[key] = ClassInfo(
                    name=cls.qualname, module=mp.name, bases=(), lineno=cls.lineno
                )
                self._class_members[key] = dict(cls.members)
                self._node_order[_full_id(mp.name, cls.qualname)] = (
                    mp.name,
                    cls.lineno,
                )

                                                                       
    def _resolve_class(self, name: str | None, from_module: str) -> tuple[str, str] | None:
        if not name:
            return None
        keys = list(self._class_info)
        if (from_module, name) in self._class_info:
            return (from_module, name)
        exact = sorted(k for k in keys if k[1] == name)
        if exact:
            return exact[0]
        simple = name.rsplit(".", 1)[-1]
        cand = sorted(k for k in keys if k[1].rsplit(".", 1)[-1] == simple)
        same = [k for k in cand if k[0] == from_module]
        if same:
            return same[0]
        if cand:
            return cand[0]
        return None

    def _lookup_method(
        self, cls: tuple[str, str], method: str, visited: set[tuple[str, str]]
    ) -> str | None:
        if cls in visited:
            return None
        visited.add(cls)
        direct = self._methods.get(cls, {}).get(method)
        if direct:
            return direct
        for base in self._inheritance.get(cls, []):
            found = self._lookup_method(base, method, visited)
            if found:
                return found
        return None

    def _instantiation_target(self, cls: tuple[str, str]) -> str:
        simple = cls[1].rsplit(".", 1)[-1]
        ctor = self._methods.get(cls, {}).get(simple)
        if ctor:
            return ctor
        return _full_id(cls[0], cls[1])

                                                                          
    def _resolve_bases(self) -> None:
        for mp in self._parsed:
            for cls in mp.classes:
                key = (mp.name, cls.qualname)
                if self._class_info[key].bases:
                    continue                       
                refs: list[BaseRef] = []
                resolved: list[tuple[str, str]] = []
                for base in cls.bases:
                    target = self._resolve_class(base, mp.name)
                    if target is not None:
                        refs.append(
                            BaseRef(name=target[1], resolved=True, base_module=target[0])
                        )
                        resolved.append(target)
                    else:
                        refs.append(BaseRef(name=base, resolved=False))
                ci = self._class_info[key]
                self._class_info[key] = ClassInfo(
                    name=ci.name, module=ci.module, bases=tuple(refs), lineno=ci.lineno
                )
                self._inheritance[key] = resolved

                                                                          
    def _resolve_compositions(self) -> list[CompositionEdge]:
        seen: set[tuple[str, str]] = set()
        keyed: list[tuple[tuple[tuple[str, int], tuple[str, int]], CompositionEdge]] = []
        for mp in self._parsed:
            for cls in mp.classes:
                key = (mp.name, cls.qualname)
                members = self._class_members.get(key, {})
                for _, mtype in members.items():
                    target = self._resolve_class(mtype, mp.name)
                    if target is None:
                        continue
                    pair = (cls.qualname, target[1])
                    if pair in seen:
                        continue
                    seen.add(pair)
                    holder_key = (mp.name, cls.lineno)
                    held_key = self._node_order.get(
                        _full_id(target[0], target[1]), (target[1], 1 << 30)
                    )
                    keyed.append(
                        (
                            (holder_key, held_key),
                            CompositionEdge(
                                holder=cls.qualname,
                                held=target[1],
                                holder_module=mp.name,
                                held_module=target[0],
                            ),
                        )
                    )
        keyed.sort(key=lambda ke: ke[0])
        return [edge for _, edge in keyed]

                                                                         
    def _resolve_imports(self) -> list[ImportEdge]:
        seen: set[tuple[str, str]] = set()
        edges: list[ImportEdge] = []
        for mp in self._parsed:
            for target in mp.includes:
                to_mod = self._resolve_include(mp.dir, target)
                if to_mod is None or to_mod == mp.name:
                    continue
                pair = (mp.name, to_mod)
                if pair in seen:
                    continue
                seen.add(pair)
                edges.append(ImportEdge(from_module=mp.name, to_module=to_mod))
        edges.sort(key=lambda e: (e.from_module, e.to_module))
        return edges

    def _resolve_include(self, module_dir: str, target: str) -> str | None:
                                                     
        for cand in (_normalize_posix(module_dir, target), _normalize_posix("", target)):
            mod = self._rel_to_module.get(cand)
            if mod is not None and mod in self._module_names:
                return mod
        return None

                                                                        
    def _resolve_call(
        self, call: CppCall, module: str, caller_class: str | None
    ) -> tuple[str, CallResolution] | None:
        name = call.name
        if call.receiver is None and call.qualifier is None:
            fid = self._topfuncs.get(module, {}).get(name)        
            if fid:
                return (fid, CallResolution.SAME_MODULE)
            if caller_class is not None:                     
                mid = self._lookup_method((module, caller_class), name, set())
                if mid:
                    return (mid, CallResolution.THIS_MEMBER)
            return None
        if call.receiver == "this":                
            if caller_class is not None:
                mid = self._lookup_method((module, caller_class), name, set())
                if mid:
                    return (mid, CallResolution.THIS_MEMBER)
            return None
        if call.qualifier is not None:                     
            cls = self._resolve_class(call.qualifier, module)
            if cls is not None:
                mid = self._lookup_method(cls, name, set())
                if mid:
                    return (mid, CallResolution.QUALIFIED)
            return None
        if call.receiver is not None and caller_class is not None:        
            mtype = self._class_members.get((module, caller_class), {}).get(call.receiver)
            cls = self._resolve_class(mtype, module) if mtype else None
            if cls is not None:
                mid = self._lookup_method(cls, name, set())
                if mid:
                    return (mid, CallResolution.MEMBER_TYPE)
        return None

    def _resolve_calls(self) -> tuple[list[CallEdge], int]:
        seen: set[tuple[str, str, CallResolution]] = set()
        edges: list[CallEdge] = []
        for mp in self._parsed:
            for entry in self._folded.get(mp.name, []):
                caller = _full_id(mp.name, entry.qualname)
                for call in entry.calls:
                    resolved = self._resolve_call(call, mp.name, entry.class_name)
                    if resolved is None:
                        self._unresolved += 1
                        continue
                    self._add_edge(edges, seen, caller, *resolved)
                for ctype in entry.ctor_types:                     
                    cls = self._resolve_class(ctype, mp.name)
                    if cls is None:
                        self._unresolved += 1
                        continue
                    target = self._instantiation_target(cls)
                    self._add_edge(
                        edges, seen, caller, target, CallResolution.INSTANTIATION
                    )
                if self._qt_profile:                                     
                    qt_edges, qt_unres = resolve_qt_edges(
                        entry.qt_connects,
                        entry.qt_emits,
                        mp.name,
                        entry.class_name,
                        caller,
                        self,
                    )
                    for c, callee, res in qt_edges:
                        self._add_edge(edges, seen, c, callee, res)
                    self._unresolved += qt_unres
        edges.sort(
            key=lambda e: (
                self._node_order.get(e.caller, (e.caller, 1 << 30)),
                self._node_order.get(e.callee, (e.callee, 1 << 30)),
                e.resolution.value,
            )
        )
        self_recursive = sum(1 for e in edges if e.caller == e.callee)
        return edges, self_recursive

    def _add_edge(
        self,
        edges: list[CallEdge],
        seen: set[tuple[str, str, CallResolution]],
        caller: str,
        callee: str,
        resolution: CallResolution,
    ) -> None:
        key = (caller, callee, resolution)
        if key in seen:
            return
        seen.add(key)
        edges.append(CallEdge(caller=caller, callee=callee, resolution=resolution))

                                                                        
    def build(self) -> CodeModel:
        modules = [Module(name=mp.name, path=mp.path) for mp in self._parsed]
        functions = self._index_functions()
        self._index_classes()
        self._resolve_bases()

        calls, self_recursive = self._resolve_calls()
        compositions = self._resolve_compositions()
        imports = self._resolve_imports()

        classes = [
            self._class_info[(mp.name, cls.qualname)]
            for mp in self._parsed
            for cls in mp.classes
            if (mp.name, cls.qualname) in self._class_info
        ]
                                            
        seen_cls: set[tuple[str, str]] = set()
        unique_classes: list[ClassInfo] = []
        for ci in classes:
            k = (ci.module, ci.name)
            if k in seen_cls:
                continue
            seen_cls.add(k)
            unique_classes.append(ci)

        modules.sort(key=lambda m: m.name)
        unique_classes.sort(key=lambda c: (c.module, c.lineno, c.name))
        functions.sort(key=lambda f: (f.module, f.lineno, f.qualname))

        return CodeModel(
            modules=modules,
            classes=unique_classes,
            functions=functions,
            calls=calls,
            imports=imports,
            compositions=compositions,
            skipped_files=[],
            unresolved_call_count=self._unresolved,
            self_recursive_call_count=self_recursive,
        )
