"""Axis-tree and label helpers shared by the built-in renderers.

The text, HTML, and Excel renderers each walk the same `Axis` trees and
resolve the same corner label from the same locked spec
(docs/design/DIMENSION_LABELS.md). Keeping one copy here means a spec change
lands in one place instead of drifting between three.

Deliberately NOT shared: `_node_label`. Each renderer formats markers to
its own convention — text writes `"(West subtotal)"` / `"(total)"` while
HTML and Excel write `"West Subtotal"` / `"Total"` — so unifying it would
silently change rendered output. It stays per-renderer on purpose.

Internal — not part of the public API.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any

from proctab.model import Node, Table


def corner_label(table: Table) -> str:
    """Resolve the corner-cell text per docs/design/DIMENSION_LABELS.md.

    Each row category dim resolves via ``table.labels[dim.name]`` (the
    post-construction override) falling back to ``Dimension.label``.
    Blank when nothing resolves; once any dim resolves, every dim
    contributes (resolved label, else its name), joined with " / ".
    """
    dims = [d for d in table.row_axis.dims if d.kind == "category"]
    resolved = [table.labels.get(d.name) or d.label for d in dims]
    if not any(resolved):
        return ""
    return " / ".join(
        r or d.name for r, d in zip(resolved, dims, strict=True)
    )


def footnotes(meta: Mapping[str, Any]) -> list[str]:
    """Return ``meta["footnotes"]`` as a list of notes.

    A bare string is one note, matching `Table.with_footnote`. Without
    this, a renderer iterating the value would emit one line per
    character. Missing or empty metadata yields an empty list.
    """
    notes = meta.get("footnotes")
    if not notes:
        return []
    if isinstance(notes, str):
        return [notes]
    return list(notes)


def nodes_at_depth(root: Node, depth: int) -> list[Node]:
    """Every node at the given semantic depth, left to right.

    `Node.depth` is the dim level a node lives at, not its position in
    the tree, so this cannot be a fixed number of hops from the root.
    """
    if root.depth == depth:
        return [root]
    if root.children is None:
        return []
    out: list[Node] = []
    for child in root.children:
        out.extend(nodes_at_depth(child, depth))
    return out


def walk_nonroot(node: Node) -> Iterator[Node]:
    """Pre-order traversal yielding every non-root node (interior + leaf)."""
    if node.depth > 0:
        yield node
    if node.children is not None:
        for child in node.children:
            yield from walk_nonroot(child)
