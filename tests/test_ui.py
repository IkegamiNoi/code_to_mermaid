










from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from src.analyzer import analyze
from src.export.json_writer import render_content, render_layout, render_structure
from src.export.mermaid_writer import render_mermaid
from src.graph.agg_callgraph import build_agg_callgraph
from src.graph.callgraph import build_callgraph
from src.graph.class_diagram import build_class_diagram
from src.graph.module_deps import build_module_deps
from src.graph.options import GraphOptions
from src.ui import cli, settings
from src.ui.pipeline import (
    DIAGRAM_ORDER,
    PipelineError,
    RunConfig,
    normalize_diagrams,
    resolve_base_name,
    resolve_out_dir,
    run,
)

_FIXTURES = Path(__file__).parent / "fixtures"
_SAMPLE = _FIXTURES / "sample_project"
_GOLDEN = _FIXTURES / "golden"
_SOURCE = "sample_project"

_BUILDERS = {
    "callgraph": build_callgraph,
    "module_deps": build_module_deps,
    "class_diagram": build_class_diagram,
    "agg_callgraph": build_agg_callgraph,
}


class IntegrationGoldenTest(unittest.TestCase):
    

    def test_all_diagrams_match_golden(self) -> None:
        model = analyze(_SAMPLE)
        opts = GraphOptions()
        for name, build in _BUILDERS.items():
            graph = build(model, opts)
            with self.subTest(diagram=name):
                self._assert_bytes(
                    render_mermaid(graph, source=_SOURCE), _GOLDEN / f"{name}.mmd"
                )
                self._assert_bytes(
                    render_content(graph), _GOLDEN / f"{name}.content.json"
                )
                self._assert_bytes(
                    render_structure(graph), _GOLDEN / f"{name}.structure.json"
                )
                self._assert_bytes(
                    render_layout(graph), _GOLDEN / f"{name}.layout.json"
                )

    def test_analysis_summary_values(self) -> None:
        model = analyze(_SAMPLE)
        self.assertEqual([m.name for m in model.modules], [
            "app", "pkg", "pkg.dogs", "pkg.models", "pkg.services", "pkg.utils",
        ])
        self.assertEqual(len(model.skipped_files), 1)             
        self.assertEqual(len(model.classes), 4)
        self.assertEqual(model.unresolved_call_count, 0)
        self.assertEqual(model.self_recursive_call_count, 1)             

    def _assert_bytes(self, produced: str, golden_path: Path) -> None:
        expected = golden_path.read_text(encoding="utf-8")
        self.assertEqual(produced, expected, f"golden mismatch: {golden_path.name}")


