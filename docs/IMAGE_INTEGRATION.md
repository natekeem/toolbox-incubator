# Image Masking 로컬 실행

텍스트·이미지의 공통 조작과 정책 선택은 [마스킹 테이프 작업 가이드](masking/WORKSPACE_GUIDE.md)를 참조한다.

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

이미 준비된 OCR Python이 있으면 `MASKING_PYTHON`에 실행 파일을 지정한다. Git에 포함된 [OCR 모델](../models/ocr/README.md)은 기본 실행에 바로 사용한다. 준비 스크립트는 모델별 세 파일의 SHA-256을 오프라인에서 검증한다. 파일을 복구하려면 `--restore`를 지정한다. `MASKING_RUNTIME_DIR`에 기존 models 디렉터리가 있으면 해당 경로를 사용하며, 개별 환경변수 `MASKING_DET_MODEL_DIR`과 `MASKING_REC_MODEL_DIR`이 우선한다. Windows 한글 경로에서는 실행기가 모델 파일을 ASCII 임시 경로로 복사한다.

## OCR 실행 위치

| 도구 | OCR | 실행 위치 |
| --- | --- | --- |
| 이미지 마스킹 | PaddleOCR PP-OCRv5 mobile 탐지 및 한국어 인식 | Python OCR 서비스 |
| PDF Write (Folio) | Tesseract.js 한국어·영어 | 브라우저 Web Worker 및 WASM |

Folio는 PDF 페이지의 OCR 텍스트 레이어를 브라우저에서 생성한다. 마스킹은 OCR 텍스트와 좌표를 서버의 정책 탐지 및 내보내기에 사용한다. 마스킹 API·CLI·스킬은 브라우저 없이 같은 서버의 OCR과 정책을 사용한다. OCR 엔진은 용도별로 유지하고, 마스킹 클라이언트 사이에 모델 버전·좌표 규약·검증용 합성 문서를 공유한다.

