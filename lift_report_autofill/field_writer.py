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


def _match_anchor_sep(full_text, anchor, sep, occurrence_index):
    """Find the occurrence_index-th match of `anchor` followed by `sep` in
    `full_text`, and return the character offset right after the separator
    (i.e. where the value starts), or None if no such match exists.

    The separator does not always sit immediately against the anchor - e.g.
    "Br → E-- >" has an arrow glyph and label text between the anchor
    ("Br") and the literal ">" separator. Search forward for it rather than
    requiring an exact match right at the anchor's end.
    """
    matches = list(re.finditer(re.escape(anchor), full_text))
    if occurrence_index >= len(matches):
        return None
    m = matches[occurrence_index]
    sep_m = re.search(sep, full_text[m.end():])
    if sep_m is None:
        return None
    return m.end() + sep_m.end()


def _find_bold_span(paragraph, anchor, sep, occurrence_index=0, value_occurrence=0):
    """Locate the run indices making up the bold value that follows the
    occurrence_index-th match of `anchor` (separated by `sep`) in
    `paragraph`. Returns a `(value_indices, prefix)` tuple, or `(None, '')`
    if no such bold span is found.

    `prefix` is the substring of the first span run that sits *before*
    `value_start` (i.e. before the actual value begins) - normally '' when
    the separator match ends exactly on a run boundary, but non-empty when
    the separator's tail character(s) happen to share one bold run with the
    value itself (Word merges adjacent same-formatted text into a single
    run, and label/separator text is occasionally bold along with the
    answer it precedes - e.g. one real fixture run's raw text is
    '\\t: CV612', all bold, so `value_start` lands mid-run on the 'C').
    Since a run can only be replaced as a whole (there's no way to slice
    just its tail via python-docx's Run API without splitting the
    underlying XML element), the caller must re-prepend `prefix` onto the
    new value before writing it back, or that leading separator/whitespace
    text is silently lost. For value_occurrence > 0 prefix is always '' -
    skipping forward past a prior span always lands exactly on a run
    boundary, never mid-run.

    `value_occurrence` addresses a field whose anchor is followed by more
    than one independently-fillable bold span - e.g. "Area:  500 (m) X  700
    (m)" packs two bold numbers after a single "Area:" anchor with no anchor
    text of its own separating them (and the digits vary per report, so a
    second fixed-text anchor can't reliably target "700" either).
    value_occurrence=0 (the default) is the first such span; 1 skips over
    the first span and its trailing non-bold separator text to reach the
    second, and so on.
    """
    runs = paragraph.runs
    offsets = []
    pos = 0
    for r in runs:
        offsets.append(pos)
        pos += len(r.text)
    full_text = paragraph.text

    value_start = _match_anchor_sep(full_text, anchor, sep, occurrence_index)
    if value_start is None:
        return None, ''

    def run_at(charpos):
        for i in range(len(runs) - 1, -1, -1):
            if offsets[i] <= charpos:
                return i
        return 0

    def collect_span(i):
        """Collect the contiguous bold run span starting at (or after
        skipping leading non-bold whitespace from) run index i. Returns
        (value_indices, next_i); value_indices is None if no bold span
        starts there."""
        value_indices = []
        while i < len(runs):
            r = runs[i]
            # A run containing an embedded newline (a soft line-break within
            # the same paragraph, e.g. multiple stacked "label = value"
            # lines) always marks a hard boundary - even if it happens to be
            # bold - because it belongs to the next line, not this value.
            if '\n' in r.text:
                break
            if r.font.bold:
                # A bold run that is itself pure whitespace (e.g. a bold
                # space between two bold words) is still part of the value -
                # only a non-bold run ends the value span.
                value_indices.append(i)
                i += 1
                continue
            if r.text.strip() == '' and not value_indices:
                # Leading non-bold whitespace before the value has started
                # yet: skip over it (e.g. stray whitespace left over from
                # run splitting), it isn't part of the label or the value.
                i += 1
                continue
            break
        if not value_indices:
            return None, i
        return value_indices, i

    i = run_at(value_start)
    for _ in range(value_occurrence):
        skipped, i = collect_span(i)
        if skipped is None:
            return None, ''
        # Skip the separator text between this span and the next (e.g. " (m)
        # X  ") to reach the start of real bold content. This must skip past
        # non-bold runs AND any bold run that is itself pure whitespace (Word
        # sometimes merges a separator's trailing space into the same bold
        # run as the value that follows it, e.g. "X" + bold-' ' + bold-'700')
        # - such a run is incidental spacing around the boundary between two
        # values, not part of either one, and collect_span would otherwise
        # swallow it into the next span and lose it when that span's first
        # run gets overwritten.
        while i < len(runs) and '\n' not in runs[i].text and not (runs[i].font.bold and runs[i].text.strip() != ''):
            i += 1

    value_indices, _ = collect_span(i)
    if value_indices is None:
        return None, ''
    # If value_start fell exactly on the first span run's boundary (the
    # common case), prefix is ''. If it fell mid-run (see docstring), prefix
    # is the leading slice of that run's original text that isn't really
    # part of the value - the caller must not lose it. Only applies when
    # value_occurrence is 0: later spans always start on a run boundary.
    first_idx = value_indices[0]
    prefix = full_text[offsets[first_idx]:value_start] if value_occurrence == 0 else ''
    return value_indices, prefix


