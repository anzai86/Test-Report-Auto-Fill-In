import docx
import pytest
from lift_report_autofill.field_writer import (
    build_section_map, set_field_value, set_field_value_all_pages, set_table_cell, set_counterweight,
)

FIXTURE = r"tests/fixtures/T890 L1.docx"


def load():
    return docx.Document(FIXTURE)


def test_build_section_map_finds_all_ten_sections():
    sections = build_section_map(load())
    assert len(sections) == 10
    assert '1. SPECIFICATION' in sections
    assert '10.\tLOAD TEST' in sections


def test_set_field_value_simple_colon_field():
    doc = load()
    n = set_field_value(doc, '\tCapacity', '700 kg', section='1. SPECIFICATION')
    assert n == 1
    assert '700 kg' in doc.paragraphs[7].text
    assert '610 kg' not in doc.paragraphs[7].text
    # sibling field on the same line/paragraph must be untouched
    assert 'PL/FL' in doc.paragraphs[7].text


def test_set_field_value_does_not_match_across_sections():
    # "Speed" (section 1) must not match "Electrical Tripping Speed" (section 3)
    doc = load()
    n = set_field_value(doc, 'Speed', '99 m/min', section='1. SPECIFICATION')
    assert n == 1
    assert 'Electrical Tripping Speed' in doc.paragraphs[23].text
    assert '99' not in doc.paragraphs[23].text


def test_set_field_value_meggar_uses_greater_than_separator():
    doc = load()
    before = doc.paragraphs[18].text
    assert before.count('1000') == 2  # Br's value and U's value, both 1000 before the edit
    n = set_field_value(doc, 'Br', '2000', section='2.\tMEGGAR TEST', sep=r'>\s*')
    assert n == 1
    after = doc.paragraphs[18].text
    assert after.count('2000') == 1   # Br's value changed
    assert after.count('1000') == 1   # U's value (same paragraph) is untouched


def test_set_field_value_equals_separator_scoped_by_section_avoids_collision():
    # "Posture Signage" appears in both section 5 and section 6 with identical text;
    # each must be independently addressable.
    doc = load()
    n5 = set_field_value(doc, 'Posture Signage', 'Yes, Upright Posture Provided',
                          section='5.\tRefuge Spaces (Car Top)', sep=r'=\s*')
    n6 = set_field_value(doc, 'Posture Signage', 'No, Not Provided',
                          section='6.\tRefuge Spaces (Lift Pit)', sep=r'=\s*')
    assert n5 == 1
    assert n6 == 1
    text5 = [p.text for p in doc.paragraphs if 'Upright Posture Provided' in p.text]
    text6 = [p.text for p in doc.paragraphs if 'No, Not Provided' in p.text]
    assert len(text5) == 1
    assert len(text6) == 1


def test_set_field_value_second_occurrence_in_same_paragraph():
    # "Full Load Up Starting Current" appears twice in one paragraph (Inverter side,
    # then Power Source side) - occurrence_index selects which one. The real fixture
    # uses "=" as the separator here (verified against tests/fixtures/T890 L1.docx),
    # so it must be passed explicitly like the other non-colon fields.
    doc = load()
    n0 = set_field_value(doc, 'Full Load Up Starting Current', '25 A',
                          section='10.\tLOAD TEST', occurrence_index=0, sep=r'=\s*')
    n1 = set_field_value(doc, 'Full Load Up Starting Current', '30 A (Power Source Side, RST)',
                          section='10.\tLOAD TEST', occurrence_index=1, sep=r'=\s*')
    assert n0 == 1
    assert n1 == 1
    para_text = [p.text for p in doc.paragraphs if 'Full Load Up Starting Current' in p.text][0]
    assert '25 A' in para_text
    assert '30 A (Power Source Side, RST)' in para_text