[ToolBox](http://127.0.0.1:8121)에서 개발 계정으로 로그인한 뒤 **마스킹 테이프**에서 텍스트 또는 이미지 마스킹을 선택한다. 같은 게이트웨이와 SQLite DB를 사용한다. 별도 LiteIDP는 8122, PairDrop은 3121에서 동작한다. 포트를 변경하려면 시작 전에 `TOOLBOX_PORT`, `MASKING_PORT`, `PAIRDROP_PORT`를 지정한다. 루프백 개발 인증 키는 실행할 때 생성한다. 기존 8015 서비스는 독립적으로 운영할 수 있다.

로컬 SQLite 레지스트리는 시작 시 현재 스키마로 생성·갱신한다. 기본 경로는 `.local-runtime/image-masking/toolbox.sqlite`이다. 기존 기본 DB에서 발견된 구형 `slug` 스키마를 보존하기 위해 이 경로를 사용한다. 사용자별 저장 정책도 이 인스턴스의 DB에 속한다. 이미 호환되는 DB는 `TOOLBOX_SQLITE_PATH`로 지정한다.

## 공통 정책과 API

텍스트와 이미지는 자동 탐지로 시작한다. 기본 제공 규칙에서 실제로 일치한 정책 그룹을 표시한다. 수동으로 선택하려면 **정책 그룹** 또는 **개별 정책** 탭을 사용한다. **정책 관리 → 정책 모음·작업 템플릿 관리**에서 재사용할 정책 목록과 작업 설정을 편집한다. 정책 모음은 선택한 정책을 묶고, 작업 템플릿은 탐지·변환 방식과 입출력 형식도 저장한다. 계정 전환 시 편집 상태와 정책 목록을 새로 연다.

| 요청 | 입력과 결과 |
| --- | --- |
| GET /api/masking-policies/options | 로그인한 사용자가 선택할 수 있는 정책 목록 |
| POST /api/image-masking/detect | multipart의 `file`, `policy_id`, 선택 사항인 `settings`. 검토 상태와 경고, 원본 픽셀 크기, 마스킹 영역 및 OCR 좌표를 반환한다. 웹 편집기는 `include_ocr_text`를 요청해 OCR 인식값을 확인한다. |
| POST /api/image-masking/mask | 기존 클라이언트용 탐지 경로. 부분 탐지 응답은 HTTP 409로 반환한다. |
| POST /api/image-masking/export | 원본과 검토한 영역을 서버에서 확인한 뒤 PNG로 내보낸다. 웹 편집기의 복사와 저장에 사용한다. |
| POST /utils/image_masking[/detect] | 게이트웨이가 서비스 인증과 함께 원본 바이트, 호환 정책 및 Shared Core 적용 정책을 전달한다. |

ToolBox는 로그인 사용자가 사용할 수 있는 정책만 해석하고, LiteIDP는 적용 정책을 검증한다. 기본 한도는 파일당 20 MiB, 이미지당 1,200만 픽셀이다. 검토 화면에서 OCR 테두리를 선택해 마스킹을 추가하거나 영역 피드백을 보낼 수 있다. 마스킹 결과의 툴팁은 가려진 영역의 인식값을 숨긴다. 원본과 OCR 문자열은 실행 이력이나 DB에 저장하지 않는다. PNG 내보내기는 이미지와 검토 상태를 서버에서 확인한 뒤 실행한다.

실제 의미 분류를 활성화하려면 승인된 서비스에 대해서만 `MASKING_LLM_BASE_URL`, `MASKING_TEXT_MODEL`, 필요한 경우 `MASKING_LLM_KEY`를 두 프로세스에 제공한다. 선택적 비전 단계는 `MASKING_VISION_MODEL`도 사용한다. 기본 실행에서 모델 설정이 없고 정책이 의미 분류를 요청하면 규칙 탐지는 계속되고 결과는 `partial / text_llm_unavailable`이 된다. OCR 요청이 실패하면 편집 결과가 생성되지 않는다.

## 검증

```powershell
.venv/Scripts/python -m pytest -q tests/test_backend_and_recipes.py tests/test_text_masking_and_policies.py tool-box-ad/tests/test_image_masking.py
Push-Location liteidp/masking-kit
& $env:MASKING_PYTHON -m pytest -q tests
Pop-Location
# 실행 중인 통합 인스턴스에서 실제 브라우저와 CLI 검증
.venv/Scripts/python tests/e2e_image_masking.py
# 비교 화면, 자동 정책 그룹, OCR 툴팁, 정책 모음 편집 검증
.venv/Scripts/python tests/e2e_phase4a.py
.venv/Scripts/python tests/e2e_phase4aplus.py
# 임시 DB와 임시 포트, 실제 OCR과 테스트용 루프백 의미 분류기로 네 규칙 비교
.venv/Scripts/python tests/image_masking_semantic_fixture.py
```

브라우저 테스트에는 Playwright Chromium이 필요하다. 이미 설치된 Chromium 또는 Edge를 쓰면 `MASKING_BROWSER_EXE`에 실행 파일 경로를 지정한다. 로컬 게이트웨이의 접속 주소가 다르면 `IMAGE_MASKING_TEST_URL`을 설정한다. 한글 테스트 폰트는 기본 `malgun.ttf` 또는 `MASKING_TEST_FONT`를 사용한다. 검증은 합성 이미지와 정책으로 진행하며, PNG 픽셀과 메타데이터, 계정 전환과 사용자 간 접근 제한도 확인한다. 최신 브라우저 산출물은 `.local-runtime/`에 기록한다.

CLI에는 환경변수 `TOOLBOX_IMAGE_MASKING_URL`과 `TOOLBOX_API_TOKEN`을 제공한다. `mask_image.py INPUT POLICY_ID OUTPUT`의 좌표와 경고를 검토하고 같은 명령에 `--reviewed REVIEW_ID`를 추가한다. 검토 ID는 입력, 정책 선택, 결과와 PNG에 결합된다. [CLI 사용법](../tool-box-ad/skills/image-masking/SKILL.md)

## 사내 이식

실제 SSO와 서비스 인증을 연결하고, 공통 정책 모듈·소유권 검사를 함께 배포한다. 운영 MySQL에서는 `tool-box-ad/migrations/20261218_add_image_masking_tool.sql`을 적용한다. 조직의 기존 OCR 단일 실행기와 좌표를 보존하는 어댑터를 연결하고, 승인된 의미 분류 모델과 운영 정책으로 인식률과 누락률을 별도 평가한다. 이 검증에는 합성 문서와 CPU 추론을 사용했다.
