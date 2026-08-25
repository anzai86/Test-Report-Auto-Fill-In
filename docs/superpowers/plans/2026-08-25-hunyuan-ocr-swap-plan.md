# HunyuanOCR Extraction Engine Swap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Ollama (`qwen2.5vl:7b`) vision-model backend in `extractor.py` with a locally-loaded HunyuanOCR model (`tencent/HunyuanOCR`, via `transformers`), so the packaged exe no longer requires technicians to separately install and run an Ollama server.

**Architecture:** `extract_fields(image, fields)` keeps its existing signature and call site in `app.py`. Internally, a new `_load_hunyuan()` lazily imports `torch`/`transformers` and loads the HunyuanOCR processor + model exactly once (module-level cache, reused across every page in the process — weights are not reloaded per page). A new `_run_hunyuan(image, prompt)` builds the chat-template input, runs generation, and returns raw text, wrapping any load/inference failure in a `RuntimeError` with a remediation hint. `extract_fields` calls `_run_hunyuan` and reuses its existing JSON-parsing/fallback logic unchanged. On a machine's first-ever use, `_load_hunyuan` downloads the model weights from Hugging Face (needs internet once) into the standard `huggingface_hub` cache; every later run reuses that cache fully offline.

**Tech Stack:** `torch`, `transformers>=5.13.0` (`AutoProcessor` + `HunYuanVLForConditionalGeneration`, `trust_remote_code=True`), `huggingface_hub` (implicit, used internally by `from_pretrained`). Removes `ollama`. `Pillow` is no longer a direct dependency (still arrives transitively via `torch`/`transformers`).

## Global Constraints

- CPU only — no GPU. Model loaded with `torch_dtype=torch.float32, device_map='cpu'`.
- `extract_fields(image, fields)`'s signature and `app.py`'s call site do not change structurally.
- Model weights are downloaded once on first use and cached locally by `huggingface_hub` — never bundled into the exe.
- No field value may ever be written to the output `.docx` without user review (unchanged from existing app behavior — not touched by this plan).
- Tests must never import `torch`/`transformers` or touch the network — all engine-loading/inference is monkeypatched at the `_load_hunyuan`/`_run_hunyuan` seam.
- Verified compatible with the project's Python (3.14, at `C:\Users\anjh\AppData\Local\Python\pythoncore-3.14-64\python.exe`): `torch==2.13.0`, `transformers==5.15.1`, `huggingface_hub==1.28.0` install and `from transformers import AutoProcessor, HunYuanVLForConditionalGeneration` succeeds.

---

## File Structure

```
lift_report_autofill/
├── extractor.py   # MODIFY: swap Ollama call for HunyuanOCR (_load_hunyuan, _run_hunyuan, extract_fields)
└── app.py         # MODIFY: status text only (mentions the new local model, not Ollama)
requirements.txt    # MODIFY: remove ollama + Pillow pin, add torch/transformers/huggingface_hub
tests/
└── test_extractor.py   # MODIFY: replace ollama.chat monkeypatches with _load_hunyuan/_run_hunyuan monkeypatches
```

---

### Task 1: Swap extractor.py's model backend from Ollama to HunyuanOCR

**Files:**
- Modify: `lift_report_autofill/extractor.py`
- Modify: `requirements.txt`
- Test: `tests/test_extractor.py`

**Interfaces:**
- Produces: `extractor._load_hunyuan() -> (processor, model)` (private, module-level cached).
- Produces: `extractor._run_hunyuan(image, prompt) -> str` (private; raises `RuntimeError` on failure).
- Produces: `extractor.extract_fields(image, fields) -> dict[str, str]` (public, signature unchanged from today — `render_pages_to_images` and `build_prompt` are also unchanged and not touched in this task).

- [ ] **Step 1: Write the failing tests**

Replace the three Ollama-specific tests in `tests/test_extractor.py` (currently
`test_extract_fields_raises_clear_error_when_ollama_unreachable`,
`test_extract_fields_logs_warning_when_no_json_object_found`,
`test_extract_fields_raises_clear_error_when_braces_found_but_json_invalid`) with the
following. Keep `test_render_pages_to_images_returns_one_image_per_pdf_page` and
`test_build_prompt_lists_every_field_label_and_type` (the first two tests in the file)
exactly as they are — this task doesn't touch `render_pages_to_images` or `build_prompt`.

