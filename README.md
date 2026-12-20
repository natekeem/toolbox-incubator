# ToolBox Incubator — 3 Tools Porting Repository

외부에서 3개 신규 도구(**PDF Write**, **CyberChef Studio + Recipe Publish**, **Floating Drop**)를 개발·검증하고,
완성된 뒤 **이식 대상 ToolBox**(React/CRA + FastAPI + MySQL + Nginx + Docker/Gunicorn)에 폴더 단위로 그대로 이식하기 위한 사전 개발 저장소입니다.

> **최종 이식 산출물 가이드**: 복사 대상 파일 목록, 예외 승인 자료, 배포 파라미터 및 이식 측 체크리스트는 **[docs/PORTING_PACKAGE.md](docs/PORTING_PACKAGE.md)** 를 참고하세요.

마스킹 테이프는 [작업 가이드](docs/masking/WORKSPACE_GUIDE.md), [로컬 OCR 실행](docs/IMAGE_INTEGRATION.md), [사내 이식 가이드](docs/masking/PORTING_GUIDE.md)를 참고하세요.

---

## 1. 대상 도구 3종 및 확정 카테고리

| 도구 (`tool_id`) | 카테고리 | 라우트 | 원본 업스트림 / 라이선스 | 통합 형태 |
| --- | --- | --- | --- | --- |
| **PDF Write** (`pdf-write`) | `utility` | `/tools/pdf-write` | `doktorigi/folio` (MIT) + `Noto Sans KR` (OFL-1.1) | 정적 번들 임베드(예외 항목) + React 래퍼 |
| **CyberChef** (`cyberchef`) | `encoding` | `/tools/cyberchef`<br>`/tools/recipe/:recipeId` (SSO 필수) | `gchq/CyberChef` v11.6.0 (Apache-2.0) | 정적 번들 임베드(예외 항목) + FastAPI/MySQL Recipe Publish |
| **Floating Drop** (`floating-drop`) | `utility` | `/tools/floating-drop` | `schlagmichdoch/PairDrop` v1.11.3 (**GPL-3.0-only**) | **독립 Node 컨테이너 격리** + WebRTC P2P + 3D UI |

---

## 2. 이식 대상 표준 계약 요약

### 프론트엔드 (`tool-box/`)
- 모든 소스 `.js` 확장자(JSX 포함, CRA 표준 준수) — `src/features/**` 내 `.jsx` 0건
- 3개 툴 모두 `ToolLayout` + `useToolEvent` stub(`components/common/ToolLayout.js`, `hooks/useToolEvent.js`) import (이식 시 import 경로 수정 0)
- **라이트 테마 단일 지원**: `data-theme` 분기 제거, 툴 전용 CSS는 `tool-<name>-*` 단일 prefix, 인라인 style 0건
- 공통 API 클라이언트(`src/api/client.js`) + 툴별 API(`src/api/recipeApi.js`), 9종 고정 카테고리(`src/data/tools.js`), 툴 목록은 DB(`tool_registry`)에서만 조회
- **DEV HARNESS 영역**(`App.js`, `main.js`, `auth/AuthContext.js`, `components/ToolBoxHeader.js`, `pages/ToolBoxHome.js`, stub 파일)은 상단 주석으로 구분되며 이식 시 복사하지 않음

### 백엔드 (`tool-box-ad/`)
- **모듈 레벨 `router`** 정적 `include_router` 등록 (`api/recipe_publish.py`, `api/floating_drop_proxy.py`, DEV HARNESS 전용 `api/tools.py`)
- 내부 UI 엔드포인트는 `CommonResponse(success, data, message)` 래퍼(`models/toolbox.py`) 적용
- 레이어 분리: `api/`(라우터) · `services/`(로직) · `models/`(Pydantic) · `core/`(`config`, `db` raw SQL 헬퍼, `auth_dev`, `rate_limit`, `stats`)
- **시크릿 기본값 폴백 0건**: `TOOLBOX_AUTH_SECRET`, `PAIRDROP_ASSERTION_SECRET` 미설정 시 기동 즉시 실패(`RuntimeError`)

### 마이그레이션 (`tool-box-ad/migrations/`)
- 툴별 4개 파일 분리 (`YYYYMMDD_add_<tool_id>_tool.sql` + `20261129_add_recipe_publish.sql`), `is_active` 컬럼 미사용, 각 파일에 확인 SELECT 및 롤백 안내 포함

---

## 3. 실행 및 검증 방법

### 3.1 로컬 프로덕션 패리티 (`docker-compose.yml` — 최종 검증 경로)
```bash
# 1) 프론트 정적 빌드 & 업스트림 번들 생성
cd tool-box && npm install && npm run build && cd ..
node scripts/build_folio.mjs
python scripts/build_cyberchef.py

# 2) 환경변수 준비 (.env.example 참고 — >=32자 랜덤 시크릿 필수)
cp .env.example .env

# 3) Nginx(정적 빌드) + Gunicorn FastAPI + 독립 PairDrop 컨테이너 기동
docker compose up --build
```

### 3.2 로컬 DEV HARNESS 빠른 개발 (`scripts/dev_stack.py`)
> `scripts/dev_stack.py`는 로컬 개발 편의용 HARNESS 전용 실행기입니다(매 실행 시 임시 랜덤 시크릿을 생성하여 주입). 최종 배포 패리티 검증은 3.1절의 `docker compose` 경로를 사용합니다.
```bash
python scripts/dev_stack.py
```

### 3.3 자동 테스트 실행
```bash
# 백엔드 단위·통합 테스트 (시크릿 미설정 fail-fast, SSO 차단, CommonResponse, ACL/버저닝)
pytest -v tests/test_backend_and_recipes.py

# 독립 PairDrop 시그널링·보안 테스트
node --test tests/test_pairdrop_signaling.mjs

# 프론트 정적 빌드 검증
cd tool-box && npm run build
```

---

## 4. 주요 문서

- [docs/PORTING_PACKAGE.md](docs/PORTING_PACKAGE.md) — **최종 이식 파일 목록, 예외 항목 승인 자료, 배포 파라미터, 이식 측 체크리스트**
- [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md) — 업스트림 고정 SHA 및 오픈소스 라이선스 고지 (MIT / OFL-1.1 / Apache-2.0 / GPL-3.0)
- [docs/06_ACCEPTANCE_TESTS.md](docs/06_ACCEPTANCE_TESTS.md) — 수용 테스트 결과 (`통과` / `미검증` 구분)
- [docs/FINAL_INTEGRATION_REPORT.md](docs/FINAL_INTEGRATION_REPORT.md) — 통합 검증 보고서
- [deploy/nginx/toolbox-three-tools.conf](deploy/nginx/toolbox-three-tools.conf) — 운영 Nginx `auth_request` 템플릿 (`toolbox.example.internal` placeholder)
