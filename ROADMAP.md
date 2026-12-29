# proctab roadmap

What has shipped, what is on `main` but unreleased, and what is planned.
Planned items are backlog targets, not delivery-date commitments. Each links
to the GitHub issue that holds its scope and acceptance criteria.

## Released: `0.1.0a1`

Available from [PyPI](https://pypi.org/project/proctab/0.1.0a1/); see the
[release notes](https://github.com/mbagalman/proctab/releases/tag/v0.1.0a1).

- `freq()`: one- and two-way frequency tables with counts, percentages,
  cumulative statistics, and marginal totals.
- `tabulate()`: summary tables with one or two row dimensions, up to one
  column dimension, multiple metrics, and `sum`, `mean`, `count`, `min`,
  `max`, and `median`.
- Row subtotals and grand totals computed from source records.
- Category ordering, unobserved levels, and missing-category control.
- pandas and Polars input.
- Plain-text, HTML, and Excel rendering.
- Long-format export to pandas and Polars.

## On `main`, not yet released

These need a source checkout until the next release.

- `Table.with_title()`, `with_source()`, and `with_footnote()`, which return
  a new table instead of editing one in place
  ([#20](https://github.com/mbagalman/proctab/issues/20)).
- `values="revenue"` as shorthand for `values={"revenue": ["sum"]}` in
  `tabulate()` ([#21](https://github.com/mbagalman/proctab/issues/21)).

Decided against for v0.2: a tuple-list form of `values=`
([#22](https://github.com/mbagalman/proctab/issues/22)). An ordered mapping
already expresses every supported column order.

## Planned for v0.2

| Work | Issues | Depends on |
| --- | --- | --- |
| Weighted statistics | [#5 Weight semantics](https://github.com/mbagalman/proctab/issues/5), [#6 Weighted frequencies](https://github.com/mbagalman/proctab/issues/6), [#7 Weighted summaries](https://github.com/mbagalman/proctab/issues/7) | #6 and #7 depend on #5 |
| Statistical tests, reported separately from the table body | [#8 Test results and optional dependency](https://github.com/mbagalman/proctab/issues/8), [#9 Chi-square and Cramér's V](https://github.com/mbagalman/proctab/issues/9), [#10 Fisher's exact for 2x2](https://github.com/mbagalman/proctab/issues/10) | #9 and #10 depend on #8 |
| Configurable frequency statistics | [#11](https://github.com/mbagalman/proctab/issues/11) | Nothing |
| HTML themes | [#12](https://github.com/mbagalman/proctab/issues/12) | Nothing |
| Markdown renderer | [#13](https://github.com/mbagalman/proctab/issues/13) | Nothing |
| LaTeX renderer | [#14](https://github.com/mbagalman/proctab/issues/14) | Nothing |
| Descending-count frequency sorting | [#15](https://github.com/mbagalman/proctab/issues/15) | Nothing; broader sorting is deferred |
| Per-dimension `observed` setting | [#16](https://github.com/mbagalman/proctab/issues/16) | Nothing |
| Wide-format DataFrame export | [#17](https://github.com/mbagalman/proctab/issues/17) | Nothing |
| Cell suppression | [#18 Policy and disclosure design](https://github.com/mbagalman/proctab/issues/18), [#19 Initial implementation](https://github.com/mbagalman/proctab/issues/19) | #19 depends on #18 |
| Reusing group-by results across passes | [#23 Benchmark and go/no-go](https://github.com/mbagalman/proctab/issues/23) | Built only if the benchmark justifies it |
| Documentation site | [#4](https://github.com/mbagalman/proctab/issues/4) | Nothing; tool choice still open |

## Maybe later

Ideas only. None has a scoped issue or a release commitment.

- PDF rendering
- PyArrow, Dask, and DuckDB input
- SAS-style syntax aliases
- Statistics stacked inside a cell, instead of in sub-columns
- Cell-level drill-down to the source records
- Multi-table reports
- Interactive tables

## Out of scope

- Charts and plots. proctab produces tables only.
- A general statistics library. proctab integrates common tests and does not
  reimplement them.
- Dashboards.

## For contributors

The ticket-level history of the v0.1 build and the design memos behind it
are in [docs/design/](docs/design/README.md).
