# `freq()`

Counts and percentages for one categorical column, or a crosstab of two.

```python
import pandas as pd
import proctab as pt

df = pd.DataFrame({"region": ["West", "West", "West", "East", "East", "East"]})
print(pt.freq(df, "region").to_text())
```

```text
                     N          Pct         CumN        Cum%
────────────────────────────────────────────────────────────────
East                       3       50.0%           3       50.0%
West                       3       50.0%           6      100.0%
────────────────────────────────────────────────────────────────
Total                      6      100.0%           6      100.0%
```

For a walk-through with interpretation, see the
[worked examples](WORKED_EXAMPLES.md#1-survey-responses-frequencies-and-crosstabs).

## Signature

```python
pt.freq(
    data,
    *keys,
    totals=True,
    observed=True,
    dropna=False,
    levels=None,
    label=None,
)
```

It returns a [`Table`](TABLE_MODEL.md).

| Argument | Meaning |
| --- | --- |
| `data` | A pandas DataFrame or an eager Polars DataFrame. A Polars `LazyFrame` raises `TypeError`; call `.collect()` first. |
| `*keys` | One or two column names. One gives a frequency table. Two give a crosstab with the first as rows and the second as columns. |
| `totals` | Include the Total row, and for a crosstab the Total column. Default `True`. |
| `observed` | `True` (default) shows only categories that occur in the data. `False` shows every category listed in `levels=`, including ones with no records. |
| `dropna` | `False` (default) counts nulls in a key column as a "Missing" category. `True` drops those records. |
| `levels` | Category order and domain per key, such as `{"region": ["West", "East"]}`. See [Category order and `levels=`](#category-order-and-levels). |
| `label` | Display names for key columns, such as `{"region": "Sales Region"}`. See [Labels](#labels). |

Keys can be passed as separate arguments or as one list. These are
equivalent:

```python
pt.freq(df, "region", "product")
pt.freq(df, ["region", "product"])
```

Mixing the two forms, as in `pt.freq(df, ["region"], "product")`, raises
`TypeError`.

`weight=` and `test=` are reserved for weighted frequencies and statistical
tests. Passing either raises `NotImplementedError`. See the
[roadmap](../ROADMAP.md#planned-for-v02).

## Statistics

The statistics are fixed. You cannot choose a subset yet.

**One key**

| Header | Meaning |
| --- | --- |
| `N` | Number of records in the category. |
| `Pct` | `N` as a percentage of all counted records. |
| `CumN` | Running total of `N` down the displayed categories. |
| `Cum%` | Running total of `Pct`. |

Cumulative statistics follow the displayed order, so they are only
meaningful when that order is. Set it with `levels=`.

**Two keys**

Each row and column combination shows four numbers.

| Header | Meaning |
| --- | --- |
| `N` | Number of records in the combination. |
| `Row%` | `N` as a percentage of the row's total. |
| `Col%` | `N` as a percentage of the column's total. |
| `Tot%` | `N` as a percentage of all counted records. |

The Total row and Total column show the same four statistics. Some of those
are 100% by definition, such as `Row%` in the Total column.

### Percentages are on a 0 to 100 scale

`freq()` stores 75% as `75.0`, not `0.75`. The same value appears in
`table.body` and in DataFrame exports. Divide by 100 if a later calculation
expects proportions.

## Category order and `levels=`

Without `levels=`, categories appear in sorted order.

`levels=` does two things for the keys it names:

- It sets the display order.
- It limits the table to the listed categories. Records whose value is not
  listed are left out of every count and percentage, including the totals.

```python
pt.freq(df, "answer", levels={"answer": ["Yes", "No"]})
```

To show a category that has no records, list it in `levels=` and pass
`observed=False`. Its `N` and `Pct` cells are blank, not zero.

`observed=False` requires `levels=` for every key. proctab does not yet read
the category list from a pandas `Categorical` or Polars `Enum` column.

## Nulls in a key column

By default a null key value is counted in a category labelled "Missing",
shown after the other categories and before Total. This keeps data-quality
problems visible. Pass `dropna=True` to exclude those records instead.

A crosstab combination with no records has blank cells. That is different
from a null key: see [missing cells](TABLE_MODEL.md#missing-cells).

## Labels

`label={"region": "Sales Region"}` puts "Sales Region" in the top-left
corner above the row categories, in text, HTML, and Excel output.

Only the row key's label is displayed. A label for the column key of a
crosstab is stored on the table but not rendered yet. Category values cannot
be relabelled through `label=`; rename them in the DataFrame first.

## Errors

| Situation | Raises |
| --- | --- |
| No keys, three or more keys, or the same key twice | `ValueError`. For three or more dimensions, use [`tabulate()`](TABULATE_API.md). |
| Keys passed as both a list and separate arguments | `TypeError` |
| `data` is not a pandas or eager Polars DataFrame | `TypeError` |
| A key column is not in `data` | `KeyError`, listing the available columns |
| A key column is named `_metric` or `_stat` | `ValueError`. These names are used for the generated statistic dimensions. Rename the column. |
| `observed=False` without `levels=` for a key | `ValueError` |
| `weight=` or `test=` supplied | `NotImplementedError` |
| A key column contains `Decimal("sNaN")` | `ValueError` naming the column and row. A quiet `Decimal("NaN")` is accepted. |

An empty DataFrame is not an error. It returns a table with no rows.

## Related pages

- [The `Table` object](TABLE_MODEL.md): titles, export, and reading values.
- [`tabulate()`](TABULATE_API.md): sums, means, and other statistics of
  numeric columns.
