









from __future__ import annotations

import re
from dataclasses import dataclass

                                                  
                                     
_IMPORT_STRING_RE = re.compile(r'^\s*import\s+"([^"]*)"')
_IMPORT_URI_RE = re.compile(r"^\s*import\s+([A-Za-z_][\w.]*)")

                                               
_TOKEN_RE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*|[{}\[\]():;,]")

                                            
_QML_IMPORT_SUFFIX = ".qml"


@dataclass(frozen=True)
class QmlToken:
    

    text: str
    line: int


@dataclass(frozen=True)
class QmlImport:
    

    kind: str                                                  
    target: str                                            


def strip_comments_and_literals(source: str) -> str:
    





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
                continue
            if ch == "/" and nxt == "*":
                state = "block_comment"
                out.append("  ")
                i += 2
                continue
            if ch == '"':
                state = "string"
                out.append(" ")
                i += 1
                continue
            if ch == "'":
                state = "char"
                out.append(" ")
                i += 1
                continue
            out.append(ch)
            i += 1
            continue
        if state == "line_comment":
            if ch == "\n":
                state = "code"
                out.append("\n")
            else:
                out.append(" ")
            i += 1
            continue
        if state == "block_comment":
            if ch == "*" and nxt == "/":
                state = "code"
                out.append("  ")
                i += 2
                continue
            out.append("\n" if ch == "\n" else " ")
            i += 1
            continue
                                               
        if ch == "\\":
            out.append("  " if nxt else " ")
            i += 2
            continue
        if (state == "string" and ch == '"') or (state == "char" and ch == "'"):
            state = "code"
            out.append(" ")
            i += 1
            continue
        out.append("\n" if ch == "\n" else " ")
        i += 1
    return "".join(out)


def extract_imports(source: str) -> list[QmlImport]:
    
    imports: list[QmlImport] = []
    for line in source.splitlines():
        m = _IMPORT_STRING_RE.match(line)
        if m is not None:
            target = m.group(1)
            kind = "file" if target.endswith(_QML_IMPORT_SUFFIX) else "dir"
            imports.append(QmlImport(kind=kind, target=target))
            continue
        m = _IMPORT_URI_RE.match(line)
        if m is not None:
            imports.append(QmlImport(kind="uri", target=m.group(1)))
    return imports


def tokenize(text: str) -> list[QmlToken]:
    




    line_starts: list[int] = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            line_starts.append(idx + 1)

    tokens: list[QmlToken] = []
    li = 0
    for m in _TOKEN_RE.finditer(text):
        start = m.start()
        while li + 1 < len(line_starts) and line_starts[li + 1] <= start:
            li += 1
        tokens.append(QmlToken(text=m.group(0), line=li + 1))
    return tokens