class PipelineTest(unittest.TestCase):
    def test_normalize_diagrams_all(self) -> None:
        self.assertEqual(normalize_diagrams(["all"]), list(DIAGRAM_ORDER))

    def test_normalize_diagrams_orders_and_dedupes(self) -> None:
        result = normalize_diagrams(["class_diagram", "callgraph", "callgraph"])
        self.assertEqual(result, ["callgraph", "class_diagram"])

    def test_normalize_diagrams_unknown(self) -> None:
        with self.assertRaises(PipelineError):
            normalize_diagrams(["bogus"])

    def test_normalize_diagrams_empty(self) -> None:
        with self.assertRaises(PipelineError):
            normalize_diagrams([])

    def test_resolve_defaults(self) -> None:
        config = RunConfig(target_dir=Path("some/proj"))
        self.assertEqual(resolve_out_dir(config), Path("some/proj") / "_diagrams")
        self.assertEqual(resolve_base_name(config), "proj")

    def test_run_missing_target(self) -> None:
        with self.assertRaises(PipelineError):
            run(RunConfig(target_dir=_FIXTURES / "does_not_exist"))

    def test_run_zero_py(self) -> None:
        empty = _FIXTURES / "sample_project" / "tests"                      
        with self.assertRaises(PipelineError):
            run(RunConfig(target_dir=empty))

    def test_run_writes_selected_formats(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = run(
                RunConfig(
                    target_dir=_SAMPLE,
                    out_dir=out,
                    diagrams=("all",),
                    output_format="both",
                )
            )
            self.assertEqual(len(result.diagrams), 4)
                                                     
            self.assertEqual(len(result.output_paths), 8)
            self.assertTrue((out / "sample_project_callgraph.mmd").is_file())
            self.assertTrue(
                (out / "sample_project_callgraph" / "content.json").is_file()
            )


class LanguageEncodingTest(unittest.TestCase):
    

    def test_runconfig_defaults(self) -> None:
        config = RunConfig(target_dir=Path("x"))
        self.assertEqual(config.language, "python")
        self.assertEqual(config.encoding, "utf-8")

    def test_run_passes_language_and_encoding_to_analyze(self) -> None:
        import src.ui.pipeline as pipeline

        captured: dict[str, object] = {}
        real_analyze = pipeline.analyze

        def fake_analyze(root, **kwargs):                                
            captured.update(kwargs)
            return real_analyze(root, **kwargs)

        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(pipeline, "analyze", fake_analyze):
                run(
                    RunConfig(
                        target_dir=_SAMPLE,
                        out_dir=Path(tmp),
                        language="python",
                        encoding="cp932",
                    )
                )
        self.assertEqual(captured["language"], "python")
        self.assertEqual(captured["encoding"], "cp932")

    def test_run_cpp_fixture_via_pipeline(self) -> None:
        import tempfile

        cpp_sample = _FIXTURES / "cpp_sample"
        with tempfile.TemporaryDirectory() as tmp:
            result = run(
                RunConfig(target_dir=cpp_sample, out_dir=Path(tmp), language="cpp")
            )
        self.assertGreater(result.file_count, 0)

    def test_run_unknown_language_raises_pipeline_error(self) -> None:
        with self.assertRaises(PipelineError):
            run(RunConfig(target_dir=_SAMPLE, language="bogus"))

    def test_settings_missing_keys_fall_back_to_defaults(self) -> None:
        saved: dict[str, object] = {"target_dir": "x"}
        self.assertEqual(saved.get("language", "python"), "python")
        self.assertEqual(saved.get("encoding", "utf-8"), "utf-8")


class CliTest(unittest.TestCase):
    def test_cli_lang_and_encoding_propagate(self) -> None:
        import src.ui.pipeline as pipeline

        captured: dict[str, object] = {}
        real_analyze = pipeline.analyze

        def fake_analyze(root, **kwargs):                                
            captured.update(kwargs)
            return real_analyze(root, **kwargs)

        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(pipeline, "analyze", fake_analyze):
                code = cli.main(
                    [str(_SAMPLE), "-o", tmp, "--encoding", "cp932"]
                )
        self.assertEqual(code, 0)
        self.assertEqual(captured["language"], "python")
        self.assertEqual(captured["encoding"], "cp932")

    def test_cli_success(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(
                    [str(_SAMPLE), "-o", str(out), "-d", "all", "-f", "both"]
                )
            self.assertEqual(code, 0)
            summary = buf.getvalue()
            self.assertIn("対象ファイル数", summary)
            self.assertIn("callgraph", summary)
            self.assertIn("スキップ(構文エラー) : 1", summary)
            self.assertTrue((out / "sample_project_module_deps.mmd").is_file())

    def test_cli_missing_target(self) -> None:
        code = cli.main([str(_FIXTURES / "does_not_exist")])
        self.assertEqual(code, 1)

    def test_cli_default_diagrams_mermaid_only(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            code = cli.main([str(_SAMPLE), "-o", str(out)])
            self.assertEqual(code, 0)
            self.assertTrue((out / "sample_project_callgraph.mmd").is_file())
                                                           
            self.assertFalse((out / "sample_project_callgraph").exists())
            self.assertFalse((out / "sample_project_module_deps.mmd").exists())


class SettingsTest(unittest.TestCase):
    def test_round_trip(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "settings.json"
            values = {"target_dir": "x", "diagrams": ["callgraph"], "category": True}
            settings.save_settings(values, path)
            self.assertEqual(settings.load_settings(path), values)

    def test_load_missing_returns_empty(self) -> None:
        self.assertEqual(
            settings.load_settings(Path("/no/such/settings.json")), {}
        )

    def test_load_corrupt_returns_empty(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text("{not valid json", encoding="utf-8")
            self.assertEqual(settings.load_settings(path), {})

    def test_load_non_dict_returns_empty(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
            self.assertEqual(settings.load_settings(path), {})


if __name__ == "__main__":
    unittest.main()
