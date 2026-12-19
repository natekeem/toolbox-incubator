# Phase 3 통합 진행

- 브랜치 `integration/masking-phase3`, 작업 트리 `.local-runtime/masking-phase3-rc`.
- 복구 체크포인트 `8a3d0a4`, 반출·번들 통합 체크포인트 `49f49b6`. 복구 직후 ToolBox 테스트 44개와 LiteIDP 키트 테스트 16개가 통과했다.
- 복구본에는 OCR 공통 탐지 브리지, 이미지 필수 검토, Ed25519 번들, Image 학습 후보 연결, 피드백 저장 제한, CLI 기존 출력 보호가 포함된다. 각 경로의 출시 검증은 계속 진행 중이다.
- Text 복사·다운로드와 서버 연결 CLI에 원본, 유효 정책, 필수 범위를 검증하는 경로를 연결했다. 필수 범위는 하이라이트로 수정하고 표 편집은 표 작업 영역에서 적용한다.
- Edge와 PaddleOCR로 공통 정책과 필수 표시, Image 후보 승인·양쪽 적용·롤백, 서버 검토 Text 다운로드, PNG 저장, 두 Agent의 동일 서명 번들을 확인했다. 다른 사용자의 정책·검토 기록, 오래된 Image 검토 기록, 오래된 Agent 정책 핀은 거부됐다. 화면과 결과는 `.local-runtime/phase3c/final-e2e`에 있다.
- Image 5장 브라우저 시험에서 편집·취소·재시도·부분 재탐지·PNG·ZIP이 통과했다. Image Agent 20장 시험은 4장 후 재개, 1건 재시도, 입력 20개 보존과 기존 출력 보호를 확인했다. 기존 Text 브라우저 10그룹, PDF 한글 편집과 OCR, CyberChef Worker, PairDrop WebRTC 1·50MB 전송을 확인했다.
- 재개 시 `.local-runtime/phase3c/runtime-current-1024.json`의 완료 여부와 별도 검토 worktree의 최신 커밋을 먼저 확인한다. 실제 사내 환경 검증은 운영 가이드의 절차에 따른다.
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
| 약 20 MiB CLI 형식 회귀 | TXT 24.33초 / 50.50 MiB, CSV 24.06초 / 51.28 MiB, JSON 배열 25.09초 / 50.65 MiB. 원본 해시, 구조 또는 청크 경계 확인 |

20·100 MiB TXT의 실행은 다른 로컬 통합 시험과 겹쳤다. 같은 측정에서 샘플링한 Python Heap 피크는 각 0.38 MiB다. 탐지 재실행 외에 합성 정답, CSV·JSON 구조, 이미지 민감 픽셀과 원본 보존을 확인했다.
