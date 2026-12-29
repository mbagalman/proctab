# Design notes (internal)

These files are development records for people working on proctab. They are
not user documentation. If you want to use the library, start at the
[documentation index](../README.md).

The memos were written before or during implementation to settle a design.
They are kept because code comments and tests cite them, and because they
record why a choice was made. Read them with that in mind:

- Sections titled "Open questions", "Recommended decisions", "Implementation
  tickets (proposed)", and "Next step" describe the state of the project when
  the memo was written. Most of those questions are resolved and the tickets
  are done.
- Where a memo and the user documentation disagree, the user documentation
  and the code are correct.

| File | What it records |
| --- | --- |
| [TABLE_MODEL.md](TABLE_MODEL.md) | The in-memory table model: axes, nodes, missing reasons, the renderer contract, and the export schema. |
| [FREQ_API.md](FREQ_API.md) | The `freq()` argument design and its edge cases. |
| [TABULATE_API.md](TABULATE_API.md) | The `tabulate()` argument design, including the decision not to add a tuple-list `values=` form. |
| [HTML_RENDERER.md](HTML_RENDERER.md) | HTML structure, class names, escaping rules, and format resolution. |
| [EXCEL_RENDERER.md](EXCEL_RENDERER.md) | Sheet layout, number-format translation, and styling. |
| [DIMENSION_LABELS.md](DIMENSION_LABELS.md) | Where dimension labels render, and why only row-dimension labels render today. |
| [V0_1_IMPLEMENTATION_LOG.md](V0_1_IMPLEMENTATION_LOG.md) | Ticket-by-ticket history of the `0.1.0a1` build, including the pre-release review fixes. |
| [VISION.md](VISION.md) | The original product sketch. Historical. |
| [ProcTabulate.md](ProcTabulate.md) | The original one-paragraph brief. Historical. |

## Adding to this directory

Put new design memos, decision records, and work logs here. Keep `docs/`
itself for pages a user of the library would read. When a design ships,
describe the resulting behavior in the matching user page instead of pointing
users at the memo.
