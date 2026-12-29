# The `Table` object

[`freq()`](FREQ_API.md) and [`tabulate()`](TABULATE_API.md) both return a
`Table`. It holds the computed numbers together with the row and column
structure, so one result can be printed, written to HTML or Excel, or
exported as a DataFrame.

A `Table` is a snapshot. It does not keep a reference to your DataFrame, and
changing the DataFrame afterwards does not change the table.

## Output methods

| Method | Result |
| --- | --- |
| `table.to_text()` | A plain-text string. `to_text(col_width=8)` narrows the columns from the default 12 characters. |
| `table.to_html()` | A standalone HTML document as a string. `to_html(path)` writes it to a file. See [HTML output](HTML_RENDERER.md). |
| `table.to_excel(path, sheet="Sheet1")` | A formatted `.xlsx` file. Needs the `excel` extra. See [Excel output](EXCEL_RENDERER.md). |
| `table.to_pandas()` | A long-format pandas DataFrame. See [DataFrame export](#dataframe-export). |
| `table.to_polars()` | The same export as a Polars DataFrame. |

In a Jupyter notebook, a table that is the last expression in a cell displays
as HTML. `print(table)` shows the internal structure, not a formatted table;
use `print(table.to_text())`.

The input and output libraries are independent. A table built from a pandas
DataFrame can be exported with `to_polars()` if Polars is installed.

## Titles, notes, and labels

A table carries a title, a source line, and footnotes in its `meta`
dictionary. All three renderers display them.

```python
table.meta["title"] = "Revenue by region"
table.meta["source"] = "Sales ledger"
table.meta["footnotes"] = ["Amounts in USD.", "Excludes returns."]
```

`footnotes` is a list of strings. A single string is treated as one note.

### Without modifying the table (unreleased)

On `main`, three helpers return a new table and leave the original as it
was. They are not in the `0.1.0a1` release.

```python
report = (
    table.with_title("Revenue by region")
    .with_source("Sales ledger")
    .with_footnote("Amounts in USD.")
)
```

| Helper | Behavior |
| --- | --- |
| `with_title(text)` | Replaces the title. `None` removes it. |
| `with_source(text)` | Replaces the source line. `None` removes it. |
| `with_footnote(note)` | Adds one note, or several if given a list. |
| `with_footnote(note, append=False)` | Replaces all notes. `with_footnote([], append=False)` removes them. |

The new table has its own copy of the title, notes, and labels. It shares
the numeric arrays and row and column structure with the original, so treat
those as read-only on both.

### Dimension labels

The `label=` argument of `freq()` and `tabulate()` sets a display name for a
row dimension, shown in the top-left corner of the output. You can also set
or change it afterwards through `table.labels`, which takes precedence:

```python
table.labels["region"] = "Territory"
```

If no row dimension has a label, the corner is blank. If any does, every row
dimension is named there, joined with ` / `, using the column name for
dimensions without a label.

Labels for column dimensions are stored but not displayed yet.

## Missing cells

Every cell records why it has no value, if it has none. Renderers show a
different marker for each reason.

| Reason | Meaning | Shown as | In exports |
| --- | --- | --- | --- |
| `PRESENT` | The cell has a value. | the formatted number | `None` |
| `EMPTY` | No source records fall in this cell. | blank | `"empty"` |
| `NULL` | Records exist, but every value of the metric is null. | `·` | `"null"` |
| `NOT_APPLICABLE` | The statistic is undefined for this cell. | `—` | `"not_applicable"` |
| `SUPPRESSED` | Reserved for cell suppression, which is not implemented. | `***` | `"suppressed"` |

`freq()` and `tabulate()` currently produce `PRESENT`, `EMPTY`, and `NULL`.

A blank cell and a zero are different things. A blank means there was
nothing to count or summarize; a `0` is a computed result.

## DataFrame export

`to_pandas()` and `to_polars()` return one record per table cell. This is
long format. It does not reproduce the visual layout.

| Column | Contents |
| --- | --- |
| one per row dimension | The category value. Null on subtotal and total rows for the dimensions being rolled up. |
| one per column dimension | The same, for columns. Includes `_stat`, and for `tabulate()` also `_metric`. |
| `_value` | The cell's number. Null when the cell has no value. |
| `_missing_reason` | `None` when the cell has a value, otherwise one of the strings in the table above. |
| `_row_role` | `"data"`, `"subtotal"`, or `"total"` |
| `_col_role` | `"data"`, `"subtotal"`, or `"total"` |
| `_row_leaf_id` | Position of the cell's row in the table, from 0. |
| `_col_leaf_id` | Position of the cell's column in the table, from 0. |

`_stat` holds the statistic's identifier. For `tabulate()` these are the
names you passed, such as `sum`. For `freq()` they are `N`, `Pct`, `CumN`,
`CumPct` for one key and `N`, `RowPct`, `ColPct`, `TotPct` for two.

Things to know when using the export:

- **Filter out totals before aggregating again.** Keep only
  `_row_role == "data"` and `_col_role == "data"`, or subtotals and totals
  will be double-counted.
- **Use the role columns to tell totals apart from data.** A null in a
  dimension column can mean "this is a total row" or "the Missing category".
  The role columns distinguish them.
- **`freq()` percentages are on a 0 to 100 scale.** 75% is `75.0`.
- **Values are unrounded.** Display formats are not applied.
- **Reserved column names.** A table whose dimension is named `_value`,
  `_missing_reason`, `_row_role`, `_col_role`, `_row_leaf_id`, or
  `_col_leaf_id` raises `ValueError` on export. Rename the source column.

There is no wide-format export yet. Pivot the long format yourself if you
need one.

## Reading values directly

Most uses are covered by the renderers and the DataFrame export. For direct
access, the table exposes its arrays and structure:

| Attribute | Contents |
| --- | --- |
| `table.body` | 2-D NumPy float array, one row per table row and one column per table column. |
| `table.missing` | 2-D NumPy array of the same shape holding a `MissingReason` code per cell. `0` means present. |
| `table.row_axis`, `table.col_axis` | The row and column structure. |
| `table.formats` | The display format string for each column. |
| `table.value_kinds` | What kind of number each column holds, such as `"count"`, `"percent"`, or `"sum"`. |

`axis.leaves()` returns the rows or columns in display order, matching the
positions in `body`. Each leaf has a `role` (`"data"`, `"subtotal"`, or
`"total"`) and a `path` identifying it.

```python
import proctab as pt

for i, leaf in enumerate(table.row_axis.leaves()):
    if leaf.role == "total":
        print(table.body[i])

has_value = table.missing == pt.MissingReason.PRESENT
```

Check `table.missing` before trusting a number in `table.body`. The body
value of a cell with no value is not meaningful.

Group header rows that appear in rendered output, such as a region name
above its products, are not rows of `body`. Only rows that carry numbers
are.

The statistic is part of the column structure. A `freq()` table has a
`_stat` column dimension, and a `tabulate()` table has `_metric` and `_stat`.
That is why those names are not allowed as column names in your data.

### Building a table by hand

The classes that make up a table (`Table`, `Axis`, `Dimension`, `Node`,
`Category`, and the markers) are importable from `proctab`, and the
renderers accept any valid `Table`. This is an advanced use with a less
settled interface than `freq()` and `tabulate()`. The model is specified in
the [table model design memo](design/TABLE_MODEL.md), which is a development
document.

One caution if you do: a column with `value_kind="percent"` and no explicit
format is rendered as a 0 to 1 proportion. Give a format such as
`"{:.1f}%"` for values on a 0 to 100 scale.
