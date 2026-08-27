"""Declarative field schema mapping logical field keys to their location in
the Lift Test Report .docx template (anchor label text, section, separator,
and value type/choices).

Each field dict has keys:
    key                 str   - stable identifier used by callers (extractor, GUI, etc.)
    anchor              str   - label text to search for in the document
    section             str | None - section title as returned by
                          field_writer.build_section_map, or None for the
                          three header fields that repeat on every page.
    sep                 str   - regex separator between the anchor and its
                          value; defaults to field_writer.DEFAULT_SEP.
    occurrence_index    int   - which match of `anchor` within the section
                          to use, when the same anchor text occurs more than
                          once; defaults to 0.
    type                str   - one of 'text' | 'number' | 'choice' | 'yesno'.
    choices             list[str] | None - list of valid choices when type == 'choice',
                          None otherwise; always present in every field dict.
    unit                str | None - informational only (e.g. 'kg', 'm/min');
                          never concatenated into a written value - the
                          template already carries units as fixed
                          non-bold text baked in next to the bold value.
    full_line_fallback  bool  - when True, field_writer.set_field_value falls
                          back to writing the rest of the paragraph line
                          (ignoring bold formatting) if the normal bold-span
                          match fails; defaults to False. See
                          field_writer._find_full_line_span's docstring -
                          only safe for a field that is the last thing on its
                          paragraph line.
"""
from lift_report_autofill.field_writer import DEFAULT_SEP

SEC1 = '1. SPECIFICATION'

HEADER_FIELDS = [
    {'key': 'project_no', 'anchor': 'Project No', 'section': None, 'type': 'text'},
    {'key': 'blk_lift_no', 'anchor': 'Blk/Lift No', 'section': None, 'type': 'text'},
    {'key': 'site_name', 'anchor': 'Site Name', 'section': None, 'type': 'text'},
]

# 'Testing & Adjustment Completion Date' sits in the same page-1 preamble as
# the header fields above (its paragraph precedes the '1. SPECIFICATION'
# header table, so build_section_map does not group it under that section -
# confirmed against tests/fixtures/T890 L1.docx paragraph 6). Unlike
# HEADER_FIELDS it is NOT repeated on every page (occurs exactly once in the
# whole document), so it cannot use set_field_value(section='1. SPECIFICATION',
# ...) (0 matches - not part of that section's paragraph list) nor be folded
# into HEADER_FIELDS (which assumes 3 occurrences). It is written the same
# way as header fields - via set_field_value_all_pages - it just happens to
# match only once.
PREAMBLE_FIELDS = [
    {'key': 'test_date', 'anchor': 'Testing & Adjustment Completion Date', 'section': None, 'type': 'text'},
]

