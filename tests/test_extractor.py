import logging

import fitz  # PyMuPDF
from lift_report_autofill.extractor import render_pages_to_images, build_prompt
from lift_report_autofill.field_schema import SECTION_1_SPECIFICATION

FIXTURE_PDF = r"tests/fixtures/T890 L1.pdf"


def test_render_pages_to_images_returns_one_image_per_pdf_page():
    images = render_pages_to_images(FIXTURE_PDF)
    assert len(images) == fitz.open(FIXTURE_PDF).page_count
    assert images[0].mode in ('RGB', 'RGBA')


def test_build_prompt_lists_every_field_label_and_type():
    prompt = build_prompt(SECTION_1_SPECIFICATION)
    for field in SECTION_1_SPECIFICATION:
        assert field['key'] in prompt
    assert 'JSON' in prompt


def test_extract_fields_raises_clear_error_when_ollama_unreachable(monkeypatch):
    import ollama
    from lift_report_autofill.extractor import extract_fields
    from PIL import Image

    def broken_chat(*args, **kwargs):
        raise ConnectionError("no route to host")

    monkeypatch.setattr(ollama, 'chat', broken_chat)
    image = Image.new('RGB', (10, 10))
    try:
        extract_fields(image, SECTION_1_SPECIFICATION, model='qwen2.5vl:7b')
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert 'ollama pull' in str(exc)


def test_extract_fields_logs_warning_when_no_json_object_found(monkeypatch, caplog):
    import ollama
    from lift_report_autofill.extractor import extract_fields
    from PIL import Image

    garbage_content = "Sorry, I cannot read this handwriting clearly."

    def fake_chat(*args, **kwargs):
        return {'message': {'content': garbage_content}}

    monkeypatch.setattr(ollama, 'chat', fake_chat)
    image = Image.new('RGB', (10, 10))

    with caplog.at_level(logging.WARNING):
        result = extract_fields(image, SECTION_1_SPECIFICATION, model='qwen2.5vl:7b')

    assert result == {field['key']: '' for field in SECTION_1_SPECIFICATION}
    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert garbage_content in caplog.text


def test_extract_fields_raises_clear_error_when_braces_found_but_json_invalid(monkeypatch):
    import ollama
    from lift_report_autofill.extractor import extract_fields
    from PIL import Image

    malformed_content = "Here is the data: {not: valid, json, at, all}"

    def fake_chat(*args, **kwargs):
        return {'message': {'content': malformed_content}}

    monkeypatch.setattr(ollama, 'chat', fake_chat)
    image = Image.new('RGB', (10, 10))
    try:
        extract_fields(image, SECTION_1_SPECIFICATION, model='qwen2.5vl:7b')
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert 'valid JSON' in str(exc)
        assert malformed_content in str(exc)


from lift_report_autofill.field_schema import COUNTERWEIGHT_EXTRACT_FIELDS, LOAD_TEST_TABLE_EXTRACT_FIELDS


def test_build_prompt_lists_counterweight_extract_fields():
    prompt = build_prompt(COUNTERWEIGHT_EXTRACT_FIELDS)
    for field in COUNTERWEIGHT_EXTRACT_FIELDS:
        assert field['key'] in prompt
        assert field['hint'] in prompt
    assert 'unit is kg' in prompt


def test_build_prompt_lists_load_test_table_extract_fields_with_units():
    prompt = build_prompt(LOAD_TEST_TABLE_EXTRACT_FIELDS)
    for field in LOAD_TEST_TABLE_EXTRACT_FIELDS:
        assert field['key'] in prompt
        assert f"unit is {field['unit']}" in prompt
