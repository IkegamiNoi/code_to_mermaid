










from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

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
from .module_parser import (
    DottedChain,
    ParsedClass,
    ParsedFunction,
    ParsedModule,
    derive_module_name,
    is_package_file,
    parse_module,
)


def analyze_files(
    root: Path,
    files: Sequence[Path],
    *,
    encoding: str = "utf-8",
    strip_prefix: bool = False,
) -> CodeModel:
    





    root = Path(root)
    parsed: list[ParsedModule] = []
    skipped: list[str] = []
    for path in files:
        module_name = derive_module_name(root, path)
        try:
            source = path.read_text(encoding=encoding)
        except (OSError, UnicodeDecodeError):
            skipped.append(path.as_posix())
            continue
        try:
            pm = parse_module(
                source,
                module_name=module_name,
                path=path.as_posix(),
                is_package=is_package_file(path),
            )
        except SyntaxError:
            skipped.append(path.as_posix())
            continue
        parsed.append(pm)

    if strip_prefix:
        _apply_strip_prefix(parsed)

    model = build_code_model(parsed)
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


def _apply_strip_prefix(parsed: list[ParsedModule]) -> None:
    
    strip = common_strip_segments([pm.name for pm in parsed])
    if not strip:
        return
    for pm in parsed:
        pm.name = _strip_module(pm.name, strip)
        for c in pm.classes:
            c.module = pm.name
        for f in pm.functions:
            f.module = pm.name
        pm.module_deps = [_strip_module(m, strip) for m in pm.module_deps]
        pm.from_imports = {
            local: (_strip_module(mod, strip), orig)
            for local, (mod, orig) in pm.from_imports.items()
        }
        pm.import_modules = {
            key: _strip_module(mod, strip) for key, mod in pm.import_modules.items()
        }


                                                                             
              
                                                                             
def build_code_model(parsed: Sequence[ParsedModule]) -> CodeModel:
    
    return _Resolver(parsed).build()


def _full_id(module: str, qualname: str) -> str:
    return f"{module}.{qualname}"