def _find_full_line_span(paragraph, anchor, sep, occurrence_index=0):
    """Like `_find_bold_span`, but ignores bold formatting entirely: every
    run from the separator to the end of the paragraph (or an embedded
    newline, same hard boundary `_find_bold_span` respects) is taken as the
    value. Returns the same `(value_indices, prefix)` shape, or `(None, '')`.

    This is an opt-in fallback (see 'full_line_fallback' in field_schema.py)
    for a field whose base-document value is not actually bold - a real,
    recurring one-off formatting slip (e.g. machine_type's "TMLGL06B3
    (S/N:260300240)", where only the "(S/N:...)" parenthetical was bolded)
    that otherwise makes `_find_bold_span` report no fillable value at all
    and silently leaves the base document's stale text in place. Only safe
    to use for a field that is the last thing on its paragraph line - taking
    "everything to the end of the paragraph" would otherwise swallow
    unrelated label/value text belonging to a sibling field packed onto the
    same line.
    """
    runs = paragraph.runs
    offsets = []
    pos = 0
    for r in runs:
        offsets.append(pos)
        pos += len(r.text)
    full_text = paragraph.text

    value_start = _match_anchor_sep(full_text, anchor, sep, occurrence_index)
    if value_start is None:
        return None, ''

    def run_at(charpos):
        for i in range(len(runs) - 1, -1, -1):
            if offsets[i] <= charpos:
                return i
        return 0

    value_indices = []
    i = run_at(value_start)
    while i < len(runs):
        if '\n' in runs[i].text:
            break
        value_indices.append(i)
        i += 1
    if not value_indices:
        return None, ''
    first_idx = value_indices[0]
    prefix = full_text[offsets[first_idx]:value_start]
    return value_indices, prefix


def _apply_span(paragraph, span, new_value, prefix=''):
    """Replace the first run in `span` with `prefix + new_value` and clear
    the rest. `prefix` (see `_find_bold_span`) is any leading text that
    shared a single bold run with the value but isn't actually part of it
    (typically separator characters like ": " or "\t: ") - it must be
    re-attached to the front of the first run, or it's lost outright since a
    run can only be overwritten as a whole, not sliced.

    A run that is itself pure whitespace is left untouched rather than
    cleared: it never carried any of the old value's actual characters (only
    a bold run with real content needs clearing), and leaving it alone
    preserves whatever exact whitespace the template already had there -
    e.g. the single space before a baked-in unit suffix ("610 kg" ->
    "700 kg", not "700kg"), or a tab that separates this field from the next
    one on the same line ("1 Car\tSpeed" must stay tab-separated, not
    collapse to "1 Car Speed"). Forcing every such run to a single space
    (an earlier version of this function did that) silently turned original
    tabs into spaces, which broke byte-for-byte round-tripping."""
    runs = paragraph.runs
    runs[span[0]].text = prefix + new_value
    for idx in span[1:]:
        if runs[idx].text.strip() != '':
            runs[idx].text = ''


