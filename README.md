<!-- # Packaging Artwork Revision Brief Assistant

AI assistant that reads a product change email and current packaging artwork, detects implicit CPG ripple effects and conflicts, resolves missing details via human-in-the-loop Q&A, and produces an agency-ready 6-column revision brief plus a grounded Do-Not-Change manifest.

## Quick Start (PowerShell)
1. Add your API key to `.env`.
2. Drop the Berry Crunch artwork file into `data/sample_inputs/`.
3. Activate the environment: `.\.venv\Scripts\Activate.ps1`
4. Run tests: `pytest -v`
5. Launch UI: `streamlit run app/streamlit_app.py` -->

# Packaging Artwork Revision Brief Assistant

An audit-grade AI workflow for CPG brand managers that turns casual product-team change emails and current packaging artwork into zero-ambiguity design agency revision briefs—catching hidden regulatory ripples, flagging email-vs-artwork conflicts, refusing to hallucinate lab data, and enforcing row-by-row human approval before export.

> **Built for:** Problem 1 — *Artwork Change Request to Revision Brief* (Dancing Fish Berry Crunch Granola, 480 g → 600 g)  
> **Stack:** Python 3.11 · LangGraph (`StateGraph` + `SqliteSaver`) · Pydantic v2 · Gemini 2.5 Pro/Flash · PyMuPDF · Pillow · ReportLab · Streamlit · Pytest (27 offline tests)

---

## Why Naive One-Shot Prompts Fail in CPG Packaging

Swapping `"480 g"` for `"600 g"` is trivial. Real packaging handoffs fail on four edge cases that one-shot vision prompts consistently miss:

1. **Fine-print OCR loss:** Downscaling a full pack blurs 6-point ingredients, QUID percentages (`Wildflower Honey (9%)`), and serving sizes.
2. **Silent second-order ripples:** Changing net weight and recipe breaks *servings per pack*, *GTIN/barcode validity*, *nutrition facts*, *honey claims/icons*, and *vegan badge eligibility*—even when the email never mentions them.
3. **Regulated hallucination:** Estimating new calorie, fat, or sugar figures after a recipe change creates immediate compliance and recall liability.
4. **Zero governance:** Static markdown dumps offer no provenance (`Email Line` vs. `User Answer`), no visual location grounding, and no explicit lock on untouched elements.

---

## 6-Stage System Architecture

The assistant runs as a stateful **LangGraph** verification pipeline combining multimodal vision extraction with pure-Python deterministic CPG rules:

```text
                       ┌───────────────────────────────┐
                       │             START             │
                       └───────┬───────────────┬───────┘
                 Parallel      │               │      Parallel
                 Branch A      ▼               ▼      Branch B
                 ┌──────────────────┐     ┌──────────────────────┐
                 │ 1. ingest_artwork│     │ 2. extract_email     │
                 │ PyMuPDF + Vision │     │ Atomic intents +     │
                 │ + Pillow crops   │     │ line provenance      │
                 └────────┬─────────┘     └──────────┬───────────┘
                          └────────────┬─────────────┘
                                       ▼
                     ┌───────────────────────────────────┐
                     │ 3 & 4. align_and_ripple           │
                     │ Cross-modal diff + 8 deterministic│
                     │ CPG ripple rules (CPG_01..CPG_08) │
                     └─────────────────┬─────────────────┘
                                       │
                     Open questions? ──┴── None ──────────┐
                          │                               │
                          ▼                               │
             ╔═══════════════════════════╗                │
             ║  INTERRUPT 1 (SQLite)     ║                │
             ║  5. human_qa_interrupt    ║                │
             ║  Resolve conflicts & gaps ║                │
             ╚════════════╤══════════════╝                │
                          │ Command(resume=resolutions)   │
                          ▼                               ▼
                     ┌───────────────────────────────────┐
                     │ 6A. synthesize_brief_and_locks    │
                     │ 6-col brief + thumbnails +        │
                     │ Do-Not-Change (Inventory - Edits) │
                     └─────────────────┬─────────────────┘
                                       ▼
             ╔═══════════════════════════╗◄──── Pending rows /
             ║  INTERRUPT 2 (SQLite)     ║      finalize_now=False
             ║  6B. hitl_brief_review    ║───────────┘
             ║  Accept / Edit / Reject   ║
             ║  (Reject → Do-Not-Change) ║
             ╚════════════╤══════════════╝
                          │ All decided & finalize_now=True
                          ▼
                     ┌───────────────────────────────────┐
                     │ 6C. finalize_and_export           │
                     │ Landscape PDF (with crops),       │
                     │ 6-column CSV, Markdown brief      │
                     └─────────────────┬─────────────────┘
                                       ▼
                                    ┌─────┐
                                    │ END │
                                    └─────┘
```

