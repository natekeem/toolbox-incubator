# ToolBox Incubator — 이식 패키지 가이드 (`PORTING_PACKAGE.md`)

> **이 문서의 목적**: `toolbox-incubator`에서 개발·검증한 3개 도구(`pdf-write`, `cyberchef`, `floating-drop`)를
> 이식 대상 ToolBox(React/CRA + FastAPI + MySQL + Nginx + Docker/Gunicorn)에 그대로 이식하기 위한
> **복사 대상 파일 목록, 이식 측 작업 체크리스트, 예외 승인 검토 자료, 배포 파라미터**를 정리합니다.

---

## 1. DEV HARNESS vs 이식 대상 코드 구획

이 repo에는 로컬 독립 실행·검증을 위한 **DEV HARNESS** 영역과 실제 이식 대상에 복사하는 **PORTING TARGET** 영역이 공존합니다.

| 영역 | 포함 경로 | 이식 시 복사 여부 | 설명 |
| --- | --- | --- | --- |
| **PORTING TARGET (프론트)** | `tool-box/src/features/**`<br>`tool-box/src/api/recipeApi.js` | **복사 (필수)** | `.js` 확장자, `ToolLayout`/`useToolEvent` import, 라이트 테마 고정, `tool-<name>-*` CSS, 인라인 style 0건 |
| **PORTING TARGET (백엔드)** | `tool-box-ad/api/recipe_publish.py`<br>`tool-box-ad/api/floating_drop_proxy.py`<br>`tool-box-ad/services/recipe_service.py`<br>`tool-box-ad/services/allowed_cyberchef_ops.json`<br>`tool-box-ad/models/recipe.py` | **복사 (필수)** | 모듈 레벨 `router`, `CommonResponse` 래퍼, `services/`·`models/` 분리. `core.auth_dev`·`core.db`·`core.stats` import만 이식 대상의 실제 모듈로 교체 |
| **PORTING TARGET (SQL)** | `tool-box-ad/migrations/20261129_add_*.sql` (4개) | **적용 (필수)** | 툴 등록 3개 + 레시피 스키마 1개 (`is_active` 미사용, `status` 계약 준수) |
| **PORTING TARGET (별도 배포)** | `services/pairdrop/**` (Dockerfile 포함) | **독립 컨테이너 배포** | **GPL-3.0-only 격리**. 메인 백엔드 이미지와 절대 합치지 않음 |
| **PORTING TARGET (정적 빌드 파이프라인)** | `patches/folio-korean-toolbox.patch`<br>`scripts/prepare_noto_sans_kr.py`<br>`scripts/build_folio.mjs`<br>`scripts/build_cyberchef.py` | **빌드 파이프라인 참조** | 업스트림 고정 SHA 기반 `/tool-integrations/*` 정적 번들 재현 생성 |
| **DEV HARNESS (이식 제외)** | `tool-box/src/App.js`, `main.js`, `auth/AuthContext.js`, `components/ToolBoxHeader.js`, `pages/ToolBoxHome.js`, `components/common/ToolLayout.js` (stub), `hooks/useToolEvent.js` (stub), `api/client.js` (mirror), `data/tools.js`<br>`tool-box-ad/app.py`, `api/tools.py`, `core/auth_dev.py`, `core/db.py`, `core/rate_limit.py`, `core/stats.py`, `services/tool_registry_service.py`<br>`scripts/dev_stack.py` | **복사 금지** | 이식 대상 ToolBox가 이미 제공하는 셸·인증·카탈로그·DB·통계 모듈의 로컬 개발용 대역 |

---

## 2. 툴별 이식 파일 목록 및 이식 측 체크리스트

### 2.1 PDF Write (`pdf-write`)

- **확정 메타데이터**: `tool_id='pdf-write'`, `category='utility'`, `icon='📄'`, `route_path='/tools/pdf-write'`, `has_run_action=0`
- **데이터 경계**: 100% 브라우저 로컬 처리 (서버 업로드 0 bytes)
- **복사/참조 파일**:
  - 프론트: `tool-box/src/features/pdf-write/PdfWrite.js`, `PdfWrite.css`
  - 마이그레이션: `tool-box-ad/migrations/20261129_add_pdf_write_tool.sql`
  - 정적 번들 빌드: `patches/folio-korean-toolbox.patch`, `scripts/prepare_noto_sans_kr.py`, `scripts/build_folio.mjs` → `/tool-integrations/pdf-write/`
  - 한글 폰트: `assets/fonts/noto-sans-kr/FONT_MANIFEST.json`, `OFL.txt` (동일 Noto Sans KR 파이프라인 필요)
- **이식 측 체크리스트**:
  - [ ] `src/features/pdf-write/` 복사 후 `App.js`에 `/tools/pdf-write` 정적 라우트 등록
  - [ ] `20261129_add_pdf_write_tool.sql` MySQL 적용 및 `SELECT` 확인
  - [ ] Nginx `/tool-integrations/pdf-write/` 경로에 SSO `auth_request` + `X-Frame-Options: SAMEORIGIN` 적용
  - [ ] 정적 번들 임베드 예외 항목(3.1절) 승인 확인

