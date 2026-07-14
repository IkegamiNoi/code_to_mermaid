







from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.analyzer import analyze, available_languages
from src.analyzer.lang.cpp import CPP_QT_ADAPTER
from src.analyzer.model import CallResolution
from src.export.json_writer import render_content, render_layout, render_structure
from src.export.mermaid_writer import render_mermaid
from src.graph.agg_callgraph import build_agg_callgraph
from src.graph.callgraph import build_callgraph
from src.graph.class_diagram import build_class_diagram
from src.graph.module_deps import build_module_deps
from src.graph.options import GraphOptions

_FIXTURES = Path(__file__).parent / "fixtures"
_SAMPLE = _FIXTURES / "cpp_qt_sample"
_GOLDEN = _FIXTURES / "cpp_qt_golden"
_SOURCE = "cpp_qt_sample"

_BUILDERS = {
    "callgraph": build_callgraph,
    "module_deps": build_module_deps,
    "class_diagram": build_class_diagram,
    "agg_callgraph": build_agg_callgraph,
}


def _write_project(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _callset(model) -> set[tuple[str, str, CallResolution]]:
    return {(e.caller, e.callee, e.resolution) for e in model.calls}


class IntegrationGoldenTest(unittest.TestCase):
    

    def test_all_diagrams_match_golden(self) -> None:
        model = analyze(_SAMPLE, language="cpp_qt")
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
        m1 = analyze(_SAMPLE, language="cpp_qt")
        m2 = analyze(_SAMPLE, language="cpp_qt")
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
    def test_cpp_qt_registered(self) -> None:
        self.assertIn("cpp_qt", available_languages())
        self.assertEqual(CPP_QT_ADAPTER.language_id, "cpp_qt")
        self.assertEqual(CPP_QT_ADAPTER.display_name, "C++ & Qt")


class ConnectTest(unittest.TestCase):
    def test_new_syntax_signal_to_slot(self) -> None:
        calls = _callset(analyze(_SAMPLE, language="cpp_qt"))
        self.assertIn(
            (
                "button.ui.Button.clicked",
                "widget.ui.Widget.onClicked",
                CallResolution.QT_CONNECT,
            ),
            calls,
        )

    def test_old_syntax_signal_slot_macro(self) -> None:
        calls = _callset(analyze(_SAMPLE, language="cpp_qt"))
                                                                   
        self.assertIn(
            (
                "button.ui.Button.pressed",
                "widget.ui.Widget.onPressed",
                CallResolution.QT_CONNECT,
            ),
            calls,
        )

    def test_lambda_connect_unresolved(self) -> None:
        model = analyze(_SAMPLE, language="cpp_qt")
                                                   
        self.assertEqual(model.unresolved_call_count, 1)
        connects = [e for e in model.calls if e.resolution is CallResolution.QT_CONNECT]
        self.assertEqual(len(connects), 2)


class EmitTest(unittest.TestCase):
    def test_emit_caller_to_signal(self) -> None:
        calls = _callset(analyze(_SAMPLE, language="cpp_qt"))
        self.assertIn(
            (
                "button.ui.Button.press",
                "button.ui.Button.clicked",
                CallResolution.QT_EMIT,
            ),
            calls,
        )


class SignalSlotExtractionTest(unittest.TestCase):
    def test_declaration_only_signal_captured(self) -> None:
        model = analyze(_SAMPLE, language="cpp_qt")
        names = {f"{f.module}.{f.qualname}" for f in model.functions}
                                                            
        self.assertIn("button.ui.Button.clicked", names)
        self.assertIn("button.ui.Button.pressed", names)
        self.assertIn("widget.ui.Widget.onClicked", names)


class ProfileSeparationTest(unittest.TestCase):
    

    def test_cpp_has_no_qt_edges(self) -> None:
        model = analyze(_SAMPLE, language="cpp")
        qt = [
            e
            for e in model.calls
            if e.resolution in (CallResolution.QT_CONNECT, CallResolution.QT_EMIT)
        ]
        self.assertEqual(qt, [])

    def test_inline_sample_separation(self) -> None:
        src = {
            "obj.h": (
                "namespace n {\n"
                "class Emitter {\n"
                "    Q_OBJECT\n"
                "signals:\n"
                "    void ping();\n"
                "public:\n"
                "    void fire();\n"
                "};\n"
                "class Receiver {\n"
                "public slots:\n"
                "    void onPing();\n"
                "};\n"
                "}\n"
            ),
            "obj.cpp": (
                '#include "obj.h"\n'
                "namespace n {\n"
                "void Emitter::fire() { emit ping(); }\n"
                "void wire(Emitter* e, Receiver* r) {\n"
                "    connect(e, &Emitter::ping, r, &Receiver::onPing);\n"
                "}\n"
                "}\n"
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_project(root, src)
            qt_model = analyze(root, language="cpp_qt")
            qt_calls = _callset(qt_model)
            self.assertIn(
                ("obj.n.Emitter.fire", "obj.n.Emitter.ping", CallResolution.QT_EMIT),
                qt_calls,
            )
            self.assertIn(
                (
                    "obj.n.Emitter.ping",
                    "obj.n.Receiver.onPing",
                    CallResolution.QT_CONNECT,
                ),
                qt_calls,
            )
                                          
            cpp_calls = _callset(analyze(root, language="cpp"))
            self.assertFalse(
                {c for c in cpp_calls if c[2] in (CallResolution.QT_CONNECT, CallResolution.QT_EMIT)}
            )


if __name__ == "__main__":
    unittest.main()
