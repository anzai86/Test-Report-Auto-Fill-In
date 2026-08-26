import docx
from lift_report_autofill.field_writer import set_field_value, set_field_value_all_pages, set_table_cell
from lift_report_autofill.field_schema import SECTION_1_SPECIFICATION, HEADER_FIELDS, PREAMBLE_FIELDS, SECTION_2_MEGGAR, SECTION_3_GOVERNOR, SECTION_4_CLEARANCE, SECTION_5_REFUGE_CAR_TOP, SECTION_6_REFUGE_PIT
from lift_report_autofill.field_schema import SECTION_7_BRAKE_ROPE_SLIP, SECTION_8_LEVELLING, SECTION_10_LOAD_TEST_EXTRA

FIXTURE = r"tests/fixtures/T890 L1.docx"


def test_every_header_field_locates_all_three_occurrences():
    doc = docx.Document(FIXTURE)
    for field in HEADER_FIELDS:
        n = set_field_value_all_pages(doc, field['anchor'], 'X-TEST-VALUE', sep=field.get('sep', r'\.?\s*:?\s*'))
        assert n == 3, f"{field['key']} matched {n} times, expected 3"


def test_every_preamble_field_locates_exactly_one_occurrence():
    # PREAMBLE_FIELDS (e.g. test_date) sit before the '1. SPECIFICATION'
    # header table, so unlike HEADER_FIELDS they are not repeated per page -
    # they occur exactly once in the whole document and are written via
    # set_field_value_all_pages (no section scoping available for them).
    doc = docx.Document(FIXTURE)
    for field in PREAMBLE_FIELDS:
        n = set_field_value_all_pages(doc, field['anchor'], 'X-TEST-VALUE', sep=field.get('sep', r'\.?\s*:?\s*'))
        assert n == 1, f"{field['key']} matched {n} times, expected 1"


def test_every_section_1_field_locates_at_least_one_occurrence():
    doc = docx.Document(FIXTURE)
    for field in SECTION_1_SPECIFICATION:
        n = set_field_value(
            doc, field['anchor'], 'X-TEST-VALUE',
            section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
            occurrence_index=field.get('occurrence_index', 0),
            full_line_fallback=field.get('full_line_fallback', False),
        )
        assert n == 1, f"{field['key']} (anchor={field['anchor']!r}) matched {n} times, expected 1"


def test_machine_type_value_is_not_bold_without_fallback():
    # Documents a real, verified defect in tests/fixtures/T890 L1.docx
    # (paragraph 7): the "Machine Type" field's value "TMLGL06B3
    # (S/N:260300240)" has bold formatting only on the "(S/N:260300240)"
    # portion - "TMLGL06B3" itself has no <w:b/> on its runs, unlike every
    # other value in the document. Without full_line_fallback, set_field_value
    # requires the run immediately following the separator to be bold, so it
    # reports 0 matches here through no fault of the anchor/section/sep - this
    # pins down that the plain bold-span match genuinely can't resolve this
    # field on its own, which is why full_line_fallback=True is needed (see
    # test_machine_type_full_line_fallback_locates_and_writes_it below and
    # the field's entry in field_schema.py).
    doc = docx.Document(FIXTURE)
    field = next(f for f in SECTION_1_SPECIFICATION if f['key'] == 'machine_type')
    n = set_field_value(
        doc, field['anchor'], 'X-TEST-VALUE',
        section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
        occurrence_index=field.get('occurrence_index', 0),
    )
    assert n == 0


def test_machine_type_full_line_fallback_locates_and_writes_it():
    doc = docx.Document(FIXTURE)
    field = next(f for f in SECTION_1_SPECIFICATION if f['key'] == 'machine_type')
    assert field['full_line_fallback'] is True
    n = set_field_value(
        doc, field['anchor'], 'GETM3.2DS-100/1050 (S/N:202601150183)',
        section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
        occurrence_index=field.get('occurrence_index', 0),
        full_line_fallback=field['full_line_fallback'],
    )
    assert n == 1
    paragraph = next(p for p in doc.paragraphs if 'Machine Type' in p.text)
    assert 'GETM3.2DS-100/1050 (S/N:202601150183)' in paragraph.text
    assert 'TMLGL06B3' not in paragraph.text


