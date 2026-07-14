









from __future__ import annotations

import re
from dataclasses import dataclass

                                                          
_INCLUDE_RE = re.compile(r'^\s*#\s*include\s*(?:"([^"]*)"|<([^>]*)>)')

                                                 
_TOKEN_RE = re.compile(r"::|->|[A-Za-z_]\w*|\d+\.?\d*|[{}()<>;,:*&~=.\[\]]")


@dataclass(frozen=True)
class Token:
    

    text: str
    line: int


@dataclass(frozen=True)
class Include:
    

    target: str
    quoted: bool                                                  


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


def extract_includes(source: str) -> list[Include]:
    
    includes: list[Include] = []
    for line in source.splitlines():
        m = _INCLUDE_RE.match(line)
        if not m:
            continue
        if m.group(1) is not None:
            includes.append(Include(target=m.group(1), quoted=True))
        else:
            includes.append(Include(target=m.group(2), quoted=False))
    return includes


def strip_preprocessor_lines(cleaned: str) -> str:
    




    out_lines: list[str] = []
    continuation = False
    for line in cleaned.split("\n"):
        stripped = line.lstrip()
        if continuation:
                                              
            out_lines.append("")
            continuation = line.rstrip().endswith("\\")
            continue
        if stripped.startswith("#"):
            out_lines.append("")
            continuation = line.rstrip().endswith("\\")
            continue
        out_lines.append(line)
    return "\n".join(out_lines)


def tokenize(text: str) -> list[Token]:
    
                                  
    line_starts: list[int] = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            line_starts.append(idx + 1)

    tokens: list[Token] = []
    li = 0
    for m in _TOKEN_RE.finditer(text):
        start = m.start()
                                                
        while li + 1 < len(line_starts) and line_starts[li + 1] <= start:
            li += 1
        tokens.append(Token(text=m.group(0), line=li + 1))
    return tokens
