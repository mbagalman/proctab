"""Pure data containers for the proctab table model.

See docs/design/TABLE_MODEL.md for the design rationale. This module defines
the in-memory shape of a `Table` and the types it composes; it does NOT
perform any aggregation, rendering, or DataFrame I/O.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import dataclass, field, replace
from enum import IntEnum
from typing import Any, Literal, Union

import numpy as np
import numpy.typing as npt


class MissingReason(IntEnum):
    PRESENT = 0
    EMPTY = 1
    NOT_APPLICABLE = 2
    SUPPRESSED = 3
    NULL = 4


ValueKind = Literal[
    "raw",
    "count",
    "currency",
    "percent",
    "ratio",
    "mean",
    "weighted_mean",
    "median",
    "sum",
]


@dataclass(frozen=True)
class Category:
    value: Any
    label: str | None = None


@dataclass(frozen=True)
class SubtotalMarker:
    at_dim: str


@dataclass(frozen=True)
class TotalMarker:
    pass


Marker = Union[SubtotalMarker, TotalMarker]
PathElement = Union[Category, SubtotalMarker, TotalMarker]


DimensionKind = Literal["category", "metric", "stat"]


@dataclass(frozen=True)
class Dimension:
    name: str
    kind: DimensionKind
    categories: tuple[Category, ...]
    observed: bool = True
    label: str | None = None


NodeRole = Literal["data", "subtotal", "total"]


@dataclass(frozen=True)
class Node:
    path: tuple[PathElement, ...]
    depth: int
    span: int
    role: NodeRole
    children: tuple["Node", ...] | None = None
    label: str | None = None

    @property
    def is_leaf(self) -> bool:
        return self.children is None

    def leaves(self) -> list["Node"]:
        if self.children is None:
            return [self]
        out: list[Node] = []
        for child in self.children:
            out.extend(child.leaves())
        return out


@dataclass(frozen=True)
class Axis:
    dims: tuple[Dimension, ...]
    tree: Node

    def leaves(self) -> list[Node]:
        return self.tree.leaves()

    def validate(self) -> None:
        """Enforce docs/design/TABLE_MODEL.md structural invariants on the entire axis tree.

        Checks performed on every node:

        - `len(path) == depth` (the `depth` field is semantic — the dim
          level this node lives at — not tree position. Subtotal and total
          leaves can legitimately sit at a tree position shallower than
          their `depth`; e.g., a "West Subtotal" leaf may be a direct
          child of root while having depth 2.)
        - `Category` path elements belong to the dim at their position.
        - `SubtotalMarker.at_dim` matches the dim name at its position.
        - No path mixes `SubtotalMarker` and `TotalMarker`.
        - Role/path consistency: `data` → no markers; `subtotal` → has
          SubtotalMarker; `total` → has TotalMarker. (Skipped for the
          path-less root.)

        Additional checks per node kind:

        - Leaves: `span == 1`; `len(path) == len(self.dims)`.
        - Interior nodes: `span == sum(child.span for child in children)`.

        Not auto-run — call from tests or after hand-constructing an Axis.
        """
        self._validate_subtree(self.tree, parent_path=None)

    def _validate_subtree(
        self,
        node: Node,
        *,
        parent_path: tuple[PathElement, ...] | None,
    ) -> None:
        node_id = self._describe(node)

        if (
            parent_path is not None
            and node.path[:len(parent_path)] != parent_path
        ):
            raise ValueError(
                f"node {node_id}: path {node.path!r} does not extend "
                f"parent path {parent_path!r}"
            )

        if len(node.path) != node.depth:
            raise ValueError(
                f"node {node_id}: len(path)={len(node.path)} != "
                f"depth={node.depth}"
            )

        n_dims = len(self.dims)
        if node.depth > n_dims:
            raise ValueError(
                f"node {node_id}: depth {node.depth} exceeds axis dim "
                f"count {n_dims}"
            )

        has_subtotal, has_total = self._validate_path(node, node_id)

        if node.depth > 0:
            if node.role == "data" and (has_subtotal or has_total):
                raise ValueError(
                    f"node {node_id}: role='data' but path contains "
                    f"marker(s); role should be 'subtotal' or 'total'"
                )
            if node.role == "subtotal" and not has_subtotal:
                raise ValueError(
                    f"node {node_id}: role='subtotal' but path has no "
                    f"SubtotalMarker"
                )
            if node.role == "total" and not has_total:
                raise ValueError(
                    f"node {node_id}: role='total' but path has no "
                    f"TotalMarker"
                )

        if node.children is None:
            if node.span != 1:
                raise ValueError(
                    f"leaf {node_id}: span {node.span} != 1"
                )
            n_dims = len(self.dims)
            if len(node.path) != n_dims:
                raise ValueError(
                    f"leaf {node_id}: path length {len(node.path)} != "
                    f"axis dim count {n_dims}"
                )
        else:
            expected_span = sum(c.span for c in node.children)
            if node.span != expected_span:
                raise ValueError(
                    f"node {node_id}: span {node.span} != sum of children "
                    f"spans {expected_span}"
                )
            for child in node.children:
                self._validate_subtree(child, parent_path=node.path)

    def _describe(self, node: Node) -> str:
        if node is self.tree:
            return "<root>"
        if node.label:
            return node.label
        return f"path={node.path!r}"

    def _validate_path(self, node: Node, node_id: str) -> tuple[bool, bool]:
        has_subtotal = False
        has_total = False
        for i, element in enumerate(node.path):
            if isinstance(element, Category):
                if element not in self.dims[i].categories:
                    raise ValueError(
                        f"node {node_id} position {i}: category "
                        f"{element!r} not in dim {self.dims[i].name!r}"
                    )
            elif isinstance(element, SubtotalMarker):
                has_subtotal = True
                if element.at_dim != self.dims[i].name:
                    raise ValueError(
                        f"node {node_id} position {i}: SubtotalMarker has "
                        f"at_dim={element.at_dim!r} but dim at that "
                        f"position is {self.dims[i].name!r}"
                    )
            elif isinstance(element, TotalMarker):
                has_total = True
            else:
                raise ValueError(
                    f"node {node_id} position {i}: unrecognized path "
                    f"element type {type(element).__name__}"
                )

        if has_subtotal and has_total:
            raise ValueError(
                f"node {node_id}: path mixes SubtotalMarker and "
                f"TotalMarker; not supported in v0.1"
            )
        return has_subtotal, has_total


@dataclass
class Table:
    """Result of `freq()` / `tabulate()`.

    The axis trees, body arrays, and per-column metadata describe one
    coherent table and should be treated as a unit. The ``labels`` and
    ``meta`` dictionaries may be updated with presentation metadata such
    as titles, sources, and footnotes. The ``with_*()`` helpers return a new
    table with independent presentation dictionaries while sharing the
    axes, numeric arrays, and aggregation spec. Shared data is not immutable.
    """

    row_axis: Axis
    col_axis: Axis
    body: npt.NDArray[np.float64]
    missing: npt.NDArray[np.uint8]
    value_kinds: tuple[ValueKind, ...]
    formats: tuple[str | None, ...]
    labels: dict[str, str] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)
    _spec: Any = None

    def __post_init__(self) -> None:
        n_rows = len(self.row_axis.leaves())
        n_cols = len(self.col_axis.leaves())
        if self.body.shape != (n_rows, n_cols):
            raise ValueError(
                f"body shape {self.body.shape} doesn't match axis leaves "
                f"({n_rows} rows x {n_cols} cols)"
            )
        if self.missing.shape != self.body.shape:
            raise ValueError(
                f"missing shape {self.missing.shape} != body shape {self.body.shape}"
            )
        if len(self.value_kinds) != n_cols:
            raise ValueError(
                f"value_kinds length {len(self.value_kinds)} != {n_cols} col leaves"
            )
        if len(self.formats) != n_cols:
            raise ValueError(
                f"formats length {len(self.formats)} != {n_cols} col leaves"
            )

    def _with_metadata(self, **updates: Any) -> Table:
        meta = deepcopy(self.meta)
        meta.update(deepcopy(updates))
        return replace(self, meta=meta, labels=deepcopy(self.labels))

    def with_title(self, title: str | None) -> Table:
        """Return a new table with a replacement title; None clears it.

        Presentation dictionaries are deep-copied; axes and data arrays
        are shared with the original table.
        """
        if title is not None and not isinstance(title, str):
            raise TypeError("title must be a string or None")
        return self._with_metadata(title=title)

    def with_source(self, source: str | None) -> Table:
        """Return a new table with a replacement source; None clears it."""
        if source is not None and not isinstance(source, str):
            raise TypeError("source must be a string or None")
        return self._with_metadata(source=source)

    def with_footnote(
        self, note: str | Sequence[str], *, append: bool = True
    ) -> Table:
        """Return a new table with one or more footnotes.

        A string is one note; a sequence is copied to a list. Append by
        default, or replace all notes with append=False. An empty sequence
        with append=False clears the notes. Existing string metadata is
        normalized as a single note when appending.
        """
        def normalize(value: str | Sequence[str]) -> list[str]:
            if isinstance(value, str):
                return [value]
            if isinstance(value, (bytes, bytearray)) or not isinstance(value, Sequence) or any(
                not isinstance(item, str) for item in value
            ):
                raise TypeError("footnotes must be a string or a sequence of strings")
            return list(value)

        if not isinstance(append, bool):
            raise TypeError("append must be a bool")
        notes = normalize(note)
        if append:
            existing = self.meta.get("footnotes")
            notes = ([] if existing is None else normalize(existing)) + notes
        return self._with_metadata(footnotes=notes)

    def to_text(self, **kwargs: Any) -> str:
        """Plain-text render. Convenience wrapper around `proctab.render.text.render_text`."""
        from proctab.render.text import render_text
        return render_text(self, **kwargs)

    def _repr_html_(self) -> str:
        """Jupyter / IPython auto-render hook. Returns an HTML fragment.

        Notebooks call this automatically when a `Table` is the last
        expression in a cell. For programmatic export use `to_html(...)`;
        for an embeddable fragment via the function API call
        `proctab.render.html.render_html(table, standalone=False)`.
        """
        from proctab.render.html import render_html
        return render_html(self, standalone=False)

    def to_pandas(self):
        """Long-format pandas DataFrame export.

        Schema: one column per row dim + one per col dim + `_value`,
        `_missing_reason`, `_row_role`, `_col_role`, `_row_leaf_id`,
        `_col_leaf_id`. All fixed columns use a leading underscore
        so user-supplied dim names like `value` don't collide. A dim
        named after one of the reserved columns raises `ValueError`.
        See docs/TABLE_MODEL.md#dataframe-export.

        Lazy-imports pandas so this method is only callable in
        environments that have it installed.
        """
        import pandas as pd

        from proctab._export import _build_long_format_columns

        return pd.DataFrame(_build_long_format_columns(self))

    def to_polars(self):
        """Long-format polars DataFrame export. Same schema as `to_pandas`."""
        import polars as pl

        from proctab._export import _build_long_format_columns

        return pl.DataFrame(_build_long_format_columns(self))

    def to_html(
        self, path: str | os.PathLike[str] | None = None
    ) -> str | None:
        """Render to standalone HTML.

        Always produces a full HTML5 document (DOCTYPE + head + body +
        embedded styling). For an embeddable fragment, rely on
        `_repr_html_()` in notebooks or call
        `proctab.render.html.render_html(table, standalone=False)` directly.

        If `path` is None (default), returns the HTML string.
        If `path` is given (str or os.PathLike), writes the HTML to that
        file and returns None — matches the `pandas.DataFrame.to_csv()`
        convention.
        """
        from proctab.render.html import render_html
        html = render_html(self, standalone=True)
        if path is None:
            return html
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        return None

    def to_excel(
        self,
        path: str | os.PathLike[str],
        *,
        sheet: str = "Sheet1",
    ) -> None:
        """Render to an `.xlsx` file at `path` via openpyxl.

        `sheet` becomes the worksheet name and must satisfy Excel's
        rules (1-31 characters, no `\\ / ? * [ ] :`); violations raise
        `ValueError` deterministically — even when openpyxl is absent.
        See docs/EXCEL_RENDERER.md for what the file contains; the
        layout, format-code, and styling contracts are locked in
        docs/design/EXCEL_RENDERER.md.

        openpyxl is an optional extra. Install via
        `pip install proctab[excel]`; a missing install raises
        `ImportError` with that install command in the message.
        """
        from proctab.render.excel import render_excel

        render_excel(self, path, sheet=sheet)
