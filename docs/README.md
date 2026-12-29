# proctab documentation

These pages describe the `main` branch. Features marked "unreleased" are on
`main` but not in the `0.1.0a1` release on PyPI.

## Using proctab

| Page | Read it for |
| --- | --- |
| [Worked examples](WORKED_EXAMPLES.md) | Two complete examples with input data, output, and how to read the numbers. Start here. |
| [`freq()`](FREQ_API.md) | Frequency tables and two-way crosstabs: arguments, statistics, and errors. |
| [`tabulate()`](TABULATE_API.md) | Summary tables: metrics, statistics, subtotals, totals, and errors. |
| [The `Table` object](TABLE_MODEL.md) | Titles and notes, missing cells, exporting to a DataFrame, and reading values directly. |
| [HTML output](HTML_RENDERER.md) | Notebook display, standalone files, embeddable fragments, and CSS class names. |
| [Excel output](EXCEL_RENDERER.md) | Sheet layout, number formats, and styling of the `.xlsx` file. |

Installation is covered in the [README](../README.md#installation). Planned
work is in the [roadmap](../ROADMAP.md).

## Working on proctab

Design memos and development history are in [design/](design/README.md).
They explain why the library works the way it does. They are not needed to
use it, and parts of them are out of date.
