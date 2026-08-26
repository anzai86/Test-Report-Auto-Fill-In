"""Render handwritten test report pages (PDF or photo) to PIL images and
read field values off them using a local Ollama vision model.

This module is intentionally decoupled from field_schema.py: every function
takes a plain fields: list[dict] matching that module's field-dict shape
(each dict has at least 'key', 'anchor', 'type', and optionally 'choices'/
'unit'), so it works against any subset (SECTION_1_SPECIFICATION,
PAGE_1_FIELDS, PAGE_2_FIELDS, ...) without importing field_schema directly.
"""
import io
import json
import logging
import fitz
from PIL import Image
import ollama


def render_pages_to_images(source_path, dpi=200):
    """Render a PDF's pages, or a single image file, to a list of PIL images.

    .pdf files are rasterized page-by-page via PyMuPDF at the given dpi.
    Any other extension (.jpg, .png, ...) is opened directly as a single
    image via Pillow.
    """
    if source_path.lower().endswith('.pdf'):
        doc = fitz.open(source_path)
        images = []
        for page in doc:
            pix = page.get_pixmap(dpi=dpi)
            images.append(Image.open(io.BytesIO(pix.tobytes('png'))))
        return images
    return [Image.open(source_path)]


def build_prompt(fields):
    """Build the natural-language instruction prompt listing every field to
    read off the page, sent to the vision model alongside the page image.
    """
    lines = [
        "You are reading a handwritten lift testing report page. For each field below, "
        "read the handwritten value (a written-in number/text, or the option that is circled "
        "among several printed choices). If a field is blank, illegible, or you are not "
        "confident you have correctly identified the value, use an empty string instead of "
        "guessing - a wrong-looking value is worse than a blank one, since a technician "
        "reviews every field before it is used and a blank is easy to spot while a plausible "
        "but wrong answer is not. Never invent a value that isn't actually visible on the page. "
        "Respond with ONLY a JSON object mapping each field's key to its value.",
        "",
    ]
    for field in fields:
        # extract_label overrides what's shown to the vision model as this field's printed
        # label, for the rare field whose base-.docx anchor (used to locate/write the value)
        # doesn't literally appear on the handwritten source page under that exact wording.
        label = field.get('extract_label', field['anchor'])
        desc = f"- {field['key']}: label \"{label}\""
        if field['type'] == 'choice':
            desc += f", one of {field['choices']} (whichever is circled)"
        elif field['type'] == 'yesno':
            desc += ", Yes or No (whichever is circled)"
        if field.get('unit'):
            desc += f", unit is {field['unit']}, return the number only"
        if field.get('hint'):
            desc += f". Note: {field['hint']}"
        lines.append(desc)
    return "\n".join(lines)


def extract_fields(image, fields, model='qwen2.5vl:7b'):
    """Ask a local Ollama vision model to read the given fields off image.

    Returns a dict[str, str] mapping field key -> read value. Raises
    RuntimeError with a clear remediation hint if Ollama can't be reached
    or the model isn't available.
    """
    buf = io.BytesIO()
    image.save(buf, format='PNG')
    prompt = build_prompt(fields)
    try:
        response = ollama.chat(model=model, messages=[
            {'role': 'user', 'content': prompt, 'images': [buf.getvalue()]}
        ], options={'num_ctx': 8192})
    except Exception as exc:
        raise RuntimeError(
            f"Could not reach Ollama or model {model!r} isn't available. "
            f"Make sure Ollama is running and you've run `ollama pull {model}`. "
            f"Original error: {exc}"
        ) from exc
    content = response['message']['content']
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        start, end = content.find('{'), content.rfind('}')
        if start == -1 or end == -1:
            logging.warning(
                "Model %r did not return any JSON object for extract_fields; "
                "falling back to blank values for all %d field(s). Raw response: %r",
                model, len(fields), content,
            )
            return {field['key']: '' for field in fields}
        try:
            return json.loads(content[start:end + 1])
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Model {model!r} did not return valid JSON for extract_fields. "
                f"Raw response: {content!r}"
            ) from exc