class _Resolver:
    

    def __init__(self, parsed: Sequence[ParsedModule]) -> None:
        self._parsed = list(parsed)
        self._module_names: set[str] = {pm.name for pm in self._parsed}

            
        self._classes_by_name: dict[tuple[str, str], ClassInfo] = {}
        self._module_topfuncs: dict[str, dict[str, str]] = {}
        self._methods: dict[tuple[str, str], dict[str, str]] = {}
        self._from_imports: dict[str, dict[str, tuple[str, str]]] = {}
        self._import_modules: dict[str, dict[str, str]] = {}
        self._inheritance: dict[tuple[str, str], list[tuple[str, str]]] = {}

        self._functions_by_pm: dict[str, list[ParsedFunction]] = {}
        self._classes_by_pm: dict[str, list[ParsedClass]] = {}

                                           
                                                  
        self._node_order: dict[str, tuple[str, int]] = {}

            
        self._unresolved = 0

                                                                        
    def _index(self) -> tuple[list[Module], list[FunctionInfo]]:
        modules: list[Module] = []
        functions: list[FunctionInfo] = []
        for pm in self._parsed:
            modules.append(Module(name=pm.name, path=pm.path))
            self._from_imports[pm.name] = dict(pm.from_imports)
            self._import_modules[pm.name] = dict(pm.import_modules)
            self._functions_by_pm[pm.name] = list(pm.functions)
            self._classes_by_pm[pm.name] = list(pm.classes)
            for pf in pm.functions:
                fi = FunctionInfo(
                    qualname=pf.qualname,
                    module=pf.module,
                    class_name=pf.class_name,
                    lineno=pf.lineno,
                )
                functions.append(fi)
                fid = _full_id(pf.module, pf.qualname)
                self._node_order[fid] = (pf.module, pf.lineno)
                parts = pf.qualname.split(".")
                if pf.class_name is None and len(parts) == 1:
                    self._module_topfuncs.setdefault(pf.module, {})[pf.qualname] = fid
                if pf.class_name is not None and len(parts) >= 2 and parts[-2] == pf.class_name:
                    self._methods.setdefault((pf.module, pf.class_name), {})[parts[-1]] = fid
        return modules, functions

    def _index_classes(self) -> None:
        for pm in self._parsed:
            for pc in pm.classes:
                                     
                self._classes_by_name[(pc.module, pc.name)] = ClassInfo(
                    name=pc.name,
                    module=pc.module,
                    bases=(),        
                    lineno=pc.lineno,
                )
                self._node_order[_full_id(pc.module, pc.name)] = (pc.module, pc.lineno)

                                                                     
    def _resolve_class_ref(self, chain: DottedChain, module: str) -> tuple[str, str] | None:
        if not chain:
            return None
        fi_map = self._from_imports.get(module, {})
        im_map = self._import_modules.get(module, {})
        if len(chain) == 1:
            name = chain[0]
            if (module, name) in self._classes_by_name:
                return (module, name)
            if name in fi_map:
                tmod, orig = fi_map[name]
                if (tmod, orig) in self._classes_by_name:
                    return (tmod, orig)
            return None
                
        if chain[0] in fi_map:
            tmod, orig = fi_map[chain[0]]
            cand_module = ".".join([tmod, orig, *chain[1:-1]])
            if (cand_module, chain[-1]) in self._classes_by_name:
                return (cand_module, chain[-1])
        for i in range(len(chain) - 1, 0, -1):
            key = ".".join(chain[:i])
            if key in im_map:
                base = im_map[key]
                rest = chain[i:]
                cand_module = ".".join([base, *rest[:-1]]) if len(rest) > 1 else base
                if (cand_module, rest[-1]) in self._classes_by_name:
                    return (cand_module, rest[-1])
        return None

                                                                 
    def _resolve_imported_func(self, chain: DottedChain, module: str) -> str | None:
        fi_map = self._from_imports.get(module, {})
        im_map = self._import_modules.get(module, {})
        if len(chain) == 1:
            if chain[0] in fi_map:
                tmod, orig = fi_map[chain[0]]
                return self._module_topfuncs.get(tmod, {}).get(orig)
            return None
        if chain[0] in fi_map:
            tmod, orig = fi_map[chain[0]]
            cand_module = ".".join([tmod, orig, *chain[1:-1]])
            fid = self._module_topfuncs.get(cand_module, {}).get(chain[-1])
            if fid:
                return fid
        for i in range(len(chain) - 1, 0, -1):
            key = ".".join(chain[:i])
            if key in im_map:
                base = im_map[key]
                rest = chain[i:]
                cand_module = ".".join([base, *rest[:-1]]) if len(rest) > 1 else base
                fid = self._module_topfuncs.get(cand_module, {}).get(rest[-1])
                if fid:
                    return fid
        return None

                                                             
    def _lookup_method(
        self, module: str, classname: str, method: str, visited: set[tuple[str, str]]
    ) -> str | None:
        key = (module, classname)
        if key in visited:
            return None
        visited.add(key)
        direct = self._methods.get(key, {}).get(method)
        if direct:
            return direct
        for bmodule, bclass in self._inheritance.get(key, []):
            found = self._lookup_method(bmodule, bclass, method, visited)
            if found:
                return found
        return None

    def _instantiation_target(self, cls: tuple[str, str]) -> str:
        
        init = self._methods.get(cls, {}).get("__init__")
        if init:
            return init
        return _full_id(cls[0], cls[1])

                                                           
    def _resolve_call(
        self, chain: DottedChain | None, module: str, func: ParsedFunction
    ) -> tuple[str, CallResolution] | None:
        if chain is None:
            return None
        n = len(chain)

                           
        if n == 1:
            fid = self._module_topfuncs.get(module, {}).get(chain[0])
            if fid:
                return (fid, CallResolution.SAME_MODULE)

                            
        fid = self._resolve_imported_func(chain, module)
        if fid:
            return (fid, CallResolution.IMPORTED_NAME)

                             
        if n == 2 and chain[0] in ("self", "cls") and func.class_name is not None:
            mid = self._lookup_method(module, func.class_name, chain[1], set())
            if mid:
                return (mid, CallResolution.SELF_CLS)

                           
        cls = self._resolve_class_ref(chain, module)
        if cls is not None:
            return (self._instantiation_target(cls), CallResolution.INSTANTIATION)

                                      
        if n == 2 and chain[0] in func.local_assigns:
            var_cls = self._resolve_class_ref(func.local_assigns[chain[0]], module)
            if var_cls is not None:
                mid = self._lookup_method(var_cls[0], var_cls[1], chain[1], set())
                if mid:
                    return (mid, CallResolution.LOCAL_VAR)

        return None

                                                                       
    def _resolve_bases(self) -> None:
        for pm in self._parsed:
            for pc in pm.classes:
                refs: list[BaseRef] = []
                resolved_bases: list[tuple[str, str]] = []
                for chain, expr in pc.bases:
                    target = self._resolve_class_ref(chain, pc.module) if chain else None
                    if target is not None:
                        refs.append(
                            BaseRef(name=target[1], resolved=True, base_module=target[0])
                        )
                        resolved_bases.append(target)
                    else:
                        refs.append(BaseRef(name=expr, resolved=False))
                ci = self._classes_by_name[(pc.module, pc.name)]
                self._classes_by_name[(pc.module, pc.name)] = ClassInfo(
                    name=ci.name,
                    module=ci.module,
                    bases=tuple(refs),
                    lineno=ci.lineno,
                )
                self._inheritance[(pc.module, pc.name)] = resolved_bases

    def _resolve_compositions(self) -> list[CompositionEdge]:
        seen: set[tuple[str, str]] = set()
                                                         
                                                         
        keyed: list[tuple[tuple[tuple[str, int], tuple[str, int]], CompositionEdge]] = []
        for pm in self._parsed:
            for pc in pm.classes:
                for chain in pc.comp:
                    target = self._resolve_class_ref(chain, pc.module)
                    if target is None:
                        continue
                    pair = (pc.name, target[1])
                    if pair in seen:
                        continue
                    seen.add(pair)
                    holder_key = (pc.module, pc.lineno)
                    held_key = self._node_order.get(
                        _full_id(target[0], target[1]), (target[1], 1 << 30)
                    )
                    keyed.append(
                        (
                            (holder_key, held_key),
                            CompositionEdge(
                                holder=pc.name,
                                held=target[1],
                                holder_module=pc.module,
                                held_module=target[0],
                            ),
                        )
                    )
        keyed.sort(key=lambda ke: ke[0])
        return [edge for _, edge in keyed]

                                                                     
    def _resolve_imports(self) -> list[ImportEdge]:
        seen: set[tuple[str, str]] = set()
        edges: list[ImportEdge] = []
        for pm in self._parsed:
            for target in pm.module_deps:
                if target not in self._module_names:
                    continue
                if target == pm.name:
                    continue
                pair = (pm.name, target)
                if pair in seen:
                    continue
                seen.add(pair)
                edges.append(ImportEdge(from_module=pm.name, to_module=target))
        edges.sort(key=lambda e: (e.from_module, e.to_module))
        return edges

                                                                     
    def _resolve_calls(self) -> tuple[list[CallEdge], int]:
        seen: set[tuple[str, str, CallResolution]] = set()
        edges: list[CallEdge] = []
        for pm in self._parsed:
            for func in pm.functions:
                caller = _full_id(func.module, func.qualname)
                for call in func.calls:
                    resolved = self._resolve_call(call.chain, func.module, func)
                    if resolved is None:
                        self._unresolved += 1
                        continue
                    callee, resolution = resolved
                    key = (caller, callee, resolution)
                    if key in seen:
                        continue
                    seen.add(key)
                    edges.append(CallEdge(caller=caller, callee=callee, resolution=resolution))
                                           
                                                               
                                                  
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
        modules, functions = self._index()
        self._index_classes()
        self._resolve_bases()

        calls, self_recursive = self._resolve_calls()
        compositions = self._resolve_compositions()
        imports = self._resolve_imports()

        classes = [
            self._classes_by_name[(pc.module, pc.name)]
            for pm in self._parsed
            for pc in pm.classes
        ]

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