def test_set_field_value_targets_second_bold_span_after_same_anchor():
    # "Pit Refuge Space (Area):  500 (m) X  700  (m)" packs two independent bold
    # values (width, depth) after a single anchor with no anchor text of its own
    # between them. value_occurrence=0/1 must address them independently - without
    # it, writing the second value would leave the first bold run's original text
    # ("500") dangling next to the new value, producing duplicated garbage instead
    # of a clean replacement.
    doc = load()
    n0 = set_field_value(doc, 'Pit Refuge Space (Area):  ', '500', section='6.\tRefuge Spaces (Lift Pit)',
                          value_occurrence=0)
    n1 = set_field_value(doc, 'Pit Refuge Space (Area):  ', '700', section='6.\tRefuge Spaces (Lift Pit)',
                          value_occurrence=1)
    assert n0 == 1
    assert n1 == 1
    # The double-space anchor ("Area):  ", not "Area): ") uniquely matches the data line -
    # the three "(Requirement)" reference lines above it use a single space instead.
    para_text = [p.text for p in doc.paragraphs if 'Pit Refuge Space (Area):  ' in p.text][0]
    assert para_text.endswith('Pit Refuge Space (Area):  500 (m) X  700  (m)')


def test_set_field_value_all_pages_updates_every_repeated_header():
    doc = load()
    n = set_field_value_all_pages(doc, 'Project No', 'T999')
    assert n == 3
    for p in doc.paragraphs:
        if 'Blk/Lift No' in p.text or 'Blk/Lift No.' in p.text:
            pass  # sanity: header paragraphs still present
    matches = [p.text for p in doc.paragraphs if 'T999' in p.text]
    assert len(matches) == 3


def test_set_table_cell_overwrites_load_test_table():
    doc = load()
    table = doc.tables[10]
    set_table_cell(table, 2, 1, '15.0')
    assert table.rows[2].cells[1].text.strip() == '15.0'


def test_set_counterweight_fills_formula_and_computes_total():
    doc = load()
    n = set_counterweight(doc, weight1=25, count1=40, weight2=15, count2=2)
    assert n == 1
    para_text = [p.text for p in doc.paragraphs if 'kg X' in p.text and '=' in p.text][0]
    assert '25' in para_text
    assert '40' in para_text
    assert '15' in para_text
    assert '2' in para_text
    assert '1030' in para_text  # 25*40 + 15*2 = 1030


def test_set_counterweight_handles_decimal_weights_without_float_noise():
    # weight1/weight2 are commonly decimals in real reports (e.g. an 8.9 kg
    # block alongside 48 kg ones) - 5.9 * 3 == 17.700000000000003 in raw
    # float arithmetic, so this guards that the total is rounded for display.
    doc = load()
    n = set_counterweight(doc, weight1=48, count1=36, weight2=8.9, count2=3)
    assert n == 1
    para_text = [p.text for p in doc.paragraphs if 'kg X' in p.text and '=' in p.text][0]
    assert '48' in para_text
    assert '8.9' in para_text
    assert '1754.7' in para_text  # 48*36 + 8.9*3 = 1754.7, not 1754.700000000000003
    assert '000000' not in para_text


def _make_single_term_counterweight_doc():
    """A minimal synthetic document (not the shared fixture, which has the
    two-block-size shape) whose Section 9 paragraph has the single
    block-size shape found in a real base document: 3 bold groups (weight,
    count, total), e.g. "20 kg X 90 pcs = 1800 kg" - no "+ W2 kg X C2 pcs"
    clause at all."""
    doc = docx.Document()
    table = doc.add_table(rows=1, cols=1)
    table.rows[0].cells[0].text = '9.\tCOUNTERWEIGHT'
    p = doc.add_paragraph()
    for text, bold in [('20', True), (' ', True), ('kg X ', None), ('90', True), (' ', True),
                        ('pcs = ', None), ('1800', True), (' ', True), ('kg', None)]:
        r = p.add_run(text)
        r.bold = bold
    return doc


