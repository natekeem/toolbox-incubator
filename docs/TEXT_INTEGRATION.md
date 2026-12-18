# AI Text Masking & Shared Security Policy — 통합 및 사내 이식 가이드 (`TEXT_INTEGRATION.md`)

> **범위**: `text-masking` (`Category: security`, `Route: /tools/text-masking`) 및 `image-masking`과 공통으로 사용하는 **Shared Security Policy** (`contracts/policy.schema.json` v1.0 동결 계약) 통합·이식 명세서입니다.

---

## 1. 아키텍처 및 보안 경계 요약

- **실행 경로**: 텍스트 마스킹(`POST /api/text-masking/mask`, `/detect`)은 LiteIDP를 경유하지 않고 **ToolBox Backend (`tool-box-ad`)에서 직접 실행**됩니다.
- **하이브리드 4종 규칙 엔진**:
  1. `keyword` — 길이 역순 이스케이프 리터럴 사전 매칭
  2. `regex` — C-레벨 `regex` 엔진 `timeout=0.05`초(50ms) 강제 적용 (ReDoS 차단, 사용자 실행 코드 0건)
  3. `context` — 트리거 어구 포함 시 개행(`\n`) 기준 **해당 줄 전체** 마스킹
  4. `semantic` — 번호가 고정된 세그먼트(`TextSegment`) ID 기반 OpenAI 호환 내부 LLM 분류 → 정확 부분 문자열 오프셋 매핑, 불확실 시 **세그먼트 전체 보수적 마스킹** (`whole_segment_fallback=true`)
- **오프셋 정확성**: Python 유니코드 코드포인트 `[start, end)`와 JavaScript UTF-16 코드유닛 `[utf16_start, utf16_end)` 오프셋을 동시에 계산·반환하여 한글, 멀티라인(CRLF/LF), 마크다운/코드블록, 이모지(서로게이트 쌍 `🚀`, `👨‍🔬`)에서도 오프셋 밀림 없이 역방향(뒤→앞) 치환합니다.
- **무저장·무로그·검토 필수**:
  - 원문 텍스트, 세그먼트, LLM 응답, 마스킹 결과는 DB 및 애플리케이션 로그에 절대 기록하지 않습니다 (`Cache-Control: no-store`).
  - 모든 응답은 `requires_review: true`, `automated_release_allowed: false`를 반환하며, `status="partial"` 또는 HTTP 오류 발생 시 CLI 및 자동 파이프라인 반출을 즉시 차단합니다.

---

## 2. 이식 대상 파일 목록 (PORTING TARGET vs DEV HARNESS)

### 2.1 신규 복사 대상 파일 (PORTING TARGET)

