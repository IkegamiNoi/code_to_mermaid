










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
from .collector import QML_EXTENSIONS
from .lexer import extract_imports, strip_comments_and_literals, tokenize
from .parser import QmlComponent, QmlFunction, parse_component


@dataclass
class _QmlFile:
    

    name: str                                              
    path: str                                           
    dir: str                                                            
    class_name: str                                           
    comp: QmlComponent
    file_imports: list[str] = field(default_factory=list)                            


def derive_module_name(rel_posix: str) -> str:
    




    parts = list(PurePosixPath(rel_posix).parts)
    stem = _class_name(rel_posix)
    parts[-1] = stem
    return ".".join(parts)


def _class_name(rel_posix: str) -> str:
    
    name = PurePosixPath(rel_posix).name
    for ext in QML_EXTENSIONS:
        if name.endswith(ext):
            return name[: -len(ext)]
    return name


def _handler_to_signal(handler_name: str) -> str | None:
    



    if len(handler_name) <= 2 or not handler_name.startswith("on"):
        return None
    rest = handler_name[2:]
    return rest[0].lower() + rest[1:]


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
    external_types: dict[str, tuple[str, str]] | None = None,
) -> CodeModel:
    





    root = Path(root)
    records: list[_QmlFile] = []
    rel_to_module: dict[str, str] = {}
    skipped: list[str] = []

    for path in files:
        rel = path.relative_to(root).as_posix()
        mod = derive_module_name(rel)
        rel_to_module[rel] = mod
        try:
            source = path.read_text(encoding=encoding)
        except (OSError, UnicodeDecodeError):
            skipped.append(rel)
            continue
        try:
            imports = extract_imports(source)
            cleaned = strip_comments_and_literals(source)
            comp = parse_component(tokenize(cleaned))
        except Exception:
                                                        
            skipped.append(rel)
            continue
        module_dir = PurePosixPath(rel).parent.as_posix()
        if module_dir == ".":
            module_dir = ""
        records.append(
            _QmlFile(
                name=mod,
                path=rel,
                dir=module_dir,
                class_name=_class_name(rel),
                comp=comp,
                file_imports=[imp.target for imp in imports if imp.kind == "file"],
            )
        )

    if strip_prefix:
        _apply_strip_prefix(records, rel_to_module)

    model = _Resolver(records, rel_to_module, external_types).build()
    model.skipped_files = sorted(skipped)
    return model


                                                                             
                                              
                                                                             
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


def _apply_strip_prefix(records: list[_QmlFile], rel_to_module: dict[str, str]) -> None:
    strip = common_strip_segments([r.name for r in records])
    if not strip:
        return
    for r in records:
        r.name = _strip_module(r.name, strip)
    for rel in list(rel_to_module):
        rel_to_module[rel] = _strip_module(rel_to_module[rel], strip)


                                                                             
                   
                                                                             
