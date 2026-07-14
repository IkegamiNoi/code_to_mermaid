









from __future__ import annotations

from dataclasses import dataclass, field

from .lexer import Token
from .qt import QtConnect, QtEndpoint, build_connect, build_emit_signal

                                          
_KEYWORDS: frozenset[str] = frozenset(
    {
        "if", "for", "while", "switch", "return", "sizeof", "catch", "new", "delete",
        "throw", "static_cast", "dynamic_cast", "reinterpret_cast", "const_cast",
        "decltype", "alignof", "noexcept", "case", "do", "else", "using", "typedef",
        "template", "namespace", "class", "struct", "enum", "operator", "explicit",
        "friend", "constexpr", "static", "virtual", "inline", "public", "private",
        "protected", "and", "or", "not", "goto", "default", "typename",
    }
)

                               
_TYPE_SKIP: frozenset[str] = frozenset(
    {
        "static", "const", "mutable", "volatile", "unsigned", "signed", "struct",
        "class", "constexpr", "inline", "register", "thread_local", "typename",
    }
)

                                 
_BASE_SKIP: frozenset[str] = frozenset({"public", "private", "protected", "virtual"})

                                                  
_ACCESS_LABELS: frozenset[str] = frozenset(
    {"public", "private", "protected", "signals", "slots"}
)


@dataclass
class CppCall:
    

    name: str                                  
    receiver: str | None = None                                                     
    qualifier: str | None = None                                 


@dataclass
class CppFuncDef:
    

    name: str                                            
    class_qual: str | None                                 
    ns_prefix: str                                                 
    lineno: int
    has_body: bool                                                
    calls: list[CppCall] = field(default_factory=list)
    ctor_types: list[str] = field(default_factory=list)                  
                                     
    qt_connects: list[QtConnect] = field(default_factory=list)
    qt_emits: list[QtEndpoint] = field(default_factory=list)


@dataclass
class CppClass:
    

    qualname: str                                                  
    lineno: int
    bases: list[str] = field(default_factory=list)                        
    members: dict[str, str] = field(default_factory=dict)                   


def _is_ident(text: str) -> bool:
    return bool(text) and (text[0].isalpha() or text[0] == "_")


def _combine(*parts: str | None) -> str:
    return ".".join(p for p in parts if p)


