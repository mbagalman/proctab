# proctab

Executive-ready frequency tables and crosstabs from pandas and Polars data.

> **Release status:** proctab `0.1.0a1` is an early public alpha release. The
> implemented v0.1 surface is usable and extensively tested, but the API may
> still change before a stable 1.0 release.
>
> **Development status:** the `main` branch is ahead of `0.1.0a1` and carries
> unreleased v0.2 work (version `0.2.0.dev0`). Features the docs mark as
> "unreleased" are available only from a source checkout, not from the PyPI
> release.

`proctab` turns business data into structured tables with counts, percentages,
summary statistics, subtotals, and grand totals. Results are represented by a
`Table` object that can render to plain text, HTML, or Excel and export to a
long-format pandas or Polars DataFrame.

## Installation

Requires Python 3.10 or newer. Install the `0.1.0a1` alpha from PyPI along with
at least one DataFrame backend (`pandas` or `polars`):

```bash
python -m pip install "proctab==0.1.0a1" "pandas>=2.0"
```

This installs pandas for the quick-start examples below. If you use Polars
instead, replace pandas with Polars:

```bash
python -m pip install "proctab==0.1.0a1" "polars>=1.0"
```

Neither pandas nor Polars is installed by the core package; install at least
one backend explicitly. NumPy and Narwhals are installed automatically.

For Excel export, install the `excel` extra, which adds `openpyxl>=3.1`:

```bash
python -m pip install "proctab[excel]==0.1.0a1" "pandas>=2.0"
```

You can use `"polars>=1.0"` in place of `"pandas>=2.0"` here too. The quick
start uses pandas and Excel export, so use this command to run every example.

To install from a source checkout instead:

```bash
git clone https://github.com/mbagalman/proctab.git
cd proctab
python -m pip install ".[excel]" "pandas>=2.0"
```

## Quick start

```python
import pandas as pd
import proctab as pt

df = pd.DataFrame(
    {
        "region": ["West", "West", "East", "East"],
        "product": ["A", "B", "A", "B"],
        "revenue": [120.0, 80.0, 100.0, 70.0],
    }
)
```

Create a one-way frequency table:

```python
region_frequency = pt.freq(df, "region")
print(region_frequency.to_text())
```

Create a two-way crosstab with counts, row percentages, column percentages,
and total percentages:

```python
region_by_product = pt.freq(df, "region", "product")
```

Summarize numeric values:

```python
revenue_table = pt.tabulate(
    df,
    rows="region",
    cols="product",
    values={"revenue": ["sum", "mean"]},
)
```

Render or export any result:

```python
html = revenue_table.to_html()
revenue_table.to_excel("revenue.xlsx")
pandas_long = revenue_table.to_pandas()
```

The same `freq()` and `tabulate()` calls accept eager Polars DataFrames.

For complete examples with input data, actual output, and explanations of
percentages and subtotal calculations, see the
[worked examples](https://github.com/mbagalman/proctab/blob/main/docs/WORKED_EXAMPLES.md).
Run them from a repository checkout with
`python -X utf8 examples/worked_examples.py` after installing pandas and the
`excel` extra as described above.

## v0.1 feature set

- One- and two-way frequency tables with counts, percentages, cumulative
  statistics, and marginal totals.
- Summary tables with one or two row dimensions, up to one column dimension,
  multiple metrics, and `sum`, `mean`, `count`, `min`, `max`, and `median`.
- Row subtotals and grand totals computed from source records, including for
  non-additive statistics.
- Explicit category ordering, unobserved levels, and missing-category control.
- pandas and Polars inputs through Narwhals.
- Plain-text, standalone/embeddable HTML, and Excel rendering.
- Long-format pandas and Polars export preserving values, missing reasons,
  row/column roles, and leaf identifiers.

Weighted statistics and statistical tests are intentionally reserved for a
later release and currently raise `NotImplementedError` when requested.

## Documentation

- [Worked examples](https://github.com/mbagalman/proctab/blob/main/docs/WORKED_EXAMPLES.md): two complete examples with
  output and interpretation.
- [`freq()`](https://github.com/mbagalman/proctab/blob/main/docs/FREQ_API.md): frequency tables and crosstabs.
- [`tabulate()`](https://github.com/mbagalman/proctab/blob/main/docs/TABULATE_API.md): summary tables, subtotals, and
  totals.
- [The `Table` object](https://github.com/mbagalman/proctab/blob/main/docs/TABLE_MODEL.md): titles and notes, missing
  cells, and DataFrame export.
- [HTML output](https://github.com/mbagalman/proctab/blob/main/docs/HTML_RENDERER.md) and
  [Excel output](https://github.com/mbagalman/proctab/blob/main/docs/EXCEL_RENDERER.md).
- [Roadmap](https://github.com/mbagalman/proctab/blob/main/ROADMAP.md): released, unreleased, and planned work.

The [documentation index](https://github.com/mbagalman/proctab/blob/main/docs/README.md) lists every page.

## Development

From the repository root, install in editable mode with the development
dependencies (including both DataFrame backends and Excel support):

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
```

The test suite exercises pandas and Polars behavior, renderers, exports, and
edge cases on Python 3.10 through 3.14 in CI.

Design memos and the v0.1 development history are in
[`docs/design/`](https://github.com/mbagalman/proctab/blob/main/docs/design/README.md). They are written for
contributors and are not needed to use the library.

## License

MIT — see [`LICENSE`](https://github.com/mbagalman/proctab/blob/main/LICENSE).
