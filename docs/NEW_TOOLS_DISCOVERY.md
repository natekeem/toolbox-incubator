# Tool Box 신규 3종 도구 통합 현황 분석 및 구현 계획 (`NEW_TOOLS_DISCOVERY.md`)

작성일: 2026-11-28  
대상 도구: **1) PDF Write (Folio)** · **2) CyberChef Studio + Recipe Publish** · **3) Floating Drop (PairDrop 기반)**  
제외 대상: **SafeShare** (사용자 최종 지시에 따라 전면 제외), **Skill Export** (이번 필수 범위 제외)

---

## 1. 작업 환경 및 저장소 분석 결과

### 1.1 개발 환경 현황
- **OS / 런타임**: Windows 11, Node.js `v24.17.0`, npm `11.13.0`, Python `3.11.9`, Git `2.54.0`
- **사내 본 저장소 유무**: 본 작업 환경은 사외 독립 개발 PC로 사내 `tool-box` / `tool-box-ad` 원본 저장소는 존재하지 않음.
- **구축 전략 (사용자 확정)**:
  - `docs/01_ARCHITECTURE.md`의 사내 표준 아키텍처(**React 18 + FastAPI + MySQL `tool_registry` + Nginx Reverse Proxy/SSO**)와 동일한 디렉터리·코드 계약을 본 워크스페이스 내에 완결성 있게 구축한다.
  - 사내 반입 시 그대로 병합 가능한 `tool-box/`(프런트엔드), `tool-box-ad/`(FastAPI API/인증/MySQL 마이그레이션), `services/pairdrop/`(독립 Node 시그널링 서버), `deploy/nginx/`(운영 Nginx SSO `auth_request` 설정)와 로컬 E2E 통합 게이트웨이를 함께 구성하여 실제 브라우저 및 네트워크 수준까지 검증한다.

### 1.2 공식 업스트림 확보 및 고정 커밋 / 라이선스 감사

| 구분 | 공식 저장소 | 고정 버전 / 태그 | 고정 Commit SHA | 라이선스 | 비고 및 주의사항 |
| --- | --- | --- | --- | --- | --- |
| **PDF Write** | `https://github.com/doktorigi/folio` | `v0.7.0` (`main`) | `b366581f27953a18b057a15d7c3fb028011e8eb6` | **MIT** | `pdf-lib`, `@pdf-lib/fontkit`, `pdfjs-dist`, `tesseract.js`(영문), `node-forge`, `dejavu-fonts-ttf` 포함. 한글 임베딩용 **Noto Sans KR (SIL OFL 1.1)** 추가 번들링 |
| **CyberChef** | `https://github.com/gchq/CyberChef` | `v11.6.0` | `f464d62c7c943cda9749a765932a7548ba9bfb16` | **Apache-2.0** | Node `>=24 <27` 공식 지원 (`v24.17.0` 호환). Crown Copyright 2016–2026 고지 유지 |
| **Floating Drop** | `https://github.com/schlagmichdoch/PairDrop` | `v1.11.3` | `372814cf19d13dcc77300b23f4ff9f638458bb42` | **GPL-3.0** | `package.json`에는 `"ISC"`로 표기되어 있으나 루트 `LICENSE` 전문이 **GNU GPL v3.0**임. 독점 코드와 번들 병합 금지, `services/pairdrop/` 독립 서비스 분리 및 수정·소스 제공 고지 필수 |

---

## 2. 사내 Tool Box 통합 아키텍처 및 인증·프록시 경계