SECTION_1_SPECIFICATION = [
    # NOTE (Task 11, verified against tests/fixtures/T890 L1.docx paragraph 7):
    # this field's bold value in the real fixture is literally "PL/FL" (two
    # bold runs, "PL/" and "FL", both fully bold, no strike/other formatting
    # distinguishing which option was actually selected) - not "PL" alone.
    # Whoever filled in the paper form evidently left both slash-joined
    # options bold instead of keeping only the applicable one. This is
    # exactly the class of data-entry inconsistency documented for
    # machine_type below; test_end_to_end.py's KNOWN_VALUES uses 'PL/FL'
    # (the actual baked-in text) rather than 'PL' so its round-trip check
    # reflects what's really in the document.
    {'key': 'type_of_lift', 'anchor': 'Type of Lift', 'section': SEC1, 'type': 'choice',
     'choices': ['PL', 'FL', 'SL', 'GL', 'EL']},
    # Trailing space (not a leading tab) disambiguates this from "Motor
    # Capacity" (paragraph 8): "Capacity " (with the space that follows it
    # here) never occurs in "Motor Capacity\t...", which has no space before
    # its tab. A leading-tab anchor was tried first but is not safe here:
    # the tab immediately before "Capacity" in the real document is itself
    # part of the *previous* field's ("Type of Lift") bold value span. (An
    # earlier version of field_writer._apply_span rewrote a cleared bold
    # whitespace-only run to a plain space, which would have broken a
    # leading-tab anchor here once type_of_lift was written first - Task 11
    # fixed that so whitespace-only cleared runs keep their exact original
    # text - but "Capacity " is still used since it's unambiguous either way
    # and no longer worth revisiting.)
    {'key': 'capacity', 'anchor': 'Capacity ', 'section': SEC1, 'type': 'number', 'unit': 'kg'},
    # KNOWN ISSUE, now worked around (see tests/test_field_schema.py
    # test_machine_type_value_is_not_bold_in_this_sample and task-3-report.md):
    # in real base documents (confirmed across multiple, not just
    # tests/fixtures/T890 L1.docx), this field's value - e.g.
    # "TMLGL06B3 (S/N:260300240)" - is split across runs where only the
    # trailing "(S/N:...)" parenthetical carries <w:b/>; the machine-type code
    # itself has no bold run. set_field_value's normal bold-span match
    # therefore finds nothing right after the separator and silently leaves
    # whatever value the base document already had in place - not a one-off
    # fixture mistake, it recurs across real base documents technicians
    # actually use (each report is built from a prior filled report as the
    # "template", so this field's formatting slip travels forward). Machine
    # Type is the last field on its paragraph line (nothing else follows it
    # via tab), so full_line_fallback=True is safe here: when no bold span is
    # found, fall back to writing everything from the separator to the end of
    # the line regardless of bold formatting.
    #
    # Separately, this is also a READ-side (extraction) problem: there is no
    # "Machine Type" text anywhere on the handwritten page, and where the
    # actual code lives varies BY DOCUMENT even though every document shares
    # the same printed form template - confirmed two different real layouts:
    # (1) tests/fixtures/T890 L1.pdf (page 1): a code with no label of its
    # own is scrawled directly above the printed "Motor Model" line, and
    # "Motor Model:" itself holds a different, unrelated value (e.g. code
    # "TMLGL06B3" above "Motor Model", where "Motor Model: TAPL-ECK-03730PWE"
    # is a separate real field) - combined with "Motor S/N" as
    # "TMLGL06B3 (S/N:260300240)". (2) a real job's source PDF where the
    # answer is instead written directly ON the "Motor Model:" line, with no
    # separate unlabeled scrawl above it at all (e.g. "Motor Model:
    # GETM3.2DS-100/1050", combined with "Motor S/N" as
    # "GETM3.2DS-100/1050 (S/N:202601150183)"). An earlier version of this
    # hint only described case (1), which sent the model hunting for a
    # nonexistent unlabeled scrawl on a case-(2) document and produced a
    # fabricated value instead of just reading "Motor Model:"'s own text.
    # The hint below checks case (2) first since it's the simpler/more
    # direct read, falling back to case (1) only if "Motor Model:" itself
    # looks unrelated.
    {'key': 'machine_type', 'anchor': 'Machine Type', 'section': SEC1, 'type': 'text',
     'full_line_fallback': True,
     'hint': 'There is no "Machine Type" label on this page. First check the value written '
             'directly on the "Motor Model:" line - if it looks like a machine/model '
             'designation, use it. Only if "Motor Model:" clearly holds a different, '
             'unrelated value, look instead for a short code with NO label of its own '
             'written near/above the "Motor Model:" line, and use that instead. Either way, '
             'combine whichever code you find with the separately-labeled "Motor S/N" value '
             'as "CODE (S/N:serial)", e.g. "GETM3.2DS-100/1050 (S/N:202601150183)". If '
             'neither part is clear, leave this blank rather than guessing.'},
    {'key': 'operation', 'anchor': 'Operation', 'section': SEC1, 'type': 'choice',
     'choices': ['1 Car', '2 Car', 'Group']},
    {'key': 'speed', 'anchor': 'Speed', 'section': SEC1, 'type': 'number', 'unit': 'm/min'},
    {'key': 'motor_capacity', 'anchor': 'Motor Capacity', 'section': SEC1, 'type': 'number', 'unit': 'KW'},
    {'key': 'lift_travel', 'anchor': 'Lift Travel', 'section': SEC1, 'type': 'number', 'unit': 'mm'},
    {'key': 'car_buffer_stroke', 'anchor': 'Car Buffer (Stroke)', 'section': SEC1, 'type': 'text'},
    {'key': 'motor_rated_current', 'anchor': 'Motor Rated Current', 'section': SEC1, 'type': 'number', 'unit': 'A'},
    {'key': 'total_height', 'anchor': 'Total Height', 'section': SEC1, 'type': 'number', 'unit': 'mm'},
    {'key': 'cwt_buffer_stroke', 'anchor': 'Cwt Buffer (Stroke)', 'section': SEC1, 'type': 'text'},
    {'key': 'motor_rated_voltage', 'anchor': 'Motor Rated Voltage', 'section': SEC1, 'type': 'number', 'unit': 'V'},
    {'key': 'openings_storeys', 'anchor': 'No. of Openings / Storeys', 'section': SEC1, 'type': 'text'},
    {'key': 'roping', 'anchor': 'Roping', 'section': SEC1, 'type': 'choice',
     'choices': ['1:1', '2:1', '3:1', '4:1']},
    {'key': 'motor_frequency', 'anchor': 'Motor Frequency', 'section': SEC1, 'type': 'number', 'unit': 'Hz'},
    {'key': 'floor_served_front', 'anchor': 'Front', 'section': SEC1, 'type': 'text'},
    {'key': 'floor_served_rear', 'anchor': 'Rear', 'section': SEC1, 'type': 'text'},
    {'key': 'main_rope', 'anchor': 'Main Rope', 'section': SEC1, 'type': 'text'},
    {'key': 'motor_rpm', 'anchor': 'Motor RPM', 'section': SEC1, 'type': 'number', 'unit': 'r/min'},
    # anchor 'Lift Model' is correct for locating this value in the base .docx template, but the
    # handwritten source form prints this same value under a differently-worded label, "Model Of
    # Lift" - not "Lift Model" literally anywhere on the page. Without extract_label overriding
    # what's shown to the vision model, it can't find text matching the anchor and instead grabs
    # an unrelated, unlabeled handwritten value from elsewhere on the page (e.g. a model/plate
    # number scrawled above the section header with no label of its own).
    {'key': 'lift_model', 'anchor': 'Lift Model', 'extract_label': 'Model Of Lift', 'section': SEC1, 'type': 'text'},
    # Both guide rail lines carry pre-printed reference text ("5/8/13/18/24/30/37
    # kg/m" - the standard rail weight options) immediately after the label; the
    # actual answer is a separate handwritten rail type code (e.g. "T89-1/B")
    # squeezed in next to that printed list. Without the hint below, the vision
    # model reads the printed weight list as if it were the handwritten answer
    # and misses the real handwritten code entirely.
    {'key': 'car_guide_rail', 'anchor': 'Car Guide Rail', 'section': SEC1, 'type': 'text',
     'hint': 'The printed text "5/8/13/18/24/30/37 kg/m" next to this label is '
             'pre-printed reference text, NOT the answer - ignore it. The actual '
             'value is a short handwritten alphanumeric rail type code written near '
             'it - read exactly what is handwritten on THIS page; do not reuse a '
             'value from any other field or example.'},
    {'key': 'cwt_guide_rail', 'anchor': 'Cwt. Guide Rail', 'section': SEC1, 'type': 'text',
     'hint': 'The printed text "5/8/13/18/24/30/37 kg/m" next to this label is '
             'pre-printed reference text, NOT the answer - ignore it. The actual '
             'value is a short handwritten alphanumeric rail type code written near '
             'it - read exactly what is handwritten on THIS page; do not reuse a '
             'value from any other field or example.'},
    {'key': 'door_type', 'anchor': 'DoorType', 'section': SEC1, 'type': 'choice',
     'choices': ['CO', '2SL', '2SR', '2CO', '3SL', '3SR', '2U']},
    {'key': 'door_operating_system', 'anchor': 'Door Operating System', 'section': SEC1, 'type': 'text'},
    {'key': 'door_size', 'anchor': 'Door Size', 'section': SEC1, 'type': 'text'},
    {'key': 'internal_car_size', 'anchor': 'Internal Car Size', 'section': SEC1, 'type': 'text'},
    {'key': 'installer_name', 'anchor': 'Installer Name', 'section': SEC1, 'type': 'text'},
    {'key': 'year_of_installation', 'anchor': 'Year Of Installation', 'section': SEC1, 'type': 'number'},
    {'key': 'installation_serial_no', 'anchor': 'Installation Serial No.', 'section': SEC1, 'type': 'text'},
]

