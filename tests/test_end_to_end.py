import shutil
import docx
from lift_report_autofill.field_schema import HEADER_FIELDS, SECTION_1_SPECIFICATION
from lift_report_autofill.field_writer import set_field_value, set_field_value_all_pages

FIXTURE = r"tests/fixtures/T890 L1.docx"

# Important: bare numbers, not "number unit", for fields with a `unit`
#
# The template stores a numeric field's unit (`mm`, `kg`, `A`, `KW`, `Hz`, `m/min`, `r/min`, ...) as
# fixed non-bold text immediately after the bold number, with no separator between them (e.g.
# `Capacity`'s bold span is exactly `"610"` followed by non-bold `" kg"` already baked into the
# template). The write engine only ever replaces the bold span. So the value passed to
# `set_field_value`/`set_field_value_all_pages` for any field with a `unit` in its schema entry
# must be the **bare number** (e.g. `"700"`), never `"700 kg"` — passing the unit again duplicates
# it (`"700 kg kg"`). This is exactly why Task 9's extraction prompt explicitly tells the vision
# model "return the number only" for fields with a `unit`, and it is why `KNOWN_VALUES` below uses
# bare numbers for every unit-bearing field: writing the original bare number back should
# reproduce the original text byte-for-byte, which is a stronger check than a loose substring match.
#
# One correction to the brief's ground truth, verified directly against the real fixture:
# `type_of_lift`'s bold span in tests/fixtures/T890 L1.docx paragraph 7 is literally "PL/FL" (two
# fully-bold runs, "PL/" and "FL" - confirmed via each run's raw <w:rPr> XML, no strike or other
# formatting marking one option as deselected), not "PL" alone. The brief's KNOWN_VALUES used
# 'PL', which is a plausible human reading of "the lift is a passenger lift" but is not what's
# actually baked into the document as bold text, so it would not round-trip byte-for-byte (writing
# back 'PL' loses the '/FL' suffix that's genuinely part of the original's bold span). This mirrors
# the machine_type data-entry inconsistency already documented in field_schema.py. Using 'PL/FL'
# here reflects the real fixture and lets the round-trip assertion stay a strict, unweakened
# byte-for-byte check.
KNOWN_VALUES = {
    'project_no': 'T890', 'blk_lift_no': 'L1',
    'test_date': '12/08/26', 'type_of_lift': 'PL/FL', 'capacity': '610',
    'operation': '1 Car', 'speed': '60', 'motor_capacity': '3.5',
    'lift_travel': '18950', 'motor_rated_current': '14.8',
    'total_height': '25990', 'motor_rated_voltage': '213',
    'motor_frequency': '30', 'motor_rpm': '120', 'lift_model': 'CV612',
    'installer_name': 'Chevalier', 'year_of_installation': '2026',
}


def test_known_fields_round_trip_into_a_fresh_copy(tmp_path):
    output = tmp_path / "output.docx"
    shutil.copy(FIXTURE, output)

    original = docx.Document(FIXTURE)
    original_texts = [p.text for p in original.paragraphs]

    doc = docx.Document(str(output))

    for field in HEADER_FIELDS:
        if field['key'] in KNOWN_VALUES:
            set_field_value_all_pages(doc, field['anchor'], KNOWN_VALUES[field['key']])

    for field in SECTION_1_SPECIFICATION:
        if field['key'] in KNOWN_VALUES:
            set_field_value(doc, field['anchor'], KNOWN_VALUES[field['key']], section=field['section'],
                             sep=field.get('sep', r'\.?\s*:?\s*'))

    doc.save(str(output))
    reloaded = docx.Document(str(output))
    reloaded_texts = [p.text for p in reloaded.paragraphs]

    # Writing back the SAME known-correct values (as bare numbers for unit-bearing fields,
    # per the note above) must reproduce the original paragraph text exactly - byte-for-byte,
    # not just "the number appears somewhere". This catches duplication bugs like "610 kg kg"
    # that a loose substring check would miss.
    assert original_texts == reloaded_texts