class _Scanner:
    

    def __init__(self, tokens: list[Token], *, qt_profile: bool = False) -> None:
        self.toks = tokens
        self.n = len(tokens)
        self.i = 0
        self.qt_profile = qt_profile
                                                                               
        self.frames: list[dict] = []
        self.pending: list[Token] = []
        self.classes: list[CppClass] = []
        self.functions: list[CppFuncDef] = []

                                                                      
    def _ns_prefix(self) -> str:
        return ".".join(
            f["ns"] for f in self.frames if f["kind"] == "namespace" and f["ns"]
        )

    def _current_class_qual(self) -> str | None:
        for f in reversed(self.frames):
            if f["kind"] == "class":
                return f["cls_qual"]
        return None

    def _current_func(self) -> CppFuncDef | None:
        for f in reversed(self.frames):
            if f["kind"] == "func":
                return f["func"]
        return None

    def _in_func(self) -> bool:
        return any(f["kind"] == "func" for f in self.frames)

                                                                      
    def scan(self) -> tuple[list[CppClass], list[CppFuncDef]]:
        while self.i < self.n:
            if self._in_func():
                self._step_in_func()
            else:
                self._step_decl_scope()
        return self.classes, self.functions

                                                                      
    def _step_decl_scope(self) -> None:
        tok = self.toks[self.i]
        t = tok.text
        if t == "template":
            self._skip_template()
            return
        if t == "namespace":
            self._handle_namespace()
            return
        if t in ("class", "struct"):
            self._handle_class()
            return
        if t == "enum":
            self._skip_enum()
            return
        if t == "{":
            self._open_brace_decl()
            self.i += 1
            return
        if t == "}":
            self._close_frame()
            self.pending = []
            self.i += 1
            return
        if t == ";":
            self._handle_decl_statement(self.pending)
            self.pending = []
            self.i += 1
            return
        if t == ":":
            if self.pending and self.pending[-1].text in _ACCESS_LABELS:
                self.pending = []                      
            else:
                self.pending.append(tok)
            self.i += 1
            return
        self.pending.append(tok)
        self.i += 1

    def _match_func_signature(
        self, pending: list[Token]
    ) -> tuple[str, str | None, int] | None:
        
        angle = 0
        idx_paren = -1
        for k, t in enumerate(pending):
            tt = t.text
            if tt == "<":
                angle += 1
            elif tt == ">" and angle > 0:
                angle -= 1
            elif tt == "(" and angle == 0:
                idx_paren = k
                break
        if idx_paren <= 0:
            return None
        name_tok = pending[idx_paren - 1]
        if not _is_ident(name_tok.text) or name_tok.text in _KEYWORDS:
            return None
        name = name_tok.text
        qi = idx_paren - 2
        if qi >= 0 and pending[qi].text == "~":
            name = "~" + name
            qi -= 1
        qual_parts: list[str] = []
        while qi - 1 >= 0 and pending[qi].text == "::" and _is_ident(pending[qi - 1].text):
            qual_parts.insert(0, pending[qi - 1].text)
            qi -= 2
        qualifier = ".".join(qual_parts) if qual_parts else None
        return (name, qualifier, name_tok.line)

    def _open_brace_decl(self) -> None:
        
        sig = self._match_func_signature(self.pending)
        if sig is not None:
            name, qualifier, lineno = sig
            fdef = self._register_func(name, qualifier, lineno, has_body=True)
            self.frames.append(
                {"kind": "func", "ns": None, "cls_qual": None, "func": fdef}
            )
        else:
            self.frames.append(
                {"kind": "other", "ns": None, "cls_qual": None, "func": None}
            )
        self.pending = []

    def _handle_decl_statement(self, pending: list[Token]) -> None:
        
        left = _cut_at_assign(pending)
        if not left:
            return
        if _has_toplevel_paren(left):
            sig = self._match_func_signature(left)
            if sig is not None:
                name, qualifier, lineno = sig
                cls_qual = self._current_class_qual()
                if qualifier is not None or cls_qual is not None:
                                                       
                    self._register_func(name, qualifier, lineno, has_body=False)
            return
                              
        cls_qual = self._current_class_qual()
        if cls_qual is None:
            return
        self._extract_member_var(left, cls_qual)

    def _register_func(
        self, name: str, qualifier: str | None, lineno: int, *, has_body: bool
    ) -> CppFuncDef:
        ns_prefix = self._ns_prefix()
        if qualifier is not None:
            class_qual: str | None = _combine(ns_prefix, qualifier)
        elif self._current_class_qual() is not None:
            class_qual = self._current_class_qual()
        else:
            class_qual = None
        fdef = CppFuncDef(
            name=name,
            class_qual=class_qual,
            ns_prefix=ns_prefix,
            lineno=lineno,
            has_body=has_body,
        )
        self.functions.append(fdef)
        return fdef

    def _extract_member_var(self, tokens: list[Token], cls_qual: str) -> None:
        if not _is_ident(tokens[-1].text):
            return
        name = tokens[-1].text
        if name in _KEYWORDS or tokens[0].text in _KEYWORDS - _TYPE_SKIP:
            return
        target = _find_target_type(tokens[:-1])
        if not target:
            return
        cls = self._find_open_class(cls_qual)
        if cls is not None and name not in cls.members:
            cls.members[name] = target

    def _find_open_class(self, cls_qual: str) -> CppClass | None:
        for f in reversed(self.frames):
            if f["kind"] == "class" and f["cls_qual"] == cls_qual:
                return f.get("cls_obj")
        return None

                                                                           
    def _handle_namespace(self) -> None:
        j = self.i + 1
        parts: list[str] = []
        while j < self.n and self.toks[j].text not in ("{", ";", "="):
            if _is_ident(self.toks[j].text):
                parts.append(self.toks[j].text)
            j += 1
        if j < self.n and self.toks[j].text == "{":
            self.frames.append(
                {
                    "kind": "namespace",
                    "ns": ".".join(parts),
                    "cls_qual": None,
                    "func": None,
                }
            )
            self.pending = []
            self.i = j + 1
        else:
                                                            
            self.i = j + 1

    def _handle_class(self) -> None:
        class_line = self.toks[self.i].line
        j = self.i + 1
        name_idents: list[str] = []
        while j < self.n and self.toks[j].text not in ("{", ";", ":"):
            t = self.toks[j].text
            if _is_ident(t) and t not in ("final", "alignas"):
                name_idents.append(t)
            j += 1
        if j >= self.n or self.toks[j].text == ";" or not name_idents:
                                                  
            self.i = j + 1
            self.pending = []
            return
        name = name_idents[-1]
        enclosing = self._current_class_qual() or self._ns_prefix()
        qual = _combine(enclosing, name)
        bases: list[str] = []
        if self.toks[j].text == ":":
            j, bases = self._parse_bases(j + 1)
        if j >= self.n or self.toks[j].text != "{":
            self.i = j + 1
            self.pending = []
            return
        cls = CppClass(qualname=qual, lineno=class_line, bases=bases)
                                                
        if not any(c.qualname == qual for c in self.classes):
            self.classes.append(cls)
        else:
            cls = next(c for c in self.classes if c.qualname == qual)
        self.frames.append(
            {
                "kind": "class",
                "ns": None,
                "cls_qual": qual,
                "func": None,
                "cls_obj": cls,
            }
        )
        self.pending = []
        self.i = j + 1

    def _parse_bases(self, start: int) -> tuple[int, list[str]]:
        
        j = start
        bases: list[str] = []
        current: list[str] = []
        angle = 0
        while j < self.n and self.toks[j].text not in ("{", ";"):
            t = self.toks[j].text
            if t == "<":
                angle += 1
            elif t == ">" and angle > 0:
                angle -= 1
            elif angle == 0 and t == ",":
                if current:
                    bases.append(".".join(current))
                current = []
            elif angle == 0 and _is_ident(t) and t not in _BASE_SKIP:
                current.append(t)
            j += 1
        if current:
            bases.append(".".join(current))
        return j, bases

    def _skip_enum(self) -> None:
        j = self.i + 1
        while j < self.n and self.toks[j].text not in ("{", ";"):
            j += 1
        if j < self.n and self.toks[j].text == "{":
            j = _skip_balanced(self.toks, j, "{", "}")
            while j < self.n and self.toks[j].text != ";":
                j += 1
        self.i = j + 1
        self.pending = []

    def _skip_template(self) -> None:
        j = self.i + 1
        if j < self.n and self.toks[j].text == "<":
            j = _skip_balanced(self.toks, j, "<", ">")
        self.i = j

                                                                       
    def _step_in_func(self) -> None:
        tok = self.toks[self.i]
        t = tok.text
        if t == "{":
            self.frames.append(
                {"kind": "other", "ns": None, "cls_qual": None, "func": None}
            )
            self.i += 1
            return
        if t == "}":
            self._close_frame()
            self.i += 1
            return
        if t == "template":
            self._skip_template()
            return
        if self.qt_profile and t == "emit":
            self.i = self._handle_qt_emit()
            return
        if t == "new":
            self._handle_new()
            return
        if t == "(":
            if (
                self.qt_profile
                and self.i - 1 >= 0
                and self.toks[self.i - 1].text == "connect"
            ):
                self.i = self._handle_qt_connect()
                return
            self._handle_call_paren()
            self.i += 1
            return
        self.i += 1

                                                           
    def _handle_qt_connect(self) -> int:
        
        open_idx = self.i       
        close = _skip_balanced(self.toks, open_idx, "(", ")")          
        func = self._current_func()
        if func is not None:
            inner = self.toks[open_idx + 1 : close - 1]
            conn = build_connect(inner)
            if conn is not None:
                func.qt_connects.append(conn)
        return close

    def _handle_qt_emit(self) -> int:
        
        j = self.i + 1
        while j < self.n and self.toks[j].text not in ("(", ";", "{", "}"):
            j += 1
        if j >= self.n or self.toks[j].text != "(":
            return self.i + 1                     
        sig_tokens = self.toks[self.i + 1 : j]
        close = _skip_balanced(self.toks, j, "(", ")")
        func = self._current_func()
        if func is not None:
            ep = build_emit_signal(sig_tokens)
            if ep is not None:
                func.qt_emits.append(ep)
        return close

    def _handle_new(self) -> None:
        ty = _read_type(self.toks, self.i + 1)
        func = self._current_func()
        if ty and func is not None:
            func.ctor_types.append(ty)
        self.i += 1

    def _handle_call_paren(self) -> None:
        j = self.i
        if j - 1 < 0:
            return
        name_tok = self.toks[j - 1]
        if not _is_ident(name_tok.text) or name_tok.text in _KEYWORDS:
            return
        name = name_tok.text
        func = self._current_func()
        if func is None:
            return
        p2 = self.toks[j - 2].text if j - 2 >= 0 else ""
        if p2 in (".", "->"):
            recv = self.toks[j - 3].text if j - 3 >= 0 else ""
            receiver = recv if _is_ident(recv) else None
            func.calls.append(CppCall(name=name, receiver=receiver))
            return
        if p2 == "::":
            qual_parts: list[str] = []
            k = j - 2
            while k - 1 >= 0 and self.toks[k].text == "::" and _is_ident(self.toks[k - 1].text):
                qual_parts.insert(0, self.toks[k - 1].text)
                k -= 2
            if k >= 0 and self.toks[k].text == "new":
                return                                          
            qualifier = ".".join(qual_parts) if qual_parts else None
            func.calls.append(CppCall(name=name, qualifier=qualifier))
            return
        if p2 == "new":
            return                                       
        if _is_ident(p2) and p2 not in _KEYWORDS:
                                                     
            func.ctor_types.append(p2)
            return
        func.calls.append(CppCall(name=name))

                                                                      
    def _close_frame(self) -> None:
        if self.frames:
            self.frames.pop()


                                                                             
                   
                                                                             