def set_field_value(document, anchor, new_value, section, sep=DEFAULT_SEP, occurrence_index=0,
                     value_occurrence=0, full_line_fallback=False):
    """Find the occurrence_index-th match of `anchor` within `section`'s
    paragraphs that has a following bold value span, replace it with
    `new_value`, and return the number of paragraphs changed (0 or 1).
    `value_occurrence` selects which of that anchor's (possibly several)
    bold spans to target - see `_find_bold_span`.

    `full_line_fallback`, when True and no bold span is found, retries with
    `_find_full_line_span` - see that function's docstring for when this is
    safe to enable for a field."""
    sections = build_section_map(document)
    if section not in sections:
        raise KeyError(f"Unknown section {section!r}. Known: {list(sections)}")
    changed = 0
    for obj in sections[section]:
        if not isinstance(obj, Paragraph):
            continue
        span, prefix = _find_bold_span(obj, anchor, sep, occurrence_index, value_occurrence)
        if span is None and full_line_fallback:
            span, prefix = _find_full_line_span(obj, anchor, sep, occurrence_index)
        if span is None:
            continue
        _apply_span(obj, span, new_value, prefix)
        changed += 1
    return changed


def set_field_value_all_pages(document, anchor, new_value, sep=DEFAULT_SEP):
    """Like set_field_value but searches the whole document (no section
    scoping) and updates every matching occurrence. Used for the header fields
    that repeat on each page (Project No, Blk/Lift No, Site Name) and for
    single-occurrence preamble fields like test_date."""
    changed = 0
    for p in document.paragraphs:
        span, prefix = _find_bold_span(p, anchor, sep, occurrence_index=0)
        if span is None:
            continue
        _apply_span(p, span, new_value, prefix)
        changed += 1
    return changed


def _bold_run_groups(paragraph):
    """Group a paragraph's run indices into contiguous bold runs, in order -
    e.g. for runs [bold, bold, nonbold, bold] this returns [[0, 1], [3]]."""
    groups = []
    current = []
    for i, r in enumerate(paragraph.runs):
        if r.font.bold:
            current.append(i)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def _add_formatted_run(paragraph, template_run, text):
    """Append a new run with `text` to `paragraph`, copying `template_run`'s
    formatting (bold/italic/underline/font name/size/color). paragraph.add_run()
    alone falls back to the paragraph's default style, which may not match an
    existing run's explicit formatting."""
    new_run = paragraph.add_run(text)
    new_run.bold = template_run.font.bold
    new_run.italic = template_run.font.italic
    new_run.underline = template_run.font.underline
    new_run.font.name = template_run.font.name
    new_run.font.size = template_run.font.size
    if template_run.font.color.type is not None:
        new_run.font.color.rgb = template_run.font.color.rgb
    return new_run


def _expand_single_term_counterweight(paragraph, groups):
    """A real base document (from a job whose counterweight used a single
    block size) can have a Counterweight paragraph shaped like
    "20 kg X 90 pcs = 1800 kg" - 3 bold groups (weight, count, total) - rather
    than the two-block-size shape set_counterweight normally expects (5 bold
    groups: weight1, count1, weight2, count2, total). If `groups` is such a
    3-group paragraph, this rewrites it in place to the 5-group shape (e.g.
    "20 kg X 90 pcs + 20 kg X 90 pcs = 1800 kg", with the duplicated values
    as placeholders) so the normal 5-group value substitution below can run
    against it unchanged. Returns True if expanded, False if the paragraph
    doesn't look safely expandable (left untouched either way - the caller's
    existing "unsupported shape" fallback handles False, same as any other
    unrecognized group count).

    The paragraph's own existing non-bold text is reused rather than
    hardcoding literal separator strings, so this isn't sensitive to exact
    spacing/capitalization: the text between the weight and count groups
    (e.g. "kg X ") is reused for both block-size pairs, and the text between
    count and total (e.g. "pcs = ") is reused as the final separator, with a
    copy of it (its single "=" swapped for "+") used as the new count1 ->
    weight2 separator. If that text doesn't contain exactly one "=" to swap,
    the shape isn't safely recognizable and expansion is aborted rather than
    guessed at.

    Formatting for every new run is cloned from one existing bold run and one
    existing non-bold run (via _add_formatted_run) - full paragraph rebuild
    (clear all runs, re-add in the new order) rather than surgical XML
    insertion, since this paragraph's formatting is simple (bold vs.
    non-bold, one consistent font) and a rebuild avoids the fragile
    position-math/lxml insertion bookkeeping surgical insertion would need.
    """
    runs = paragraph.runs
    weight_group, count_group, total_group = groups
    sep1 = ''.join(runs[i].text for i in range(weight_group[-1] + 1, count_group[0]))
    sep2 = ''.join(runs[i].text for i in range(count_group[-1] + 1, total_group[0]))
    trailing = ''.join(r.text for r in runs[total_group[-1] + 1:])
    if sep2.count('=') != 1:
        return False
    sep2_plus = sep2.replace('=', '+', 1)

    weight_text = ''.join(runs[i].text for i in weight_group)
    count_text = ''.join(runs[i].text for i in count_group)
    total_text = ''.join(runs[i].text for i in total_group)

    bold_template = runs[weight_group[0]]
    nonbold_template = runs[weight_group[-1] + 1]

    for r in list(paragraph.runs):
        r.element.getparent().remove(r.element)

    _add_formatted_run(paragraph, bold_template, weight_text)
    _add_formatted_run(paragraph, nonbold_template, sep1)
    _add_formatted_run(paragraph, bold_template, count_text)
    _add_formatted_run(paragraph, nonbold_template, sep2_plus)
    _add_formatted_run(paragraph, bold_template, weight_text)
    _add_formatted_run(paragraph, nonbold_template, sep1)
    _add_formatted_run(paragraph, bold_template, count_text)
    _add_formatted_run(paragraph, nonbold_template, sep2)
    _add_formatted_run(paragraph, bold_template, total_text)
    if trailing:
        _add_formatted_run(paragraph, nonbold_template, trailing)
    return True


