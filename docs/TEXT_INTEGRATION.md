# AI Text Masking, Shared Security Core & Adaptive Learning — 통합 및 사내 이식 가이드 (`TEXT_INTEGRATION.md`)

> **범위**: `text-masking` (`Category: security`, `Route: /tools/text-masking`), 순수 Python 공통 탐지 코어(`services/masking_core/`), 공통 Policy Manager, 7-모드 Rule Builder, Adaptive Learning, Masking Recipe, 대용량 스트리밍 Runtime(`services/large_file_runtime.py`), Agent CLI(`mask_text.py`), 그리고 `image-masking`과의 공통 계약(`contracts/policy.schema.json` v1.0 동결 호환 + v2 확장 계약)을 포괄합니다.

---

## 1. 아키텍처 및 보안 불변식 (Phase 3)

- **순수 Python Shared Masking Core (`tool-box-ad/services/masking_core/`)**:
  - FastAPI/HTTP, DB, UI 의존성이 전혀 없는 독립 모듈로 Text Masking, Image OCR Span 역매핑(`ocr_bridge.py`), 로컬 Agent CLI가 단일 코어를 공유합니다.
  - **Unicode 정규화 및 오프셋 역매핑 (`normalizer.py`)**: 전각 문자, 비표준 하이픈·중점, 제로폭 문자(`\u200b` 등), NFD 한글 자모 분리를 정규화한 뒤 `array('q')` 인덱스 투영 테이블로 원본 Python 코드포인트 `[start, end)`와 JS UTF-16 `[utf16_start, utf16_end)` 오프셋을 정확히 복원합니다.
  - **6대 영역 40종 내장 PII·인프라 탐지기 (`recognizers/pii_recognizers.py`)**: 개인식별(한국어/영문 이름, 주민등록번호, 외국인등록번호, 여권, 운전면허, 생년월일, 개인 ID), 연락처·주소(휴대/유선/국제전화, 이메일·`[at]` 난독화, 도로명·지번·상세주소, 우편번호), 금융(계좌, 예금주, Luhn+라벨 카드번호, 금융거래 라벨), 의료(환자명, 환자번호, 진단명, KCD/ICD-10 질병코드, 진료기록, 처방), 기업(사번, 조직, 직급, 내선, 사업자등록번호, 법인번호, 계약번호, 거래처), 인증·인프라(API Key, JWT, Bearer/Password/Secret/Session, PEM Private Key, 버전·OID 오탐 방지 IPv4/IPv6, MAC, 내부 URL/호스트/경로, DB 연결 문자열).
  - **필수(Mandatory) vs 선택(Optional) 보호**: 필수 규칙은 민감도를 `0`으로 낮추거나 개인 정책을 수정해도 절대 비활성화되지 않으며, LLM도 결정론적 필수 탐지 결과를 제거할 수 없습니다.
  - **중첩 Union Safety & 12종 변환 Operator (`span_resolver.py`, `operators.py`)**: 부분 노출 방지를 위한 `[min_start, max_end)` 합집합 병합 및 별표·지정문자·카테고리라벨·사용자라벨·삭제·부분마스킹·일관된 가명처리(체크섬 무효화)·무작위 합성·HMAC 토큰화·수치 범주화·날짜 일반화·컬럼 삭제를 지원합니다 (`forbid_partial_or_reversible=true` 카테고리는 부분 마스킹 및 가역 변환 원천 차단).
  - **사후 검증기 (`verifier.py`)**: 변환 결과 전체에 대해 결정론적 재탐지 및 삭제 컬럼 잔존 검사를 수행하고 실패 시 반출을 차단합니다.
- **무저장·무로그·수동 검토 초기화**:
  - 원문 텍스트, 마스킹 결과, 원본-가명 매핑, 원본 피드백 문자열은 평문 DB 및 로그에 절대 자동 저장하지 않습니다 (`Cache-Control: no-store`).
  - 입력·정책·탐지 모드·민감도·변환 방식·직접 편집 중 어느 하나라도 변경되면 수동 검토 체크박스(`humanReviewed`)가 즉시 무효화됩니다.

---

## 2. 이식 대상 파일 목록 (PORTING TARGET vs DEV HARNESS)

### 2.1 신규·확장 복사 대상 파일 (PORTING TARGET)

