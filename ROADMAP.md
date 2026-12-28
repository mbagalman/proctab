# proctab Roadmap

Living document. Items get checked off as they ship. GitHub issues hold the
acceptance criteria, scope boundaries, and prerequisites for planned work.

## v0.0.x — Foundations

The bare data model and a renderer that proves it works. No aggregation yet.

- [x] Data containers: `Table`, `Axis`, `Dimension`, `Node`, `Category`, `Marker`, `MissingReason`, `ValueKind`
- [x] Hand-built tables for the four worked examples in [VISION.md](docs/VISION.md) (`src/proctab/examples.py`)
- [x] Plain-text renderer (`src/proctab/render/text.py`)
- [x] Initial test suite (733 passing — pandas/polars exercised from F3 onward)
- [x] Hardened `Axis.validate()`: full-tree walk; span correctness; `len(path) == depth` consistency; malformed-branch-path detection
- [x] CI: GitHub Actions running lint + test on Python 3.10–3.14 (`.github/workflows/ci.yml`)
- [x] Choose final project name — locked: `proctab`

## v0.1 — Minimum Lovable Release

First release someone might actually try. Each feature gets a design memo before implementation tickets land here.

### `freq()` — one- and two-way frequency tables

- [x] Lock design memo: [FREQ_API.md](docs/FREQ_API.md)
- [x] **F1.** `FreqSpec` dataclass — internal parsed-args representation
- [x] **F2.** `_parse_freq_args()` — function-args → `FreqSpec` with edge-case validation (key count, mixed-form rejection, reserved kwargs, missing `levels=` when needed)
- [x] **F3.** narwhals integration boilerplate — uniform wrapper around pandas/polars input
- [x] **F4a.** Aggregation kernel: count matrix construction + marginal totals (raw integer counts per cell, marginal sums)
- [x] **F4b.** Aggregation kernel: percentage derivation + `MissingReason` assignment (counts → percent stats; EMPTY for zero-record combinations; divide-by-zero handling)
- [x] **F5.** Axis construction — given the spec + observed categories, build row/col `Axis`es per the [positional path invariant](docs/TABLE_MODEL.md#node-the-axis-tree)
- [x] **F6.** Public `freq()` — wire spec parsing → DataFrame wrapping → aggregation → axis construction → `Table` assembly
- [x] **F7.** Tests against `examples.py` fixtures — pandas + polars inputs both produce the same `Table` shape; numeric values match within float tolerance
- [x] **F8.** Edge-case tests — empty df, all-null column, 3-key error, `dropna=True/False`, `observed=False` with `levels=`, reserved-kwarg errors

### `tabulate()` — multi-dimensional summary tables

- [x] Lock design memo: [TABULATE_API.md](docs/TABULATE_API.md)
- [x] **T1.** `TabSpec` dataclass — internal parsed-args representation (rows, cols, values_spec as ordered `(metric, stat)` tuples, subtotals, totals, observed, dropna, levels, label)
- [x] **T2.** `_parse_tabulate_args()` — validate rows/cols/values shape; normalize `values={"revenue": "sum"}` shorthand to tuple; check stat names against the v0.1 set; check subtotals subset (and reject innermost-dim subtotal); reject reserved kwargs; surface a clear error for `"weighted_mean"`
- [x] **T3.** Stat-function registry — module-level mapping of `{"sum", "mean", "count", "min", "max", "median"}` to NaN-aware narwhals expressions
- [x] **T4a.** Aggregation kernel — data-cell aggregation: `nw_df.group_by(rows + cols).agg(...)` over every requested `(metric, stat)`; materialize into numpy and permute into the final body shape
- [x] **T4b.** Aggregation kernel — subtotals + grand total: additional groupby passes (one per subtotal level + one for grand total) computed FROM SOURCE (not by summing leaf cells; required for non-additive stats like mean/median)
- [x] **T4c.** Aggregation kernel — `MissingReason` assignment using BOTH companion signals (row count per group + non-null count per `(group, metric)`) so `EMPTY` (no source records) is distinguished from `NULL` (records exist but metric all-null). Without this, `sum` on an all-null group looks like a real zero.
- [x] **T5.** Axis construction — multi-dim row tree with subtotal/total marker leaves; multi-dim col tree with sparse `(metric, stat)` leaves under each user col category; calls `Axis.validate()` on output
- [x] **T6.** Public `tabulate()` — wire spec → wrap → aggregate → axes → Table
- [x] **T7.** Integration tests against a new `example_2_tabulate_v01()` fixture (structurally identical to existing `example_2_tabulate` but substituting `mean` for `weighted_mean` on margin; original stays as "future target"); pandas + polars
- [x] **T8.** Edge-case tests — dim caps (3+ rows, 2+ cols), unknown stat name, empty `values`, innermost-dim subtotal, reserved kwargs, empty df, null grouping cols + dropna both ways, `observed=False` + `levels=`, all-null value column (verifies the `NULL` vs `EMPTY` distinction)
- [x] **T9.** Guard against synthetic-dim name collisions: `_parse_tabulate_args` must reject any user column named `_metric` or `_stat` with a clear error (these are reserved as internal col-axis dim names per [TABULATE_API.md](docs/TABULATE_API.md)). Add unit tests in `tests/test_tabulate_spec.py`.

### HTML renderer

- [x] Lock design memo: [HTML_RENDERER.md](docs/HTML_RENDERER.md)
- [x] **H1.** Module skeleton + format-resolution helper. Create `src/proctab/render/html.py` with `render_html(table, *, standalone=False) -> str` (stub `<table></table>` for now) and the per-cell format resolver (explicit `formats[j]` → value_kind default → `{:g}` fallback per [Format resolution](docs/HTML_RENDERER.md#format-resolution)).
- [x] **H2.** Column header rendering. One `<tr>` per col-axis dim depth; interior nodes → `<th colspan="node.span" scope="colgroup">`; innermost leaves → `<th scope="col">`; top-left corner → `<th rowspan="n_header_rows" class="proctab-corner" aria-hidden="true">` (no `scope=`). All `proctab-` prefixed classes per role.
- [x] **H3.** Body rendering — single ticket combining row-tree pre-order traversal and per-cell emission. Interior nodes emit a two-cell group-header `<tr>` (label `<th scope="rowgroup">` + colspan-padding `<td>`); leaves emit the full data `<tr>` with row-label `<th scope="row">` plus one `<td>` per col leaf. Cells dispatch on `MissingReason`, apply the format resolver, escape via `html.escape`, and emit `data-value="{format(float(v), '.17g')}"` for finite-PRESENT numerics. Skip `data-value` for non-finite PRESENT or missing cells.
- [x] **H4.** Caption + tfoot. Emit `<caption class="proctab-caption">` from `table.meta.get("title")`; emit `<tfoot>` with one `<tr class="proctab-source">` per `source` and one `<tr class="proctab-footnote">` per `footnote`. Omit `<caption>` and `<tfoot>` entirely when those keys are absent. HTML-escape all values.
- [x] **H5.** Default styling. Embedded `<style>` block for standalone mode (font, alignment, borders, total/subtotal emphasis, prefix-scoped selectors like `.proctab-cell`, `.proctab-total`). Inline equivalents (mirroring the same rules) for fragment mode.
- [x] **H6.** Standalone wrapper: `<!DOCTYPE>` + `<head>` (charset, `<title>` from `table.meta.get("title")`, embedded style) + `<body>` containing the fragment.
- [x] **H7.** Wire `Table._repr_html_()` (always fragment) and `Table.to_html(path=None)` (always standalone) to `render_html`. Lazy-import to avoid circular deps. Confirm the `to_html(path=None) → str` / `to_html(path="…") → None` contract; accept `str | os.PathLike[str]` for `path`.
- [x] **H8.** Tests. Parse output with `html.parser` or `xml.etree` rather than substring-matching. Assertions: `<table>` root; expected `<thead>`/`<tbody>`/`<tfoot>` shape; correct `colspan`/`rowspan`/`scope` per header; `proctab-` class hierarchy per role; `data-value` present on finite-PRESENT and absent on missing-or-non-finite; MissingReason display text matches the table. Integration tests render `examples.py` fixtures and parse the result. Edge cases: empty Table, HTML-sensitive content (`<`, `&`, `"`, `'` in labels/titles/footnotes), missing-reason variants, non-finite PRESENT.

### Excel renderer

- [x] Lock design memo: [EXCEL_RENDERER.md](docs/EXCEL_RENDERER.md)
- [x] **E1.** Module skeleton + format-resolution helper. Create `src/proctab/render/excel.py` with `render_excel(table, path, *, sheet="Sheet1") -> None` stub and the per-cell format resolver `_resolve_excel_format(fmt, value_kind)` implementing the full priority chain (translate known `formats[j]` patterns → per-`value_kind` default → `"General"`). Add `_validate_sheet_name(name)`. Add `[project.optional-dependencies] excel = ["openpyxl>=3.1"]` to `pyproject.toml`.
- [x] **E2.** Column header rendering. Compute the row-position variables (`header_start`, `body_start`, `last_body_col`) once and emit rows `header_start..header_start + H - 1`, with merged cells for interior nodes spanning multiple leaves. Top-left corner blank. Per-role classes drive per-cell styling later.
- [x] **E3.** Body rendering — single ticket combining row-tree pre-order and per-cell emission. Interior nodes emit group-header rows (label only, body cols blank); leaves emit row-label + body cells. Cells dispatch on `MissingReason` and apply the format resolver from E1.
- [x] **E4.** Title + source + footnotes. Title at row 1 merged `A1:{last_body_col}1` (bold, font +2); spacer row 2. Source row at `body_end + 2` merged `A..{last_body_col}` with thin top border and wrap enabled; footnote rows from `body_end + 3` same merging + wrap, smaller font, no top border (only the first carries the separator). All optional based on `meta.get(...)`. Uses the row-position variables from E2.
- [x] **E5.** Default styling — openpyxl `Font` / `Border` / `Alignment` objects per the role/missing rules; single source-of-truth dict mapping role → style, analogous to HTML's `_STYLE_BY_CLASS`.
- [x] **E6.** Frozen pane + column widths + sheet name validation. Set `worksheet.freeze_panes = f"B{body_start}"`; col A width from longest label (capped at 40); body cols default 12. Validate `sheet=` per Excel's rules (1–31 chars, no `\ / ? * [ ] :`); raise `ValueError` on violation.
- [x] **E7.** Wire `Table.to_excel(path, *, sheet="Sheet1")` to `render_excel`. Lazy-import inside the method; raise `ImportError("Excel export requires openpyxl. Install with `pip install proctab[excel]`.")` when openpyxl is absent.
- [x] **E8.** Tests. Reopen the written `.xlsx` via openpyxl and walk cells: title + style; column header values + merged ranges + bottom border; per-cell number formats matching the kind / translation tables; total-row bold + medium top border; total-col medium left border; subtotal italic; freeze pane; sheet name; source/footnote cell positions, merged ranges, wrap; MissingReason text mapping; sheet-name validation errors; missing-openpyxl `ImportError` path. Integration tests render `examples.py` fixtures and reopen the workbooks. Edge cases: empty Table, no title, no source/footnotes, invalid sheet name.

### Engine-agnostic input

- [x] narwhals integration in the aggregation pipeline
- [x] Test matrix: pandas + polars × all aggregation features

### Pre-release fixes (from code review)

Found reviewing the v0.1 release-prep diff. R1 blocks the PyPI release.

- [x] **R1.** Raise the narwhals floor in `pyproject.toml` from `>=1.0` to `>=1.21.0`. The aggregation kernels use `nw.when()` (first available in 1.9.0) and `Expr.is_nan()` / `Series.is_nan()` (first available in 1.21.0); the declared floor let a resolver install a narwhals that breaks at call time. Verified against real wheels: the suite is 1229/1229 on 1.21.0, 248 failed on 1.20.1, 374 failed on 1.0.0. Added the `floor` CI job, which pins `narwhals==1.21.0` after the editable install and runs the full suite, so the declared minimum is exercised rather than trusted; `package` now gates on it.
- [x] **R2.** `Decimal("sNaN")` policy — **decided: reject with an actionable error, never silently coerce.** A signaling NaN exists to raise the moment it is touched, so treating it as missing would defeat the one thing it is for; pandas cannot group or aggregate such a column regardless. `freq()` and `tabulate()` now wrap their aggregation passes in `reject_signaling_nan()`, which names the column and row position and shows a one-line remedy. Notes from the work: (a) this was **not** a regression — verified that `pt.freq()` raised the same bare `decimal.InvalidOperation` before the vectorization commit, from pandas' own `factorize`/`isna`, across six column shapes; (b) pandas raises **two** different exceptions depending on the call — `InvalidOperation` from `isna()`/`groupby`/filters, but `TypeError` ("Cannot hash a signaling NaN value") from `unique()` — so both are caught, and both are re-raised untouched unless a signaling NaN is actually located; (c) the leaky `nw.Object` gate in `_scan_needed` is gone, so `column_has_nulls` is now vectorized on every dtype; (d) the diagnostic scan skips numeric columns, and uses only `dtype.is_numeric()` because `is_temporal()` / `is_boolean()` do not exist on the narwhals floor — caught by running the suite against the R1 pin. Tests cover both sides of narwhals' 100-value dtype-inference window.
- [x] **R3.** Deduplicate the renderer helpers into `src/proctab/render/_shared.py`. `_corner_label` was byte-for-byte identical in all three renderers, and an audit of every cross-renderer function found two more in the same state: `_nodes_at_depth` (identical in all three) and `_walk_nonroot` (identical apart from a docstring on the Excel copy). All three moved. Deliberately **not** moved: `_node_label`, which genuinely differs — text writes `"(West subtotal)"` / `"(total)"` while HTML and Excel write `"West Subtotal"` / `"Total"`, so unifying it would change rendered output; the shared module's docstring records why. Verified output-preserving by rendering all five `examples.py` fixtures through text, HTML, and Excel with row-dim labels set (to exercise the corner path) and diffing every cell value, number format, border, font, alignment, merge range, freeze pane, and column width — byte-identical. New `tests/test_render_shared.py` pins the contract the three renderers now share (16 tests, module at 100% coverage).
- [x] **R4.** Fix the corner label when the col axis has no dims. Both the text and Excel header loops are driven by the col-dim count, so with no dims the loop never ran: the row-dim label vanished while the gutter stayed widened for it (text rendered 35 chars wide instead of 28 with no label in it; Excel returned early on `H == 0` after column A had already been sized to 23). HTML was already correct and is the reference — it emits a corner-only header row for this shape. Text now emits a corner-only header line, and Excel reserves one header row (new `_Layout.header_rows`, which is `H` except on this shape) so the corner has somewhere to go and the body/freeze-pane shift with it. Both fixes are gated on a label actually resolving, so the unlabeled shape reserves nothing and renders exactly as before. Scope note: `freq()` and `tabulate()` always emit at least one col dim (`_stat`, plus `_metric`), so this shape is not reachable through the public aggregation API today — it comes from hand-built `Table`s, which is why nothing caught it. Verified no regression by rendering all five `examples.py` fixtures through all three renderers, with and without row-dim labels, and diffing every cell attribute — byte-identical. Covered by `TestEmptyColAxisCorner` in `tests/test_dimension_labels.py`.
- [x] **R5.** Verify the `numpy>=1.24` floor and pin it in the `floor` CI job. **Verified: numpy 1.24.0 + narwhals 1.21.0 on Python 3.10 passes all 1263 tests.** The declared floor is conservative but sound — the numpy surface used is small and old (`npt.NDArray` needs 1.21, `np.random.default_rng` needs 1.17, and `np.array` / `cumsum` / `zeros` / `zeros_like` / `ones` / `float64` / `int64` / `uint8` / `integer` / `nan` / `ndarray` all long predate both). Rather than hardcoding a second pin, the job now derives its pins from `pyproject.toml`, so it tests whatever floors are declared and cannot be left verifying a stale one after a bump; a runtime dependency whose constraint it cannot parse fails the job loudly instead of being skipped. Versions are compared with `packaging.Version`, since a `>=1.24` floor yields the pin `numpy==1.24` which installs as `1.24.0`.
- [x] **R6.** Ruff rule set decided. Rules are now selected **individually**, not by family: `E4`/`E7`/`E9`/`F` (core), plus `I` (import sorting, auto-fixed across 17 files), `B905`, `B017`, and `RUF012`. The three additions were adopted because each catches a defect class this codebase can actually hit, and each turned up something real:
  - `B905` — `zip()` without `strict=` truncates silently. Three of the four `src` sites zip a dim list against its per-dim categories (`spec.rows` vs `row_categories`, `spec.cols` vs `col_categories`, and the `keys`/`cats_per_dim` pair in `_filter_to_displayed_domain`), so a length mismatch would drop a dimension's filter or metadata and produce a quietly wrong table rather than an error. Lengths are equal by construction today; `strict=True` now says so. It also strengthened the pandas-vs-polars parity test in `test_export.py`, which previously compared only the shorter prefix and would have passed if the two engines returned different row counts.
  - `B017` — four tests asserted `pytest.raises(Exception)` while claiming to test that frozen dataclasses reject assignment. Narrowed to `FrozenInstanceError`, so they now assert what they advertise.
  - `RUF012` — no `src` findings today, but the model is built on dataclasses, where a mutable default is a classic shared-state bug. Cheap insurance; the three test-class constants it flagged are now `ClassVar`.

  Declined, with reasons, so this is not re-litigated: `PLR2004` (153 — magic values, nearly all of them test assertions, which is what an assertion is); `TRY003` (78 — vanilla raise args, which the codebase's long explanatory error messages violate deliberately); `RUF001`/`RUF002`/`RUF003` (65 — em dashes in docstrings and box-drawing characters in the text renderer, both intentional); `TRY004` (2 — ruff pattern-matches `isinstance` + `raise` without seeing that both sites report internal invariant violations, and `Axis.validate()` documents `ValueError` as its contract); `FURB157` (9 — would rewrite `Decimal("1")` to `Decimal(1)` in tests that deliberately line it up beside `Decimal("NaN")` and `Decimal("sNaN")`); `PLR0124` (3 — `a != a` is the idiomatic NaN check); and `SIM103` / `B007` / `PLR09xx` / `RUF005` as style noise.

### Project plumbing

- [x] Configure PyPI publishing and confirm project ownership — [#1](https://github.com/mbagalman/proctab/issues/1). Trusted publishing from `.github/workflows/publish.yml` to TestPyPI and PyPI.
- [x] Validate alpha distributions in clean environments — [#2](https://github.com/mbagalman/proctab/issues/2). Installed from TestPyPI and then PyPI into fresh environments and ran the README quick start.
- [x] Publish `0.1.0a1`, create release notes, and update installation status — [#3](https://github.com/mbagalman/proctab/issues/3). Released to [PyPI](https://pypi.org/project/proctab/0.1.0a1/) with a [GitHub pre-release](https://github.com/mbagalman/proctab/releases/tag/v0.1.0a1).
- [x] User-facing `README.md`, accurate pre-release installation instructions, and runnable [worked examples](docs/WORKED_EXAMPLES.md)
- [x] License decision — MIT (see `LICENSE`)
- [x] Expand `pyproject.toml` metadata before first PyPI release: `readme = "README.md"`, `license`, `keywords`, `classifiers`, `urls` (Homepage, Repository, Issues). Some entries depend on the name + license decisions.
- [ ] Minimal documentation site (tool choice still open; not an alpha release blocker) — [#4](https://github.com/mbagalman/proctab/issues/4)
- [x] DataFrame export: `Table.to_pandas()` / `Table.to_polars()` (long format per [TABLE_MODEL.md#dataframe-export](docs/TABLE_MODEL.md#dataframe-export))

## v0.2 — Statistics and Polish

These are backlog targets, not a delivery-date commitment. Design/decision
issues must settle semantics before their dependent implementations start.

| Work | Manageable tickets | Prerequisites |
| --- | --- | --- |
| Weighted statistics | [#5 Weight semantics](https://github.com/mbagalman/proctab/issues/5), [#6 Weighted frequencies](https://github.com/mbagalman/proctab/issues/6), [#7 Weighted summaries](https://github.com/mbagalman/proctab/issues/7) | #6 and #7 depend on #5 |
| Statistical tests, separate from the table body | [#8 Table.tests and optional dependency](https://github.com/mbagalman/proctab/issues/8), [#9 Chi-square and Cramér's V](https://github.com/mbagalman/proctab/issues/9), [#10 Fisher's exact for 2x2](https://github.com/mbagalman/proctab/issues/10) | #9 and #10 depend on #8 |
| Configurable frequency stat sets | [#11](https://github.com/mbagalman/proctab/issues/11) | Independent |
| HTML themes | [#12](https://github.com/mbagalman/proctab/issues/12) | Independent |
| Markdown renderer | [#13](https://github.com/mbagalman/proctab/issues/13) | Independent |
| LaTeX renderer | [#14](https://github.com/mbagalman/proctab/issues/14) | Independent |
| Descending-count frequency sorting | [#15](https://github.com/mbagalman/proctab/issues/15) | Independent; broader sorting is deferred |
| Per-dimension observed policy | [#16](https://github.com/mbagalman/proctab/issues/16) | Independent |
| Wide-format DataFrame export | [#17](https://github.com/mbagalman/proctab/issues/17) | Independent |
| Cell suppression | [#18 Policy and disclosure design](https://github.com/mbagalman/proctab/issues/18), [#19 Initial implementation](https://github.com/mbagalman/proctab/issues/19) | #19 depends on #18 |
| Optional groupby-result reuse | [#23 Benchmark and go/no-go](https://github.com/mbagalman/proctab/issues/23) | Implementation ticket only if justified; preserve source-based mean/median totals |

Completed on `main` after the `0.1.0a1` release; not yet published to PyPI:

- [x] Non-mutating `Table.with_title()`, `with_source()`, and `with_footnote()` helpers — [#20](https://github.com/mbagalman/proctab/issues/20)
- [x] Bare-string values shorthand: `values="revenue"` means `values={"revenue": ["sum"]}` — [#21](https://github.com/mbagalman/proctab/issues/21)
- [x] Ordered tuple-list values syntax — [#22](https://github.com/mbagalman/proctab/issues/22). Decided: not added for v0.2; ordered mappings stay the multi-metric form. See [TABULATE_API.md](docs/TABULATE_API.md#decision-no-tuple-list-values-syntax-in-v02).

Among the remaining work, the rows marked Independent can start at any time.
Weight semantics (#5) and the statistics result contract (#8) can be designed
separately.

## Parked / Maybe Later

Ideas only: no implementation tickets or release commitments until promoted
into a scoped roadmap item. This avoids treating speculative projects as
ready-to-build tasks.

- PDF rendering
- PyArrow / Dask / DuckDB engine support (extends narwhals coverage)
- SAS-syntax-faithful aliases for SAS migrants
- Stacked-stats-in-cell layout (currently sub-columns only)
- Cell-level drill-down (`Table.rows_behind(cell)`)
- Multi-table reports (PROC TABULATE-style)
- Interactive / live tables

## Out of Scope (decided)

- Charts/plots — tables only
- General statistics library — we integrate, never reimplement
- Dashboards — Streamlit / Dash territory
