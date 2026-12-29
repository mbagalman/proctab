# `tabulate()`

Summary statistics of numeric columns, grouped by one or two row dimensions
and optionally one column dimension, with subtotals and a grand total.

```python
import pandas as pd
import proctab as pt

sales = pd.DataFrame(
    {
        "region": ["West", "West", "West", "East", "East", "East"],
        "quarter": ["Q1", "Q2", "Q1", "Q1", "Q2", "Q2"],
        "revenue": [120.0, 180.0, 90.0, 200.0, 60.0, 150.0],
    }
)

table = pt.tabulate(
    sales,
    rows="region",
    cols="quarter",
    values={"revenue": ["sum", "mean"]},
)
print(table.to_text())
```

```text
                           Q1                      Q2                    Total
                        revenue                 revenue                 revenue
                    sum         mean        sum         mean        sum         mean
────────────────────────────────────────────────────────────────────────────────────────
East                     200      200.00         210      105.00         410      136.67
West                     210      105.00         180      180.00         390      130.00
────────────────────────────────────────────────────────────────────────────────────────
Total                    410      136.67         390      130.00         800      133.33
```

For a walk-through with subtotals, see the
[worked examples](WORKED_EXAMPLES.md#2-sales-summaries-subtotals-and-a-grand-total).

## Signature

```python
pt.tabulate(
    data,
    *,
    rows,
    values,
    cols=(),
    subtotals=None,
    totals=True,
    observed=True,
    dropna=False,
    levels=None,
    label=None,
)
```

Every argument after `data` must be passed by keyword. `rows` and `values`
are required. It returns a [`Table`](TABLE_MODEL.md).

| Argument | Meaning |
| --- | --- |
| `data` | A pandas DataFrame or an eager Polars DataFrame. A Polars `LazyFrame` raises `TypeError`; call `.collect()` first. |
| `rows` | One or two column names to group rows by: `"region"` or `["region", "product"]`. With two, the second nests under the first. |
| `cols` | Zero or one column name to spread across the columns. |
| `values` | Which numeric columns to summarize and how. See [`values=`](#values). |
| `subtotals` | A row dimension to subtotal at. See [Subtotals and totals](#subtotals-and-totals). |
| `totals` | Include the grand total row, and the Total column when `cols` is set. Default `True`. |
| `observed` | `True` (default) shows only categories that occur in the data. `False` shows every category listed in `levels=`. |
| `dropna` | `False` (default) groups nulls in a row or column dimension under "Missing". `True` drops those records. |
| `levels` | Category order and domain per dimension, such as `{"region": ["West", "East"]}`. |
| `label` | Display names for dimension columns, such as `{"region": "Sales Region"}`. |

`weight=` and `test=` are reserved for weighted statistics and statistical
tests. Passing either raises `NotImplementedError`. See the
[roadmap](../ROADMAP.md#planned-for-v02).

## `values=`

A mapping from metric column to one statistic or a list of statistics:

```python
values={"revenue": "sum"}
values={"revenue": ["sum", "mean"]}
values={"revenue": ["sum", "mean"], "margin": ["mean"]}
```

A bare column name is shorthand for its sum (unreleased; on `main` only):

```python
values="revenue"   # same as values={"revenue": ["sum"]}
```

### Statistics

Names are case-sensitive.

| Name | Result | Displayed as |
| --- | --- | --- |
| `sum` | Sum of the non-null values | `1,234` |
| `mean` | Arithmetic mean of the non-null values | `1,234.50` |
| `count` | Number of non-null values of the metric. This is not the number of records. | `1,234` |
| `min` | Smallest non-null value | `1,234` |
| `max` | Largest non-null value | `1,234` |
| `median` | Median of the non-null values | `1,234.50` |

The display formats are fixed for now. `sum`, `min`, and `max` round to
whole numbers on screen; the stored values keep full precision.

### Column order

Columns appear in the order you write them. Metrics follow the order of the
mapping, and each metric's statistics follow the order of its list. All of a
metric's statistics sit together under that metric's header, so
`{"revenue": ["sum", "mean"], "margin": ["mean"]}` gives revenue sum, revenue
mean, margin mean.

When `cols` is set, that whole group repeats under each column category.

Statistics of different metrics cannot be interleaved, and a list of
`(metric, statistic)` pairs is not accepted.

## Subtotals and totals

With two row dimensions, `subtotals` adds a subtotal row after each category
of the outer dimension:

```python
pt.tabulate(
    sales,
    rows=["region", "product"],
    values={"revenue": ["sum", "mean"]},
    subtotals="region",
)
```

This adds a "West Subtotal" row covering every product in West, and so on.
`subtotals` must name the outer row dimension. Naming the inner one raises
`ValueError`, because each row is already that dimension's value.

`totals=True` adds a grand total row. When `cols` is set it also adds a Total
column. There are no subtotals across columns.

### Subtotals and totals are computed from the source records

A subtotal mean is the mean of all records in the group. It is not the
average of the means shown above it. The same applies to `median`, `min`,
`max`, and `count`. This is why a subtotal can differ from what you would get
by combining the displayed rows, and it is the correct figure. The
[worked example](WORKED_EXAMPLES.md#2-sales-summaries-subtotals-and-a-grand-total)
shows a case with the arithmetic.

## Category order, `levels=`, and `observed=`

Without `levels=`, categories appear in sorted order.

`levels=` sets the display order for the dimensions it names. It also limits
the table to the listed categories: records with any other value are left
out, including from subtotals and totals.

To show a category that has no records, list it in `levels=` and pass
`observed=False`. `observed=False` requires `levels=` for every row and
column dimension. proctab does not yet read the category list from a pandas
`Categorical` or Polars `Enum` column.

## Nulls and blank cells

**Nulls in a row or column dimension.** These records are grouped under a
"Missing" category, shown last. Pass `dropna=True` to drop them.

**Nulls in a metric.** Every statistic skips them. A mean is taken over the
non-null values only.

Cells that have no number show a marker instead:

| Cell shows | Meaning |
| --- | --- |
| blank | No records fall in this combination. |
| `·` | Records exist, but every value of the metric is null. |

`count` is the exception to the second row: with records present and every
value null, it shows `0`, which is the true count. `sum` shows `·` in that
case, not `0`, so a group with no data cannot be mistaken for a group that
sums to zero.

The markers and their codes are described under
[missing cells](TABLE_MODEL.md#missing-cells).

## Labels

`label={"region": "Sales Region"}` shows "Sales Region" in the top-left
corner above the row labels, in text, HTML, and Excel output. With two row
dimensions the corner shows both, such as `Sales Region / product`.

Labels for the `cols` dimension are stored on the table but not rendered
yet. Metric and statistic headers always show the column name and statistic
name.

## Limits

- At most two row dimensions and one column dimension.
- Subtotals on rows only.
- A fixed set of six statistics, with fixed display formats.
- `observed` applies to all dimensions at once.

## Errors

| Situation | Raises |
| --- | --- |
| `rows` empty, more than two row dimensions, or more than one column dimension | `ValueError` |
| `values` empty, or a metric with an empty statistic list | `ValueError` |
| Unknown statistic name | `ValueError`, listing the supported names |
| The same statistic twice for one metric | `ValueError` |
| `values` is a list of pairs, or any type other than a string or mapping | `TypeError` |
| `"weighted_mean"` as a statistic, or `weight=` or `test=` supplied | `NotImplementedError` |
| `subtotals` names a column not in `rows`, or the inner row dimension | `ValueError` |
| A row, column, or metric column is not in `data` | `KeyError`, listing the available columns |
| A column is named `_metric` or `_stat` | `ValueError`. These names are used for the generated header dimensions. Rename the column. |
| `observed=False` without `levels=` for a dimension | `ValueError` |
| `data` is not a pandas or eager Polars DataFrame | `TypeError` |
| A column contains `Decimal("sNaN")` | `ValueError` naming the column and row |

A non-numeric metric column is not checked in advance. The error comes from
pandas or Polars and its wording varies.

An empty DataFrame is not an error. It returns a table with no rows and no
grand total.

## Related pages

- [The `Table` object](TABLE_MODEL.md): titles, export, and reading values.
- [`freq()`](FREQ_API.md): counts and percentages of categorical columns.