def test_set_counterweight_expands_single_term_paragraph_to_two_terms():
    # Real base documents from a job whose counterweight used a single block
    # size have this shape instead of the fixture's two-block-size shape -
    # set_counterweight must expand it (see _expand_single_term_counterweight)
    # rather than silently leaving it at its stale single-term value forever.
    doc = _make_single_term_counterweight_doc()
    n = set_counterweight(doc, weight1=48, count1=36, weight2=8.9, count2=3)
    assert n == 1
    para_text = [p.text for p in doc.paragraphs if 'kg X' in p.text and '=' in p.text][0]
    assert para_text == '48 kg X 36 pcs + 8.9 kg X 3 pcs = 1754.7 kg'


def test_set_counterweight_single_term_expansion_preserves_bold_formatting():
    # The expansion rebuilds every run from scratch (paragraph.add_run()
    # falls back to default styling) - confirm the new runs actually copied
    # the bold/non-bold pattern from the original paragraph rather than
    # losing it, since a non-bold "value" or a bold "kg X" would silently
    # break the "bold = answer" convention the whole writer module depends on.
    doc = _make_single_term_counterweight_doc()
    set_counterweight(doc, weight1=48, count1=36, weight2=8.9, count2=3)
    para = [p for p in doc.paragraphs if 'kg X' in p.text and '=' in p.text][0]
    bold_flags = [bool(r.font.bold) for r in para.runs]
    # 5 values (bold) separated by 4 non-bold label runs, plus a final
    # non-bold trailing run for the " kg" text after the total.
    assert bold_flags == [True, False, True, False, True, False, True, False, True, False]


def test_set_counterweight_single_term_contracts_two_term_paragraph():
    # Real source PDFs commonly have only one counterweight block size filled
    # in ("20 kg X 83 pcs + ___ kg X ___ pcs = 1660 kg", second term blank) -
    # when weight2/count2 are omitted (None), set_counterweight must contract
    # the fixture's two-block-size paragraph down to the single-term shape
    # instead of refusing to write anything.
    doc = load()
    n = set_counterweight(doc, weight1=20, count1=83)
    assert n == 1
    para_text = [p.text for p in doc.paragraphs if 'kg X' in p.text and '=' in p.text][0]
    assert para_text == '20 kg X 83 pcs = 1660 kg'


def test_set_counterweight_single_term_fills_already_single_term_paragraph():
    doc = _make_single_term_counterweight_doc()
    n = set_counterweight(doc, weight1=20, count1=83)
    assert n == 1
    para_text = [p.text for p in doc.paragraphs if 'kg X' in p.text and '=' in p.text][0]
    assert para_text == '20 kg X 83 pcs = 1660 kg'


def test_set_counterweight_whole_number_float_weight_has_no_trailing_zero():
    # app.py always parses weight1/weight2 as float (via _parse_float, since
    # they're commonly decimals like 8.9 kg) even when the handwritten value
    # is a whole number like "20" - float("20") == 20.0, and a naive str()
    # would render "20.0 kg" / "1660.0 kg" in the output docx, which doesn't
    # match what's actually written on the source page ("20 kg" / "1660 kg").
    doc = load()
    n = set_counterweight(doc, weight1=20.0, count1=83)
    assert n == 1
    para_text = [p.text for p in doc.paragraphs if 'kg X' in p.text and '=' in p.text][0]
    assert para_text == '20 kg X 83 pcs = 1660 kg'


def test_set_counterweight_does_not_expand_paragraph_with_unexpected_separator():
    # If the text between count and total doesn't contain exactly one '=' to
    # swap for '+', the shape isn't safely recognizable - expansion must
    # abort rather than guess, leaving the paragraph unmatched (n == 0), same
    # as any other unsupported bold-group count.
    doc = docx.Document()
    table = doc.add_table(rows=1, cols=1)
    table.rows[0].cells[0].text = '9.\tCOUNTERWEIGHT'
    p = doc.add_paragraph()
    for text, bold in [('20', True), (' ', True), ('kg X ', None), ('90', True), (' ', True),
                        ('pcs total ', None), ('1800', True), (' ', True), ('kg', None)]:
        r = p.add_run(text)
        r.bold = bold
    n = set_counterweight(doc, weight1=48, count1=36, weight2=8.9, count2=3)
    assert n == 0
    assert p.text == '20 kg X 90 pcs total 1800 kg'  # left untouched