| 구분 | 경로 | 역할 |
| --- | --- | --- |
| **백엔드 모델** | `tool-box-ad/models/masking_policy.py`<br>`tool-box-ad/models/text_masking.py` | `policy.schema.json` v1.0 엄격 검증(`extra='forbid'`), CRUD/조합/텍스트 마스킹 요청 스키마 |
| **백엔드 서비스** | `tool-box-ad/services/masking_rules.py`<br>`tool-box-ad/services/masking_policy_service.py`<br>`tool-box-ad/services/text_masking_service.py` | `masking-kit` 호환 규칙 평가기, 가상 반도체 프리셋 4종, 사용자별 정책 CRUD·소유권 검증·가산 조합(`PolicyResolver`), 하이브리드 텍스트 마스킹 엔진 |
| **백엔드 라우터** | `tool-box-ad/api/masking_policies.py`<br>`tool-box-ad/api/text_masking.py` | `/api/masking-policies/*` 및 `/api/text-masking/{mask,detect}` (`CommonResponse` 래퍼) |
| **DB 마이그레이션** | `tool-box-ad/migrations/20261219_add_text_masking_tool.sql`<br>`tool-box-ad/migrations/20261219_add_masking_policies.sql` | MySQL 8.0 `tool_registry` 등록(`sort_order=190`) 및 `toolbox_masking_policies` DDL |
| **프론트 API** | `tool-box/src/api/maskingPolicyApi.js`<br>`tool-box/src/api/textMaskingApi.js` | 공통 정책 CRUD/조합/옵션 API 클라이언트 및 텍스트 마스킹 API 클라이언트 |
| **프론트 공통 정책 UI** | `tool-box/src/features/masking-policy/MaskingPolicyPanel.js`<br>`tool-box/src/features/masking-policy/MaskingPolicyPanel.css`<br>`tool-box/src/features/masking-policy/useMaskingPolicyOptions.js`<br>`tool-box/src/features/masking-policy/WithMaskingPolicies.js` | 프리셋 다중 선택, 4종 규칙 빌더, 개인 정책 저장/수정/삭제, Image/Text 공용 정책 어댑터 (`.js` 전용, 라이트 테마, 인라인 스타일 0건) |
| **프론트 Text Masking** | `tool-box/src/features/text-masking/TextMasking.js`<br>`tool-box/src/features/text-masking/TextMasking.css`<br>`tool-box/src/features/text-masking/textMaskingUtils.js` | `/tools/text-masking` 메인 화면, UTF-16 인라인 하이라이트, 탐지 개별 토글, 수동 어구 추가, 검토 확인 게이트 |
| **Agent Skill CLI** | `tool-box-ad/skills/text-masking/SKILL.md`<br>`tool-box-ad/skills/text-masking/mask_text.py` | 환경변수 토큰 기반 `--detect-only` 및 `--reviewed` 수동 검토 게이트 CLI |

### 2.2 공통 등록 파일 변경 사항 (별도 커밋 분리)

- `tool-box-ad/requirements.txt`: `regex>=2024.7` 추가
- `tool-box-ad/app.py`: `from api import masking_policies, text_masking` 및 `application.include_router(masking_policies.router)`, `application.include_router(text_masking.router)` 정적 등록
- `tool-box-ad/core/db.py`: 로컬 DEV HARNESS SQLite용 `SEED_TOOLS`(`text-masking`) 및 `toolbox_masking_policies` 테이블 초기화 추가
- `tool-box/src/App.js`: `/tools/text-masking` 보호 라우트(`<ProtectedRoute><TextMasking /></ProtectedRoute>`) 등록

---

## 3. Image Masking과의 공통 Security Policy 통합 방법

공통 정책 시스템은 `liteidp/masking-kit/contracts/policy.schema.json` (v1.0)을 단일 동결 계약으로 사용하며 프론트엔드와 백엔드 양쪽 어댑터를 모두 제공합니다.

### 3.1 프론트엔드 통합 (`ImageMasking` `{id, name, value}` 계약)

`ImageMasking` 컴포넌트는 `policies = [{ id, name, value }]` prop을 받아 `JSON.stringify(policy.value)`를 전송합니다. `App.js`에서 `ImageMasking` 전용 파일을 수정하지 않고 아래와 같이 래핑하면 사용자의 개인 저장 정책 + 가상 반도체 프리셋 + 기본 정책이 즉시 연동됩니다.

```javascript
import ImageMasking from './features/image-masking/ImageMasking';
import WithMaskingPolicies from './features/masking-policy/WithMaskingPolicies';

// Route element:
<ProtectedRoute>
  <WithMaskingPolicies Component={ImageMasking} />
</ProtectedRoute>
```

또는 `GET /api/masking-policies/options` (`maskingPolicyApi.getPolicyOptions()`)를 직접 호출하면 모든 항목의 `value`가 LiteIDP `Policy.model_validate_json()`을 100% 통과하는 조합 완료 JSON 객체로 반환됩니다.

### 3.2 백엔드 통합 (`PolicyResolver` 어댑터)

백엔드 `api/image_masking.py`에서 저장된 `policy_id`나 `preset_ids`, 혹은 인라인 `policy` 문자열을 조합·검증한 뒤 LiteIDP로 전달할 때는 `services.masking_policy_service`의 `resolve_policy_json_for_upstream` 또는 `PolicyResolver`를 호출합니다.

