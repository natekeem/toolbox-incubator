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
| **Shared Masking Core (알고리즘 선별 참조)** | `https://github.com/ChoHyeonChan/maskingtape` | `v0.4.1` | `Apache-2.0` 선별 알고리즘 재구성 (외부 패키지 미설치) | **Apache-2.0** | `tool-box-ad/services/masking_core/{normalizer.py,recognizers/pii_recognizers.py,operators.py}` 헤더 출처 명시 |
| **Shared Masking Core 정규식 엔진** | `https://github.com/mrabarnett/mrab-regex` (`regex`) | `>=2024.7` (`2026.4.4`) | PyPI Wheel 오프라인 반입 가능 | **Apache-2.0** | `tool-box-ad/requirements.txt` (C-레벨 타임아웃 ReDoS 방어 및 퍼지 매칭) |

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

### 2.4 Shared Masking Core & AI Text Masking Phase 3 오픈소스 검토·도입 내역
- **`ChoHyeonChan/maskingtape` (`v0.4.1`, Apache License 2.0)**:
  - 외부 패키지 전체를 이식하거나 런타임 의존성으로 설치하지 않고, 한국어 개인정보 탐지(주민등록번호·외국인등록번호·사업자등록번호·법인등록번호·여권·운전면허·계좌·카드·도로명/지번 주소·성명), 선택적 유니코드/구분자 정규화 및 `array('q')` 원본 오프셋 역투영(`normalizer.py`), 중첩 구간 Union Safety 병합(`span_resolver.py`), 체크섬 무효화 기반 일관 가명처리(`operators.py`) 알고리즘 구조만 선별 채택·확장하여 각 소스 상단에 Apache-2.0 출처 고지를 명시함.
- **`Microsoft Presidio` (MIT — 아키텍처 참조)**:
  - `Recognizer` → `Analyzer / Score Fusion` → `Operator (Anonymizer)` → `Result Verifier` 계층 분리 설계만 참조하고, 무거운 `presidio-analyzer` / `spacy` 런타임 의존성은 도입하지 않아 폐쇄망 사내 이식성을 유지함.
- **`mrab-regex` (`regex>=2024.7`, Apache License 2.0)**:
  - 기존 `tool-box-ad/requirements.txt`에 등록된 유일한 코어 정규식 의존성으로, C-레벨 실행 시간 제한(`timeout`)을 통한 ReDoS 원천 차단과 검증된 문맥 내 제한적 퍼지 매칭(`{e<=1}`)에 활용함.
- **미도입 결정 라이브러리 (`Faker`, `RapidFuzz`, `PyArrow`, `Polars`, 외부 Vector DB)**:
  - 조사 결과, 합성 가명 생성은 표준 라이브러리 HMAC-SHA256 기반 결정론적 생성기(`operators.py`)로 충분하고, 제한적 오탈자 보정은 `regex` 내장 퍼지 매칭으로 해결되며, 대용량 CSV/JSONL/LOG 스트리밍은 표준 `csv`/`io` 청크 스트리밍으로 Peak Heap `< 1 MB` 상수 메모리를 달성하므로 불필요한 네이티브 바이너리·벡터 DB 의존성을 추가하지 않음.

---

## 3. 외부 네트워크 / CDN / STUN 호출 전수 점검 결과

| 항목 | 원본 기본 동작 | 사내 통합 조치 결과 | 외부 통신 여부 |
| --- | --- | --- | --- |
| Folio 폰트/PDF.js/OCR | `copy-assets.mjs`로 로컬 복사 | `NotoSansKR-*.ttf`까지 로컬 `public/fonts/`에 포함 | **없음 (0건)** |
| Folio Service Worker | `sw.js` 자동 등록 | `?embed=1` 사내 임베드 시 SW 등록 비활성화 (SSO 로그아웃 후 캐시 잔류 방지) | **없음 (0건)** |
| CyberChef 폰트/모듈 | 자체 번들 포함, 주소창 URL 갱신 | `updateUrl = false` 적용, `HTTP request`·`DNS over HTTPS` 게시 차단 | **없음 (0건)** |
| PairDrop STUN 서버 | `stun:stun.l.google.com:19302` 기본 사용 | `services/pairdrop/rtc_config.intranet.json`에서 `iceServers: []`로 기본 제거 (사내 승인 TURN만 선택 등록) | **없음 (0건)** |
| PairDrop 서버 중계 | `WS_FALLBACK=false` | `WS_FALLBACK=false` 기본 유지 (보안 승인 전 서버 바이트 경유 차단) | **없음 (0건)** |
# 이미지 마스킹 OCR 모델

PaddlePaddle의 PP-OCRv5 mobile 탐지 모델과 한국어 인식 모델을 Apache-2.0으로 배포한다. 고정 리비전과 라이선스 전문은 [모델 안내](../models/ocr/README.md)에 있다.
