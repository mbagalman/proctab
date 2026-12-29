# Excel output

`table.to_excel(path)` writes a [`Table`](TABLE_MODEL.md) to a formatted
`.xlsx` file.

```python
table.to_excel("revenue.xlsx")
table.to_excel("revenue.xlsx", sheet="Results")
```

Excel export needs openpyxl, which is an optional extra:

```bash
python -m pip install "proctab[excel]"
```

Without it, `to_excel()` raises `ImportError` with that install command.

## Arguments

| Argument | Meaning |
| --- | --- |
| `path` | Where to write the file, as a string or `pathlib.Path`. The parent directory must exist. An existing file is overwritten. |
| `sheet` | The worksheet name. Default `"Sheet1"`. |

The sheet name must be 1 to 31 characters and must not contain any of
`\ / ? * [ ] :`. These are Excel's rules. A name that breaks them raises
`ValueError`; it is not silently altered.

The table's title is not used as the sheet name. Titles often contain
characters, such as a colon, that sheet names do not allow.

Each call writes one table to one sheet of a new workbook. Writing several
tables to one workbook, and writing to an in-memory buffer, are not
supported.

## Sheet layout

From top to bottom:

1. **Title**, in row 1, merged across the width of the table, followed by a
   blank row. If the table has no title, both rows are omitted and the
   headers start at row 1.
2. **Column headers**, one row per header level. A header that covers
   several columns is a merged cell.
3. **Body rows.** Column A holds the row labels. Nested rows are indented
   under a group header row, which has a label and no numbers.
4. A blank row, then the **source line** and **footnotes**, each merged
   across the width of the table with text wrapping on.

The row-dimension label, if you set one, appears in column A of the last
header row. See [dimension labels](TABLE_MODEL.md#dimension-labels).

The header rows and column A are frozen, so they stay in view when you
scroll.

Column A is sized to the longest row label, up to 40 characters. The other
columns have a fixed width of 12. Row heights are left to Excel, so a long
wrapped footnote may need its row resized by hand.

## Numbers stay numbers

Every value is written as a real number with an Excel number format. Cells
are not pre-formatted text. You can sort, sum, chart, and reference them in
formulas, and they hold full precision even where the display is rounded.

| Value | Displayed as |
| --- | --- |
| `freq()` counts | `1234` |
| `freq()` percentages | `66.7%` |
| `sum`, `count`, `min`, `max` | `1,234` |
| `mean`, `median` | `1,234.50` |

`freq()` percentages are stored on a 0 to 100 scale. The cell behind `66.7%`
contains `66.7`, not `0.667`, and the `%` is a literal suffix in the number
format. Keep that in mind when writing formulas against those cells: divide
by 100 to get a proportion.

[Missing cells](TABLE_MODEL.md#missing-cells) are written as follows. The
markers are text, not numbers.

| Reason | Cell contains |
| --- | --- |
| No source records | nothing; the cell is empty |
| Every value of the metric is null | `·` |
| Statistic undefined | `—` |
| Suppressed | `***` |

## Styling

- Title: bold, slightly larger.
- Column headers: bold, centered, with a bottom border.
- Subtotal rows: italic.
- Total row: bold, with a top border.
- Total column: a left border.
- Source and footnotes: smaller and italic, with a top border above the
  first.
- No fill colors.

The styling is fixed. To change it, open the workbook with openpyxl after
writing it and edit the cells.

## Text is never treated as a formula

Row labels, column headers, the title, the source line, and footnotes are
written as plain text, including text that begins with `=`. A category value
such as `=HYPERLINK(...)` appears as that literal text and is not evaluated
when the workbook is opened.

## Not available yet

- Themes, colors, or conditional formatting.
- Custom column widths or automatic fitting of body columns.
- Custom number formats.
- Multiple sheets or multiple tables per workbook.
- Writing to a buffer or stream.
