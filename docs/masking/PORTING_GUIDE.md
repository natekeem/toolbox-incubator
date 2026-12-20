# Phase 3 사내 이식 가이드

Phase 4A를 재실행할 때는 아래 명령 예시의 Gateway, LiteIDP, PairDrop 포트를 각각 `8341`, `8342`, `3341`로 지정하고 빈 SQLite 파일 경로를 지정한다. 이식 소스를 새로 묶을 때는 통합 브랜치의 검증 커밋에서 `git archive`로 소스를 내보내고 같은 Shared Core wheel을 포함한다. 통합 UI에는 `/tools/security-masking`과 기존 Image/Text 라우트를 등록하며, Text 결과 변환 미리보기를 위해 `/api/text-masking/transform`을 함께 배포한다.

[ToolBox 기존 이식 기준](../PORTING_PACKAGE.md)과 [정적 자산 및 OSS 고지](../THIRD_PARTY_LICENSES.md)를 함께 적용한다. 이 패키지는 통합 소스와 공통 탐지 wheel을 담는다. 조직 환경 설치와 승인에 앞서 [출시 체크리스트](RELEASE_CHECKLIST.md)를 확인한다.

## 적용 범위

| 대상 | 파일 및 연결 지점 |
| --- | --- |
| ToolBox FE | `tool-box/src/features/{text-masking,image-masking,masking-policy}`, `src/api/`, 앱 라우터 및 도구 카탈로그 등록. 기존 Vite 빌드와 인증 경로 사용. |
| ToolBox BE | `tool-box-ad/api/{text_masking,image_masking,masking_policies}.py`, 대응 `models/`, `services/`, `core/db.py`의 테이블, 툴 등록과 라우터. |
| 독립 LiteIDP | `liteidp/masking-kit/app/{models,routes,services}`의 마스킹 모듈과 `shared_image_core.py`. 기존 초기화에 OCR 공급자, 서비스 인증, 큐, 준비 상태를 등록한다. `demo.py`는 로컬 예시다. |
| Shared Core | 배포 이름 `toolbox-masking-core==3.0.0`, import 경로 `services.masking_core`. ToolBox와 LiteIDP에서 동일한 wheel SHA-256을 사용한다. 소스 checkout 실행에서도 동일한 디렉터리를 참조한다. |
| Agent | `tool-box-ad/skills/{image-masking,text-masking}`의 CLI와 Skill 파일. Text 로컬 Agent에는 `large_file_runtime.py`, 규칙 빌더, 프리셋 카탈로그 및 해당 의존 파일을 함께 배치한다. |

이전 ToolBox Image `/mask`에서 `masked_image_base64`를 읽던 클라이언트는 탐지 결과의 검토 영수증과 편집 계획을 `/api/image-masking/export`에 제출하도록 이식한다. v1 정책 JSON 형식은 유지하며 필수 정책의 실행은 v2 연결이 필요하다.

## SQLite 검증 환경

기존 서버와 DB에 영향을 주지 않도록 새 디렉터리와 사용하지 않는 포트를 선택한다. 저장하는 데이터는 합성 샘플을 사용한다. 아래 Windows 예시는 통합 worktree에 있고 두 가상환경에 해당 requirements를 설치한 경우다.

```powershell
npm.cmd run build --prefix tool-box
$env:TOOLBOX_PORT = '8331'
$env:MASKING_PORT = '8332'
$env:PAIRDROP_PORT = '3331'
$env:TOOLBOX_ENV = 'development'
$env:MASKING_WARMUP = '1'
$env:TOOLBOX_SQLITE_PATH = Join-Path (Get-Location) '.local-runtime/phase3c/rc-local.sqlite'
$env:MASKING_BUNDLE_PUBLIC_KEY_OUT = Join-Path (Get-Location) '.local-runtime/phase3c/rc-bundle-public.txt'
$env:MASKING_RUNTIME_DIR = (Resolve-Path '..\image-masking').Path
$env:MASKING_PYTHON = (Resolve-Path '..\..\..\LiteIDPplus_v3_local_handoff\.venv-paddle\Scripts\python.exe').Path
& ..\..\.venv\Scripts\python.exe scripts/image_masking_stack.py
```

ToolBox 백엔드는 `tool-box-ad/requirements.txt`, 검증은 `requirements-dev.txt`, OCR 서비스는 `liteidp/masking-kit/requirements-ocr.txt`와 플랫폼에 맞는 PaddlePaddle 런타임을 사용한다. 모델 경로 `MASKING_DET_MODEL_DIR`과 `MASKING_REC_MODEL_DIR`은 기존 PaddleOCR 탐지·한국어 인식 모델의 `inference.yml`이 있는 디렉터리다. OCR 상태는 로그인 후 `GET /api/image-masking/ready`에서 확인한다. [기존 모델 준비 절차](../IMAGE_INTEGRATION.md)

## 운영 연결

