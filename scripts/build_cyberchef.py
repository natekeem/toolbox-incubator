"""Download and deploy official GCHQ CyberChef v11.6.0 release bundle into protected Tool Box path,
applying the Tool Box Design System (`cyberchef-toolbox-theme.css`) and Korean UI Localization +
Korean keyword search helper (`cyberchef-toolbox-bridge.js`) without altering CyberChef's core engine.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".local-runtime" / "downloads"
TARGET_DIR = ROOT / "tool-box" / "public" / "tool-integrations" / "cyberchef"
UPSTREAM_LICENSE = ROOT / "upstreams" / "CyberChef" / "LICENSE"

VERSION = "v11.6.0"
COMMIT_SHA = "f464d62c7c943cda9749a765932a7548ba9bfb16"
RELEASE_URL = f"https://github.com/gchq/CyberChef/releases/download/{VERSION}/CyberChef_{COMMIT_SHA}.zip"

THEME_CSS = """\
/* ==========================================================================
   Tool Box Unified Theme Override for CyberChef Studio (Light & Dark)
   Preserves all CyberChef functional panes/splitters while modernizing visuals
   ========================================================================== */
:root,
:root.classic {
  --primary-font-family: "Pretendard", "Noto Sans KR", -apple-system, BlinkMacSystemFont, "Malgun Gothic", system-ui, sans-serif !important;
  --fixed-width-font-family: "JetBrains Mono", "D2Coding", SFMono-Regular, Consolas, "Noto Sans KR", monospace !important;
  --primary-font-colour: #162033 !important;
  --subtext-font-colour: #5a6b87 !important;
  --primary-background-colour: #ffffff !important;
  --secondary-background-colour: #f4f6fb !important;
  --primary-border-colour: #dde3ee !important;
  --secondary-border-colour: #e5ebf5 !important;
  --title-colour: #162033 !important;
  --title-background-colour: #f8fafd !important;
  --category-list-font-colour: #1e40af !important;

  --op-list-operation-font-colour: #1e293b !important;
  --op-list-operation-bg-colour: #ffffff !important;
  --op-list-operation-border-colour: #dde3ee !important;

  --rec-list-operation-font-colour: #162033 !important;
  --rec-list-operation-bg-colour: #eff6ff !important;
  --rec-list-operation-border-colour: #bfdbfe !important;

  --selected-operation-font-color: #1e3a8a !important;
  --selected-operation-bg-colour: #dbeafe !important;
  --selected-operation-border-colour: #60a5fa !important;

  --fc-operation-font-colour: #1e40af !important;
  --fc-operation-bg-colour: #e0e7ff !important;
  --fc-operation-border-colour: #a5b4fc !important;

  --arg-font-colour: #162033 !important;
  --arg-background: #ffffff !important;
  --arg-border-colour: #cbd5e1 !important;
  --arg-label-colour: #2563eb !important;

  --btn-default-font-colour: #162033 !important;
  --btn-default-bg-colour: #ffffff !important;
  --btn-default-border-colour: #cbd5e1 !important;
  --btn-default-hover-bg-colour: #f1f5f9 !important;

  --btn-success-font-colour: #ffffff !important;
  --btn-success-bg-colour: #2563eb !important;
  --btn-success-border-colour: #2563eb !important;
  --btn-success-hover-bg-colour: #1d4ed8 !important;
  --btn-success-hover-border-colour: #1d4ed8 !important;

  --scrollbar-track: #f4f6fb !important;
  --scrollbar-thumb: #cbd5e1 !important;
  --scrollbar-hover: #94a3b8 !important;
  --tb-chip-bg: #eef2ff;
  --tb-chip-fg: #1d4ed8;
  --tb-chip-border: #c7d2fe;
}

:root.dark {
  --primary-font-family: "Pretendard", "Noto Sans KR", -apple-system, BlinkMacSystemFont, "Malgun Gothic", system-ui, sans-serif !important;
  --fixed-width-font-family: "JetBrains Mono", "D2Coding", SFMono-Regular, Consolas, "Noto Sans KR", monospace !important;
  --primary-font-colour: #e8effd !important;
  --subtext-font-colour: #94a7c6 !important;
  --primary-background-colour: #0f172a !important;
  --secondary-background-colour: #0b1120 !important;
  --primary-border-colour: #263554 !important;
  --secondary-border-colour: #1e293b !important;
  --title-colour: #e8effd !important;
  --title-background-colour: #121b2f !important;
  --category-list-font-colour: #8ab4ff !important;

  --op-list-operation-font-colour: #dbe7ff !important;
  --op-list-operation-bg-colour: #152038 !important;
  --op-list-operation-border-colour: #263554 !important;

  --rec-list-operation-font-colour: #e8effd !important;
  --rec-list-operation-bg-colour: #182644 !important;
  --rec-list-operation-border-colour: #36538c !important;

  --selected-operation-font-color: #ffffff !important;
  --selected-operation-bg-colour: #1e3a6e !important;
  --selected-operation-border-colour: #4f8cff !important;

  --fc-operation-font-colour: #c7d2fe !important;
  --fc-operation-bg-colour: #1e294b !important;
  --fc-operation-border-colour: #43558c !important;

  --arg-font-colour: #e8effd !important;
  --arg-background: #0f172a !important;
  --arg-border-colour: #33476e !important;
  --arg-label-colour: #7aaaff !important;

  --btn-default-font-colour: #e8effd !important;
  --btn-default-bg-colour: #18243d !important;
  --btn-default-border-colour: #2b3d63 !important;
  --btn-default-hover-bg-colour: #223254 !important;

  --btn-success-font-colour: #ffffff !important;
  --btn-success-bg-colour: #3b82f6 !important;
  --btn-success-border-colour: #3b82f6 !important;
  --btn-success-hover-bg-colour: #2563eb !important;
  --btn-success-hover-border-colour: #2563eb !important;

  --scrollbar-track: #0b1120 !important;
  --scrollbar-thumb: #2b3d63 !important;
  --scrollbar-hover: #3e5587 !important;
  --tb-chip-bg: rgba(79, 140, 255, 0.14);
  --tb-chip-fg: #93c5fd;
  --tb-chip-border: rgba(79, 140, 255, 0.32);
}

/* Pane headers & unified 4-pane typography scale */
:root {
  --title-height: 40px !important;
}
.title {
  height: 40px !important;
  min-height: 40px !important;
  max-height: 40px !important;
  box-sizing: border-box !important;
  display: flex !important;
  align-items: center !important;
  justify-content: space-between !important;
  font-size: 13px !important;
  font-weight: 700 !important;
  line-height: 1.3 !important;
  letter-spacing: -0.2px !important;
  padding: 0 12px !important;
  border-bottom: 1px solid var(--primary-border-colour) !important;
}
.title > label,
label[for="input-text"],
label[for="output-text"] {
  font-size: 13px !important;
  font-weight: 700 !important;
  line-height: 1.3 !important;
  letter-spacing: -0.2px !important;
  color: var(--title-colour) !important;
  margin: 0 !important;
  padding: 0 !important;
}
.title .op-count {
  font-size: 11.5px !important;
  font-weight: 600 !important;
  color: var(--subtext-font-colour) !important;
  margin-left: auto !important;
}
.title .pane-controls {
  display: inline-flex !important;
  align-items: center !important;
  gap: 2px !important;
  float: none !important;
  margin-left: auto !important;
}
.title .pane-controls .bmd-btn-icon {
  width: 28px !important;
  height: 28px !important;
  min-width: 28px !important;
  padding: 0 !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
}
.title .pane-controls .material-icons {
  font-size: 17px !important;
  line-height: 1 !important;
}

#search {
  border-radius: 8px !important;
  margin: 8px 10px 4px !important;
  width: calc(100% - 20px) !important;
  padding: 6px 10px !important;
  height: 33px !important;
  border: 1px solid var(--primary-border-colour) !important;
  background: var(--primary-background-colour) !important;
  font-size: 12.5px !important;
  line-height: 1.4 !important;
}
#search:focus {
  border-color: #3b82f6 !important;
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.2) !important;
}

.tb-cc-quickchips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  padding: 4px 10px 8px;
  border-bottom: 1px solid var(--primary-border-colour);
  background: var(--secondary-background-colour);
}
.tb-cc-chip {
  border: 1px solid var(--tb-chip-border);
  background: var(--tb-chip-bg);
  color: var(--tb-chip-fg);
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  cursor: pointer;
  line-height: 1.4;
}
.tb-cc-chip:hover {
  filter: brightness(1.08);
}

/* Operation items & Recipe cards — unified 12.5px / 12px compact scale + Category Color Palette */
:root,
:root.classic {
  --cat-format-bg: #eff6ff;   --cat-format-bd: #bfdbfe;   --cat-format-ac: #2563eb;
  --cat-crypto-bg: #f5f3ff;   --cat-crypto-bd: #ddd6fe;   --cat-crypto-ac: #7c3aed;
  --cat-hash-bg: #ecfdf5;     --cat-hash-bd: #a7f3d0;     --cat-hash-ac: #059669;
  --cat-extract-bg: #fffbeb;  --cat-extract-bd: #fde68a;  --cat-extract-ac: #d97706;
  --cat-tidy-bg: #ecfeff;     --cat-tidy-bd: #a5f3fc;     --cat-tidy-ac: #0891b2;
  --cat-time-bg: #fff7ed;     --cat-time-bd: #fed7aa;     --cat-time-ac: #ea580c;
  --cat-compress-bg: #fdf2f8; --cat-compress-bd: #fbcfe8; --cat-compress-ac: #db2777;
  --cat-flow-bg: #eef2ff;     --cat-flow-bd: #c7d2fe;     --cat-flow-ac: #4f46e5;
  --bool-cell-bg: rgba(255, 255, 255, 0.66);
  --bool-cell-bd: rgba(148, 163, 184, 0.30);
}
:root.dark {
  --cat-format-bg: rgba(37, 99, 235, 0.14);   --cat-format-bd: rgba(96, 165, 250, 0.34);  --cat-format-ac: #60a5fa;
  --cat-crypto-bg: rgba(124, 58, 237, 0.15);  --cat-crypto-bd: rgba(167, 139, 250, 0.35); --cat-crypto-ac: #a78bfa;
  --cat-hash-bg: rgba(16, 185, 129, 0.13);    --cat-hash-bd: rgba(52, 211, 153, 0.34);    --cat-hash-ac: #34d399;
  --cat-extract-bg: rgba(245, 158, 11, 0.13); --cat-extract-bd: rgba(251, 191, 36, 0.34);  --cat-extract-ac: #fbbf24;
  --cat-tidy-bg: rgba(6, 182, 212, 0.13);     --cat-tidy-bd: rgba(34, 211, 238, 0.34);    --cat-tidy-ac: #22d3ee;
  --cat-time-bg: rgba(234, 88, 12, 0.14);     --cat-time-bd: rgba(251, 146, 60, 0.35);    --cat-time-ac: #fb923c;
  --cat-compress-bg: rgba(219, 39, 119, 0.13);--cat-compress-bd: rgba(244, 114, 182, 0.34);--cat-compress-ac: #f472b6;
  --cat-flow-bg: rgba(79, 70, 229, 0.17);     --cat-flow-bd: rgba(129, 140, 248, 0.38);   --cat-flow-ac: #818cf8;
  --bool-cell-bg: rgba(15, 23, 42, 0.38);
  --bool-cell-bd: rgba(148, 163, 184, 0.20);
}

.op-list:not(#rec-list) li.operation {
  border-radius: 7px !important;
  margin: 4px 8px !important;
  padding: 6px 10px !important;
  font-weight: 600 !important;
  font-size: 12.5px !important;
  line-height: 1.4 !important;
  transition: transform 0.1s, border-color 0.12s !important;
}
.op-list:not(#rec-list) li.operation:hover {
  border-color: #3b82f6 !important;
}

#rec-list li.operation {
  --op-bg: var(--rec-list-operation-bg-colour);
  --op-bd: var(--rec-list-operation-border-colour);
  --op-ac: #3b82f6;
  background-color: var(--op-bg) !important;
  border: 1px solid var(--op-bd) !important;
  border-radius: 10px !important;
  margin: 7px 9px !important;
  padding: 9px 12px 10px !important;
  font-size: 12.5px !important;
  line-height: 1.4 !important;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.05) !important;
}
#rec-list li.operation[data-tb-cat="format"]   { --op-bg: var(--cat-format-bg);   --op-bd: var(--cat-format-bd);   --op-ac: var(--cat-format-ac); }
#rec-list li.operation[data-tb-cat="crypto"]   { --op-bg: var(--cat-crypto-bg);   --op-bd: var(--cat-crypto-bd);   --op-ac: var(--cat-crypto-ac); }
#rec-list li.operation[data-tb-cat="hash"]     { --op-bg: var(--cat-hash-bg);     --op-bd: var(--cat-hash-bd);     --op-ac: var(--cat-hash-ac); }
#rec-list li.operation[data-tb-cat="extract"]  { --op-bg: var(--cat-extract-bg);  --op-bd: var(--cat-extract-bd);  --op-ac: var(--cat-extract-ac); }
#rec-list li.operation[data-tb-cat="tidy"]     { --op-bg: var(--cat-tidy-bg);     --op-bd: var(--cat-tidy-bd);     --op-ac: var(--cat-tidy-ac); }
#rec-list li.operation[data-tb-cat="time"]     { --op-bg: var(--cat-time-bg);     --op-bd: var(--cat-time-bd);     --op-ac: var(--cat-time-ac); }
#rec-list li.operation[data-tb-cat="compress"] { --op-bg: var(--cat-compress-bg); --op-bd: var(--cat-compress-bd); --op-ac: var(--cat-compress-ac); }
#rec-list li.operation[data-tb-cat="flow"]     { --op-bg: var(--cat-flow-bg);     --op-bd: var(--cat-flow-bd);     --op-ac: var(--cat-flow-ac); }