SEC2 = '2.\tMEGGAR TEST'
MEGGAR_SEP = r'>\s*'

SECTION_2_MEGGAR = [
    {'key': 'meggar_br_e', 'anchor': 'Br', 'section': SEC2, 'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
    {'key': 'meggar_u_e', 'anchor': 'U ', 'section': SEC2, 'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
    {'key': 'meggar_bk_e', 'anchor': 'Bk', 'section': SEC2, 'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
    {'key': 'meggar_v_e', 'anchor': 'V ', 'section': SEC2, 'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
    {'key': 'meggar_gy_e', 'anchor': 'Gy', 'section': SEC2, 'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
    {'key': 'meggar_w_e', 'anchor': 'W ', 'section': SEC2, 'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
    {'key': 'meggar_single_phase_ln', 'anchor': 'Single Phase (L to N)', 'section': SEC2,
     'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
    {'key': 'meggar_single_phase_pit', 'anchor': 'Single Phase (Pit)', 'section': SEC2,
     'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
    {'key': 'meggar_single_phase_car_light_fan', 'anchor': 'Single Phase (Car Light & Fan)', 'section': SEC2,
     'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
    {'key': 'meggar_single_phase_ebops', 'anchor': 'Single Phase (EBOPS)', 'section': SEC2,
     'sep': MEGGAR_SEP, 'type': 'number', 'unit': 'MΩ'},
]

SEC3 = '3. GOVERNOR, SAFETY GEAR AND SAFETY FEATURES TEST'

SECTION_3_GOVERNOR = [
    {'key': 'electrical_tripping_up', 'anchor': 'Electrical Tripping Speed (Up)', 'section': SEC3,
     'type': 'number', 'unit': 'm/min'},
    {'key': 'electrical_tripping_dn', 'anchor': 'Electrical Tripping Speed (Dn)', 'section': SEC3,
     'type': 'number', 'unit': 'm/min'},
    {'key': 'governor_model', 'anchor': 'Governor Model', 'section': SEC3, 'type': 'text'},
    {'key': 'mechanical_tripping_speed', 'anchor': 'Mechanical Tripping Speed', 'section': SEC3,
     'type': 'number', 'unit': 'm/min'},
    # Anchor must be the compound 'Activation of Safety Gear Result: Distance'
    # rather than just 'Distance'. In the real fixture (paragraph 25), this field
    # is structured as: "Activation of Safety Gear Result: Distance: 110 mm".
    # The label "Activation of Safety Gear Result" is followed by a nested
    # sub-label "Distance" before reaching the bold value "110". Using a bare
    # "Activation of Safety Gear Result" anchor with DEFAULT_SEP would match the
    # colon after it, but then land on the non-bold word "Distance" instead of
    # the bold "110", causing set_field_value to find no match. The compound
    # anchor ensures the separator matches the second ": " in the line and lands
    # correctly on the bold span.
    {'key': 'safety_gear_result', 'anchor': 'Activation of Safety Gear Result: Distance', 'section': SEC3, 'type': 'text'},
    {'key': 'governor_rope', 'anchor': 'Governor Rope', 'section': SEC3, 'type': 'number', 'unit': 'Φmm'},
    {'key': 'governor_tension_pulley', 'anchor': 'Activation of Governor Tension Pulley', 'section': SEC3,
     'type': 'yesno'},
    # Anchor is the full label text 'Pawl Devices Operation (Goods Lift)'
    # (verified against real fixture paragraph 26) rather than just 'Pawl Devices'.
    # Using the full qualified label ensures uniqueness and semantic clarity,
    # preventing collisions if the template adds other fields with generic
    # "Pawl Devices" text elsewhere.
    # Printed choices are "Yes / No / NA" (unlike the plain Yes/No fields elsewhere in this
    # section) - as a plain 'text' field, the extraction prompt never told the vision model this
    # was a circle-one-of-three-options field, so it had no reason to notice "NA" was circled and
    # defaulted to guessing "Yes" instead. Fixed by making this a 'choice' field - but even after
    # that fix, manual QA against a real source page (clearly circled "NA", not a legibility issue)
    # still saw the model default to "Yes". The hint below is a second attempt: explicit
    # instruction not to default to the first-listed option, since "Yes" being both the printed
    # first choice and this field's fallback-when-unsure guess are easy to conflate.
    {'key': 'pawl_devices', 'anchor': 'Pawl Devices Operation (Goods Lift)', 'section': SEC3, 'type': 'choice',
     'choices': ['Yes', 'No', 'NA'],
     'hint': 'Look carefully for a hand-drawn circle around exactly one of "Yes", "No", or "NA" - '
             'do not default to "Yes" just because it is listed first. "NA" is the shortest option '
             'and is easy to miss; check it as carefully as the other two.'},
    {'key': 'ucmp_operation', 'anchor': 'Activation of UCMP Operation', 'section': SEC3, 'type': 'yesno'},
    {'key': 'acop', 'anchor': 'Ascending Car Overspeed Protection', 'section': SEC3, 'type': 'yesno'},
    {'key': 'door_bypass_device', 'anchor': 'Landing and car door bypass device', 'section': SEC3, 'type': 'yesno'},
]

SEC4 = '4.\tCLEARANCE'

SECTION_4_CLEARANCE = [
    {'key': 'car_run_by', 'anchor': 'Car Run By', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'cwt_run_by', 'anchor': 'Cwt. Run By', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'car_headroom', 'anchor': 'Car Headroom', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'car_top_clearance_500', 'anchor': 'Car Top Clearance (500mm above any Equipment)', 'section': SEC4,
     'type': 'number', 'unit': 'mm'},
    {'key': 'car_top_clearance_100', 'anchor': 'Car Top Clearance (100mm above guide shoe, rope termination, header)',
     'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'car_top_clearance_300', 'anchor': 'Car Top Clearance (300mm above Barricade)', 'section': SEC4,
     'type': 'number', 'unit': 'mm'},
    {'key': 'car_top_toe_board', 'anchor': 'Car top toe board (minimum 100mm)', 'section': SEC4,
     'type': 'number', 'unit': 'mm'},
    {'key': 'car_top_barricade', 'anchor': 'Car top Barricade (minimum 1100mm)', 'section': SEC4,
     'type': 'number', 'unit': 'mm'},
    {'key': 'cwt_top_clearance', 'anchor': 'Cwt Top Clearance', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'pit_clearance', 'anchor': 'Pit Clearance', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'car_to_cwt', 'anchor': 'Car to Cwt', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'cwt_to_cwt_screen', 'anchor': 'Cwt to Cwt Screen', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'car_sill_min', 'anchor': 'Car Sill To Landing Sill', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    # car_sill_max anchors on "(min):" instead of "(max):" because the real fixture
    # (paragraph 38) has the structure "30 mm (min): 34 mm (max)" where the second
    # value (34 mm - the maximum) appears after "(min):". Using "(min):" as the anchor
    # correctly extracts the max value despite the apparent semantic mismatch; this is
    # the layout in the actual test report template. The alternative "(max)" has no
    # colon in the document and comes after the value, so it cannot anchor the extraction.
    {'key': 'car_sill_max', 'anchor': '(min):', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'governor_weight', 'anchor': 'Governor Weight', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'final_up_limit', 'anchor': 'Final Up Limit', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'final_down_limit', 'anchor': 'Final Down Limit', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'buffer_height', 'anchor': 'Buffer Height', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
    # car_buffer_height requires a compound anchor including the descriptive text
    # that appears between the label and the value. In the real fixture (paragraph 41,
    # Section 4), the field is structured as "Car Buffer Height: (Measure from Pit
    # Floor to Top of Compressed Buffer) : 1240 mm". Using just "Car Buffer Height"
    # as anchor fails because the separator pattern matches the first colon, then
    # encounters the description text (in parentheses) before reaching the bold value.
    # The compound anchor ensures we skip past the description and match the correct
    # bold value. This follows the same pattern as safety_gear_result in Section 3.
    {'key': 'car_buffer_height', 'anchor': 'Car Buffer Height: (Measure from Pit Floor to Top of Compressed Buffer)',
     'section': SEC4, 'type': 'number', 'unit': 'mm'},
    # cwt_screen requires a compound anchor for two reasons: (1) the bare anchor
    # 'Cwt Screen' is a literal substring of the unrelated 'Cwt to Cwt Screen' field's
    # anchor a few paragraphs earlier (paragraph 37, "...Cwt to Cwt Screen\t\t: 30 mm"),
    # so the bare anchor false-matches there and silently overwrites that field's already
    # -correct value instead of erroring; (2) even scoped to its own paragraph 41, the
    # real text is "Cwt Screen (Measure from Lowest Point of Counterweight Screen Min 2m)
    # : 2000 mm" - the parenthetical spec sits between the label and the value (same
    # pattern already fixed for its neighbors car_buffer_height and
    # pit_to_cwt_screen_bottom on this line), so the separator can't reach the bold value
    # without it. Including the full parenthetical in the anchor fixes both at once: it
    # only occurs in paragraph 41, and it lets the separator search start past the
    # description text.
    {'key': 'cwt_screen',
     'anchor': 'Cwt Screen (Measure from Lowest Point of Counterweight Screen Min 2m)',
     'section': SEC4, 'type': 'number', 'unit': 'mm'},
    # pit_to_cwt_screen_bottom requires a compound anchor including the parenthetical
    # specification. In the real fixture (paragraph 41, Section 4), the field appears as
    # "Pit to Cwt Screen Bottom (Min 300mm): 300 mm". Using just "Pit to Cwt Screen
    # Bottom" as anchor fails because the separator pattern doesn't correctly navigate
    # past the specification text in parentheses. The compound anchor including
    # "(Min 300mm):" uniquely identifies the correct position and correctly matches
    # the value. This follows the pattern of compound anchors used in earlier sections.
    {'key': 'pit_to_cwt_screen_bottom', 'anchor': 'Pit to Cwt Screen Bottom (Min 300mm):',
     'section': SEC4, 'type': 'number', 'unit': 'mm'},
    {'key': 'pit_depth', 'anchor': 'Pit Depth', 'section': SEC4, 'type': 'number', 'unit': 'mm'},
]

# Fill in defaults for keys that most fields don't need to set explicitly, so
# every field dict in ALL_FIELDS has the full, consistent key set described
# in the module docstring.
SEC5 = '5.\tRefuge Spaces (Car Top)'
EQUALS_SEP = r'=\s*'

SECTION_5_REFUGE_CAR_TOP = [
    {'key': 'refuge_car_top_signage', 'anchor': 'Posture Signage', 'section': SEC5, 'sep': EQUALS_SEP, 'type': 'text'},
    {'key': 'refuge_car_top_number', 'anchor': 'Number Of Refuge Space', 'section': SEC5, 'sep': EQUALS_SEP,
     'type': 'text'},
    # refuge_car_top_area appears 3 times in Section 5 (verified against real fixture):
    # Paragraphs 0-1 are requirement specification lines ("... (Requirement)") with bold values.
    # Paragraph 6 is the actual data line without the "(Requirement)" suffix. All 3 occurrences
    # have bold values following the anchor, contrary to the brief's claim that only the data line
    # has one. The data line uniquely has two spaces after the colon (": "), while requirement
    # lines have one space (": "). Using the double-space anchor "Car Top Refuge Space (Area):  "
    # (with two trailing spaces) uniquely identifies and matches only the data line.
    #
    # The data line's value is itself two independent bold numbers - width and depth - packed
    # after the single anchor with no anchor text of their own between them (e.g. "500 (m) X  700
    # (m)"), and the digits vary per report so a second fixed-text anchor can't reliably target
    # the depth number either. Split into two fields sharing the same anchor, addressed by
    # value_occurrence (0 = first bold span, 1 = second) - see field_writer._find_bold_span. A
    # single combined field here would only ever overwrite the first number, leaving the second
    # dangling and producing duplicated garbage like "700 (M) X 500 (M) (m) X  700  (m)".
    # Both fields share one anchor/label, so the extraction prompt can't tell width from depth by
    # label text alone - the hint below tells the model which of the two numbers in "___ (M) X
    # ___ (M)" each one is, keeping the read value in the same first/second textual slot it came
    # from (so it lands in the same bold run the template originally had it in).
    {'key': 'refuge_car_top_area_width', 'anchor': 'Car Top Refuge Space (Area):  ', 'section': SEC5,
     'type': 'text', 'value_occurrence': 0,
     'hint': 'This is the FIRST number, before "X", in the filled-in "___ (M) X ___ (M)" area line.'},
    {'key': 'refuge_car_top_area_depth', 'anchor': 'Car Top Refuge Space (Area):  ', 'section': SEC5,
     'type': 'text', 'value_occurrence': 1,
     'hint': 'This is the SECOND number, after "X", in the filled-in "___ (M) X ___ (M)" area line.'},
    {'key': 'refuge_car_top_clearance_1m', 'anchor': 'Car Top Clearance With 1m Refuge Space', 'section': SEC5,
     'type': 'number', 'unit': 'mm'},
    {'key': 'refuge_car_top_clearance_2m', 'anchor': 'Car Top Clearance With 2m Refuge Space', 'section': SEC5,
     'type': 'text'},
]

SEC6 = '6.\tRefuge Spaces (Lift Pit)'

SECTION_6_REFUGE_PIT = [
    {'key': 'refuge_pit_signage', 'anchor': 'Posture Signage', 'section': SEC6, 'sep': EQUALS_SEP, 'type': 'text'},
    # refuge_pit_area appears 4 times in Section 6 (verified against real fixture):
    # Paragraphs 0-2 are requirement specification lines with "Lift Pit Refuge Space (Area):"
    # (includes "Lift " prefix) and "... (Requirement)" suffix, all with bold values.
    # Paragraph 4 is the actual data line with just "Pit Refuge Space (Area):" (no "Lift " prefix).
    # The basic anchor "Pit Refuge Space (Area)" matches all 4 because it's a substring of
    # "Lift Pit Refuge Space (Area)". The data line uniquely has two spaces after the colon
    # (":  "), while requirement lines have one space (": "). Using the double-space anchor
    # "Pit Refuge Space (Area):  " uniquely identifies the data line.
    #
    # Same two-bold-numbers-per-anchor structure as refuge_car_top_area above (e.g. "500 (m) X
    # 700  (m)") - split into width/depth by value_occurrence for the same reason: a single
    # combined field only ever overwrites the first number, leaving the second dangling. Same
    # width/first-number vs depth/second-number hint too, for the same reason (shared anchor).
    {'key': 'refuge_pit_area_width', 'anchor': 'Pit Refuge Space (Area):  ', 'section': SEC6,
     'type': 'text', 'value_occurrence': 0,
     'hint': 'This is the FIRST number, before "X", in the filled-in "___ (M) X ___ (M)" area line.'},
    {'key': 'refuge_pit_area_depth', 'anchor': 'Pit Refuge Space (Area):  ', 'section': SEC6,
     'type': 'text', 'value_occurrence': 1,
     'hint': 'This is the SECOND number, after "X", in the filled-in "___ (M) X ___ (M)" area line.'},
    {'key': 'refuge_pit_depth_0_5m', 'anchor': 'Pit Depth When Lift Level With 0.5m Refuge Space', 'section': SEC6,
     'type': 'text'},
    {'key': 'refuge_pit_depth_1m', 'anchor': 'Pit Depth When Lift Level With 1m Refuge Space', 'section': SEC6,
     'type': 'number', 'unit': 'mm'},
    {'key': 'refuge_pit_depth_2m', 'anchor': 'Pit Depth When Lift Level With 2m Refuge Space', 'section': SEC6,
     'type': 'text'},
]

SEC7 = '7.\tBRAKE SLIP TEST'

SECTION_7_BRAKE_ROPE_SLIP = [
    # brake_slip_100/125 require a compound anchor including the trailing
    # "(Full Load Down)" qualifier. In the real fixture (Section 7), these
    # paragraphs read "Brake Slip At 100% Load (Full Load Down)\t: 490 mm"
    # and "...125% Load (Full Load Down)\t: 610 mm". Using just "Brake Slip
    # At 100% Load"/"...125% Load" as anchor fails (0 matches, verified): the
    # DEFAULT_SEP regex is fully optional (matches an empty string), so
    # re.search finds its (zero-width-or-longer) match immediately after the
    # anchor rather than skipping ahead to the real ':' - here that lands
    # value_start on the non-bold "(Full Load Down)" text, not the bold
    # value, so no bold span is found. This is the same failure mode as
    # safety_gear_result/car_buffer_height in Sections 3/4: extending the
    # anchor to swallow the intervening descriptive text moves value_start
    # past it, to the real bold value.
    {'key': 'brake_slip_100', 'anchor': 'Brake Slip At 100% Load (Full Load Down)', 'section': SEC7,
     'type': 'number', 'unit': 'mm'},
    {'key': 'brake_slip_125', 'anchor': 'Brake Slip At 125% Load (Full Load Down)', 'section': SEC7,
     'type': 'number', 'unit': 'mm'},
    # brake_slip_150's value is not numeric in the real fixture ("NA (Cargo
    # Lift Only) (Static)"), so type is 'text' rather than 'number'. Its bare
    # anchor 'Brake Slip At 150% Load' already matches exactly once (verified) -
    # unlike the two fields above, no compound anchor is needed here because
    # the separator immediately follows the anchor (only whitespace/tabs
    # between them, no parenthetical qualifier).
    # This is the same "circle one of Yes/No/NA" trap already documented and
    # fixed for pawl_devices above: the printed choices are Yes/No/NA followed
    # by fixed printed text "(Cargo Lift Only) (Static)". As a plain 'text'
    # field the extraction prompt never told the vision model to look for a
    # circled selection here, so it had no reason to notice "NA" was circled
    # and defaulted to guessing "Yes". Can't just switch this to type='choice'
    # like pawl_devices, though - the actual written value combines the
    # circled word with the fixed trailing text into one composite string
    # (the same pattern as car_buffer_stroke/safety_gear_result), so the hint
    # spells out both what to look for and the combined format to return.
    {'key': 'brake_slip_150', 'anchor': 'Brake Slip At 150% Load', 'section': SEC7, 'type': 'text',
     'hint': 'The printed choices here are Yes / No / NA, followed by fixed printed text '
             '"(Cargo Lift Only) (Static)". Read which of Yes/No/NA is circled and return it '
             'combined with that fixed text, e.g. "NA (Cargo Lift Only) (Static)".'},
    # rope_slip_125/150 sit together in a single paragraph, joined by an
    # embedded newline: ' Rope Slip At 125% (Static)\t: No\n Rope Slip At
    # 150% (Static)\t: NA'. As with brake_slip_100/125 above, the bare
    # anchors 'Rope Slip At 125%'/'Rope Slip At 150%' fail (0 matches,
    # verified) because the "(Static)" qualifier sits between the anchor and
    # the real ':' separator. The compound anchor including "(Static)" fixes
    # this the same way. Verified both fields are independently addressable
    # within the shared paragraph without collision (writing one does not
    # touch the other, and _find_bold_span's embedded-newline check keeps
    # the second line's value out of the first line's span).
    {'key': 'rope_slip_125', 'anchor': 'Rope Slip At 125% (Static)', 'section': SEC7, 'type': 'choice',
     'choices': ['Yes', 'No', 'NA']},
    {'key': 'rope_slip_150', 'anchor': 'Rope Slip At 150% (Static)', 'section': SEC7, 'type': 'choice',
     'choices': ['Yes', 'No', 'NA']},
]

SEC8 = '8.\tLEVELLING TEST'

# All four Section 8 anchors below were verified to match exactly once each
# against the real fixture with no compound-anchor workaround needed - the
# separator immediately follows each label (e.g. 'Full Load Up\t:  \xb12\tmm').
SECTION_8_LEVELLING = [
    {'key': 'levelling_full_up', 'anchor': 'Full Load Up', 'section': SEC8, 'type': 'text'},
    {'key': 'levelling_full_down', 'anchor': 'Full Load Down', 'section': SEC8, 'type': 'text'},
    {'key': 'levelling_no_up', 'anchor': 'No Load Up', 'section': SEC8, 'type': 'text'},
    {'key': 'levelling_no_down', 'anchor': 'No Load Down', 'section': SEC8, 'type': 'text'},
]

# Fill in defaults for keys that most fields don't need to set explicitly, so
# every field dict in ALL_FIELDS has the full, consistent key set described
# in the module docstring.
for _field in HEADER_FIELDS + PREAMBLE_FIELDS + SECTION_1_SPECIFICATION + SECTION_2_MEGGAR + SECTION_3_GOVERNOR + SECTION_4_CLEARANCE + SECTION_5_REFUGE_CAR_TOP + SECTION_6_REFUGE_PIT + SECTION_7_BRAKE_ROPE_SLIP + SECTION_8_LEVELLING:
    _field.setdefault('sep', DEFAULT_SEP)
    _field.setdefault('occurrence_index', 0)
    _field.setdefault('choices', None)
    _field.setdefault('unit', None)
    _field.setdefault('full_line_fallback', False)

ALL_FIELDS = HEADER_FIELDS + PREAMBLE_FIELDS + SECTION_1_SPECIFICATION + SECTION_2_MEGGAR + SECTION_3_GOVERNOR + SECTION_4_CLEARANCE + SECTION_5_REFUGE_CAR_TOP + SECTION_6_REFUGE_PIT + SECTION_7_BRAKE_ROPE_SLIP + SECTION_8_LEVELLING

SEC10 = '10.\tLOAD TEST'

# Section 10's trailing paragraph (verified against the real fixture, section
# '10.\tLOAD TEST', the paragraph right after the load-test table) reads:
#   "Full Load Up Starting Current \t= 19.4 A
#    Full Load Up Starting Current \t= 22 A (Power Source Side, RST)
#    Full Load Up Constant Current \t= 16 A (Power Source Side, RST)"
# - three stacked lines joined by embedded newlines within ONE paragraph, the
# same shape as rope_slip_125/150 in Section 7. The anchor 'Full Load Up
# Starting Current' occurs twice (occurrence_index 0 = the first/inverter-side
# reading, 1 = the second/power-source-side reading); 'Full Load Up Constant
# Current' occurs once. All three anchors were confirmed (via set_field_value)
# to match exactly once each with EQUALS_SEP, landing on the correct line
# without bleeding into a neighboring line - _find_bold_span's embedded-newline
# check (see field_writer.py) stops each span at the '\n' that starts the next
# line, exactly as it does for Section 7.
#
# Unlike every other section in this document, ALL runs in this paragraph -
# including the label text and tabs, not just the values - carry <w:b/> (bold).
# That means the bold value span located by _find_bold_span extends past the
# numeric value into the trailing unit/qualifier text baked into the same run
# group (e.g. "19.4 A" or "22 A (Power Source Side, RST)"), and set_field_value
# would clear that trailing text when writing a new value (same class of
# quirk as machine_type in Section 1, just affecting different fields). This
# doesn't affect anchor resolution or this task's n==1 contract, so no anchor/
# sep workaround is needed here - the writer (field_writer.set_field_value)
# does NOT re-append the unit/qualifier text after writing, so the value
# supplied to it must already be the full string including the unit and any
# trailing qualifier (e.g. '19.4 A', '22 A (Power Source Side, RST)'), or that
# text is lost. Accordingly, unlike every other numeric field in this schema,
# starting_current_inverter deliberately has NO 'unit' key: build_prompt in
# extractor.py tells the vision model "return the number only" for any field
# with a 'unit', which would be wrong here (there is no separate non-bold
# unit suffix in this all-bold paragraph for the writer to preserve on its
# own - unlike, say, capacity's "700 kg" where "kg" is fixed template text
# outside the bold span). The other two fields in this group
# (starting_current_power_source, constant_current_power_source) are already
# 'type': 'text' with no unit, for the same reason.
SECTION_10_LOAD_TEST_EXTRA = [
    {'key': 'starting_current_inverter', 'anchor': 'Full Load Up Starting Current', 'section': SEC10,
     'sep': EQUALS_SEP, 'occurrence_index': 0, 'type': 'number'},
    {'key': 'starting_current_power_source', 'anchor': 'Full Load Up Starting Current', 'section': SEC10,
     'sep': EQUALS_SEP, 'occurrence_index': 1, 'type': 'text'},
    {'key': 'constant_current_power_source', 'anchor': 'Full Load Up Constant Current', 'section': SEC10,
     'sep': EQUALS_SEP, 'type': 'text'},
]
for _field in SECTION_10_LOAD_TEST_EXTRA:
    _field.setdefault('occurrence_index', 0)
    _field.setdefault('choices', None)
    _field.setdefault('unit', None)
    _field.setdefault('full_line_fallback', False)

# The Load Test table (doc.tables[10]) is a real docx table - the only one in
# this document, everything else is paragraphs styled with tabs - verified
# directly against the real fixture: 7 rows x 5 cols. Row 0 is the Up/Down
# header, row 1 is the Current/Voltage sub-header, rows 2-6 are the 5 data
# rows (0%, 25%, 50%, 75%, 100%), confirmed by reading every cell's text:
#   row 2: ['0%', '9.2', '155', '11.6', '200']
#   row 6: ['100%', '11.7', '202', '9.0', '158']
# Column 0 is the load-% label; columns 1-4 are Up Current, Up Voltage, Down
# Current, Down Voltage in that order. These 20 numeric cells are addressed
# directly by (row, col) via field_writer.set_table_cell (Task 2) rather than
# through the label-anchored SECTION_* field-dict mechanism, since there is no
# anchor text per cell to search for.
LOAD_TEST_TABLE_INDEX = 10
LOAD_TEST_TABLE_ROWS = {0: 2, 25: 3, 50: 4, 75: 5, 100: 6}  # load % -> table row
LOAD_TEST_TABLE_COLS = {'up_current': 1, 'up_voltage': 2, 'down_current': 3, 'down_voltage': 4}

ALL_FIELDS += SECTION_10_LOAD_TEST_EXTRA

# On the real handwritten source (tests/fixtures/T890 L1.pdf), page 1 holds sections 1-4
# and page 2 holds sections 5-10 (verified interactively against the actual scan - this
# is denser than the digital doc's own 3-page layout, which splits differently).
#
# PREAMBLE_FIELDS (test_date) is included in PAGE_1_FIELDS, not left out as an
# afterthought: its own docstring/comment above already establishes it sits in
# the same page-1 preamble block as HEADER_FIELDS, before the '1. SPECIFICATION'
# header table. Confirmed by test: test_all_fields_is_exactly_header_plus_page_1_plus_page_2
# requires {f['key'] for f in HEADER_FIELDS + PAGE_1_FIELDS + PAGE_2_FIELDS} to
# equal ALL_FIELDS's keys, and ALL_FIELDS includes PREAMBLE_FIELDS - omitting
# PREAMBLE_FIELDS from PAGE_1_FIELDS here (as a first draft did) makes that
# test fail with 'test_date' present in ALL_FIELDS but absent from the union.
PAGE_1_FIELDS = HEADER_FIELDS + PREAMBLE_FIELDS + SECTION_1_SPECIFICATION + SECTION_2_MEGGAR + SECTION_3_GOVERNOR + SECTION_4_CLEARANCE
PAGE_2_FIELDS = (
    SECTION_5_REFUGE_CAR_TOP + SECTION_6_REFUGE_PIT + SECTION_7_BRAKE_ROPE_SLIP
    + SECTION_8_LEVELLING + SECTION_10_LOAD_TEST_EXTRA
)
# Section 9 (Counterweight) has no label text to extract against and the Load Test
# table's 20 numeric cells (Section 10) aren't single anchor/value fields either - both
# are written via dedicated functions (set_counterweight, set_table_cell) rather than
# the label-anchored SECTION_* field-dict mechanism. They ARE still auto-extracted,
# though: COUNTERWEIGHT_EXTRACT_FIELDS and LOAD_TEST_TABLE_EXTRACT_FIELDS below feed
# extractor.build_prompt/extract_fields exactly like every other field list, just via
# their own dedicated app.py extraction calls instead of PAGE_1_FIELDS/PAGE_2_FIELDS,
# and their own dedicated GUI population in run_extraction() instead of _add_field_row.
# 'anchor' here is repurposed as a human-readable description shown to the vision model
# (there's no real printed label text to search for), not a literal string match target.
COUNTERWEIGHT_EXTRACT_FIELDS = [
    {'key': 'cwt_weight1', 'anchor': 'Counterweight formula, first weight (kg)',
     'type': 'number', 'unit': 'kg',
     'hint': 'Section 9 COUNTERWEIGHT has one handwritten line shaped like '
             '"W1 kg X C1 pcs + W2 kg X C2 pcs = Total kg". This is W1, the first weight.'},
    {'key': 'cwt_count1', 'anchor': 'Counterweight formula, first piece count', 'type': 'number', 'unit': 'pcs',
     'hint': 'Section 9 COUNTERWEIGHT has one handwritten line shaped like '
             '"W1 kg X C1 pcs + W2 kg X C2 pcs = Total kg". This is C1, the first piece count.'},
    {'key': 'cwt_weight2', 'anchor': 'Counterweight formula, second weight (kg)',
     'type': 'number', 'unit': 'kg',
     'hint': 'Section 9 COUNTERWEIGHT has one handwritten line shaped like '
             '"W1 kg X C1 pcs + W2 kg X C2 pcs = Total kg". This is W2, the second weight.'},
    {'key': 'cwt_count2', 'anchor': 'Counterweight formula, second piece count', 'type': 'number', 'unit': 'pcs',
     'hint': 'Section 9 COUNTERWEIGHT has one handwritten line shaped like '
             '"W1 kg X C1 pcs + W2 kg X C2 pcs = Total kg". This is C2, the second piece count.'},
]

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
