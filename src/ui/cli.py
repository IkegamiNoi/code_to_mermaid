







from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .pipeline import PipelineError, RunConfig, format_summary, run

_DIAGRAM_CHOICES = "callgraph,module_deps,class_diagram,agg_callgraph / all"


def build_parser() -> argparse.ArgumentParser:
    
    parser = argparse.ArgumentParser(
        prog="code_to_mermaid",
        description="ソースコードを解析して mermaid / マインドマップ JSON を生成する。",
    )
    parser.add_argument("target_dir", help="解析対象フォルダ（ソースのルート）")
    parser.add_argument(
        "--lang",
        choices=("python", "cpp", "cpp_qt", "cpp_qml"),
        default="python",
        help="解析対象言語（既定: python）",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="ソース読込エンコーディング（既定: utf-8）",
    )
    parser.add_argument("-o", "--out", help="出力先フォルダ（既定: 対象直下 _diagrams/）")
    parser.add_argument("-n", "--name", help="出力ベース名（既定: 対象フォルダの末尾名）")
    parser.add_argument(
        "-d",
        "--diagrams",
        help=f"図種のカンマ区切り / all（既定: callgraph）。指定可: {_DIAGRAM_CHOICES}",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("mermaid", "json", "both"),
        default="mermaid",
        help="出力形式（既定: mermaid）",
    )
    parser.add_argument(
        "--include-tests",
        action="store_true",
        help="テスト除外を解除し、テストも解析対象に含める",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        metavar="GLOB",
        help="追加除外 glob（複数指定可）",
    )
    parser.add_argument(
        "--no-category",
        dest="category",
        action="store_false",
        help="カテゴリ（トップレベルパッケージ名）付与を無効化する",
    )
    parser.add_argument(
        "--direction",
        choices=("TD", "LR"),
        default="TD",
        help="流れ方向（既定: TD）",
    )
    parser.add_argument(
        "--collapsed",
        choices=("auto", "all", "none"),
        default="auto",
        help="折りたたみ初期状態（既定: auto）",
    )
    parser.add_argument(
        "--md",
        dest="md",
        action="store_true",
        help="mermaid を ```mermaid フェンス付き .md で出力する",
    )
    parser.add_argument(
        "--strip-prefix",
        action="store_true",
        help="全モジュール共通の先頭パッケージ名を省く",
    )
    return parser


def _parse_diagrams(value: str | None) -> tuple[str, ...]:
    
    if value is None:
        return ("callgraph",)
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _config_from_args(args: argparse.Namespace) -> RunConfig:
    
    return RunConfig(
        target_dir=Path(args.target_dir),
        out_dir=Path(args.out) if args.out else None,
        base_name=args.name,
        language=args.lang,
        encoding=args.encoding,
        diagrams=_parse_diagrams(args.diagrams),
        output_format=args.format,
        include_tests=args.include_tests,
        excludes=tuple(args.exclude or ()),
        category=args.category,
        direction=args.direction,
        collapsed=args.collapsed,
        markdown=args.md,
        strip_prefix=args.strip_prefix,
    )


def _ensure_utf8_stdout() -> None:
    





    try:
        sys.stdout.reconfigure(encoding="utf-8")                            
    except (AttributeError, ValueError, OSError):
        pass


def main(argv: Sequence[str] | None = None) -> int:
    
    _ensure_utf8_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    config = _config_from_args(args)
    try:
        result = run(config)
    except PipelineError as exc:
        print(f"エラー: {exc}", file=sys.stderr)
        return 1
    print(format_summary(result))
    return 0