def _skip_balanced(toks: list[Token], open_idx: int, open_ch: str, close_ch: str) -> int:
    
    depth = 0
    i = open_idx
    n = len(toks)
    while i < n:
        t = toks[i].text
        if t == open_ch:
            depth += 1
        elif t == close_ch:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def _read_type(toks: list[Token], start: int) -> str | None:
    
    parts: list[str] = []
    i = start
    n = len(toks)
    while i < n:
        t = toks[i].text
        if t in _TYPE_SKIP:
            i += 1
            continue
        if _is_ident(t):
            parts.append(t)
            i += 1
            continue
        if t == "::":
            i += 1
            continue
        break
    return ".".join(parts) if parts else None


def _find_target_type(tokens: list[Token]) -> str | None:
    
    i = 0
    n = len(tokens)
    while i < n and tokens[i].text in _TYPE_SKIP:
        i += 1
    parts: list[str] = []
    while i < n:
        t = tokens[i].text
        if _is_ident(t):
            parts.append(t)
            i += 1
        elif t == "::":
            i += 1
        else:
            break
                                            
    if i < n and tokens[i].text == "<":
        return _first_template_arg_type(tokens, i)
    return ".".join(parts) if parts else None


def _first_template_arg_type(tokens: list[Token], lt_idx: int) -> str | None:
    
    i = lt_idx + 1
    n = len(tokens)
    parts: list[str] = []
    while i < n:
        t = tokens[i].text
        if t in _TYPE_SKIP:
            i += 1
            continue
        if _is_ident(t):
            parts.append(t)
            i += 1
            continue
        if t == "::":
            i += 1
            continue
        break                                     
    return ".".join(parts) if parts else None


def _has_toplevel_paren(tokens: list[Token]) -> bool:
    angle = 0
    for t in tokens:
        if t.text == "<":
            angle += 1
        elif t.text == ">" and angle > 0:
            angle -= 1
        elif t.text == "(" and angle == 0:
            return True
    return False


def _cut_at_assign(tokens: list[Token]) -> list[Token]:
    
    angle = paren = brack = 0
    for k, t in enumerate(tokens):
        tt = t.text
        if tt == "<":
            angle += 1
        elif tt == ">" and angle > 0:
            angle -= 1
        elif tt == "(":
            paren += 1
        elif tt == ")" and paren > 0:
            paren -= 1
        elif tt == "[":
            brack += 1
        elif tt == "]" and brack > 0:
            brack -= 1
        elif tt == "=" and angle == paren == brack == 0:
            return tokens[:k]
    return tokens


def parse_module_tokens(
    tokens: list[Token], *, qt_profile: bool = False
) -> tuple[list[CppClass], list[CppFuncDef]]:
    



    return _Scanner(tokens, qt_profile=qt_profile).scan()