#rec-list li.operation .op-title {
  display: inline-block !important;
  font-size: 12.5px !important;
  font-weight: 700 !important;
  line-height: 1.35 !important;
  letter-spacing: -0.1px !important;
  color: var(--rec-list-operation-font-colour) !important;
  vertical-align: middle !important;
}
#rec-list li.operation .tb-op-cat-pill {
  display: inline-block;
  margin-left: 7px;
  padding: 1px 7px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 700;
  line-height: 1.45;
  vertical-align: middle;
  color: var(--op-ac);
  background: color-mix(in srgb, var(--op-ac) 13%, transparent);
  border: 1px solid color-mix(in srgb, var(--op-ac) 30%, transparent);
}

/* Preserve multi-column horizontal flex layout when collapsing/unfolding (^) operation arguments! */
#rec-list .ingredients:not([style*="display: none"]) {
  display: flex !important;
  flex-flow: row wrap !important;
  align-items: flex-end !important;
  justify-content: flex-start !important;
  column-gap: 10px !important;
  row-gap: 8px !important;
  margin-top: 8px !important;
}

/* Generous 6px breathing gap between every argument label and its dropdown/input box below! */
#rec-list .ingredients .form-group:not(.boolean-arg),
#rec-list .ingredients .bmd-form-group:not(.boolean-arg) {
  margin: 0 !important;
  padding-top: 19px !important;
  position: relative !important;
  flex: 1 1 130px;
}
#rec-list .ingredients .form-group.ing-wide:not(.boolean-arg) {
  flex: 1 1 100%;
}
#rec-list .ingredients .form-group.input-group .toggle-string {
  position: static !important;
  flex: 1 1 auto !important;
}
#rec-list .ingredients .bmd-label-floating,
#rec-list .ingredients .bmd-label-static,
#rec-list .ingredients .form-group > label:not(.checkbox-inline),
#rec-list .ingredients .arg-label {
  font-size: 11px !important;
  font-weight: 600 !important;
  line-height: 13px !important;
  top: 0px !important;
  left: 1px !important;
  margin: 0 !important;
  padding: 0 !important;
  color: var(--op-ac, var(--arg-label-colour)) !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
  max-width: 100% !important;
}
#rec-list .ingredients input.form-control,
#rec-list .ingredients textarea.form-control,
#rec-list .ingredients select.form-control,
#rec-list .ingredients .custom-select {
  font-size: 12px !important;
  line-height: 1.35 !important;
  min-height: 30px !important;
  height: auto !important;
  padding: 5px 9px !important;
  border-radius: 6px !important;
  border: 1px solid var(--arg-border-colour) !important;
  color: var(--arg-font-colour) !important;
  background-color: var(--arg-background) !important;
  box-sizing: border-box !important;
}
#rec-list .ingredients select.form-control {
  min-height: 32px !important;
  height: 32px !important;
  padding: 4px 24px 4px 9px !important;
  line-height: 1.4 !important;
}
#rec-list .ingredients .input-group > .form-control,
#rec-list .ingredients .toggle-string > input.form-control {
  min-height: 30px !important;
  border-top-right-radius: 0 !important;
  border-bottom-right-radius: 0 !important;
}
#rec-list .ingredients .input-group-append .btn,
#rec-list .ingredients .input-group-prepend .btn,
#rec-list .ingredients .dropdown-toggle {
  font-size: 11.5px !important;
  font-weight: 600 !important;
  line-height: 1.2 !important;
  padding: 5px 9px !important;
  min-height: 30px !important;
  height: 30px !important;
  border: 1px solid var(--arg-border-colour) !important;
  background-color: var(--btn-default-bg-colour) !important;
  color: var(--btn-default-font-colour) !important;
}

/* Clean Aligned 2-Column Checkbox Grid inside Recipe Cards */
#rec-list .ingredients .tb-bool-group {
  flex: 1 1 100% !important;
  width: 100% !important;
  display: grid !important;
  grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
  gap: 6px 8px !important;
  margin-top: 2px !important;
}
#rec-list .ingredients .tb-bool-group.single-bool {
  grid-template-columns: minmax(0, 1fr) !important;
}
#rec-list .ingredients .boolean-arg,
#rec-list .ingredients .form-group.boolean-arg {
  padding: 4px 8px !important;
  margin: 0 !important;
  border-radius: 7px !important;
  background: var(--bool-cell-bg) !important;
  border: 1px solid var(--bool-cell-bd) !important;
  display: flex !important;
  align-items: center !important;
  min-width: 0 !important;
}
#rec-list .ingredients .checkbox {
  margin: 0 !important;
  padding: 0 !important;
  width: 100% !important;
  display: flex !important;
  align-items: center !important;
}
#rec-list .ingredients .checkbox label,
#rec-list .ingredients .boolean-arg label {
  font-size: 12px !important;
  font-weight: 500 !important;
  line-height: 1.35 !important;
  min-height: 22px !important;
  height: auto !important;
  width: 100% !important;
  padding: 1px 2px 1px 22px !important;
  margin: 0 !important;
  position: relative !important;
  display: inline-flex !important;
  align-items: center !important;
  cursor: pointer !important;
  color: var(--rec-list-operation-font-colour) !important;
  word-break: keep-all !important;
}
#rec-list .ingredients .checkbox label .checkbox-decorator,
#rec-list .ingredients .boolean-arg label .checkbox-decorator {
  position: absolute !important;
  left: 0 !important;
  top: 50% !important;
  transform: translateY(-50%) scale(0.8) !important;
  transform-origin: left center !important;
  margin: 0 !important;
  padding: 0 !important;
}
.dropdown-menu .dropdown-item {
  font-size: 12px !important;
  line-height: 1.4 !important;
  padding: 5px 12px !important;
}

/* Unified Input & Output workspace font size (12.5px) & status bar (11.5px) */
#input-text,
#output-text,
#input-text .cm-editor,
#output-text .cm-editor,
#input-text .cm-scroller,
#output-text .cm-scroller,
#input-text .cm-content,
#output-text .cm-content,
#input-text textarea,
#output-text textarea,
#output-html {
  font-size: 12.5px !important;
  line-height: 1.55 !important;
  font-family: var(--fixed-width-font-family) !important;
}
#input .cm-panels,
#output .cm-panels,
.io-info,
#input-files-info,
#bake-info {
  font-size: 11.5px !important;
  line-height: 1.35 !important;
}
/* Calm Single-Ring Preloader & Single Rotating Baking Dish in Output Loader (replaces 36-wheel Bombe) */
.loader {
  width: 44px !important;
  height: 44px !important;
  margin: -22px 0 0 -22px !important;
  border: 3px solid rgba(59, 130, 246, 0.16) !important;
  border-top-color: #3b82f6 !important;
  border-radius: 50% !important;
  animation: spin 1.15s linear infinite !important;
}
.loader:before,
.loader:after {
  display: none !important;
}

#output-loader {
  display: flex !important;
  flex-direction: column !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 12px !important;
  transition: opacity 0.22s ease, visibility 0.22s ease !important;
}
#output-loader-animation {
  position: relative !important;
  top: auto !important;
  left: auto !important;
  width: 86px !important;
  height: 86px !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
}
#output-loader .tb-baking-dish {
  width: 86px;
  height: 86px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--primary-font-colour);
}
@keyframes tb-oven-arc-spin {
  from { transform: rotate(0deg); }
  to   { transform: rotate(360deg); }
}
@keyframes tb-single-dish-bake {
  from { transform: rotate(0deg); }
  to   { transform: rotate(360deg); }
}
#output-loader .tb-bake-arc {
  transform-origin: 44px 44px;
  animation: tb-oven-arc-spin 2.4s linear infinite;
}
#output-loader .tb-bake-plate {
  transform-origin: 44px 44px;
  animation: tb-single-dish-bake 6.5s linear infinite;
}
#output-loader .loading-msg,
#output-status-msg {
  position: static !important;
  top: auto !important;
  left: auto !important;
  margin: 0 !important;
  text-align: center !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  color: var(--subtext-font-colour) !important;
}

/* Recipe card action icons (Breakpoint, Disable, Collapse, Delete) */
#rec-list .recip-icons {
  display: inline-flex !important;
  align-items: center !important;
  gap: 2px !important;
}
#rec-list .recip-icons > i.material-icons {
  border-radius: 5px !important;
  padding: 2px !important;
  font-size: 16px !important;
  line-height: 1 !important;
  cursor: pointer !important;
  transition: background-color 0.12s, color 0.12s !important;
}
#rec-list .recip-icons > i.tb-remove-op-icon {
  color: var(--subtext-font-colour) !important;
  margin-left: 2px !important;
}
#rec-list .recip-icons > i.tb-remove-op-icon:hover {
  color: #ef4444 !important;
  background-color: rgba(239, 68, 68, 0.15) !important;
}

#categories a[data-toggle="collapse"],
#categories .card-header a,
#categories .panel-heading a {
  font-weight: 700 !important;
  font-size: 12.5px !important;
  line-height: 1.4 !important;
  padding: 8px 12px !important;
}

/* Bake control bar — disable CyberChef's dynamic inline `transform: scale(...)` zoom and keep crisp sizing */
#controls {
  position: absolute !important;
  left: 0 !important;
  right: 0 !important;
  bottom: 0 !important;
  width: 100% !important;
  height: 46px !important;
  min-height: 46px !important;
  max-height: 46px !important;
  padding: 0 10px !important;
  margin: 0 !important;
  box-sizing: border-box !important;
  border-top: 1px solid var(--primary-border-colour) !important;
  background: var(--title-background-colour) !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  overflow: hidden !important;
  z-index: 5 !important;
}
#controls-content {
  transform: none !important;
  zoom: 1 !important;
  position: static !important;
  width: 100% !important;
  height: 100% !important;
  display: flex !important;
  flex-flow: row nowrap !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 8px !important;
  margin: 0 !important;
  padding: 0 !important;
}
#bake {
  border-radius: 8px !important;
  font-size: 12.5px !important;
  font-weight: 700 !important;
  letter-spacing: -0.2px !important;
  background: linear-gradient(135deg, #2563eb, #4f46e5) !important;
  color: #ffffff !important;
  border: 0 !important;
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.25) !important;
  white-space: nowrap !important;
  height: 31px !important;
  min-height: 31px !important;
  max-height: 31px !important;
  width: auto !important;
  min-width: 96px !important;
  padding: 0 13px !important;
  margin: 0 !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 5px !important;
  line-height: 1 !important;
  flex: 0 0 auto !important;
}
#bake.btn-danger {
  background: linear-gradient(135deg, #dc2626, #b91c1c) !important;
}
#bake img {
  width: 15px !important;
  height: 15px !important;
  margin: 0 !important;
}
#bake span {
  font-size: 12.5px !important;
  line-height: 1 !important;
}
#step {
  border-radius: 8px !important;
  font-size: 12px !important;
  font-weight: 600 !important;
  white-space: nowrap !important;
  width: auto !important;
  min-width: 68px !important;
  height: 31px !important;
  min-height: 31px !important;
  max-height: 31px !important;
  padding: 0 11px !important;
  margin: 0 !important;
  line-height: 1 !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  border: 1px solid var(--btn-default-border-colour) !important;
  background: var(--btn-default-bg-colour) !important;
  color: var(--btn-default-font-colour) !important;
  flex: 0 0 auto !important;
}
#step:hover {
  background: var(--btn-default-hover-bg-colour) !important;
}
#auto-bake-form,
#controls .form-group,
#controls .checkbox {
  display: inline-flex !important;
  align-items: center !important;
  margin: 0 !important;
  padding: 0 !important;
  height: 31px !important;
  flex: 0 0 auto !important;
}
#auto-bake-label {
  font-size: 12px !important;
  font-weight: 600 !important;
  line-height: 1 !important;
  white-space: nowrap !important;
  width: auto !important;
  margin: 0 !important;
  padding: 0 4px 0 22px !important;
  display: inline-flex !important;
  align-items: center !important;
  gap: 4px !important;
  cursor: pointer !important;
  height: 31px !important;
  position: relative !important;
}
#auto-bake-label br {
  display: none !important;
}
#auto-bake-label .checkbox-decorator {
  position: absolute !important;
  left: 2px !important;
  top: 50% !important;
  transform: translateY(-50%) scale(0.82) !important;
  transform-origin: left center !important;
  margin: 0 !important;
  padding: 0 !important;
}

