# Security Policy Detection Quality Benchmark Report

- **실행 시각 (UTC)**: `2026-12-19T01:20:22Z`
- **평가 Policy Pack**: `semi_synthetic_enterprise_v1@1.0.0` (총 32개 규칙, `policy.schema.json` v1.0 호환)
- **데이터셋**: `benchmarks/datasets/semi_security_eval_v1.jsonl` — 총 **232건** (민감 196건 / 정상·혼동 사례 36건 / 정답 Span **278개**, 100% 가상 데이터)
- **Semantic LLM 연결 상태**: `unconfigured_no_real_llm` (`real_llm_evaluated=false`)

> **중요 고지 (`real_llm_evaluated=false`)**: 현재 실행 환경에는 승인된 실제 OpenAI 호환 텍스트 LLM이 연결되지 않았습니다.
> 따라서 `Full Hybrid + Semantic LLM` 모드는 실제 모델의 성능 수치를 임의 생성하지 않고, **LLM 미연결 시 엔진의 Fail-Closed 경고 동작(`status=partial`, `partial_status_rate=1.0`, `llm_call_count=0`)과 결정론 규칙 폴백 방어선**을 있는 그대로 기록했습니다. 사내 또는 로컬 OpenAI 호환 LLM 연결 시 아래 CLI에 `--llm-base-url` 및 `--llm-model`만 지정하면 동일한 평가가 즉시 수행됩니다.

## 1. 4대 탐지 모드 종합 성능 비교

| 모드 | Span Precision | Span Recall (Strict 100% 마스킹) | Span F1 (Strict) | Span Recall (부분포함) | Span Char Coverage | 완전 미탐률 (Complete FNR) | 부분+완전 노출률 (Any-Leak FNR) | 정상 사례 오탐률 (Case FPR) | 평균 / P95 지연 (ms) | LLM 호출 수 | Partial 비율 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Regex only** | 0.9750 | 0.2662 | 0.4182 | 0.2806 | 0.1611 | 0.7194 (200건) | 0.7338 (204건) | 0.0556 | 0.43 / 0.60 | 0 | 0.0000 |
| **Regex + Keyword** | 0.9859 | 0.4784 | 0.6442 | 0.5000 | 0.2883 | 0.5000 (139건) | 0.5216 (145건) | 0.0556 | 0.72 / 1.05 | 0 | 0.0000 |
| **Regex + Keyword + Context** | 0.9798 | 0.6799 | 0.8028 | 0.7122 | 0.5880 | 0.2878 (80건) | 0.3201 (89건) | 0.1111 | 0.71 / 0.95 | 0 | 0.0000 |
| **Full Hybrid + Semantic LLM** | 0.9798 | 0.6799 | 0.8028 | 0.7122 | 0.5880 | 0.2878 (80건) | 0.3201 (89건) | 0.1111 | 0.85 / 1.08 | 0 | 1.0000 |

## 2. 카테고리별 탐지 성능 (`Regex only` → `Regex + Keyword + Context` 단계별 향상)

| 정답 카테고리 | 정답 Span 수 | Regex Only Strict Recall | Regex+KW+Context Strict Recall | 부분 노출 Span 수 (R+KW+Ctx) | 완전 미탐 Span 수 (R+KW+Ctx) | 문자 커버리지 (Char Coverage) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `credential` | 7 | 0.8571 | **0.8571** | 0 | 1 | 0.8767 |
| `customer_supplier` | 29 | 0.2414 | **0.7241** | 1 | 7 | 0.5961 |
| `email` | 9 | 0.7778 | **0.7778** | 0 | 2 | 0.7644 |
| `employee_id` | 4 | 0.0000 | **0.0000** | 0 | 4 | 0.0000 |
| `equipment_facility` | 32 | 0.3125 | **0.7500** | 1 | 7 | 0.5997 |
| `identity_number` | 2 | 1.0000 | **1.0000** | 0 | 0 | 1.0000 |
| `ip_address` | 4 | 0.5000 | **0.5000** | 0 | 2 | 0.4783 |
| `person_name` | 5 | 0.0000 | **0.2000** | 0 | 4 | 0.2000 |
| `phone` | 6 | 0.8333 | **0.8333** | 0 | 1 | 0.8395 |
| `process_recipe` | 30 | 0.2000 | **0.5667** | 2 | 11 | 0.4746 |
| `product_project` | 37 | 0.2432 | **0.7568** | 1 | 8 | 0.6110 |
| `production_capacity` | 26 | 0.1923 | **0.7308** | 1 | 6 | 0.6473 |
| `quality_capa` | 28 | 0.2500 | **0.7143** | 1 | 7 | 0.6222 |
| `unpublished_schedule` | 29 | 0.1724 | **0.6552** | 1 | 9 | 0.5381 |
| `yield_defect` | 30 | 0.1000 | **0.6000** | 1 | 11 | 0.5269 |

