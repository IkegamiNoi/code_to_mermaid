










from __future__ import annotations

from dataclasses import dataclass

from .lexer import QmlToken

                      
_PUNCT: frozenset[str] = frozenset({"{", "}", "[", "]", "(", ")", ":", ";", ","})

                                               
_CALL_EXCLUDE: frozenset[str] = frozenset(
    {
        "if", "for", "while", "switch", "catch", "return", "function",
        "else", "do", "with",
    }
)


@dataclass(frozen=True)
class QmlCall:
    

    name: str                                                         
    receiver: str | None                                                    
    method: str                                                      
    lineno: int                             


@dataclass(frozen=True)
class QmlFunction:
    

    kind: str                                                           
    name: str                                                            
    lineno: int                           
    calls: tuple[QmlCall, ...]                                    


@dataclass(frozen=True)
class QmlComponent:
    

    root_type: str | None                                         
    root_lineno: int                                    
    child_types: tuple[str, ...]                               
    functions: tuple[QmlFunction, ...] = ()                                         
    id_types: tuple[tuple[str, str], ...] = ()                                       


class _Frame:
    

    __slots__ = ("kind", "type_name", "role")

    def __init__(self, kind: str, type_name: str | None, role: str | None) -> None:
        self.kind = kind                                 
        self.type_name = type_name                       
        self.role = role                                                  


def _is_element_open(tokens: list[QmlToken], brace_idx: int) -> str | None:
    





    if brace_idx == 0:
        return None
    prev = tokens[brace_idx - 1].text
    if prev in _PUNCT:
        return None
    last = prev.rsplit(".", 1)[-1]
    if not last[:1].isupper():
        return None
    return last


def _is_ident(text: str) -> bool:
    
    head = text[:1]
    return head.isalpha() or head == "_"


def _is_handler_name(text: str) -> bool:
    
    return len(text) > 2 and text.startswith("on") and text[2].isupper()


class _ComponentParser:
    

    def __init__(self, tokens: list[QmlToken]) -> None:
        self._tokens = tokens
        self.root_type: str | None = None
        self.root_lineno = 1
        self.child_types: list[str] = []
        self._seen_children: set[str] = set()
        self.functions: list[QmlFunction] = []
        self._func_index: dict[str, int] = {}
        self.id_types: list[tuple[str, str]] = []
        self._seen_ids: set[str] = set()

        self._frames: list[_Frame] = []
        self._element_frames: list[_Frame] = []
        self._root_frame: _Frame | None = None
                               
        self._expect_body: dict | None = None
        self._cur: dict | None = None
        self._cur_depth = 0

    def parse(self) -> QmlComponent:
        for idx, tok in enumerate(self._tokens):
            text = tok.text
            if text == "{":
                self._open_brace(idx)
            elif text == "}":
                self._close_brace()
            else:
                self._on_other(idx, tok)
        return QmlComponent(
            root_type=self.root_type,
            root_lineno=self.root_lineno,
            child_types=tuple(self.child_types),
            functions=tuple(self.functions),
            id_types=tuple(self.id_types),
        )

    def _open_brace(self, idx: int) -> None:
        type_name = _is_element_open(self._tokens, idx)
        if type_name is not None:
            self._open_element(idx, type_name)
            return
                                             
        self._frames.append(_Frame("block", None, None))
        if self._expect_body is not None:
            self._cur = {**self._expect_body, "calls": []}
            self._cur_depth = len(self._frames)
            self._expect_body = None

    def _open_element(self, idx: int, type_name: str) -> None:
        parent = self._element_frames[-1] if self._element_frames else None
        if self._root_frame is None and parent is None:
            frame = _Frame("element", type_name, "root")
            self._root_frame = frame
            self.root_type = type_name
            self.root_lineno = self._tokens[idx - 1].line
        else:
            frame = _Frame("element", type_name, "other")
            if (
                parent is not None
                and parent.role == "root"
                and type_name not in self._seen_children
            ):
                self._seen_children.add(type_name)
                self.child_types.append(type_name)
        self._frames.append(frame)
        self._element_frames.append(frame)

    def _close_brace(self) -> None:
        if not self._frames:
            return
        frame = self._frames.pop()
        if frame.kind == "element" and self._element_frames:
            self._element_frames.pop()
        if self._cur is not None and len(self._frames) < self._cur_depth:
            self._add_function(
                QmlFunction(
                    kind=self._cur["kind"],
                    name=self._cur["name"],
                    lineno=self._cur["lineno"],
                    calls=tuple(self._cur["calls"]),
                )
            )
            self._cur = None

    def _on_other(self, idx: int, tok: QmlToken) -> None:
        text = tok.text
        nxt = self._tokens[idx + 1].text if idx + 1 < len(self._tokens) else ""
                                  
        if self._cur is not None:
            if nxt == "(" and _is_ident(text) and text not in _CALL_EXCLUDE:
                self._add_call(text, tok.line)
            return
                         
        if text == "id" and nxt == ":" and self._frames and self._frames[-1].kind == "element":
            self._record_id(idx)
            return
                                                
        if not (self._frames and self._frames[-1] is self._root_frame):
            return
        self._detect_declaration(idx, text, nxt)

    def _detect_declaration(self, idx: int, text: str, nxt: str) -> None:
        if text == "function":
            name = self._tokens[idx + 1].text if idx + 1 < len(self._tokens) else ""
            if _is_ident(name):
                self._expect_body = {
                    "kind": "function",
                    "name": name,
                    "lineno": self._tokens[idx].line,
                }
        elif text == "signal":
            name = self._tokens[idx + 1].text if idx + 1 < len(self._tokens) else ""
            if _is_ident(name):
                self._add_function(
                    QmlFunction(
                        kind="signal", name=name, lineno=self._tokens[idx].line, calls=()
                    )
                )
        elif _is_handler_name(text) and nxt == ":":
            after = self._tokens[idx + 2].text if idx + 2 < len(self._tokens) else ""
            if after == "{":
                                                          
                self._expect_body = {
                    "kind": "handler",
                    "name": text,
                    "lineno": self._tokens[idx].line,
                }

    def _record_id(self, idx: int) -> None:
        name = self._tokens[idx + 2].text if idx + 2 < len(self._tokens) else ""
        if not _is_ident(name) or name in self._seen_ids:
            return
        elem_type = self._frames[-1].type_name
        if elem_type is None:
            return
        self._seen_ids.add(name)
        self.id_types.append((name, elem_type))

    def _add_call(self, text: str, lineno: int) -> None:
        segs = text.split(".")
        if len(segs) == 2:
            receiver: str | None = segs[0]
            method = segs[1]
        else:
            receiver = None
            method = segs[-1]
        self._cur["calls"].append(
            QmlCall(name=text, receiver=receiver, method=method, lineno=lineno)
        )

    def _add_function(self, func: QmlFunction) -> None:
        existing_idx = self._func_index.get(func.name)
        if existing_idx is None:
            self._func_index[func.name] = len(self.functions)
            self.functions.append(func)
        elif func.kind == "function" and self.functions[existing_idx].kind != "function":
                                                              
            self.functions[existing_idx] = func
                                             


def parse_component(tokens: list[QmlToken]) -> QmlComponent:
    





    return _ComponentParser(tokens).parse()
