# Shared Masking Core & Policy Contract Guide (`SHARED_MASKING_CONTRACT.md`)

> **목적**: Text Masking, Image Masking(Codex / LiteIDP), 그리고 Local Agent Runtime이 100% 동일한 보안 정책과 탐지 계약을 사용하도록 보장하는 명세서입니다.

---

## 1. 하위 호환성 원칙 (`v1.0` 동결 유지 + `v2.0` 확장 컴파일러)

1. **`contracts/policy.schema.json` (v1.0) 불변 보장**:
   - LiteIDP Image Masking(`/utils/image_masking`) 및 `api/image_masking.py`가 소비하는 `Policy` (`version: "1.0"`, `rules <= 50`, `<= 64 KB`, `additionalProperties: false`)는 단 한 줄도 무단 변경하지 않습니다.
   - `GET /api/masking-policies/options`, `PolicyResolver.resolve()`, `PolicyResolver.resolve_wire_json()`, `WithMaskingPolicies` 모두 기존 v1.0 계약을 그대로 반환합니다.
   - 15개 이상의 프리셋이 동시에 조합될 때(`preset.semi-all-bundle` 등)에도 `PolicyCompiler.compile_to_v1()`가 동일 카테고리·타입의 규칙을 안전하게 병합하고 `label_value` / `fuzzy` 확장 규칙을 v1.0 호환 `regex` / `keyword`로 다운컴파일하여 항상 `rules <= 50`, `bytes <= 65,536`을 보장합니다.

2. **`contracts/policy.v2.schema.json` (v2.0) 확장 계약**:
   - `label_value`, `schema`, `fuzzy` 규칙 타입과 `mandatory`, `severity`, `context_follow_lines`, `required_proximity_terms`, `negative_context_terms`, `exclude_values`, `exclude_pattern`, `forbid_partial_or_reversible` 필드를 지원합니다.
   - Text Masking, Shared Masking Core, Policy Manager, Rule Builder, Masking Recipe, Agent CLI는 v2.0 전체 메타데이터를 직접 활용하며, 외부 v1.0 소비자에게는 항상 `compile_to_v1()` 결과를 공급합니다.

---

## 2. Shared Masking Core 순수 파이썬 API (`services.masking_core`)

HTTP(FastAPI), DB(SQLite/MySQL), UI 의존성이 전혀 없는 순수 파이썬 패키지입니다.

### 2.1 텍스트 분석 및 마스킹
```python
from services.masking_core.engine import SharedMaskingEngine

engine = SharedMaskingEngine()
analysis = await engine.analyze(
    text=raw_text,
    policy_v2=policy_v2,
    mode="fast",          # "fast" | "balanced" | "ai_precision"
    sensitivity=65,       # 0..100 UI threshold (mandatory rules are NEVER disabled)
    operator_config=op_cfg,
)
```

모든 `detections` 항목(`contracts/detection_result.v2.schema.json`)은 **원본 민감 문자열을 절대 포함하지 않으며**, 다음 필드를 보장합니다:
- `id` / `detection_id`: 안정적 식별자 (`det-1`, ...)
- `rule_id` / `rule_ids`: 트리거된 대표 규칙 및 전체 규칙 목록
- `category` / `categories`: 대표 카테고리 및 병합된 카테고리 목록
- `source` / `sources`: `regex`, `keyword`, `context`, `label_value`, `schema`, `fuzzy`, `pii_recognizer`, `ner`, `semantic_llm`, `manual`
- `start`, `end` (`codepoint_start`, `codepoint_end`): **원본 문자열 기준** Python 유니코드 코드포인트 `[start, end)` (NFKC/전각/제로폭/NFD 자모 정규화 후에도 역매핑 테이블을 통해 원본 오프셋 100% 복원)
- `utf16_start`, `utf16_end`: **원본 문자열 기준** JavaScript UTF-16 코드유닛 `[utf16_start, utf16_end)`
- `confidence_type` 및 `confidence_score`: `verified_checksum` / `deterministic_pattern` / `contextual_rule` / `fuzzy_match` / `ner_model` / `semantic_llm` / `manual`
- `mandatory`, `forbid_partial_or_reversible`, `requires_review`
- `policy_version`, `detector_version`

### 2.2 Codex / Image Masking OCR Span → BBox 역매핑 어댑터 (`ocr_bridge.py`)
OCR 블록 배열(`[{block_id, text, bbox, char_boxes?}]`)을 전달하면 줄 간 문맥(라벨이 윗줄, 값이 아랫줄인 경우 포함)을 유지한 채 탐지를 수행하고 `pixel_xyxy_exclusive` 좌표계 `[x1, y1, x2, y2]` 영역으로 정확히 역매핑합니다.

```python
from services.masking_core.ocr_bridge import map_ocr_blocks_to_regions

ocr_result = map_ocr_blocks_to_regions(
    ocr_blocks=[
        {"block_id": "b1", "text": "사번: EMP-2026-0412", "bbox": [40, 80, 380, 112]},
    ],
    image_width=800,
    image_height=400,
    policy_v2=policy_v2,
    padding_px=4,
)
# ocr_result["regions"] -> [{"id": "reg-1", "category": "employee_id", "bbox": [...], "sources": [...], "rule_ids": [...]}]
```

- 검증용 Fixture: `tests/fixtures/shared_masking_contracts/codex_contract_fixtures.json`