### 2.2 CyberChef Studio + Recipe Publish (`cyberchef`)

- **확정 메타데이터**: `tool_id='cyberchef'`, `category='encoding'`, `icon='👨‍🍳'`, `route_path='/tools/cyberchef'`, `has_run_action=1`
- **공유 실행 라우트 및 인증 정책**:
  - 라우트: `/tools/recipe/:recipeId` (유지 확정)
  - 인증 정책: **로그인(SSO) 필수 유지** — 모든 `/api/recipes/*` 엔드포인트에 `Depends(get_current_user)` 및 `CommonResponse` 일관 적용 (공개 경로 예외 없음)
- **데이터 경계**: 브라우저 로컬 Worker 연산 / 서버 DB에는 순수 레시피 정의(`recipe_json`)만 저장 (입력 원문·고정 비밀키·외부 HTTP 요청 연산 차단)
- **복사/참조 파일**:
  - 프론트: `tool-box/src/features/cyberchef/CyberChef.js`, `RecipeRunner.js`, `CyberChef.css`, `cyberchefUtils.js`, `tool-box/src/api/recipeApi.js`
  - 백엔드: `tool-box-ad/api/recipe_publish.py`, `tool-box-ad/services/recipe_service.py`, `tool-box-ad/services/allowed_cyberchef_ops.json`, `tool-box-ad/models/recipe.py`
  - 마이그레이션: `tool-box-ad/migrations/20261129_add_cyberchef_tool.sql`, `tool-box-ad/migrations/20261129_add_recipe_publish.sql`
  - 정적 번들 빌드: `scripts/build_cyberchef.py` → `/tool-integrations/cyberchef/`
- **이식 측 체크리스트**:
  - [ ] `src/features/cyberchef/` 및 `src/api/recipeApi.js` 복사
  - [ ] `App.js`에 `/tools/cyberchef` 및 `/tools/recipe/:recipeId` 정적 라우트 등록 (모두 SSO 보호)
  - [ ] `api/recipe_publish.py`의 `core.auth_dev` import → 이식 대상 인증 모듈로 교체, `services/recipe_service.py`의 `core.db`/`core.stats` → 이식 대상 DB/통계 모듈로 교체
  - [ ] `app.py`에 `app.include_router(recipe_publish.router)` 정적 등록
  - [ ] `20261129_add_cyberchef_tool.sql` 및 `20261129_add_recipe_publish.sql` MySQL 적용
  - [ ] Nginx `/tool-integrations/cyberchef/` 경로에 SSO `auth_request` 적용
  - [ ] 정적 번들 임베드 예외 항목(3.1절) 승인 확인

### 2.3 Floating Drop (`floating-drop`)

- **확정 메타데이터**: `tool_id='floating-drop'`, `category='utility'`, `icon='🪐'`, `route_path='/tools/floating-drop'`, `has_run_action=1`
- **데이터 경계**: WebRTC P2P 직접 전송 기본 (`WS_FALLBACK=false`, `DISABLE_IP_ROOM=true`), 서버 파일 저장 0 bytes, 초대 룸 + 요청별 호스트 승인
- **복사/참조 파일**:
  - 프론트: `tool-box/src/features/floating-drop/FloatingDrop.js`, `FloatingDrop.css`, `FloatingSpace3D.js`, `floatingDropUtils.js` (추가 npm 의존성: `three`)
  - 백엔드 프록시: `tool-box-ad/api/floating_drop_proxy.py` (추가 pip 의존성: `httpx`, `websockets`)
  - 마이그레이션: `tool-box-ad/migrations/20261129_add_floating_drop_tool.sql`
  - 독립 Node 서비스: `services/pairdrop/**` (`services/pairdrop/Dockerfile` 포함)
- **이식 측 체크리스트**:
  - [ ] `src/features/floating-drop/` 복사 및 `three` 패키지 설치 확인
  - [ ] `App.js`에 `/tools/floating-drop` 정적 라우트 등록
  - [ ] `api/floating_drop_proxy.py`의 `core.auth_dev`·`core.config`·`services.tool_registry_service` 연결 후 `app.include_router(floating_drop_proxy.router)` 등록 (또는 Nginx에서 직접 `/pairdrop/` 프록시 + `auth_request` 사용)
  - [ ] `20261129_add_floating_drop_tool.sql` MySQL 적용
  - [ ] `services/pairdrop/`를 **별도 Docker 컨테이너**로 배포 (`PAIRDROP_ASSERTION_SECRET` 공유, 호스트 포트 비공개)
  - [ ] **GPL-3.0 법무 검토** 및 사내 물리적 2-PC/VLAN/VPN WebRTC 매트릭스 검증(`scripts/diagnose_webrtc_matrix.mjs`) 완료

---

## 3. 예외 항목 검토 자료 (이식 승인 필수)

### 3.1 정적 번들 임베드 예외 (2건: `pdf-write`, `cyberchef`)

