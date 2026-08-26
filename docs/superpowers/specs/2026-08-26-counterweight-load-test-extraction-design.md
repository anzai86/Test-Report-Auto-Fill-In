# Counterweight & Load Test Table Auto-Extraction — Design

## Problem

Section 9 (Counterweight: `weight1`/`count1`/`weight2`/`count2`) and Section 10 (the Load Test table's 20 numeric cells) are currently manual-entry-only in the GUI (`app.py`) - blank `tk.StringVar()` boxes with no pre-fill from the handwritten source. Every other field in scope (Sections 1-8) is auto-extracted via the local vision model and presented for review. This gap was surfaced when manual QA of a generated report found wrong values in these two sections and it turned out the app had never looked at the PDF for them at all.

The original project design (`docs/superpowers/specs/2026-08-12-lift-report-autofill-design.md`) already scoped Sections 1-10 for extraction and explicitly states the founding principle this design extends: *"A field the model can't confidently read is left blank in the review form (not guessed), and visually flagged so the user notices it during review."* That principle was never applied to these two sections; this design completes it.

## Scope

- **In scope:** auto-extracting Counterweight (Section 9) and the Load Test table (Section 10, labeled "8. LOAD TEST" on the source PDF - see Note on numbering below) from the existing page-2 source image, pre-filling the GUI, with blank-over-guess behavior for anything unreadable.
- **Out of scope:** pages 3-4 of the handwritten source ("11. TESTING CHECK LIST" and preceding checkbox sections) - confirmed to exist (the source PDF has 4 pages; the app only reads pages 1-2) but has no corresponding fields in the Word template, matching the original design's stated out-of-scope boundary. Not touched by this design.

**Note on section numbering:** the source PDF's own section numbers differ from the output `.docx` template's. On the source form, Load Test is "8." and Levelling Test is "10."; in the `.docx` template (and `field_schema.py`'s `SEC8`/`SEC10`), it's the reverse. This design only affects how fields are *read* from the source page image, not where they're *written*, so this doesn't change any existing write-side anchors - noted here only so prompts describing "the Load Test table" to the vision model reference the source page's actual "8. LOAD TEST" heading, not "Section 10".

## Field definitions (`field_schema.py`)

Two new field-dict lists, extraction-only (never added to `ALL_FIELDS`, never passed to `set_field_value` - these two sections are written via the existing dedicated `set_counterweight`/`set_table_cell` functions):

```python
COUNTERWEIGHT_EXTRACT_FIELDS = [
    {'key': 'cwt_weight1', 'anchor': 'Counterweight formula, first weight (kg)',
     'type': 'number', 'unit': 'kg',
     'hint': 'Section 9 COUNTERWEIGHT has one handwritten line shaped like '
             '"W1 kg X C1 pcs + W2 kg X C2 pcs = Total kg". This is W1, the first weight.'},
    {'key': 'cwt_count1', 'anchor': 'Counterweight formula, first piece count', 'type': 'number',
     'hint': 'Section 9 COUNTERWEIGHT has one handwritten line shaped like '
             '"W1 kg X C1 pcs + W2 kg X C2 pcs = Total kg". This is C1, the first piece count.'},
    {'key': 'cwt_weight2', 'anchor': 'Counterweight formula, second weight (kg)',
     'type': 'number', 'unit': 'kg',
     'hint': 'Section 9 COUNTERWEIGHT has one handwritten line shaped like '
             '"W1 kg X C1 pcs + W2 kg X C2 pcs = Total kg". This is W2, the second weight.'},
    {'key': 'cwt_count2', 'anchor': 'Counterweight formula, second piece count', 'type': 'number',
     'hint': 'Section 9 COUNTERWEIGHT has one handwritten line shaped like '
             '"W1 kg X C1 pcs + W2 kg X C2 pcs = Total kg". This is C2, the second piece count.'},
]
```

(The formula's `Total` is never extracted - `set_counterweight` already computes it from the four values above.)

```python
_LOAD_TEST_EXTRACT_COLS = [
    ('up_current', 'Current (A) under UP', 'A'),
    ('up_voltage', 'Voltage (V) under UP', 'V'),
    ('down_current', 'Current (A) under DOWN', 'A'),
    ('down_voltage', 'Voltage (V) under DOWN', 'V'),
]

LOAD_TEST_TABLE_EXTRACT_FIELDS = [
    {'key': f'load_test_{load}_{col}',
     'anchor': f'Load Test table, row "{load}%", column "{col_label}"',
     'type': 'number', 'unit': unit,
     'hint': 'This is the "8. LOAD TEST" table on the source page. It has 6 rows including '
             '110% - ignore that row entirely, there is no field to fill for it here.'}
    for load in (0, 25, 50, 75, 100)
    for col, col_label, unit in _LOAD_TEST_EXTRACT_COLS
]
```

20 dicts total. Keys are built from `load`/`col` to match `app.py`'s existing `LOAD_TEST_LOADS`/`LOAD_TEST_COLUMNS` naming, so results map directly into `table_entries[(load, col)]`.

Both lists reuse the existing field-dict shape (`key`/`anchor`/`type`/`unit`/`hint`) that `extractor.build_prompt` already understands - no changes to `extractor.py` are needed. `anchor` here is a descriptive label shown to the vision model (there is no real printed label text to search for, unlike anchor-based write fields), not a literal string match target.

## Extraction call flow (`app.py`)

In `run_extraction()`, after the existing `page2_raw = self._extract_page(1, PAGE_2_FIELDS, ...)` call:

- **Counterweight** is bundled into a natural extension: add `COUNTERWEIGHT_EXTRACT_FIELDS` to that *same* page-2 call (small, 4-field addition to an already-large field list - low risk).
- **Load Test table** gets its **own dedicated call**: `load_test_raw = self._extract_page(1, LOAD_TEST_TABLE_EXTRACT_FIELDS, "load test table (section 8)")`, reusing the same already-rendered page-2 image. Kept separate because a 20-cell grid is a known weak spot for the local vision model (row/column misalignment), and bundling it into the ~30-field page-2 prompt would add noise on exactly the field type least able to tolerate it.

Both go through the existing `_extract_page` helper unchanged (same status message / error dialog / RuntimeError handling as every other page field today).

Populate the GUI from the results:
- `self.counterweight_entries[name] = tk.StringVar(value=cwt_raw.get(f'cwt_{name}', ''))` for `name in ('weight1', 'count1', 'weight2', 'count2')` (`cwt_raw` merged from the page-2 call).
- `self.table_entries[(load, col)] = tk.StringVar(value=load_test_raw.get(f'load_test_{load}_{col}', ''))`.

## GUI: blank-over-guess visibility

Extend the pink-if-blank highlighting `_add_field_row` already applies (`bg='#ffe0e0' if not value else 'white'`, updated live via a `StringVar` trace) to the Counterweight and Load Test table entries, which today use plain `tk.Entry` with no such treatment. Factor the bg-trace logic out of `_add_field_row` into a small shared helper (e.g. `_make_entry(parent, var)`) used by all three entry-creation call sites, so a blank cell in either new section is now visually flagged for review exactly like every other field - closing the gap between "the model should leave it blank when unsure" and "the reviewer can actually see that it did."

No changes to `generate()` - it already reads from `counterweight_entries`/`table_entries` regardless of where their values came from; a blank still means "skip counterweight" / an empty cell, same as today.

## Error handling

No new error paths. Both new calls go through `_extract_page`, which already catches `extract_fields`'s `RuntimeError` (Ollama unreachable / model not pulled), shows the existing error dialog, and blanks the affected fields - identical behavior to every other page-1/page-2 field today.

## Testing

- Extend `tests/test_extractor.py` with cases confirming `build_prompt` renders `COUNTERWEIGHT_EXTRACT_FIELDS` and `LOAD_TEST_TABLE_EXTRACT_FIELDS` correctly (labels/hints present, unit handling for the 20 load-test cells, all 20 keys distinct).
- Add a small `field_schema.py` test asserting `LOAD_TEST_TABLE_EXTRACT_FIELDS` has exactly 20 entries with keys matching `app.py`'s `(load, col)` pairs, and `COUNTERWEIGHT_EXTRACT_FIELDS` has exactly 4 entries with the expected keys.
- No test for the GUI wiring itself beyond what's practical without a live Tkinter/Ollama environment - covered by the existing manual-verification-in-app.py convention already documented at the top of `app.py` ("this is UI wiring, not business logic - it is verified by manually running the app").
