# Phase 3 통합 진행

## Phase 4A

- 기존 통합 작업 트리의 `547d360`에서 이어갔다. 도구 카탈로그에 Security Masking 항목을 표시하고 Text·Image의 기존 등록 ID, 활성화 스위치와 API를 사용한다.
- Security Masking 라우트 안에서는 같은 사용자 키의 작업 컴포넌트를 마운트한 상태로 탭을 전환한다. 이미지와 원문을 브라우저 영구 저장소로 복사하지 않는다.
- 이미지 실행 설정을 마지막 탐지 설정과 비교하고 재탐지 실패 시 결과를 보존한다. 사용자는 전체 재탐지 전 직접 추가한 영역을 유지할 수 있다. 기존 탐지 영역의 편집은 새 탐지 결과로 교체된다.
- Text 변환 미리보기는 기존 검토 증명과 원본을 확인하고 선택 가능한 범위를 변환한다. 필수 범위와 그 변환은 기존 영수증으로 계속 검증한다.
- Phase 4A 로컬 서비스 `http://127.0.0.1:8341`. 테스트 `tests/test_phase4a_transform.py`와 `tests/e2e_phase4a.py`. 화면과 실행 결과는 `.local-runtime/phase4a`에 있다.
- Vite 빌드, ToolBox 50개, LiteIDP 키트 16개 테스트 통과. 실제 Edge에서 Phase 4A UI, Phase 3C 반출·Agent, 기존 Text 10개 검증 그룹 및 Image 5장 편집·재시도·PNG·ZIP 회귀를 확인했다.
- 이미지 단축키는 V/R/E/P, Space+드래그, Ctrl+휠, +/-, 0/1, Delete, 방향키 및 Shift+방향키, Ctrl+Z·Ctrl+Shift+Z·Ctrl+Y, Esc를 지원한다. 브라우저 검증에는 확대 상태의 방향키 이동과 PNG 원본 좌표, Pan, 동기화, 네 가지 확장 선택을 포함한다.
- 화면 비교는 1440×900과 1280×768에서 수행했다. Text는 문서 길이에 비례한 세로 스크롤과 가로 스크롤 동기화를 지원한다. 줄 번호와 내용 앵커 방식은 후속 항목이다. 다수 이미지 영역은 접힌 목록과 내부 스크롤로 제한했으며 수백 개 영역에 대한 별도 브라우저 부하 측정은 남아 있다.

- 브랜치 `integration/masking-phase3`, 작업 트리 `.local-runtime/masking-phase3-rc`.
- 복구 `8a3d0a4`, 반출·번들 통합 `49f49b6`, Agent 정책·회귀 `d1a72d4`, 최종 검증 제품 코드 `c78c2ab`. 별도 검토 worktree에서 ToolBox 테스트 49개, LiteIDP 키트 16개가 통과했다. 이 검토는 같은 모델의 별도 작업 트리에서 수행했다.
- 복구본에는 OCR 공통 탐지 브리지, 이미지 필수 검토, Ed25519 번들, Image 학습 후보 연결, 피드백 저장 제한, CLI 기존 출력 보호가 포함된다. 각 경로의 출시 검증은 계속 진행 중이다.
- Text 복사·다운로드와 서버 연결 CLI에 원본, 유효 정책, 필수 범위를 검증하는 경로를 연결했다. 필수 범위는 하이라이트로 수정하고 표 편집은 표 작업 영역에서 적용한다.
- Edge와 PaddleOCR로 공통 정책과 필수 표시, Image 후보 승인·양쪽 적용·롤백, 서버 검토 Text 다운로드, PNG 저장, 두 Agent의 동일 서명 번들을 확인했다. 필수 마스크 누락·축소·이동, 정책 ID 누락, 다른 사용자의 정책·검토 기록, 오래된 Image 검토 기록과 Agent 정책 핀은 거부됐다. 화면과 결과는 `.local-runtime/phase3c/handoff-e2e`에 있다.
- Image 5장 브라우저 시험에서 편집·취소·재시도·부분 재탐지·PNG·ZIP이 통과했다. Image Agent 20장 시험은 4장 후 재개, 1건 재시도, 입력 20개 보존과 기존 출력 보호를 확인했다. 기존 Text 브라우저 10그룹, PDF 한글 편집과 OCR, CyberChef Worker, PairDrop WebRTC 1·50MB 전송을 확인했다.
- 최종 로컬 주소는 `http://127.0.0.1:8331/`이다. Health 및 인증된 OCR 준비 확인 통과, SQLite `quick_check` 정상, 9개 테이블과 정책 마이그레이션 확인. 회사에서 재개할 때는 [이식 가이드](PORTING_GUIDE.md)의 운영 DB·SSO·서비스 인증 단계부터 별도 시험 환경에서 실행한다.
- 기존 명령은 `python -m pytest -q tests/test_phase3_features.py tests/test_phase3c_security.py`, `npm.cmd run build --prefix tool-box`, `python scripts/image_masking_stack.py`, `python tests/e2e_phase3c.py`다. 런타임과 환경 설정은 [Image Phase 3A 실행 문서](../IMAGE_MASKING_PHASE3A.md)를 참고한다.
- 남은 검증 범위는 [출시 체크리스트](RELEASE_CHECKLIST.md)에 기록한다.

## 현행 평가