```text
ToolBox_Three_Tools_Nov2026/
├── tool-box/                                  # React 18 프런트엔드 (공통 헤더, 테마, SSO, 라우터)
│   ├── public/tool-integrations/
│   │   ├── pdf-write/                         # Folio 정적 빌드 산출물 (SSO 보호 경로)
│   │   └── cyberchef/                         # CyberChef v11.6.0 정적 빌드 산출물 (SSO 보호 경로)
│   └── src/
│       ├── api/client.js                      # SSO 세션/Bearer 포함 공통 API 클라이언트
│       ├── auth/AuthContext.js                # SSO 사용자 컨텍스트 & ProtectedRoute
│       ├── components/ToolBoxHeader.js        # 공통 상단 헤더 (중복 헤더 방지, 라이트/다크 테마 전환)
│       ├── styles/theme.css                   # 공통 디자인 토큰 (--primary-color, --bg-color 등)
│       └── features/
│           ├── pdf-write/                     # Folio 임베드 셸 + 한글/Whiteout 보안 안내
│           ├── cyberchef/                     # Studio 래퍼 + 레시피 게시 모달 + 게시 목록 + /tools/recipe/:id 실행기
│           └── floating-drop/                 # Floating Files Space UI + PairDrop TransferUIAdapter 연동
├── tool-box-ad/                               # FastAPI 백엔드 (SSO 검증, tool_registry, Recipe Publish API)
│   ├── app.py                                 # FastAPI 엔트리 및 통합 프록시/정적 보호 검증(/api/auth/verify)
│   ├── auth.py                                # SSO JWT/세션 쿠키 검증 및 서명된 BFF Assertion 발급
│   ├── db.py                                  # MySQL (운영) / SQLite (로컬 검증) 호환 영속 계층
│   ├── api/
│   │   ├── tools.py                           # tool_registry 조회 및 feature flag 관리
│   │   └── recipe_publish.py                  # CyberChef Recipe CRUD, 버전 이력, 비밀값/위험 연산 차단
│   ├── services/recipe_publish_service.py     # 레시피 스키마·허용 연산·암호/키 포함 여부 검증 로직
│   └── migrations/001_toolbox_three_tools.sql # MySQL 8.x 표준 DDL (tool_registry 시드 + toolbox_recipes + versions)
├── services/pairdrop/                         # GPL-3.0 독립 Node 시그널링 서비스 (루프백 바인딩)
│   ├── server/                                # PairDrop v1.11.3 원본 기반 + 사내 인증 헤더 검증 + 임시 공유방 확장
│   ├── public/                                # PairDrop 원본 클라이언트 네트워크 스크립트 (network.js 등 보존)
│   ├── LICENSE                                # GPL-3.0 전문 보존
│   └── MODIFICATIONS.md                       # 원본 대비 추가된 사내 보안/공유방 제어 내역 명시
└── deploy/nginx/toolbox-three-tools.conf      # 운영 Nginx auth_request + 정적 자산 보호 + WSS Upgrade 설정
```

### 인증 및 우회 차단 원칙
1. `ProtectedRoute`는 UI 가드일 뿐이므로, **직접 정적 URL(`/tool-integrations/pdf-write/*`, `/tool-integrations/cyberchef/*`), REST API(`/api/recipes/*`), PairDrop HTTP/WebSocket(`/pairdrop/*`) 모두 게이트웨이/백엔드 레벨에서 SSO 세션을 강제 검증**하며 비로그인 요청 시 `401 Unauthorized`를 반환한다.
2. PairDrop Node 서버는 `--localhost-only`(`127.0.0.1`)로만 리스닝하며, 프록시가 검증 후 서명해 주입하는 `X-ToolBox-Assertion` HMAC 헤더가 없거나 만료된 요청 및 WebSocket Upgrade를 즉시 거부한다.

---

## 3. 도구별 원본 심층 분석 및 핵심 엔지니어링 해결 방안

### Phase A — PDF Write (`doktorigi/folio`)
- **원인 규명 (`upstreams/folio/src/bake.js` 실코드 확인)**:
  1. `bake.js` 155~160행(`bake()`) 및 113~115행(`stampPages()`)은 기본 `StandardFonts`(WinAnsi)에 없는 글자가 입력되면 `DejaVuSans` / `DejaVuSerif` / `DejaVuSansMono` TTF만 로드한 뒤, 여전히 폰트 글리프 집합(`font.getCharacterSet()`)에 없는 모든 문자를 `clean()` 함수(61행)에서 `'?'`로 치환함. DejaVu 폰트에는 한글(가-힣, ㄱ-ㅎ, ㅏ-ㅣ) 및 한자/원화 기호가 없어 모두 `?`로 저장됨.
  2. `bake.js` 181행의 주석 메모(`Subtype: 'Text'`)가 `PDFString.of(it.text)`(Latin-1/PDFDocEncoding 전용)를 호출하여 한글 주석 입력 시 인코딩 오류 또는 깨짐이 발생함 → `PDFHexString.fromText()`(UTF-16BE BOM)로 교체 필요.
  3. `main.js` 449~450행의 AcroForm 텍스트 필드 입력(`f.setText(...)`) 시 `pdf-lib` 기본 외관 스트림 생성이 WinAnsi 폰트를 사용하여 한글 폼 입력 시 예외가 발생할 수 있음 → 한글 포함 시 임베딩된 `NotoSansKR` 폰트로 `updateAppearances()` 처리.
  4. `main.js` 17행의 프로덕션 `serviceWorker.register('sw.js')`는 사내 SSO 로그아웃 후 캐시 잔존 문제를 유발할 수 있으므로 비활성화.
