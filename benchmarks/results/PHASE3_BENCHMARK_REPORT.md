# ToolBox Phase 3 — Text Masking & Shared Security Core Benchmark Report

- **Generated At (UTC)**: `2026-12-19T11:36:50Z`
- **LLM Evaluation Honesty**: `real_llm_evaluated = false` (`llm_call_count = 0`, `llm_token_usage = 0`). 로컬 환경에 실제 사내/로컬 Semantic LLM 엔드포인트가 연결되지 않았으므로, 모든 수치는 **100% 결정론적 코어(Regex + Keyword + Multi-line Context + Built-in PII + Structural Analyzer)** 실측치입니다. 테스트 스텁(Test Stub) 결과를 실제 LLM 성능으로 표기하지 않습니다.
- **Synthetic Data Policy**: 기존 232건 반도체 평가셋(`semi_security_eval_v1.jsonl`, 무수정 보존) 및 신규 분리 구축된 Dev / Holdout 평가셋 모두 100% 합성 데이터만 포함합니다.

---

## 1. 기존 232건 반도체 평가셋 개선 전(Phase 2) vs 개선 후(Phase 3) 동일 조건 비교

| 비교 조건 | Span Precision | Strict Span Recall | Strict F1 | Char Coverage | Any-Leak FNR | Case FPR (무해 오탐) | 완전 마스킹 Span |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Phase 2 — Regex only | 97.50% | 26.62% | 41.82% | 16.11% | 73.38% | 5.56% | 74 / 278 |
| Phase 2 — Regex + Keyword | 98.59% | 47.84% | 64.42% | 28.83% | 52.16% | 5.56% | 133 / 278 |
| Phase 2 — Regex + Keyword + Context | 97.98% | 67.99% | 80.28% | 58.80% | 32.01% | 11.11% | 189 / 278 |
| **Phase 3 — Regex only (Pack Rules)** | **100.00%** | **19.42%** | **32.52%** | **10.56%** | **80.58%** | **0.00%** | **54 / 278** |
| **Phase 3 — Regex + Keyword (Pack Rules)** | **100.00%** | **43.17%** | **60.31%** | **24.70%** | **56.83%** | **0.00%** | **120 / 278** |
| **Phase 3 — Regex + Keyword + Multi-line Context (Pack Rules)** | **100.00%** | **69.06%** | **81.70%** | **62.76%** | **30.94%** | **0.00%** | **192 / 278** |
| **Phase 3 — Balanced + Default PII + Pack Rules (No LLM)** | **100.00%** | **82.01%** | **90.12%** | **74.85%** | **17.99%** | **0.00%** | **228 / 278** |

> **원인 분석**: 기존 232건 평가셋의 정답 Span 278개 중 43개(`15.47%`)는 명시적 라벨이나 코드 패턴이 전혀 없는 순수 서술형 문맥(`unlabeled_semantic_context_requires_llm` 태그 케이스)입니다. Phase 3 결정론적 코어는 Unicode 정규화 역매핑, 다중 줄 Context 확장, 내장 사번/인프라/연락처 탐지기, 요리/CyberChef `Recipe:` 및 버전 문자열 오탐 방지를 통해 **LLM 없이도 Strict Span Recall을 `67.99%` → `82.01%`(`+14.02%p`)로 끌어올리고, 무해 문서 오탐률(Case FPR)을 `11.11%`(4/36건) → `0.00%`(0/36건), Span Precision을 `97.98%` → `100.00%`로 개선**했습니다.

---

## 2. Phase 3 확장 합성 평가셋 (Dev vs Holdout 분리 평가)

### 2.1 핵심 목표 대비 달성 결과

| 목표 항목 | 초기 목표 | Dev 실측치 | Holdout 실측치 | 달성 여부 |
| --- | ---: | ---: | ---: | :---: |
| 표준 형식 개인정보 Strict Recall (`standard_pii`) | ≥ 99.00% | **100.00%** | **100.00%** | PASS |
| 전체 개인정보 Strict Recall (`all_pii`) | ≥ 95.00% | **97.18%** | **97.18%** | PASS |
| 기업·반도체 기밀 Strict Recall (`corporate_confidential`) | ≥ 90.00% | **99.41%** | **99.41%** | PASS |
| 전체 Span Precision | ≥ 90.00% | **100.00%** | **100.00%** | PASS |