```python
from services.masking_policy_service import resolve_policy_json_for_upstream

validated_wire_json = resolve_policy_json_for_upstream(
    user,
    policy_json_str=policy,
    preset_ids=preset_ids,
    policy_ids=policy_ids,
    include_user_defaults=False,
)
# validated_wire_json is guaranteed <= 64KB and strictly valid against contracts/policy.schema.json v1.0
```

---

## 4. 사내 운영 환경(Production) 이식 절차

1. **Python 의존성 추가**: 운영 백엔드 이미지에 `regex>=2024.7` 설치.
2. **MySQL 스키마 적용**:
   - `tool-box-ad/migrations/20261219_add_text_masking_tool.sql`
   - `tool-box-ad/migrations/20261219_add_masking_policies.sql`
3. **사내 표준 모듈 import 교체**:
   - `api/masking_policies.py`, `api/text_masking.py`: `from core.auth_dev import get_current_user` → 사내 ToolBox 실인증 의존성으로 교체
   - `services/masking_policy_service.py`: `core.db` (`execute_query`, `execute_insert`, `execute_update`), `core.stats` (`record_complete`) → 사내 MySQL/통계 헬퍼로 교체 및 `TOOLBOX_ENV=production` 설정(SQLite 자동 초기화 비활성화)
   - `api/text_masking.py`: `core.rate_limit`, `core.stats` (`record_api_run`), `services.tool_registry_service` (`is_tool_active`) → 사내 운영 모듈로 연결
4. **사내 승인 내부 LLM 엔드포인트 연결 (Semantic Rule용)**:
   - `MASKING_LLM_BASE_URL`: 사내 승인된 OpenAI 호환 추론 게이트웨이 루트 URL (`https://...`, 외부 미승인 클라우드 연결 금지)
   - `MASKING_TEXT_MODEL`: 사내 승인 텍스트 분류 모델명
   - `MASKING_LLM_KEY`: 시크릿 볼트/환경변수로 주입
   - `MASKING_LLM_TIMEOUT_SEC`: 기본 `30`초 (운영 SLA에 맞게 조정)
5. **가상 프리셋 교체**:
   - `services/masking_policy_service.py`의 `SYNTHETIC_PRESETS`는 공개 저장소용 100% 가상 예시입니다. 사내 반입 후 보안팀이 승인한 실제 프로젝트/설비/공정 분류 사전으로 교체하십시오.

---

## 5. 사내 이식 시 추가 확인이 필요한 운영 계약 (Unknown Production Contracts)

- **외부/CLI API Key 인증 헤더 규격**: 인큐베이터 `core/auth_dev.py`는 `Authorization: Bearer <token>` 및 `tb_session` 쿠키만 제공합니다. 사내 운영 ToolBox의 개인별 API Key 발급 시스템이 별도 헤더(예: `X-ToolBox-Api-Key`) 또는 별도 FastAPI 의존성(`get_api_or_sso_user`)을 사용하는 경우 라우터 의존성과 CLI 환경변수(`TOOLBOX_API_KEY_HEADER`)를 해당 규격에 맞추어야 합니다.
- **MySQL JSON 컬럼 반환 타입**: 사내 `core.db.execute_query` 드라이버(PyMySQL / mysqlclient)가 `JSON` 컬럼을 `str`로 반환하는지 `dict`/`list`로 역직렬화해 반환하는지 확인하십시오 (`masking_policy_service._row_to_saved_policy`는 `str`과 `dict`/`list` 양쪽을 모두 처리하도록 방어 구현되어 있습니다).
- **전사 강제 정책(Mandatory Corporate Policy) 거버넌스**: 현재 `BUILTINS` 외에 관리자 전용 전사 강제 규칙 테이블이 필요한 경우 사내 관리자 권한 모델 확정 후 레이어 0으로 확장할 수 있습니다.
