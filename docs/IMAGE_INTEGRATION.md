# Image Masking 로컬 실행

## 시작

Windows CPU에서 Python 3.11, PaddlePaddle 3.2.1, PaddleOCR 3.7.0, PaddleX 3.7.2로 실행했다. 기존 ToolBox 가상환경과 Node 의존성을 사용한다. OCR 의존성은 별도 가상환경에 설치하거나 이미 설치된 Python을 지정한다. 아래 명령은 저장소 루트의 PowerShell에서 실행한다.

```powershell
.venv/Scripts/python -m pip install -r tool-box-ad/requirements-dev.txt
# 새 OCR 환경이 필요할 때만 실행
.venv/Scripts/python -m venv .local-runtime/ocr-env
.local-runtime/ocr-env/Scripts/python -m pip install -r liteidp/masking-kit/requirements.txt paddlepaddle==3.2.1 paddleocr==3.7.0 paddlex==3.7.2
$env:MASKING_PYTHON = (Resolve-Path .local-runtime/ocr-env/Scripts/python.exe).Path
.venv/Scripts/python scripts/prepare_image_masking_models.py
npm --prefix tool-box ci
npm --prefix tool-box run build
.venv/Scripts/python scripts/image_masking_stack.py
```

이미 준비된 OCR Python이 있으면 가상환경 생성과 설치를 생략하고 `MASKING_PYTHON`에 그 실행 파일을 지정한다. 모델 준비 스크립트는 고정 리비전의 세 파일을 모델별로 내려받아 SHA256을 확인한다. Windows 한글 경로에서는 실행기가 네이티브 로더를 위해 가중치만 임시 경로로 복사한다. [공식 모델 목록](https://paddlepaddle.github.io/PaddleX/3.7/pipeline_usage/tutorials/ocr_pipelines/OCR.html)

[ToolBox](http://127.0.0.1:8121)에서 개발 계정으로 로그인하고 **AI Text Masking** 또는 **AI Image Masking**을 선택한다. 같은 게이트웨이와 SQLite DB를 사용한다. 별도 LiteIDP는 8122, PairDrop은 3121에서 동작한다. 포트를 변경하려면 시작 전에 `TOOLBOX_PORT`, `MASKING_PORT`, `PAIRDROP_PORT`를 지정한다. 루프백 개발 인증 키는 실행할 때 생성한다. 기존 8015 서비스는 독립적으로 운영할 수 있다.

로컬 SQLite 레지스트리는 시작 시 현재 스키마로 생성·갱신한다. 기본 경로는 `.local-runtime/image-masking/toolbox.sqlite`이다. 기존 기본 DB에서 발견된 구형 `slug` 스키마를 보존하기 위해 이 경로를 사용한다. 사용자별 저장 정책도 이 인스턴스의 DB에 속한다. 이미 호환되는 DB는 `TOOLBOX_SQLITE_PATH`로 지정한다.

## 공통 정책과 API

Text Masking의 공통 정책 패널에서 개인 정책을 저장한 뒤 Image Masking으로 이동한다. 드롭다운은 `WithMaskingPolicies → useMaskingPolicyOptions → maskingPolicyApi`를 통해 개인 정책, 사용자 기본값, 프리셋과 통합 프리셋을 조회한다. 계정 전환 시 편집 상태와 정책 목록을 새로 연다.

| 요청 | 입력과 결과 |
| --- | --- |
| GET /api/masking-policies/options | 로그인한 사용자가 선택할 수 있는 정책 목록 |
| POST /api/image-masking/detect | multipart의 `file`과 `policy_id`. 검토 상태, 경고, SHA256, 픽셀 크기와 우·하단 제외 좌표를 반환 |
| POST /api/image-masking/mask | 같은 입력. CLI 검토·내보내기용 PNG를 추가 반환 |
| POST /utils/image_masking[/detect] | 게이트웨이가 서비스 인증과 함께 원본 바이트 및 공통 resolver가 생성한 v1.0 `policy` JSON을 전달 |

ToolBox가 로그인 사용자를 기준으로 `PolicyResolver.resolve_wire_json`을 호출한다. LiteIDP는 정책 JSON을 재검증한다. 파일은 최대 12 MiB, 정지 이미지는 최대 1,200만 픽셀이다. 원본과 OCR 문자열은 실행 이력이나 DB에 저장하지 않는다. 브라우저는 원본 해시와 EXIF 보정 크기를 확인하고, 원본을 흰색 바탕에 그린 뒤 검토한 사각형을 불투명한 검정으로 덮어 PNG를 생성한다.

실제 의미 분류를 활성화하려면 승인된 서비스에 대해서만 `MASKING_LLM_BASE_URL`, `MASKING_TEXT_MODEL`, 필요한 경우 `MASKING_LLM_KEY`를 두 프로세스에 제공한다. 선택적 비전 단계는 `MASKING_VISION_MODEL`도 사용한다. 기본 실행에서 모델 설정이 없고 정책이 의미 분류를 요청하면 규칙 탐지는 계속되고 결과는 `partial / text_llm_unavailable`이 된다. OCR 요청이 실패하면 편집 결과가 생성되지 않는다.

## 검증

```powershell
.venv/Scripts/python -m pytest -q tests/test_backend_and_recipes.py tests/test_text_masking_and_policies.py tool-box-ad/tests/test_image_masking.py
Push-Location liteidp/masking-kit
& $env:MASKING_PYTHON -m pytest -q tests
Pop-Location
# 실행 중인 통합 인스턴스에서 실제 브라우저와 CLI 검증
.venv/Scripts/python tests/e2e_image_masking.py
# 임시 DB와 임시 포트, 실제 OCR과 테스트용 루프백 의미 분류기로 네 규칙 비교
.venv/Scripts/python tests/image_masking_semantic_fixture.py
```

브라우저 테스트에는 Playwright Chromium이 필요하다. 이미 설치된 Chromium 또는 Edge를 쓰면 `MASKING_BROWSER_EXE`에 실행 파일 경로를 지정한다. 한글 테스트 폰트는 기본 `malgun.ttf` 또는 `MASKING_TEST_FONT`를 사용한다. 테스트는 개인 정책을 생성해 Text와 Image의 규칙 ID를 비교하고 테스트에서 만든 정책을 정상 종료 시 삭제한다. PNG 전체 RGB 픽셀, 알파, 원본 텍스트·EXIF 메타데이터, 계정 전환과 상대 사용자 접근 거부를 확인한다. 합성 파일만 `tests/artifacts/image-masking/`에 남긴다.

CLI에는 환경변수 `TOOLBOX_IMAGE_MASKING_URL`과 `TOOLBOX_API_TOKEN`을 제공한다. `mask_image.py INPUT POLICY_ID OUTPUT`의 좌표와 경고를 검토하고 같은 명령에 `--reviewed REVIEW_ID`를 추가한다. 검토 ID는 입력, 정책 선택, 결과와 PNG에 결합된다. [CLI 사용법](../tool-box-ad/skills/image-masking/SKILL.md)

## 사내 이식

실제 SSO와 서비스 인증을 연결하고, 공통 정책 모듈·소유권 검사를 함께 배포한다. 운영 MySQL에서는 `tool-box-ad/migrations/20261218_add_image_masking_tool.sql`을 적용한다. 조직의 기존 OCR 단일 실행기와 좌표를 보존하는 어댑터를 연결하고, 승인된 의미 분류 모델과 운영 정책으로 인식률과 누락률을 별도 평가한다. 이 검증에는 합성 문서와 CPU 추론을 사용했다.
