# 오픈소스 버전·커밋 고정 및 제3자 라이선스 고지 (`THIRD_PARTY_LICENSES.md`)

기준일: 2026-11-28

---

## 1. 통합 오픈소스 원본 요약

| 사내 도구명 | 공식 업스트림 저장소 | 버전 / 태그 | 고정 Commit SHA | SPDX 라이선스 | 배포 경로 및 격리 구조 |
| --- | --- | --- | --- | --- | --- |
| **PDF Write** | `https://github.com/doktorigi/folio` | `v0.7.0` | `b366581f27953a18b057a15d7c3fb028011e8eb6` | **MIT** | `tool-box/public/tool-integrations/pdf-write/` 정적 자산 (`LICENSE-Folio-MIT.txt` 포함) |
| **PDF Write 한글 폰트** | `https://github.com/google/fonts` (`ofl/notosanskr`) | `v40` (Static TTF) | SHA-256 `cc03e5c6...` (Reg), `b96579ec...` (Bold) | **OFL-1.1** | `tool-box/public/tool-integrations/pdf-write/fonts/` 로컬 정적 서빙 (`LICENSE-NotoSansKR-OFL.txt` 포함) |
| **CyberChef Studio / Runner** | `https://github.com/gchq/CyberChef` | `v11.6.0` | `f464d62c7c943cda9749a765932a7548ba9bfb16` | **Apache-2.0** | `tool-box/public/tool-integrations/cyberchef/` 정적 자산 (`LICENSE-CyberChef-Apache-2.0.txt` 포함) |
| **Floating Drop 엔진** | `https://github.com/schlagmichdoch/PairDrop` | `v1.11.3` | `372814cf19d13dcc77300b23f4ff9f638458bb42` | **GPL-3.0-only** | `services/pairdrop/` 독립 Node 서비스 (`LICENSE`, `MODIFICATIONS.md`, `licenses/*` 보존) |

---

## 2. 도구별 주요 서브디펜던시 및 라이선스 검토

### 2.1 PDF Write (`doktorigi/folio` — MIT)
- `pdf-lib` (`^1.17.1`), `@cantoo/pdf-lib` (`^2.11.1`), `@pdf-lib/fontkit` (`^1.1.1`): MIT
- `pdfjs-dist` (`^6.3.289`): Apache-2.0 (cmaps 및 standard_fonts 로컬 번들링 완료)
- `tesseract.js` (`^7.0.0`) & `@tesseract.js-data/eng`: Apache-2.0 (영문 OCR 로컬 wasm/traineddata 번들링 완료)
- `dejavu-fonts-ttf` (`^2.37.3`): Bitstream Vera / Arev Free License
- `node-forge` (`^1.4.0`): BSD-3-Clause / GPL-2.0 듀얼 라이선스 (BSD-3-Clause 선택 사용)
- `Noto Sans KR` (`Regular`, `Bold`): SIL Open Font License 1.1 — 웹 서브셋 임베딩 및 문서 내 임베딩 배포가 명시적으로 허용됨 (단독 폰트 파일 유상 판매만 금지).

### 2.2 CyberChef (`gchq/CyberChef` — Apache-2.0)
- Crown Copyright 2016–2026, Apache License 2.0.
- 공식 릴리스 아카이브(`CyberChef_f464d62c7c943cda9749a765932a7548ba9bfb16.zip`, SHA-256: `6b6518c620d43776c19bf5cea1fd4a505b018bc829f7e88f7f77be38d64598d9`)를 그대로 사내 보호 경로에 배치하고, `cyberchef-toolbox-bridge.js` 브리지 스크립트만 추가 로드하여 원본 번들을 변조하지 않음.

### 2.3 Floating Drop (`schlagmichdoch/PairDrop` — GPL-3.0-only) ⚠️ 법무 필수 확인
- **중요 발견**: 업스트림 `package.json`의 `"license"` 필드에는 `"ISC"`로 기재되어 있으나, 저장소 루트 `LICENSE` 전문이 **GNU General Public License v3.0**이므로 보수적으로 **GPL-3.0** 의무를 준수해야 함.
- **아키텍처 분리 및 준수 조치**:
  1. 사내 `tool-box`(React) 및 `tool-box-ad`(FastAPI) 코드베이스에 PairDrop 소스를 복사·번들링하지 않고, `services/pairdrop/` 독립 프로세스로 완전 분리함.
  2. 브라우저에서도 `/pairdrop/engine.html` 별도 프레임 경계 안에서만 GPL-3.0 스크립트(`network.js`, `util.js`, `floating-drop-engine.js`)가 실행되며, React UI는 `TransferUIAdapter` 이벤트 인터페이스만 호출함.
  3. 브라우저로 클라이언트 JS(`floating-drop-engine.js`, `network.js`)가 전송되는 행위는 GPL-3.0 제6조의 'conveying'에 해당할 수 있으므로, 사내 사용자에게 `services/pairdrop/` 전체 소스·`LICENSE`·`MODIFICATIONS.md` 열람 경로를 공개(사내 GitLab/포털 오픈소스 고지 링크)하도록 법무·오픈소스 거버넌스 승인을 거쳐 운영 반영할 것.

---

## 3. 외부 네트워크 / CDN / STUN 호출 전수 점검 결과

| 항목 | 원본 기본 동작 | 사내 통합 조치 결과 | 외부 통신 여부 |
| --- | --- | --- | --- |
| Folio 폰트/PDF.js/OCR | `copy-assets.mjs`로 로컬 복사 | `NotoSansKR-*.ttf`까지 로컬 `public/fonts/`에 포함 | **없음 (0건)** |
| Folio Service Worker | `sw.js` 자동 등록 | `?embed=1` 사내 임베드 시 SW 등록 비활성화 (SSO 로그아웃 후 캐시 잔류 방지) | **없음 (0건)** |
| CyberChef 폰트/모듈 | 자체 번들 포함, 주소창 URL 갱신 | `updateUrl = false` 적용, `HTTP request`·`DNS over HTTPS` 게시 차단 | **없음 (0건)** |
| PairDrop STUN 서버 | `stun:stun.l.google.com:19302` 기본 사용 | `services/pairdrop/rtc_config.intranet.json`에서 `iceServers: []`로 기본 제거 (사내 승인 TURN만 선택 등록) | **없음 (0건)** |
| PairDrop 서버 중계 | `WS_FALLBACK=false` | `WS_FALLBACK=false` 기본 유지 (보안 승인 전 서버 바이트 경유 차단) | **없음 (0건)** |