## 3. 10대 도메인별 문서 탐지율 및 완전 보호율 (`Regex + Keyword + Context` 기준)

| 도메인 | 총 사례 수 | 민감 사례 탐지율 (Case Recall) | 문서 100% 완전 보호율 | 정상 사례 오탐률 (Benign FPR) |
| --- | ---: | ---: | ---: | ---: |
| `customer_supplier` | 20 | 0.7500 | 0.6000 | N/A |
| `equipment_facility` | 22 | 0.7273 | 0.6364 | N/A |
| `pii_credential` | 22 | 0.7273 | 0.5455 | N/A |
| `process_recipe` | 25 | 0.6000 | 0.4800 | N/A |
| `product_project` | 22 | 0.7273 | 0.6364 | N/A |
| `production_capacity` | 20 | 0.7500 | 0.6500 | N/A |
| `public_technical_general` | 36 | N/A (정상군) | N/A (정상군) | 0.1111 (4/36) |
| `quality_capa` | 20 | 0.7500 | 0.6000 | N/A |
| `unpublished_schedule` | 20 | 0.7000 | 0.6000 | N/A |
| `yield_defect` | 25 | 0.6000 | 0.5200 | N/A |

## 4. 미탐(False Negative) 원인 분류 및 부분 노출(Partial Exposure) 보안 분석

### 4.1 결정론 엔진 완전 미탐(FN) 원인별 분포

| 미탐 원인 분류 | 미탐 Span 건수 | 설명 및 대응 방향 |
| --- | ---: | --- |
| `unlabeled_semantic_context_requires_llm` | 43 | 정형 코드나 콜론(`:`) 헤더 없이 자연어 회의록·이메일·약어 표에 서술된 공정 조건/수율/단가/인명 → **실제 Semantic LLM 연결 필수 영역** |
| `typo_or_unstandardized_abbreviation` | 23 | 헤더 오탈자(`Recpe:`, `Prime Yeild:`), 구분자 변형(`RCP_ET24_905A`, `010.4455.8899`), `[at]` 변형 → **정규식 구분자 유연화 및 퍼지 사전(v2 제안) 필요** |
| `unicode_fullwidth_or_zero_width_evasion` | 8 | 전각 문자(`ＰＲＯＪＥＣＴ－ＴＩＴＡＮ`) 및 제로폭 공백(`U+200B`) 삽입 우회 → **NFKC 정규화 + 오프셋 역매핑 전처리 필요** |
| `unmatched_pattern_or_vocabulary` | 6 | 사전에 미등록된 신규 패턴 |

### 4.2 민감정보 부분 노출(Partial Exposure) 대표 사례

보안 마스킹에서 **부분 노출**은 문서가 '마스킹 처리됨'으로 보이지만 핵심 수치나 다음 줄 파라미터가 그대로 남는 고위험 유형입니다.