이식 대상 ToolBox의 기본 원칙은 "신규 툴을 순수 React 컴포넌트로 구현하고 iframe/정적 번들 임베드를 금지"하는 것입니다.
다만 아래 2개 도구는 **예외 승인 전제**로 정적 번들 통합을 유지합니다.

| 항목 | `pdf-write` (Folio) | `cyberchef` (CyberChef v11.6.0) |
| --- | --- | --- |
| **예외 사유** | PDF 렌더링·폰트 서브셋·서명·주석·AES 암호화 엔진 전체가 업스트림 Folio 앱에 통합되어 있어 React 재구현 시 막대한 유지보수 비용 및 회귀 위험 발생 | 400+ 연산 및 Web Worker 파이프라인이 공식 CyberChef 빌드에 결합되어 있어 원본 정적 번들을 그대로 사용하는 것이 유일한 안전 경로 |
| **격리·보안 방식** | Nginx `auth_request` 뒤에서만 `/tool-integrations/pdf-write/` 서빙 (비인증 401), path-traversal 가드, `X-Frame-Options: SAMEORIGIN`, `Cache-Control: private, no-store`, 라이트 테마 고정 | Nginx `auth_request` 뒤에서만 `/tool-integrations/cyberchef/` 서빙, 외부 통신 연산 차단, `postMessage` origin 검증, 라이트 테마 고정 |

### 3.2 GPL-3.0 별도 배포 단위 예외 (1건: `floating-drop`)

- **격리 원칙**: `services/pairdrop/` 외부(`tool-box/`, `tool-box-ad/`)에는 GPL 코드 유입 **0건**.
- **배포 경계**: `services/pairdrop/Dockerfile`을 통해 **독립 Docker 컨테이너 / 독립 Node 프로세스**로만 실행하며, 백엔드(FastAPI)와는 HTTP/WebSocket 및 서명된 `X-ToolBox-Assertion` 헤더로만 통신.
- **법무 확인 필수**: LGPL이 아닌 **GPL-3.0-only**이므로, 사내 배포 시 수정 내역(`services/pairdrop/MODIFICATIONS.md`) 및 소스 공개/고지 범위에 대한 법무·오픈소스팀 최종 승인 필요.

---

## 4. 배포 스택 패리티 및 운영 파라미터

### 4.1 실행 모드 구분

| 용도 | 실행 방법 | 설명 |
| --- | --- | --- |
| **로컬 프로덕션 패리티 (권장 검증 경로)** | `docker compose up --build` | Nginx(정적 빌드 `tool-box/dist` + `/tool-integrations/` + `/pairdrop/`) + FastAPI(Gunicorn + UvicornWorker) + PairDrop(독립 Node 컨테이너) |
| **로컬 빠른 개발 (DEV HARNESS 전용)** | `python scripts/dev_stack.py` + `cd tool-box && npm run dev` | Vite HMR 및 단일 프로세스 uvicorn 편의 실행용 (최종 배포 검증 경로 아님) |

### 4.2 컨테이너별 운영 파라미터

| 서비스 | 이미지/Dockerfile | 내부 포트 | 볼륨 | 헬스체크 | 필수 환경변수 (기본값 폴백 금지) |
| --- | --- | --- | --- | --- | --- |
| `nginx` | `nginx:1.27-alpine` | `80` (운영 `443`) | `tool-box/dist` (ro), `tool-integrations` (ro), nginx conf (ro) | `GET /` | `server_name` placeholder 치환 (`deploy/nginx/toolbox-three-tools.conf`) |
| `backend` | `tool-box-ad/Dockerfile` (Gunicorn + UvicornWorker, non-root `appuser`) | `8000` (비공개) | DB 볼륨 (운영은 MySQL 외부 연결) | `GET /api/health` | `TOOLBOX_AUTH_SECRET` (>=32자), `PAIRDROP_ASSERTION_SECRET` (>=32자), `PAIRDROP_INTERNAL_URL` |
| `pairdrop` | `services/pairdrop/Dockerfile` (Node 20-alpine, non-root `node`) | `3009` (비공개) | 없음 (디스크 저장 0) | `GET /healthz` | `PAIRDROP_ASSERTION_SECRET` (>=32자), `WS_FALLBACK=false`, `DISABLE_IP_ROOM=true` |

---

## 5. 오픈소스 라이선스 고지 요약

상세 고지 및 서브디펜던시 감사는 `docs/THIRD_PARTY_LICENSES.md`를 유지합니다.

| 도구 | 업스트림 | 고정 SHA / 버전 | 라이선스 |
| --- | --- | --- | --- |
| PDF Write | `doktorigi/folio` + `Noto Sans KR` | `b366581f` (`v0.7.0`) | **MIT** + **SIL OFL 1.1** |
| CyberChef | `gchq/CyberChef` | `f464d62c` (`v11.6.0`) | **Apache-2.0** |
| Floating Drop | `schlagmichdoch/PairDrop` | `372814cf` (`v1.11.3`) | **GPL-3.0-only** (독립 컨테이너 격리) |
