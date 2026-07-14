







import tempfile
import unittest
from pathlib import Path

from src.export.json_writer import (
    render_content,
    render_layout,
    render_structure,
    write_json_bundle,
)
from src.export.mermaid_writer import render_mermaid, write_mermaid
from src.graph.model import GraphEdge, GraphNode, RelationGraph


def _structure_graph() -> RelationGraph:
    
    return RelationGraph(
        diagram_type="class_diagram",
        flow_direction="TD",
        nodes=[
            GraphNode(id="mod::m", label="m", kind="container", parent=None, collapsed=True),
            GraphNode(id="cls::m.A", label="A", kind="container", parent="mod::m"),         
            GraphNode(id="cls::m.B", label="B", kind="ordinary", parent="mod::m"),
            GraphNode(id="cls::m.C", label="C", kind="ordinary", parent="mod::m"),
            GraphNode(id="9top", label="top", kind="ordinary", parent=None),        
            GraphNode(id="x.y", label="y", kind="ordinary", parent=None),
            GraphNode(id="x-y", label="y2", kind="ordinary", parent=None),           
        ],
        edges=[
            GraphEdge(src="cls::m.B", dst="cls::m.A", type="inherits"),
            GraphEdge(src="cls::m.B", dst="cls::m.C", type="has"),
        ],
    )


def _agg_graph() -> RelationGraph:
    
    return RelationGraph(
        diagram_type="agg_callgraph",
        flow_direction="LR",
        nodes=[
            GraphNode(id="mod::a", label="a", kind="ordinary", category="a"),
            GraphNode(id="mod::b", label="b", kind="ordinary", category="b"),
        ],
        edges=[GraphEdge(src="mod::b", dst="mod::a", type="calls", weight=2)],
    )


def _dedup_graph() -> RelationGraph:
    




    return RelationGraph(
        diagram_type="callgraph",
        flow_direction="TD",
        nodes=[
            GraphNode(id="m.a", label="a", kind="ordinary"),
            GraphNode(id="m.b", label="b", kind="ordinary"),
        ],
        edges=[
            GraphEdge(src="m.a", dst="m.a", type="calls"),               
            GraphEdge(src="m.a", dst="m.b", type="calls"),       
            GraphEdge(src="m.a", dst="m.b", type="calls"),            
            GraphEdge(src="m.a", dst="m.b", type="imports"),                
        ],
    )


def _category_container_graph() -> RelationGraph:
    




    return RelationGraph(
        diagram_type="module_deps",
        flow_direction="TD",
        nodes=[
            GraphNode(id="pkg::app", label="app", kind="container", category="app"),
            GraphNode(
                id="mod::app.svc", label="svc", kind="ordinary", parent="pkg::app", category="app"
            ),
            GraphNode(id="mod::other", label="other", kind="ordinary", category="other"),
        ],
    )


def _reorder_graph() -> RelationGraph:
    




    return RelationGraph(
        diagram_type="callgraph",
        flow_direction="TD",
        nodes=[
            GraphNode(id="c::root", label="root", kind="container"),
                                             
            GraphNode(id="n::root.leaf", label="leaf", kind="ordinary", parent="c::root"),
            GraphNode(id="c::root.sub", label="sub", kind="container", parent="c::root"),
                                            
            GraphNode(id="n::sub.x", label="x", kind="ordinary", parent="c::root.sub"),
            GraphNode(id="c::sub.deep", label="deep", kind="container", parent="c::root.sub"),
        ],
    )


_EXPECTED_CATEGORY_CONTAINER_MERMAID = (
    "%% code_to_mermaid v1\n"
    "%% diagram: module_deps\n"
    "%% source: proj\n"
    "%% id: pkg__app = pkg::app\n"
    "%% id: mod__app_svc = mod::app.svc\n"
    "%% id: mod__other = mod::other\n"
    "flowchart TD\n"
    '  subgraph pkg__app["app"]\n'
    '    mod__app_svc["svc"]\n'
    "  end\n"
    '  mod__other["other"]\n'
    "  classDef cat_app fill:#dbeafe\n"
    "  class pkg__app,mod__app_svc cat_app\n"
    "  classDef cat_other fill:#dcfce7\n"
    "  class mod__other cat_other\n"
)