```python
def test_extract_fields_raises_clear_error_when_model_unavailable(monkeypatch):
    from lift_report_autofill import extractor
    from PIL import Image

    def broken_load():
        raise ImportError("No module named 'transformers'")

    monkeypatch.setattr(extractor, '_load_hunyuan', broken_load)
    image = Image.new('RGB', (10, 10))
    try:
        extractor.extract_fields(image, SECTION_1_SPECIFICATION)
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert 'HunyuanOCR' in str(exc)
        assert 'internet connection' in str(exc)


def test_extract_fields_raises_clear_error_when_generation_fails(monkeypatch):
    from lift_report_autofill import extractor
    from PIL import Image

    class _FakeProcessor:
        def apply_chat_template(self, *args, **kwargs):
            raise ValueError("bad chat template")

    class _FakeModel:
        device = 'cpu'

    monkeypatch.setattr(extractor, '_load_hunyuan', lambda: (_FakeProcessor(), _FakeModel()))
    image = Image.new('RGB', (10, 10))
    try:
        extractor.extract_fields(image, SECTION_1_SPECIFICATION)
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert 'HunyuanOCR failed to process the page' in str(exc)
        assert 'bad chat template' in str(exc)


def test_extract_fields_logs_warning_when_no_json_object_found(monkeypatch, caplog):
    from lift_report_autofill import extractor
    from PIL import Image

    garbage_content = "Sorry, I cannot read this handwriting clearly."
    monkeypatch.setattr(extractor, '_run_hunyuan', lambda image, prompt: garbage_content)
    image = Image.new('RGB', (10, 10))

    with caplog.at_level(logging.WARNING):
        result = extractor.extract_fields(image, SECTION_1_SPECIFICATION)

    assert result == {field['key']: '' for field in SECTION_1_SPECIFICATION}
    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert garbage_content in caplog.text


def test_extract_fields_raises_clear_error_when_braces_found_but_json_invalid(monkeypatch):
    from lift_report_autofill import extractor
    from PIL import Image

    malformed_content = "Here is the data: {not: valid, json, at, all}"
    monkeypatch.setattr(extractor, '_run_hunyuan', lambda image, prompt: malformed_content)
    image = Image.new('RGB', (10, 10))
    try:
        extractor.extract_fields(image, SECTION_1_SPECIFICATION)
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert 'valid JSON' in str(exc)
        assert malformed_content in str(exc)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `"C:\Users\anjh\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m pytest tests/test_extractor.py -v`
Expected: the four new/changed tests FAIL — `monkeypatch.setattr(extractor, '_load_hunyuan', ...)` and
`monkeypatch.setattr(extractor, '_run_hunyuan', ...)` raise `AttributeError: <module 'lift_report_autofill.extractor'> does not have the attribute '_load_hunyuan'` (or `_run_hunyuan`), since neither exists yet. The two unchanged tests still PASS.

- [ ] **Step 3: Implement the HunyuanOCR backend**

Replace the module docstring, imports, and `extract_fields` function (currently lines 1-15
and 64-103) in `lift_report_autofill/extractor.py` with:

```python
"""Render handwritten test report pages (PDF or photo) to PIL images and
read field values off them using a local HunyuanOCR vision-language model.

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

_HUNYUAN_MODEL_ID = "tencent/HunyuanOCR"
_hunyuan_cache = {}
```

(`render_pages_to_images` and `build_prompt` stay exactly as they are today — only the
module docstring and imports above them change, and everything from the old `extract_fields`
onward is replaced by the four functions below.)