def _contract_two_term_counterweight(paragraph, groups):
    """The mirror of _expand_single_term_counterweight: a real source PDF
    commonly has only one counterweight block size filled in (e.g.
    "20 kg X 83 pcs + ___ kg X ___ pcs = 1660 kg", second weight/count left
    blank), while the base .docx being filled has the two-block-size shape
    (5 bold groups: weight1, count1, weight2, count2, total). This rewrites
    such a paragraph in place to the single-term 3-group shape (weight1,
    count1, total) by dropping the weight2/count2 groups and the "+ ..."
    clause between count1 and weight2, so the normal single-term
    substitution can run against it unchanged.

    Unlike the expand direction, no separator format needs to be inferred or
    swapped ('+' -> '=') - the existing separator between count2 and total
    (e.g. "pcs = ") already reads correctly as the new count1 -> total
    separator, so this always succeeds."""
    runs = paragraph.runs
    weight1_group, count1_group, _weight2_group, count2_group, total_group = groups
    sep1 = ''.join(runs[i].text for i in range(weight1_group[-1] + 1, count1_group[0]))
    sep_final = ''.join(runs[i].text for i in range(count2_group[-1] + 1, total_group[0]))
    trailing = ''.join(r.text for r in runs[total_group[-1] + 1:])

    weight1_text = ''.join(runs[i].text for i in weight1_group)
    count1_text = ''.join(runs[i].text for i in count1_group)
    total_text = ''.join(runs[i].text for i in total_group)

    bold_template = runs[weight1_group[0]]
    nonbold_template = runs[weight1_group[-1] + 1]

    for r in list(paragraph.runs):
        r.element.getparent().remove(r.element)

    _add_formatted_run(paragraph, bold_template, weight1_text)
    _add_formatted_run(paragraph, nonbold_template, sep1)
    _add_formatted_run(paragraph, bold_template, count1_text)
    _add_formatted_run(paragraph, nonbold_template, sep_final)
    _add_formatted_run(paragraph, bold_template, total_text)
    if trailing:
        _add_formatted_run(paragraph, nonbold_template, trailing)
    return True


def _fill_bold_groups(paragraph, bold_run_groups, values):
    for group, value in zip(bold_run_groups, values):
        if len(group) == 1:
            # Preserve any trailing whitespace baked into this single run's
            # original text (e.g. the fixture's count2 group, '1 ') rather
            # than letting a bare digit swallow it and glue the value to the
            # following label word (e.g. "2pcs").
            orig = paragraph.runs[group[0]].text
            trailing_ws = orig[len(orig.rstrip()):]
            value = value + trailing_ws
        _apply_span(paragraph, group, value)