_EXPECTED_REORDER_MERMAID = (
    "%% code_to_mermaid v1\n"
    "%% diagram: callgraph\n"
    "%% source: proj\n"
    "%% id: c__root = c::root\n"
    "%% id: n__root_leaf = n::root.leaf\n"
    "%% id: c__root_sub = c::root.sub\n"
    "%% id: n__sub_x = n::sub.x\n"
    "%% id: c__sub_deep = c::sub.deep\n"
    "flowchart TD\n"
    '  subgraph c__root["root"]\n'
    '    subgraph c__root_sub["sub"]\n'
    '      subgraph c__sub_deep["deep"]\n'
    "      end\n"
    '      n__sub_x["x"]\n'
    "    end\n"
    '    n__root_leaf["leaf"]\n'
    "  end\n"
)


_EXPECTED_STRUCTURE_MERMAID = (
    "%% code_to_mermaid v1\n"
    "%% diagram: class_diagram\n"
    "%% source: myproj\n"
    "%% id: mod__m = mod::m\n"
    "%% id: cls__m_A = cls::m.A\n"
    "%% id: cls__m_B = cls::m.B\n"
    "%% id: cls__m_C = cls::m.C\n"
    "%% id: n_9top = 9top\n"
    "%% id: x_y = x.y\n"
    "%% id: x_y_2 = x-y\n"
    "%% collapsed: mod__m\n"
    "flowchart TD\n"
    '  subgraph mod__m["m"]\n'
    '    subgraph cls__m_A["A"]\n'
    "    end\n"
    '    cls__m_B["B"]\n'
    '    cls__m_C["C"]\n'
    "  end\n"
    '  n_9top["top"]\n'
    '  x_y["y"]\n'
    '  x_y_2["y2"]\n'
    "  cls__m_B -->|inherits| cls__m_A\n"
    "  cls__m_B -.->|has| cls__m_C\n"
)

_EXPECTED_AGG_MERMAID = (
    "%% code_to_mermaid v1\n"
    "%% diagram: agg_callgraph\n"
    "%% source: proj\n"
    "%% id: mod__a = mod::a\n"
    "%% id: mod__b = mod::b\n"
    "flowchart LR\n"
    '  mod__a["a"]\n'
    '  mod__b["b"]\n'
    "  mod__b -->|2| mod__a\n"
    "  classDef cat_a fill:#dbeafe\n"
    "  class mod__a cat_a\n"
    "  classDef cat_b fill:#dcfce7\n"
    "  class mod__b cat_b\n"
)


class TestMermaidGolden(unittest.TestCase):
    def test_structure_graph_mermaid(self):
        result = render_mermaid(_structure_graph(), source="myproj")
        self.assertEqual(result, _EXPECTED_STRUCTURE_MERMAID)

    def test_agg_graph_mermaid_with_categories_and_weight(self):
        result = render_mermaid(_agg_graph(), source="proj")
        self.assertEqual(result, _EXPECTED_AGG_MERMAID)

    def test_label_quote_escape(self):
        graph = RelationGraph(
            diagram_type="callgraph",
            flow_direction="TD",
            nodes=[GraphNode(id="m.f", label='say "hi"', kind="ordinary")],
        )
        result = render_mermaid(graph, source="p")
        self.assertIn('m_f["say #quot;hi#quot;"]', result)

    def test_markdown_fence_wrapping(self):
        body = render_mermaid(_agg_graph(), source="proj")
        wrapped = render_mermaid(_agg_graph(), source="proj", wrap_markdown=True)
        self.assertEqual(wrapped, "```mermaid\n" + body + "```\n")

    def test_trailing_single_newline_and_lf_only(self):
        result = render_mermaid(_structure_graph(), source="myproj")
        self.assertTrue(result.endswith("\n"))
        self.assertFalse(result.endswith("\n\n"))
        self.assertNotIn("\r", result)

    def test_category_container_class_includes_container_id(self):
                                                                   
                                                      
        result = render_mermaid(_category_container_graph(), source="proj")
        self.assertEqual(result, _EXPECTED_CATEGORY_CONTAINER_MERMAID)
        self.assertIn("  class pkg__app,mod__app_svc cat_app\n", result)

    def test_subgraph_children_reordered_container_first(self):
                                           
                                       
        result = render_mermaid(_reorder_graph(), source="proj")
        self.assertEqual(result, _EXPECTED_REORDER_MERMAID)


