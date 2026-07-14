








from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from src.analyzer import UnknownLanguageError, analyze
from src.export.json_writer import write_json_bundle
from src.export.mermaid_writer import write_mermaid
from src.graph.agg_callgraph import build_agg_callgraph
from src.graph.callgraph import build_callgraph
from src.graph.class_diagram import build_class_diagram
from src.graph.model import FlowDirection, RelationGraph
from src.graph.module_deps import build_module_deps
from src.graph.options import CollapsedMode, GraphOptions

OutputFormat = Literal["mermaid", "json", "both"]

                                   
DIAGRAM_ORDER: tuple[str, ...] = (
    "callgraph",
    "module_deps",
    "class_diagram",
    "agg_callgraph",
)

                            
_BUILDERS: dict[str, Callable[[object, GraphOptions], RelationGraph]] = {
    "callgraph": build_callgraph,
    "module_deps": build_module_deps,
    "class_diagram": build_class_diagram,
    "agg_callgraph": build_agg_callgraph,
}


class PipelineError(Exception):
    pass


@dataclass(frozen=True)
class RunConfig:
    

    target_dir: Path
    out_dir: Path | None = None                                    
    base_name: str | None = None                         
    language: str = "python"                                      
    encoding: str = "utf-8"                               
    diagrams: tuple[str, ...] = ("callgraph",)
    output_format: OutputFormat = "mermaid"
    include_tests: bool = False
    excludes: tuple[str, ...] = ()
    category: bool = True
    direction: FlowDirection = "TD"
    collapsed: CollapsedMode = "auto"
    markdown: bool = False
    strip_prefix: bool = False


@dataclass(frozen=True)
class DiagramSummary:
    

    diagram_type: str
    node_count: int
    edge_count: int


@dataclass
class RunResult:
    

    target_dir: Path
    out_dir: Path
    base_name: str
    file_count: int                                                
    skipped_files: list[str] = field(default_factory=list)
    module_count: int = 0
    class_count: int = 0
    function_count: int = 0
    unresolved_call_count: int = 0
    self_recursive_call_count: int = 0
    diagrams: list[DiagramSummary] = field(default_factory=list)
    output_paths: list[Path] = field(default_factory=list)


def resolve_out_dir(config: RunConfig) -> Path:
    
    if config.out_dir is not None:
        return Path(config.out_dir)
    return Path(config.target_dir) / "_diagrams"


def resolve_base_name(config: RunConfig) -> str:
    
    if config.base_name:
        return config.base_name
    target = Path(config.target_dir)
    return target.name or target.resolve().name


def normalize_diagrams(diagrams: Sequence[str]) -> list[str]:
    
    if not diagrams:
        raise PipelineError("図種が 1 つも指定されていません。")
    if "all" in diagrams:
        return list(DIAGRAM_ORDER)
    unknown = [d for d in diagrams if d not in _BUILDERS]
    if unknown:
        raise PipelineError(f"未知の図種: {', '.join(unknown)}")
    selected = set(diagrams)
    return [d for d in DIAGRAM_ORDER if d in selected]


def run(config: RunConfig) -> RunResult:
    



    target = Path(config.target_dir)
    if not target.exists():
        raise PipelineError(f"解析対象フォルダが存在しません: {target}")
    if not target.is_dir():
        raise PipelineError(f"解析対象がフォルダではありません: {target}")

    diagrams = normalize_diagrams(config.diagrams)

    try:
        model = analyze(
            target,
            language=config.language,
            encoding=config.encoding,
            exclude_tests=not config.include_tests,
            extra_excludes=config.excludes,
            strip_prefix=config.strip_prefix,
        )
    except UnknownLanguageError as exc:
        raise PipelineError(str(exc)) from exc

    file_count = len(model.modules) + len(model.skipped_files)
    if file_count == 0:
        raise PipelineError(f"対象ソースファイルが見つかりません: {target}")

    options = GraphOptions(
        flow_direction=config.direction,
        category_enabled=config.category,
        collapsed_mode=config.collapsed,
    )
    out_dir = resolve_out_dir(config)
    base = resolve_base_name(config)
    source = target.resolve().name                          

    diagram_summaries: list[DiagramSummary] = []
    output_paths: list[Path] = []
    try:
        for name in diagrams:
            graph = _BUILDERS[name](model, options)
            diagram_summaries.append(
                DiagramSummary(
                    diagram_type=name,
                    node_count=len(graph.nodes),
                    edge_count=len(graph.edges),
                )
            )
            output_paths.extend(_export(graph, config, out_dir, base, source))
    except OSError as exc:
        raise PipelineError(f"出力に失敗しました: {exc}") from exc

    return RunResult(
        target_dir=target,
        out_dir=out_dir,
        base_name=base,
        file_count=file_count,
        skipped_files=list(model.skipped_files),
        module_count=len(model.modules),
        class_count=len(model.classes),
        function_count=len(model.functions),
        unresolved_call_count=model.unresolved_call_count,
        self_recursive_call_count=model.self_recursive_call_count,
        diagrams=diagram_summaries,
        output_paths=output_paths,
    )


def _export(
    graph: RelationGraph,
    config: RunConfig,
    out_dir: Path,
    base: str,
    source: str,
) -> list[Path]:
    
    paths: list[Path] = []
    if config.output_format in ("mermaid", "both"):
        paths.append(
            write_mermaid(
                graph, out_dir, base, source=source, wrap_markdown=config.markdown
            )
        )
    if config.output_format in ("json", "both"):
        paths.append(write_json_bundle(graph, out_dir, base))
    return paths


def format_summary(result: RunResult) -> str:
    
    lines: list[str] = []
    lines.append(f"解析対象   : {result.target_dir}")
    lines.append(f"出力先     : {result.out_dir}")
    lines.append(f"ベース名   : {result.base_name}")
    lines.append(f"対象ファイル数       : {result.file_count}")
    lines.append(f"スキップ(構文エラー) : {len(result.skipped_files)}")
    for path in result.skipped_files:
        lines.append(f"    - {path}")
    lines.append(f"モジュール数 : {result.module_count}")
    lines.append(f"クラス数     : {result.class_count}")
    lines.append(f"関数数       : {result.function_count}")
    lines.append(f"未解決呼び出し件数 : {result.unresolved_call_count}")
    lines.append(f"自己再帰呼び出し件数 : {result.self_recursive_call_count}")
    lines.append("図種:")
    for diagram in result.diagrams:
        lines.append(
            f"    - {diagram.diagram_type}: "
            f"ノード {diagram.node_count} / エッジ {diagram.edge_count}"
        )
    lines.append("出力ファイル:")
    for path in result.output_paths:
        lines.append(f"    - {path}")
    return "\n".join(lines)
