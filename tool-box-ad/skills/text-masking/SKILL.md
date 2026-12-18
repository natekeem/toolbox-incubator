---
name: text-masking
description: Mask sensitive personal and technical information in UTF-8 text files via the ToolBox AI Text Masking & Shared Security Policy API. Use only with user-approved policies and an explicit human review gate; never claim masked output is automatically safe for external release.
---

# AI Text Masking Skill

Use this skill to detect and mask sensitive personal data (PII/credentials) and technical information (project/equipment IDs, process recipes, yield/defect metrics, product roadmaps) through the ToolBox Backend `/api/text-masking` service.

## Security & Review Invariants

1. **Zero Raw Content Exposure**: Do not print, echo, or log unmasked input text in terminal output or agent transcripts.
2. **Mandatory Human Review Gate**:
   - Step 1 (`--detect-only`): Run detection first to inspect detection counts, categories, matched rule IDs, offsets, and warnings without writing raw text.
   - Step 2 (`--reviewed`): Write the masked text artifact ONLY after a human confirms review of detections and warnings.
3. **Fail-Closed on Partial or Error**:
   - If the API returns `status="partial"`, any `warnings` (such as `text_llm_unavailable`, `text_llm_timeout`, `semantic_detection_disabled`), a SHA-256 mismatch, or an HTTP error (`4xx`/`5xx`), the CLI halts immediately with a non-zero exit code and writes nothing.
   - Automated masking is assistive (`requires_review=true`) and never constitutes an automatic safe-to-share clearance.
4. **Environment Credentials Only**:
   - `TOOLBOX_BASE_URL` (e.g., `https://toolbox.example.internal`, or `http://127.0.0.1:8000` for local loopback testing) — or full endpoint `TOOLBOX_TEXT_MASKING_URL`
   - `TOOLBOX_API_TOKEN` (Bearer token / ToolBox API credential; never pass tokens on the command line)
   - Optional `TOOLBOX_API_KEY_HEADER` (defaults to `Authorization` with `Bearer <token>`; set to e.g. `X-API-Key` if target environment requires raw key header)

## Usage

### 1) Pre-Review Detection Summary (No Raw Text Written)

```bash
python tool-box-ad/skills/text-masking/mask_text.py input.txt report.json \
  --detect-only \
  --preset preset.semi-project-equip \
  --preset preset.semi-process-recipe
```

### 2) Write Masked Artifact After Human Review Confirmation

```bash
python tool-box-ad/skills/text-masking/mask_text.py input.txt masked_output.txt \
  --reviewed \
  --preset preset.semi-project-equip \
  --preset preset.semi-process-recipe \
  --policy approved_policy.json
```
