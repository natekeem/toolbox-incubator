# ToolBox Phase 3D 독립 통합·보안 리뷰

## 판정

**운영 출시 보류.** 동일한 관리자 승인 규칙이 실제 Text 마스킹에서 필수이고 실제 Image 마스킹에서 선택으로 표시됐다. Image의 정상 탐지·검토·PNG 저장은 동작했다. 이 동작으로 두 기능의 필수 반출 기준이 같다고 판단할 수 없다.

로컬에서 양쪽 조상을 포함하는 기존 통합 ref가 없었다. 이미지 6f48174와 Gemini 2b764de를 리뷰 브랜치에서만 병합해 aaf3a6a를 검토했다. 충돌한 등록 회귀 테스트는 두 도구의 단언을 모두 유지했다. 제품 코드, 원본 브랜치와 원격에는 변경을 가하지 않았다. 검증은 루프백, 별도 SQLite, 합성 입력과 사전 설치 모델로 수행했다.

## P0

### P0-1. 관리자 필수 정책이 이미지 반출 보호 목록으로 전달되지 않는다

- **근거.** 인증된 테스트 관리자로 합성 필수 규칙을 정상 등록한 뒤 같은 텍스트의 원문과 이미지를 각각 정상 탐지했다. 결과는 Text mandatory=true, Image mandatory=false였다. 실제 PaddleOCR에서 규칙이 탐지됐으며 검토한 PNG의 대상 픽셀이 덮였음을 확인했다. Image가 받은 v1 규칙에는 mandatory 필드가 없었다.
- **영향.** 이미지 검토 증명과 내보내기 검사는 Image 결과의 필수 플래그를 권위 있는 범위로 사용한다. 이 경우 해당 기업 필수 규칙을 반출 시 서버가 보호한다는 보장이 없다. 공통 정책 계약과 이미지 내보내기 계약이 어긋난다.
- **수정 요청.** Codex는 OCR·좌표 처리와 공통 탐지 결과를 결합하되, 인증된 서버에서 v2 필수 속성, 안정적인 규칙 식별자와 정책 버전을 연결해야 한다. 필수 속성 전달이 불가능하면 반출을 차단한다. 공통 브리지 연동 후 동일 정책의 필수 속성, 좌표, 검토 증명과 반출 보호를 함께 단언한다.
- [Image 정책 전달](../tool-box-ad/api/image_masking.py#L123), [LiteIDP 필수 분류](../liteidp/masking-kit/app/services/image_masking.py#L200), [이미지 검토 증명](../tool-box-ad/services/image_masking_review.py#L28), [Text 공통 엔진 호출](../tool-box-ad/api/text_masking.py#L66)

### P0-2. v1 용량 제한이 탐지 의미를 보존하지 않는다

- **근거.** 배송 카탈로그 20개 프리셋을 인증된 세션에서 합성 데이터로 정상 해석했다. HTTP 200, v2 36규칙, v1 36규칙, 11,437바이트였다. 정적으로는 변환 불가 규칙을 건너뛰고, 버킷 값 한도와 50개 절단에서 누락 보고 없이 결과를 반환하는 경로가 있었다. 64 KiB 초과에는 컴파일러가 ValueError를 내지만 공통 Resolver가 이 예외를 정규 입력 오류로 변환하는 경계는 확인되지 않았다.
- **영향.** v1 스키마 검증을 통과해도 보호 항목이 모두 실행된다는 보장이 없다. 공통 규칙 의미 변경이 v1 JSON에 나타나지 않으면 이미지 검토 버전에도 반영되지 않을 수 있다.
- **수정 요청.** 공통 소유자가 변환 결과에 규칙별 보존/누락/축약 원장과 제한 결과를 제공한다. 필수 규칙의 손실 및 검증 불가 정책은 실패 처리한다. 정책 버전과 검토 증명은 v2와 실제 탐지 엔진 버전에 결합한다.
- [v1 컴파일러](../tool-box-ad/services/masking_core/compiler.py#L135), [필수 정책 레이어 및 컴파일 호출](../tool-box-ad/services/masking_policy_service.py#L880), [이미지 정책 버전](../tool-box-ad/api/image_masking.py#L223)

### P0-3. Text 필수 탐지 및 오프라인 검증이 선택 기능에 종속된다

- **근거.** 정적 확인. 공통 Text 엔진과 로컬 레코드/청크 실행의 기본 PII 분기가 하나의 선택 설정으로 제어된다. 로컬 결과 검증도 같은 설정으로 필수 기본 PII 검사 전체를 제어한다. 오프라인 실행기는 주로 결정론적 인식기를 호출하고 결과를 completed로 기록한다.
- **영향.** 선택 규칙 설정과 필수 규칙의 실행 보장이 분리되지 않는다. 실행할 수 없는 필수 의미 규칙이 포함된 정책에서 로컬 completed를 승인된 완전 검증으로 사용할 수 없다.
- **수정 요청.** 공통 소유자가 필수 인식기를 선택 설정과 분리하고, 로컬 런타임의 실행 가능 규칙을 사전 확인해야 한다. 미실행 필수 검사는 Partial 또는 거부로 결과에 남긴다.
- [Text 결정론 분기](../tool-box-ad/services/masking_core/engine.py#L184), [로컬 스칼라 런타임](../tool-box-ad/services/large_file_runtime.py#L219), [검증기](../tool-box-ad/services/masking_core/verifier.py#L52), [완료 결과](../tool-box-ad/services/large_file_runtime.py#L871)

### P0-4. 승인 Bundle 배포 경로에서 발급자 인증을 강제하지 않는다

- **근거.** 실제 인증 발급 API가 algorithm=sha256, signature 없음으로 응답했다. CLI 로더는 서명 키를 전달하지 않는다. 별도 테스트 키를 사용한 정상 Bundle의 검증 성공, 테스트 시계를 이동한 만료 거부, 값이 일치하지 않는 Bundle의 무결성 거부를 확인했다. 이 단위 검증은 실제 발급·설치 경로와 분리된다.
- **영향.** 현재 승인 Bundle 경로는 발급자 신뢰를 확인하지 못한다. 정책 배포 승인과 오프라인 사용자 확인을 같은 것으로 간주할 수 없다.
- **수정 요청.** 발급과 Agent 검증에 관리된 별도 키, 키 식별자와 교체 절차를 연결한다. 승인 제품 경로는 신뢰된 서명과 만료를 필수로 확인한다. 정책 원장과 배포 승인 정보를 인증된 범위에 포함한다.
- [실제 발급 코드](../tool-box-ad/services/masking_policy_service.py#L1025), [Bundle 검증 코드](../tool-box-ad/services/masking_core/compiler.py#L404), [Agent 로더](../tool-box-ad/skills/text-masking/mask_text.py#L101), [OWASP 키 관리](https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html)

### P0-5. 운영 배포에 개발용 관리자 인증이 남을 수 있다

- **근거.** 정적 확인. 앱 설정과 parity Compose에서 개발 인증 기본값이 활성이다. 개발 로그인 라우트는 개발 페르소나를 사용하며 관리자 페르소나도 존재한다. 테스트는 루프백 개발 계정을 사용했다. 운영 SSO와 외부 라우팅은 미검증이다.
- **영향.** 운영 배포에서 동일 기본값을 사용하면 개발 계정이 권한 경계에 남는다. 이번 401/403은 테스트 세션의 라우트 인증과 소유권 검증이다.
- **수정 요청.** 운영 배포는 실제 SSO와 개발 인증 비활성화를 시작 조건으로 검사한다. 사내 운영 라우트에서 개발 로그인에 접근할 수 없음을 릴리스 테스트로 확인한다.
- [기본값](../tool-box-ad/core/config.py#L29), [개발 로그인](../tool-box-ad/app.py#L75), [Compose](../docker-compose.yml#L16), [OWASP 권한 검증](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)

### P0-6. Text CLI 원본·기존 결과 보존이 강제되지 않는다

- **근거.** 정적 확인. 오프라인 실행은 대상 경로를 원본과 대조하지 않은 채 교체를 수행한다. Text 서버 CLI도 출력 경로에 직접 쓰기를 수행한다. 리뷰의 정상 분리 입력·출력 3개 테스트는 원본 해시 일치를 확인했다. 파괴적 경로는 실행하지 않았다.
- **영향.** 잘못 지정한 출력 경로에서 원본 또는 이전 검토 결과가 손실될 수 있다.
- **수정 요청.** Text CLI에 동일 파일/파일 별칭 검사, 기본 덮어쓰기 금지와 원자적 배치를 적용한다. 기존 Image Agent의 원본 다이제스트·배치 파일명 정책을 참고한다.
- [Text 로컬 배치](../tool-box-ad/services/large_file_runtime.py#L878), [Text 서버 CLI 쓰기](../tool-box-ad/skills/text-masking/mask_text.py#L597), [Image Agent 출력 처리](../tool-box-ad/skills/image-masking/mask_image.py#L219)

### P0-7. 학습 피드백의 데이터 최소화와 만료가 저장 경로 전체에 적용되지 않는다

- **근거.** 정적 확인. 일반화 구조의 일부 문자열과 제안 규칙의 예제가 평문 JSON 저장 경로에 들어간다. 후보의 규칙·검증 보고서는 별도 테이블에 저장된다. 동의 원본 예제의 암호화 및 만료 시각은 구현돼 있으나, 저장 코드·조회·마이그레이션에서 만료 삭제 작업을 찾지 못했다.
- **영향.** 사용자가 입력한 일반화 문자열·제안 예제에 민감정보가 섞이면 일반 저장 필드나 버전 이력에 남을 수 있다. 동의를 받은 암호화 예제도 만료 경과 뒤 저장소에서 제거된다는 운영 보장이 없다.
- **수정 요청.** 저장 메타데이터를 검증된 형태로 제한하고, 원문 예제는 명시적 동의·격리 보관에만 허용한다. 검증된 라이브러리와 별도 관리 키를 사용한다. DB 스냅샷을 포함하는 보존·삭제 절차와 테스트를 추가한다.
- [피드백 저장](../tool-box-ad/services/learning_recipe_service.py#L111), [후보 저장](../tool-box-ad/services/learning_recipe_service.py#L327), [조회](../tool-box-ad/services/learning_recipe_service.py#L415)

## P1

| 항목 | 재현 및 실제 영향 | 권장 조치와 관련 파일 |
| --- | --- | --- |
| 공통 탐지 엔진 연결 미완료 | Text API와 로컬 런타임은 Shared Core를 사용한다. 실제 이미지 요청은 공통 Resolver의 v1을 LiteIDP에 전달하고 자체 규칙·레이아웃 탐지기를 실행한다. 공통 OCR 브리지는 후보에 존재하며 이미지 요청 호출 경로에서 사용되지 않는다. | 정확한 OCR 블록과 v2 정책을 공통 탐지 호출에 연결한다. 이미지 레이아웃은 보조 탐지로 유지하고 규칙 ID·중복·필수 여부를 통합한다. [LiteIDP 엔진](../liteidp/masking-kit/app/services/image_masking.py#L82), [공통 OCR 브리지](../tool-box-ad/services/masking_core/ocr_bridge.py#L58) |
| Image Learning Manager 미연결 | 실제 Image capabilities에서 feedback=false. Image가 기대하는 app.state 콜백의 등록이 없다. 기존 Text E2E에서 학습 승인·롤백은 성공했다. | 이미지 이벤트를 공통 enum, 계정·정책 권한, 버전 및 최소 메타데이터에 맞춘 등록 어댑터와 연결한다. [콜백](../tool-box-ad/api/image_masking.py#L314), [공통 학습 API](../tool-box-ad/api/masking_policies.py#L211) |
| Image 미리보기와 승인 반출 경계 | 정상 검토 Image PNG와 Partial 차단은 실제 통과했다. 정적으로 /mask의 completed PNG 미리보기와 /export의 소유자·원본·필수 범위 검증은 다른 계약이다. | 미리보기와 보안 반출 상태를 명확히 구분한다. 승인 반출은 모든 클라이언트에 동일한 검토·정책 재검증을 적용한다. [Image 응답](../tool-box-ad/api/image_masking.py#L233), [승인 내보내기](../tool-box-ad/api/image_masking.py#L284) |
| 대용량 JSON 상한과 구조 검증 | 정상 16 MiB JSON은 파싱이 유지됐지만 TXT/CSV의 2배 이상 RSS를 사용했다. 코드에서 단일 JSON과 CLI verify가 전체 파일을 읽는다. JSONL 파싱 오류의 텍스트 폴백과 CSV 헤더 바깥 열 소실 경로는 정적 관찰이다. | 단일 JSON의 크기를 명시적으로 제한하거나 구조를 보존하는 스트리밍 파서를 사용한다. 행/키/레코드 개수와 형식 실패를 검증한다. [런타임](../tool-box-ad/services/large_file_runtime.py#L662), [CLI verify](../tool-box-ad/skills/text-masking/mask_text.py#L354) |
| 운영 워커별 상태 | 루프백은 단일 gateway였다. 배포 Dockerfile은 Gunicorn 워커 2개이며 큐·상태·중복 제한은 프로세스 메모리다. 명목 사례가 멀티워커 통합 검증을 대신할 수 없다. | 엔드포인트별 상태의 안정 라우팅 또는 공유 상태와 전체 한도를 설정하고 OCR 장애·메모리 상한을 운영 구성을 반영해 테스트한다. [프로세스 상태](../tool-box-ad/api/image_masking.py#L42), [Docker 실행](../tool-box-ad/Dockerfile#L28), [OWASP API 자원 상한](https://owasp.org/API-Security/editions/2023/en/0xa4-unrestricted-resource-consumption/) |
| 기존 Image E2E의 저장 정책 준비 단계 노후화 | 원본 테스트는 통합 후 사라진 clear-all-presets-btn에서 타임아웃. 리뷰 테스트에서 기존 실제 Image 흐름을 그대로 호출하고, 정책 설정만 현재 인증 API로 바꿔 5장·편집·취소·실패 재시도·PNG·ZIP·CLI 2장을 통과했다. | 이미지 회귀 테스트를 현재 정책 관리 UI로 갱신하고, 등록 API를 이용한 안정적인 검증도 유지한다. [기존 테스트](../tests/e2e_image_masking.py#L33), [리뷰 변형](../tests/phase3d_review_smoke.py) |
| 화면 전환과 기본 탐지 모드 | 같은 브라우저에서 정상 Text 마스킹과 Image 검토 저장 성공. Image 정책 관리 링크는 Text의 기본 작업 화면을 열어 탭 전환을 한 번 더 요구한다. Text 기본 AI 모드는 LLM 미연결 환경에서도 Partial을 만들며 보호 경고는 명확했다. | 정책 탭으로 직접 이동하고 복귀 시 이미지 편집을 보존한다. 실제 모델 준비 상태와 기본 탐지 모드를 맞춘다. [Image 설정](../tool-box/src/features/image-masking/ImageMasking.js#L87), [Text 모드와 안내](../tool-box/src/features/text-masking/TextMasking.js#L900) |
| 운영 MySQL·오프라인 배포 | MySQL 8 DDL과 이식 문서를 정적으로 검토했다. 로컬 실행은 SQLite이며 운영 MySQL 연결/이전/롤백을 검증하지 않았다. 로컬 MySQL 실행 파일과 동작 중인 Docker Linux 데몬도 확인되지 않았다. Python 범위 의존성과 모델 런타임 설치가 있어 폐쇄망 신규 설치가 완료됐다고 볼 수 없다. | 운영 어댑터로 QA 이전 및 롤백을 하고, OS/ABI별 wheelhouse와 모델·정적 파일의 고정 해시, 네트워크 차단 재설치 결과를 제공한다. [MySQL DDL](../tool-box-ad/migrations/20261220_add_phase3_policy_learning_recipes.sql), [SQLite 코드](../tool-box-ad/core/db.py#L361), [이식 문서](TEXT_INTEGRATION.md#L54), [OCR 의존성](../liteidp/masking-kit/requirements-ocr.txt) |

## P2

- **평가 독립성.** Text 개발/홀드아웃 정규화 전문 중복은 0건이었다. 정답을 카테고리 마커로 바꾸고 숫자 표현을 정규화하니 홀드아웃 104개 중 92개가 개발 템플릿 구조와 일치했다. Image 평가도 값과 기울기를 바꾸되 같은 양식 계열을 공유한다. 새 문서 출처·레이아웃 계열을 통째로 분리해 별도 홀드아웃으로 운영한다. [Text 생성기](../benchmarks/build_phase3_eval_datasets.py), [Image 생성기](../tests/benchmark_image_masking_phase3a.py), [정규화 비교](../tests/phase3d_review_measure.py)
- **고지 및 유통 근거.** 저장소는 MaskingTape와 기존 툴의 고지를 제공한다. MaskingTape의 도입 기준으로 적힌 버전에서 정확한 SHA는 확인하지 못했다. regex 고지에는 Apache-2.0 외에 upstream LICENSE의 CPython 파생 고지를 함께 보존해야 한다. Image의 PaddleOCR·모델·OpenCV 및 배포용 동봉 바이너리를 실제 버전/해시와 함께 고지 목록에 넣는다. [프로젝트 고지](THIRD_PARTY_LICENSES.md), [MaskingTape](https://github.com/ChoHyeonChan/maskingtape), [regex LICENSE](https://github.com/mrabarnett/mrab-regex/blob/hg/LICENSE.txt), [OpenCV 4.10 LICENSE](https://github.com/opencv/opencv/blob/4.10.0/LICENSE)
- **화면 레이블 일관성.** 양쪽 모두 ToolBox 헤더와 넓은 작업 영역을 사용한다. Image는 오른쪽 목록에 영문 원시 카테고리와 비활성 편집 도구를 한꺼번에 노출한다. 사용자용 카테고리 이름을 맞추고 상세 좌표·규칙 ID는 선택 시 펼친다. [Image 편집기](../tool-box/src/features/image-masking/MaskingWorkbench.js)

## 실행 결과

- Vite 빌드, JS 1개, LiteIDP 16개 및 ToolBox 40개가 통과했다. ToolBox 명령에서 ReDoS 계열과 별도 루프백 연결 실패 케이스 4개는 제외했다.
- 기존 Text Playwright 통과. Policy Manager 버전·비교·복원, Rule Builder, Learning Manager 승인·롤백, Recipe 저장·재사용, 사용자 2 격리 및 기존 통합 도구 일부를 실제 브라우저에서 확인했다. 해당 스위트에서 의미 분류는 테스트 분류기였고 독립 스모크 서버에서는 LLM 미연결을 실제 확인했다.
- 정상 사용자 기준 스모크에서 미인증 세 경로 401, 타 사용자 개인 정책과 일반 사용자의 회사정책 생성 403이었다. Image 검토 후 불투명 픽셀과 EXIF/텍스트 메타데이터 제거를 확인했다. 두 도구의 AI 정밀 탐지는 미연결 시 Partial과 명시 경고를 반환했다. Image 서버 반출 엔드포인트의 Partial은 409였다. Text와 Image 실제 CLI 모두 Partial에서 종료 코드 2를 반환했고 새 출력을 쓰지 않았으며 원본이 유지됐다.
- Image 전체 회귀는 독립 리뷰 스크립트가 정책 생성만 대체한 실행에서 5장, ZIP에 5개, 실패 1회, 브라우저 취소와 CLI 2장이 통과했다. Image Agent 20장 배치는 4장 후 중단·재개, 실패 1장 재시도, 출력 20장 검증, 원본 20개 해시 일치 및 기존 출력 보호까지 통과했다. 79.99초였다.
- 현재 리뷰의 gateway 및 LiteIDP 접근/오류 로그에 정상 테스트 원문·메타데이터 표식 세 개가 나타나지 않았다. 운영 프록시·APM·백업의 데이터 보존, 실제 LLM의 반출 제약과 키 배포, 실사용 인증과 네트워크 노출은 검증 범위 밖이다.

| 평가 | 결과 |
| --- | --- |
| Text 기존 반도체 232개 | 엄격 Recall 82.01%, 문서 완전 마스킹 75.51% |
| Image 실제 PaddleOCR 110장 | 기존 15장 38/38, 확장 홀드아웃 38장 92/92 완전 탐지, 기록된 Phase 3A 결과와 일치 |
| Text 개발 / 홀드아웃 각 104개 | 엄격 Recall 각각 98.08%, 문서 완전 마스킹 각각 91.30%, 홀드아웃 전체 PII 241/248 |
| 16 MiB TXT CLI | 50.24 MiB RSS / 24.28초 / 65,536문자 경계 민감값 가림 및 후속 텍스트 보존 |
| 16 MiB CSV CLI | 50.95 MiB RSS / 24.03초 / 정상 구조·행 수 보존 |
| 16 MiB JSON CLI | 119.20 MiB RSS / 22.83초 / 정상 구조·레코드 수 보존 |

Text 반도체 및 홀드아웃 엄격 Recall은 저장된 Gemini 결과와 일치했다. Image 평가 P50/P95는 1.453/1.984초, 최대 working set은 631.5 MiB였다. 이 수치는 테스트 호스트에서 측정했다.

RSS는 Windows CLI 부모·자식 프로세스 합계를 25ms 간격으로 샘플링했다. 문서당 흐름 검증의 RSS이며 운영 동시 사용자 메모리 상한은 아니다.

## 리뷰 재실행

별도 리뷰 worktree에서 기존 모델·Node 번들을 사용한다. 루프백 ToolBox 포트 8161, LiteIDP 8162, PairDrop 3161과 별도 SQLite를 지정한다. 운영 환경에는 실제 SSO와 승인된 모델을 연결한다. [Phase 3A 실행 설정](IMAGE_MASKING_PHASE3A.md#로컬-재실행)

~~~powershell
$env:IMAGE_MASKING_TEST_URL = 'http://127.0.0.1:8161'
$env:MASKING_BROWSER_EXE = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
& ..\..\.venv\Scripts\python.exe tests/phase3d_review_smoke.py
& ..\..\.venv\Scripts\python.exe tests/phase3d_review_smoke.py --adapted-image
& ..\..\.venv\Scripts\python.exe tests/phase3d_review_smoke.py --partial-agents
& ..\..\.venv\Scripts\python.exe tests/phase3d_review_measure.py quality
& ..\..\.venv\Scripts\python.exe tests/phase3d_review_measure.py runtime --psutil-site <psutil-site-packages>
~~~

실측·스모크 JSON과 합성 스크린샷은 worktree의 .local-runtime/phase3d-review 아래에 남는다. 보고서와 리뷰 테스트는 코드 변경과 분리한다.
