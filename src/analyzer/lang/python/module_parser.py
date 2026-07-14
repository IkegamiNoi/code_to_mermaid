









from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

                                                                    
DottedChain = tuple[str, ...]


@dataclass
class ParsedCall:
    





    chain: DottedChain | None


@dataclass
class ParsedFunction:
    

    qualname: str                                                    
    module: str                                          
    class_name: str | None                                       
    lineno: int
    calls: list[ParsedCall] = field(default_factory=list)
                                       
    local_assigns: dict[str, DottedChain] = field(default_factory=dict)


@dataclass
class ParsedClass:
    

    name: str
    module: str
    lineno: int
                                      
    bases: list[tuple[DottedChain | None, str]] = field(default_factory=list)
                                                                  
    comp: list[DottedChain] = field(default_factory=list)


@dataclass
class ParsedModule:
    

    name: str                                         
    path: str
    is_package: bool
    classes: list[ParsedClass] = field(default_factory=list)
    functions: list[ParsedFunction] = field(default_factory=list)
                                                   
    from_imports: dict[str, tuple[str, str]] = field(default_factory=dict)
                                                                   
    import_modules: dict[str, str] = field(default_factory=dict)
                                   
    module_deps: list[str] = field(default_factory=list)


def derive_module_name(root: Path, path: Path) -> str:
    



    rel = Path(path).relative_to(root)
    parts = list(rel.parts)
    last = parts[-1]
    if last == "__init__.py":
        parts = parts[:-1]
    else:
        parts[-1] = last[:-3] if last.endswith(".py") else last
    return ".".join(parts)


def is_package_file(path: Path) -> bool:
    
    return Path(path).name == "__init__.py"


def _dotted(node: ast.expr) -> DottedChain | None:
    
    if isinstance(node, ast.Name):
        return (node.id,)
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        if base is None:
            return None
        return base + (node.attr,)
    return None


class _ModuleVisitor(ast.NodeVisitor):
    




    def __init__(self, module_name: str, path: str, is_package: bool) -> None:
        self.result = ParsedModule(name=module_name, path=path, is_package=is_package)
        self._qual_stack: list[str] = []
        self._class_stack: list[ParsedClass] = []
        self._func_stack: list[ParsedFunction] = []

                                                                          
    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        bases = [(_dotted(b), ast.unparse(b)) for b in node.bases]
        pc = ParsedClass(
            name=node.name,
            module=self.result.name,
            lineno=node.lineno,
            bases=bases,
        )
        self.result.classes.append(pc)
        self._qual_stack.append(node.name)
        self._class_stack.append(pc)
        self.generic_visit(node)
        self._class_stack.pop()
        self._qual_stack.pop()

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        qual = ".".join(self._qual_stack + [node.name])
        class_name = self._class_stack[-1].name if self._class_stack else None
        pf = ParsedFunction(
            qualname=qual,
            module=self.result.name,
            class_name=class_name,
            lineno=node.lineno,
        )
        self.result.functions.append(pf)
        self._qual_stack.append(node.name)
        self._func_stack.append(pf)
        self.generic_visit(node)
        self._func_stack.pop()
        self._qual_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

                                                                      
    def visit_Call(self, node: ast.Call) -> None:
                                                
        if self._func_stack:
            self._func_stack[-1].calls.append(ParsedCall(chain=_dotted(node.func)))
        self.generic_visit(node)                  

    def visit_Assign(self, node: ast.Assign) -> None:
        call_chain = _dotted(node.value.func) if isinstance(node.value, ast.Call) else None
        for tgt in node.targets:
            if (
                isinstance(tgt, ast.Attribute)
                and isinstance(tgt.value, ast.Name)
                and tgt.value.id == "self"
            ):
                if call_chain is not None and self._class_stack:
                    self._class_stack[-1].comp.append(call_chain)
            elif isinstance(tgt, ast.Name):
                if call_chain is not None and self._func_stack:
                    self._func_stack[-1].local_assigns[tgt.id] = call_chain
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        ann_chain = _dotted(node.annotation)
        call_chain = _dotted(node.value.func) if isinstance(node.value, ast.Call) else None
        tgt = node.target
        if (
            isinstance(tgt, ast.Attribute)
            and isinstance(tgt.value, ast.Name)
            and tgt.value.id == "self"
        ):
            cand = ann_chain or call_chain
            if cand is not None and self._class_stack:
                self._class_stack[-1].comp.append(cand)
        elif isinstance(tgt, ast.Name):
            if not self._func_stack and self._class_stack:
                                                 
                cand = ann_chain or call_chain
                if cand is not None:
                    self._class_stack[-1].comp.append(cand)
            elif self._func_stack and call_chain is not None:
                self._func_stack[-1].local_assigns[tgt.id] = call_chain
        self.generic_visit(node)

                                                                            
    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            dotted = alias.name
            self.result.module_deps.append(dotted)
            key = alias.asname if alias.asname else dotted
            self.result.import_modules[key] = dotted

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = self._resolve_from_module(node)
        if base is None:
            return
        self.result.module_deps.append(base)
        for alias in node.names:
            if alias.name == "*":
                continue
            local = alias.asname if alias.asname else alias.name
            self.result.from_imports[local] = (base, alias.name)
                                                            
            self.result.module_deps.append(f"{base}.{alias.name}" if base else alias.name)

    def _resolve_from_module(self, node: ast.ImportFrom) -> str | None:
        
        if node.level == 0:
            return node.module
        parts = self.result.name.split(".")
        package_parts = parts if self.result.is_package else parts[:-1]
        up = node.level - 1
        if up > len(package_parts):
            return None
        base_parts = package_parts[: len(package_parts) - up]
        segs = base_parts + ([node.module] if node.module else [])
        mod = ".".join(segs)
        return mod or None


def parse_module(source: str, module_name: str, path: str, is_package: bool) -> ParsedModule:
    



    tree = ast.parse(source, filename=path)
    visitor = _ModuleVisitor(module_name=module_name, path=path, is_package=is_package)
    visitor.visit(tree)
    return visitor.result
