# Counterweight Single-Term Formula Expansion — Design

## Problem

`field_writer.set_counterweight` fills Section 9's counterweight formula paragraph by matching exactly 5 contiguous bold run-groups in the paragraph (`weight1, count1, weight2, count2, total`), corresponding to the template shape `"W1 kg X C1 pcs + W2 kg X C2 pcs = Total kg"`. This assumption was verified against the project's bundled fixture, which does have that two-term shape.

A real base document (`PL44444.docx`, encountered during manual QA of the Counterweight/Load Test extraction feature) has a **single-term** Counterweight paragraph instead: `"20 kg X 90 pcs = 1800 kg"` — only 3 bold groups (`weight, count, total`), because that job's counterweight used one block size, not two. When a *later* job reuses this document as a base but needs two block sizes (e.g. `48 kg X 36 pcs + 8.9 kg X 3 pcs = 1754.7 kg`), `set_counterweight`'s 5-group match fails, it returns `0`, and the line is silently left at its stale single-term value on every regeneration (flagged via the existing `not_written` warning dialog, which is easy to miss).

This is a real structural mismatch, not a value-substitution bug: writing a two-term answer into a single-term paragraph requires adding new formatted text/runs to the paragraph, not just overwriting existing run text (which is all `field_writer.py` does anywhere else today).

## Decision

Extend `set_counterweight` to detect the 3-bold-group (single-term) case and **expand** the paragraph into the 5-group (two-term) structure before writing, rather than requiring a different base document or leaving the value stale. The existing 5-group path is unchanged.

## Detection

Same paragraph-selection logic as today (the one paragraph in Section 9 containing `'kg X'` and `'='`). Where the group-count check currently only accepts `5`, it now also accepts `3`:

- `5` groups: existing behavior, unchanged (direct value substitution, no structural change).
- `3` groups: expand (see below), then substitute.
- Any other count: unsupported, same as today - `continue`/fall through, eventually `return 0` (existing warning-dialog path).

`set_counterweight` is only ever called by `app.py`'s `generate()` when all four of `weight1`/`count1`/`weight2`/`count2` are non-blank (per the existing `all(counterweight_raw)` gate), so there is no case of "3 groups found, but only one term was actually wanted" reaching this function - a call always means the caller wants the two-term shape.

## Expansion algorithm

Given the 3 bold groups (`weight`, `count`, `total`) and the paragraph's own existing non-bold text around them:

1. `sep1` = the non-bold run text between the `weight` group and the `count` group (e.g. `"kg X "`). Reused verbatim for both the first pair (`weight1` → `count1`) and the new second pair (`weight2` → `count2`) - the label text separating a weight from its count is assumed identical for both blocks.
2. `sep2` = the non-bold run text between the `count` group and the `total` group (e.g. `"pcs = "`). This becomes the final separator (`count2` → `total`) unchanged. A copy of it with its `=` character replaced by `+` becomes the new `count1` → `weight2` separator (e.g. `"pcs + "`).
3. `trailing` = the non-bold run text after the `total` group (e.g. `"kg"`). Reused verbatim at the end.
4. **Safety check:** `sep2` must contain exactly one `=` character to substitute. If it doesn't (the paragraph's shape doesn't closely enough match the expected pattern), bail out - don't guess. This paragraph is treated as unsupported, same as any other non-3/non-5 group count: `continue`/`return 0`, surfaced via the existing `not_written` warning.
5. Before mutating anything, clone formatting (`rPr`, via `deepcopy` of the run's `_r.rPr` element or equivalent) from one existing bold run (e.g. the `weight` group's first run) and one existing non-bold run (e.g. `sep1`'s run) - these become the format templates for every new run.
6. Clear all of the paragraph's existing runs, then rebuild it by adding new runs in the full two-term sequence: `weight1` (bold), `sep1` (non-bold), `count1` (bold), `sep2-with-plus` (non-bold), `weight2` (bold), `sep1` (non-bold), `count2` (bold), `sep2` (non-bold), `total` (bold), `trailing` (non-bold) - applying the cloned bold/non-bold formatting to each new run as it's added.
7. Proceed with the existing value-substitution/whitespace-preservation logic (now operating on the freshly-rebuilt 5-group paragraph) unchanged.

Rebuilding (clearing and re-adding every run) is chosen over surgical mid-paragraph XML insertion because this paragraph's formatting is simple (bold vs. non-bold, one consistent font), so a full rebuild carries no meaningful fidelity risk while avoiding the more fragile position-math and lxml `addnext`/`addprevious` bookkeeping that surgical insertion would need.

## Error handling

No new error-handling paths beyond what's described above: an unsupported/unexpected paragraph shape (group count not in `{3, 5}`, or a 3-group paragraph whose `sep2` doesn't cleanly substitute) falls through to the existing `return 0` → `app.py`'s `not_written.append('counterweight')` → warning dialog. Nothing is silently guessed.

## Testing

Add to `tests/test_field_writer.py`:

- A new, fixture-independent test that constructs a minimal single-term `"20 kg X 90 pcs = 1800 kg"`-shaped paragraph (3 bold groups) matching what was found in the real document, calls `set_counterweight` with two-term values (`weight1=48, count1=36, weight2=8.9, count2=3`), and asserts the resulting paragraph text reads `"48 kg X 36 pcs + 8.9 kg X 3 pcs = 1754.7 kg"`.
- The existing `test_set_counterweight_fills_formula_and_computes_total` (5-group fixture path) and `test_set_counterweight_handles_decimal_weights_without_float_noise` remain as regression coverage that the unchanged 5-group path still works.
