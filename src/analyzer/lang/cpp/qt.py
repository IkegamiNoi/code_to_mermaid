
















from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ...model import CallResolution
from .lexer import Token


@dataclass
class QtEndpoint:
    

    method: str                                                          
    explicit_class: str | None = None                           
    object_name: str | None = None                                     
    is_this: bool = False                              
    is_lambda: bool = False                                       


@dataclass
class QtConnect:
    

    signal: QtEndpoint
    slot: QtEndpoint


class _Lookup(Protocol):
    

    _class_members: dict[tuple[str, str], dict[str, str]]

    def _resolve_class(
        self, name: str | None, from_module: str
    ) -> tuple[str, str] | None: ...

    def _lookup_method(
        self, cls: tuple[str, str], method: str, visited: set[tuple[str, str]]
    ) -> str | None: ...


                                                                             
                                   
                                                                             
def _is_ident(text: str) -> bool:
    return bool(text) and (text[0].isalpha() or text[0] == "_")


def _split_top_level_commas(tokens: list[Token]) -> list[list[Token]]:
    
    args: list[list[Token]] = []
    current: list[Token] = []
    depth = 0
    openers = {"(": ")", "<": ">", "[": "]", "{": "}"}
    closers = {")", ">", "]", "}"}
    for tok in tokens:
        t = tok.text
        if t in openers:
            depth += 1
            current.append(tok)
        elif t in closers:
            if depth > 0:
                depth -= 1
            current.append(tok)
        elif t == "," and depth == 0:
            args.append(current)
            current = []
        else:
            current.append(tok)
    if current:
        args.append(current)
    return args


def _parse_object(sender: list[Token]) -> tuple[bool, str | None]:
    
    idents = [t.text for t in sender if _is_ident(t.text)]
    if idents == ["this"]:
        return (True, None)
                                                    
    if len(idents) == 1 and idents[0] != "this":
        return (False, idents[0])
    return (False, None)


def _parse_endpoint(arg: list[Token], sender: list[Token]) -> QtEndpoint:
    
    if arg and arg[0].text == "[":
        return QtEndpoint(method="", is_lambda=True)                    
    head = arg[0].text if arg else ""
    if head in ("SIGNAL", "SLOT"):
                                                              
        method = _first_ident_after_paren(arg)
        if method is None:
            return QtEndpoint(method="", is_lambda=True)                    
        is_this, obj = _parse_object(sender)
        return QtEndpoint(method=method, object_name=obj, is_this=is_this)
                                              
    qual, method = _parse_member_pointer(arg)
    if method is None:
        return QtEndpoint(method="", is_lambda=True)
    if qual:
        return QtEndpoint(method=method, explicit_class=qual)
                                     
    is_this, obj = _parse_object(sender)
    return QtEndpoint(method=method, object_name=obj, is_this=is_this)


def _first_ident_after_paren(arg: list[Token]) -> str | None:
    
    for k, tok in enumerate(arg):
        if tok.text == "(":
            nxt = arg[k + 1] if k + 1 < len(arg) else None
            if nxt is not None and _is_ident(nxt.text):
                return nxt.text
            return None
    return None


def _parse_member_pointer(arg: list[Token]) -> tuple[str | None, str]:
    
    idents = [t.text for t in arg if _is_ident(t.text)]
    if not idents:
        return (None, "")
    method = idents[-1]
    qual_parts = idents[:-1]
    qual = ".".join(qual_parts) if qual_parts else None
    return (qual, method)


def build_connect(inner: list[Token]) -> QtConnect | None:
    




    args = _split_top_level_commas(inner)
    if len(args) < 3:
        return None
    signal = _parse_endpoint(args[1], args[0])
    if len(args) >= 4:
        slot = _parse_endpoint(args[3], args[2])
    else:                               
        slot = _parse_endpoint(args[2], args[0])
    return QtConnect(signal=signal, slot=slot)


def build_emit_signal(sig_tokens: list[Token]) -> QtEndpoint | None:
    
    idents = [t.text for t in sig_tokens if _is_ident(t.text)]
    if not idents:
        return None
    method = idents[-1]
    has_scope = any(t.text == "::" for t in sig_tokens)
    has_arrow_dot = any(t.text in ("->", ".") for t in sig_tokens)
    if has_scope and len(idents) >= 2:
        return QtEndpoint(method=method, explicit_class=".".join(idents[:-1]))
    if has_arrow_dot and len(idents) >= 2:
        recv = idents[-2]
        if recv == "this":
            return QtEndpoint(method=method, is_this=True)
        return QtEndpoint(method=method, object_name=recv)
                                           
    return QtEndpoint(method=method, is_this=True)


                                                                             
                        
                                                                             
def _resolve_endpoint(
    ep: QtEndpoint, module: str, caller_class: str | None, lookup: _Lookup
) -> str | None:
    
    if ep.is_lambda or not ep.method:
        return None
    if ep.explicit_class is not None:               
        cls = lookup._resolve_class(ep.explicit_class, module)
        if cls is None:
            return None
        return lookup._lookup_method(cls, ep.method, set())
                                    
    if ep.is_this:
        target_type: str | None = caller_class
    elif ep.object_name is not None and caller_class is not None:
        target_type = lookup._class_members.get((module, caller_class), {}).get(
            ep.object_name
        )
    else:
        target_type = None
    if not target_type:
        return None
    cls = lookup._resolve_class(target_type, module)
    if cls is None:
        return None
    return lookup._lookup_method(cls, ep.method, set())


def resolve_qt_edges(
    qt_connects: list[QtConnect],
    qt_emits: list[QtEndpoint],
    module: str,
    caller_class: str | None,
    caller_id: str,
    lookup: _Lookup,
) -> tuple[list[tuple[str, str, CallResolution]], int]:
    





    edges: list[tuple[str, str, CallResolution]] = []
    unresolved = 0
    for conn in qt_connects:
        sig_id = _resolve_endpoint(conn.signal, module, caller_class, lookup)
        slot_id = _resolve_endpoint(conn.slot, module, caller_class, lookup)
        if sig_id is not None and slot_id is not None:
            edges.append((sig_id, slot_id, CallResolution.QT_CONNECT))
        else:
            unresolved += 1
    for ep in qt_emits:
        sig_id = _resolve_endpoint(ep, module, caller_class, lookup)
        if sig_id is not None:
            edges.append((caller_id, sig_id, CallResolution.QT_EMIT))
        else:
            unresolved += 1
    return edges, unresolved