```python
def _load_hunyuan():
    """Lazily import torch/transformers and load HunyuanOCR's processor and
    model exactly once, caching both at module scope so later pages in the
    same process reuse the already-loaded model instead of reloading
    multi-GB weights every call. On first-ever call on a machine, this also
    downloads the model weights from Hugging Face (requires internet; cached
    to disk afterwards by huggingface_hub).
    """
    if 'model' in _hunyuan_cache:
        return _hunyuan_cache['processor'], _hunyuan_cache['model']
    import torch
    from transformers import AutoProcessor, HunYuanVLForConditionalGeneration
    processor = AutoProcessor.from_pretrained(
        _HUNYUAN_MODEL_ID, trust_remote_code=True, use_fast=False,
    )
    model = HunYuanVLForConditionalGeneration.from_pretrained(
        _HUNYUAN_MODEL_ID, torch_dtype=torch.float32, device_map='cpu',
        trust_remote_code=True,
    ).eval()
    _hunyuan_cache['processor'] = processor
    _hunyuan_cache['model'] = model
    return processor, model


def _run_hunyuan(image, prompt):
    """Run HunyuanOCR on `image` with `prompt` and return its raw generated
    text. Raises RuntimeError with a remediation hint if the model can't be
    loaded (e.g. no internet for the one-time weight download, or
    torch/transformers missing) or generation itself fails.
    """
    try:
        processor, model = _load_hunyuan()
    except Exception as exc:
        raise RuntimeError(
            "Could not load the local HunyuanOCR model. On first use this "
            "requires an internet connection to download the model weights, "
            "and the 'torch' and 'transformers' packages installed "
            f"(see requirements.txt). Original error: {exc}"
        ) from exc
    import torch
    messages = [{
        'role': 'user',
        'content': [
            {'type': 'image', 'image': image},
            {'type': 'text', 'text': prompt},
        ],
    }]
    try:
        inputs = processor.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True,
            return_dict=True, return_tensors='pt',
        ).to(model.device)
        with torch.inference_mode():
            out = model.generate(**inputs, max_new_tokens=2048, do_sample=False)
        gen = out[:, inputs['input_ids'].shape[1]:]
        return processor.batch_decode(gen, skip_special_tokens=True)[0]
    except Exception as exc:
        raise RuntimeError(
            f"HunyuanOCR failed to process the page. Original error: {exc}"
        ) from exc


def extract_fields(image, fields):
    """Ask the local HunyuanOCR vision-language model to read the given
    fields off image.

    Returns a dict[str, str] mapping field key -> read value. Raises
    RuntimeError with a clear remediation hint if the model can't be loaded
    or run, or if it never returns a JSON object.
    """
    prompt = build_prompt(fields)
    content = _run_hunyuan(image, prompt)
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        start, end = content.find('{'), content.rfind('}')
        if start == -1 or end == -1:
            logging.warning(
                "HunyuanOCR did not return any JSON object for extract_fields; "
                "falling back to blank values for all %d field(s). Raw response: %r",
                len(fields), content,
            )
            return {field['key']: '' for field in fields}
        try:
            return json.loads(content[start:end + 1])
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"HunyuanOCR did not return valid JSON for extract_fields. "
                f"Raw response: {content!r}"
            ) from exc
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `"C:\Users\anjh\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m pytest tests/test_extractor.py -v`
Expected: all 6 tests PASS (the 2 unchanged plus the 4 new/changed ones).

- [ ] **Step 5: Update requirements.txt**

Replace the contents of `requirements.txt` with:

```
python-docx>=1.2.0
PyMuPDF>=1.24.0
torch>=2.9.0
transformers>=5.13.0
huggingface_hub>=1.0.0
pytest>=8.0.0
```