def test_every_section_2_field_locates_at_least_one_occurrence():
    doc = docx.Document(FIXTURE)
    for field in SECTION_2_MEGGAR:
        n = set_field_value(
            doc, field['anchor'], 'X-TEST-VALUE',
            section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
            occurrence_index=field.get('occurrence_index', 0),
        )
        assert n == 1, f"{field['key']} (anchor={field['anchor']!r}) matched {n} times, expected 1"


def test_every_section_3_field_locates_at_least_one_occurrence():
    doc = docx.Document(FIXTURE)
    for field in SECTION_3_GOVERNOR:
        n = set_field_value(
            doc, field['anchor'], 'X-TEST-VALUE',
            section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
            occurrence_index=field.get('occurrence_index', 0),
        )
        assert n == 1, f"{field['key']} (anchor={field['anchor']!r}) matched {n} times, expected 1"


def test_every_section_4_field_locates_exactly_one_occurrence():
    doc = docx.Document(FIXTURE)
    for field in SECTION_4_CLEARANCE:
        n = set_field_value(
            doc, field['anchor'], 'X-TEST-VALUE',
            section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
            occurrence_index=field.get('occurrence_index', 0),
        )
        assert n == 1, f"{field['key']} (anchor={field['anchor']!r}) matched {n} times, expected 1"


def test_every_section_5_field_locates_exactly_one_occurrence():
    doc = docx.Document(FIXTURE)
    for field in SECTION_5_REFUGE_CAR_TOP:
        n = set_field_value(
            doc, field['anchor'], 'X-TEST-VALUE',
            section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
            occurrence_index=field.get('occurrence_index', 0),
            value_occurrence=field.get('value_occurrence', 0),
        )
        assert n == 1, f"{field['key']} (anchor={field['anchor']!r}) matched {n} times, expected 1"


def test_every_section_6_field_locates_exactly_one_occurrence():
    doc = docx.Document(FIXTURE)
    for field in SECTION_6_REFUGE_PIT:
        n = set_field_value(
            doc, field['anchor'], 'X-TEST-VALUE',
            section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
            occurrence_index=field.get('occurrence_index', 0),
            value_occurrence=field.get('value_occurrence', 0),
        )
        assert n == 1, f"{field['key']} (anchor={field['anchor']!r}) matched {n} times, expected 1"


def test_every_section_7_field_locates_exactly_one_occurrence():
    doc = docx.Document(FIXTURE)
    for field in SECTION_7_BRAKE_ROPE_SLIP:
        n = set_field_value(
            doc, field['anchor'], 'X-TEST-VALUE',
            section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
            occurrence_index=field.get('occurrence_index', 0),
        )
        assert n == 1, f"{field['key']} (anchor={field['anchor']!r}) matched {n} times, expected 1"


def test_every_section_8_field_locates_exactly_one_occurrence():
    doc = docx.Document(FIXTURE)
    for field in SECTION_8_LEVELLING:
        n = set_field_value(
            doc, field['anchor'], 'X-TEST-VALUE',
            section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
            occurrence_index=field.get('occurrence_index', 0),
        )
        assert n == 1, f"{field['key']} (anchor={field['anchor']!r}) matched {n} times, expected 1"


def test_load_test_table_has_expected_shape():
    doc = docx.Document(FIXTURE)
    table = doc.tables[10]
    assert len(table.rows) == 7
    assert table.rows[2].cells[0].text.strip() == '0%'
    assert table.rows[6].cells[0].text.strip() == '100%'


def test_set_table_cell_on_load_test_table_all_data_cells():
    doc = docx.Document(FIXTURE)
    table = doc.tables[10]
    for row in range(2, 7):
        for col in range(1, 5):
            set_table_cell(table, row, col, '1.0')
            assert table.rows[row].cells[col].text.strip() == '1.0'


def test_section_10_extra_fields_with_repeated_label_in_same_paragraph():
    doc = docx.Document(FIXTURE)
    for field in SECTION_10_LOAD_TEST_EXTRA:
        n = set_field_value(
            doc, field['anchor'], 'X-TEST-VALUE',
            section=field['section'], sep=field.get('sep', r'\.?\s*:?\s*'),
            occurrence_index=field.get('occurrence_index', 0),
        )
        assert n == 1, f"{field['key']} matched {n} times, expected 1"