/* Korean Operation Hover Popover Styling */
.popover {
  max-width: 350px !important;
  border-radius: 10px !important;
  border: 1px solid var(--primary-border-colour) !important;
  background: var(--primary-background-colour) !important;
  color: var(--primary-font-colour) !important;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.25) !important;
  font-family: var(--primary-font-family) !important;
  font-size: 12.5px !important;
  line-height: 1.5 !important;
}
.popover-header {
  background: var(--title-background-colour) !important;
  color: var(--title-colour) !important;
  border-bottom: 1px solid var(--primary-border-colour) !important;
  font-weight: 700 !important;
  font-size: 12.5px !important;
}
.popover-body {
  color: var(--primary-font-colour) !important;
  padding: 10px 12px !important;
}
.tb-op-ko-desc {
  font-weight: 600;
  margin-bottom: 6px;
  color: var(--primary-font-colour);
}
.tb-op-ko-ex {
  margin-top: 6px;
  padding-top: 6px;
  border-top: 1px dashed var(--primary-border-colour);
  font-size: 11.5px;
  color: var(--subtext-font-colour);
}

.gutter {
  background-color: var(--primary-border-colour) !important;
}

/* Keep #rec-list full-height absolute drop zone between header and 46px #controls bar (never override .list-area position: absolute!) */
#rec-list {
  position: absolute !important;
  top: var(--title-height, 40px) !important;
  bottom: 46px !important;
  left: 0 !important;
  right: 0 !important;
}
#recipe:not(:has(#rec-list li.operation))::after {
  content: "좌측 연산을 더블클릭·드래그해 추가하거나,\\A상단 「💡 샘플 조합 미리보기」를 눌러보세요.";
  white-space: pre-wrap;
  word-break: keep-all !important;
  overflow-wrap: break-word !important;
  position: absolute;
  top: 42%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: min(88%, 352px);
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px dashed var(--primary-border-colour);
  background: rgba(59, 130, 246, 0.045);
  color: var(--subtext-font-colour);
  font-size: 12.5px;
  font-weight: 500;
  line-height: 1.7;
  text-align: center;
  pointer-events: none !important;
  z-index: 1;
}
"""

BRIDGE_JS = """\
(function () {
  'use strict';
  var params = new URLSearchParams(window.location.search);
  var isEmbed = params.get('embed') === '1';
  var isHeadlessRunner = params.get('runner') === '1';

  if (isEmbed || isHeadlessRunner) {
    var st = document.createElement('style');
    st.textContent = [
      'html, body { height: 100% !important; max-height: 100vh !important; overflow: hidden !important; margin: 0 !important; }',
      '#banner { display: none !important; }',
      '#workspace-wrapper { height: 100% !important; max-height: 100vh !important; top: 0 !important; overflow: hidden !important; }'
    ].join(' ');
    document.head.appendChild(st);
  }

  // Korean UI Localization dictionary for CyberChef chrome & categories
  var CATEGORY_KO = {
    'Favourites': '⭐ 즐겨찾기',
    'Data format': '데이터 포맷 변환',
    'Encryption / Encoding': '암호화 · 인코딩',
    'Public Key': '공개키 · 인증서',
    'Arithmetic / Logic': '산술 · 비트 논리',
    'Networking': '네트워크 · 주소 분석',
    'Language': '문자 인코딩 · 다국어',
    'Utils': '텍스트 정리 · 유틸리티',
    'Date / Time': '날짜 · 시간 변환',
    'Extractors': '패턴 추출 · 정규식',
    'Compression': '압축 · 압축 해제',
    'Hashing': '해시 · 무결성 체크섬',
    'Code tidy': '코드 · JSON 정렬',
    'Forensics': '포렌식 · 파일 분석',
    'Multimedia': '이미지 · 미디어',
    'Other': '기타 도구',
    'Flow control': '흐름 제어 (반복·분기)'
  };

  var KO_SEARCH_MAP = [
    ['베이스64', 'Base64'],
    ['인코딩', 'To Base64'],
    ['디코딩', 'From Base64'],
    ['제이슨', 'JSON'],
    ['정렬', 'Beautify'],
    ['압축해제', 'Gunzip'],
    ['압축', 'Gzip'],
    ['정규식', 'Regular expression'],
    ['해시', 'SHA2'],
    ['유알엘', 'URL'],
    ['복호화', 'Decrypt'],
    ['암호화', 'Encrypt'],
    ['헥스', 'Hex'],
    ['날짜', 'UNIX Timestamp'],
    ['시간', 'Translate DateTime Format'],
    ['타임스탬프', 'Timestamp'],
    ['유니코드', 'Unescape Unicode'],
    ['한글', 'Decode text'],
    ['깨짐', 'Unescape Unicode'],
    ['엔티티', 'HTML Entity'],
    ['이메일', 'Extract email addresses'],
    ['아이피', 'Extract IP addresses'],
    ['치환', 'Find / Replace'],
    ['바꾸기', 'Find / Replace'],
    ['마스킹', 'Find / Replace'],
    ['비교', 'Diff'],
    ['차이', 'Diff'],
    ['중복', 'Unique'],
    ['중복제거', 'Unique'],
    ['가나다', 'Sort'],
    ['엑셀', 'CSV'],
    ['표', 'CSV'],
    ['토큰', 'JWT Decode'],
    ['분할', 'Split'],
    ['반복', 'Fork'],
    ['대문자', 'To Upper case'],
    ['소문자', 'To Lower case'],
    ['공백', 'Remove whitespace']
  ];

  // Natural Korean translations for Recipe pipeline ingredient labels (keeping technical terms like JSON/HEX/UTF-8/Regex intact)
  var ARG_LABEL_KO = {
    'Delimiter': '구분자',
    'Input Delimiter': '입력 구분자',
    'Input delimiter': '입력 구분자',
    'Output Delimiter': '출력 구분자',
    'Output delimiter': '출력 구분자',
    'Item delimiter': '항목 구분자',
    'Split delimiter': '분리 기준 구분자',
    'Merge delimiter': '결합 구분자',
    'Cell delimiter': '열(셀) 구분자',
    'Cell delimiters': '열(셀) 구분자',
    'Field delimiter': '열(필드) 구분자',
    'Row delimiter': '행(줄) 구분자',
    'Row delimiters': '행(줄) 구분자',
    'Record delimiter': '행(레코드) 구분자',
    'Sample delimiter': '비교 본문 구분선',
    'Result delimiter': '결과 줄 구분자',
    'Key': '암호 키 (Key)',
    'Key (KEK)': '키 암호화 키 (KEK)',
    'IV from input': '입력에서 IV 추출',
    'Passphrase': '암호 구문',
    'Password': '비밀번호',
    'Salt': '솔트 (Salt)',
    'Mode': '운용 모드',
    'Padding': '패딩 방식',
    'Rounds': '라운드 수',
    'Iterations': '반복 횟수',
    'Size': '비트 크기',
    'Length': '길이',
    'Minimum length': '최소 글자 수',
    'Offset': '시작 위치 (Offset)',
    'Amount': '수량 / 크기',
    'Width': '가로 너비',
    'Height': '세로 높이',
    'Input': '입력 형식',
    'Output': '출력 형식',
    'Input format': '입력 형식',
    'Input Format': '입력 형식',
    'Output format': '출력 형식',
    'Output Format': '출력 형식',
    'Input type': '입력 데이터 타입',
    'Output type': '출력 데이터 타입',
    'Input units': '입력 단위',
    'Output units': '출력 단위',
    'Units': '시간 단위',
    'Alphabet': '문자표 (Alphabet)',
    'Indent string': '들여쓰기 문자',
    'Encoding': '문자 인코딩',
    'Output Encoding': '출력 인코딩',
    'Input character encoding': '입력 문자 인코딩',
    'Output character encoding': '출력 문자 인코딩',
    'Format': '데이터 구조',
    'Order': '정렬 기준',
    'Find': '찾을 문자열 / 패턴',
    'Replace': '바꿀 문자열',
    'Built in regexes': '자주 쓰는 정규식 선택',
    'Regex': '정규표현식 (Regex)',
    'Built in formats': '기본 날짜 형식 선택',
    'Input format string': '입력 날짜 포맷',
    'Output format string': '출력 날짜 포맷',
    'Input timezone': '입력 시간대',
    'Output timezone': '출력 시간대',
    'Query': '추출 경로식 (Query)',
    'Diff by': '비교 단위',
    'Match': '추출 문자 범위',
    'Hashing function': '해시 알고리즘',
    'Message Digest Algorithm': '해시 알고리즘',
    'Algorithm': '알고리즘',
    'Endianness': '바이트 순서 (Endian)',
    'Scheme': '인코딩 체계',
    'Compression type': '압축 방식',
    'Filename': '파일 이름',
    'Comment': '메모 / 주석',
    'Radix': '진법 (Radix)',
    'Base': '진법 (Base)',
    'Prefix': '접두 표기 형식',
    'Scope': '변환 범위',
    'Label name': '이동 라벨 이름',
    'Maximum jumps (if jumping backwards)': '최대 반복 분기 횟수',
    'Bytes per row': '줄당 바이트 수',
    'Depth': '탐색 깊이',
    'Crib (known plaintext string or regex)': '알려진 평문 힌트 (문자열·정규식)'
  };

  // Natural Korean translations for Recipe pipeline boolean checkboxes
  var ARG_CHECKBOX_KO = {
    'Remove non-alphabet chars': '문자표 외 공백·줄바꿈 무시',
    'Strict mode': '엄격 검증 모드',
    'Sort Object Keys': '객체 키(Key) 이름순 정렬',
    'Formatted': '트리 뷰어 서식 적용',
    'Reverse': '역순(내림차순) 정렬',
    'Display count': '중복 횟수 함께 표시',
    'Display total': '총 추출 개수 표시',
    'Sort': '결과 자동 정렬',
    'Unique': '중복 항목 제거',
    'Global match': '전체 반복 찾기',
    'Case insensitive': '대소문자 구분 안 함',
    'Multiline matching': '여러 줄 매칭 (^/$)',
    '^ and $ match at newlines': '줄마다 시작·끝(^/$) 매칭',
    'Dot matches all': '줄바꿈도 점(.)에 포함',
    'Unicode support': '유니코드(한글) 정규식 지원',
    'Astral support': '확장 문자(이모지) 지원',
    'Treat "+" as space': '"+" 기호를 공백으로 처리',
    'Encode all special chars': '모든 특수문자 인코딩',
    'Remove local IPv4 addresses': '내부·사설 IPv4 제외',
    'Ignore errors': '오류 발생 줄 건너뛰기',
    'Apply to each line': '각 줄마다 개별 적용',
    'Show added': '추가된 부분 표시',
    'Show removed': '삭제된 부분 표시',
    'Show subtraction': '일치 부분 숨기기 (차집합)',
    'Ignore whitespace': '공백 차이 무시',
    'Include spaces': '공백 제거',
    'Remove spaces': '스페이스(공백) 제거',
    'Remove carriage returns (\\\\r)': '캐리지 리턴(\\\\r) 제거',
    'Remove line feeds (\\\\n)': '줄바꿈(\\\\n) 제거',
    'Remove tabs': '탭(\\\\t) 제거',
    'Remove form feeds (\\\\f)': '폼 피드(\\\\f) 제거',
    'Remove full stops': '마침표(.) 제거',
    'Upper case hex': '대문자 HEX로 출력',
    'Include 0x': '0x 접두사 포함',
    'Include final length': '최종 길이 줄 포함',
    'UNIX format': 'UNIX 포맷 출력',
    'Intensive mode': '정밀 탐색 모드',
    'Extensive language support': '다국어 확장 탐색',
    'Autoconvert URLs to links': 'URL 자동 링크 변환',
    'Enable syntax highlighting': '코드 구문 강조 적용',
    'Open links in new tab.': '링크를 새 탭에서 열기',
    'Open links in new tab': '링크를 새 탭에서 열기',
    'Null preserving': 'Null(0x00) 바이트 유지',
    'Verify result': '결과 검증 수행'
  };

  // Natural Korean translations for <select> <option> texts (original English value attribute is preserved for engine!)
  var ARG_OPTION_KO = {
    'Line feed': '줄바꿈 (LF)',
    'CRLF': '윈도우 줄바꿈 (CRLF)',
    'Space': '공백 (Space)',
    'Comma': '쉼표 (,)',
    'Semi-colon': '세미콜론 (;)',
    'Colon': '콜론 (:)',
    'Forward slash': '슬래시 (/)',
    'Backslash': '역슬래시 (\\\\)',
    'Nothing (separate chars)': '구분자 없음 (글자별 분리)',
    'None': '없음 (None)',
    'Auto': '자동 (Auto)',
    'Automatic': '자동 감지',
    'All': '전체 (All)',
    'Word': '단어 첫 글자만',
    'Sentence': '문장 첫 글자만',
    'Paragraph': '문단 첫 글자만',
    'Character': '글자 단위',
    'Line': '줄(Line) 단위',
    'Alphabetical (case sensitive)': '가나다·알파벳순 (대소문자 구분)',
    'Alphabetical (case insensitive)': '가나다·알파벳순 (대소문자 무시)',
    'IP address': 'IPv4 주소 대역순',
    'Numeric': '숫자 크기순',
    'Numeric (hexadecimal)': '16진수 값 크기순',
    'Length': '글자 길이순',
    'User defined': '직접 입력 (사용자 정의)',
    'IPv4 address': 'IPv4 주소',
    'IPv6 address': 'IPv6 주소',
    'Email address': '이메일 주소',
    'Domain': '도메인 이름',
    'Windows file path': 'Windows 파일 경로',
    'UNIX file path': '리눅스/UNIX 파일 경로',
    'MAC address': 'MAC 주소',
    'Date (yyyy-mm-dd)': '날짜 (YYYY-MM-DD)',
    'Date (dd/mm/yyyy)': '날짜 (DD/MM/YYYY)',
    'Date (mm/dd/yyyy)': '날짜 (MM/DD/YYYY)',
    'Strings': '출력 가능 문자열',
    'Highlight matches': '본문에서 일치 항목 하이라이트',
    'List matches': '일치 항목만 목록으로 추출',
    'List capture groups': '캡처 그룹만 추출',
    'List matches with capture groups': '일치 항목 + 캡처 그룹 추출',
    'Array of dictionaries': '객체 배열 (첫 줄 헤더를 Key로 사용)',
    'Array of arrays': '2차원 배열 (단순 행·열 배열)',
    'Seconds (s)': '초 (Seconds, 10자리)',
    'Milliseconds (ms)': '밀리초 (ms, 13자리)',
    'Microseconds (μs)': '마이크로초 (μs, 16자리)',
    'Nanoseconds (ns)': '나노초 (ns, 19자리)',
    'Standard date and time': '유럽식 날짜·시각 (DD/MM/YYYY)',
    'American-style date and time': '미국식 날짜·시각 (MM/DD/YYYY)',
    'International date and time': '표준 날짜·시각 (YYYY-MM-DD HH:mm:ss)',
    'Verbose date and time': '요일 포함 상세 날짜·시간대',
    'UNIX timestamp (seconds)': '유닉스 타임스탬프 (초, X)',
    'UNIX timestamp offset (milliseconds)': '유닉스 타임스탬프 (밀리초, x)',
    'Single byte': '1바이트 문자 (ASCII)',
    '16-bit littleendian': '16비트 유니코드 (UTF-16LE)',
    '16-bit bigendian': '16비트 유니코드 (UTF-16BE)',
    'Alphanumeric + punctuation (A)': '영문·숫자·기호 (ASCII)',
    'All printable chars (A)': '모든 출력 가능 문자 (ASCII)',
    'Null-terminated strings (A)': 'Null 종료 문자열 (ASCII)',
    'Alphanumeric + punctuation (U)': '유니코드 문자·숫자·기호 (한글 포함)',
    'All printable chars (U)': '모든 출력 가능 유니코드 (한글 포함)',
    'Null-terminated strings (U)': 'Null 종료 유니코드 문자열',
    'Valid domains and full URLs': '유효 도메인 및 전체 URL',
    'Only full URLs': '전체 URL만 대상',
    'Everything': '모든 패턴 대상',
    'Little endian': '리틀 엔디안 (Little Endian)',
    'Big endian': '빅 엔디안 (Big Endian)'
  };

  var OPTGROUP_KO = {
    'ASCII': 'ASCII (영문·기본기호)',
    'Unicode': 'Unicode (한글·다국어 포함)'
  };

  var EDITABLE_OPT_KO = {
    'Standard (A-Za-z0-9+/=)': '표준 Base64 (A-Za-z0-9+/=)',
    'URL safe (A-Za-z0-9-_)': 'URL 안전형 (A-Za-z0-9-_)',
    'Filename safe (A-Za-z0-9+-=)': '파일명 안전형 (A-Za-z0-9+-=)',
    'itoa64 (./0-9A-Za-z=)': 'itoa64 (./0-9A-Za-z=)',
    'XML (A-Za-z0-9_.)': 'XML 호환 (A-Za-z0-9_.)'
  };

  // Keep CyberChef operation names in English while providing clear Korean hover descriptions!
  var OP_KO_DESC = {
    'To Base64': '원본 바이트/텍스트 데이터를 ASCII Base64 문자열로 인코딩합니다.',
    'From Base64': 'Base64로 인코딩된 문자열을 원본 바이트/텍스트 데이터로 디코딩합니다.',
    'To Hex': '입력 데이터를 16진수(Hexadecimal) 바이트 문자열로 변환합니다.',
    'From Hex': '16진수(Hex) 문자열을 원본 바이트/텍스트 데이터로 복원합니다.',
    'To Hexdump': '바이너리 데이터를 오프셋·16진수·ASCII 미리보기가 포함된 표준 Hexdump 형식으로 출력합니다.',
    'From Hexdump': 'Hexdump 형식의 출력물을 다시 원본 바이너리/텍스트 데이터로 복원합니다.',
    'URL Encode': 'URL에 포함하기 어려운 특수문자·한글·공백을 퍼센트(%XX) 형식으로 인코딩합니다.',
    'URL Decode': '퍼센트(%XX) 인코딩된 URL 문자열을 사람이 읽을 수 있는 원본 문자열로 디코딩합니다.',
    'Regular expression': '정규표현식(Regex) 패턴을 사용해 원하는 문자열을 검색·하이라이트하거나 매칭 항목만 추출합니다.',
    'JSON Beautify': '압축되거나 한 줄로 된 JSON 데이터를 들여쓰기와 줄바꿈을 적용해 보기 좋게 정렬합니다.',
    'JSON Minify': 'JSON 데이터의 공백과 줄바꿈을 제거하여 한 줄의 최소 크기로 압축합니다.',
    'JPath expression': 'JSONPath 쿼리식을 사용해 복합 JSON 구조에서 특정 필드나 배열 요소만 추출합니다.',
    'Gunzip': 'Gzip(.gz) 알고리즘으로 압축된 데이터를 압축 해제하여 원본을 복원합니다.',
    'Gzip': '입력 데이터를 Gzip 포맷으로 압축합니다.',
    'Unzip': 'ZIP 압축 아카이브에서 파일을 추출하고 압축을 해제합니다.',
    'Zip': '입력 데이터를 ZIP 압축 파일 포맷으로 생성합니다.',
    'Zlib Inflate': 'Zlib 헤더가 포함된 Deflate 압축 스트림을 해제합니다.',
    'Zlib Deflate': '입력 데이터를 Zlib Deflate 알고리즘으로 압축합니다.',
    'Raw Inflate': '헤더 없는 순수 Deflate 압축 데이터를 압축 해제합니다.',
    'Raw Deflate': '입력 데이터를 헤더 없는 순수 Deflate 스트림으로 압축합니다.',
    'Bzip2 Decompress': 'Bzip2(.bz2) 알고리즘으로 압축된 데이터를 해제합니다.',
    'Bzip2 Compress': '입력 데이터를 Bzip2 알고리즘으로 압축합니다.',
    'Tar': '입력 데이터를 TAR 아카이브로 묶습니다.',
    'Untar': 'TAR 아카이브에서 포함된 파일들을 풀어서 추출합니다.',
    'AES Decrypt': 'AES 대칭키 알고리즘(CBC/GCM/CTR/ECB 등)으로 암호화된 데이터를 복호화합니다.',
    'AES Encrypt': 'AES 대칭키 알고리즘을 사용하여 입력 데이터를 암호화합니다.',
    'DES Decrypt': 'DES 알고리즘으로 암호화된 데이터를 복호화합니다.',
    'DES Encrypt': 'DES 알고리즘으로 데이터를 암호화합니다.',
    'Triple DES Decrypt': '3DES(Triple DES) 암호화 데이터를 복호화합니다.',
    'RSA Decrypt': 'RSA 개인키를 사용해 암호문을 복호화합니다.',
    'RSA Encrypt': 'RSA 공개키를 사용해 데이터를 암호화합니다.',
    'JWT Decode': 'JSON Web Token(JWT)의 Header와 Payload 클레임을 서명 검증 없이 디코딩하여 JSON으로 확인합니다.',
    'JWT Sign': '비밀키 또는 개인키로 JSON 페이로드에 서명하여 JWT 토큰을 생성합니다.',
    'JWT Verify': 'JWT 토큰의 서명 유효성을 검증하고 디코딩된 페이로드를 반환합니다.',
    'MD5': '입력 데이터의 128비트 MD5 해시 다이제스트를 계산합니다.',
    'SHA1': '입력 데이터의 160비트 SHA-1 해시값을 계산합니다.',
    'SHA2': 'SHA-2 계열(SHA-256, SHA-384, SHA-512) 보안 해시값을 계산합니다.',
    'SHA3': 'SHA-3(Keccak 기반) 해시값을 계산합니다.',
    'HMAC': '지정한 키와 해시 함수(SHA-256 등)를 결합하여 메시지 인증 코드(HMAC)를 생성합니다.',
    'BCrypt': '비밀번호 해싱용 BCrypt 해시를 생성합니다.',
    'CRC-32': '데이터 무결성 확인용 32비트 CRC 체크섬을 계산합니다.',
    'Entropy': '데이터의 섀넌 엔트로피(무작위성/압축·암호화 여부 추정 지표, 0~8)를 분석합니다.',
    'Fork': '입력 데이터를 구분자(줄바꿈 등)로 쪼개어 아래 연산들을 각 조각마다 병렬/개별 실행합니다.',
    'Merge': 'Fork로 나뉘어 처리된 각 분기 결과를 다시 하나로 합칩니다.',
    'Subsection': '정규식에 매칭되는 부분 문자열에만 이후 연산들을 선택적으로 적용합니다.',
    'Register': '정규식 캡처 그룹 값을 변수($R0, $R1 등)로 저장해 다음 연산의 인자로 재사용합니다.',
    'Jump': '레시피 내 지정한 라벨 위치로 실행 순서를 이동합니다.',
    'Conditional Jump': '정규식 일치 여부에 따라 지정한 라벨 위치로 조건부 분기합니다.',
    'Label': 'Jump / Conditional Jump 연산이 이동할 목표 지점 이름을 정의합니다.',
    'Comment': '레시피 실행에는 영향을 주지 않는 설명 주석 블록을 추가합니다.',
    'Magic': '입력 데이터의 인코딩·압축·포맷 패턴을 자동으로 추론하여 복원 가능한 후보 결과를 찾아줍니다.',
    'Extract IP addresses': '텍스트/로그 속에서 IPv4 및 IPv6 주소만 자동으로 모두 추출합니다.',
    'Extract URLs': '본문 데이터에서 웹 주소(http/https/ftp 등 URL) 목록만 추출합니다.',
    'Extract email addresses': '텍스트 속에서 이메일 주소 패턴을 모두 찾아 추출합니다.',
    'Extract domains': '본문에서 도메인 이름(호스트명)만 추출합니다.',
    'Extract MAC addresses': '네트워크 장비의 MAC 주소 패턴을 추출합니다.',
    'Extract dates': '텍스트 내에 포함된 다양한 날짜 표기 문자열을 추출합니다.',
    'From UNIX Timestamp': '유닉스 타임스탬프(초/밀리초/나노초 숫자)를 사람이 읽기 쉬운 날짜·시간으로 변환합니다.',
    'To UNIX Timestamp': '날짜·시간 문자열을 유닉스 타임스탬프 숫자로 변환합니다.',
    'Parse DateTime': '지정한 포맷의 날짜·시간 문자열을 분석하고 표준 형식으로 변환합니다.',
    'Translate DateTime Format': '날짜·시간 문자열을 원하는 출력 포맷(예: YYYY-MM-DD HH:mm:ss)으로 재변환합니다.',
    'Escape Unicode Characters': '유니코드(한글·이모지 등) 문자를 유니코드 이스케이프(\\\\u1234 형태) 시퀀스로 변환합니다.',
    'Unescape Unicode Characters': '유니코드 이스케이프(\\\\u1234 형태) 문자열을 실제 한글·문자로 복원합니다.',
    'Decode text': '지정한 문자 인코딩(EUC-KR, CP949, UTF-16LE, ISO-8859-1 등) 바이트를 UTF-8 텍스트로 디코딩합니다.',
    'Encode text': '텍스트를 지정한 문자셋(EUC-KR, UTF-16 등) 바이트로 인코딩합니다.',
    'Find / Replace': '단순 문자열 또는 정규표현식을 찾아 원하는 문자열로 일괄 치환합니다.',
    'Split': '지정한 구분자 기준으로 문자열을 분리하고 원하는 구분자로 재결합합니다.',
    'Head': '줄(Line) 또는 바이트 기준으로 앞부분 N개 항목만 잘라냅니다.',
    'Tail': '줄(Line) 또는 바이트 기준으로 뒷부분 N개 항목만 추출합니다.',
    'Sort': '줄 단위로 알파벳순·숫자순·길이순·IP순 정렬을 수행합니다.',
    'Unique': '중복된 줄이나 항목을 제거하여 고유한 값만 남깁니다.',
    'Count occurrences': '특정 문자열이나 정규식 패턴이 입력 데이터에 몇 번 등장하는지 개수를 셉니다.',
    'Diff': '두 텍스트 블록 사이의 추가·삭제·변경된 차이점(Diff)을 비교해 보여줍니다.',
    'Reverse': '문자 단위, 바이트 단위 또는 줄 단위로 순서를 역순으로 뒤집습니다.',
    'To Upper case': '영문자를 모두 대문자(UPPER CASE)로 변환합니다.',
    'To Lower case': '영문자를 모두 소문자(lower case)로 변환합니다.',
    'Remove whitespace': '공백, 탭, 줄바꿈 등 불필요한 공백 문자를 선택적으로 제거합니다.',
    'Remove null bytes': '바이너리/유니코드 문자열 사이에 끼어 있는 Null 바이트(0x00)를 제거합니다.',
    'Pad lines': '각 줄의 앞 또는 뒤에 지정한 문자를 채워 길이를 맞춥니다.',
    'XOR': '지정한 키(Hex/UTF8 등)와 입력 데이터를 바이트 단위로 XOR 연산합니다.',
    'XOR Brute Force': '가능한 모든 1~2바이트 키로 XOR를 시도하여 평문 가능성이 높은 결과를 탐색합니다.',
    'ADD': '각 바이트에 지정한 값을 더합니다(모듈러 연산).',
    'SUB': '각 바이트에서 지정한 값을 뺍니다.',
    'AND': '각 바이트에 비트 논리곱(AND) 마스크를 적용합니다.',
    'OR': '각 바이트에 비트 논리합(OR)을 적용합니다.',
    'NOT': '모든 비트를 반전(1의 보수, NOT)시킵니다.',
    'ROT13': '영문 알파벳을 13글자씩 회전 치환하는 ROT13 인코딩/디코딩을 수행합니다.',
    'ROT47': '출력 가능한 ASCII 문자를 47칸 회전 치환합니다.',
    'From Binary': '0과 1로 된 이진수(Binary) 문자열을 원본 바이트/텍스트로 변환합니다.',
    'To Binary': '입력 데이터를 0과 1로 구성된 이진수(Binary) 문자열로 변환합니다.',
    'From Decimal': '10진수 바이트 값 목록을 원본 데이터로 복원합니다.',
    'To Decimal': '입력 데이터의 각 바이트를 10진수 숫자 목록으로 변환합니다.',
    'From Octal': '8진수(Octal) 문자열을 원본 데이터로 변환합니다.',
    'To Octal': '입력 데이터를 8진수(Octal) 문자열로 변환합니다.',
    'From Charcode': '유니코드/ASCII 문자 코드값 목록을 실제 문자열로 복원합니다.',
    'To Charcode': '각 문자를 유니코드/ASCII 코드 번호로 변환합니다.',
    'From HTML Entity': '&amp;lt;, &amp;#xAC00; 같은 HTML 엔티티를 실제 문자로 복원합니다.',
    'To HTML Entity': '특수문자를 안전한 HTML 엔티티(&amp;amp;, &amp;lt; 등)로 변환합니다.',
    'Strip HTML tags': 'HTML 문서에서 태그를 모두 제거하고 순수 본문 텍스트만 추출합니다.',
    'XML Beautify': 'XML 문서를 계층 구조에 맞게 들여쓰기하여 정렬합니다.',
    'XML Minify': 'XML 문서의 불필요한 공백과 줄바꿈을 제거합니다.',
    'SQL Beautify': '복잡한 SQL 쿼리문을 절(SELECT/FROM/WHERE 등) 단위로 보기 좋게 정렬합니다.',
    'JavaScript Beautify': '압축/난독화된 JavaScript 코드를 읽기 좋게 들여쓰기 정렬합니다.',
    'CSS Beautify': 'CSS 스타일시트 코드를 보기 좋게 정렬합니다.',
    'Generic Code Beautify': 'C/Java/C# 등 중괄호 기반 소스 코드를 자동 들여쓰기로 정렬합니다.',
    'CSV to JSON': '표 형태의 CSV 데이터를 JSON 배열/객체 구조로 변환합니다.',
    'JSON to CSV': 'JSON 배열 데이터를 엑셀에서 열 수 있는 CSV 표 포맷으로 변환합니다.',
    'YAML to JSON': 'YAML 설정 파일을 JSON 포맷으로 변환합니다.',
    'JSON to YAML': 'JSON 데이터를 가독성 높은 YAML 포맷으로 변환합니다.',
    'Strings': '바이너리 실행 파일이나 덤프에서 사람이 읽을 수 있는 ASCII/유니코드 문자열만 추출합니다.',
    'Detect File Type': '매직 바이트(파일 시그니처 헤더)를 분석하여 실제 파일 확장자와 포맷을 판별합니다.',
    'Scan for Embedded Files': '파일 내부에 숨겨지거나 연결된 다른 파일 시그니처를 탐지합니다.',
    'Extract Files': '바이너리 내부에서 탐지된 내장 파일들을 분리해 추출합니다.',
    'Render Image': '바이너리/Base64/Hex 이미지 데이터를 화면에서 바로 시각적 이미지로 렌더링해 보여줍니다.',
    'Extract EXIF': '사진(JPEG/TIFF) 메타데이터에서 촬영 기기, 날짜, GPS 위치 등 EXIF 정보를 추출합니다.',
    'Remove EXIF': '이미지 파일에서 개인정보가 될 수 있는 EXIF 메타데이터를 제거합니다.',
    'Parse URI': '복잡한 URL/URI를 프로토콜, 호스트, 경로, 쿼리 파라미터별로 분해해 표로 보여줍니다.',
    'Parse User Agent': '브라우저 User-Agent 문자열에서 OS, 브라우저 종류·버전, 기기 정보를 분석합니다.',
    'Parse X.509 certificate': 'PEM/DER 형식의 SSL/TLS X.509 인증서 내용을 발급자·주체·유효기간·공개키별로 파싱합니다.',
    'Parse IPv6 address': '축약된 IPv6 주소를 전체 표기 및 네트워크 속성별로 분석합니다.',
    'Parse IP range': 'CIDR(예: 10.0.0.0/24) 또는 IP 대역의 시작·끝 주소와 호스트 수를 계산합니다.',
    'Defang URL': '악성/피싱 URL을 실수로 클릭하지 못하도록 hxxps://, [.] 형태로 무해화합니다.',
    'Fang URL': 'hxxps://, [.] 등으로 무해화된 URL을 다시 원래 클릭 가능한 URL로 복원합니다.'
  };

  // Synthesizes a clean Korean description for any remaining operation out of the 506!
  function buildKoreanOpPopover(opName, rawDescHtml) {
    var ko = OP_KO_DESC[opName];
    if (!ko) {
      if (/^From\s+(.+)/i.test(opName)) {
        ko = RegExp.$1 + ' 인코딩/포맷 데이터를 원본 바이트 또는 텍스트로 디코딩(복원)합니다.';
      } else if (/^To\s+(.+)/i.test(opName)) {
        ko = '입력 데이터를 ' + RegExp.$1 + ' 인코딩/포맷으로 변환합니다.';
      } else if (/^Parse\s+(.+)/i.test(opName)) {
        ko = RegExp.$1 + ' 구조나 헤더를 분석하여 세부 필드를 보기 쉽게 출력합니다.';
      } else if (/^Extract\s+(.+)/i.test(opName)) {
        ko = '입력 데이터에서 ' + RegExp.$1 + ' 항목만 찾아 추출합니다.';
      } else if (/(.+)\s+Decrypt$/i.test(opName)) {
        ko = RegExp.$1 + ' 알고리즘으로 암호화된 데이터를 복호화합니다.';
      } else if (/(.+)\s+Encrypt$/i.test(opName)) {
        ko = RegExp.$1 + ' 알고리즘을 사용해 입력 데이터를 암호화합니다.';
      } else if (/(.+)\s+Decode$/i.test(opName)) {
        ko = RegExp.$1 + ' 형식의 데이터를 디코딩하여 원본 내용을 복원합니다.';
      } else if (/(.+)\s+Encode$/i.test(opName)) {
        ko = '입력 데이터를 ' + RegExp.$1 + ' 형식으로 인코딩합니다.';
      } else if (/Beautify$/i.test(opName)) {
        ko = opName.replace(/\s*Beautify$/i, '') + ' 코드를 들여쓰기와 줄바꿈으로 읽기 좋게 정렬합니다.';
      } else if (/Minify$/i.test(opName)) {
        ko = opName.replace(/\s*Minify$/i, '') + ' 데이터의 공백·줄바꿈을 제거해 최소 크기로 압축합니다.';
      } else if (/Decompress|Inflate|Unpack/i.test(opName)) {
        ko = opName + ' 압축 데이터를 해제하여 원본 데이터를 복원합니다.';
      } else if (/Compress|Deflate|Pack/i.test(opName)) {
        ko = '입력 데이터를 ' + opName + ' 방식으로 압축합니다.';
      } else {
        var plain = String(rawDescHtml || '').replace(/<hr[\s\S]*$/i, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
        var ioMeta = window.app && window.app.operations && window.app.operations[opName];
        var ioHint = ioMeta ? (' (' + (ioMeta.inputType || '입력') + ' → ' + (ioMeta.outputType || '출력') + ')') : '';
        ko = '<b>' + opName + '</b> 연산을 수행합니다' + ioHint + '.' + (plain ? '<br><span style="font-size:11.5px;opacity:0.86">' + plain.slice(0, 180) + (plain.length > 180 ? '…' : '') + '</span>' : '');
      }
    }

    // Preserve useful <code> example snippet from CyberChef's original description if present!
    var exMatch = String(rawDescHtml || '').match(/(?:e\.g\.|Example)[\s\S]*?(?=<hr|$)/i);
    var exHtml = '';
    if (exMatch) {
      exHtml = '<div class="tb-op-ko-ex">' + exMatch[0].replace(/^e\.g\./i, '예시:') + '</div>';
    }
    return '<div class="tb-op-ko-desc">' + ko + '</div>' + exHtml;
  }

  var CATEGORY_THEME_MAP = {
    'Data format': { slug: 'format', badge: '데이터 포맷' },
    'Encryption / Encoding': { slug: 'crypto', badge: '암호·인코딩' },
    'Public Key': { slug: 'crypto', badge: '공개키·인증서' },
    'Hashing': { slug: 'hash', badge: '해시·체크섬' },
    'Arithmetic / Logic': { slug: 'hash', badge: '산술·비트' },
    'Extractors': { slug: 'extract', badge: '패턴 추출' },
    'Forensics': { slug: 'extract', badge: '파일·포렌식' },
    'Code tidy': { slug: 'tidy', badge: '코드·서식' },
    'Utils': { slug: 'tidy', badge: '텍스트 정리' },
    'Language': { slug: 'tidy', badge: '문자·다국어' },
    'Date / Time': { slug: 'time', badge: '날짜·시간' },
    'Compression': { slug: 'compress', badge: '압축·아카이브' },
    'Networking': { slug: 'crypto', badge: '네트워크·주소' },
    'Multimedia': { slug: 'compress', badge: '미디어' },
    'Flow control': { slug: 'flow', badge: '흐름 제어' },
    'Other': { slug: 'flow', badge: '기타 도구' }
  };

  var CATEGORY_PRIORITY_ORDER = [
    'Flow control',
    'Date / Time',
    'Hashing',
    'Compression',
    'Extractors',
    'Encryption / Encoding',
    'Public Key',
    'Networking',
    'Code tidy',
    'Forensics',
    'Multimedia',
    'Language',
    'Arithmetic / Logic',
    'Utils',
    'Data format',
    'Other'
  ];

  var opCategoryLookup = null;
  function getOpCategoryMeta(opName) {
    if (opName === 'Magic') return { slug: 'flow', badge: '자동 추론' };
    if (!opCategoryLookup && window.app && Array.isArray(window.app.categories)) {
      opCategoryLookup = {};
      var catByName = {};
      window.app.categories.forEach(function (cat) {
        if (cat && cat.name && Array.isArray(cat.ops)) {
          catByName[cat.name] = cat.ops;
        }
      });
      CATEGORY_PRIORITY_ORDER.forEach(function (catName) {
        var ops = catByName[catName];
        var theme = CATEGORY_THEME_MAP[catName];
        if (!ops || !theme) return;
        ops.forEach(function (op) {
          if (!opCategoryLookup[op]) opCategoryLookup[op] = theme;
        });
      });
      window.app.categories.forEach(function (cat) {
        if (!cat || cat.name === 'Favourites' || !Array.isArray(cat.ops)) return;
        var theme = CATEGORY_THEME_MAP[cat.name];
        if (!theme) return;
        cat.ops.forEach(function (op) {
          if (!opCategoryLookup[op]) opCategoryLookup[op] = theme;
        });
      });
    }
    return (opCategoryLookup && opCategoryLookup[opName]) || { slug: 'format', badge: '기본 연산' };
  }

  function extractLiOpName(li) {
    var titleEl = li.querySelector('.op-title');
    if (titleEl) return titleEl.textContent.trim();
    for (var i = 0; i < li.childNodes.length; i++) {
      if (li.childNodes[i].nodeType === 3 && li.childNodes[i].nodeValue.trim()) {
        return li.childNodes[i].nodeValue.trim();
      }
    }
    return '';
  }

  function localizeOperationTooltips(root) {
    // 1. Update app.operations master dictionary once so newly rendered search/recipe items inherit Korean tooltips!
    if (window.app && window.app.operations && !window.app.__tbKoOpsApplied) {
      window.app.__tbKoOpsApplied = true;
      Object.keys(window.app.operations).forEach(function (opName) {
        var op = window.app.operations[opName];
        if (op && typeof op.description === 'string') {
          op.description = buildKoreanOpPopover(opName, op.description);
        }
      });
    }
    // 2. Update any already-mounted <li class="operation"> elements while keeping their English text untouched + tag category color!
    var scope = root || document;
    var items = scope.querySelectorAll('li.operation');
    items.forEach(function (li) {
      var opName = extractLiOpName(li);
      if (!opName) return;
      if (!li.dataset.tbCat) {
        li.dataset.tbCat = getOpCategoryMeta(opName).slug;
      }
      if (li.dataset.tbKoTip === '1') return;
      var orig = li.getAttribute('data-content') || '';
      var koHtml = (window.app && window.app.operations && window.app.operations[opName] && window.app.operations[opName].description)
        || buildKoreanOpPopover(opName, orig);
      li.setAttribute('data-content', koHtml);
      li.dataset.tbKoTip = '1';
      try {
        if (window.jQuery) {
          var pop = window.jQuery(li).data('bs.popover');
          if (pop && pop.config) pop.config.content = koHtml;
        }
      } catch (e) {}
    });
  }

  function localizeCategories() {
    var links = document.querySelectorAll('#categories a[data-toggle="collapse"], #categories .card-header a, #categories a');
    links.forEach(function (a) {
      for (var i = 0; i < a.childNodes.length; i++) {
        var node = a.childNodes[i];
        if (node.nodeType === 3) {
          var raw = node.nodeValue.trim();
          if (CATEGORY_KO[raw]) {
            node.nodeValue = CATEGORY_KO[raw] + ' ';
            break;
          }
        }
      }
    });
  }

  function localizeStudioChrome() {
    if (isHeadlessRunner) return;
    // Pane titles
    var opTitle = document.querySelector('#operations > .title');
    if (opTitle && opTitle.firstChild && opTitle.firstChild.nodeType === 3) {
      opTitle.firstChild.nodeValue = '연산 카탈로그 ';
    }
    var recTitle = document.querySelector('#recipe > .title');
    if (recTitle && recTitle.firstChild && recTitle.firstChild.nodeType === 3) {
      recTitle.firstChild.nodeValue = '레시피 파이프라인 ';
    }
    var inLabel = document.querySelector('label[for="input-text"]');
    if (inLabel) inLabel.textContent = '입력 데이터 (Input)';
    var outLabel = document.querySelector('label[for="output-text"]');
    if (outLabel) outLabel.textContent = '변환 결과 (Output)';

    // Buttons & controls
    var stepBtn = document.getElementById('step');
    if (stepBtn) {
      stepBtn.textContent = '단계 실행';
      stepBtn.title = '연산을 한 단계씩 실행합니다';
    }
    var bakeBtn = document.getElementById('bake');
    function syncBakeLabel() {
      var sp = document.querySelector('#bake span');
      if (!sp) return;
      var raw = sp.textContent.trim();
      if (raw === 'Bake!') sp.textContent = '변환 실행';
      else if (raw === 'Cancel') sp.textContent = '실행 중지';
      else if (raw === 'Loading...') sp.textContent = '로딩 중…';
    }
    syncBakeLabel();
    if (bakeBtn && window.MutationObserver && !bakeBtn.dataset.tbObserved) {
      bakeBtn.dataset.tbObserved = '1';
      new MutationObserver(syncBakeLabel).observe(bakeBtn, { childList: true, subtree: true, characterData: true });
      bakeBtn.addEventListener('click', function (ev) {
        if (!window.app || !window.app.manager) return;
        var sp = bakeBtn.querySelector('span');
        var label = sp ? sp.textContent.trim() : '';
        if (label === '변환 실행') {
          ev.stopImmediatePropagation();
          window.app.manager.input.bakeAll();
        } else if (label === '실행 중지') {
          ev.stopImmediatePropagation();
          window.app.manager.worker.cancelBake(false, true);
        }
      }, true);
    }
    var autoLabel = document.getElementById('auto-bake-label');
    if (autoLabel) {
      Array.from(autoLabel.childNodes).forEach(function (n) {
        if (n.nodeType === 3 && n.nodeValue.includes('Auto Bake')) {
          n.nodeValue = '자동 실행';
        }
      });
    }

    // Tooltips on action icons
    var tips = {
      'edit-favourites': '즐겨찾기 연산 편집',
      'save': '레시피 포맷 확인 / 로컬 저장',
      'load': '레시피 불러오기',
      'clr-recipe': '레시피 파이프라인 비우기',
      'hide-icon': '모든 연산 옵션 접기/펼치기',
      'btn-new-tab': '새 입력 탭 추가',
      'btn-open-file': '내 PC 파일 불러오기 (서버 미전송)',
      'btn-open-folder': '내 PC 폴더 불러오기',
      'clr-io': '입력/출력 내용 모두 지우기',
      'reset-layout': '화면 분할 크기 초기화',
      'save-all-to-file': '모든 탭 결과를 ZIP으로 다운로드',
      'save-to-file': '변환 결과를 파일로 다운로드',
      'copy-output': '변환 결과 클립보드 복사',
      'switch': '변환 결과를 입력창으로 가져오기',
      'maximise-output': '변환 결과창 최대화 / 원래대로',
      'magic': '자동 포맷 감지 추천 (Magic)! 클릭 시 추천 연산 추가',
      'stale-indicator': '입력값 또는 레시피가 변경되었습니다. 변환 실행을 눌러 갱신하세요.'
    };
    Object.keys(tips).forEach(function (id) {
      var el = document.getElementById(id);
      if (el) {
        el.setAttribute('title', tips[id]);
        el.setAttribute('data-original-title', tips[id]);
      }
    });

    // Localize built-in tab menus & CyberChef modals for Korean users
    var textById = {
      'btn-go-to-input-tab': '탭 번호로 이동',
      'btn-find-input-tab': '입력 탭 검색',
      'btn-close-all-tabs': '모든 탭 닫기',
      'btn-go-to-output-tab': '탭 번호로 이동',
      'btn-find-output-tab': '출력 탭 검색',
      'save-button': '브라우저에 저장',
      'load-button': '불러오기',
      'load-delete-button': '저장본 삭제',
      'reset-options': '기본 설정으로 복원',
      'reset-favourites': '기본 즐겨찾기로 초기화',
      'save-favourites': '저장',
      'confirm-yes': '예',
      'confirm-no': '아니오',
      'input-filter-refresh': '새로고침',
      'output-filter-refresh': '새로고침',
      'help-ok': '확인'
    };
    Object.keys(textById).forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.textContent = textById[id];
    });

    var modalTitles = {
      '#save-modal .modal-title': '레시피 코드 확인 및 브라우저 저장',
      '#load-modal .modal-title': '레시피 불러오기',
      '#options-modal .modal-title': '작업대 환경설정',
      '#favourites-modal .modal-title': '즐겨찾기 연산 편집',
      '#input-tab-modal .modal-title': '입력 탭 검색',
      '#output-tab-modal .modal-title': '출력 탭 검색',
      'label[for="save-name"]': '레시피 저장 이름',
      'label[for="load-name"]': '브라우저에 저장된 레시피 선택',
      'label[for="load-text"]': '레시피 정의 붙여넣기 (Chef format / JSON)'
    };
    Object.keys(modalTitles).forEach(function (sel) {
      var el = document.querySelector(sel);
      if (el) el.textContent = modalTitles[sel];
    });
    document.querySelectorAll('.modal-footer button[data-dismiss="modal"]').forEach(function (btn) {
      var t = btn.textContent.trim();
      if (t === 'Cancel') btn.textContent = '취소';
      else if (t === 'Close' || t === 'Done') btn.textContent = '닫기';
      else if (t === 'Ok') btn.textContent = '확인';
    });

    // Search placeholder + Quick Korean Filter Chips + Korean keyword alias
    var search = document.getElementById('search');
    if (search && !document.getElementById('tb-cc-quickchips')) {
      search.placeholder = '연산 검색 (예: 한글, 치환, 비교, 이메일, Base64, JSON)…';
      search.addEventListener('input', function () {
        var val = search.value.trim();
        for (var i = 0; i < KO_SEARCH_MAP.length; i++) {
          if (val === KO_SEARCH_MAP[i][0]) {
            search.value = KO_SEARCH_MAP[i][1];
            search.dispatchEvent(new Event('search'));
            break;
          }
        }
      });

      var bar = document.createElement('div');
      bar.id = 'tb-cc-quickchips';
      bar.className = 'tb-cc-quickchips';
      var presets = [
        ['Base64', 'Base64'],
        ['JSON 정렬', 'JSON Beautify'],
        ['한글·유니코드', 'Unescape Unicode'],
        ['치환·마스킹', 'Find / Replace'],
        ['비교(Diff)', 'Diff'],
        ['정규식', 'Regular expression'],
        ['URL 디코드', 'URL Decode'],
        ['CSV↔JSON', 'CSV'],
        ['날짜·시간', 'DateTime']
      ];
      presets.forEach(function (pair) {
        var chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'tb-cc-chip';
        chip.textContent = pair[0];
        chip.addEventListener('click', function () {
          search.value = pair[1];
          search.dispatchEvent(new Event('search'));
          search.focus();
        });
        bar.appendChild(chip);
      });
      search.insertAdjacentElement('afterend', bar);
    }

    localizeCategories();
  }

  function applyTheme(theme) {
    var ccTheme = theme === 'dark' ? 'dark' : 'classic';
    try {
      if (window.app && window.app.manager && window.app.manager.options) {
        window.app.manager.options.changeTheme(ccTheme);
      } else {
        document.documentElement.className = ccTheme;
      }
    } catch (e) {}
  }

  var initTheme = params.get('theme');
  if (initTheme) applyTheme(initTheme);

  function isAppReady() {
    return Boolean(
      window.app &&
      window.app.appLoaded &&
      window.app.workerLoaded &&
      window.app.manager &&
      window.app.manager.background &&
      window.app.manager.background.chefWorker
    );
  }

  function waitReady(cb, tries) {
    tries = tries || 0;
    if (isAppReady()) return cb();
    if (tries > 250) return;
    setTimeout(function () { waitReady(cb, tries + 1); }, 100);
  }

  function arrayBufferToBase64(buffer) {
    var bytes = new Uint8Array(buffer);
    var binary = '';
    var chunk = 0x8000;
    for (var i = 0; i < bytes.length; i += chunk) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    return window.btoa(binary);
  }

  function normalizeDish(dish) {
    if (!dish) return { text: '', byteLength: 0, bytesBase64: '' };
    var val = dish.value;
    if (val instanceof ArrayBuffer) {
      var u8 = new Uint8Array(val);
      var txt = new TextDecoder('utf-8', { fatal: false }).decode(u8);
      return { text: txt, byteLength: u8.byteLength, bytesBase64: arrayBufferToBase64(val) };
    }
    if (Array.isArray(val) && dish.type === 0) {
      var arr = new Uint8Array(val);
      var decoded = new TextDecoder('utf-8', { fatal: false }).decode(arr);
      return { text: decoded, byteLength: arr.byteLength, bytesBase64: arrayBufferToBase64(arr.buffer) };
    }
    if (val !== null && typeof val === 'object') {
      var jsonStr = JSON.stringify(val, null, 2);
      return { text: jsonStr, byteLength: new Blob([jsonStr]).size, bytesBase64: '' };
    }
    var str = String(val ?? '');
    return { text: str, byteLength: new Blob([str]).size, bytesBase64: '' };
  }

  window.__cyberchefToolBox = {
    isReady: isAppReady,
    getRecipeOnly: function () {
      if (!isAppReady()) return [];
      return JSON.parse(JSON.stringify(window.app.getRecipeConfig() || []));
    },
    setRecipeOnly: function (recipeConfig) {
      waitReady(function () {
        window.app.setRecipeConfig(Array.isArray(recipeConfig) ? recipeConfig : []);
        window.dispatchEvent(window.app.manager.statechange);
        if (window.app.autoBake_) {
          window.app.autoBake();
        }
      });
    },
    setInput: function (inputText) {
      waitReady(function () {
        var val = String(inputText ?? '');
        try {
          if (window.app.manager && window.app.manager.input && typeof window.app.manager.input.setInput === 'function') {
            window.app.manager.input.setInput(val, false);
          } else if (typeof window.app.setInput === 'function') {
            window.app.setInput(val);
            window.dispatchEvent(window.app.manager.statechange);
          }
        } catch (err) {
          console.warn('[CyberChef Bridge] setInput failed:', err);
        }
        setTimeout(function () {
          try {
            if (!window.app.autoBake_ && window.app.manager && window.app.manager.input && typeof window.app.manager.input.bakeAll === 'function') {
              window.app.manager.input.bakeAll();
            }
          } catch (e) {}
        }, 90);
      });
    },
    loadSample: function (recipeConfig, inputText) {
      waitReady(function () {
        window.app.setRecipeConfig(Array.isArray(recipeConfig) ? recipeConfig : []);
        var val = String(inputText ?? '');
        try {
          if (window.app.manager && window.app.manager.input && typeof window.app.manager.input.setInput === 'function') {
            window.app.manager.input.setInput(val, false);
          } else if (typeof window.app.setInput === 'function') {
            window.app.setInput(val);
          }
        } catch (err) {
          console.warn('[CyberChef Bridge] loadSample setInput failed:', err);
        }
        window.dispatchEvent(window.app.manager.statechange);
        setTimeout(function () {
          try {
            if (window.app.manager && window.app.manager.input && typeof window.app.manager.input.bakeAll === 'function') {
              window.app.manager.input.bakeAll();
            }
          } catch (e) {}
        }, 110);
      });
    },
    setTheme: applyTheme,
    bakeInBrowser: function (recipeConfig, inputData) {
      return new Promise(function (resolve, reject) {
        waitReady(function () {
          try {
            var started = performance.now();
            window.app.manager.background.bake(
              inputData,
              Array.isArray(recipeConfig) ? recipeConfig : [],
              {},
              0,
              false,
              function (response) {
                if (!response) {
                  reject(new Error('CyberChef 실행 응답이 비어 있습니다.'));
                  return;
                }
                if (response.error) {
                  var msg = typeof response.error === 'string'
                    ? response.error
                    : (response.error.displayStr || response.error.message || JSON.stringify(response.error));
                  reject(new Error(msg));
                  return;
                }
                var norm = normalizeDish(response.dish);
                resolve({
                  output: norm.text,
                  byteLength: norm.byteLength,
                  bytesBase64: norm.bytesBase64,
                  durationMs: Math.round(response.duration || (performance.now() - started)),
                });
              }
            );
          } catch (err) {
            reject(err);
          }
        });
      });
    }
  };

  window.addEventListener('message', function (ev) {
    if (ev.origin !== window.location.origin || !ev.data) return;
    if (ev.data.type === 'toolbox:theme') applyTheme(ev.data.theme);
    if (ev.data.type === 'toolbox:set-recipe') window.__cyberchefToolBox.setRecipeOnly(ev.data.recipe);
    if (ev.data.type === 'toolbox:set-input') window.__cyberchefToolBox.setInput(ev.data.input);
    if (ev.data.type === 'toolbox:load-sample') window.__cyberchefToolBox.loadSample(ev.data.recipe, ev.data.input);
  });

  function localizeOperationIngredients(li) {
    if (!li || !li.querySelector) return;

    // 1. Floating & inline argument labels (does not touch arg-name or .op-title)
    li.querySelectorAll('.ingredients label.bmd-label-floating, .ingredients .form-group > label').forEach(function (lbl) {
      if (lbl.dataset.tbKoLbl === '1') return;
      var raw = lbl.textContent.trim();
      if (ARG_LABEL_KO[raw]) {
        lbl.textContent = ARG_LABEL_KO[raw];
      }
      lbl.dataset.tbKoLbl = '1';
    });

    // 2. Boolean checkbox labels (preserve <input type="checkbox"> and BMD decorator span)
    li.querySelectorAll('.ingredients .boolean-arg .checkbox label').forEach(function (lbl) {
      if (lbl.dataset.tbKoChk === '1') return;
      Array.from(lbl.childNodes).forEach(function (node) {
        if (node.nodeType === 3) {
          var raw = node.nodeValue.trim();
          if (raw && ARG_CHECKBOX_KO[raw]) {
            node.nodeValue = ' ' + ARG_CHECKBOX_KO[raw];
          }
        }
      });
      lbl.dataset.tbKoChk = '1';
    });

    // 3. <select> <option> & <optgroup> labels — lock original English `value` attribute first so engine args stay 100% intact!
    li.querySelectorAll('.ingredients select').forEach(function (sel) {
      Array.from(sel.options).forEach(function (opt) {
        if (opt.dataset.tbKoOpt === '1') return;
        var raw = opt.hasAttribute('value') ? opt.getAttribute('value') : opt.textContent.trim();
        if (!opt.hasAttribute('value')) {
          opt.setAttribute('value', raw);
        }
        if (ARG_OPTION_KO[raw]) {
          opt.textContent = ARG_OPTION_KO[raw];
        }
        opt.dataset.tbKoOpt = '1';
      });
      Array.from(sel.querySelectorAll('optgroup')).forEach(function (og) {
        if (og.dataset.tbKoOg === '1') return;
        var rawOg = og.getAttribute('label') || '';
        if (OPTGROUP_KO[rawOg]) og.setAttribute('label', OPTGROUP_KO[rawOg]);
        og.dataset.tbKoOg = '1';
      });
    });

    // 4. Editable preset dropdown items (e.g. Base64 Alphabet presets; value="..." attribute is already separate)
    li.querySelectorAll('.ingredients .editable-option-menu a.dropdown-item').forEach(function (a) {
      if (a.dataset.tbKoEd === '1') return;
      var raw = a.textContent.trim();
      if (EDITABLE_OPT_KO[raw]) {
        a.textContent = EDITABLE_OPT_KO[raw];
      }
      a.dataset.tbKoEd = '1';
    });
  }

  function groupConsecutiveBooleans(ing) {
    if (!ing || ing.dataset.tbBoolGrouped === '1') return;
    ing.dataset.tbBoolGrouped = '1';
    var children = Array.from(ing.children);
    var run = [];
    function flushRun() {
      if (!run.length) return;
      var wrap = document.createElement('div');
      wrap.className = 'tb-bool-group' + (run.length === 1 ? ' single-bool' : '');
      ing.insertBefore(wrap, run[0]);
      run.forEach(function (el) { wrap.appendChild(el); });
      run = [];
    }
    children.forEach(function (ch) {
      if (ch.classList && ch.classList.contains('boolean-arg')) {
        run.push(ch);
      } else {
        flushRun();
      }
    });
    flushRun();
  }

  function enhanceSingleOperationCard(li) {
    if (!li || !li.querySelector) return;
    var opName = extractLiOpName(li);
    if (opName) {
      var catMeta = getOpCategoryMeta(opName);
      li.dataset.tbCat = catMeta.slug;
      var titleEl = li.querySelector('.op-title');
      if (titleEl && !li.querySelector('.tb-op-cat-pill')) {
        var pill = document.createElement('span');
        pill.className = 'tb-op-cat-pill';
        pill.textContent = catMeta.badge;
        titleEl.insertAdjacentElement('afterend', pill);
      }
    }
    localizeOperationIngredients(li);
    var ingBox = li.querySelector('.ingredients');
    if (ingBox) groupConsecutiveBooleans(ingBox);
    try {
      if (li.isConnected && window.jQuery && window.jQuery.fn && window.jQuery.fn.bootstrapMaterialDesign && !li.dataset.tbBmdInit) {
        li.dataset.tbBmdInit = '1';
        window.jQuery(li).bootstrapMaterialDesign();
      }
      li.querySelectorAll('.ingredients .form-group').forEach(function (fg) {
        var sel = fg.querySelector('select');
        var inp = fg.querySelector('input, textarea');
        if (sel || (inp && inp.value)) {
          fg.classList.add('bmd-form-group', 'is-filled');
        }
      });
    } catch (e) {}
    var iconBox = li.querySelector('.recip-icons');
    if (!iconBox) return;

    // Localize built-in action icons on each recipe card
    var bp = iconBox.querySelector('.breakpoint');
    if (bp) {
      bp.setAttribute('title', '이 연산에서 일시정지 (중단점)');
      bp.setAttribute('data-original-title', '이 연산에서 일시정지 (중단점)');
    }
    var dis = iconBox.querySelector('.disable-icon');
    if (dis) {
      dis.setAttribute('title', '이 연산 건너뛰기 (비활성화)');
      dis.setAttribute('data-original-title', '이 연산 건너뛰기 (비활성화)');
    }
    var hide = iconBox.querySelector('.hide-args-icon');
    if (hide) {
      hide.setAttribute('title', '인자 접기 / 펼치기');
      hide.setAttribute('data-original-title', '인자 접기 / 펼치기');
    }

    // Fix any inline `display: grid` left over from upstream hideArgsClick
    var ing = li.querySelector('.ingredients');
    if (ing && ing.style.display === 'grid') {
      ing.style.display = '';
    }

    // Inject individual per-operation delete button (`✕`) if not already present
    if (!iconBox.querySelector('.tb-remove-op-icon')) {
      var delBtn = document.createElement('i');
      delBtn.className = 'material-icons tb-remove-op-icon';
      delBtn.setAttribute('title', '이 연산 삭제');
      delBtn.setAttribute('data-original-title', '이 연산 삭제');
      delBtn.setAttribute('role', 'button');
      delBtn.setAttribute('tabindex', '0');
      delBtn.setAttribute('aria-label', '이 연산 삭제');
      delBtn.textContent = 'close';

      var handleRemove = function (ev) {
        ev.stopPropagation();
        ev.preventDefault();
        try {
          if (window.jQuery) {
            window.jQuery(li).find('[data-toggle="tooltip"], .tb-remove-op-icon').tooltip('dispose');
            window.jQuery('.tooltip').remove();
          }
        } catch (err) {}
        var parentList = li.parentNode;
        li.remove();
        if (window.app) {
          window.app.progress = 0;
          if (window.app.manager) {
            if (window.app.baking && window.app.manager.worker && typeof window.app.manager.worker.cancelBake === 'function') {
              try { window.app.manager.worker.cancelBake(true, false); } catch (err) {}
            }
            if (window.app.manager.recipe) {
              if (typeof window.app.manager.recipe.opRemove === 'function') {
                window.app.manager.recipe.opRemove(ev);
              } else {
                window.dispatchEvent(window.app.manager.statechange);
              }
            }
          }
        }
        if (parentList && !parentList.querySelector('li.operation')) {
          var globalHide = document.getElementById('hide-icon');
          if (globalHide && globalHide.getAttribute('hide-args') === 'true') {
            globalHide.setAttribute('hide-args', 'false');
          }
        }
      };

      delBtn.addEventListener('click', handleRemove);
      delBtn.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter' || ev.key === ' ') handleRemove(ev);
      });
      iconBox.appendChild(delBtn);
    }
  }

  function enhanceRecipeOperations(root) {
    if (isHeadlessRunner) return;
    var scope = root || document.getElementById('rec-list') || document;
    var cards = scope.querySelectorAll('#rec-list li.operation, li.operation');
    cards.forEach(function (li) {
      if (!li.closest('#rec-list')) return;
      enhanceSingleOperationCard(li);
    });
  }

  function installWaiterPatches() {
    if (!window.app || !window.app.manager || window.app.__tbWaitersPatched) return;
    window.app.__tbWaitersPatched = true;

    // 1. Fix manual Bake / Cancel button click when localized to Korean ('변환 실행' / '실행 중지')
    var controls = window.app.manager.controls;
    if (controls) {
      controls.bakeClick = function () {
        var btnBake = document.getElementById('bake');
        if (!btnBake) return;
        var txt = btnBake.textContent || '';
        if (btnBake.classList.contains('btn-danger') || txt.indexOf('Cancel') >= 0 || txt.indexOf('중지') >= 0) {
          this.manager.worker.cancelBake(false, true);
        } else if (!btnBake.classList.contains('btn-warning')) {
          this.app.manager.input.bakeAll();
        }
      };

      if (typeof controls.calcControlsHeight === 'function') {
        var origCalc = controls.calcControlsHeight.bind(controls);
        controls.calcControlsHeight = function () {
          var cc = document.getElementById('controls-content');
          if (cc) cc.style.transform = 'none';
          origCalc();
        };
      }
    }

    // 2. Prevent RecipeWaiter.adjustWidth & hideArgsClick from breaking button scale or flex layout
    var recipeWaiter = window.app.manager.recipe;
    if (recipeWaiter) {
      if (typeof recipeWaiter.buildRecipeOperation === 'function') {
        var origBuildOp = recipeWaiter.buildRecipeOperation.bind(recipeWaiter);
        recipeWaiter.buildRecipeOperation = function (el) {
          var res = origBuildOp(el);
          if (!isHeadlessRunner) enhanceSingleOperationCard(el);
          return res;
        };
      }
      if (typeof recipeWaiter.adjustWidth === 'function') {
        var origAdjustWidth = recipeWaiter.adjustWidth.bind(recipeWaiter);
        recipeWaiter.adjustWidth = function () {
          origAdjustWidth();
          var cc = document.getElementById('controls-content');
          if (cc) cc.style.transform = 'none';
        };
      }
      if (typeof recipeWaiter.hideArgsClick === 'function') {
        var origHideArgs = recipeWaiter.hideArgsClick.bind(recipeWaiter);
        recipeWaiter.hideArgsClick = function (ev) {
          origHideArgs(ev);
          var icon = ev && ev.target;
          var ing = icon && icon.parentNode && icon.parentNode.previousElementSibling;
          if (ing && ing.style.display === 'grid') {
            ing.style.display = '';
          }
        };
      }
    }

    // 3. Localize built-in worker module loading status messages so users know no external install is needed
    var outWaiter = window.app.manager.output;
    if (outWaiter && typeof outWaiter.updateOutputMessage === 'function') {
      var origUpdateMsg = outWaiter.updateOutputMessage.bind(outWaiter);
      outWaiter.updateOutputMessage = function (msg, inputNum, showSpinner) {
        var translated = String(msg || '');
        var m = translated.match(/^Loading\s+(.+?)\s+module$/i);
        if (m) {
          translated = '내장 ' + m[1] + ' 연산 모듈 불러오는 중…';
        } else if (/^Loading\s+output\s*\d*$/i.test(translated)) {
          translated = '변환 결과 불러오는 중…';
        } else if (/^Loading\s+(.+)\.\.\.$/i.test(translated)) {
          translated = '내장 ' + RegExp.$1 + ' 엔진 준비 중…';
        } else if (/Spinning up Tesseract worker/i.test(translated)) {
          translated = '내장 OCR 엔진 초기화 중…';
        } else if (/^Baking input\s*(\d+)?\.\.\.$/i.test(translated)) {
          translated = '데이터 베이킹(변환) 중…';
        } else if (/Finding text/i.test(translated)) {
          translated = '이미지 텍스트 인식 중…';
        }
        return origUpdateMsg(translated, inputNum, showSpinner);
      };
    }
    var outLoaderMsg = document.querySelector('#output-loader .loading-msg');
    if (outLoaderMsg && window.MutationObserver && !outLoaderMsg.dataset.tbMsgObs) {
      outLoaderMsg.dataset.tbMsgObs = '1';
      new MutationObserver(function () {
        var raw = (outLoaderMsg.textContent || '').trim();
        if (/^Loading\s+output/i.test(raw)) {
          outLoaderMsg.textContent = '변환 결과 준비 중…';
        } else if (/^Baking/i.test(raw)) {
          outLoaderMsg.textContent = '데이터 베이킹(변환) 중…';
        }
      }).observe(outLoaderMsg, { childList: true, characterData: true, subtree: true });
    }
  }

  waitReady(function () {
    installWaiterPatches();
    if (isEmbed) {
      window.app.options.updateUrl = false;
      localizeStudioChrome();
      localizeOperationTooltips(document);
      enhanceRecipeOperations(document);
      if (window.app.adjustComponentSizes) {
        window.app.adjustComponentSizes();
      }
      // Re-localize categories, operation tooltips & per-op delete buttons when lists re-render
      ['categories', 'search-results', 'rec-list'].forEach(function (id) {
        var box = document.getElementById(id);
        if (box && window.MutationObserver) {
          new MutationObserver(function () {
            if (id === 'categories') localizeCategories();
            localizeOperationTooltips(box);
            if (id === 'rec-list') enhanceRecipeOperations(box);
          }).observe(box, { childList: true, subtree: true });
        }
      });
    }
    if (initTheme) applyTheme(initTheme);
    if (window.parent && window.parent !== window) {
      window.parent.postMessage({ type: 'cyberchef:ready' }, window.location.origin);
    }
  });
})();
"""


def _patch_bundled_modules(target_dir: Path) -> None:
    """Fix sub-worker relative URLs, external CDN references, LAN HTTP WebCrypto fallback,
    and bundle Korean OCR language data so all CyberChef modules run 100% locally."""
    modules_dir = target_dir / "modules"
    patched_files: list[Path] = []

    # 1. Fix Generate RSA Key Pair sub-worker URL inside blob: ChefWorker (`modules/Ciphers.js`)
    for js_path in modules_dir.glob("*.js"):
        txt = js_path.read_text(encoding="utf-8")
        orig = txt
        if 'workerScript:"assets/forge/prime.worker.min.js"' in txt:
            txt = txt.replace(
                'workerScript:"assets/forge/prime.worker.min.js"',
                'workerScript:(self.docURL||".")+"/assets/forge/prime.worker.min.js"',
            )
        # 2. Remove external jsdelivr CDN workerPath fallback in OCR.js & enable Korean+English OCR
        if "https://cdn.jsdelivr.net/npm/tesseract.js" in txt:
            txt = re.sub(
                r"workerPath:`https://cdn\.jsdelivr\.net/npm/tesseract\.js@v\$\{[^}]+\}/dist/worker\.min\.js`",
                'workerPath:`${self.docURL||"."}/assets/tesseract/worker.min.js`',
                txt,
            )
            txt = txt.replace('createWorker)("eng",', 'createWorker)("eng+kor",')
        # 3. Allow OpenPGP (`PGP.js`) to fall back cleanly instead of throwing uncaught error on HTTP LAN IP
        if 'if(!t)throw Error("The WebCrypto API is not available");return t' in txt:
            txt = txt.replace(
                'if(!t)throw Error("The WebCrypto API is not available");return t',
                "if(!t)return undefined;return t",
            )
        if txt != orig:
            js_path.write_text(txt, encoding="utf-8")
            # Remove pre-compressed .gz / .br siblings so web servers never serve unpatched precompressed bytes
            for ext in (".gz", ".br"):
                comp = js_path.with_name(js_path.name + ext)
                if comp.exists():
                    comp.unlink()
            patched_files.append(js_path)

    # 4. Bundle Korean Tesseract traineddata (`kor.traineddata.gz`) alongside `eng.traineddata.gz` if available locally
    lang_dir = target_dir / "assets" / "tesseract" / "lang-data"
    kor_gz_dst = lang_dir / "kor.traineddata.gz"
    if lang_dir.exists() and not kor_gz_dst.exists():
        kor_candidates = [
            ROOT / "tool-box" / "public" / "tool-integrations" / "pdf-write" / "tesseract" / "lang" / "kor.traineddata.gz",
            ROOT / "upstreams" / "folio" / "public" / "tesseract" / "lang" / "kor.traineddata.gz",
            ROOT / "tool-box" / "public" / "tool-integrations" / "pdf-write" / "tessdata" / "kor.traineddata.gz",
            ROOT / "upstreams" / "folio" / "public" / "tessdata" / "kor.traineddata",
        ]
        for cand in kor_candidates:
            if cand.exists():
                if cand.name.endswith(".gz"):
                    shutil.copyfile(cand, kor_gz_dst)
                else:
                    kor_gz_dst.write_bytes(gzip.compress(cand.read_bytes(), compresslevel=6))
                print(f"[build_cyberchef] Bundled Korean OCR traineddata: {kor_gz_dst.name}")
                break

    if patched_files:
        print("[build_cyberchef] Patched modules for offline/worker compatibility:", [p.name for p in patched_files])


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = CACHE_DIR / f"CyberChef_{COMMIT_SHA}.zip"
    if not zip_path.exists():
        print(f"[build_cyberchef] Downloading {RELEASE_URL} ...")
        req = urllib.request.Request(RELEASE_URL, headers={"User-Agent": "ToolBox-Builder/1.0"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            zip_path.write_bytes(resp.read())

    zip_sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    print(f"[build_cyberchef] CyberChef_{VERSION}.zip SHA-256: {zip_sha256}")

    if TARGET_DIR.exists():
        shutil.rmtree(TARGET_DIR)
    TARGET_DIR.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(TARGET_DIR)

    _patch_bundled_modules(TARGET_DIR)

    html_candidates = list(TARGET_DIR.glob("CyberChef_*.html"))
    if not html_candidates and (TARGET_DIR / "index.html").exists():
        html_candidates = [TARGET_DIR / "index.html"]
    if not html_candidates:
        raise RuntimeError(f"Could not find CyberChef HTML entry in {TARGET_DIR}")

    (TARGET_DIR / "cyberchef-toolbox-theme.css").write_text(THEME_CSS, encoding="utf-8")
    (TARGET_DIR / "cyberchef-toolbox-bridge.js").write_text(BRIDGE_JS, encoding="utf-8")

    single_dish_html = (
        '<div id="bombe" class="tb-baking-dish" role="img" aria-label="변환 요리 베이킹 중">'
        '<svg viewBox="0 0 88 88" width="82" height="82" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<circle cx="44" cy="44" r="38" stroke="currentColor" stroke-opacity="0.12" stroke-width="3"/>'
        '<circle class="tb-bake-arc" cx="44" cy="44" r="38" stroke="#f59e0b" stroke-width="3" stroke-linecap="round" stroke-dasharray="64 176"/>'
        '<g class="tb-bake-plate">'
        '<circle cx="44" cy="44" r="27" fill="var(--primary-background-colour, #ffffff)" stroke="currentColor" stroke-opacity="0.20" stroke-width="1.8"/>'
        '<circle cx="44" cy="44" r="22.5" stroke="currentColor" stroke-opacity="0.09" stroke-width="1"/>'
        '<circle cx="44" cy="44" r="16.5" fill="#fbbf24" fill-opacity="0.26" stroke="#d97706" stroke-width="2"/>'
        '<circle cx="44" cy="44" r="13" fill="#f59e0b" fill-opacity="0.18"/>'
        '<path d="M33.5 40.5L47.5 54.5M40.5 33.5L54.5 47.5M33.5 47.5L47.5 33.5M40.5 54.5L54.5 40.5" stroke="#d97706" stroke-width="1.5" stroke-linecap="round" stroke-opacity="0.72"/>'
        '<circle cx="44" cy="37.5" r="2" fill="#ef4444" fill-opacity="0.85"/>'
        '<circle cx="49.6" cy="47.2" r="2" fill="#10b981" fill-opacity="0.85"/>'
        '<circle cx="38.4" cy="47.2" r="2" fill="#f59e0b"/>'
        '</g>'
        '</svg>'
        '</div>'
    )
    src_html = html_candidates[0].read_text(encoding="utf-8")
    src_html, bombe_subs = re.subn(r"<object\s+id=bombe\b[\s\S]*?</object>", single_dish_html, src_html, count=1)
    if bombe_subs == 0:
        raise RuntimeError("Failed to replace #bombe loading animation in CyberChef HTML")
    injected = src_html.replace(
        "</head>",
        '<link rel="stylesheet" href="./cyberchef-toolbox-theme.css?v=20261128-ko14" /></head>',
    ).replace(
        "</body>",
        '<script src="./cyberchef-toolbox-bridge.js?v=20261128-ko14"></script></body>',
    )
    (TARGET_DIR / "index.html").write_text(injected, encoding="utf-8")
    for ext in (".gz", ".br"):
        stale_idx = TARGET_DIR / f"index.html{ext}"
        if stale_idx.exists():
            stale_idx.unlink()

    if UPSTREAM_LICENSE.exists():
        shutil.copyfile(UPSTREAM_LICENSE, TARGET_DIR / "LICENSE-CyberChef-Apache-2.0.txt")

    manifest = {
        "upstream": "https://github.com/gchq/CyberChef",
        "version": VERSION,
        "upstream_tag_commit": COMMIT_SHA,
        "release_zip_sha256": zip_sha256,
        "license": "Apache-2.0",
    }
    (TARGET_DIR / "BUILD_MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("[build_cyberchef] Deployed Tool Box themed + Korean localized CyberChef to", TARGET_DIR)


if __name__ == "__main__":
    main()
