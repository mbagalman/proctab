"""Metadata composition must not alter the source table or leak edits."""

from html.parser import HTMLParser

import pandas as pd
import pytest
from openpyxl import load_workbook

import proctab as pt


@pytest.fixture
def table():
    return pt.freq(pd.DataFrame({"region": ["West", "East", "West"]}), "region")


def test_chaining_and_metadata_isolation(table):
    table.meta = {"title": "Original", "footnotes": ["First"], "custom": {"tags": []}}
    table.labels = {"region": "Region"}
    notes = ["Second", "Third"]
    result = table.with_title("Report").with_source("Survey").with_footnote(notes)
    notes.append("Caller edit")
    assert result.meta["footnotes"] == ["First", "Second", "Third"]
    result.meta["footnotes"].append("Result edit")
    result.meta["custom"]["tags"].append("Result tag")
    result.labels["region"] = "Changed"
    assert table.meta == {"title": "Original", "footnotes": ["First"], "custom": {"tags": []}}
    assert table.labels == {"region": "Region"}
    table.meta["footnotes"].append("Original edit")
    assert "Original edit" not in result.meta["footnotes"]
    assert result.body is table.body
    assert result.missing is table.missing
    assert result.row_axis is table.row_axis
    assert result.col_axis is table.col_axis
    assert result._spec is table._spec


def test_append_replace_clear_and_normalize(table):
    table.meta["footnotes"] = "Existing"
    appended = table.with_footnote(("New", "Last"))
    assert appended.meta["footnotes"] == ["Existing", "New", "Last"]
    replaced = appended.with_footnote("Replacement", append=False)
    assert replaced.meta["footnotes"] == ["Replacement"]
    assert replaced.with_footnote([], append=False).meta["footnotes"] == []
    assert replaced.with_footnote([]).meta["footnotes"] == ["Replacement"]
    cleared = replaced.with_title("Title").with_source("Source").with_title(None).with_source(None)
    assert cleared.meta["title"] is None
    assert cleared.meta["source"] is None
    assert table.meta == {"footnotes": "Existing"}


@pytest.mark.parametrize("method,value", [
    ("with_title", 12), ("with_source", []), ("with_footnote", None),
    ("with_footnote", ["valid", 12]), ("with_footnote", b"bytes"),
    ("with_footnote", b""), ("with_footnote", bytearray()),
    ("with_footnote", {"note": "value"}),
])
def test_invalid_metadata(table, method, value):
    with pytest.raises(TypeError):
        getattr(table, method)(value)
    assert table.meta == {}


def test_invalid_existing_notes_can_be_replaced(table):
    table.meta["footnotes"] = 12
    with pytest.raises(TypeError):
        table.with_footnote("New")
    assert table.with_footnote("New", append=False).meta["footnotes"] == ["New"]
    with pytest.raises(TypeError):
        table.with_footnote("New", append="yes")


def test_helpers_render_in_all_formats(table, tmp_path):
    result = table.with_title("Title <&>").with_source("Source <&>").with_footnote("Note <&>")
    text = result.to_text()
    for value in ("Title <&>", "Source <&>", "Note <&>"):
        assert value in text

    class TextParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts = []

        def handle_data(self, data):
            self.parts.append(data)

    parser = TextParser()
    parser.feed(result.to_html())
    html_text = " ".join(parser.parts)
    for value in ("Title <&>", "Source: Source <&>", "Note <&>"):
        assert value in html_text
    path = tmp_path / "metadata.xlsx"
    result.to_excel(path)
    workbook = load_workbook(path)
    values = [cell.value for row in workbook.active for cell in row]
    for value in ("Title <&>", "Source: Source <&>", "Note <&>"):
        assert value in values
    workbook.close()
    assert table.meta == {}
