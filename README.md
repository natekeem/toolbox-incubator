# ToolBox Incubator

ToolBox 사내 포털에 새 도구를 개발·검증하고 이식하는 인큐베이터 저장소입니다.
현재는 React/Vite 프런트엔드, FastAPI 백엔드, 독립 PairDrop/Node 시그널링 서비스와
보안 마스킹 Policy Pack 벤치마크로 구성됩니다.

> 이식 산출물 가이드: [docs/PORTING_PACKAGE.md](docs/PORTING_PACKAGE.md)
> 텍스트 마스킹 이식 가이드: [docs/TEXT_INTEGRATION.md](docs/TEXT_INTEGRATION.md)

---

## 1. 포함된 도구

| 도구 (`tool_id`) | 카테고리 | 라우트 | 원본 업스트림 / 라이선스 | 통합 형태 |
| --- | --- | --- | --- | --- |
| **PDF Write** (`pdf-write`) | `utility` | `/tools/pdf-write` | `doktorigi/folio` (MIT) + `Noto Sans KR` (OFL-1.1) | 정적 번들 임베드(예외 항목) + React 래퍼 |
| **CyberChef** (`cyberchef`) | `encoding` | `/tools/cyberchef`<br>`/tools/recipe/:recipeId` (SSO 필수) | `gchq/CyberChef` v11.6.0 (Apache-2.0) | 정적 번들 임베드(예외 항목) + FastAPI/MySQL Recipe Publish |
| **Floating Drop** (`floating-drop`) | `utility` | `/tools/floating-drop` | `schlagmichdoch/PairDrop` v1.11.3 (**GPL-3.0-only**) | **독립 Node 컨테이너 격리** + WebRTC P2P + 3D UI |
| **AI Text Masking** (`text-masking`) | `security` | `/tools/text-masking` | LiteIDP 공유 Policy 계약 기반 | FastAPI 하이브리드 규칙 엔진 + 사내 승인 LLM |

---

## 2. 이식 대상 표준 계약 요약

### 프런트엔드 (`tool-box/`)
- Vite 기반 React 애플리케이션
- 신규 도구는 보호 라우트와 공통 헤더 아래에서 독립 기능 모듈로 통합합니다.
- **라이트 테마 단일 지원**: `data-theme` 분기 제거, 툴 전용 CSS는 `tool-<name>-*` 단일 prefix, 인라인 style 0건
- 공통 API 클라이언트(`src/api/client.js`) + 툴별 API(`src/api/recipeApi.js`), 9종 고정 카테고리(`src/data/tools.js`), 툴 목록은 DB(`tool_registry`)에서만 조회
- **DEV HARNESS 영역**(`App.js`, `main.js`, `auth/AuthContext.js`, `components/ToolBoxHeader.js`, `pages/ToolBoxHome.js`, stub 파일)은 상단 주석으로 구분되며 이식 시 복사하지 않음

### 백엔드 (`tool-box-ad/`)
- **모듈 레벨 `router`** 정적 `include_router` 등록 (`api/recipe_publish.py`, `api/floating_drop_proxy.py`, DEV HARNESS 전용 `api/tools.py`)
- 내부 UI 엔드포인트는 `CommonResponse(success, data, message)` 래퍼(`models/toolbox.py`) 적용
- 레이어 분리: `api/`(라우터) · `services/`(로직) · `models/`(Pydantic) · `core/`(`config`, `db` raw SQL 헬퍼, `auth_dev`, `rate_limit`, `stats`)
- **시크릿 기본값 폴백 0건**: `TOOLBOX_AUTH_SECRET`, `PAIRDROP_ASSERTION_SECRET` 미설정 시 기동 즉시 실패(`RuntimeError`)

### 마이그레이션 (`tool-box-ad/migrations/`)
- 툴별 마이그레이션과 롤백 안내를 포함하며 운영 스키마 적용 전 검토가 필요합니다.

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
# 백엔드·레시피·마스킹 정책 테스트
pytest -v tests/test_backend_and_recipes.py tests/test_policy_benchmark_and_packs.py tests/test_text_masking_and_policies.py

# 독립 PairDrop 시그널링·보안 테스트
node --test tests/test_pairdrop_signaling.mjs

# 프론트 정적 빌드 검증
cd tool-box && npm run build
```

### 3.4 Policy Pack 벤치마크
```bash
python benchmarks/build_synthetic_dataset.py
python benchmarks/run_policy_benchmark.py --dataset benchmarks/datasets/semi_security_eval_v1.jsonl --output-json benchmarks/results/benchmark_results_v1.json --output-md benchmarks/results/BENCHMARK_REPORT.md
```

벤치마크는 기본적으로 합성 데이터와 규칙 기반 모드만 실행합니다. 외부 LLM을 실제로 호출하려면 승인된 내부 엔드포인트와 모델만 환경변수로 설정해야 합니다.

---

## 4. 주요 문서

- [docs/PORTING_PACKAGE.md](docs/PORTING_PACKAGE.md) — **최종 이식 파일 목록, 예외 항목 승인 자료, 배포 파라미터, 이식 측 체크리스트**
- [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md) — 업스트림 고정 SHA 및 오픈소스 라이선스 고지 (MIT / OFL-1.1 / Apache-2.0 / GPL-3.0)
- [docs/06_ACCEPTANCE_TESTS.md](docs/06_ACCEPTANCE_TESTS.md) — 수용 테스트 결과 (`통과` / `미검증` 구분)
- [docs/FINAL_INTEGRATION_REPORT.md](docs/FINAL_INTEGRATION_REPORT.md) — 통합 검증 보고서
- [docs/TEXT_INTEGRATION.md](docs/TEXT_INTEGRATION.md) — 텍스트 마스킹 및 공통 Security Policy 이식 가이드
- [CLAUDE.md](CLAUDE.md) — Claude Code 작업 시 저장소 구조·검증·커밋 규칙
- [policy_packs/README.md](policy_packs/README.md) — Policy Pack 형식 및 컴파일 규칙
- [deploy/nginx/toolbox-three-tools.conf](deploy/nginx/toolbox-three-tools.conf) — 운영 Nginx `auth_request` 템플릿 (`toolbox.example.internal` placeholder)
