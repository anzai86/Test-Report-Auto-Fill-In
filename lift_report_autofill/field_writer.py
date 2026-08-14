"""Label-anchored read/write engine for the Lift Test Report .docx template.

The template distinguishes a "user-typed answer" from "fixed boilerplate text"
purely by bold formatting: typed-in values are bold runs, while labels, units,
and tab characters are not. This module locates a label's text within a
section (sections are delimited by the ten single-cell header tables in the
document), finds the separator that follows it (default ``:``, but some
fields use ``>`` or ``=``), and replaces the contiguous bold run(s) that come
after the separator with a new value.
"""
import re

from docx.table import Table
from docx.text.paragraph import Paragraph

DEFAULT_SEP = r'\.?\s*:?\s*'


def iter_block_items(document):
    """Yield ('p', Paragraph) or ('tbl', Table) for every top-level body child,
    in true document order."""
    body = document.element.body
    for child in body.iterchildren():
        if child.tag.endswith('}p'):
            yield ('p', Paragraph(child, document))
        elif child.tag.endswith('}tbl'):
            yield ('tbl', Table(child, document))


def build_section_map(document):
    """Group the document's paragraphs/tables under the section header they
    follow. Section headers are single-cell tables whose only cell starts
    with '<digits>.' (e.g. '1. SPECIFICATION', '5.\tRefuge Spaces (Car Top)').
    The header table itself is not included in its own section's list.
    """
    sections = {}
    current_title = None
    for kind, obj in iter_block_items(document):
        if kind == 'tbl':
            first_cell_text = obj.rows[0].cells[0].text.strip()
            if re.match(r'^\d+\.', first_cell_text):
                current_title = first_cell_text
                sections[current_title] = []
                continue
        if current_title is not None:
            sections[current_title].append(obj)
    return sections


def _find_bold_span(paragraph, anchor, sep, occurrence_index=0):
    """Locate the run indices making up the bold value that follows the
    occurrence_index-th match of `anchor` (separated by `sep`) in
    `paragraph`. Returns a list of run indices, or None if no such bold span
    is found.
    """
    runs = paragraph.runs
    offsets = []
    pos = 0
    for r in runs:
        offsets.append(pos)
        pos += len(r.text)
    full_text = paragraph.text

    matches = list(re.finditer(re.escape(anchor), full_text))
    if occurrence_index >= len(matches):
        return None
    m = matches[occurrence_index]

    # The separator does not always sit immediately against the anchor - e.g.
    # "Br  E-- >" has an arrow glyph and label text between the anchor
    # ("Br") and the literal ">" separator. Search forward for it rather than
    # requiring an exact match right at the anchor's end.
    sep_m = re.search(sep, full_text[m.end():])
    if sep_m is None:
        return None
    value_start = m.end() + sep_m.end()

    def run_at(charpos):
        for i in range(len(runs) - 1, -1, -1):
            if offsets[i] <= charpos:
                return i
        return 0

    i = run_at(value_start)
    value_indices = []
    while i < len(runs):
        r = runs[i]
        # A run containing an embedded newline (a soft line-break within the
        # same paragraph, e.g. multiple stacked "label = value" lines) always
        # marks a hard boundary - even if it happens to be bold - because it
        # belongs to the next line, not this value.
        if '\n' in r.text:
            break
        if r.font.bold:
            # A bold run that is itself pure whitespace (e.g. a bold space
            # between two bold words) is still part of the value - only a
            # non-bold run ends the value span.
            value_indices.append(i)
            i += 1
            continue
        if r.text.strip() == '' and not value_indices:
            # Leading non-bold whitespace before the value has started yet:
            # skip over it (e.g. stray whitespace left over from run
            # splitting), it isn't part of the label or the value.
            i += 1
            continue
        break
    return value_indices or None


def _apply_span(paragraph, span, new_value):
    """Replace the first run in `span` with `new_value` and clear the rest.
    A cleared run that was itself pure whitespace is reset to a single space
    (not emptied) so a following unit suffix doesn't get glued to the value
    (e.g. "610 kg" clearing to "610kg" instead of leaving "700 kg")."""
    runs = paragraph.runs
    runs[span[0]].text = new_value
    for idx in span[1:]:
        runs[idx].text = ' ' if runs[idx].text.strip() == '' else ''


