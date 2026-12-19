---
name: text-masking
description: Local streaming & server-policy-backed PII and enterprise secret de-identification runtime for TXT, LOG, CSV, TSV, JSON, JSONL, Markdown, and source code files. Supports Agent Zero-Read path passing (`inspect`, `plan`, `execute`, `verify`, `scan`, `mask`, `policy-export`, `recipe`).
---

# ToolBox AI Text Masking & Shared Policy Bundle Skill

## 1. Security Principle: Agent Zero-Read Pattern

**Agents MUST NOT read raw sensitive files directly into LLM context before masking.**
Instead, pass the **file path** to `mask_text.py`, verify `verified_clean=true` in the Result Manifest, and read only the verified masked artifact after human review approval.

> **Important Security Limitation**: This CLI / Skill (or a thin MCP wrapper over it) provides local pre-processing and verification, NOT mandatory network egress DLP enforcement. Corporate egress proxies, OS controls, and human review remain required before external sharing.

---

## 2. Approved Bundle and Local Execution

Configure `MASKING_BUNDLE_VERIFY_KEY_FILE` and `MASKING_BUNDLE_SUBJECT` with the public key and identity provisioned for the Agent. Set `MASKING_BUNDLE_ISSUER` when the issuer differs from the default `toolbox`. Managed Agents use `MASKING_AGENT_REQUIRE_APPROVED_BUNDLE=1`. Provision `MASKING_BUNDLE_POLICY_SHA256` from the current approved policy record before running local commands.

```powershell
# 1) Export an Ed25519-signed Bundle from the local development ToolBox
$env:TOOLBOX_BASE_URL = "http://127.0.0.1:8331"
$env:TOOLBOX_API_TOKEN = "<USER_TOKEN>"
python tool-box-ad/skills/text-masking/mask_text.py policy-export approved_bundle.json `
  --preset preset.semi-project-equip --preset preset.biz-mes-equip-log

# 2) Inspect format, encoding (UTF-8/BOM/CP949), headers, and sensitive column candidates
python tool-box-ad/skills/text-masking/mask_text.py inspect raw_mes.csv `
  --bundle approved_bundle.json --output inspect_report.json

# 3) Plan local transformation (drop columns, per-column operators, formula neutralization)
python tool-box-ad/skills/text-masking/mask_text.py plan raw_mes.csv exec_plan.json `
  --bundle approved_bundle.json --operator pseudonym --drop-column 사번

# 4) Execute streaming masking + full-output deterministic Verify + Result Manifest
python tool-box-ad/skills/text-masking/mask_text.py execute raw_mes.csv masked_mes.csv `
  --bundle approved_bundle.json --plan exec_plan.json --manifest manifest.json --reviewed

# 5) Directory batch processing (--recursive) or Masking Recipe execution
python tool-box-ad/skills/text-masking/mask_text.py mask ./raw_logs ./masked_logs `
  --bundle approved_bundle.json --recursive --manifest batch_manifest.json --reviewed

python tool-box-ad/skills/text-masking/mask_text.py recipe raw_mes.csv masked_mes.csv `
  --recipe-file mes_recipe.json --bundle approved_bundle.json --manifest recipe_manifest.json --reviewed
```

---

Use a fresh path for each report, plan, manifest and output. Directory batches write neutral output names and include input and output digests in the manifest. JSON arrays stream by value and JSONL streams by record. A single JSON value is limited to 64 Mi decoded characters.

## 3. Server API Mode (Small Interactive Notes <= 1,000,000 chars)

```powershell
python tool-box-ad/skills/text-masking/mask_text.py input.txt detect_report.json --detect-only
python tool-box-ad/skills/text-masking/mask_text.py input.txt masked_out.txt --reviewed --operator pseudonym
```

## 4. MCP Thin Adapter Compatibility

Because `mask_text.py` exposes deterministic JSON outputs across `inspect`, `plan`, `execute`, `verify`, and `scan` taking only file paths (never raw file contents in tool arguments), an internal MCP server can wrap these exact subcommands as thin file-path tools once corporate endpoint governance is approved.
