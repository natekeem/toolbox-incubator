# Policy Schema 확장 설계 제안서 (`POLICY_SCHEMA_V2_PROPOSAL.md`)

> **원칙**: 현재 Text Masking과 LiteIDP Image Masking 간 공유 중인 `liteidp/masking-kit/contracts/policy.schema.json` (**v1.0**)은 동결 계약(`additionalProperties: false`, `version: "1.0"`)이므로 **절대 수정하지 않습니다**.
> 본 문서는 Phase 2 벤치마크(오탐·미탐·보안 우회 평가)에서 실측된 한계를 해결하기 위해 차기 버전(**v1.1 / v2.0**)에서 하위 호환성을 유지하며 도입할 수 있는 스키마 확장안을 제안합니다.

---

## 1. 현행 v1.0 계약 유지 및 Policy Pack 컴파일 전략

현재 구현된 `policy_packs/` 아키텍처는 **2계층 분리(Two-Tier Compilation)** 방식을 사용합니다.

1. **Authoring 계층 (`policy_packs/pack.schema.json`)**:
   - 보안 담당자가 규칙별 `purpose`(탐지 목적), `sensitivity_tier`(민감 등급), `context_conditions`(문맥 조건), `known_exceptions`(예외 조건), `unit_tests`(자체 검증 케이스)를 함께 관리합니다.
2. **Runtime Wire 계층 (`contracts/policy.schema.json` v1.0)**:
   - `benchmarks/policy_pack_loader.py`의 `compile_pack_to_v1_policy()`가 거버넌스 필드를 제거하고 순수 v1.0 JSON(`version: "1.0"`, `rules <= 50`)으로 컴파일하여 Text Masking과 LiteIDP Image Masking에 동일하게 공급합니다.

이 구조만으로도 거버넌스·테스트 관리는 즉시 해결되나, **런타임 엔진의 정밀도(Precision)와 우회 방어력(Recall)**을 추가로 끌어올리려면 아래 5가지 런타임 필드 확장이 유효합니다.

---

## 2. 차기 스키마(`version: "2.0"`) 주요 확장 제안 항목

### 2.1 유니코드 및 공백 정규화 전처리 옵션 (`normalization`)
- **배경 (벤치마크 미탐 원인)**: 전각 문자(`ＰＲＯＪＥＣＴ－ＡＬＰＨＡ`), 제로폭 공백(`U+200B`), 한글 자모 분리(NFD) 입력 시 원문 코드포인트 기준 정규식/키워드가 우회될 수 있습니다.
- **제안 필드 (Policy 상위 또는 Rule 단위)**:
  ```json
  "normalization": {
    "unicode_form": "NFKC",
    "strip_zero_width": true,
    "collapse_inline_whitespace": false
  }
  ```
- **주의 사항**: 정규화된 문자열에서 매칭한 뒤 반드시 **원본 코드포인트 인덱스 역매핑 테이블(Index Projection Map)**을 통해 원본 `[start, end)` 및 UTF-16 오프셋을 복원해야 합니다.

### 2.2 다중 줄 컨텍스트 윈도우 (`context_window_lines` / `proximity_keywords`)
- **배경 (벤치마크 미탐 원인)**: 현행 v1.0 `context` 규칙은 매칭된 키워드와 **동일한 줄(`\n` 내부)**만 마스킹하므로, 아래와 같이 줄바꿈으로 분리된 표/마크다운에서 다음 줄 수치가 누락됩니다.
  ```text
  Recipe:
    940C, N2 1200 sccm, 35 Torr
  ```
- **제안 필드 (`Rule`)**:
  - `context_follow_lines`: `integer` (`default: 0`, `minimum: 0`, `maximum: 5`) — 헤더만 단독 줄에 있을 때 직후 N개 들여쓰기/연속 줄까지 마스킹 확장
  - `required_proximity_terms`: `array[string]` — 반경 K자 이내에 보조 단서(예: `%`, `sccm`, `Torr`, `WSPM`)가 함께 존재할 때만 매칭하여 오탐(FP) 억제

### 2.3 규칙별 예외 패턴 (`allowlist_patterns` / `exclude_values`)
- **배경 (벤치마크 오탐 원인)**: 문서 내 플레이스홀더(`RCP-EXAMPLE-000`, `010-0000-0000`, `127.0.0.1`, `192.168.0.1`)나 공개 표준 번호(`AEC-Q100`, `JESD22-A104`)가 광범위 정규식(`builtin.ip` 등)에 의해 과잉 마스킹됩니다.
- **제안 필드 (`Rule`)**:
  ```json
  "exclude_values": ["127.0.0.1", "0.0.0.0"],
  "exclude_pattern": "^RCP-(?:EXAMPLE|SAMPLE|TEMPLATE)-"
  ```
  *(실행 코드가 아닌 고정 리터럴 및 타임아웃 제한 정규식만 허용)*

### 2.4 규칙 예산 확장 및 계층형 우선순위 (`maxItems: 50` → `200`, `severity`)
- **배경**: 8개 이상의 반도체 기술보호 도메인(공정·수율·설비·과제·일정·품질·생산량·고객사)과 개인 규칙을 동시 조합하면 50개 상한에 빠르게 도달합니다.
- **제안**:
  - `Policy.rules.maxItems`: `50` → `200` (직렬화 크기 상한 `64KB`는 그대로 유지)
  - `Rule.severity`: `"critical" | "high" | "medium" | "advisory"` — UI 검토 화면에서 고위험 항목 우선 정렬 및 `critical` 항목 해제 시 경고 표시

### 2.5 퍼지/오탈자 허용 사전 매칭 (`max_edit_distance`)
- **배경 (벤치마크 미탐 원인)**: 회의록·메신저 초안의 오탈자(예: `PROJEC-ALPHA`, `Prime Yeild: 84.2%`)에서 정확 문자열 일치가 실패합니다.
- **제안**: 길이 8자 이상 고유 코드명에 한해 선택적 `max_edit_distance: 1` (제한된 Levenshtein 오토마타, C-레벨 시간 상한 유지) 지원.

---

## 3. 하위 호환 마이그레이션 전략 (Zero-Downtime)

1. **Dual-Version 협상**: LiteIDP `/utils/image_masking`이 v2.0을 지원하기 전까지 `PolicyResolver.resolve_wire_json(..., target_version="1.0")`을 기본값으로 유지하여 LiteIDP로는 항상 v1.0 호환 필드만 직렬화합니다.
2. **사내 보안팀 거버넌스 검토**: 예외 패턴(`exclude_pattern`)은 악의적 마스킹 우회 통로가 될 수 있으므로, 일반 사용자 인라인 정책에서는 금지하고 **서명된 관리자 Policy Pack에서만 허용**하도록 권한을 분리해야 합니다.