def set_field_value(document, anchor, new_value, section, sep=DEFAULT_SEP, occurrence_index=0):
    """Find the occurrence_index-th match of `anchor` within `section`'s
    paragraphs that has a following bold value span, replace it with
    `new_value`, and return the number of paragraphs changed (0 or 1)."""
    sections = build_section_map(document)
    if section not in sections:
        raise KeyError(f"Unknown section {section!r}. Known: {list(sections)}")
    changed = 0
    for obj in sections[section]:
        if not isinstance(obj, Paragraph):
            continue
        span = _find_bold_span(obj, anchor, sep, occurrence_index)
        if span is None:
            continue
        _apply_span(obj, span, new_value)
        changed += 1
    return changed


def set_field_value_all_pages(document, anchor, new_value, sep=DEFAULT_SEP):
    """Like set_field_value but searches the whole document (no section
    scoping) and updates every matching occurrence. Used for the header fields
    that repeat on each page (Project No, Blk/Lift No, Site Name) and for
    single-occurrence preamble fields like test_date."""
    changed = 0
    for p in document.paragraphs:
        span = _find_bold_span(p, anchor, sep, occurrence_index=0)
        if span is None:
            continue
        _apply_span(p, span, new_value)
        changed += 1
    return changed


def set_counterweight(document, weight1, count1, weight2, count2):
    """Fill Section 9's counterweight formula paragraph
    ('30 kg X 43 pcs + 10 kg X 1 pcs = 1300 kg') and compute its total. This
    paragraph carries no label text at all - every value is its own bold run
    (or short run of bold runs) with no preceding anchor word - so the
    label-anchored set_field_value mechanism cannot address it; this is a
    dedicated function instead.

    Verified against the real fixture (tests/fixtures/T890 L1.docx, Section
    9): the paragraph's 17 runs do form exactly 5 contiguous bold run-groups
    in run order - [30][ ], [43][ ], [10], [1 ], [1][300][ ] - matching the
    brief's assumed shape (weight1, count1, weight2, count2, total), so the
    grouping/matching logic below is unchanged from the brief.

    One real deviation from the brief's illustrative code: the count2 value
    ('1 ') is the ONLY group where the trailing space that separates it from
    the following label word ("pcs") is baked into the same bold run as the
    digit, rather than living in a separate (preserved) whitespace run - the
    other four groups' trailing spaces survive automatically because
    _apply_span resets a whitespace-only *cleared* run to ' ' rather than ''.
    Naively overwriting count2's run with just str(count2) would drop that
    space and glue the value to "pcs" (e.g. "2pcs"). To avoid that, a
    single-run group's original trailing whitespace is preserved by
    appending it to the new value before calling _apply_span.
    """
    total = weight1 * count1 + weight2 * count2
    sections = build_section_map(document)
    target = sections['9.\tCOUNTERWEIGHT']
    for obj in target:
        if not isinstance(obj, Paragraph):
            continue
        if 'kg X' not in obj.text or '=' not in obj.text:
            continue
        bold_run_groups = []
        current = []
        for i, r in enumerate(obj.runs):
            if r.font.bold:
                current.append(i)
            elif current:
                bold_run_groups.append(current)
                current = []
        if current:
            bold_run_groups.append(current)
        if len(bold_run_groups) != 5:
            continue
        values = [str(weight1), str(count1), str(weight2), str(count2), str(total)]
        for group, value in zip(bold_run_groups, values):
            if len(group) == 1:
                # Preserve any trailing whitespace baked into this single
                # run's original text (see count2 case in the docstring)
                # rather than letting a bare digit swallow it.
                orig = obj.runs[group[0]].text
                trailing_ws = orig[len(orig.rstrip()):]
                value = value + trailing_ws
            _apply_span(obj, group, value)
        return 1
    return 0


def set_table_cell(table, row, col, new_value):
    """Overwrite a table cell's text directly (used for the Load Test
    table)."""
    cell = table.rows[row].cells[col]
    paragraph = cell.paragraphs[0]
    for run in paragraph.runs[1:]:
        run.text = ''
    if paragraph.runs:
        paragraph.runs[0].text = new_value
    else:
        paragraph.add_run(new_value)
