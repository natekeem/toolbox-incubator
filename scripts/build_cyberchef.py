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

/* Preserve multi-column horizontal flex layout when collapsing/unfolding (^) operation arguments!
   Upstream CyberChef's hideArgsClick sets inline `display: grid` without columns, which stacked args into 1 column. */
#rec-list .ingredients:not([style*="display: none"]) {
  display: flex !important;
  flex-flow: row wrap !important;
  justify-content: flex-start !important;
  column-gap: 14px !important;
  row-gap: 0 !important;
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
  font-size: 17px !important;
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

#categories .panel-heading a {
  font-weight: 700 !important;
  font-size: 13px !important;
  padding: 9px 12px !important;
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
    // 2. Update any already-mounted <li class="operation"> elements while keeping their English text untouched!
    var scope = root || document;
    var items = scope.querySelectorAll('li.operation');
    items.forEach(function (li) {
      if (li.dataset.tbKoTip === '1') return;
      // Extract clean English operation name (first text node in #categories/#search-results, or .op-title in #rec-list)
      var titleEl = li.querySelector('.op-title');
      var opName = titleEl ? titleEl.textContent.trim() : '';
      if (!opName) {
        for (var i = 0; i < li.childNodes.length; i++) {
          if (li.childNodes[i].nodeType === 3 && li.childNodes[i].nodeValue.trim()) {
            opName = li.childNodes[i].nodeValue.trim();
            break;
          }
        }
      }
      if (!opName) return;
      var orig = li.getAttribute('data-content') || '';
      var koHtml = (window.app && window.app.operations && window.app.operations[opName] && window.app.operations[opName].description)
        || buildKoreanOpPopover(opName, orig);
      li.setAttribute('data-content', koHtml);
      li.dataset.tbKoTip = '1';
      // Sync Bootstrap jQuery popover cache if initialized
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

  function enhanceSingleOperationCard(li) {
    if (!li || !li.querySelector) return;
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
        } else if (/^Loading\s+(.+)\.\.\.$/i.test(translated)) {
          translated = '내장 ' + RegExp.$1 + ' 엔진 준비 중…';
        } else if (/Spinning up Tesseract worker/i.test(translated)) {
          translated = '내장 OCR 엔진 초기화 중…';
        } else if (/Finding text/i.test(translated)) {
          translated = '이미지 텍스트 인식 중…';
        }
        return origUpdateMsg(translated, inputNum, showSpinner);
      };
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

    src_html = html_candidates[0].read_text(encoding="utf-8")
    injected = src_html.replace(
        "</head>",
        '<link rel="stylesheet" href="./cyberchef-toolbox-theme.css?v=20261128-ko5" /></head>',
    ).replace(
        "</body>",
        '<script src="./cyberchef-toolbox-bridge.js?v=20261128-ko5"></script></body>',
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
