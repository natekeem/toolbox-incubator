# Phase 3 통합 진행

- 브랜치 `integration/masking-phase3`, 작업 트리 `.local-runtime/masking-phase3-rc`.
- 복구 체크포인트 `8a3d0a4`. 복구 직후 ToolBox 테스트 44개, LiteIDP 키트 테스트 16개, Vite 빌드 통과. 새 합성 Holdout 12건에서 개발셋 템플릿 일치 0건, 엄격 Recall 100%. 표본이 작아 일반화 지표로 사용하지 않는다.
- 복구본에는 OCR 공통 탐지 브리지, 이미지 필수 검토, Ed25519 번들, Image 학습 후보 연결, 피드백 저장 제한, CLI 기존 출력 보호가 포함된다. 각 경로의 출시 검증은 계속 진행 중이다.
- Text 복사·다운로드와 서버 연결 CLI에 원본, 유효 정책, 필수 범위를 검증하는 경로를 연결했다. 필수 범위는 하이라이트로 수정하고 표 편집은 표 작업 영역에서 적용한다.
- Edge와 PaddleOCR로 공통 정책을 적용하고 Image에서 만든 후보의 승인·적용·롤백, 서버 검토 Text 다운로드, PNG 저장, 두 Agent의 동일 서명 번들 사용을 확인했다. 다른 사용자의 정책·검토 기록과 오래된 Image 검토 기록이 거부됐다. 테스트 화면과 결과는 `.local-runtime/phase3c/verified-e2e`에 있다.
- 재개 시 별도 통합 서버와 새 SQLite에서 기존 브라우저 회귀, 탐지 정확도, Queue 및 성능을 실행한다. 운영 이식은 기존 SQLite와 분리되어야 한다.
- 기존 명령은 `python -m pytest -q tests/test_phase3_features.py tests/test_phase3c_security.py`, `npm.cmd run build --prefix tool-box`, `python scripts/image_masking_stack.py`, `python tests/e2e_phase3c.py`다. 런타임과 환경 설정은 [Image Phase 3A 실행 문서](../IMAGE_MASKING_PHASE3A.md)를 참고한다.
- 남은 검증 범위는 [출시 체크리스트](RELEASE_CHECKLIST.md)에 기록한다.
