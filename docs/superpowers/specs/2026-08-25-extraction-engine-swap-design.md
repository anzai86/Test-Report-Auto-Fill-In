# Extraction Engine Swap: Ollama → HunyuanOCR — Design

> **Revision note:** the original version of this spec proposed a three-engine fallback
> chain (HunyuanOCR / Ovis2 / PaddleOCR). After reviewing the real constraints — a
> `transformers` version conflict between HunyuanOCR and Ovis2 that makes running both
> in one environment unreliable, CPU-only hardware making multiple heavy VLMs impractical,
> and PaddleOCR's inability to detect circled choices (a regression on exactly the fields
> that already need the most manual review) — the scope was simplified to a single engine.
> This revision reflects that decision.

## Problem

The current extraction pipeline (`extractor.py`) sends each handwritten page image to a
local Ollama vision model (`qwen2.5vl:7b`) with an instruction prompt and expects structured
JSON back. This requires Ollama installed and running as a separate service, plus the model
pulled (`ollama pull qwen2.5vl:7b`) — an extra setup step for every technician's machine the
packaged exe is distributed to. **The actual goal is a self-contained exe**: no separate
service to install/run, at the cost of accepting whatever an offline/local model is.

## Decision

Replace the Ollama call with **HunyuanOCR** (Tencent's 1B-param OCR-expert vision-language
model) only. No fallback engine. It's purpose-built for this kind of task (read
text/handwriting, follow instructions, return structured output) and is small enough to be
the sole engine on CPU-only hardware.

Ovis2 and PaddleOCR are dropped from this design:

- Ovis2 pins `transformers==4.46.2`; HunyuanOCR needs a bleeding-edge/unreleased build
  pinned to a specific git commit. Running both in one environment is unreliable — adding
  Ovis2 as a "fallback" would mean it's rarely actually installable alongside HunyuanOCR.
- PaddleOCR can't detect which printed option is circled, so it can never handle
  `choice`/`yesno` fields — using it as a fallback would silently blank exactly the fields
  hardest to get right, which is worse than a clear error telling the user HunyuanOCR isn't
  working.

## Constraints that shaped this design

- **CPU only** — no GPU. HunyuanOCR's 1B size is chosen specifically to keep CPU inference
  in the range of seconds to low tens of seconds per page, not minutes.
- **Weight delivery: download once, cache locally.** The exe/installer itself stays small;
  on first use, the app downloads HunyuanOCR's weights from HuggingFace via
  `huggingface_hub`'s standard cache (so it survives app updates/reinstalls) and reuses the
  cached copy on every later run. This means **the technician's machine needs internet
  access once**, at first use, then works fully offline. The GUI must show a clear
  "Downloading model, first run only (~size)..." status during this so it isn't mistaken for
  a hang.
- **Pillow cannot truly be eliminated.** It's a transitive dependency of `torch`/
  `transformers`. This design drops Pillow as a *direct* dependency we import and manage
  ourselves, not as a package that will never appear in the environment.
- **The exe itself will grow substantially.** Bundling `torch` + `transformers` via
  PyInstaller (even without model weights, which are downloaded separately) is expected to
  add several hundred MB to the built exe, versus the current lightweight build. This is a
  real, accepted cost of dropping the separate-Ollama-install requirement.

## Module design

`extractor.py`:

- `render_pages_to_images` and `build_prompt` are unchanged.
- `extract_fields(image, fields)` keeps its existing signature and call site in `app.py`.
  Internally: lazy-imports `torch`/`transformers` on first call (not at module import time,
  so the rest of the app — including tests that don't touch extraction — never pays that
  cost), loads the HunyuanOCR model + processor once into a module-level cache, and reuses
  that cache for every subsequent call in the process (no reload per page).
- Model download progress: rather than threading a progress callback through
  `extract_fields` (unnecessary plumbing for a one-time, first-run-only event), `app.py` sets
  a static status message before calling `extract_fields` that mentions the possible
  first-run download, mirroring today's
  "Reading {label} with local vision model (this may take a while)..." message.
- Reuses the existing JSON-parsing/fallback logic from today's `extract_fields` unchanged
  (blank-out-all-fields on unparseable output, warn-and-log, raise `RuntimeError` with the
  raw response on malformed-but-brace-containing output) — HunyuanOCR is prompted with the
  same `build_prompt` text and is expected to return the same JSON-object contract Ollama
  did, so this part of the contract doesn't change.
- On model load/download failure (no internet on first run, HuggingFace unreachable,
  incompatible `transformers` pin), raises `RuntimeError` with a clear remediation message —
  the same shape as today's "make sure Ollama is running" error, adapted to "check your
  internet connection for the one-time model download" / dependency install instructions.
- The exact HunyuanOCR call (processor/model API, generation params) is confirmed against
  the model's HuggingFace card at implementation time, since it's a custom
  (`trust_remote_code=True`) architecture rather than a standard `transformers` model class.

`app.py`: no structural changes; the status message changes from "local vision model" to
"local OCR model" and mentions the possible first-run model download.

## Dependencies

- `requirements.txt`: remove `ollama`. Remove `Pillow` as a direct pin (still arrives
  transitively via `torch`/`transformers`). Add `torch`, `transformers` (pinned to the
  git commit/ref HunyuanOCR's model card specifies), and `huggingface_hub`.
- No `paddleocr`/`paddlepaddle`, no Ovis2 packages — out of scope per the decision above.

## Error handling

- No internet on first run / HuggingFace unreachable → `RuntimeError` telling the user a
  one-time internet connection is needed to download the model, shown in the existing GUI
  error dialog (`app.py`'s `_extract_page`).
- Model loaded but inference fails or returns unparseable output → same warn/raise behavior
  `extract_fields` already has today (unchanged from the current Ollama implementation's
  JSON-parsing fallback).

## Testing

Update `tests/test_extractor.py`:

- Replace `ollama.chat` monkeypatches with a monkeypatch on the internal
  "run the model and get raw text back" seam (the function that wraps the actual
  transformers call), so tests never import `torch`/`transformers` or touch the network.
- Keep the existing three behavioral cases (unreachable/load failure → `RuntimeError` with
  remediation text; no JSON in response → blank-fields + one WARNING log; braces present but
  invalid JSON → `RuntimeError` with raw content) against the new seam.
- `render_pages_to_images` / `build_prompt` tests are unchanged.

## Known limitations

- CPU-only inference will still be noticeably slower than nothing, though faster than the
  current 7B `qwen2.5vl` model given HunyuanOCR's 1B size — actual speed to be measured
  against the real sample document during implementation.
- The exe's file size grows substantially due to bundling `torch`/`transformers`.
- HunyuanOCR's pinned `transformers` git commit is a moving target upstream; if that
  commit's API changes or the branch is deleted, the extraction path breaks until the pin is
  updated.
- First run requires internet access to download model weights; a technician with no
  connectivity at all cannot complete first-time setup until they get one.
