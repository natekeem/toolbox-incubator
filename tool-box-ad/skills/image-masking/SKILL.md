---
name: image-masking
description: Review and export masked images via the authenticated ToolBox API.
---

Run with Python, HTTPX and Pillow from the local ToolBox environment. Set TOOLBOX_IMAGE_MASKING_URL to the trusted HTTPS or loopback /api/image-masking/mask endpoint and TOOLBOX_API_TOKEN to the authenticated user token. Pass paths to the CLI and review its coordinates and results.

~~~sh
python mask_image.py input.png policy.default masked.png --mode balanced
python mask_image.py input.png policy.default masked.png --mode balanced --reviewed REVIEW_ID
python mask_image.py ./incoming policy.default ./masked --recursive --plan
python mask_image.py ./incoming policy.default ./masked --recursive --mode balanced --detect-only --manifest detections.json
python mask_image.py ./incoming policy.default ./masked --recursive --mode balanced --manifest review.json
python mask_image.py ./incoming policy.default ./masked --recursive --mode balanced --reviews review.json --manifest exported.json
python mask_image.py ./incoming policy.default ./masked --verify exported.json
~~~

Use --input-file to add files and --policy to compose shared policies. Use --policy-version to pin the effective version. After reviewing a batch, keep review IDs for the entries approved for export. Run with --retry and a previous manifest to submit failed entries again. A changed result requires review again. Partial results require the visual editor and administrator permission. The CLI verifies RGB PNG metadata, expected mask pixels, and output digests. It processes one file at a time and uses neutral filenames in batch mode.

Use --checkpoint progress.json to save after every processed file. Continue an interrupted run with the same options plus --resume. The CLI validates completed input digests before skipping them and validates exported PNGs before resuming an export. Use --codes for optional QR and barcode location masking.

Managed Agents use `MASKING_AGENT_REQUIRE_APPROVED_BUNDLE=1` and pass `--bundle approved_bundle.json` during detection, review and export. Provision `MASKING_BUNDLE_VERIFY_KEY_FILE`, `MASKING_BUNDLE_SUBJECT` and the configured issuer before execution. Select the policy IDs used to issue the bundle. Include `--policy policy.default` when the bundle includes the user's default policies. The gateway checks the effective policy version before detection and reviewed output.
