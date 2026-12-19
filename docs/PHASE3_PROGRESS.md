# ToolBox Phase 3 Progress Tracker (`feature/text-masking-phase3`)

- **Worktree**: `.local-runtime/text-masking-worktree`
- **Branch**: `feature/text-masking-phase3` (base: `main` @ `f6bce25`)
- **Ownership Boundary**: Zero edits to `image-masking` or `liteidp` files; frozen `contracts/policy.schema.json` (v1.0) preserved 100%.

## Milestone Completion Status

- [x] **1. Existing Code & Open-Source Survey**
  - Audited Phase 1~2 commits (`a1b7b93`, `06d51e9`, `f6bce25`) and Codex Image Masking contracts (`PolicyResolver`, `PRESET_MAP`, `WithMaskingPolicies`, `GET /api/masking-policies/options`).
  - Surveyed `ChoHyeonChan/maskingtape` (`v0.4.1`, Apache-2.0), Microsoft Presidio, Python `regex`, Faker, RapidFuzz, PyArrow/Polars.
  - Adopted `maskingtape` selective Unicode normalization + `array('q')` index projection, Korean PII algorithms, overlap-union safety, and non-revealing/invalid-checksum pseudonymization, plus Presidio Recognizer/Analyzer/Operator/Verifier layering without introducing bloated dependencies.
- [x] **2. Shared Contracts & Codex Integration Fixtures**
  - Preserved `contracts/policy.schema.json` (v1.0) and added `contracts/policy.v2.schema.json`, `contracts/detection_result.v2.schema.json`, `contracts/ocr_span_mapping.v1.schema.json`, `contracts/policy_bundle.v1.schema.json`.
  - Delivered `docs/SHARED_MASKING_CONTRACT.md` and `tests/fixtures/shared_masking_contracts/codex_contract_fixtures.json`.
- [x] **3. Pure-Python Shared Masking Core & 6-Domain Default PII (`tool-box-ad/services/masking_core/`)**
  - Implemented `normalizer.py`, `recognizers/deterministic.py`, `recognizers/pii_recognizers.py` (40+ detectors across Identity, Contact/Address, Financial, Medical, Corporate, Auth/Infra with mandatory vs optional split), `span_resolver.py`, `operators.py`, `providers.py`, `compiler.py`, `ocr_bridge.py`, `verifier.py`, `engine.py`.
- [x] **4. Semiconductor & 13 Business Document Presets (`tool-box-ad/services/preset_catalog.py`)**
  - 35 non-duplicated `ATOMIC_SHARED_RULES` composed by reference across 7 semiconductor presets (including all 4 legacy Phase 1~2 IDs) and 13 business presets using 100% synthetic data.
- [x] **5. Text Masking Full-Width UI/UX & Tabular CSV/TSV Mode (`tool-box/src/features/text-masking/`)**
  - Full-width `ToolLayout superWide` workspace with collapsible left policy sidebar, 2-pane synchronized-scroll Original / Result editors, direct highlight click toggle, same-value bulk masking, category filter/search, Undo/Redo, and paginated Tabular CSV/TSV masking pane.
- [x] **6. Shared Policy Manager & 7-Mode Rule Builder (`tool-box/src/features/masking-policy/`, `rule_builder_service.py`)**
  - Separate `정책 관리` tab with personal & admin corporate mandatory scope, create/update/clone/delete, version history, version diff, 1-click version restore, JSON import/export, signed Policy Bundle export, and 7-mode Rule Builder with deterministic example-based regex inference & 50ms ReDoS probe.
- [x] **7. 12 Masking Operators, Masking Recipes & Privacy-Preserving Adaptive Learning (`learning_recipe_service.py`)**
  - All 12 operators (`asterisk`, `custom_char`, `category_label`, `custom_label`, `redact_delete`, `partial_mask`, `pseudonym`, `synthetic_random`, `hmac_token`, `numeric_bucket`, `date_generalize`, `column_drop`) with per-category overrides and mandatory partial/reversible prohibition.
  - Explicit feedback storing generalized token shapes (`[UPPER:4]-[DIGIT:4]`) with zero raw PII stored in DB by default, candidate test/approve/reject/rollback, and reusable Masking Recipes.
- [x] **8. Large-File Streaming Runtime & Agent Skill CLI (`large_file_runtime.py`, `skills/text-masking/mask_text.py`)**
  - `inspect` → `plan` → `execute` → `verify` streaming pipeline for TXT, LOG, CSV, TSV, JSON, JSONL, Markdown, and source code (UTF-8/BOM/CP949, chunk boundary lookahead, CSV formula neutralization, `.xlsx/.pdf/.docx` honest rejection, offline `--bundle` verification, `--recursive` directory mode, Result Manifest, and legacy CLI compatibility).
- [x] **9. Benchmarks (`benchmarks/results/PHASE3_BENCHMARK_REPORT.md`) & Playwright Browser E2E**
  - Preserved 232-case Semiconductor set: deterministic Strict Recall `67.99%` → `82.01%`, Precision `100.0%`, Case FPR `11.11%` → `0.00%` (`real_llm_evaluated=false`).
  - Separated Dev & Holdout comprehensive datasets: Holdout Standard PII Recall `100.0%`, All PII Strict Recall `97.18%`, Corporate Confidential Strict Recall `99.41%`, Span Precision `100.0%`, Case FPR `0.0%`.
  - 20.29 MB streaming benchmark: `27.64s` (`0.73 MB/s` across Execute + Full Rescan Verify), Peak Python Heap `0.66 MB`, `verified_clean=true`.
  - Pytest unit/integration suite (`33 passed`) & Playwright real-browser E2E suite verified with screenshots.
- [x] **10. Split Git Commits & Live Local Stack**
  - Shared registration commit (`tool-box-ad/core/db.py`, `tests/test_backend_and_recipes.py`) separated from Phase 3 feature commit on `feature/text-masking-phase3`.
