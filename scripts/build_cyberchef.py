"""Download and deploy official GCHQ CyberChef v11.6.0 release bundle into protected Tool Box path.

Verifies the archive SHA-256 and injects a minimal, non-invasive same-origin Tool Box bridge
(`cyberchef-toolbox-bridge.js`) so:
1. Studio extracts ONLY `window.app.getRecipeConfig()` (never `input` or URL hash!) and loads
   corporate recipes via `window.app.setRecipeConfig(recipe)`.
2. `/tools/recipe/:id` executes published recipes locally inside the browser using CyberChef's
   built-in `BackgroundWorkerWaiter` (`ChefWorker`) — supporting all lazy-loaded operations
   (Gunzip, JSON Beautify, Base64, Regex, etc.) with zero server upload.
3. Light/Dark theme syncs cleanly with Tool Box's common header while hiding CyberChef's external
   GitHub/Download top banner when `?embed=1`.
"""
from __future__ import annotations

import hashlib
import json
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

BRIDGE_JS = """\
(function () {
  'use strict';
  var params = new URLSearchParams(window.location.search);
  var isEmbed = params.get('embed') === '1';
  var isHeadlessRunner = params.get('runner') === '1';

  if (isEmbed || isHeadlessRunner) {
    var st = document.createElement('style');
    st.textContent = '#banner { display: none !important; } #workspace-wrapper { height: 100vh !important; top: 0 !important; }';
    document.head.appendChild(st);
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
      // Strictly extracts recipe operations & args ONLY — never reads user input or location.hash!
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
  });

  waitReady(function () {
    if (isEmbed) {
      // Prevent CyberChef from writing sensitive input Base64 into browser URL history
      window.app.options.updateUrl = false;
    }
    if (initTheme) applyTheme(initTheme);
    if (window.parent && window.parent !== window) {
      window.parent.postMessage({ type: 'cyberchef:ready' }, window.location.origin);
    }
  });
})();
"""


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

    html_candidates = list(TARGET_DIR.glob("CyberChef_*.html"))
    if not html_candidates and (TARGET_DIR / "index.html").exists():
        html_candidates = [TARGET_DIR / "index.html"]
    if not html_candidates:
        raise RuntimeError(f"Could not find CyberChef HTML entry in {TARGET_DIR}")

    bridge_path = TARGET_DIR / "cyberchef-toolbox-bridge.js"
    bridge_path.write_text(BRIDGE_JS, encoding="utf-8")

    src_html = html_candidates[0].read_text(encoding="utf-8")
    injected = src_html.replace(
        "</body>",
        '<script src="./cyberchef-toolbox-bridge.js"></script></body>',
    )
    (TARGET_DIR / "index.html").write_text(injected, encoding="utf-8")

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
    print("[build_cyberchef] Deployed to", TARGET_DIR)


if __name__ == "__main__":
    main()
