# Image Masking Phase 3

## 로컬 실행

아래 명령은 저장소의 .local-runtime에 있는 Phase 3 worktree에서 실행한다. 기존 DB와 별도로 worktree의 .local-runtime/image-masking/toolbox.sqlite를 사용한다.

~~~powershell
$env:TOOLBOX_PORT = '8131'
$env:MASKING_PORT = '8132'
$env:PAIRDROP_PORT = '3131'
$env:MASKING_ALLOW_PARTIAL_MANUAL_EXPORT = '1'
$env:MASKING_RUNTIME_DIR = (Resolve-Path '..\image-masking').Path
$env:MASKING_PYTHON = Join-Path (Resolve-Path '..\..\..\LiteIDPplus_v3_local_handoff').Path '.venv-paddle\Scripts\python.exe'
& ..\..\.venv\Scripts\python.exe scripts/image_masking_stack.py
~~~

[ToolBox 이미지 편집기](http://127.0.0.1:8131/tools/image-masking) · [LiteIDP](http://127.0.0.1:8132) · [PairDrop](http://127.0.0.1:3131)

프런트엔드는 tool-box 폴더의 npm run build로 빌드한다. 로컬에서는 기존 Node 의존성과 정적 번들을 junction으로 재사용했다. 새 환경은 [Phase 2 설치 절차](IMAGE_INTEGRATION.md)를 따른다.

## 구현 및 운영

- Phase 2는 PaddleOCR 3.7.0 및 PaddlePaddle 3.2.1에서 PP-OCRv5 mobile detector와 한국어 mobile recognizer를 전용 Executor 한 개로 실행했다. EXIF 정규화 후 폴리곤 외접 사각형을 사용했다. Phase 3는 정규화 문자열, OCR 블록 전체 역매핑, 시각적 행과 라벨·값 연결, 연속 줄 탐지, OCR 이후 병렬 분류 및 요청 상한을 추가했다.
- 도구는 인증 사용자에 대해 기존 PolicyResolver를 호출한다. 공통 v1.0 wire 스키마를 유지하고 유효 정책 해시를 배치 작업에 고정한다. 공통 정책 그룹은 카탈로그가 제공하는 대로 표시한다.
- 웹 기본 한도는 5장, 파일당 20 MiB, 전체 50 MiB와 이미지당 1,200만 픽셀이다. MASKING_MAX_BATCH_FILES, MASKING_MAX_BATCH_BYTES, MASKING_MAX_BYTES, MASKING_MAX_PIXELS, MASKING_GATEWAY_CONCURRENCY, MASKING_UPSTREAM_CONCURRENCY로 조정한다. 포화 요청은 429를 반환한다. 취소 후 이미 실행 중인 Paddle 네이티브 추론은 슬롯에서 끝까지 실행된다.
- 내보내기에서 서버가 2시간짜리 사용자·원본·정책 일치와 필수 영역 가리기를 검증한 뒤 새 RGB PNG를 만든다. 다중 실행 프로세스에는 공통 MASKING_REVIEW_SECRET이 필요하다. MASKING_ALLOW_PARTIAL_MANUAL_EXPORT=1로 수동 검토 후 부분 결과 내보내기를 허용할 수 있다. 현재 로컬 브라우저 검증 인스턴스에는 이 옵션을 켰다. CLI 자동 반출은 Partial 상태를 거부한다.
- 이미지 피드백 연결점은 app.state.image_masking_feedback(user, event)다. 명시적으로 저장한 이벤트 종류, 규칙 ID, 5×5 상대 위치만 전달한다. 공통 Learning Manager 등록, 이벤트 및 카테고리 계약, 사용자 기준 저장은 상대 구현과 연결해 검증해야 한다. 실제 NER와 승인된 Text/Vision LLM 및 운영 SSO도 사내 연결이 필요하다.

## 검증 명령

~~~powershell
$env:IMAGE_MASKING_TEST_URL = 'http://127.0.0.1:8131'
$env:MASKING_BROWSER_EXE = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
& ..\..\.venv\Scripts\python.exe -m pytest -q tests/test_backend_and_recipes.py tests/test_text_masking_and_policies.py tests/test_policy_benchmark_and_packs.py tool-box-ad/tests/test_image_masking.py
& ..\..\.venv\Scripts\python.exe tests/e2e_image_masking.py
& ..\..\.venv\Scripts\python.exe tests/benchmark_image_masking_phase3.py --http
Push-Location liteidp/masking-kit
& ..\..\..\..\.venv\Scripts\python.exe -m pytest -q tests
Pop-Location
~~~

직접 OCR 평가는 Windows 네이티브 로더가 읽을 수 있는 영문 경로에 모델을 두고 MASKING_DET_MODEL_DIR, MASKING_REC_MODEL_DIR, PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True를 설정한 뒤 OCR Python으로 tests/benchmark_image_masking_phase3.py를 실행한다. 동일한 OCR 블록을 기존 규칙 경로와 Phase 3의 탐지 경로에 입력한다. holdout은 이어지는 줄을 개선한 후 재평가했고 final_holdout은 별도로 만들었다.


## 측정 결과

| 합성 데이터 | 필드 완전 탐지 Phase 2 → Phase 3 | 민감 픽셀 가림 Phase 2 → Phase 3 |
| --- | ---: | ---: |
| 개발 4문서 | 4/11 → 11/11 | 52.69% → 100% |
| 재평가 8문서 | 10/18 → 17/18 | 57.72% → 95.33% |
| 최종 홀드아웃 3문서 | 4/9 → 9/9 | 51.52% → 100% |

최종 홀드아웃 표준 형식은 4/4, 영역 정밀도는 10/10이다. 재평가에서는 EXIF 회전 의료 양식의 주소 일부가 남았다. 최종 홀드아웃에서 정답 영역 밖 가림은 19,017 → 39,495px로 증가했다. 블록 전체와 패딩을 포함한 면적이다. 합성 문서 15개의 필드 OCR 문자 유사도 평균은 99.90%, 초기 OCR은 10.04초, 후속 OCR P95는 1.93초, 탐지 P95는 1.94초였다. OCR 프로세스의 Windows Peak Working Set은 585.4 MiB였다.

두 다른 사용자 세션에서 2개 동시 요청은 모두 완료했고 가장 느린 응답은 3.74초였다. 5개 동시 요청은 2개가 완료됐고 3개가 429로 반환됐다. 브라우저 한 세션에서 5장을 처리하는 작업은 순차 전송한다. 브라우저 및 CLI 통합 검증은 33.1초였다. 총 5장, 실패 1건의 재시도, PNG 픽셀·불투명도·메타데이터, ZIP의 5개 PNG와 매니페스트, CLI 2장 내보내기 및 검증을 확인했다. 이 수치는 합성 소규모 문서 기준이다.

## 참조

[MaskingTape](https://github.com/ChoHyeonChan/maskingtape)의 하이브리드 탐지·CLI, [Presidio](https://data-privacy-stack.github.io/presidio/analyzer/)의 분석기 구분, [PaddleOCR](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/OCR.html)의 좌표, [Pillow](https://pillow.readthedocs.io/en/stable/reference/ImageOps.html)의 EXIF 처리, [OpenCV](https://docs.opencv.org/4.x/da/d54/group__imgproc__transform.html)의 좌표 변환, [Konva](https://konvajs.org/docs/select_and_transform/Basic_demo.html)와 [Fabric.js](https://fabricjs.com/docs/)의 선택과 조작을 참고했다. MaskingTape 데모 URL은 조회할 수 없었다. 외부 코드와 신규 패키지 도입은 없었다. 기존 PaddleOCR는 Apache-2.0, Pillow는 HPND, React는 MIT 라이선스다.
