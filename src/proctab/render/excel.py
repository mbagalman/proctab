"""Excel (.xlsx) renderer for proctab Tables.

v0.1: single default theme, single sheet, written to a path on disk via
openpyxl. See docs/design/EXCEL_RENDERER.md for the locked design memo.

Current state: complete (E1–E8). Format resolution (E1), sheet-name
validation (E1), column header rendering with merged interior nodes
(E2), body cells with MissingReason dispatch and per-cell number
formats (E3), title + source/footnote rows merged across body
columns with wrap (E4), default theme via a single source-of-truth
`_STYLE_REGISTRY` analogous to HTML's `_STYLE_BY_CLASS` (E5), frozen
pane + column widths (E6), and the `Table.to_excel` method wiring
(E7). Test coverage (E8) lives in `tests/test_excel_render.py` and
reopens every rendered `.xlsx` to walk cells, merged ranges, styles,
and freeze-pane state directly. openpyxl is an optional extra — install via
`pip install proctab[excel]`. The function-level entry point and the
Table method both lazy-import openpyxl, so `import proctab` works in
environments without it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from proctab.model import (
    Axis,
    Category,
    MissingReason,
    Node,
    SubtotalMarker,
    Table,
    TotalMarker,
    ValueKind,
)
from proctab.render._shared import (
    corner_label,
    nodes_at_depth,
    walk_nonroot,
)
from proctab.render._shared import (
    footnotes as _footnotes,
)

# ---------------------------------------------------------------------------
# Format resolution (per docs/design/EXCEL_RENDERER.md#number-format-resolution).
# ---------------------------------------------------------------------------


_FORMAT_TRANSLATIONS: dict[str, str] = {
    # Integer-like (thousands separator)
    "{:,d}":    "#,##0",
    "{:,.0f}":  "#,##0",
    "{:,.1f}":  "#,##0.0",
    "{:,.2f}":  "#,##0.00",
    "{:,.4f}":  "#,##0.0000",
    # Currency
    "${:,.0f}": "$#,##0",
    "${:,.2f}": "$#,##0.00",
    # Percent — 0-1 scale
    "{:.1%}":   "0.0%",
    "{:.2%}":   "0.00%",
    # Percent — 0-100 scale (literal "%" suffix; freq() flow)
    "{:.1f}%":  '0.0"%"',
    "{:.2f}%":  '0.00"%"',
    # Plain decimals
    "{:.0f}":   "0",
    "{:.1f}":   "0.0",
    "{:.2f}":   "0.00",
    "{:.3f}":   "0.000",
    # General
    "{:g}":     "General",
}
"""Known Python format string → Excel format code translations. Covers
every format `freq()` and `tabulate()` emit today plus the common
hand-written patterns from `examples.py`. Unknown formats fall through
to the per-`value_kind` default."""


_KIND_DEFAULTS: dict[str, str] = {
    "count":         "#,##0",
    "currency":      "$#,##0.00",
    "percent":       "0.0%",            # assumes 0-1 scale
    "ratio":         "0.000",
    "sum":           "#,##0",
    "mean":          "#,##0.00",
    "weighted_mean": "#,##0.00",
    "median":        "#,##0.00",
    "raw":           "General",
}
"""Fallback Excel format codes keyed by `value_kind` (parallel to the
HTML renderer's `_KIND_DEFAULTS`). Used when `formats[j]` is None or
not in the translation table above."""


_GENERAL = "General"


def _resolve_excel_format(fmt: str | None, value_kind: ValueKind) -> str:
    """Resolve the Excel number format code for a single cell.

    Priority (locked in docs/design/EXCEL_RENDERER.md#number-format-resolution):
      1. Explicit `fmt` translates via `_FORMAT_TRANSLATIONS` when known.
      2. Per-`value_kind` default from `_KIND_DEFAULTS`.
      3. `"General"` final fallback for unknown kinds.
    """
    if fmt is not None and fmt in _FORMAT_TRANSLATIONS:
        return _FORMAT_TRANSLATIONS[fmt]
    return _KIND_DEFAULTS.get(value_kind, _GENERAL)


# ---------------------------------------------------------------------------
# Sheet-name validation (per docs/design/EXCEL_RENDERER.md, "Frozen pane, column
# widths, sheet name" section).
# ---------------------------------------------------------------------------


_INVALID_SHEET_CHARS = frozenset("\\/?*[]:")
_MAX_SHEET_NAME_LENGTH = 31


def _validate_sheet_name(name: str) -> None:
    """Raise `ValueError` if `name` violates Excel's sheet-name rules.

    Rules: 1-31 characters; must not contain any of `\\ / ? * [ ] :`.
    No silent sanitization — a loud failure beats writing a workbook
    with a corrupted sheet name.
    """
    if not isinstance(name, str):
        raise TypeError(
            f"sheet name must be a string; got {type(name).__name__}."
        )
    if len(name) < 1:
        raise ValueError("sheet name must be at least 1 character.")
    if len(name) > _MAX_SHEET_NAME_LENGTH:
        raise ValueError(
            f"sheet name must be at most {_MAX_SHEET_NAME_LENGTH} "
            f"characters; got {len(name)} ({name!r})."
        )
    bad = sorted(set(name) & _INVALID_SHEET_CHARS)
    if bad:
        raise ValueError(
            f"sheet name contains characters reserved by Excel: {bad}. "
            f"Reserved set: {sorted(_INVALID_SHEET_CHARS)}. "
            f"Rename the sheet or pre-sanitize the string before "
            f"passing it to to_excel()."
        )


# ---------------------------------------------------------------------------
# Layout + shared tree-walking helpers (used by E2 onward).
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Layout:
    """Row/column-position variables per docs/design/EXCEL_RENDERER.md.

    Computed once per `render_excel` call and threaded to helper
    functions so layout math doesn't drift between sections.
    """
    title_present: bool
    H: int                # number of col-axis dims (header depths to walk)
    header_rows: int      # header rows actually reserved (see below)
    n_col_leaves: int
    header_start: int     # first header row (3 if title, else 1)
    body_start: int       # first body row (header_start + header_rows)
    last_body_col: str    # Excel column letter for the last body col

    # `header_rows` is normally `H`. The exception is a col axis with no
    # dims: there is no header depth to walk, but a resolved row-dim
    # label still needs somewhere to go, so one row is reserved to carry
    # it (matching the HTML renderer's corner-only header row). Without
    # a label that shape reserves nothing, exactly as before.


# ---------------------------------------------------------------------------
# E5 — Default theme.
#
# Single source-of-truth dict mapping a "role key" to a styling fragment,
# analogous to the HTML renderer's `_STYLE_BY_CLASS`. A cell's final
# styling is the composition of one base key (`col_header` / `row_label`
# / `body_cell`) plus zero or more role/position modifiers
# (`in_subtotal_row` / `in_total_row` / `in_total_col`).
#
# Composition rule (per attribute type, later wins):
#   - font kwargs merge: `Font(**merged_kwargs)`
#   - alignment kwargs merge: `Alignment(**merged_kwargs)`
#   - border sides merge per-side: `Border(top=..., left=..., ...)`
# ---------------------------------------------------------------------------


_STYLE_REGISTRY: dict[str, dict[str, dict]] = {
    # Base cell types
    "col_header": {
        "font":         {"bold": True},
        "alignment":    {"horizontal": "center", "vertical": "center"},
        "border_sides": {"bottom": "thin"},
    },
    "row_label": {
        "alignment":    {"horizontal": "left", "vertical": "center"},
    },
    "body_cell": {
        "alignment":    {"horizontal": "right", "vertical": "center"},
    },
    # Row-role modifiers (stack on top of the base type)
    "in_subtotal_row": {
        "font":         {"italic": True},
    },
    "in_total_row": {
        "font":         {"bold": True},
        "border_sides": {"top": "medium"},
    },
    # Col-position modifier (left edge of a Total col group)
    "in_total_col": {
        "border_sides": {"left": "medium"},
    },
}


def _apply_style(
    cell,
    role_keys,
    *,
    indent: int | None = None,
    end_col: int | None = None,
) -> None:
    """Compose `Font`/`Alignment`/`Border` from `_STYLE_REGISTRY` entries
    and apply to `cell`. Optional `indent` overrides the alignment indent
    (used by row labels at varying depths).

    `end_col` extends border application across a horizontal merged range
    starting at `cell`. Font and alignment stay on the top-left cell
    (Excel reads merged-cell display from there), but borders MUST be
    spread cell-by-cell across the merged span — otherwise Excel only
    renders the borders declared on the top-left cell, leaving the
    other columns of the merge with a truncated perimeter. Per-side
    rules: `top`/`bottom` apply to every cell in the range;
    `left` applies only to the leftmost; `right` only to the rightmost.

    Callers should invoke this BEFORE calling `ws.merge_cells(...)` so
    that every position is still a regular `Cell` (not a `MergedCell`,
    which silently no-ops when style is assigned).
    """
    font_kwargs: dict = {}
    align_kwargs: dict = {}
    border_sides: dict = {}

    for key in role_keys:
        fragment = _STYLE_REGISTRY.get(key, {})
        font_kwargs.update(fragment.get("font", {}))
        align_kwargs.update(fragment.get("alignment", {}))
        border_sides.update(fragment.get("border_sides", {}))

    if indent is not None:
        align_kwargs["indent"] = indent

    from openpyxl.styles import Alignment, Font

    if font_kwargs:
        cell.font = Font(**font_kwargs)
    if align_kwargs:
        cell.alignment = Alignment(**align_kwargs)
    if border_sides:
        _apply_perimeter_borders(
            cell.parent,
            row=cell.row,
            start_col=cell.column,
            end_col=end_col if end_col is not None else cell.column,
            sides=border_sides,
        )


def _apply_perimeter_borders(ws, *, row, start_col, end_col, sides) -> None:
    """Apply border sides to a horizontal range with per-side rules:
    `top`/`bottom` on every cell, `left` only on `start_col`, `right`
    only on `end_col`. Preserves existing border sides not being set.
    Must be called BEFORE merging so each cell in the range is a
    regular `Cell` (post-merge cells are `MergedCell` and silently
    ignore style writes).
    """
    from openpyxl.styles import Border, Side

    for col in range(start_col, end_col + 1):
        target = ws.cell(row=row, column=col)
        existing = target.border or Border()
        target.border = Border(
            top=Side(style=sides["top"]) if "top" in sides else existing.top,
            bottom=(
                Side(style=sides["bottom"])
                if "bottom" in sides
                else existing.bottom
            ),
            left=(
                Side(style=sides["left"])
                if "left" in sides and col == start_col
                else existing.left
            ),
            right=(
                Side(style=sides["right"])
                if "right" in sides and col == end_col
                else existing.right
            ),
        )


def _total_col_left_edges(col_axis: Axis) -> set[int]:
    """1-based column positions that mark the LEFT EDGE of a Total
    column group.

    Per the memo: "to the left of the Total column" is a single visual
    divider per total group, not one between every adjacent stat sub-
    column inside the group. So we mark only the leftmost leaf-column
    of each depth-1 role='total' node.
    """
    if len(col_axis.dims) == 0:
        return set()

    edges: set[int] = set()
    pos = 2  # column B (first body col); column A is the row-label column
    for node in nodes_at_depth(col_axis.tree, 1):
        if node.role == "total":
            edges.add(pos)
        pos += node.span
    return edges


def _node_label(node: Node) -> str:
    if node.label is not None:
        return node.label
    if not node.path:
        return ""
    el = node.path[-1]
    if isinstance(el, Category):
        return str(el.label if el.label is not None else el.value)
    if isinstance(el, TotalMarker):
        return "Total"
    if isinstance(el, SubtotalMarker):
        return f"{el.at_dim} Subtotal"
    return ""


# ---------------------------------------------------------------------------
# E6 — Frozen pane + column widths.
#
# `freeze_panes = f"B{body_start}"` freezes title + headers + the
# row-label column so analysts can scroll the body without losing
# context. Column A is sized to the longest row label (capped at 40);
# body columns get a fixed default width of 12. A real autofit pass is
# v0.2.
# ---------------------------------------------------------------------------


_BODY_COL_DEFAULT_WIDTH = 12.0
_ROW_LABEL_MIN_WIDTH = 8.0
_ROW_LABEL_MAX_WIDTH = 40.0
_INDENT_VISUAL_WIDTH = 3  # ~chars per indent level visually


def _col_a_width(table: Table) -> float:
    """Column A width sized to the longest row label, including indent
    contribution. Floored at `_ROW_LABEL_MIN_WIDTH`, capped at
    `_ROW_LABEL_MAX_WIDTH`. Returns the default for empty row axes."""
    widths: list[int] = []
    corner = corner_label(table)
    if corner:
        widths.append(len(corner) + 2)
    for node in walk_nonroot(table.row_axis.tree):
        label = _node_label(node)
        indent = max(node.depth - 1, 0)
        # +2 padding so the label doesn't touch the column edge.
        widths.append(len(label) + _INDENT_VISUAL_WIDTH * indent + 2)
    if not widths:
        return _BODY_COL_DEFAULT_WIDTH
    raw = max(widths)
    return float(min(max(raw, _ROW_LABEL_MIN_WIDTH), _ROW_LABEL_MAX_WIDTH))


def _set_column_widths(ws, table: Table, layout: _Layout) -> None:
    from openpyxl.utils import get_column_letter

    ws.column_dimensions["A"].width = _col_a_width(table)
    for j in range(layout.n_col_leaves):
        ws.column_dimensions[get_column_letter(2 + j)].width = (
            _BODY_COL_DEFAULT_WIDTH
        )


def _set_freeze_pane(ws, layout: _Layout) -> None:
    """Freeze title + headers + column A. Per the locked memo, the
    freeze anchor is `f"B{body_start}"` — cells above/left of B{body_start}
    stay visible as the body scrolls."""
    ws.freeze_panes = f"B{layout.body_start}"


def _write_text_cell(ws, row: int, column: int, text: str):
    """Write user-controlled text as a literal string cell.

    openpyxl stores any string starting with "=" with data_type "f",
    so a category label like "=HYPERLINK(...)" would execute as a
    formula when the workbook opens. Force those cells back to
    plain-string storage; everything else passes through untouched.
    Every user-controlled textual cell (headers, row labels, title,
    source, footnotes) must go through here.
    """
    cell = ws.cell(row=row, column=column, value=text)
    if cell.data_type == "f":
        cell.data_type = "s"
    return cell


# ---------------------------------------------------------------------------
# E2 — Column header rendering.
# ---------------------------------------------------------------------------


def _write_thead(ws, col_axis, layout: _Layout, *,
                 corner_text: str = "") -> None:
    """Write column headers into rows `header_start..header_start + H - 1`.

    Per docs/design/EXCEL_RENDERER.md, interior nodes that span multiple leaves
    are emitted with merged cells across `node.span` columns; innermost-
    depth leaves are single cells. The top-left corner (column A on
    every header row) is left blank, except that the bottom corner cell
    carries `corner_text` (the resolved row-dim label, per
    docs/design/DIMENSION_LABELS.md) when non-empty. Per-cell styling lands
    in E5.
    """
    H = layout.H
    if H == 0:
        # No col dims, so there are no header depths to walk. A resolved
        # row-dim label still belongs in the corner though, and
        # `header_rows` has reserved a row for it — write it there rather
        # than dropping it while column A stays sized for it.
        if corner_text:
            cell = _write_text_cell(ws, layout.header_start, 1, corner_text)
            _apply_style(cell, ["col_header"])
        return

    left_edges = _total_col_left_edges(col_axis)

    for d in range(1, H + 1):
        row = layout.header_start + d - 1
        col = 2  # column A is the blank corner; first content in column B
        for node in nodes_at_depth(col_axis.tree, d):
            cell = _write_text_cell(ws, row, col, _node_label(node))

            role_keys = ["col_header"]
            if col in left_edges:
                role_keys.append("in_total_col")
            # Style BEFORE merging so the bottom border is spread
            # across every cell in the merged range (per the CR-01
            # openpyxl gotcha — see _apply_perimeter_borders).
            _apply_style(
                cell, role_keys, end_col=col + node.span - 1
            )

            if node.span > 1:
                ws.merge_cells(
                    start_row=row, start_column=col,
                    end_row=row, end_column=col + node.span - 1,
                )

            col += node.span

    if corner_text:
        cell = _write_text_cell(
            ws, layout.header_start + H - 1, 1, corner_text
        )
        _apply_style(cell, ["col_header"])


# ---------------------------------------------------------------------------
# E3 — Body rendering.
# ---------------------------------------------------------------------------


_MISSING_TEXT: dict[int, str] = {
    int(MissingReason.NOT_APPLICABLE): "—",   # em dash
    int(MissingReason.SUPPRESSED):     "***",
    int(MissingReason.NULL):           "·",   # middle dot
}
"""Display text for non-PRESENT cells (text cells written to Excel).
PRESENT writes a numeric value; EMPTY leaves the cell unwritten."""


def _write_tbody(ws, table: Table, layout: _Layout) -> int:
    """Write body rows starting at `layout.body_start`.

    Pre-orders the row tree: interior nodes emit a single label cell
    at column A (body columns left blank, per the locked memo); leaves
    emit the label at column A plus one cell per col leaf in
    `B..{last_body_col}`.

    Each body cell:
    - Sets `number_format` via `_resolve_excel_format(formats[j],
      value_kinds[j])` so explicit `Table.formats[j]` translations
      (e.g., `freq()`'s `"{:.1f}%"` → `'0.0"%"'`) carry through.
    - Sets `value` per `MissingReason`: PRESENT → `float(body[i,j])`;
      EMPTY → None (cell stays unset); NOT_APPLICABLE / SUPPRESSED /
      NULL → the literal display marker (`—`, `***`, `·`).

    Returns `body_end` — the row number of the last body row written
    (or `body_start - 1` if no rows were emitted), for E4 to anchor
    the source/footnote rows.
    """
    # Empty Table edge case (per docs/design/EXCEL_RENDERER.md): zero leaves
    # on either axis → no body rows. The col-axis branch matters: a
    # 1×0 Table still has row nodes that would otherwise emit lone
    # column-A labels, which the memo explicitly excludes.
    if layout.n_col_leaves == 0:
        return layout.body_start - 1

    present_code = int(MissingReason.PRESENT)
    empty_code = int(MissingReason.EMPTY)

    left_edges = _total_col_left_edges(table.col_axis)

    row = layout.body_start
    leaf_idx = 0
    body_end = layout.body_start - 1  # if no body rows emitted

    for node in walk_nonroot(table.row_axis.tree):
        # Row-role modifiers used by both the row label and (for leaves)
        # every body cell on this row. Interior (group-header) nodes
        # carry role="data" so no modifier kicks in.
        row_role_keys: list[str] = []
        if node.role == "subtotal":
            row_role_keys.append("in_subtotal_row")
        elif node.role == "total":
            row_role_keys.append("in_total_row")

        label_cell = _write_text_cell(ws, row, 1, _node_label(node))
        _apply_style(
            label_cell,
            ["row_label"] + row_role_keys,
            indent=max(node.depth - 1, 0),
        )

        if node.children is None:
            for j in range(layout.n_col_leaves):
                col = 2 + j
                cell = ws.cell(row=row, column=col)
                cell.number_format = _resolve_excel_format(
                    table.formats[j], table.value_kinds[j]
                )

                missing_code = int(table.missing[leaf_idx, j])
                if missing_code == present_code:
                    cell.value = float(table.body[leaf_idx, j])
                elif missing_code == empty_code:
                    pass  # leave value=None — cell stays blank
                else:
                    cell.value = _MISSING_TEXT[missing_code]

                cell_role_keys = ["body_cell"] + row_role_keys
                if col in left_edges:
                    cell_role_keys.append("in_total_col")
                _apply_style(cell, cell_role_keys)

            leaf_idx += 1
        # Interior (group) row: column A label only; B..N left blank.

        body_end = row
        row += 1

    return body_end


# ---------------------------------------------------------------------------
# E4 — Title + source + footnotes.
#
# Title at row 1 (when `meta.title` is set), merged A1:{last_body_col}1,
# bold, font size +2 over default. Spacer row 2 left blank.
# Source row at body_end + 2 (when `meta.source` is set), prefixed
# "Source: ", merged, italic, smaller font, wrap, thin top border.
# Footnote rows from body_end + 3, same merging/wrap/italic/smaller
# font; only the first tfoot row carries the top border (source if
# present, else the first footnote).
# ---------------------------------------------------------------------------


_TITLE_FONT_SIZE = 13  # default 11 + 2
_TFOOT_FONT_SIZE = 10  # default - 1


def _last_col_index(layout: _Layout) -> int:
    """1-based column index of the last body column (or column A when
    the col axis is empty, so title/footer merges stay self-consistent)."""
    return max(1, 1 + layout.n_col_leaves)


def _write_title(ws, table: Table, layout: _Layout) -> None:
    if not table.meta:
        return
    title = table.meta.get("title")
    if not title:
        return

    # openpyxl imports lazily — by the time we get here, render_excel
    # has already done the openpyxl import successfully.
    from openpyxl.styles import Alignment, Font

    cell = _write_text_cell(ws, 1, 1, str(title))
    cell.font = Font(bold=True, size=_TITLE_FONT_SIZE)
    cell.alignment = Alignment(horizontal="left", vertical="center")

    end_col = _last_col_index(layout)
    if end_col > 1:
        ws.merge_cells(
            start_row=1, start_column=1,
            end_row=1, end_column=end_col,
        )


def _write_tfoot(ws, table: Table, layout: _Layout, body_end: int) -> None:
    if not table.meta:
        return
    source = table.meta.get("source")
    footnotes = _footnotes(table.meta)
    if not source and not footnotes:
        return

    from openpyxl.styles import Alignment, Font

    tfoot_font = Font(size=_TFOOT_FONT_SIZE, italic=True)
    wrap_align = Alignment(
        horizontal="left", vertical="top", wrap_text=True
    )
    end_col = _last_col_index(layout)

    def _emit(row: int, text: str, *, with_top_border: bool) -> None:
        cell = _write_text_cell(ws, row, 1, text)
        cell.font = tfoot_font
        cell.alignment = wrap_align
        if with_top_border:
            # Spread the thin top border across the merged range
            # BEFORE merging, so every cell carries the border
            # (Excel only renders borders declared on each visible
            # perimeter cell — see CR-01).
            _apply_perimeter_borders(
                ws, row=row, start_col=1, end_col=end_col,
                sides={"top": "thin"},
            )
        if end_col > 1:
            ws.merge_cells(
                start_row=row, start_column=1,
                end_row=row, end_column=end_col,
            )

    row = body_end + 2  # blank spacer at body_end + 1
    if source:
        _emit(row, f"Source: {source}", with_top_border=True)
        row += 1

    for i, fn in enumerate(footnotes):
        # Border only on the first footer row overall — source first if
        # it's present, else the first footnote.
        with_top = (not source) and (i == 0)
        _emit(row, str(fn), with_top_border=with_top)
        row += 1


# ---------------------------------------------------------------------------
# Top-level entry point.
# ---------------------------------------------------------------------------


def render_excel(
    table: Table,
    path: str | os.PathLike[str],
    *,
    sheet: str = "Sheet1",
) -> None:
    """Render a `Table` to an `.xlsx` file at `path`.

    Writes a single sheet containing (in order): optional title at
    row 1, column headers (with merged interior nodes), body rows
    (with MissingReason dispatch and number formats), optional source
    and footnote rows. Applies the default theme (Font / Border /
    Alignment per role + modifier), sets column widths, and freezes
    the title + header band + the row-label column. See
    docs/design/EXCEL_RENDERER.md for the locked layout, format-code, and
    styling contracts.

    `sheet` becomes the worksheet name; must satisfy Excel's rules
    (1-31 characters, no `\\ / ? * [ ] :`). Violations raise
    `ValueError` with a clear message — no silent sanitization.

    Raises `ImportError` with an actionable message if openpyxl is
    not installed (install via `pip install proctab[excel]`).
    """
    # Validate the sheet name BEFORE attempting the openpyxl import so
    # that an invalid sheet= raises the documented ValueError
    # deterministically — even in environments where openpyxl isn't
    # installed (otherwise the ImportError would mask it).
    _validate_sheet_name(sheet)

    try:
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise ImportError(
            "Excel export requires openpyxl. Install with "
            "`pip install proctab[excel]`."
        ) from exc

    wb = Workbook()
    # `wb.active` is Optional in openpyxl's stubs; a freshly-constructed
    # Workbook always has exactly one sheet, so index it directly.
    ws = wb.worksheets[0]
    ws.title = sheet

    title_present = bool(table.meta.get("title"))
    H = len(table.col_axis.dims)
    corner_text = corner_label(table)
    header_rows = H if H else (1 if corner_text else 0)
    n_col_leaves = len(table.col_axis.leaves())
    header_start = 3 if title_present else 1
    body_start = header_start + header_rows
    last_body_col = get_column_letter(max(1, 1 + n_col_leaves))

    layout = _Layout(
        title_present=title_present,
        H=H,
        header_rows=header_rows,
        n_col_leaves=n_col_leaves,
        header_start=header_start,
        body_start=body_start,
        last_body_col=last_body_col,
    )

    _write_title(ws, table, layout)
    _write_thead(ws, table.col_axis, layout, corner_text=corner_text)
    body_end = _write_tbody(ws, table, layout)
    _write_tfoot(ws, table, layout, body_end)

    _set_column_widths(ws, table, layout)
    _set_freeze_pane(ws, layout)

    wb.save(path)
