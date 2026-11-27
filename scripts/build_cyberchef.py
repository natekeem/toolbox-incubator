"""Download and deploy official GCHQ CyberChef v11.6.0 release bundle into protected Tool Box path,
applying the Tool Box Design System (`cyberchef-toolbox-theme.css`) and Korean UI Localization +
Korean keyword search helper (`cyberchef-toolbox-bridge.js`) without altering CyberChef's core engine.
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

/* Pane headers & typography polish */
.title {
  font-size: 13.5px !important;
  font-weight: 700 !important;
  letter-spacing: -0.2px !important;
  padding: 9px 12px !important;
  border-bottom: 1px solid var(--primary-border-colour) !important;
}

#search {
  border-radius: 8px !important;
  margin: 8px 10px 4px !important;
  width: calc(100% - 20px) !important;
  padding: 7px 11px !important;
  border: 1px solid var(--primary-border-colour) !important;
  background: var(--primary-background-colour) !important;
  font-size: 13px !important;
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

/* Operation items & Recipe cards */
.op-list li.operation {
  border-radius: 7px !important;
  margin: 4px 8px !important;
  padding: 7px 10px !important;
  font-weight: 600 !important;
  font-size: 12.5px !important;
  transition: transform 0.1s, border-color 0.12s !important;
}
.op-list li.operation:hover {
  border-color: #3b82f6 !important;
}

#rec-list li.operation {
  border-radius: 10px !important;
  margin: 8px 10px !important;
  padding: 10px 12px !important;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08) !important;
}

#categories .panel-heading a {
  font-weight: 700 !important;
  font-size: 13px !important;
  padding: 9px 12px !important;
}

/* Bake control bar */
#controls {
  border-top: 1px solid var(--primary-border-colour) !important;
  background: var(--title-background-colour) !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 10px !important;
  padding: 10px 12px !important;
}
#bake {
  border-radius: 9px !important;
  font-weight: 700 !important;
  letter-spacing: -0.2px !important;
  background: linear-gradient(135deg, #2563eb, #4f46e5) !important;
  border: 0 !important;
  box-shadow: 0 3px 10px rgba(37, 99, 235, 0.3) !important;
  white-space: nowrap !important;
}
#step {
  border-radius: 9px !important;
  font-weight: 600 !important;
  white-space: nowrap !important;
  width: auto !important;
  min-width: 78px !important;
  padding: 8px 12px !important;
  line-height: 1.3 !important;
}

.gutter {
  background-color: var(--primary-border-colour) !important;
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
    st.textContent = '#banner { display: none !important; } #workspace-wrapper { height: 100vh !important; top: 0 !important; }';
    document.head.appendChild(st);
  }

  // Korean UI Localization dictionary for CyberChef chrome & categories
  var CATEGORY_KO = {
    'Favourites': '⭐ 즐겨찾기 (Favourites)',
    'Data format': '데이터 포맷 변환 (Data format)',
    'Encryption / Encoding': '암호화 · 인코딩 (Encryption)',
    'Public Key': '공개키 · 인증서 (Public Key)',
    'Arithmetic / Logic': '산술 · 비트 논리 (Logic)',
    'Networking': '네트워크 · 프로토콜 (Network)',
    'Language': '문자셋 · 다국어 (Language)',
    'Utils': '유틸리티 (Utils)',
    'Date / Time': '날짜 · 타임스탬프 (Date/Time)',
    'Extractors': '데이터 추출 · 정규식 (Extractors)',
    'Compression': '압축 · 해제 (Compression)',
    'Hashing': '해시 · 체크섬 (Hashing)',
    'Code tidy': '코드 · JSON 정렬 (Code tidy)',
    'Forensics': '포렌식 · 파일분석 (Forensics)',
    'Multimedia': '이미지 · 미디어 (Multimedia)',
    'Other': '기타 도구 (Other)',
    'Flow control': '흐름 제어 (Flow control)'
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
    ['타임스탬프', 'Timestamp'],
    ['유니코드', 'Unescape Unicode']
  ];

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
      var t = sp.textContent.trim();
      if (t === 'Bake!') sp.textContent = '변환 실행';
      else if (t === 'Cancel') sp.textContent = '실행 중지';
      else if (t === 'Loading...') sp.textContent = '로딩 중…';
    }
    syncBakeLabel();
    if (bakeBtn && window.MutationObserver && !bakeBtn.dataset.tbObserved) {
      bakeBtn.dataset.tbObserved = '1';
      new MutationObserver(syncBakeLabel).observe(bakeBtn, { childList: true, subtree: true, characterData: true });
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
      'save': '레시피 내보내기/저장',
      'load': '레시피 불러오기',
      'clr-recipe': '레시피 비우기',
      'hide-icon': '인자 접기/펼치기',
      'btn-new-tab': '새 입력 탭 추가',
      'btn-open-file': '로컬 파일 불러오기 (서버 미전송)',
      'btn-open-folder': '로컬 폴더 불러오기',
      'clr-io': '입력/출력 모두 비우기',
      'reset-layout': '화면 분할 비율 초기화',
      'save-to-file': '결과를 파일로 다운로드',
      'copy-output': '결과 클립보드 복사',
      'switch': '결과값을 입력창으로 이동'
    };
    Object.keys(tips).forEach(function (id) {
      var el = document.getElementById(id);
      if (el) {
        el.setAttribute('title', tips[id]);
        el.setAttribute('data-original-title', tips[id]);
      }
    });

    // Search placeholder + Quick Korean Filter Chips + Korean keyword alias
    var search = document.getElementById('search');
    if (search && !document.getElementById('tb-cc-quickchips')) {
      search.placeholder = '연산 검색 (예: Base64, JSON, Gunzip, 정규식, 해시)…';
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
        ['Gzip 해제', 'Gunzip'],
        ['URL 디코드', 'URL Decode'],
        ['정규식', 'Regular expression'],
        ['SHA2 해시', 'SHA2'],
        ['Hex 변환', 'Hex'],
        ['날짜 변환', 'UNIX Timestamp']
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
      window.app.options.updateUrl = false;
      localizeStudioChrome();
      // Re-localize categories if favourites reset re-renders #categories
      var catBox = document.getElementById('categories');
      if (catBox && window.MutationObserver) {
        new MutationObserver(function () { localizeCategories(); }).observe(catBox, { childList: true });
      }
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

    (TARGET_DIR / "cyberchef-toolbox-theme.css").write_text(THEME_CSS, encoding="utf-8")
    (TARGET_DIR / "cyberchef-toolbox-bridge.js").write_text(BRIDGE_JS, encoding="utf-8")

    src_html = html_candidates[0].read_text(encoding="utf-8")
    injected = src_html.replace(
        "</head>",
        '<link rel="stylesheet" href="./cyberchef-toolbox-theme.css?v=20261128-ko" /></head>',
    ).replace(
        "</body>",
        '<script src="./cyberchef-toolbox-bridge.js?v=20261128-ko"></script></body>',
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
    print("[build_cyberchef] Deployed Tool Box themed + Korean localized CyberChef to", TARGET_DIR)


if __name__ == "__main__":
    main()