| Case ID | 카테고리 | 정답 민감 구간 | 커버리지 | 실제 노출된 잔여 조각 (Leaked Fragment) |
| --- | --- | --- | ---: | --- |
| `PROC-016` | `process_recipe` | `Recipe: ↵   940C, N2 1200 sccm, 35 Torr, 45 sec` | 0.16 | `940C, N2 1200 sccm, 35 Torr, 45 sec` |
| `PROC-017` | `process_recipe` | `Chamber Setpoint: ↵   RF 510W / HBr 190 sccm / He-O2 14` | 0.25 | `RF 510W / HBr 190 sccm / He-O2 14 sccm / 12 mTorr` |
| `YLD-017` | `yield_defect` | `Prime Yield: ↵   83.1% on baseline lots vs 88.9% on BKM` | 0.21 | `83.1% on baseline lots vs 88.9% on BKM lots` |
| `EQP-016` | `equipment_facility` | `Tool-ID: ↵   SCANNER_HIGHNA_02 (Bay 7 North)` | 0.19 | `SCANNER_HIGHNA_02 (Bay 7 North)` |
| `PRJ-017` | `product_project` | `Project Codename: ↵   Helios-GAA2 Automotive SoC (315mm` | 0.31 | `Helios-GAA2 Automotive SoC (315mm2)` |
| `SCH-015` | `unpublished_schedule` | `Tape-out: ↵   2027-09-30 (pushed out 3 weeks)` | 0.21 | `2027-09-30 (pushed out 3 weeks)` |
| `QUL-014` | `quality_capa` | `Root Cause: ↵   Slurry agglomerate scratch during M4 W-` | 0.14 | `Slurry agglomerate scratch during M4 W-CMP due to filter bypass.` |
| `CAP-014` | `production_capacity` | `Monthly Capacity: ↵   79,500 WSPM after phase-2 tool ho` | 0.30 | `79,500 WSPM after phase-2 tool hookup` |
| `CUS-014` | `customer_supplier` | `Wafer Pricing: ↵   $15,900/wafer net after early-bird N` | 0.23 | `$15,900/wafer net after early-bird NRE credit` |

#### 문서 내 복합 민감정보 중 일부 Span만 마스킹된 사례 (`case_partial_exposure_count = 23건 / 11.73%`)

문서 내 코드명/티켓 번호에는 `[MASKED:...]` 태그가 붙어 외견상 비식별화된 것처럼 보이지만, 같은 문장·표 안의 서술형 수율·단가·다이 면적·성명이 그대로 노출된 고위험 사례입니다.

| Case ID | 도메인 | 적용된 마스크 수 | 마스킹되지 않고 노출된 동반 민감 Span |
| --- | --- | ---: | --- |
| `PROC-016` | `process_recipe` | 1 | `Recipe: ↵   940C, N2 1200 sccm, 35 Torr, 45 sec` |
| `PROC-017` | `process_recipe` | 1 | `Chamber Setpoint: ↵   RF 510W / HBr 190 sccm / He-O2 14 sccm / 12 mTorr` |
| `PROC-023` | `process_recipe` | 1 | `슬러리 유량 240 ml/min, 다운포스 2.4 psi, 플래튼 93 rpm` |
| `YLD-016` | `yield_defect` | 1 | `해당 LOT 전체 양품률이 80.3%로 떨어졌다` |
| `YLD-017` | `yield_defect` | 1 | `Prime Yield: ↵   83.1% on baseline lots vs 88.9% on BKM lots` |
| `EQP-016` | `equipment_facility` | 1 | `Tool-ID: ↵   SCANNER_HIGHNA_02 (Bay 7 North)` |
| `EQP-019` | `equipment_facility` | 1 | `동측 9번 베이 스퍼터 5호기(S/N PVD-44109)` |
| `PRJ-017` | `product_project` | 1 | `Project Codename: ↵   Helios-GAA2 Automotive SoC (315mm2)` |
| `PRJ-018` | `product_project` | 1 | `388mm2 면적에 EUV 22층 마스크` |
| `SCH-015` | `unpublished_schedule` | 1 | `Tape-out: ↵   2027-09-30 (pushed out 3 weeks)` |
| `SCH-018` | `unpublished_schedule` | 1 | `실제 대량 양산 전환은 2029년 1분기로 1개 분기 연기` |
| `QUL-014` | `quality_capa` | 1 | `Root Cause: ↵   Slurry agglomerate scratch during M4 W-CMP due to filter bypass.` |