1. ToolBox 운영 SSO의 사용자·역할 값을 `get_current_user` 계약에 매핑한다. 운영에서 `TOOLBOX_ENV=production`, `TOOLBOX_DEV_AUTH=0`을 지정한다. 개발 로그인은 배포 경로에서 제거한다.
2. Gateway에는 `LITEIDP_MASKING_URL`, `LITEIDP_MASKING_API_KEY`, `LITEIDP_MASKING_SHARED_CORE=1`을 설정한다. 상호 인증된 사내 HTTPS 경로와 승인된 시크릿 저장소를 사용한다. LiteIDP 인증과 ingress에서 탐지·렌더 경로를 Gateway 서비스 주체로 제한한다.
3. 표준 ToolBox SQL 적용 후 `20261218_add_image_masking_tool.sql`, `20261219_add_masking_policies.sql`, `20261219_add_text_masking_tool.sql`, `20261220_add_phase3_policy_learning_recipes.sql`을 적용한다. DDL과 초기 백업을 검토하고 순번별 스키마를 확인한다. MySQL 8.0에서는 운영 DB 어댑터로 자리표시자, SQLite 전용 초기화·UPSERT, 트랜잭션, JSON 반환 타입과 버전 이력 동시 쓰기를 검증해야 한다.
4. `MASKING_LLM_BASE_URL`, `MASKING_TEXT_MODEL`, `MASKING_VISION_MODEL`, `MASKING_LLM_KEY`는 모델 승인 이후 연결한다. NER는 배포 대상의 승인된 공급자와 브리지를 등록한 경우에만 검증한다. 이식 검증에 합성 자료를 사용한다.
5. 여러 Gateway 워커를 사용하려면 Image 큐·작업 상태와 사용자별 한도를 공유 저장소에 연결하거나 동일 작업 라우팅과 별도의 전역 한도를 운영에서 검증한다. 로컬 실행은 단일 Gateway다.
6. 기본 저장 정책은 결과 완료 확인 후 저장이다. `MASKING_ALLOW_PARTIAL_MANUAL_EXPORT=1`은 필수 검사 결과가 확인된 경우의 수동 검토 경로에만 적용된다. Agent는 Partial에서 결과 파일을 발행하지 않는다.

## Bundle 키 및 Agent

운영 Agent에는 `MASKING_AGENT_REQUIRE_APPROVED_BUNDLE=1`을 지정해 로컬 무서명 정책 실행을 차단한다.

- 서버 발급 시 전용 Ed25519 개인 키를 `MASKING_BUNDLE_SIGNING_KEY`로 로드한다. Agent에 공개 키를 `MASKING_BUNDLE_VERIFY_KEY_FILE`로, 발급자와 허용 사용자를 `MASKING_BUNDLE_ISSUER`, `MASKING_BUNDLE_SUBJECT`로 배포한다. 기본 발급자 식별자는 `toolbox`다. 키 환경값은 32바이트 원시 키의 URL-safe Base64 표현이다.
- 오프라인 Text 실행에는 현재 승인 정책의 `approval.policy_sha256`을 별도로 관리하는 `MASKING_BUNDLE_POLICY_SHA256` 설정으로 배포한다. 승인·롤백 후 Agent 핀과 번들을 함께 갱신한다. 폐쇄망 Agent는 마지막으로 배포된 핀과 만료 시각을 기준으로 판정한다. Image Agent는 동일 번들과 인증 사용자 및 현재 서버 스냅샷을 대조한다.
- 서명 키, 토큰화 키 `MASKING_HMAC_SECRET`, 피드백 암호화 키 `MASKING_FEEDBACK_KEY`, 검토 키 `MASKING_REVIEW_SECRET`을 별도로 관리한다. 동의 예제는 AES-GCM 전용 키로 암호화한다. 만료·사용자 삭제 후에는 운영 백업과 감사 로그의 보존 정책도 적용한다. 이전 버전 피드백 필드와 후보 이력은 운영 이식 전 별도 검토가 필요하다.
- 학습 피드백에서는 카탈로그 범주, 규칙 식별자, 서버 정책 버전과 추상 패턴만 저장한다. 직접 입력한 규칙의 리터럴·정규식은 규칙 만들기 화면에서 검토하고 저장한다.
- 키 교체 시 신규 번들 발급을 잠시 중지하고 검증 공개 키를 배포한 뒤 신규 개인 키로 발급을 재개한다. 현재 Agent는 공개 키 하나를 신뢰한다. 기존 번들은 다시 발급하고, 키 유출 시 만료 전에도 구 공개 키를 신뢰 목록에서 제거한다.
- CLI 배치 흐름은 Text의 `inspect → plan → execute --reviewed → verify`, Image의 `--plan → 검토 ID 또는 검토 Manifest → --reviewed/--reviews → --verify`다. 대상 파일과 기존 결과는 별도 경로에 둔다. JSON 배열은 레코드 단위, JSONL은 행 단위로 처리한다. 단일 JSON 값에는 메모리 상한이 적용된다. XLSX, PDF, DOCX는 이 런타임에서 차단한다.

## 폐쇄망 반입 및 되돌리기

1. 대상 Python ABI별 wheelhouse에 공통 core, Web 및 OCR 의존성을 버전과 해시로 고정한다. PaddlePaddle CPU/GPU 빌드, PaddleOCR 모델 파일, 필요한 정적 번들, Node lockfile, 고지 자료를 승인 경로로 준비한다. 로컬 빌드 wheel만으로 전체 오프라인 설치가 완료되지는 않는다.
2. BYOD나 기존 서비스 DB 대신 시험용 MySQL 스냅샷과 승인된 wheelhouse를 사용해 `--no-index --find-links` 신규 설치를 확인한다. SSR/SPA 헤더, SSO와 역할, DB 마이그레이션, 키 교체와 폐기, 큐, 텍스트·이미지 픽셀 반출을 검증한다.
3. 배포 전 애플리케이션, 정책 버전, DB 스냅샷, Bundle 공개 키와 핀을 확보한다. 전사 정책이나 학습 후보만 되돌릴 때는 정책 버전 복원 API를 사용한다. 배포 버전과 스키마를 되돌릴 때는 이전 앱과 검증된 DB 스냅샷을 함께 복구하고 현재 Bundle 핀을 다시 배포한다.

운영 MySQL, 사내 SSO, 승인 모델, CPU/GPU 대상 일체 및 폐쇄망 재설치는 로컬 증거로 대체할 수 없다. 소스 이식 전 소유 팀이 이 경로를 검증해야 한다.
