# Dimension-Label Rendering (T5 memo)

> **Internal design memo, not user documentation.** This records the
> reasoning behind the v0.1 design. Its proposals, open questions, ticket
> lists, and next steps are historical: most are resolved, and some details
> have since changed. For supported behavior, read the
> [user documentation](../TABLE_MODEL.md#titles-notes-and-labels).

**Status: LOCKED (2026-08-16).** Option A; rules 1-4 as written
(corner stays blank when no label resolves).

## Problem

`freq(label=...)` and `tabulate(label=...)` are documented as display-name
overrides "used by HTML / Excel renderers" (FREQ_API.md §"Display labels",
both public docstrings). In reality no renderer reads them: the value is
stored on `Dimension.label` and never consulted, so
`label={"region": "Sales Region"}` is a silent no-op in text, HTML, and
Excel output. A second channel, `table.labels` (TABLE_MODEL.md calls it
"display-name overrides for dim names & categories"), is equally dormant —
`examples.py` populates it; nothing reads it.

This memo decides where dimension labels render, or whether the contract
is revised instead.

## Current state

1. `Dimension.label` — populated from `label=` at build time; unread.
2. `Table.labels` — free-form user dict; unread.
3. All three renderers derive header text exclusively from Node /
   Category labels.
4. The HTML memo already reserves the top-left corner cell for this:
   "a structural spacer **until v0.2 puts row-dim labels there**"
   (HTML_RENDERER.md, corner `<th>` comment and §Column headers).
   The Excel memo's blank `A` corner is defined as "analogous".

## Prior art (SAS, our north star)

- **PROC FREQ** one-way: the variable's label heads the row-label
  column — i.e. it occupies the corner cell above the category values.
- **PROC TABULATE**: dimension labels render as boxed spanners on both
  axes. Richer than we need for v0.1.x.

## Options

| | Option | Scope | Trade-off |
|---|---|---|---|
| A | **Corner labels now** | Row-dim labels render in the existing corner cell of all three renderers; col-dim labels stay model-only until the v0.2 spanner row | Small, additive, matches the reserved corner design; col-dim `label=` remains stored-only (docs must say so) |
| B | Full rendering now | A + a spanner header row for labeled col dims | Complete contract, but touches header-depth math, merges, freeze panes, corner rowspan in every renderer — large change late in 0.1.x |
| C | Defer all to v0.2 | Docstring/API-doc fix only | Cheapest; `label=` stays a no-op with honest docs |

## Recommendation: Option A

It pulls forward exactly what the locked HTML memo already reserved,
covers the dominant case (one-way freq and tabulate row dims — the SAS
PROC FREQ convention), and is opt-in at render time, so no existing
output changes. B's spanner row lands in v0.2 with theming (alongside
deferred CR-03), where header-layout work is already planned.

### Rules (proposed for lock)

1. **Resolution.** Corner text is built from the row axis's category
   dims: for each dim, `table.labels.get(dim.name) or dim.label`.
   `table.labels` wins — it is the post-construction override channel.
2. **Opt-in.** If no row dim resolves to a label, the corner stays
   blank — today's output, byte-for-byte. Dim *names* are never shown
   uninvited.
3. **Multi-dim join.** When ≥1 row dim resolves, every row dim
   contributes (resolved label, else `dim.name`), joined with `" / "` —
   e.g. `Sales Region / Product`. Partial labeling never silently drops
   a dim.
4. **Per-renderer placement.**
   - *Text*: corner text left-aligned in the header lines' left gutter,
     on the innermost header line; `_row_label_width` accounts for it.
   - *HTML*: the corner `<th>` gains the text, `scope="col"`, and drops
     `aria-hidden` (per the note already in HTML_RENDERER.md). Empty
     corner unchanged. Text HTML-escaped like all header text.
   - *Excel*: text in the bottom corner cell `A{header_start + H - 1}`,
     `col_header` role styling, written via `_write_text_cell` (formula
     hardening applies); column-A width calc includes it (existing
     40-char cap).
5. **Out of scope** (unchanged by this memo): col-dim labels (v0.2
   spanner), category renames via `table.labels` (v0.2 per FREQ_API.md
   open question 3), metric/stat display names.

### Doc amendments carried by the implementation

- `freq()` / `tabulate()` docstrings: state precisely what renders
  (row-dim labels, all three renderers) and that col-dim labels are
  stored for v0.2.
- FREQ_API.md §"Display labels" row + TABULATE_API.md equivalent:
  same correction.
- HTML_RENDERER.md corner comments: "until v0.2" → describes the
  implemented behavior.
- EXCEL_RENDERER.md corner note: same.

## Tickets

- **T5a** — corner-label rendering in text, HTML, Excel per rules 1-4;
  tests per renderer (label= end-to-end, `table.labels` precedence,
  multi-dim join, unlabeled output unchanged); doc amendments above.
- *(v0.2 backlog)* col-dim spanner row; category renames; theming.