| 구분 | 경로 | 역할 |
| --- | --- | --- |
| **공통 계약 스키마** | `contracts/policy.schema.json` (v1.0 동결)<br>`contracts/policy.v2.schema.json`<br>`contracts/detection_result.v2.schema.json`<br>`contracts/ocr_span_mapping.v1.schema.json`<br>`contracts/policy_bundle.v1.schema.json` | v1.0 하위 호환 보장, v2 규칙/탐지 결과/OCR 역매핑/서명된 Policy Bundle 계약 |
| **Shared Masking Core** | `tool-box-ad/services/masking_core/*` | 순수 Python 정규화, 결정론·PII 탐지기, 12종 Operator, Score Fusion, v2→v1 컴파일러, OCR 브리지, Verifier |
| **원자적 프리셋·서비스** | `tool-box-ad/services/preset_catalog.py`<br>`tool-box-ad/services/rule_builder_service.py`<br>`tool-box-ad/services/learning_recipe_service.py`<br>`tool-box-ad/services/large_file_runtime.py`<br>`tool-box-ad/services/masking_policy_service.py`<br>`tool-box-ad/services/text_masking_service.py` | 중복 없는 35개 원자 규칙 기반 반도체 7종 + 업무 13종 프리셋, 7-모드 Rule Builder(50ms ReDoS 검사), 원문 무저장 Adaptive Learning & Recipe, 대용량 로컬 스트리밍 Runtime |
| **백엔드 모델·라우터** | `tool-box-ad/models/masking_policy.py`<br>`tool-box-ad/models/text_masking.py`<br>`tool-box-ad/api/masking_policies.py`<br>`tool-box-ad/api/text_masking.py` | 정책 버전·비교·복원·번들, Rule Builder, Learning, Recipe, 텍스트/표 마스킹 API |
| **DB 마이그레이션** | `tool-box-ad/migrations/20261219_add_text_masking_tool.sql`<br>`tool-box-ad/migrations/20261219_add_masking_policies.sql`<br>`tool-box-ad/migrations/20261220_add_phase3_policy_learning_recipes.sql` | MySQL 8.0 정책 버전 이력, 원문 무저장 피드백, 규칙 개선 후보, Masking Recipe 테이블 및 `policy_v2_json` 확장 |
| **프론트엔드 UI** | `tool-box/src/api/{maskingPolicyApi,textMaskingApi}.js`<br>`tool-box/src/features/masking-policy/{PolicyManagerView,RuleBuilderModal,WithMaskingPolicies,useMaskingPolicyOptions}.js`<br>`tool-box/src/features/text-masking/{TextMasking,TabularMaskingPane,LearningManagerView,textMaskingUtils}.js`<br>`tool-box/src/features/text-masking/TextMasking.css` | 전체 너비 3분할(접이식 좌측 정책 패널 + 원본/표 편집기 + 하이라이트 직접 클릭 결과 편집기), 공통 Policy Manager, Rule Builder, 학습 및 개선 탭 |
| **Agent Skill CLI** | `tool-box-ad/skills/text-masking/mask_text.py`<br>`tool-box-ad/skills/text-masking/SKILL.md` | `inspect`, `plan`, `execute`, `verify`, `scan`, `mask`, `policy-export`, `recipe` 서브커맨드 및 기존 위치 인자 완벽 하위 호환 |

### 2.2 공통 등록 파일 변경 사항 (독립 커밋 분리)

- `tool-box-ad/core/db.py`: 로컬 SQLite DEV HARNESS에 Phase 3 신규 테이블(`toolbox_masking_policy_versions`, `toolbox_masking_feedback`, `toolbox_masking_rule_candidates`, `toolbox_masking_recipes`) 및 `toolbox_masking_policies` 확장 컬럼(`scope`, `enabled`, `policy_v2_json`) 초기화 반영.
- `tests/test_backend_and_recipes.py`: 기본 시드 도구 순서 하위 집합 검증(`text-masking` 시드 공존 호환).

---

## 3. Image Masking (Codex) 연동 및 공통 계약 소비 방법

Image Masking 전용 파일이나 LiteIDP 코드를 전혀 수정하지 않고 즉시 연동됩니다(상세 명세: `docs/SHARED_MASKING_CONTRACT.md`, 검증 픽스처: `tests/fixtures/shared_masking_contracts/codex_contract_fixtures.json`).

1. **기존 v1.0 동결 계약 무수정 호환**:
   - 프론트엔드 `WithMaskingPolicies` / `GET /api/masking-policies/options` 및 백엔드 `PolicyResolver` / `resolve_policy_json_for_upstream()`은 20종 이상의 프리셋과 v2 확장 규칙을 자동으로 `<= 50 rules`, `<= 64 KB`, `version: "1.0"` JSON으로 패킹(`compile_policy_v2_to_v1_dict`)하여 반환합니다.
2. **Image OCR Span → BBox/Polygon 좌표 역매핑 (`ocr_bridge.py`)**:
   - `services.masking_core.map_ocr_blocks_to_regions(blocks, spans)`를 호출하면 다중 OCR 블록을 결합해 탐지한 `DetectionSpan`을 각 OCR 블록의 문자 비율 기반 바운딩 박스/폴리곤 영역(`contracts/ocr_span_mapping.v1.schema.json`)으로 정확히 역투영합니다.

---

## 4. 사내 운영 환경(Production) 이식 체크리스트

1. **MySQL 8.0 마이그레이션 순차 적용**:
   - `20261219_add_text_masking_tool.sql` → `20261219_add_masking_policies.sql` → `20261220_add_phase3_policy_learning_recipes.sql`
2. **필수 보안 시크릿 환경변수 설정**:
   - `TOOLBOX_ENV=production` (로컬 SQLite 하네스 및 Dev 로그인 자동 비활성화)
   - `MASKING_HMAC_SECRET`: HMAC 토큰화(`hmac_token`), Policy Bundle 서명 검증, 명시적 동의 피드백 암호화에 사용할 32자 이상 서버 전용 시크릿 볼트 키
   - 사내 실제 SSO 및 관리자 Role(`user.role == "admin"`) 의존성으로 `core.auth_dev.get_current_user` 교체 (전사 필수 정책 `corporate_mandatory` 수정은 관리자 Role에만 허용됨)
3. **사내 승인 Semantic LLM 게이트웨이 연결 (선택적 AI 정밀 탐지용)**:
   - `MASKING_LLM_BASE_URL` (사내 승인 엔드포인트만 허용), `MASKING_TEXT_MODEL`, `MASKING_LLM_KEY`, `MASKING_LLM_MAX_TOKENS_BUDGET`(기본 `6000`), `MASKING_LLM_TIMEOUT_SEC`(기본 `25`). 미설정 시 UI와 API가 정직하게 `LLM 미연결 (결정론 폴백)` 상태를 표시합니다.
4. **합성 사전 → 사내 보안 사전 교체**:
   - `services/preset_catalog.py`의 모든 프로젝트명·설비 코드·고객사명은 공개 개발용 100% 합성 데이터이므로, 사내 반입 후 보안팀 승인 실제 코드 사전으로 교체하거나 관리자 전사 필수 정책으로 등록하십시오.
