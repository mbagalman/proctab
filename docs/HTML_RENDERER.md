# HTML output

A [`Table`](TABLE_MODEL.md) renders to HTML in three ways.

| You want | Use | You get |
| --- | --- | --- |
| A table in a Jupyter notebook | Put the table as the last expression in a cell | An HTML fragment, displayed automatically |
| A file to open or send | `table.to_html("report.html")` | A complete HTML document |
| The document as a string | `table.to_html()` | The same document, returned instead of written |
| A fragment to embed in your own page or email | `pt.render_html(table)` | A `<table>` element with no surrounding document |

```python
import proctab as pt

table.to_html("report.html")      # standalone file
fragment = pt.render_html(table)  # embeddable <table>...</table>
```

`to_html(path)` writes UTF-8 and returns `None`. The parent directory must
exist.

## Standalone document or fragment

Both contain the same table with the same appearance. They differ in how
the styling is attached.

- **Standalone** (`to_html`, or `pt.render_html(table, standalone=True)`):
  a full document with a `<style>` block in its `<head>`. The page title is
  the table's title, or "proctab table" if it has none.
- **Fragment** (notebooks, or `pt.render_html(table)`): a bare `<table>`
  with the styling written inline on each element. It needs no stylesheet,
  so it survives being pasted into another page, a notebook, or an email.

## What is rendered

- The title appears as the table's `<caption>`.
- Column headers are stacked, one header row per level, with a header
  spanning the columns beneath it.
- Row labels are in a single column. Nested rows are indented under a group
  header row.
- Subtotal rows are italic. Total rows are bold with a heavier top border,
  and the Total column has a heavier left border.
- The source line and footnotes appear in the table footer, source first.
- Numbers are right-aligned and use tabular figures so digits line up.
- There are no background colors.

The row-dimension label, if you set one, appears in the top-left corner.
See [dimension labels](TABLE_MODEL.md#dimension-labels).

[Missing cells](TABLE_MODEL.md#missing-cells) show the same markers as text
and Excel output: blank, `·`, `—`, or `***`.

Wide tables are not wrapped or made scrollable. To scroll one horizontally,
embed the fragment in your own container:

```python
html = f'<div style="overflow-x: auto">{pt.render_html(table)}</div>'
```

## Escaping

Titles, notes, labels, and category values are HTML-escaped. A category
named `<b>West</b>` is shown as that literal text. You cannot put markup into
a table through its data or its title.

## Styling and scripting hooks

Every element carries a class beginning with `proctab-`, in both standalone
and fragment output. You can target these from your own stylesheet. In a
fragment, the built-in styling is inline, so your rules need `!important`
to override a property it sets.

| Class | On |
| --- | --- |
| `proctab` | The `<table>` |
| `proctab-caption` | The title |
| `proctab-corner` | The top-left header cell |
| `proctab-col-data`, `proctab-col-total` | Column header cells |
| `proctab-row-label` | Row label cells |
| `proctab-indent-0`, `proctab-indent-1` | Row label cells, by nesting depth |
| `proctab-group-header` | The row holding a group's name above its nested rows |
| `proctab-data`, `proctab-subtotal`, `proctab-total` | Body rows, and body cells by role |
| `proctab-cell` | Every body cell |
| `proctab-in-total-row`, `proctab-in-total-col` | Body cells in the total row or Total column |
| `proctab-missing-empty`, `proctab-missing-null`, `proctab-missing-not-applicable`, `proctab-missing-suppressed` | Cells with no value, by reason |
| `proctab-source`, `proctab-footnote` | Footer rows |

Cells that hold a number also carry the unrounded value in a `data-value`
attribute, alongside the formatted text:

```html
<td class="proctab-cell proctab-data" data-value="136.66666666666666">136.67</td>
```

Cells with no value have no `data-value`.

## Not available yet

- Themes or a styling API. [HTML themes](https://github.com/mbagalman/proctab/issues/12)
  are planned.
- Sorting, filtering, or other interactivity.
- Writing the CSS to a separate file.
