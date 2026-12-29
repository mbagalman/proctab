"""T5a — dimension-label rendering per docs/design/DIMENSION_LABELS.md.

Row-dim labels resolve via `table.labels[dim.name]` (post-construction
override) falling back to `Dimension.label`, and render in the corner
cell of all three built-in renderers. Unlabeled tables keep a blank
corner — their previous output, unchanged.
"""

from __future__ import annotations

import pathlib

import pytest

import proctab as pt


@pytest.fixture
def labeled_freq(pandas_sample):
    return pt.freq(pandas_sample, "region",
                   label={"region": "Sales Region"})


# === Resolution rules (text renderer as the probe) =========================


class TestResolution:
    def test_label_kwarg_renders(self, labeled_freq):
        text = labeled_freq.to_text()
        assert "Sales Region" in text
        # Corner sits on the innermost (here: only) header line.
        assert text.splitlines()[0].startswith("Sales Region")

    def test_table_labels_overrides_dim_label(self, labeled_freq):
        labeled_freq.labels["region"] = "Override Region"
        text = labeled_freq.to_text()
        assert "Override Region" in text
        assert "Sales Region" not in text

    def test_table_labels_alone_suffices(self, pandas_sample):
        table = pt.freq(pandas_sample, "region")
        table.labels["region"] = "Sales Region"
        assert "Sales Region" in table.to_text()

    def test_unlabeled_corner_stays_blank(self, pandas_sample):
        table = pt.freq(pandas_sample, "region")
        header_line = table.to_text().splitlines()[0]
        # Blank gutter — the dim NAME is never shown uninvited.
        assert header_line.startswith(" ")
        assert "region" not in header_line

    def test_partial_labeling_includes_every_dim(self, pandas_sample):
        table = pt.tabulate(
            pandas_sample, rows=["region", "product"],
            values={"revenue": "sum"},
            label={"region": "Sales Region"},
        )
        assert "Sales Region / product" in table.to_text()


# === HTML corner ===========================================================


class TestHtmlCorner:
    def test_labeled_corner_is_scoped_header(self, labeled_freq):
        # Fragment mode may add an inline style= after the class, so
        # match the stable prefix and the cell text separately.
        html = pt.render_html(labeled_freq)
        assert '<th scope="col" class="proctab-corner"' in html
        assert ">Sales Region</th>" in html
        assert "aria-hidden" not in html

    def test_unlabeled_corner_unchanged(self, pandas_sample):
        html = pt.render_html(pt.freq(pandas_sample, "region"))
        assert 'class="proctab-corner" aria-hidden="true"' in html

    def test_corner_text_is_escaped(self, pandas_sample):
        table = pt.freq(pandas_sample, "region",
                        label={"region": "<Sales & Region>"})
        html = pt.render_html(table)
        assert "&lt;Sales &amp; Region&gt;" in html
        assert "<Sales & Region>" not in html


# === Excel corner ==========================================================


class TestExcelCorner:
    def _load(self, table, tmp_path):
        openpyxl = pytest.importorskip("openpyxl")
        path = tmp_path / "corner.xlsx"
        pt.render_excel(table, path)
        return openpyxl.load_workbook(path).active

    def test_labeled_corner_written(
        self, labeled_freq, tmp_path: pathlib.Path
    ):
        # No title → header_start is row 1; one-way freq has H == 1,
        # so the bottom corner cell is A1.
        ws = self._load(labeled_freq, tmp_path)
        assert ws["A1"].value == "Sales Region"

    def test_unlabeled_corner_stays_blank(
        self, pandas_sample, tmp_path: pathlib.Path
    ):
        ws = self._load(pt.freq(pandas_sample, "region"), tmp_path)
        assert ws["A1"].value is None

    def test_corner_goes_through_formula_hardening(
        self, pandas_sample, tmp_path: pathlib.Path
    ):
        table = pt.freq(pandas_sample, "region",
                        label={"region": "=SUM(A1:A9)"})
        ws = self._load(table, tmp_path)
        assert ws["A1"].value == "=SUM(A1:A9)"
        assert ws["A1"].data_type != "f"


# === Empty col axis (R4) ===================================================


@pytest.fixture
def empty_col_axis_table():
    """A Table whose col axis carries no dims.

    All three renderers reserve gutter width for a corner label, but the
    text and Excel header loops are driven by the col-dim count — so
    before R4 a label on this shape widened the layout and then never
    appeared. `label=None` builds the same table with no label, to pin
    that the no-label output is untouched.
    """
    import numpy as np

    from proctab.model import Axis, Category, Dimension, Node, Table

    def build(label):
        row_dim = Dimension(name="region", kind="category",
                            categories=(Category("E"), Category("W")),
                            label=label)
        leaves = tuple(Node(path=(c,), depth=1, span=1, role="data")
                       for c in row_dim.categories)
        return Table(
            row_axis=Axis(dims=(row_dim,),
                          tree=Node(path=(), depth=0, span=2, role="data",
                                    children=leaves)),
            col_axis=Axis(dims=(),
                          tree=Node(path=(), depth=0, span=1, role="data")),
            body=np.array([[1.0], [2.0]]),
            missing=np.zeros((2, 1), dtype=np.uint8),
            value_kinds=("count",), formats=("{:.0f}",),
        )

    return build


LONG_LABEL = "Sales Region Grouping"


class TestEmptyColAxisCorner:
    def test_text_emits_the_label(self, empty_col_axis_table):
        text = pt.render_text(empty_col_axis_table(LONG_LABEL))
        assert text.splitlines()[0] == LONG_LABEL

    def test_text_reserves_no_width_without_a_label(
        self, empty_col_axis_table
    ):
        # The bug was reserved-but-unused gutter: the labeled table was
        # wider than the unlabeled one while showing no label.
        unlabeled = pt.render_text(empty_col_axis_table(None))
        labeled = pt.render_text(empty_col_axis_table(LONG_LABEL))
        assert LONG_LABEL not in unlabeled
        assert max(len(x) for x in labeled.splitlines()) > \
            max(len(x) for x in unlabeled.splitlines())

    def test_text_unlabeled_emits_no_header_line(self, empty_col_axis_table):
        # No dims and no label → straight to the rule, as before.
        first = pt.render_text(empty_col_axis_table(None)).splitlines()[0]
        assert set(first) == {"─"}

    def test_html_emits_the_label(self, empty_col_axis_table):
        html = pt.render_html(empty_col_axis_table(LONG_LABEL))
        assert LONG_LABEL in html

    def test_excel_emits_the_label_and_shifts_the_body(
        self, empty_col_axis_table, tmp_path: pathlib.Path
    ):
        openpyxl = pytest.importorskip("openpyxl")
        path = tmp_path / "empty_cols.xlsx"
        pt.render_excel(empty_col_axis_table(LONG_LABEL), path)
        ws = openpyxl.load_workbook(path).active
        assert ws["A1"].value == LONG_LABEL
        # A row is reserved for the corner, so the body starts at row 2.
        assert ws["A2"].value == "E"
        assert ws["A3"].value == "W"
        assert ws.freeze_panes == "B2"

    def test_excel_unlabeled_reserves_no_header_row(
        self, empty_col_axis_table, tmp_path: pathlib.Path
    ):
        openpyxl = pytest.importorskip("openpyxl")
        path = tmp_path / "empty_cols_bare.xlsx"
        pt.render_excel(empty_col_axis_table(None), path)
        ws = openpyxl.load_workbook(path).active
        assert ws["A1"].value == "E"
        assert ws.freeze_panes == "B1"
