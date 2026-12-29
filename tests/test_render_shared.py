"""Unit tests for `proctab.render._shared`.

These three helpers were duplicated byte-for-byte across the text, HTML,
and Excel renderers (docs/design/V0_1_IMPLEMENTATION_LOG.md R3). Now that there is one copy, all three
renderers depend on it, so the contract is pinned here directly rather
than only through each renderer's output.
"""

from __future__ import annotations

import numpy as np
import pytest

from proctab.model import (
    Axis,
    Category,
    Dimension,
    Node,
    SubtotalMarker,
    Table,
    TotalMarker,
)
from proctab.render._shared import (
    corner_label,
    footnotes,
    nodes_at_depth,
    walk_nonroot,
)


def _table(dims, *, labels=None):
    """Minimal Table carrying `dims` on the row axis."""
    leaf = Node(path=(Category("x"),), depth=1, span=1, role="data")
    row_axis = Axis(dims=tuple(dims),
                    tree=Node(path=(), depth=0, span=1, role="data",
                              children=(leaf,)))
    col_dim = Dimension(name="_stat", kind="stat",
                        categories=(Category("N"),))
    col_axis = Axis(dims=(col_dim,),
                    tree=Node(path=(), depth=0, span=1, role="data",
                              children=(Node(path=(Category("N"),), depth=1,
                                             span=1, role="data"),)))
    table = Table(row_axis=row_axis, col_axis=col_axis,
                  body=np.zeros((1, 1)), missing=np.zeros((1, 1), np.uint8),
                  value_kinds=("count",), formats=("{:.0f}",))
    if labels:
        table.labels.update(labels)
    return table


def _cat_dim(name, label=None):
    return Dimension(name=name, kind="category",
                     categories=(Category("x"),), label=label)


# === corner_label ==========================================================


class TestCornerLabel:
    def test_blank_when_no_dim_resolves(self):
        assert corner_label(_table([_cat_dim("region")])) == ""

    def test_uses_dimension_label(self):
        table = _table([_cat_dim("region", "Sales Region")])
        assert corner_label(table) == "Sales Region"

    def test_table_labels_override_dimension_label(self):
        table = _table([_cat_dim("region", "Sales Region")],
                       labels={"region": "Territory"})
        assert corner_label(table) == "Territory"

    def test_once_any_dim_resolves_every_dim_contributes(self):
        # The unresolved dim falls back to its own name, not to blank.
        table = _table([_cat_dim("region", "Sales Region"),
                        _cat_dim("product")])
        assert corner_label(table) == "Sales Region / product"

    def test_joins_multiple_resolved_dims(self):
        table = _table([_cat_dim("region", "Region"),
                        _cat_dim("product", "Product")])
        assert corner_label(table) == "Region / Product"

    def test_ignores_non_category_dims(self):
        stat = Dimension(name="_stat", kind="stat",
                         categories=(Category("N"),), label="Stat")
        table = _table([_cat_dim("region", "Region"), stat])
        assert corner_label(table) == "Region"

    def test_empty_label_string_counts_as_unresolved(self):
        table = _table([_cat_dim("region", "")])
        assert corner_label(table) == ""


# === nodes_at_depth ========================================================


class TestNodesAtDepth:
    @pytest.fixture
    def tree(self):
        # root(0) -> two branches(1), each with two leaves(2)
        branches = []
        for outer in ("a", "b"):
            leaves = tuple(
                Node(path=(Category(outer), Category(inner)), depth=2,
                     span=1, role="data")
                for inner in ("p", "q")
            )
            branches.append(Node(path=(Category(outer),), depth=1, span=2,
                                 role="data", children=leaves))
        return Node(path=(), depth=0, span=4, role="data",
                    children=tuple(branches))

    def test_returns_root_at_depth_zero(self, tree):
        assert nodes_at_depth(tree, 0) == [tree]

    def test_returns_branches_at_depth_one(self, tree):
        got = nodes_at_depth(tree, 1)
        assert [n.path[0].value for n in got] == ["a", "b"]

    def test_returns_leaves_left_to_right(self, tree):
        got = nodes_at_depth(tree, 2)
        assert [(n.path[0].value, n.path[1].value) for n in got] == [
            ("a", "p"), ("a", "q"), ("b", "p"), ("b", "q"),
        ]

    def test_depth_beyond_the_tree_returns_empty(self, tree):
        # Walks past the leaves and hits `children is None` on each.
        assert nodes_at_depth(tree, 3) == []

    def test_childless_root_shallower_than_requested_depth(self):
        leaf = Node(path=(), depth=0, span=1, role="data")
        assert nodes_at_depth(leaf, 1) == []

    def test_finds_a_leaf_shallower_than_its_semantic_depth(self):
        # A subtotal leaf can sit directly under root while carrying a
        # deeper semantic depth — depth is the dim level, not the hop
        # count, which is why this cannot be a fixed-depth descent.
        deep = Node(path=(Category("a"), SubtotalMarker(at_dim="region")),
                    depth=2, span=1, role="subtotal")
        root = Node(path=(), depth=0, span=1, role="data", children=(deep,))
        assert nodes_at_depth(root, 2) == [deep]
        assert nodes_at_depth(root, 1) == []


# === walk_nonroot ==========================================================


class TestWalkNonroot:
    def test_skips_the_root(self):
        leaf = Node(path=(Category("x"),), depth=1, span=1, role="data")
        root = Node(path=(), depth=0, span=1, role="data", children=(leaf,))
        assert list(walk_nonroot(root)) == [leaf]

    def test_yields_interior_nodes_and_leaves_in_pre_order(self):
        leaves = tuple(
            Node(path=(Category("a"), Category(i)), depth=2, span=1,
                 role="data")
            for i in ("p", "q")
        )
        branch = Node(path=(Category("a"),), depth=1, span=2, role="data",
                      children=leaves)
        total = Node(path=(TotalMarker(),), depth=1, span=1, role="total")
        root = Node(path=(), depth=0, span=3, role="data",
                    children=(branch, total))
        assert list(walk_nonroot(root)) == [branch, *leaves, total]

    def test_empty_when_root_has_no_children(self):
        root = Node(path=(), depth=0, span=0, role="data")
        assert list(walk_nonroot(root)) == []


class TestFootnotes:
    """`meta["footnotes"]` normalisation shared by all three renderers."""

    def test_missing_and_empty_yield_no_notes(self):
        assert footnotes({}) == []
        assert footnotes({"footnotes": None}) == []
        assert footnotes({"footnotes": []}) == []
        assert footnotes({"footnotes": ""}) == []

    def test_bare_string_is_one_note(self):
        assert footnotes({"footnotes": "Amounts in USD."}) == ["Amounts in USD."]

    def test_sequences_are_copied_to_a_list(self):
        notes = ("a", "b")
        assert footnotes({"footnotes": notes}) == ["a", "b"]

    def test_string_footnote_renders_as_one_note_everywhere(self, tmp_path):
        openpyxl = pytest.importorskip("openpyxl")
        from proctab.examples import example_1_one_way_freq

        table = example_1_one_way_freq()
        table.meta["footnotes"] = "Amounts in USD."

        assert "  Amounts in USD.\n" in table.to_text()
        assert table.to_html().count('<tr class="proctab-footnote">') == 1

        path = tmp_path / "t.xlsx"
        table.to_excel(path)
        ws = openpyxl.load_workbook(path).active
        column_a = [c.value for c in ws["A"]]
        assert column_a.count("Amounts in USD.") == 1
        assert "A" not in column_a