| Stage | Module(s) | Core Responsibility |
| :--- | :--- | :--- |
| **1. Hybrid Artwork Ingestion** | `src/ingestion/artwork_parser.py`<br>`src/ingestion/cropper.py` | Extracts exact vector text and coordinates from PDFs via `pymupdf` (snapping vision elements to true vector bboxes), or runs a two-pass Vision + high-res fine-print zoom pass on raster PNG/JPG files. Slices normalized bboxes into padded PNG/base64 thumbnails via `Pillow`. |
| **2. Atomic Email Extraction** | `src/ingestion/email_parser.py` | Splits compound emails into typed `EmailChangeIntent` records (`weight_change`, `oil_change`, `sweetener_swap`, `copy_change`, `barcode_deferred`) with verbatim sentence quotes, grounded line numbers, and deterministic gram/kg parsing fallbacks. |
| **3. Cross-Modal Aligner** | `src/engine/aligner.py` | Maps every email intent to *all* occurrences across panels (e.g., Front and Back net weight) and flags verbatim copy mismatches (`&` vs. `and`, missing `!`) or premise conflicts (wrong old weight, missing oil/sweetener). |
| **4. CPG Ripple Engine** | `src/engine/cpg_rules.py` | Executes 8 deterministic pure-Python packaging rules (`CPG_01`–`CPG_08`) so regulatory dependencies never depend on LLM memory. |
| **5. Brand Manager Q&A Gate** | `src/graph/nodes.py` (`human_qa_interrupt`) | Suspends execution at **Interrupt 1** with grouped artwork vs. email evidence cards; resumes with provenance-tagged `UserResolution` records (`User Answer (Q#)`). |
| **6. Brief Synthesis, HITL Review & Export** | `src/graph/nodes.py`<br>`src/export/brief_exporter.py` | Generates the exact 6-column table with attached visual crops, computes the **Do Not Change** manifest as `ArtworkInventory - ActiveEdits`, pauses at **Interrupt 2** for row-level Accept/Edit/Reject, and exports agency-ready **PDF, CSV, and Markdown**. |

---

## Deterministic CPG Ripple-Effect Rules (`CPG_01` – `CPG_08`)

LLMs handle fuzzy visual layout; pure Python enforces every non-negotiable packaging rule with 100% repeatability:

| Rule ID | Trigger | Deterministic Check | Compliance / Agency Error Prevented |
| :--- | :--- | :--- | :--- |
| **`CPG_01_WEIGHT_MULTI`** | `weight_change` | Tracks every `net_weight` block across all panels and converts imperial units (`oz`/`lb`) when present. | Updating Front of Pack to `600 g` while leaving Back of Pack at `480 g`. |
| **`CPG_02_SERVINGS_MATH`** | `weight_change` | Computes `new_weight_g / serving_size_g`; proposes exact integer updates (e.g., `600 / 40 = 15`) or requests regulatory rounding for fractional results (`14.50`). | Printing `12 servings per pack` on a `600 g` pouch. |
| **`CPG_03_PACK_DIELINE`** | Weight delta ≥ 15% | Flags significant fill-weight jumps (`480 g → 600 g` is `+25%`) to confirm whether pouch gusset/dieline changes. | Sending mechanical edits onto an undersized dieline. |
| **`CPG_04_GTIN_HOLD`** | `weight_change` OR `barcode_deferred` | Forces old barcode removal and confirms agency placeholder format; escalates as a **Conflict** if a weight change email omitted GS1. | Printing a `600 g` pack with the old `480 g` retail GTIN. |
| **`CPG_05_NUTRITION_LOCK`** | `oil_change` OR `sweetener_swap` OR `ingredient_change` | Hard lock on the Nutrition Facts table. **Refuses to estimate or invent macro values**—demands lab numbers or an explicit `TBD` agency hold. | Hallucinated calories, saturated fat, or sugar figures on regulated food labels. |
| **`CPG_06_INGREDIENT_ORDER`** | `oil_change` OR `sweetener_swap` | Detects QUID percentages (e.g., `Wildflower Honey (9%)`), flags descending weight-order verification, and checks removed allergenic oils against the Allergen block. | Dropping mandatory QUID `%` or breaking descending ingredient order. |
| **`CPG_07_VEGAN_HONEY`** | Removing `honey` | Scans *all* non-ingredient panels for honey/bee claims or icons (mislabeling conflict) and checks remaining ingredients for animal derivatives before asking about a Vegan badge upgrade. | Leaving `"Sweetened with Wildflower Honey"` on a date-syrup pack or claiming Vegan on a dairy-containing recipe. |
| **`CPG_08_COPY_FIT`** | `copy_change` | Checks terminal punctuation drops (e.g., `!` removed) and flags character-length shifts ≥ 20% for typography/text-box fit. | Unexpected punctuation loss or text overflow inside fixed front-panel banners. |