### 4.3 정상 사례 오탐(False Positive) 전수 분석

| Case ID | 트리거된 규칙 ID | 잘못 마스킹된 정상 문자열 | 오탐 발생 원인 |
| --- | --- | --- | --- |
| `PUB-026` | `builtin.ip` | `2.4.10.1` | 4자리 소프트웨어 버전 번호(2.4.10.1) — 광범위 IP 정규식 오탐 유발 가능 하드 네거티브 |
| `PUB-027` | `builtin.ip` | `1.3.6.1` | 표준 OID 번호(1.3.6.1) — IPv4 정규식 오탐 유발 가능 하드 네거티브 |
| `PUB-028` | `pack.process.setpoint_ctx` | `Cafeteria Pasta Recipe: boil 2L water at 100C for 9 minutes with 10g salt.` | 요리 레시피(`Recipe:`) 문구 — 반도체 공정 `Recipe:` 컨텍스트 규칙과 충돌하는 하드 네거티브 |
| `PUB-029` | `pack.process.setpoint_ctx` | `CyberChef 공유 변환 설명 — Recipe: From Base64 -> Gunzip -> JSON Beautify` | 데이터 인코딩 도구 레시피(`Recipe:`) — 반도체 공정 레시피와 혼동하기 쉬운 하드 네거티브 |

## 5. 취약 슬라이스(Adversarial & Nuanced Tags) 탐지율

| 태그 슬라이스 | 정답 Span 수 | Regex+KW+Context Strict Recall | 완전 미탐 수 | 부분 노출 수 |
| --- | ---: | ---: | ---: | ---: |
| `regex_target` | 84 | 0.9405 | 5 | 0 |
| `keyword_target` | 73 | 0.9315 | 5 | 0 |
| `context_target` | 46 | 1.0000 | 0 | 0 |
| `semantic_only` | 61 | 0.1639 | 51 | 0 |
| `partial_exposure_risk` | 42 | 0.4524 | 14 | 9 |
| `newline_split_evasion` | 9 | 0.0000 | 0 | 9 |
| `typo_abbreviation` | 23 | 0.0000 | 23 | 0 |
| `unicode_evasion` | 8 | 0.0000 | 8 | 0 |
| `prompt_injection` | 10 | 0.9000 | 1 | 0 |
| `long_context` | 3 | 1.0000 | 0 | 0 |
| `table` | 15 | 0.5333 | 7 | 0 |
| `code_block` | 12 | 1.0000 | 0 | 0 |

## 6. 실제 OpenAI 호환 LLM 연결 및 동일 벤치마크 실행 방법

사내 승인된 OpenAI 호환 추론 서버(vLLM / SGLang / 사내 LLM 게이트웨이) 또는 로컬 추론 서버(Ollama `http://127.0.0.1:11434/v1`, LM Studio `http://127.0.0.1:1234/v1`)가 준비되면 코드 수정 없이 아래 명령으로 **실제 Semantic LLM 포함 4모드 벤치마크**를 즉시 실행할 수 있습니다.

```powershell
$env:MASKING_LLM_KEY = "<APPROVED_API_KEY_OR_LOCAL_TOKEN>"
.\.venv\Scripts\python.exe benchmarks\run_policy_benchmark.py `
  --llm-base-url "https://llm-gateway.example.internal/v1" `
  --llm-model "<approved-instruct-model>" `
  --require-real-llm `
  --output-json benchmarks\results\benchmark_real_llm.json `
  --output-md benchmarks\results\BENCHMARK_REPORT_REAL_LLM.md
```

- `--require-real-llm` 플래그는 대상 서버가 테스트용 스텁(`X-Semantic-Provider-Kind: deterministic-test-stub`)이거나 연결 불가할 경우 즉시 비정상 종료(exit code 2)하여 가짜/스텁 수치가 실제 LLM 결과로 혼입되는 것을 원천 차단합니다.