- **해결 방안**:
  - **Noto Sans KR (SIL OFL 1.1)** Regular/Bold TTF를 로컬 정적 자산(`fonts/NotoSansKR-Regular.ttf`, `fonts/NotoSansKR-Bold.ttf`)으로 포함(외부 Google Fonts CDN 호출 없음).
  - `bake.js`에서 `StandardFonts` → `DejaVu` 확인 후에도 누락 글리프(`missing(font, text).length > 0`)가 존재하면 즉시 `NotoSansKR-Regular` / `NotoSansKR-Bold`를 `@pdf-lib/fontkit`의 `{ subset: true }` 옵션으로 서브셋 임베딩하여 문자 유실 0건을 달성.
  - `Whiteout`(단순 시각적 덮어쓰기, 텍스트 추출 가능)과 `Redact`(페이지 래스터화 및 하부 텍스트 실제 삭제)의 차이를 상단 안내 배너와 툴팁에 명확히 고지.

### Phase B — CyberChef Studio + Recipe Publish (`gchq/CyberChef`)
- **원본 분석 (`upstreams/CyberChef/src/web/App.mjs` 확인)**:
  - `window.app.getRecipeConfig()`가 입력 데이터 없이 순수 레시피 배열(`[{ op, args, disabled, breakpoint }]`)만 정확히 반환하며, `window.app.setRecipeConfig(cfg)`로 원본 4분할 편집기에 즉시 복원 가능함.
  - 반면 주소창 해시(`#recipe=...&input=...`)는 사용자 입력 원문을 Base64로 포함하므로 게시 시 절대 URL 해시를 복사하지 않고 `getRecipeConfig()` API 브리지만 사용함.
- **구현 범위 (사용자 확정 정책 반영)**:
  1. **Studio**: 공식 CyberChef `v11.6.0` 웹 빌드를 `/tool-integrations/cyberchef/`에 배포하고 Tool Box 테마(라이트 `classic` / 다크 `dark`)와 동기화. 상단 툴바에 `[사내 레시피로 게시/저장]` 및 `[게시된 레시피 목록]` 액션 연결.
  2. **보안 검증기 (`recipe_publish_service.py`)**:
     - 허용 연산 목록(`OperationConfig.json` 기준) 대조 및 외부 통신 가능 연산(`HTTP request` 등) 게시 차단.
     - 암호/키 인자를 사용하는 연산(`AES`, `DES`, `Blowfish`, `XOR`, `HMAC`, `JWT Sign/Verify`, `PGP`, `Derive PBKDF2 key`, `Bcrypt` 등)의 인자에 비어 있지 않은 키/패스워드 값이 하드코딩되어 있거나, PEM 개인키/API 토큰 패턴이 탐지되면 게시를 거부(400)하고 사용자에게 안내.
  3. **버전 및 공유 URL (`/tools/recipe/:id`)**:
     - 수정 저장 시 `version`을 1씩 증가시키고 `toolbox_recipe_versions`에 이력 보존.
     - `/tools/recipe/:id`는 최신 게시 버전을 실행하며, `/tools/recipe/:id?v=1`로 특정 버전 고정 실행도 지원.
     - 공유 실행 화면은 일반 직원을 위해 `레시피 설명/단계 요약 → 입력(텍스트/로컬 파일) → [변환 실행] → 결과 복사/다운로드`의 간결한 UI로 구성하되, 실제 연산은 동일 출처의 **공식 CyberChef 브라우저 워커 엔진**을 호출해 수행(서버로 입력 데이터 미전송).

### Phase C — Floating Drop (`schlagmichdoch/PairDrop`)
- **원본 분석에서 발견한 치명적 사내 보안 이슈 (`upstreams/PairDrop/server/peer.js` 83~85행)**:
  - 원본 PairDrop은 접속자 IP가 사설 대역(`10.x`, `172.16-31.x`, `192.168.x`)이면 모두 `'127.0.0.1'`이라는 단일 `ip` 룸으로 묶어 **사내 전 직원이 접속 즉시 서로의 기기를 자동으로 발견**하게 됨!
  - **필수 수정**: 자동 `join-ip-room`을 서버/클라이언트 양쪽에서 기본 비활성화하고, 오직 **호스트가 생성한 비공개 초대 룸** 내부의 SSO 인증 참여자끼리만 피어 및 파일 메타데이터가 노출되도록 격리함.
