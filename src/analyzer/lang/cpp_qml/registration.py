





























from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ..cpp.lexer import (
    Token,
    strip_comments_and_literals,
    strip_preprocessor_lines,
    tokenize,
)

                                         
                       
                                                               
_REGISTER_RE = re.compile(
    r"qmlRegister(?:Uncreatable|Singleton)?Type\s*<([^>]*)>\s*\(([^)]*)\)",
    re.DOTALL,
)
                                                          
_ARG_STRING_RE = re.compile(r'"([^"]*)"')

             
_QML_ELEMENT = "QML_ELEMENT"
_QML_NAMED_ELEMENT = "QML_NAMED_ELEMENT"


@dataclass(frozen=True)
class QmlRegistration:
    

    qml_name: str
    cpp_class: str


def _strip_comments_keep_literals(source: str) -> str:
    





    out: list[str] = []
    i = 0
    n = len(source)
    state = "code"                                                       
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if state == "code":
            if ch == "/" and nxt == "/":
                state = "line_comment"
                out.append("  ")
                i += 2
            elif ch == "/" and nxt == "*":
                state = "block_comment"
                out.append("  ")
                i += 2
            else:
                if ch == '"':
                    state = "string"
                elif ch == "'":
                    state = "char"
                out.append(ch)
                i += 1
        elif state == "line_comment":
            if ch == "\n":
                state = "code"
                out.append("\n")
            else:
                out.append(" ")
            i += 1
        elif state == "block_comment":
            if ch == "*" and nxt == "/":
                state = "code"
                out.append("  ")
                i += 2
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
        else:                                                 
            out.append(ch)
            if ch == "\\" and nxt:
                out.append(nxt)
                i += 2
            else:
                if (state == "string" and ch == '"') or (state == "char" and ch == "'"):
                    state = "code"
                i += 1
    return "".join(out)


def _qualified_type_name(template_arg: str) -> str | None:
    





    first = template_arg.split(",", 1)[0].strip()
    if not first:
        return None
    qual = "".join(first.split()).replace("::", ".").strip(".")
    return qual or None


def _extract_function_registrations(source: str) -> list[QmlRegistration]:
    




    text = _strip_comments_keep_literals(source)
    regs: list[QmlRegistration] = []
    for m in _REGISTER_RE.finditer(text):
        cpp_class = _qualified_type_name(m.group(1))
        if cpp_class is None:
            continue
        strings = _ARG_STRING_RE.findall(m.group(2))
        if len(strings) < 2:
            continue                                                
        qml_name = strings[1]
        if qml_name:
            regs.append(QmlRegistration(qml_name=qml_name, cpp_class=cpp_class))
    return regs


def _is_ident_token(text: str) -> bool:
    head = text[:1]
    return head.isalpha() or head == "_"


def _innermost_class(frames: Sequence[tuple[str, str]]) -> str | None:
    
    for kind, name in reversed(frames):
        if kind == "class":
            return name
    return None


def _enclosing_qualname(frames: Sequence[tuple[str, str]]) -> str:
    



    return ".".join(name for kind, name in frames if name)


def _named_element_arg(tokens: list[Token], idx: int) -> str | None:
    
    if idx + 2 >= len(tokens) or tokens[idx + 1].text != "(":
        return None
    name = tokens[idx + 2].text
    return name if _is_ident_token(name) else None


def _extract_macro_registrations(source: str) -> list[QmlRegistration]:
    





    cleaned = strip_preprocessor_lines(strip_comments_and_literals(source))
    tokens = tokenize(cleaned)
    regs: list[QmlRegistration] = []
    frames: list[tuple[str, str]] = []                                                 
    pending_kind: str | None = None                             
    collecting = False                                                  
    pending_parts: list[str] = []                                                
    for idx, tok in enumerate(tokens):
        t = tok.text
        if t == "namespace":
            pending_kind, collecting, pending_parts = "namespace", True, []
        elif t in ("class", "struct"):
            pending_kind, collecting, pending_parts = "class", True, []
        elif t == "{":
            if pending_kind == "namespace":
                frames.append(("namespace", ".".join(pending_parts)))
            elif pending_kind == "class":
                frames.append(("class", pending_parts[-1] if pending_parts else ""))
            else:
                frames.append(("other", ""))
            pending_kind, collecting, pending_parts = None, False, []
        elif t == "}":
            if frames:
                frames.pop()
        elif t == ";":                                                   
            pending_kind, collecting, pending_parts = None, False, []
        elif collecting:
            if t == ":":                                         
                collecting = False
            elif _is_ident_token(t):
                pending_parts.append(t)
        elif t == _QML_ELEMENT:
            cls = _innermost_class(frames)
            if cls is not None:
                regs.append(
                    QmlRegistration(qml_name=cls, cpp_class=_enclosing_qualname(frames))
                )
        elif t == _QML_NAMED_ELEMENT:
            cls = _innermost_class(frames)
            name = _named_element_arg(tokens, idx)
            if cls is not None and name is not None:
                regs.append(
                    QmlRegistration(qml_name=name, cpp_class=_enclosing_qualname(frames))
                )
    return regs


def _read_source(path: Path, encoding: str) -> str | None:
    try:
        return Path(path).read_text(encoding=encoding)
    except (OSError, UnicodeDecodeError):
        return None                                         


def extract_registrations(
    root: Path,
    files: Sequence[Path],
    *,
    encoding: str = "utf-8",
) -> dict[str, str]:
    





    regs: list[QmlRegistration] = []
    for path in files:
        source = _read_source(path, encoding)
        if source is None:
            continue
        regs.extend(_extract_function_registrations(source))
        regs.extend(_extract_macro_registrations(source))

    result: dict[str, str] = {}
    for reg in sorted(set(regs), key=lambda r: (r.qml_name, r.cpp_class)):
        result.setdefault(reg.qml_name, reg.cpp_class)
    return result


__all__ = ["QmlRegistration", "extract_registrations"]