(`ollama` and the direct `Pillow` pin are removed — `torch`/`transformers` pull Pillow in
transitively. `transformers>=5.13.0` matches HunyuanOCR's stated minimum for native support of
`HunYuanVLForConditionalGeneration`; `torch>=2.9.0` and `huggingface_hub>=1.0.0` match versions
already confirmed to install cleanly together on this project's Python 3.14.)

- [ ] **Step 6: Install and run the full test suite**

Run: `"C:\Users\anjh\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m pip install -r requirements.txt`
Then: `"C:\Users\anjh\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m pytest -q`
Expected: install succeeds, all tests pass (34 pre-existing + 4 new = 38, minus the 3 removed
Ollama-specific ones plus 1 net new test added in Step 1 → confirm the exact final count from
the test run output, don't assume it).

- [ ] **Step 7: Commit**

```bash
git add lift_report_autofill/extractor.py requirements.txt tests/test_extractor.py
git commit -m "feat: replace Ollama vision model with local HunyuanOCR for extraction"
```

---

### Task 2: Update app.py's status text for the new engine

**Files:**
- Modify: `lift_report_autofill/app.py:92-93`

**Interfaces:**
- Consumes: `extractor.extract_fields(image, fields)` from Task 1 (signature unchanged, so
  no other code in `_extract_page` changes).

- [ ] **Step 1: Make the edit**

In `lift_report_autofill/app.py`, `_extract_page` currently reads:

```python
    def _extract_page(self, page_index, fields, label):
        self.status.config(text=f"Reading {label} with local vision model (this may take a while)...")
        self.update()
```

Change the status text to:

```python
    def _extract_page(self, page_index, fields, label):
        self.status.config(
            text=f"Reading {label} with local OCR model (first run downloads the "
                 f"model, ~1-2GB, and may take several minutes; later runs are faster)..."
        )
        self.update()
```

- [ ] **Step 2: Commit**

```bash
git add lift_report_autofill/app.py
git commit -m "docs: update extraction status text for HunyuanOCR (no longer Ollama)"
```

(No automated test for this step — `app.py` is Tkinter GUI wiring, verified manually per its
own module docstring; covered by Task 3's manual run.)

---

### Task 3: Manual end-to-end verification and exe rebuild

This task has no automated tests — it's the manual integration check for real model loading,
downloading, and inference, which is impractical to automate (network-dependent, multi-GB
download, slow CPU inference). Run every step below and confirm the stated expectation before
considering this plan done.

**Files:** none (verification only; fix forward into Task 1/2's files if something's wrong,
then re-commit there — don't add new files for this task).

- [ ] **Step 1: Confirm dependencies installed cleanly (already done in Task 1 Step 6)**

If Task 1 Step 6 already passed, skip re-running; otherwise:
Run: `"C:\Users\anjh\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m pip install -r requirements.txt`
Expected: exit code 0, no dependency resolution errors.

- [ ] **Step 2: Run the app against the real fixture and trigger a real extraction**

Run: `"C:\Users\anjh\AppData\Local\Python\pythoncore-3.14-64\python.exe" run_app.py`

In the GUI:
1. Click "Choose base report" and select `tests/fixtures/T890 L1.docx`.
2. Click "Choose handwritten source" and select `tests/fixtures/T890 L1.pdf`.
3. Run extraction for page 1.

Expected:
- Status label shows the new "local OCR model" text from Task 2 (not "Ollama").
- First extraction call triggers a one-time model download (visible as a pause with
  Hugging Face download progress in the terminal running `run_app.py`); confirm it completes
  without error (needs internet — if it fails here with a connection error, that's expected
  behavior per this plan's design, not a bug: note it and retry with internet available).
- After the download completes, the review form populates with at least one non-blank field
  value (sanity check that HunyuanOCR actually returned parseable JSON for a real page, not
  just that the code ran) — if every field is blank, treat the extraction quality as a
  follow-up issue, not a blocker for this task (the plan's known limitation about weaker
  accuracy vs. the old 7B Ollama model, noted in the design spec).
- Run extraction for page 2 in the same session and confirm it does *not* re-download or
  re-load the model (should be near-instant to *start* generating compared to page 1's
  first-run delay) — confirms the module-level cache in `_load_hunyuan` is working.

- [ ] **Step 3: Rebuild the PyInstaller exe**

Run: `"C:\Users\anjh\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m PyInstaller LiftTestReportAutoFill.spec --noconfirm`
Expected: build completes with exit code 0. Note the new `dist/LiftTestReportAutoFill.exe`
file size versus its pre-change size (recorded when this plan started, ~53MB) — a substantial
increase (likely several hundred MB, from bundling `torch`/`transformers`) is expected and
acceptable per this plan's design; if the build instead fails (e.g. PyInstaller can't find a
`torch`/`transformers` hidden import), that's a real blocker to resolve before closing this
task, not something to work around by skipping the rebuild.

- [ ] **Step 4: Launch the rebuilt exe and confirm it starts**

Run: `./dist/LiftTestReportAutoFill.exe` (background it, wait a few seconds, confirm the
process is running via `tasklist` or `Get-Process`, then close it — same approach used to
verify the v0 exe rebuild earlier in this project).
Expected: process starts and stays running (no immediate crash/exit).

- [ ] **Step 5: Commit any fixes made during verification**

If Steps 1-4 required any code changes (e.g. adjusting a version pin, fixing a PyInstaller
hidden-import), stage and commit them now with a message describing what broke and the fix.
If no changes were needed, there's nothing to commit for this task.
