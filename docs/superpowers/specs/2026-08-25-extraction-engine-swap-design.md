# Extraction Engine Swap: Ollama → HunyuanOCR / Ovis2 / PaddleOCR — Design

## Problem

The current extraction pipeline (`extractor.py`) sends each handwritten page image to a local
Ollama vision model (`qwen2.5vl:7b`) with an instruction prompt and expects structured JSON
back. This requires a running Ollama server and a pulled model. The user wants to drop the
`ollama` and `Pillow` dependencies and instead extract fields using three specific engines:
**PaddleOCR**, **HunyuanOCR** (Tencent), and **Ovis2** (AIDC-AI).

## Constraints that shaped this design

- **CPU only** — no GPU available. HunyuanOCR and Ovis2 are multi-GB vision-language models;
  the smallest variants of each (HunyuanOCR's 1B design, Ovis2-1B) are used to keep CPU
  inference feasible.
- **The three engines are not interchangeable.** PaddleOCR is classic OCR (text detection +
  recognition, returns text + bounding boxes only — no reasoning about which printed option
  is circled). HunyuanOCR and Ovis2 are vision-language models that can follow the same
  instruction-prompt-to-JSON approach the current Ollama integration uses.
- **Dependency conflict risk:** HunyuanOCR requires a bleeding-edge/unreleased `transformers`
  build (pinned to a specific git commit); Ovis2 pins `transformers==4.46.2`. Installing both
  in one environment is likely to conflict. Each engine is therefore treated as independently
  optional at import time — the app works with whichever subset is actually installed.
- **Pillow cannot truly be eliminated.** It's a transitive dependency of `torch`/`transformers`/
  PaddleOCR's own preprocessing. This design drops Pillow as a *direct* dependency we import
  and manage ourselves, not as a package that will never appear in the environment.

## Engine roles & fallback order

`extract_fields(image, fields)` keeps its existing signature and is called from `app.py`
exactly as today. Internally it tries engines in this order, using the first one that's
importable and doesn't error:

1. **HunyuanOCR** (primary) — 1B-param OCR-expert VLM. Best fit: purpose-built for exactly this
   kind of task (reading text/handwriting and following extraction instructions).
2. **Ovis2-1B** (fallback) — general-purpose VLM, tried only if HunyuanOCR is unavailable or
   raises during load/inference.
3. **PaddleOCR** (final fallback) — always installed, lightweight, no GPU/`transformers`
   dependency. Only handles `text`/`number` fields; `choice`/`yesno` fields are left blank
   (logged as a warning) since PaddleOCR has no way to detect which option is circled.

Whichever engine first succeeds stays loaded (module-level cache) and is reused for every
subsequent page in the session — model weights are not reloaded per page. Fallback only
happens once per session, at first use, not per field or per page.

If all three fail, `extract_fields` raises `RuntimeError` with a message listing what was
tried and why each failed (mirroring today's "make sure Ollama is running" style of clear
remediation hint).

## Module design

`extractor.py`:

- `render_pages_to_images` and `build_prompt` are unchanged.
- New `EngineUnavailableError(RuntimeError)` — raised by an engine function when it can't run
  (import failure, model load failure, inference error, or unparseable output).
- New private functions, each doing its own lazy import (so an uninstalled engine's heavy deps
  are never imported unless that engine is actually reached) and lazy cached model load:
  - `_extract_hunyuan(image, fields) -> dict[str, str]`
  - `_extract_ovis2(image, fields) -> dict[str, str]`
  - `_extract_paddleocr(image, fields) -> dict[str, str]` — skips `choice`/`yesno` fields
    (sets them to `''` and logs a warning), matches recognized text near each field's anchor
    label for the rest.
- `extract_fields(image, fields)` — the public orchestrator. Tries the three engine functions
  in order, catching `EngineUnavailableError` to advance to the next; returns the first
  successful result; raises `RuntimeError` if all three fail. Logs which engine served each
  page (useful for debugging accuracy issues later).
- The two VLM engine functions reuse `build_prompt` and the existing JSON-parsing/fallback
  logic (extracted from today's `extract_fields` into a shared helper) since both follow the
  same prompt-in, JSON-out contract Ollama used.

`app.py`: no structural changes. The status message during extraction changes from
"local vision model" to "local OCR model" (no need to name a specific engine, since which one
ran depends on what's installed).

## Dependencies

- `requirements.txt`: remove `ollama`. Remove `Pillow` as a direct pin (still arrives
  transitively; we stop importing/managing it ourselves). Add `paddleocr` + `paddlepaddle`
  (always required — the guaranteed-working baseline).
- HunyuanOCR and Ovis2 installs are **not** pinned in `requirements.txt` — documented instead
  in `docs/ocr-engines.md` as optional extras, each with its own install command and an
  explicit callout about the `transformers` version conflict between them. This keeps
  `pip install -r requirements.txt` reliable regardless of which optional VLM (if any) the
  user has chosen to add.

## Error handling

- An engine that isn't installed → `EngineUnavailableError` from an `ImportError` catch, logged
  at INFO ("HunyuanOCR not installed, trying next engine"), not surfaced as an error to the
  user unless every engine fails.
- An engine that's installed but fails at runtime (model load error, inference exception,
  unparseable VLM output) → same `EngineUnavailableError` path, logged at WARNING with the
  underlying exception, then falls through.
- All three unavailable → `RuntimeError` shown in the existing GUI error dialog
  (`app.py`'s `_extract_page`), same UX as today's "Ollama not reachable" message, just
  listing all three attempts.
- PaddleOCR's per-field skip of `choice`/`yesno` fields logs one WARNING per skipped field per
  page (mirrors the existing "model didn't return JSON" warning pattern already tested in
  `test_extractor.py`).

## Testing

Rewrite `tests/test_extractor.py`:

- Replace `ollama.chat` monkeypatches with monkeypatches on `_extract_hunyuan`, `_extract_ovis2`,
  `_extract_paddleocr` directly (no real model loads in tests).
- Fallback chain: first two raise `EngineUnavailableError`, third returns a result →
  `extract_fields` returns that result and used-engine is logged.
- All three raise `EngineUnavailableError` → `extract_fields` raises `RuntimeError` naming all
  three engines.
- PaddleOCR path: a `choice` field passed in is returned as `''` with a WARNING logged; a
  `text` field is filled from matched OCR text.
- `render_pages_to_images` / `build_prompt` tests are unchanged (no PIL/Ollama coupling there
  beyond the existing `Image` usage already exercised).

## Known limitations

- Running with only PaddleOCR active (no VLM installed, or both VLMs failing) means
  `choice`/`yesno` fields are never extracted automatically — the user must fill every
  multiple-choice/yes-no field manually during review. This is a real accuracy regression
  from today's Ollama+qwen2.5vl setup for exactly those fields, accepted as a tradeoff of
  this engine swap.
- CPU-only inference for HunyuanOCR/Ovis2 will be slow (seconds to low tens of seconds per
  page at 1B scale) — mitigated by loading each model once per session, not per page.
- HunyuanOCR's pinned `transformers` git commit is a moving target upstream; if that commit's
  API changes or the branch is deleted, the HunyuanOCR path breaks until the pin is updated.