class _Resolver:
    

    def __init__(
        self,
        records: Sequence[_QmlFile],
        rel_to_module: dict[str, str],
        external_types: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        self._records = list(records)
        self._rel_to_module = rel_to_module
        self._external_types = external_types or {}
        self._module_names = {r.name for r in self._records}
                                                    
        self._type_to_module: dict[str, str] = {}
        for r in sorted(self._records, key=lambda x: x.name):
            self._type_to_module.setdefault(r.class_name, r.name)
                                         
        self._node_order: dict[str, tuple[str, int]] = {}
                                            
        self._comp_funcs: dict[str, dict[str, str]] = {}                       
        self._comp_signals: dict[str, dict[str, str]] = {}                       
        self._comp_handlers: dict[str, list[tuple[str, str]]] = {}                  
        self._comp_id_types: dict[str, dict[str, str]] = {}                   
                                                         
        self._callables: list[tuple[str, str, QmlFunction]] = []
        self._unresolved = 0

    @staticmethod
    def _full_id(module: str, qualname: str) -> str:
        return f"{module}.{qualname}"

    def _resolve_type(self, type_name: str | None) -> str | None:
        
        if not type_name:
            return None
        return self._type_to_module.get(type_name)

    def _resolve_external(self, type_name: str | None) -> tuple[str, str] | None:
        




        if not type_name or self._resolve_type(type_name) is not None:
            return None
        return self._external_types.get(type_name)

    def _build_classes(self) -> list[ClassInfo]:
        classes: list[ClassInfo] = []
        for r in self._records:
            root = r.comp.root_type
            if root is None:
                bases: tuple[BaseRef, ...] = ()
            elif self._resolve_type(root) is not None:
                                                        
                bases = (
                    BaseRef(name=root, resolved=True, base_module=self._resolve_type(root)),
                )
            else:
                external = self._resolve_external(root)
                if external is not None:
                                                                               
                    ext_module, ext_qual = external
                    bases = (
                        BaseRef(name=ext_qual, resolved=True, base_module=ext_module),
                    )
                else:
                    bases = (BaseRef(name=root, resolved=False),)
            ci = ClassInfo(
                name=r.class_name,
                module=r.name,
                bases=bases,
                lineno=r.comp.root_lineno,
            )
            classes.append(ci)
            self._node_order[f"{r.name}.{r.class_name}"] = (r.name, r.comp.root_lineno)
        return classes

    def _resolve_child_held(
        self, child: str
    ) -> tuple[str, tuple[str, int], str | None] | None:
        






        target_mod = self._resolve_type(child)
        if target_mod is not None:
            return (
                child,
                self._node_order.get(f"{target_mod}.{child}", (child, 1 << 30)),
                target_mod,
            )
        external = self._resolve_external(child)
        if external is not None:
            ext_module, ext_qual = external
            return ext_qual, (ext_qual, 1 << 30), ext_module
        return None                             

    def _build_compositions(self) -> list[CompositionEdge]:
        seen: set[tuple[str, str]] = set()
        keyed: list[tuple[tuple[tuple[str, int], tuple[str, int]], CompositionEdge]] = []
        for r in self._records:
            holder_key = (r.name, r.comp.root_lineno)
            for child in r.comp.child_types:
                resolved = self._resolve_child_held(child)
                if resolved is None:
                    continue
                held, held_key, held_module = resolved
                pair = (r.class_name, held)
                if pair in seen:
                    continue
                seen.add(pair)
                keyed.append(
                    (
                        (holder_key, held_key),
                        CompositionEdge(
                            holder=r.class_name,
                            held=held,
                            holder_module=r.name,
                            held_module=held_module,
                        ),
                    )
                )
        keyed.sort(key=lambda ke: ke[0])
        return [edge for _, edge in keyed]

    def _build_imports(self) -> list[ImportEdge]:
        seen: set[tuple[str, str]] = set()
        edges: list[ImportEdge] = []

        def add(from_mod: str, to_mod: str | None) -> None:
            if to_mod is None or to_mod == from_mod or to_mod not in self._module_names:
                return
            pair = (from_mod, to_mod)
            if pair in seen:
                return
            seen.add(pair)
            edges.append(ImportEdge(from_module=from_mod, to_module=to_mod))

        for r in self._records:
                                                                   
            for target in r.file_imports:
                add(r.name, self._resolve_file_import(r.dir, target))
                                                                
            add(r.name, self._resolve_type(r.comp.root_type))
            for child in r.comp.child_types:
                add(r.name, self._resolve_type(child))
        edges.sort(key=lambda e: (e.from_module, e.to_module))
        return edges

    def _resolve_file_import(self, module_dir: str, target: str) -> str | None:
        for cand in (_normalize_posix(module_dir, target), _normalize_posix("", target)):
            mod = self._rel_to_module.get(cand)
            if mod is not None and mod in self._module_names:
                return mod
        return None

                                                                         
    def _build_functions(self) -> list[FunctionInfo]:
        
        functions: list[FunctionInfo] = []
        for r in self._records:
            cls = r.class_name
            mod = r.name
            self._comp_funcs.setdefault(mod, {})
            self._comp_signals.setdefault(mod, {})
            self._comp_handlers.setdefault(mod, [])
            self._comp_id_types[mod] = dict(r.comp.id_types)
            for f in r.comp.functions:
                qualname = f"{cls}.{f.name}"
                fid = self._full_id(mod, qualname)
                self._node_order[fid] = (mod, f.lineno)
                if f.kind == "function":
                    self._comp_funcs[mod][f.name] = fid
                elif f.kind == "signal":
                    self._comp_signals[mod][f.name] = fid
                elif f.kind == "handler":
                    self._comp_handlers[mod].append((f.name, fid))
                if f.kind in ("function", "handler"):
                    self._callables.append((mod, fid, f))
                functions.append(
                    FunctionInfo(
                        qualname=qualname, module=mod, class_name=cls, lineno=f.lineno
                    )
                )
        return functions

                                                                       
    def _resolve_call(self, call, module: str) -> tuple[str, CallResolution] | None:
        
        if call.receiver is None:
            fid = self._comp_funcs.get(module, {}).get(call.method)        
            if fid is not None:
                return (fid, CallResolution.SAME_MODULE)
            sid = self._comp_signals.get(module, {}).get(call.method)        
            if sid is not None:
                return (sid, CallResolution.QT_EMIT)
            return None
                                                            
        elem_type = self._comp_id_types.get(module, {}).get(call.receiver)
        target_mod = self._resolve_type(elem_type)
        if target_mod is None:
            return None
        callee = self._full_id(target_mod, f"{elem_type}.{call.method}")
        return (callee, CallResolution.QML_ID_REF)

    def _build_calls(self) -> tuple[list[CallEdge], int]:
        seen: set[tuple[str, str, CallResolution]] = set()
        edges: list[CallEdge] = []

        def add_edge(caller: str, callee: str, res: CallResolution) -> None:
            key = (caller, callee, res)
            if key in seen:
                return
            seen.add(key)
            edges.append(CallEdge(caller=caller, callee=callee, resolution=res))

        for module, caller, f in self._callables:                
            for call in f.calls:
                resolved = self._resolve_call(call, module)
                if resolved is None:
                    self._unresolved += 1                  
                    continue
                add_edge(caller, resolved[0], resolved[1])

        for module, handlers in self._comp_handlers.items():                  
            signals = self._comp_signals.get(module, {})
            for hname, hfid in handlers:
                sig = _handler_to_signal(hname)
                sid = signals.get(sig) if sig else None
                if sid is not None:
                    add_edge(sid, hfid, CallResolution.QML_HANDLER)

        edges.sort(
            key=lambda e: (
                self._node_order.get(e.caller, (e.caller, 1 << 30)),
                self._node_order.get(e.callee, (e.callee, 1 << 30)),
                e.resolution.value,
            )
        )
        self_recursive = sum(1 for e in edges if e.caller == e.callee)
        return edges, self_recursive

    def build(self) -> CodeModel:
        classes = self._build_classes()
        functions = self._build_functions()
        compositions = self._build_compositions()
        imports = self._build_imports()
        calls, self_recursive = self._build_calls()

        modules = [Module(name=r.name, path=r.path) for r in self._records]
        modules.sort(key=lambda m: m.name)
        classes.sort(key=lambda c: (c.module, c.lineno, c.name))
        functions.sort(key=lambda f: (f.module, f.lineno, f.qualname))

        return CodeModel(
            modules=modules,
            classes=classes,
            functions=functions,
            calls=calls,
            imports=imports,
            compositions=compositions,
            skipped_files=[],
            unresolved_call_count=self._unresolved,
            self_recursive_call_count=self_recursive,
        )
