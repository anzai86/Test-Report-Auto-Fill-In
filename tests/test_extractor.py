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
