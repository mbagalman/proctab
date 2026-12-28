"""Executive-ready frequency tables and crosstabs.

The public API provides pandas/Polars-backed aggregation, a structured table
model, and plain-text, HTML, and Excel renderers.
"""

__version__ = "0.2.0.dev0"

from proctab.freq import freq
from proctab.model import (
    Axis,
    Category,
    Dimension,
    DimensionKind,
    Marker,
    MissingReason,
    Node,
    NodeRole,
    PathElement,
    SubtotalMarker,
    Table,
    TotalMarker,
    ValueKind,
)
from proctab.render.excel import render_excel
from proctab.render.html import render_html
from proctab.render.text import render_text
from proctab.tabulate import tabulate

__all__ = [
    "__version__",
    "Axis",
    "Category",
    "Dimension",
    "DimensionKind",
    "Marker",
    "MissingReason",
    "Node",
    "NodeRole",
    "PathElement",
    "SubtotalMarker",
    "Table",
    "TotalMarker",
    "ValueKind",
    "freq",
    "render_excel",
    "render_html",
    "render_text",
    "tabulate",
]
