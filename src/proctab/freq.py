"""`freq()` — frequency tables and crosstabs. See docs/design/FREQ_API.md for design.

Public entry point: `freq(data, *keys, **kwargs)`.

Internal pipeline (also importable for testing):
- `FreqSpec` (F1) + `_parse_freq_args()` (F2): parsed/validated args
- `_engine.wrap()` (F3): narwhals adapter for pandas/polars input
- `CountResult` + `aggregate_counts()` (F4a): raw counts
- `PercentResult` + `derive_percentages()` (F4b): final body + missing
- `AxisBuildResult` + `build_axes()` (F5): Axis structures
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import narwhals.stable.v1 as nw
import numpy as np

from proctab._categories import (
    normalize as _normalize,
)
from proctab._categories import (
    reject_signaling_nan,
    resolve_categories,
)
from proctab._engine import wrap
from proctab.model import (
    Axis,
    Category,
    Dimension,
    MissingReason,
    Node,
    Table,
    TotalMarker,
    ValueKind,
)

_RESERVED_KEY_NAMES = frozenset({"_metric", "_stat"})
"""Synthetic col-axis dim names produced by `freq()` (always `_stat`,
in both one- and two-way tables). Mirrors tabulate's `_RESERVED_DIM_NAMES`
— a user key with one of these names would collide with the synthetic
col dim and break DataFrame export. Rejected up front."""


def _reject_reserved_keys(keys: tuple[str, ...]) -> None:
    """Raise if any user key is a reserved synthetic-dim name."""
    offenders = sorted({k for k in keys if k in _RESERVED_KEY_NAMES})
    if offenders:
        raise ValueError(
            f"freq() keys contain reserved synthetic-dim name(s): "
            f"{offenders}. '_metric' and '_stat' are reserved for the "
            f"internal col-axis dim names that freq() and tabulate() "
            f"add to every output Table. Rename the source column(s) "
            f"(e.g., df = df.rename(columns={{'_stat': 'stat_id'}})) "
            f"before calling freq()."
        )


def _fresh_alias(existing: Sequence[str], base: str) -> str:
    """Return an internal aggregation alias that cannot collide with data columns."""
    used = set(existing)
    alias = base
    i = 1
    while alias in used:
        alias = f"{base}{i}"
        i += 1
    return alias


@dataclass(frozen=True)
class FreqSpec:
    """Parsed and validated `freq()` arguments. Internal — not part of the public API.

    `levels` and `label` are stored as Mappings; their immutability is by
    intent only (Python doesn't enforce dict immutability inside frozen
    dataclasses). Downstream code must not mutate them.
    """

    keys: tuple[str, ...]
    totals: bool = True
    observed: bool = True
    dropna: bool = False
    levels: Mapping[str, Sequence[Any]] | None = None
    label: Mapping[str, str] | None = None


def _parse_freq_args(
    *keys: str | Sequence[str],
    totals: bool = True,
    observed: bool = True,
    dropna: bool = False,
    levels: Mapping[str, Sequence[Any]] | None = None,
    label: Mapping[str, str] | None = None,
    weight: str | None = None,
    test: str | None = None,
) -> FreqSpec:
    """Normalize and validate `freq()` arguments into a `FreqSpec`.

    Raises on any structural problem (bad key forms, reserved kwargs, etc.).
    A successful return guarantees the spec is structurally valid; whether
    the named columns actually exist in a DataFrame is checked later, during
    aggregation.
    """
    if weight is not None:
        raise NotImplementedError(
            "weight= is reserved for weighted frequencies in v0.2 and is not "
            "implemented in v0.1."
        )
    if test is not None:
        raise NotImplementedError(
            "test= is reserved for statistical tests (chi-square, Fisher's, "
            "Cramér's V) in v0.2 and is not implemented in v0.1."
        )

    normalized = _normalize_keys(keys)

    if not 1 <= len(normalized) <= 2:
        raise ValueError(
            f"freq() supports one- or two-way tables only in v0.1; got "
            f"{len(normalized)} keys. Use tabulate() for higher-dimensional "
            f"aggregations."
        )

    if len(set(normalized)) != len(normalized):
        raise ValueError(
            f"freq() keys must be unique; got {list(normalized)}."
        )

    _reject_reserved_keys(normalized)

    if levels is not None:
        extra = set(levels) - set(normalized)
        if extra:
            raise ValueError(
                f"freq() levels= contains keys not in grouping columns: "
                f"{sorted(extra)}. levels= keys must be a subset of "
                f"{sorted(normalized)}."
            )
        for k, v in levels.items():
            if isinstance(v, str) or not isinstance(v, (list, tuple)):
                raise TypeError(
                    f"freq() levels[{k!r}] must be a list or tuple; got "
                    f"{type(v).__name__}."
                )
            normalized_levels = [_normalize(level) for level in v]
            if len(set(normalized_levels)) != len(normalized_levels):
                raise ValueError(
                    f"freq() levels[{k!r}] contains duplicate values; "
                    f"got {list(v)}. Each level value must appear at "
                    f"most once (otherwise leaves with identical paths "
                    f"would share an index, silently misrouting data)."
                )

    if label is not None:
        extra = set(label) - set(normalized)
        if extra:
            raise ValueError(
                f"freq() label= contains keys not in grouping columns: "
                f"{sorted(extra)}. label= keys must be a subset of "
                f"{sorted(normalized)}."
            )

    return FreqSpec(
        keys=normalized,
        totals=totals,
        observed=observed,
        dropna=dropna,
        levels=levels,
        label=label,
    )


def _normalize_keys(keys: tuple) -> tuple[str, ...]:
    """Turn `*keys` varargs into a flat tuple of column names.

    Accepts: single string, single list/tuple of strings, multiple strings.
    Rejects: empty, mixed positional+list, non-string items, empty strings.
    """
    if len(keys) == 0:
        raise ValueError("freq() requires at least one grouping column.")

    if len(keys) == 1:
        first = keys[0]
        if isinstance(first, str):
            if not first:
                raise ValueError("freq() keys must be non-empty strings.")
            return (first,)
        if isinstance(first, (list, tuple)):
            return _validate_key_sequence(first)
        raise TypeError(
            f"freq() key must be a string or list/tuple of strings; got "
            f"{type(first).__name__}."
        )

    if not all(isinstance(k, str) for k in keys):
        raise TypeError(
            "freq() doesn't accept mixed positional and list-of-keys forms. "
            "Pass either freq(df, 'a', 'b') or freq(df, ['a', 'b'])."
        )
    if any(not k for k in keys):
        raise ValueError("freq() keys must be non-empty strings.")
    return tuple(keys)


def _validate_key_sequence(seq: Sequence) -> tuple[str, ...]:
    items = tuple(seq)
    if not items:
        raise ValueError("freq() requires at least one grouping column.")
    if not all(isinstance(k, str) for k in items):
        raise TypeError(
            f"freq() keys in a list must all be strings; got types "
            f"{[type(k).__name__ for k in items]}."
        )
    if any(not k for k in items):
        raise ValueError("freq() keys must be non-empty strings.")
    return items


# === F4a: raw count aggregation ============================================


@dataclass(frozen=True)
class CountResult:
    """Output of `aggregate_counts()` — raw integer counts per cell, with
    ordered category lists per grouping key.

    `counts` shape is `(R,)` for a one-way table and `(R, C)` for a two-way
    crosstab, where `R = len(row_categories)` and `C = len(col_categories)`.
    Marginals are NOT pre-stored; downstream code derives them as
    `counts.sum(axis=...)`. Total rows / columns are likewise NOT included
    here — they're added by F4b/F5 when assembling the final Table.

    A `Category(value=None, label="Missing")` may appear (always last) in
    a categories tuple if the corresponding source column had nulls and
    `dropna=False`.
    """

    row_categories: tuple[Category, ...]
    col_categories: tuple[Category, ...] | None
    counts: np.ndarray


def aggregate_counts(nw_df: nw.DataFrame, spec: FreqSpec) -> CountResult:
    """Compute raw counts per cell from a narwhals-wrapped DataFrame.

    Engine-agnostic: works on whatever native frame the user wrapped via
    `proctab._engine.wrap()`. Honors `spec.dropna`, `spec.levels`, and
    `spec.observed` as defined in docs/design/FREQ_API.md.

    Raises `ValueError` if `spec.observed=False` and no explicit
    `spec.levels[key]` was supplied (Categorical/Enum dtype detection is
    deferred to v0.2).
    """
    keys = list(spec.keys)

    if spec.dropna:
        nw_df = nw_df.drop_nulls(subset=keys)

    row_categories = _resolve_categories(nw_df, keys[0], spec)
    col_categories = (
        _resolve_categories(nw_df, keys[1], spec) if len(keys) == 2 else None
    )

    if col_categories is None:
        counts = _build_counts_1d(nw_df, keys, row_categories)
    else:
        counts = _build_counts_2d(nw_df, keys, row_categories, col_categories)

    return CountResult(
        row_categories=row_categories,
        col_categories=col_categories,
        counts=counts,
    )


def _resolve_categories(
    nw_df: nw.DataFrame, key: str, spec: FreqSpec,
) -> tuple[Category, ...]:
    """Thin freq-specific wrapper around the shared `resolve_categories`."""
    return resolve_categories(
        nw_df, key,
        observed=spec.observed,
        dropna=spec.dropna,
        levels=spec.levels,
    )


def _build_counts_1d(
    nw_df: nw.DataFrame,
    keys: list[str],
    row_categories: tuple[Category, ...],
) -> np.ndarray:
    cat_to_idx = {cat.value: i for i, cat in enumerate(row_categories)}
    counts = np.zeros(len(row_categories), dtype=np.float64)
    count_alias = _fresh_alias(nw_df.columns, "__n__")
    grouped = nw_df.group_by(keys).agg(nw.len().alias(count_alias))
    for row in grouped.iter_rows(named=True):
        value = _normalize(row[keys[0]])
        idx = cat_to_idx.get(value)
        if idx is not None:
            counts[idx] = row[count_alias]
    return counts


def _build_counts_2d(
    nw_df: nw.DataFrame,
    keys: list[str],
    row_categories: tuple[Category, ...],
    col_categories: tuple[Category, ...],
) -> np.ndarray:
    row_idx = {cat.value: i for i, cat in enumerate(row_categories)}
    col_idx = {cat.value: i for i, cat in enumerate(col_categories)}
    counts = np.zeros(
        (len(row_categories), len(col_categories)), dtype=np.float64
    )
    count_alias = _fresh_alias(nw_df.columns, "__n__")
    grouped = nw_df.group_by(keys).agg(nw.len().alias(count_alias))
    for row in grouped.iter_rows(named=True):
        r = row_idx.get(_normalize(row[keys[0]]))
        c = col_idx.get(_normalize(row[keys[1]]))
        if r is not None and c is not None:
            counts[r, c] = row[count_alias]
    return counts


# === F4b: percentage derivation + MissingReason ============================


_ONE_WAY_STATS = (
    Category("N"),
    Category("Pct"),
    Category("CumN"),
    Category("CumPct", label="Cum%"),
)
_ONE_WAY_VALUE_KINDS: tuple[ValueKind, ...] = (
    "count", "percent", "count", "percent",
)
_ONE_WAY_FORMATS = ("{:.0f}", "{:.1f}%", "{:.0f}", "{:.1f}%")

_TWO_WAY_STATS = (
    Category("N"),
    Category("RowPct", label="Row%"),
    Category("ColPct", label="Col%"),
    Category("TotPct", label="Tot%"),
)
_TWO_WAY_VALUE_KINDS: tuple[ValueKind, ...] = (
    "count", "percent", "percent", "percent",
)
_TWO_WAY_FORMATS = ("{:.0f}", "{:.1f}%", "{:.1f}%", "{:.1f}%")


@dataclass(frozen=True)
class PercentResult:
    """Output of `derive_percentages()` — the final body matrix and
    `MissingReason` codes for the freq() Table, plus the metadata F5/F6
    need to build the Axis structure and populate Table attributes.

    `body.shape` is `(R + has_row_total, n_stats)` for one-way or
    `(R + has_row_total, (C + has_col_total) * n_stats)` for two-way,
    where Total rows/cols sit AFTER all data rows/cols.

    `MissingReason` assignment:

    - `NOT_APPLICABLE` — percentage cells whose denominator is zero
      (divide-by-zero protection).
    - `EMPTY` — N cells whose count is zero, and percentage cells whose
      numerator is zero (no source records contributed; the percent would
      compute to 0% but isn't derived from real data).
    - `PRESENT` — everywhere else. For one-way, `CumN` / `CumPct` are
      always PRESENT (they're running aggregates over prior positions,
      not per-cell values, so they're meaningful even at a zero-count
      position).

    Renderers can choose to display EMPTY cells as blank or as "0" per
    their style; the model just records that no records contributed.
    """

    row_categories: tuple[Category, ...]
    col_categories: tuple[Category, ...] | None
    stat_categories: tuple[Category, ...]
    stat_value_kinds: tuple[ValueKind, ...]
    stat_formats: tuple[str, ...]
    has_row_total: bool
    has_col_total: bool
    body: np.ndarray
    missing: np.ndarray


def derive_percentages(counts: CountResult, spec: FreqSpec) -> PercentResult:
    """Compute the final body matrix and MissingReason codes from raw counts.

    Honors `spec.totals` for marginal rows/columns. The Total row/col is
    suppressed when there's no data to total over (R == 0 or, for two-way,
    R == 0 or C == 0).
    """
    if counts.col_categories is None:
        return _derive_one_way(counts, spec)
    return _derive_two_way(counts, spec)


def _derive_one_way(counts: CountResult, spec: FreqSpec) -> PercentResult:
    raw = counts.counts
    n_categories = len(raw)
    n_stats = len(_ONE_WAY_STATS)
    grand_total = float(raw.sum())

    has_row_total = spec.totals and n_categories > 0
    n_rows = n_categories + (1 if has_row_total else 0)

    body = np.zeros((n_rows, n_stats), dtype=np.float64)
    missing = np.zeros((n_rows, n_stats), dtype=np.uint8)

    running = 0.0
    for i in range(n_categories):
        n = float(raw[i])
        running += n
        _set_count(body, missing, i, 0, n)              # N
        body[i, 2] = running                             # CumN (always PRESENT)
        _set_percent(body, missing, i, 1, n,       grand_total)
        _set_percent(body, missing, i, 3, running, grand_total)

    if has_row_total:
        t = n_categories
        _set_count(body, missing, t, 0, grand_total)    # N (EMPTY if grand=0)
        body[t, 2] = grand_total                         # CumN (always PRESENT)
        _set_percent(body, missing, t, 1, grand_total, grand_total)
        _set_percent(body, missing, t, 3, grand_total, grand_total)

    return PercentResult(
        row_categories=counts.row_categories,
        col_categories=None,
        stat_categories=_ONE_WAY_STATS,
        stat_value_kinds=_ONE_WAY_VALUE_KINDS,
        stat_formats=_ONE_WAY_FORMATS,
        has_row_total=has_row_total,
        has_col_total=False,
        body=body,
        missing=missing,
    )


def _derive_two_way(counts: CountResult, spec: FreqSpec) -> PercentResult:
    raw = counts.counts
    n_rows_data, n_cols_data = raw.shape
    n_stats = len(_TWO_WAY_STATS)

    nonempty = n_rows_data > 0 and n_cols_data > 0
    has_row_total = spec.totals and nonempty
    has_col_total = spec.totals and nonempty

    n_row_groups = n_rows_data + (1 if has_row_total else 0)
    n_col_groups = n_cols_data + (1 if has_col_total else 0)

    body = np.zeros((n_row_groups, n_col_groups * n_stats), dtype=np.float64)
    missing = np.zeros_like(body, dtype=np.uint8)

    if not nonempty:
        return PercentResult(
            row_categories=counts.row_categories,
            col_categories=counts.col_categories,
            stat_categories=_TWO_WAY_STATS,
            stat_value_kinds=_TWO_WAY_VALUE_KINDS,
            stat_formats=_TWO_WAY_FORMATS,
            has_row_total=False,
            has_col_total=False,
            body=body,
            missing=missing,
        )

    row_sums = raw.sum(axis=1)
    col_sums = raw.sum(axis=0)
    grand_total = float(raw.sum())

    # Data cells
    for i in range(n_rows_data):
        rs = float(row_sums[i])
        for j in range(n_cols_data):
            n = float(raw[i, j])
            cs = float(col_sums[j])
            base = j * n_stats
            _set_count(body, missing, i, base + 0, n)                    # N
            _set_percent(body, missing, i, base + 1, n, rs)              # Row%
            _set_percent(body, missing, i, base + 2, n, cs)              # Col%
            _set_percent(body, missing, i, base + 3, n, grand_total)     # Tot%

    # Total column (across cols of each data row)
    if has_col_total:
        tc_base = n_cols_data * n_stats
        for i in range(n_rows_data):
            rs = float(row_sums[i])
            _set_count(body, missing, i, tc_base + 0, rs)                # N
            # Row% of Total col = rs/rs ⇒ 100 if rs>0, NA if rs==0.
            # numer == denom so the EMPTY branch is impossible.
            _set_percent(body, missing, i, tc_base + 1, rs, rs)          # Row%
            _set_percent(body, missing, i, tc_base + 2, rs, grand_total) # Col%
            _set_percent(body, missing, i, tc_base + 3, rs, grand_total) # Tot%

    # Total row (across rows of each data col)
    if has_row_total:
        tr = n_rows_data
        for j in range(n_cols_data):
            cs = float(col_sums[j])
            base = j * n_stats
            _set_count(body, missing, tr, base + 0, cs)                  # N
            _set_percent(body, missing, tr, base + 1, cs, grand_total)   # Row%
            # Col% of Total row = cs/cs ⇒ 100 if cs>0, NA if cs==0.
            _set_percent(body, missing, tr, base + 2, cs, cs)            # Col%
            _set_percent(body, missing, tr, base + 3, cs, grand_total)   # Tot%

        # Grand Total cell (Total row × Total col)
        if has_col_total:
            tc_base = n_cols_data * n_stats
            _set_count(body, missing, tr, tc_base + 0, grand_total)      # N
            for s in range(1, n_stats):
                # All Grand Total percent cells = grand/grand ⇒ 100 or NA.
                _set_percent(body, missing, tr, tc_base + s,
                             grand_total, grand_total)

    return PercentResult(
        row_categories=counts.row_categories,
        col_categories=counts.col_categories,
        stat_categories=_TWO_WAY_STATS,
        stat_value_kinds=_TWO_WAY_VALUE_KINDS,
        stat_formats=_TWO_WAY_FORMATS,
        has_row_total=has_row_total,
        has_col_total=has_col_total,
        body=body,
        missing=missing,
    )


def _set_percent(
    body: np.ndarray,
    missing: np.ndarray,
    i: int,
    j: int,
    numerator: float,
    denominator: float,
) -> None:
    """Write `numerator / denominator * 100` to body[i, j], or flag the
    cell as a MissingReason. Centralizes the missing/percent contract:

    - denominator <= 0 → NOT_APPLICABLE (divide-by-zero protection)
    - numerator == 0 (with denominator > 0) → EMPTY (no source records
      contributed; the value would be 0% but it's not derived from data)
    - otherwise → PRESENT, value = numer / denom * 100
    """
    if denominator <= 0:
        missing[i, j] = MissingReason.NOT_APPLICABLE
    elif numerator == 0:
        missing[i, j] = MissingReason.EMPTY
    else:
        body[i, j] = numerator / denominator * 100.0


def _set_count(
    body: np.ndarray,
    missing: np.ndarray,
    i: int,
    j: int,
    count: float,
) -> None:
    """Write a count to body[i, j]; flag EMPTY if the count is zero
    (no source records contributed)."""
    body[i, j] = count
    if count == 0:
        missing[i, j] = MissingReason.EMPTY


# === F5: axis construction =================================================


@dataclass(frozen=True)
class AxisBuildResult:
    """Row + col Axes assembled from a `PercentResult`, plus per-col-leaf
    `value_kinds` and `formats` (expanded from per-stat metadata by tiling
    across column groups for two-way tables).

    F6 takes this plus the `body` / `missing` matrices from `PercentResult`
    and assembles the final `Table`.
    """

    row_axis: Axis
    col_axis: Axis
    value_kinds: tuple[ValueKind, ...]
    formats: tuple[str | None, ...]


def build_axes(percents: PercentResult, spec: FreqSpec) -> AxisBuildResult:
    """Build validated row + col Axes from a `PercentResult` and spec.

    Calls `Axis.validate()` on both outputs, so a successful return means
    the axes satisfy every docs/design/TABLE_MODEL.md invariant — including the
    positional-path / role-marker / span / depth checks. F6 can trust the
    Axis shapes without re-checking.
    """
    row_axis = _build_row_axis(percents, spec)
    if percents.col_categories is None:
        col_axis = _build_col_axis_one_way(percents)
    else:
        col_axis = _build_col_axis_two_way(
            percents, spec, percents.col_categories,
        )

    row_axis.validate()
    col_axis.validate()

    value_kinds, formats = _expand_per_col_leaf(percents)

    return AxisBuildResult(
        row_axis=row_axis,
        col_axis=col_axis,
        value_kinds=value_kinds,
        formats=formats,
    )


def _build_row_axis(percents: PercentResult, spec: FreqSpec) -> Axis:
    key = spec.keys[0]
    label = (spec.label or {}).get(key)
    row_dim = Dimension(
        name=key,
        kind="category",
        categories=percents.row_categories,
        observed=spec.observed,
        label=label,
    )

    leaves: list[Node] = [
        Node(path=(cat,), depth=1, span=1, role="data")
        for cat in percents.row_categories
    ]
    if percents.has_row_total:
        leaves.append(
            Node(path=(TotalMarker(),), depth=1, span=1,
                 role="total", label="Total")
        )

    tree = Node(
        path=(),
        depth=0,
        span=sum(leaf.span for leaf in leaves),
        role="data",
        children=tuple(leaves),
    )
    return Axis(dims=(row_dim,), tree=tree)


def _build_col_axis_one_way(percents: PercentResult) -> Axis:
    stat_dim = Dimension(
        name="_stat",
        kind="stat",
        categories=percents.stat_categories,
    )
    leaves = tuple(
        Node(path=(stat,), depth=1, span=1, role="data")
        for stat in percents.stat_categories
    )
    tree = Node(
        path=(),
        depth=0,
        span=sum(leaf.span for leaf in leaves),
        role="data",
        children=leaves,
    )
    return Axis(dims=(stat_dim,), tree=tree)


def _build_col_axis_two_way(
    percents: PercentResult,
    spec: FreqSpec,
    col_categories: tuple[Category, ...],
) -> Axis:
    """Build the col axis for a two-way table.

    `col_categories` is passed in rather than read off `percents` because
    it is only non-None for two-way results; the caller has already
    established that.
    """
    col_key = spec.keys[1]
    col_label = (spec.label or {}).get(col_key)
    col_dim = Dimension(
        name=col_key,
        kind="category",
        categories=col_categories,
        observed=spec.observed,
        label=col_label,
    )
    stat_dim = Dimension(
        name="_stat",
        kind="stat",
        categories=percents.stat_categories,
    )

    branches: list[Node] = []
    for cat in col_categories:
        stat_leaves = tuple(
            Node(path=(cat, stat), depth=2, span=1, role="data")
            for stat in percents.stat_categories
        )
        branches.append(Node(
            path=(cat,),
            depth=1,
            span=sum(leaf.span for leaf in stat_leaves),
            role="data",
            children=stat_leaves,
        ))

    if percents.has_col_total:
        total_marker = TotalMarker()
        stat_leaves = tuple(
            Node(path=(total_marker, stat), depth=2, span=1, role="total")
            for stat in percents.stat_categories
        )
        branches.append(Node(
            path=(total_marker,),
            depth=1,
            span=sum(leaf.span for leaf in stat_leaves),
            role="total",
            label="Total",
            children=stat_leaves,
        ))

    tree = Node(
        path=(),
        depth=0,
        span=sum(b.span for b in branches),
        role="data",
        children=tuple(branches),
    )
    return Axis(dims=(col_dim, stat_dim), tree=tree)


def _expand_per_col_leaf(
    percents: PercentResult,
) -> tuple[tuple[ValueKind, ...], tuple[str | None, ...]]:
    """Expand per-stat value_kinds/formats to per-col-leaf.

    One-way: same as per-stat (col leaves = stat leaves).
    Two-way: tiled across (n col cats + optional Total col) groups.
    """
    if percents.col_categories is None:
        return percents.stat_value_kinds, tuple(percents.stat_formats)

    n_col_groups = len(percents.col_categories) + (
        1 if percents.has_col_total else 0
    )
    value_kinds = percents.stat_value_kinds * n_col_groups
    formats: tuple[str | None, ...] = percents.stat_formats * n_col_groups
    return value_kinds, formats


# === F6: public API ========================================================


def freq(
    data: Any,
    *keys: str | Sequence[str],
    totals: bool = True,
    observed: bool = True,
    dropna: bool = False,
    levels: Mapping[str, Sequence[Any]] | None = None,
    label: Mapping[str, str] | None = None,
    weight: str | None = None,
    test: str | None = None,
) -> Table:
    """Frequency table or two-way crosstab from a pandas or polars DataFrame.

    See docs/FREQ_API.md for the user reference and
    docs/design/FREQ_API.md for the design. Composes the F1–F5 internal
    pipeline; no business logic of its own.

    Args:
        data: A pandas or polars (eager) DataFrame.
        *keys: One or two grouping column names. Accepts positional
            strings or a single list/tuple. Mixing forms raises TypeError.
        totals: If True (default), include marginal Total row (and Total
            column for two-way crosstabs).
        observed: If True (default), only categories appearing in the data
            become leaves. If False, the full domain must be supplied via
            `levels=` for each grouping key.
        dropna: If True, drop rows with null values in any grouping
            column. If False (default), nulls become a synthetic "Missing"
            category appended last.
        levels: Optional per-key override of category order or domain
            (`{"region": ["W", "E", ...]}`). Required for `observed=False`.
        label: Optional display-name overrides for dimension names
            (`{"region": "Sales Region"}`). Row-dim labels render in
            the corner cell of every built-in renderer; col-dim labels
            are stored on the model and render in v0.2 (see
            docs/design/DIMENSION_LABELS.md).
        weight: RESERVED for weighted frequencies in v0.2; raises
            NotImplementedError if non-None.
        test: RESERVED for statistical tests (chi-square, Fisher's,
            Cramér's V) in v0.2; raises NotImplementedError if non-None.

    Returns:
        A `Table` with the row Axis built from the first key, the column
        Axis carrying the `_stat` dimension (and the second key for
        two-way), and a body matrix of counts and percentages.

    Raises:
        ValueError: invalid argument combinations (no keys, 3+ keys,
            duplicate keys, `observed=False` without `levels=`, etc.), or
            a grouping column containing `Decimal("sNaN")` — a signaling
            NaN cannot be grouped, and is reported rather than silently
            treated as missing (quiet `Decimal("NaN")` is fine).
        TypeError: mixed positional/list key forms or non-DataFrame input.
        KeyError: a named grouping column is not present in `data`.
        NotImplementedError: `weight=` or `test=` supplied (v0.2 features).

    Example:
        >>> import pandas as pd
        >>> import proctab as pt
        >>> df = pd.DataFrame({"region": ["W", "W", "E", "E", "S"]})
        >>> table = pt.freq(df, "region")
        >>> print(table.to_text())  # doctest: +SKIP
    """
    spec = _parse_freq_args(
        *keys,
        totals=totals,
        observed=observed,
        dropna=dropna,
        levels=levels,
        label=label,
        weight=weight,
        test=test,
    )
    nw_df = wrap(data, required_columns=spec.keys)
    # Aggregation is the only step that reads column values, so it is the
    # only one that can trip over a signaling Decimal NaN.
    with reject_signaling_nan(nw_df, spec.keys):
        counts = aggregate_counts(nw_df, spec)
    percents = derive_percentages(counts, spec)
    axes = build_axes(percents, spec)

    return Table(
        row_axis=axes.row_axis,
        col_axis=axes.col_axis,
        body=percents.body,
        missing=percents.missing,
        value_kinds=axes.value_kinds,
        formats=axes.formats,
    )