| 평가 | 실측 |
| --- | --- |
| Text 기존 반도체 232건 | Strict Recall 82.01%, Any-Leak FNR 17.99%, 문서 완전 마스킹 75.51% |
| Text 기존 Holdout 104건 | Strict Recall 98.08%, 개발셋과 정규화 구조 공유 92건 |
| Text 새 합성 Holdout 12건 | Strict Recall 100%, 정규화 템플릿 일치 0건. 실제 일반화 및 실제 LLM 성능은 미검증 |
| Image PaddleOCR 110장 | 기존 15장 38/38, 홀드아웃 38장 92/92, 회전 의료 문서 민감 픽셀 100%. P50 2.188초, P95 3.766초 |
| Image 전체 해상도 5장 | 각 1,200만 픽셀, 총 50 MiB, ZIP 포함 76.03초, OCR 피크 RSS 4,013.2 MiB |
| Image 2,400px OCR 5장 | 같은 파일과 원래 크기의 PNG 출력, 검토 ZIP 포함 35.81초, OCR 피크 RSS 1,780.7 MiB |
| Image 동시 요청 | 1·2·5·10개 모두 완료. 10개 두 차례의 최장 응답 17.44초와 19.34초 |
| TXT 20 MiB | 38.45초, 0.520 MiB/s, 검증 11.59초, 피크 RSS 38.62 MiB |
| TXT 100 MiB | 204.95초, 0.488 MiB/s, 검증 76.64초, 피크 RSS 38.73 MiB |
| TXT 1 GiB | 1,394.12초, 0.735 MiB/s, 검증 456.54초, 피크 RSS 38.91 MiB |
| 약 20 MiB CLI 형식 회귀 | TXT 24.33초 / 50.50 MiB, CSV 24.06초 / 51.28 MiB, JSON 배열 25.09초 / 50.65 MiB. 원본 해시, 구조 또는 청크 경계 확인 |

대용량 TXT 측정 중 일부 구간은 다른 로컬 통합 시험과 겹쳤다. 세 TXT 입력의 샘플링 Python Heap 피크는 각 0.38 MiB다. 탐지 재실행 외에 합성 정답, CSV·JSON 구조, 이미지 민감 픽셀과 원본 보존을 확인했다. 약 1 GiB TXT의 결과 및 측정 원본은 `.local-runtime/phase3c/runtime-current-1024.json`에 있다.

## Phase 4A+ 로컬 통합

- 공통 텍스트 도구 모음과 동일 높이 헤더를 배치했다. 표 전체 초기화는 파일 선택, 이전 검토와 표 편집 상태를 정리하고 빈 4×4 표를 표시한다.
- 원본과 결과를 두 표로 비교한다. 입력 표에서 셀 편집, 다중 붙여넣기, 행·열 편집, Undo/Redo 및 열 정책을 사용할 수 있다. 삭제 또는 이름 변경된 열은 원본 인덱스를 기준으로 표시한다. 결과 미리보기는 100행까지 제공하며 반출은 전체 검토 결과를 서버에서 처리한다.
- 기본 정책 읽기 전용 상세, 개인 복제, 전사 공유 승인과 정책 버전 기록을 통합했다. 기본 제공 개선 요청은 별도 보완 규칙으로만 반영할 수 있다. 승인으로 변환되는 것은 탐지 규칙이며 모델 학습은 수행하지 않는다.
- 정책 모음과 작업 템플릿은 기존 Recipe API의 추가 메타데이터로 구분한다. 조합을 적용해도 작업 중인 원본은 유지된다. 브라우저 열 번호 계획과 Agent의 기존 열 이름 계획은 이식 단계에서 매핑한다.
- 기존 8341 스택, 기존 데이터베이스와 Phase 3 이식 ZIP을 보존했다. 새 로컬 주소는 http://127.0.0.1:8351/tools/security-masking 이다. 브랜치 및 작업 트리는 [Git 상태 보고서](GIT_STATUS_PHASE4APLUS.md)를 참조한다.

## 마스킹 테이프 작업 화면 후속 통합

현재 동작은 [작업 가이드](WORKSPACE_GUIDE.md)에 정리한다. 브라우저 작업 화면과 정책 관리 변경의 검증 기준은 제품 커밋 `a9de267`이다. 실행 문서를 갱신한 `be2ea92`까지 `origin/integration/masking-phase3`에 푸시했다. `main` 작업 트리에 남아 있던 이전 이미지 구현 사본과 초기 문서는 이름이 `Archive original image masking worktree drafts after integration`인 로컬 stash로 보관했다.

| 검증 | 범위 |
| --- | --- |
| `npm.cmd run build --prefix tool-box` | 제품 커밋 프런트엔드 빌드 |
| `python -m pytest -q tool-box-ad/tests/test_image_masking.py tests/test_phase4aplus.py tests/test_phase4a_transform.py` | 로컬 백엔드 22개 |
| `python tests/e2e_phase4a.py` | 텍스트와 이미지 자동 정책 선택, OCR 단어 인식값, 편집 이력·초기화와 PNG 복사, 정책 상세, 계정 분리 |
| `python tests/e2e_phase4aplus.py` | 구조화 표 출력, 전사 공유, 정책 모음 수정·저장 및 적용, 사용자 요청과 관리자 검토 |
| `python tests/e2e_image_masking.py` | 실제 OCR 5장, 재시도·취소·부분 재탐지, PNG·ZIP과 CLI 회귀 |

서버 기본 포트가 아닌 통합 스택에서 브라우저 검증을 실행할 때 `IMAGE_MASKING_TEST_URL=http://127.0.0.1:8351`을 지정한다. 로컬 Edge를 사용하려면 `MASKING_BROWSER_EXE`를 지정한다. 브라우저 결과는 `.local-runtime/phase4a/`, `.local-runtime/phase4aplus/evidence/`, `.local-runtime/image-masking/phase3-e2e/`에 저장된다. 위 결과는 합성 데이터와 로컬 CPU OCR 기준이며 기존 Phase 3 성능 수치는 이후 작업에서 재측정하지 않았다.