def test_page_field_groups_partition_all_labeled_fields_without_overlap():
    from lift_report_autofill.field_schema import PAGE_1_FIELDS, PAGE_2_FIELDS
    page1_keys = {f['key'] for f in PAGE_1_FIELDS}
    page2_keys = {f['key'] for f in PAGE_2_FIELDS}
    assert page1_keys.isdisjoint(page2_keys)
    assert len(page1_keys) == len(PAGE_1_FIELDS)  # no duplicate keys within page 1
    assert len(page2_keys) == len(PAGE_2_FIELDS)


def test_all_fields_is_exactly_header_plus_page_1_plus_page_2():
    from lift_report_autofill.field_schema import ALL_FIELDS, HEADER_FIELDS, PAGE_1_FIELDS, PAGE_2_FIELDS
    expected_keys = {f['key'] for f in HEADER_FIELDS + PAGE_1_FIELDS + PAGE_2_FIELDS}
    actual_keys = {f['key'] for f in ALL_FIELDS}
    assert actual_keys == expected_keys


def test_posture_signage_is_independently_addressable_per_section():
    doc = docx.Document(FIXTURE)
    car_top_field = next(f for f in SECTION_5_REFUGE_CAR_TOP if f['key'] == 'refuge_car_top_signage')
    pit_field = next(f for f in SECTION_6_REFUGE_PIT if f['key'] == 'refuge_pit_signage')
    set_field_value(doc, car_top_field['anchor'], 'CAR-TOP-VALUE', section=car_top_field['section'],
                     sep=car_top_field['sep'])
    set_field_value(doc, pit_field['anchor'], 'PIT-VALUE', section=pit_field['section'], sep=pit_field['sep'])
    assert any('CAR-TOP-VALUE' in p.text for p in doc.paragraphs)
    assert any('PIT-VALUE' in p.text for p in doc.paragraphs)


from lift_report_autofill.field_schema import COUNTERWEIGHT_EXTRACT_FIELDS, LOAD_TEST_TABLE_EXTRACT_FIELDS


def test_counterweight_extract_fields_has_four_expected_keys():
    keys = [f['key'] for f in COUNTERWEIGHT_EXTRACT_FIELDS]
    assert keys == ['cwt_weight1', 'cwt_count1', 'cwt_weight2', 'cwt_count2']
    for field in COUNTERWEIGHT_EXTRACT_FIELDS:
        assert field['type'] == 'number'
        assert field['hint']  # every field must explain the shared formula shape


def test_load_test_table_extract_fields_has_twenty_expected_keys():
    expected = {
        f'load_test_{load}_{col}'
        for load in (0, 25, 50, 75, 100)
        for col in ('up_current', 'up_voltage', 'down_current', 'down_voltage')
    }
    keys = {f['key'] for f in LOAD_TEST_TABLE_EXTRACT_FIELDS}
    assert keys == expected
    assert len(LOAD_TEST_TABLE_EXTRACT_FIELDS) == 20
    for field in LOAD_TEST_TABLE_EXTRACT_FIELDS:
        assert field['type'] == 'number'
        assert field['unit'] in ('A', 'V')
        assert '110' in field['hint']  # every field must tell the model to ignore the 110% row


def test_load_test_table_extract_fields_keys_match_app_gui_constants():
    # Guards the seam between field_schema.py's extraction field keys and
    # app.py's f'load_test_{load}_{col}' lookups in run_extraction() - if
    # LOAD_TEST_LOADS/LOAD_TEST_COLUMNS in app.py were ever renamed
    # independently, every extracted Load Test box would silently render
    # blank (which the "blank over guess" design makes look like a normal
    # unreadable-source outcome) with nothing catching it before this test.
    import lift_report_autofill.app as app_module
    expected = {
        f'load_test_{load}_{col}'
        for load in app_module.LOAD_TEST_LOADS
        for col in app_module.LOAD_TEST_COLUMNS
    }
    assert {f['key'] for f in LOAD_TEST_TABLE_EXTRACT_FIELDS} == expected


def test_counterweight_extract_fields_keys_match_app_gui_constants():
    import lift_report_autofill.app as app_module
    expected = {f'cwt_{name}' for name in ('weight1', 'count1', 'weight2', 'count2')}
    assert {f['key'] for f in COUNTERWEIGHT_EXTRACT_FIELDS} == expected
    # app.py doesn't have a standalone constant for these four names (they're
    # inline in run_extraction()'s for-loop), so this also pins the literal
    # tuple used there - if it's ever edited, this test must be updated too.