def _format_number(value):
    """Render a counterweight weight/total for display, stripping a spurious
    trailing '.0' from an integer-valued float. app.py always parses
    weight1/weight2 as float (since they're commonly decimals like 8.9 kg),
    even when the handwritten value is a whole number like "20" -
    float("20") == 20.0, and total (computed from weight1/weight2) inherits
    that float-ness too. A naive str() would then render "20.0 kg" /
    "1660.0 kg", which doesn't match what's actually written on the source
    page ("20 kg" / "1660 kg"). A genuine decimal (8.9) is shown as-is."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def set_counterweight(document, weight1, count1, weight2=None, count2=None):
    """Fill Section 9's counterweight formula paragraph
    ('30 kg X 43 pcs + 10 kg X 1 pcs = 1300 kg') and compute its total. This
    paragraph carries no label text at all - every value is its own bold run
    (or short run of bold runs) with no preceding anchor word - so the
    label-anchored set_field_value mechanism cannot address it; this is a
    dedicated function instead.

    weight2/count2 are optional: a real source PDF commonly has only one
    counterweight block size filled in, with the second weight/count left
    blank on the page. Passing both as None (the default) writes the
    single-term shape ('20 kg X 83 pcs = 1660 kg') instead, contracting a
    two-block-size base paragraph to match if needed (see
    _contract_two_term_counterweight). Passing only one of weight2/count2 is
    not supported - the caller must resolve that ambiguity itself.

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
    _apply_span leaves a whitespace-only *cleared* run untouched (its
    original whitespace, whatever it is, is simply never overwritten).
    Naively overwriting count2's run with just str(count2) would drop that
    space and glue the value to "pcs" (e.g. "2pcs"). To avoid that, a
    single-run group's original trailing whitespace is preserved by
    appending it to the new value before calling _apply_span.
    """
    single_term = weight2 is None and count2 is None
    # weight1/weight2 are commonly decimals in real reports (e.g. 8.9 kg blocks
    # alongside 48 kg ones), so this arithmetic can accumulate float noise
    # (5.9 * 3 == 17.700000000000003) - round to 2 decimal places before display.
    # _format_number (used below wherever this total is rendered) strips the
    # trailing '.0' that round() leaves on an integer-valued float result.
    total = round(weight1 * count1 + (0 if single_term else weight2 * count2), 2)
    sections = build_section_map(document)
    target = sections['9.\tCOUNTERWEIGHT']
    for obj in target:
        if not isinstance(obj, Paragraph):
            continue
        if 'kg X' not in obj.text or '=' not in obj.text:
            continue
        bold_run_groups = _bold_run_groups(obj)
        if single_term:
            if len(bold_run_groups) == 5:
                if not _contract_two_term_counterweight(obj, bold_run_groups):
                    continue
                bold_run_groups = _bold_run_groups(obj)
            if len(bold_run_groups) != 3:
                continue
            _fill_bold_groups(obj, bold_run_groups,
                               [_format_number(weight1), str(count1), _format_number(total)])
            return 1
        if len(bold_run_groups) == 3:
            # Single block-size document (see _expand_single_term_counterweight) -
            # expand to the two-block-size shape before the normal substitution
            # below, since this branch always means both block sizes are wanted.
            if not _expand_single_term_counterweight(obj, bold_run_groups):
                continue
            bold_run_groups = _bold_run_groups(obj)
        if len(bold_run_groups) != 5:
            continue
        _fill_bold_groups(obj, bold_run_groups,
                           [_format_number(weight1), str(count1), _format_number(weight2), str(count2),
                            _format_number(total)])
        return 1
    return 0


def find_section_table(document, section):
    """Locate the one real Table object living inside `section`'s block list
    (e.g. the Load Test data table in Section 10), instead of assuming a
    fixed doc.tables[N] index. A raw table index is exactly as brittle across
    differently-edited base .docx files as a paragraph index would be - the
    same problem this module's label/section-anchored approach exists to
    avoid for every other field - so callers that need "the table in section
    X" should use this rather than indexing doc.tables directly.

    Raises KeyError if `section` is unknown or contains no Table."""
    sections = build_section_map(document)
    if section not in sections:
        raise KeyError(f"Unknown section {section!r}. Known: {list(sections)}")
    tables = [obj for obj in sections[section] if isinstance(obj, Table)]
    if not tables:
        raise KeyError(f"No table found in section {section!r}")
    return tables[0]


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