class TestJsonGolden(unittest.TestCase):
    def test_structure_graph_content(self):
        self.assertEqual(
            render_content(_structure_graph()),
            '{"nodes":{"mod::m":{"text":"m","kind":"container"},'
            '"cls::m.A":{"text":"A","kind":"container"},'
            '"cls::m.B":{"text":"B"},"cls::m.C":{"text":"C"},'
            '"9top":{"text":"top"},"x.y":{"text":"y"},"x-y":{"text":"y2"}}}',
        )

    def test_structure_graph_structure(self):
        self.assertEqual(
            render_structure(_structure_graph()),
            '{"edges":[{"from":"cls::m.B","to":"cls::m.A","type":"inherits"},'
            '{"from":"cls::m.B","to":"cls::m.C","type":"has"}],'
            '"hierarchy":{"cls::m.A":"mod::m","cls::m.B":"mod::m","cls::m.C":"mod::m"}}',
        )

    def test_structure_graph_layout(self):
        self.assertEqual(
            render_layout(_structure_graph()),
            '{"layout_mode":"auto","flow_direction":"TD",'
            '"view_center_node_id":null,"collapsed":{"mod::m":true}}',
        )

    def test_agg_graph_content_with_categories(self):
        self.assertEqual(
            render_content(_agg_graph()),
            '{"nodes":{"mod::a":{"text":"a","category":"a"},'
            '"mod::b":{"text":"b","category":"b"}},"categories":["a","b"]}',
        )

    def test_agg_graph_structure_with_weight(self):
        self.assertEqual(
            render_structure(_agg_graph()),
            '{"edges":[{"from":"mod::b","to":"mod::a","type":"calls","weight":2}],'
            '"hierarchy":{}}',
        )

    def test_agg_graph_layout_lr_empty_collapsed(self):
        self.assertEqual(
            render_layout(_agg_graph()),
            '{"layout_mode":"auto","flow_direction":"LR",'
            '"view_center_node_id":null,"collapsed":{}}',
        )

    def test_structure_excludes_self_loop_and_duplicate_edges(self):
                                                       
                                                 
        self.assertEqual(
            render_structure(_dedup_graph()),
            '{"edges":[{"from":"m.a","to":"m.b","type":"calls"},'
            '{"from":"m.a","to":"m.b","type":"imports"}],"hierarchy":{}}',
        )

    def test_category_container_content_assigns_category_to_container(self):
                                                                  
        self.assertEqual(
            render_content(_category_container_graph()),
            '{"nodes":{"pkg::app":{"text":"app","kind":"container","category":"app"},'
            '"mod::app.svc":{"text":"svc","category":"app"},'
            '"mod::other":{"text":"other","category":"other"}},'
            '"categories":["app","other"]}',
        )


class TestFileWriting(unittest.TestCase):
    def test_write_mermaid_bytes_no_bom_lf(self):
        graph = _structure_graph()
        with tempfile.TemporaryDirectory() as tmp:
            path = write_mermaid(graph, tmp, "proj", source="myproj")
            self.assertEqual(path.name, "proj_class_diagram.mmd")
            raw = path.read_bytes()
        self.assertEqual(raw, _EXPECTED_STRUCTURE_MERMAID.encode("utf-8"))
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))          
        self.assertNotIn(b"\r", raw)

    def test_write_mermaid_markdown_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_mermaid(_agg_graph(), tmp, "proj", source="proj", wrap_markdown=True)
            self.assertEqual(path.name, "proj_agg_callgraph.md")

    def test_write_json_bundle_bytes_no_trailing_newline(self):
        graph = _structure_graph()
        with tempfile.TemporaryDirectory() as tmp:
            bundle = write_json_bundle(graph, tmp, "proj")
            self.assertEqual(bundle.name, "proj_class_diagram")
            content_raw = (bundle / "content.json").read_bytes()
            structure_raw = (bundle / "structure.json").read_bytes()
            layout_raw = (bundle / "layout.json").read_bytes()
        for raw in (content_raw, structure_raw, layout_raw):
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r", raw)
            self.assertFalse(raw.endswith(b"\n"))          
        self.assertEqual(content_raw, render_content(graph).encode("utf-8"))
        self.assertEqual(structure_raw, render_structure(graph).encode("utf-8"))
        self.assertEqual(layout_raw, render_layout(graph).encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
