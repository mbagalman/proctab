"""The bare metric form must use the existing mapping pipeline unchanged."""

import numpy as np
import pytest

import proctab as pt
from proctab.tabulate import _parse_tabulate_args


def test_bare_string_normalizes_like_mapping():
    expected = _parse_tabulate_args(rows="region", values={"revenue": ["sum"]})
    assert _parse_tabulate_args(rows="region", values="revenue") == expected


@pytest.mark.parametrize("metric", ["_metric", "_stat"])
def test_reserved_string_metric_uses_existing_validation(metric):
    with pytest.raises(ValueError, match="values= contains reserved"):
        _parse_tabulate_args(rows="region", values=metric)


def test_empty_string_uses_existing_metric_validation():
    with pytest.raises(TypeError, match="non-empty strings"):
        _parse_tabulate_args(rows="region", values="")


@pytest.mark.parametrize("backend", ["pandas", "polars"])
@pytest.mark.parametrize("options", [
    {"rows": "region", "totals": False},
    {"rows": ["region", "product"], "cols": "quarter", "subtotals": "region"},
])
def test_public_shorthand_matches_mapping(backend, options):
    module = pytest.importorskip(backend)
    frame = module.DataFrame({
        "region": ["West", "West", "East", "East"],
        "product": ["A", "B", "A", "B"],
        "quarter": ["Q1", "Q2", "Q1", "Q1"],
        "revenue": [120.0, None, 70.0, 90.0],
    })
    actual = pt.tabulate(frame, values="revenue", **options)
    expected = pt.tabulate(frame, values={"revenue": ["sum"]}, **options)
    np.testing.assert_array_equal(actual.body, expected.body)
    np.testing.assert_array_equal(actual.missing, expected.missing)
    assert actual.row_axis == expected.row_axis
    assert actual.col_axis == expected.col_axis
    assert actual.formats == expected.formats
    assert actual.value_kinds == expected.value_kinds
    assert actual.to_text() == expected.to_text()
    assert actual.to_html() == expected.to_html()
    assert actual._spec == expected._spec
    with pytest.raises(KeyError, match="not found"):
        pt.tabulate(frame, rows="region", values="not_a_column")