### 2.2 전체 지표 상세 (Dev vs Holdout)

| 측정 지표 | Dev (`phase3_comprehensive_dev.jsonl`) | Holdout (`phase3_comprehensive_holdout.jsonl`) |
| --- | ---: | ---: |
| 평가 케이스 수 (민감 / 무해) | 104 (92 / 12) | 104 (92 / 12) |
| 정답 Span 수 (완전 마스킹) | 417 (409) | 417 (409) |
| Span Precision | 100.00% | 100.00% |
| Strict Span Recall | 98.08% | 98.08% |
| Strict F1 | 99.03% | 99.03% |
| Character Coverage | 99.06% | 99.04% |
| Complete FNR (완전 미탐률) | 1.92% | 1.92% |
| Any-Leak FNR (Span 기준) | 1.92% | 1.92% |
| Case FPR (무해 문서 오탐률) | 0.00% | 0.00% |
| 문서별 완전 마스킹률 | 91.30% | 91.30% |
| P50 / P95 지연 (ms) | 26.172 ms / 31.049 ms | 23.694 ms / 27.399 ms |
| 처리량 (Chars/s) | 21,927.2 chars/s | 24,235.5 chars/s |
| Peak Python Heap Memory | 3.46 MB | 2.91 MB |
| LLM 호출 수 / 토큰 사용량 / Partial 비율 | 0 / 0 / 0.00% | 0 / 0 / 0.00% |

### 2.3 슬라이스별 Strict Span Recall (Holdout 기준)

| 슬라이스 | 케이스 수 | 정답 Span | 완전 마스킹 | Strict Recall | 무해 오탐 건수 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `abbreviation_and_typo` | 1 | 3 | 3 | 100.00% | 0 |
| `benign_control` | 12 | 0 | 0 | N/A (Benign) | 0 |
| `email` | 7 | 36 | 36 | 100.00% | 0 |
| `financial` | 8 | 32 | 32 | 100.00% | 0 |
| `general_pii` | 17 | 68 | 66 | 97.06% | 0 |
| `json_jsonl` | 4 | 24 | 24 | 100.00% | 0 |
| `long_chunk_boundary` | 1 | 4 | 4 | 100.00% | 0 |
| `medical` | 6 | 27 | 27 | 100.00% | 0 |
| `meeting_minutes` | 10 | 45 | 45 | 100.00% | 0 |
| `newline_split` | 4 | 12 | 12 | 100.00% | 0 |
| `prompt_injection` | 3 | 12 | 12 | 100.00% | 0 |
| `source_code` | 4 | 11 | 11 | 100.00% | 0 |
| `system_log` | 6 | 30 | 29 | 96.67% | 0 |
| `table_csv` | 10 | 55 | 50 | 90.91% | 0 |
| `typo_and_ocr` | 1 | 2 | 2 | 100.00% | 0 |
| `unicode_evasion` | 4 | 8 | 8 | 100.00% | 0 |
| `work_report` | 6 | 48 | 48 | 100.00% | 0 |

---

## 3. 대용량 로컬 스트리밍 파일 처리 성능 (Inspect → Plan → Execute → Verify 전체 파이프라인)

| 항목 | 실측치 |
| --- | ---: |
| 합성 입력 파일 크기 | **20.29 MB** (`21,280,564` bytes) |
| 스트리밍 전략 | `overlapping_chunk_streaming` (64K 청크 + 경계 오버랩 + 원자적 임시파일 + 전체 출력 재검증) |
| 총 소요 시간 (Execute + Full Verify 포함) | **27.64 초** |
| 엔드투엔드 처리량 | **0.73 MB/s** |
| Peak Python Heap 메모리 (`tracemalloc`) | **0.66 MB** (파일 크기와 무관한 O(1) 상수 메모리) |
| 총 마스킹 탐지 건수 | `1,712` 건 |
| 사후 결정론적 전체 재탐지 검증 (`verified_clean`) | `True` |
