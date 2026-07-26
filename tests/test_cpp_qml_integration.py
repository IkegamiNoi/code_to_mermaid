

































from __future__ import annotations

import unittest
from pathlib import Path

from src.analyzer import analyze, available_languages
from src.analyzer.model import CallResolution
from src.export.json_writer import render_content, render_layout, render_structure
from src.export.mermaid_writer import render_mermaid
from src.graph.agg_callgraph import build_agg_callgraph
from src.graph.callgraph import build_callgraph
from src.graph.class_diagram import build_class_diagram
from src.graph.module_deps import build_module_deps
from src.graph.options import GraphOptions

_FIXTURES = Path(__file__).parent / "fixtures"
_SAMPLE = _FIXTURES / "cpp_qml_sample"
_GOLDEN = _FIXTURES / "cpp_qml_golden"
_SOURCE = "cpp_qml_sample"

_BUILDERS = {
    "callgraph": build_callgraph,
    "module_deps": build_module_deps,
    "class_diagram": build_class_diagram,
    "agg_callgraph": build_agg_callgraph,
}


def _callset(model) -> set[tuple[str, str, CallResolution]]:
    return {(e.caller, e.callee, e.resolution) for e in model.calls}


class IntegrationGoldenTest(unittest.TestCase):
    

    def test_all_diagrams_match_golden(self) -> None:
        model = analyze(_SAMPLE, language="cpp_qml")
        opts = GraphOptions()
        for name, build in _BUILDERS.items():
            graph = build(model, opts)
            with self.subTest(diagram=name):
                self._assert_bytes(
                    render_mermaid(graph, source=_SOURCE), _GOLDEN / f"{name}.mmd"
                )
                self._assert_bytes(render_content(graph), _GOLDEN / f"{name}.content.json")
                self._assert_bytes(
                    render_structure(graph), _GOLDEN / f"{name}.structure.json"
                )
                self._assert_bytes(render_layout(graph), _GOLDEN / f"{name}.layout.json")

    def test_determinism_two_runs(self) -> None:
        m1 = analyze(_SAMPLE, language="cpp_qml")
        m2 = analyze(_SAMPLE, language="cpp_qml")
        opts = GraphOptions()
        for name, build in _BUILDERS.items():
            with self.subTest(diagram=name):
                self.assertEqual(
                    render_mermaid(build(m1, opts), source=_SOURCE),
                    render_mermaid(build(m2, opts), source=_SOURCE),
                )

    def _assert_bytes(self, produced: str, golden_path: Path) -> None:
        expected = golden_path.read_text(encoding="utf-8")
        self.assertEqual(produced, expected, f"golden mismatch: {golden_path.name}")


class RegistrationTest(unittest.TestCase):
    def test_cpp_qml_registered(self) -> None:
        self.assertIn("cpp_qml", available_languages())


class QmlToCppLinkageTest(unittest.TestCase):
    

    def setUp(self) -> None:
        self.model = analyze(_SAMPLE, language="cpp_qml")
        self.graph = build_class_diagram(self.model, GraphOptions())
        self._edges = {(e.src, e.dst, e.type) for e in self.graph.edges}

    def _edge(self, src_cls: str, dst_cls: str, etype: str) -> tuple[str, str, str]:
                                                             
        return (f"cls::{src_cls}", f"cls::{dst_cls}", etype)

    def test_registered_element_root_inheritance(self) -> None:
                                                                                
        self.assertIn(
            self._edge("Dashboard.Dashboard", "backend.app.Backend", "inherits"),
            self._edges,
        )

    def test_named_element_child_composition(self) -> None:
                                                                                 
        self.assertIn(
            self._edge("Dashboard.Dashboard", "backend.app.Meter", "has"), self._edges
        )

    def test_register_type_function_root_inheritance(self) -> None:
                                                                                            
        self.assertIn(
            self._edge("EnginePanel.EnginePanel", "backend.app.Engine", "inherits"),
            self._edges,
        )

    def test_qml_to_qml_composition(self) -> None:
                                                               
        self.assertIn(
            self._edge("Dashboard.Dashboard", "StatusBar.StatusBar", "has"), self._edges
        )

    def test_type_reference_import_edge(self) -> None:
                                                                  
        pairs = {(e.from_module, e.to_module) for e in self.model.imports}
        self.assertIn(("Dashboard", "StatusBar"), pairs)


class QmlCallResolutionTest(unittest.TestCase):
    

    def setUp(self) -> None:
        self.model = analyze(_SAMPLE, language="cpp_qml")
        self.calls = _callset(self.model)

    def test_same_module_handler_to_function(self) -> None:
        self.assertIn(
            (
                "Dashboard.Dashboard.onRefreshed",
                "Dashboard.Dashboard.reload",
                CallResolution.SAME_MODULE,
            ),
            self.calls,
        )

    def test_qt_emit_signal_firing(self) -> None:
        self.assertIn(
            (
                "Dashboard.Dashboard.reload",
                "Dashboard.Dashboard.refreshed",
                CallResolution.QT_EMIT,
            ),
            self.calls,
        )

    def test_qml_handler_wiring(self) -> None:
        self.assertIn(
            (
                "Dashboard.Dashboard.refreshed",
                "Dashboard.Dashboard.onRefreshed",
                CallResolution.QML_HANDLER,
            ),
            self.calls,
        )

    def test_qml_id_ref(self) -> None:
        self.assertIn(
            (
                "Dashboard.Dashboard.reload",
                "StatusBar.StatusBar.update",
                CallResolution.QML_ID_REF,
            ),
            self.calls,
        )

    def test_unresolved_counted(self) -> None:
        self.assertGreaterEqual(self.model.unresolved_call_count, 1)


class CppQtLivenessTest(unittest.TestCase):
    

    def setUp(self) -> None:
        self.calls = _callset(analyze(_SAMPLE, language="cpp_qml"))

    def test_qt_emit_survives(self) -> None:
        self.assertIn(
            (
                "backend.app.Backend.refresh",
                "backend.app.Backend.dataReady",
                CallResolution.QT_EMIT,
            ),
            self.calls,
        )

    def test_qt_connect_survives(self) -> None:
        self.assertIn(
            (
                "backend.app.Backend.dataReady",
                "backend.app.Backend.onDataReady",
                CallResolution.QT_CONNECT,
            ),
            self.calls,
        )


if __name__ == "__main__":
    unittest.main()
