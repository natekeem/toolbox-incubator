# Phase 4A+ Git 상태

로컬 검증 브랜치는 `integration/masking-phase3`다. Phase 4A 기준 `dad84df`와 Phase 3 포팅 기준 `547d360`를 보존한다. 저장소 루트의 Main은 점검만 수행했다.

| 브랜치 또는 Worktree | 확인한 기준 | 상태 |
| --- | --- | --- |
| `main` | `f6bce25` | 원격 추적 기준보다 3개 앞섬. 기존 미커밋 항목 21건 유지. |
| `codex/image-masking-phase3` | `6f48174` | 통합 브랜치 조상. 작업 트리 깨끗함. |
| `feature/image-masking` | `801ea91` | 통합 브랜치 조상. 작업 트리 깨끗함. |
| `feature/text-masking-phase3` | `2b764de` | 통합 브랜치 조상. 작업 트리 깨끗함. |
| `codex/phase3d-review`, `review/gemini-phase3d-audit` | `89391c1` | 고유 리뷰 커밋의 원래 그래프 유지. 동일 바이트의 문서와 스모크 3개는 `cfba7cb`로 보존. 두 작업 트리 깨끗함. |
| `phase3-final-validation` | `c78c2ab` | 통합 브랜치 조상인 detached 기준점. 작업 트리 깨끗함. |

이미 통합된 이미지·텍스트 작업 트리와 detached 검증 작업 트리는 기존 프로세스와 로컬 증거 사용 여부를 확인한 뒤 정리할 수 있다. 독립 리뷰 브랜치의 참조도 유지한다. Main 이력은 통합 브랜치의 조상이지만 실제 Main 작업 트리에 미커밋 변경이 있어 병합과 Push 준비는 보류한다.

Git 추적 파일에서 로컬 SQLite, 로그, ZIP, wheel, ONNX 모델과 실행용 환경 파일을 확인했다. 추적 목록에는 설정 예제 `.env.example`이 있다. 런타임과 브라우저 증거는 `.local-runtime/`에서 생성한다. 소스와 문서의 대표 키 패턴 검색은 일치 항목이 없었다. 회사 저장소의 별도 이력·시크릿 검사는 사내 이식 검증에 포함한다.
