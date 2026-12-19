# Shared Security Policy Pack Directory (`policy_packs/`)

이 디렉터리는 동결된 런타임 와이어 계약(`liteidp/masking-kit/contracts/policy.schema.json` **v1.0**)을 전혀 수정하지 않고, 보안 정책의 **탐지 목적(`purpose`), 긍정/부정 예시(`positive_examples` / `negative_examples`), 문맥 의존 조건(`context_conditions`), 예외 기준(`known_exceptions`), 단위 검증 사례(`unit_tests`)**를 버전 단위로 관리하기 위한 **Authoring-to-Wire 컴파일 구조**입니다.

> **보안 원칙**: 공개 저장소이므로 이 디렉터리의 모든 프리셋과 규칙(`semi_synthetic_enterprise_v1`)은 **100% 가상(Synthetic) 반도체 시나리오**만 포함합니다. 실제 사내 코드명, 설비 번호, 공정 레시피, 고객사명은 절대 포함하지 않습니다.

## 디렉터리 구조

```text
policy_packs/
  README.md
  pack.schema.json                         # Authoring 메타데이터 검증 스키마
  semi_synthetic_enterprise_v1/
    pack.manifest.json                     # 팩 버전, 대상 도메인 모듈 순서, 규칙 예산(<=50)
    domains/
      01_process_recipe.json               # 공정 Recipe 및 공정 조건
      02_yield_defect.json                 # 수율 및 불량률
      03_equipment_facility.json           # 장비 및 설비 식별 정보
      04_product_project.json              # 제품 및 프로젝트 식별 정보
      05_unpublished_schedule.json         # 미공개 기술 개발 일정
      06_quality_capa.json                 # 품질 문제 및 개선 활동
      07_production_capacity.json          # 생산량 및 제조 성능
      08_customer_supplier.json            # 고객 및 공급업체 정보
    tests/
      pack_smoke_cases.json                # 팩 통합 스모크 테스트 픽스처
```

## 컴파일 및 모드별 추출 (`benchmarks/policy_pack_loader.py`)

- `compile_pack_to_v1_policy(pack, mode)`는 거버넌스 메타데이터(`purpose`, `context_conditions`, `known_exceptions`, `unit_tests`)를 제거하고 **동결된 `policy.schema.json` v1.0**과 100% 호환되는 `Policy` JSON(`version: "1.0"`, `rules <= 50`)을 생성합니다.
- 생성된 v1.0 JSON은 **Text Masking** (`/api/text-masking/mask`)과 **LiteIDP Image Masking** (`/utils/image_masking`) 양쪽에서 수정 없이 동일하게 소비됩니다.