---

## Dual-Interrupt LangGraph Workflow & Governance

Compiled in `src/graph/workflow.py` with `SqliteSaver` (`storage/brief_state.sqlite`) and an explicit `JsonPlusSerializer` msgpack allowlist (`ALLOWED_MSGPACK_MODULES`) compatible with `LANGGRAPH_STRICT_MSGPACK=true`:

* **Interrupt 1 (`human_qa_interrupt`):** Pauses with zero pre-interrupt side effects whenever conflicts or missing regulated specs exist (automatically bypassed if an email produces zero open questions). Resumes  via `Command(resume=QAResumeInput)`.
* **Interrupt 2 (`hitl_brief_review`):** Pauses on the drafted 6-column brief for row-by-row **Accept / Edit / Reject** review.
  * **Loop safety:** Cannot finalize while any row remains `pending` or `finalize_now=False`—routes cleanly back via conditional edge instead of an unsafe `while` loop.
  * **Reject → Do-Not-Change Sync:** Clicking **Reject** removes the row from active agency changes and automatically appends that element to the **Do Not Change** manifest with the brand manager's rejection rationale (highlighted in amber in both the Streamlit UI and exported ReportLab PDF).
* **Crash & Refresh Recovery:** Every step checkpoints to SQLite keyed by `thread_id`. Users can refresh the browser or restart the process and reload any `thread_id` directly from the sidebar.

---

## Project Structure

```text
packaging-brief-assistant/
├── .env.example                      # Required API key & model settings template
├── pytest.ini                        # Configures pythonpath = . and testpaths = tests
├── requirements.txt                  # Pinned Python dependencies
├── data/
│   ├── ground_truth.md               # Manual Berry Crunch audit benchmark template
│   ├── sample_inputs/
│   │   └── product_email.txt         # Official Berry Crunch product team email
│   └── stress_tests/
│       ├── stress_01_conflicting_premises.txt
│       └── stress_02_omitted_gtin_and_ripples.txt
├── storage/
│   ├── brief_state.sqlite            # Persisted LangGraph checkpoints
│   ├── crops/                        # Cropped element PNG thumbnails
│   └── exports/                      # Agency Markdown, CSV, and Landscape PDF briefs
├── src/
│   ├── config.py                     # Frozen Pydantic Settings + path/threshold config
│   ├── schemas.py                    # Strict Pydantic v2 data contracts
│   ├── prompts.py                    # Versioned vision, fine-print, email & synthesis prompts
│   ├── ingestion/
│   │   ├── artwork_parser.py         # Hybrid PyMuPDF vector + Gemini Vision extractor
│   │   ├── cropper.py                # PDF/PNG rendering + Pillow bbox cropping
│   │   └── email_parser.py           # Atomic email intent parser + gram fallback
│   ├── engine/
│   │   ├── aligner.py                # Cross-modal matcher & conflict detector
│   │   └── cpg_rules.py              # Deterministic CPG ripple rules (CPG_01..CPG_08)
│   ├── graph/
│   │   ├── state.py                  # Parallel-safe BriefGraphState + interrupt payloads
│   │   ├── nodes.py                  # 6 graph nodes + 2 replay-safe interrupt gates
│   │   └── workflow.py               # StateGraph wiring, SqliteSaver & thread helpers
│   └── export/
│       └── brief_exporter.py         # Landscape ReportLab PDF (with crops), CSV & Markdown
├── app/
│   ├── streamlit_app.py              # Main HITL UI, one-click presets & thread recovery
│   └── components/
│       ├── artwork_viewer.py         # Multi-page pack viewer + impacted/untouched inspector
│       ├── qa_panel.py               # Grouped Interrupt 1 Q&A resolution cards
│       ├── review_table.py           # Interrupt 2 6-col review cards + Accept/Edit/Reject
│       └── locked_panel.py           # Grounded Do-Not-Change manifest + amber exclusions
├── scripts/
│   └── run_cli_smoke.py              # Headless dual-interrupt CLI runner (--mock-ingest / --auto)
└── tests/
    ├── test_ingestion.py             # 10 tests: PDF/PNG  crop, bbox snapping, email grams
    ├── test_cpg_rules.py             # 7 tests: all 8 CPG rules & aligner conflict traps
    ├── test_graph_hitl.py            # 5 tests: Interrupt 1/2, Reject-to-Lock, SQLite recovery
    └── test_exporter.py              # 5 tests: ReportLab PDF, embedded crops, XML escaping
```

---

## Quick Start (Windows PowerShell)

### 1. Environment & Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configure `.env`

Copy `.env.example` to `.env` and add your Gemini (default) or OpenAI API key:

```dotenv
LLM_PROVIDER=google
GOOGLE_API_KEY=your_real_gemini_api_key
VISION_MODEL=gemini-2.5-pro
FAST_MODEL=gemini-2.5-flash
LANGGRAPH_STRICT_MSGPACK=true
DEMO_CACHE_MODE=false
```

*(Optional)* Drop your Berry Crunch artwork file (`.pdf`, `.png`, or `.jpg`) into `data\sample_inputs\`.

### 3. Launch the Interactive Streamlit App

```powershell
.\.venv\Scripts\streamlit.exe run app/streamlit_app.py
```

Inside the UI you can:
* **Upload live artwork** (PDF/PNG/JPG) or pick **Offline Berry Crunch Demo (Mockup + Zero API Calls)** for an instant 2-panel mockup with real cropped thumbnails.
* Switch the **One-Click Email Preset** dropdown between:
  1. **Default Berry Crunch (`480 g → 600 g`)** — full baseline brief with `12 → 15` servings, honey claim/vegan ripples, nutrition lock, and GS1 hold.
  2. **Stress Test 1 (`Conflicting Premises`)** — triggers `ALIGN_WEIGHT_CONFLICT` (`500 g` vs `480 g`), `ALIGN_SWEETENER_CONFLICT` (`maple syrup`), `ALIGN_COPY_MISMATCH` (`and` vs `&`), and fractional `16.25` servings.
  3. **Stress Test 2 (`Omitted GS1 Barcode`)** — escalates `CPG_04_GTIN_HOLD` as a high-risk conflict when weight changes (`480 g → 580 g`) without a new barcode mention.
* Download the finalized **Landscape Agency PDF (with embedded cropped thumbnails)**, **6-column CSV**, and **Markdown brief**.

### 4. Run the Headless CLI Smoke Runner

Run end-to-end offline (exercises Interrupt 1, inline Edit, Reject → Do-Not-Change sync, SQLite checkpointing, and PDF/CSV/MD export):

```powershell
.\.venv\Scripts\python.exe scripts/run_cli_smoke.py --mock-ingest --auto
```

Or run interactively against your real artwork file in `data\sample_inputs\`:

```powershell
.\.venv\Scripts\python.exe scripts/run_cli_smoke.py
```

---

## Verification & 27-Test Offline Suite

All 27 tests execute **100% offline with zero API calls** using isolated `tmp_path` fixtures, real generated PDFs/PNGs (`pymupdf` / `Pillow`), and full SQLite restart simulations:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

| Test Module | Tests | Coverage Verified |
| :--- | :---: | :--- |
| `tests/test_ingestion.py` | **10** | PDF/PNG rendering, padded & clamped crops, base64 encoding, PDF vector bbox snapping, raster fine-print refinement, `DEMO_CACHE_MODE`, smart-quote line numbers, and gram/kg fallback parsing. |
| `tests/test_cpg_rules.py` | **7** | All 8 deterministic rules (`CPG_01`–`CPG_08`), hidden GS1 conflict on omitted barcode, imperial `oz` conversion, fractional servings rounding, dairy non-vegan guard, aligner mismatches, and automatic LangGraph wiring. |
| `tests/test_graph_hitl.py` | **5** | Interrupt 1 Q&A pause/resume, multi-turn Interrupt 2 pending loop, Accept/Edit/Reject governance, Reject → Do-Not-Change sync, 3-process cold-restart SQLite checkpoint recovery, and 0-question Q&A bypass. |
| `tests/test_exporter.py` | **5** | Exact 6-column CSV contract, Markdown pipe escaping, Landscape A4 ReportLab PDF layout, embedded `crop_b64` & `crop_path` image XObjects, proportional scaling, corrupt-image fallback, and XML `&`/`<`/`>` escaping. |
| **Total** | **27** | **100% passing offline in ~1.5 seconds** |

---

## Agency Deliverable Format:

Every finalized export strictly enforces the required 6-column revision table plus a separate grounded **Do Not Change** manifest:

| Element | Current value on artwork | New value | Location on artwork | Reason for change | Source |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Net Weight (Front) | `480 g e` | `600 g e` | Front panel, bottom-left *(+ cropped thumbnail in PDF)* | Pack weight upsize from 480 g to 600 g | `Email (Line 1): "moving Berry Crunch from 480 g to 600 g"` |
| Servings Per Pack | `12 servings per pack` | `15 servings per pack` | Back panel, top of Nutrition block *(+ cropped thumbnail)* | Recalculated via `CPG_02_SERVINGS_MATH` (`600 g / 40 g`) | `User Answer (Q1): Confirm 15 servings` |
| Nutrition Table | `Energy 452 kcal \| ...` | `HOLD — Pending Lab Analysis` | Back panel, right column *(+ cropped thumbnail)* | Oil & sweetener reformulation invalidates current values (`CPG_05`) | `User Answer (Q3): Hold pending lab report` |
