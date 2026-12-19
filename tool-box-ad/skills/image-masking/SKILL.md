---
name: image-masking
description: Review coordinates detected by an approved ToolBox gateway and export a matching masked PNG.
---

Use the CLI beside this file. Keep the original out of agent vision and chat. Select a policy ID from the authenticated GET /api/masking-policies/options catalog. The gateway resolves the current policy and verifies ownership on each call. Set TOOLBOX_API_TOKEN to the authorized session token and TOOLBOX_IMAGE_MASKING_URL to the full /api/image-masking/mask endpoint. Use HTTPS or loopback HTTP.

1. Run `python mask_image.py INPUT POLICY_ID OUTPUT`. It returns coordinates, warnings and a review ID. No output file is created.
2. Have the operator compare the regions with the image locally. Use the visual editor if corrections are needed.
3. Run `python mask_image.py INPUT POLICY_ID OUTPUT --reviewed REVIEW_ID` after approval. The client repeats the call and checks that both the rectangles and masked PNG match. Use a new output path. An intentionally disabled semantic stage permits review of the deterministic result. Other warnings require visual review in the editor.

The CLI does not publish images or certify that OCR found every sensitive region.