- **추가 확장 기능 설계 (원본 PairDrop 대비 커스텀 확장 명시)**:
  1. **비공개 임시 공유방 생성/입장**:
     - 호스트 `방 만들기` 시 192-bit 난수 `roomToken`(초대 링크용) + 8자리 영숫자 입장 코드(`ABCD-1234`, SSO 인증 필수 + 5분당 5회 실패 시 잠금 + 기본 TTL 2시간) 발급.
  2. **파일 메타데이터 게시 (서버 바이트 업로드 0)**:
     - 호스트가 로컬에서 선택한 파일은 호스트 브라우저 `File` 참조로만 보유하며, 룸 시그널링으로는 `{ fileId, name, size, mime, sha256? }` 메타데이터만 브로드캐스트. 늦게 입장한 동료에게도 현재 파일 버블 목록 즉시 동기화.
  3. **참여자 `가져가기` 요청 → 호스트 승인 → 실제 PairDrop WebRTC 전송**:
     - 참여자가 떠 있는 파일 버블을 클릭해 `가져가기 요청` 전송 → 호스트 화면에 요청자 실명/부서/파일 표시 → 기본값 **요청별 승인**(호스트가 명시적으로 `방 참여자 자동 승인` 토글을 켠 경우에만 자동 승인).
     - 승인 즉시 호스트의 원본 PairDrop `RTCPeer.requestFileTransfer([file])` + 수신자 측 승인 매칭이 실행되어 `FileChunker`(64KB 청크) → `RTCDataChannel` → `FileDigester`로 실제 바이트 전송.
  4. **다중 수신자 동시 업로드 대기열 및 무결성 검증**:
     - 호스트 동시 P2P 업로드 세션을 기본 최대 `2`개로 제한하고 초과 요청은 FIFO 대기열(`대기열 #1...`)로 자동 순차 처리.
     - `RTCPeerConnection.getStats()`로 실제 선택된 ICE 후보(`host` / `srflx` / `relay`)를 판별해 UI에 직접/중계 연결 경로를 투명하게 표시.
     - 전송 진행률과 파일 버블 비행 애니메이션을 실제 전송 바이트(`progress`)와 동기화하며, 수신 측 완료 및 SHA-256 해시 일치 확인 후에만 `전송 완료 ✓` 표시.
  5. **호스트 종료 시 룸 즉시 폐기 및 단절 처리**:
     - 호스트 `공유 종료` 클릭 시 즉시 방 폐기·메타데이터 메모리 삭제·진행 중 전송 중단 알림(이미 완료되어 수신자 기기에 저장된 파일은 유지).
     - 호스트 탭 강제 종료/네트워크 단절 시 짧은 유예 시간(기본 15초) 동안 `호스트 연결 일시 중단`을 표시한 뒤 미복구 시 방을 자동 폐기.
  6. **`WS_FALLBACK=false` 기본 유지**:
     - 회사 보안 승인 전 서버 바이트 중계(`WS_FALLBACK`)는 기본 `false`로 고정하며, 환경변수로 승인 활성화 시 상단 경고 배너 및 바이트 한도(파일당 100MB, 동시 스트림 제한)를 강제함.

---

## 4. 단계별 개발 및 검증 일정

1. **Step 1 (현재 완료)**: 업스트림 3종 고정 SHA 클론, 원본 코드 정밀 분석, `docs/NEW_TOOLS_DISCOVERY.md` 수립
2. **Step 2**: `tool-box`(React 18 공통 셸·SSO·다크모드·라우터) + `tool-box-ad`(FastAPI·인증 검증·MySQL/SQLite `tool_registry`) 스캐폴딩
3. **Step 3 (Phase A)**: Folio `Noto Sans KR` 서브셋 임베딩 및 한글 주석/폼 패치 → 정적 빌드 → PDF 저장/재열기/문자 무결성 자동 테스트
4. **Step 4 (Phase B)**: CyberChef `v11.6.0` 빌드 통합 → Recipe Publish FastAPI/DB/보안 스캐너 → Studio 게시 및 `/tools/recipe/:id` 브라우저 워커 실행 검증
5. **Step 5 (Phase C)**: PairDrop `v1.11.3` 독립 서비스 구성(IP 룸 차단, SSO 검증, 임시 공유방/승인/대기열 확장) → Floating Files Space UI 연동 → 멀티 세션 실제 WebRTC DataChannel 바이트 전송 및 SHA-256 일치 검증 + 사내 2-PC 매트릭스 진단 스크립트 작성
6. **Step 6 (Release)**: 수용 테스트 체크리스트(`docs/06_ACCEPTANCE_TESTS.md`), 제3자 오픈소스 라이선스 고지(`docs/THIRD_PARTY_LICENSES.md`), Nginx 운영 설정 및 단계별 롤백 가이드 완성 후 최종 보고
