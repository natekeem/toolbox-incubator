# 06 — 도구 이식 수용 테스트 결과

각 항목을 **`통과` / `실패` / `미검증`**으로 명확히 구분하여 실제 검증 증거와 함께 기록합니다.  
> **환경 구분**: 본 개발 환경은 사외 독립 Windows 11 PC(`<dev-host>` / `localhost`, Microsoft Edge Headless/Chromium + FastAPI + Node v24.17.0)이므로, 로컬/단일 인터페이스 실측 통과 항목과 사내 실망(물리적 2-PC·교차 VLAN·VPN·실제 SSO·법무 승인) 반입 후 검증해야 할 `미검증` 항목을 엄격히 분리했습니다.

---

## 공통

- [x] **통과** — 공통 Tool Box 헤더/SSO/툴 등록(`tool_registry`)/라우트/다크·라이트 모드/반응형 동작  
  - 증거: `tests/artifacts/e2e/01_toolbox_home_dark.png`, `01b_toolbox_home_light.png`, `tests/e2e_browser_three_tools.py`
- [x] **통과** — 직접 정적 URL(`/tool-integrations/*`), API(`/api/*`), WebSocket(`/pairdrop/server`) 경로를 이용한 인증 우회 불가 (`401 Unauthorized` / WS `401` 거부)  
  - 증거: `tests/test_backend_and_recipes.py::test_unauthenticated_static_and_api_access_blocked`, `tests/test_pairdrop_signaling.mjs`
- [x] **통과 (기술 점검 완료) / 사내 보안 최종 승인 대기** — 모든 외부 CDN·폰트·STUN/TURN 서버 호출 파악 및 차단 (`NotoSansKR` 로컬 번들링, `rtc_config.intranet.json`에서 외부 Google STUN 제거 완료)  
  - 증거: `docs/THIRD_PARTY_LICENSES.md`, `services/pairdrop/rtc_config.intranet.json`
- [x] **통과** — upstream SHA·MIT/OFL-1.1/Apache-2.0/GPL-3.0 및 제3자 고지 포함  
  - 증거: `docs/THIRD_PARTY_LICENSES.md`, `services/pairdrop/LICENSE`, `services/pairdrop/MODIFICATIONS.md`
- [x] **통과 (아키텍처 분리) / 미검증 (사내 운영 LLM 부하 병행 측정)** — Folio/CyberChef는 100% 브라우저 연산, PairDrop은 별도 Node 프로세스로 분리되어 FastAPI 이벤트 루프 블로킹 없음. 사내 실 LLM Proxy 병행 부하 측정은 사내 반입 후 확인 필요
- [x] **통과** — 도구별 독립 롤백 가능 (`PATCH /api/tools/{slug}/toggle` 즉시 `503` 전환 및 복구 검증, 독립 커밋 분리)  
  - 증거: `tests/test_backend_and_recipes.py::test_authenticated_static_assets_and_feature_flag_rollback`

---

## PDF Write (`doktorigi/folio` @ `b366581f`)

- [x] **통과** — 샘플 PDF 가져오기/편집기 렌더링/로컬 저장 (`18/18` 단위 테스트 + Edge E2E 통과)  
  - 증거: `upstreams/folio/test/korean.test.mjs`, `tests/artifacts/e2e/02_pdf_write_folio_korean.png`
- [x] **통과** — 한글/숫자/특수문자(`한글 테스트 가나다`, `김철수`, `2026년 11월`, `!@#$%^&*() ₩12,500`) 입력 → 서브셋 저장(7.9KB / 19KB) → 외부 뷰어(`pdf.js` 및 Python `pypdf`)에서 재열기 → `?` 발생 0건, 문자 100% 보존  
  - 증거: `tests/artifacts/folio_korean_verified.pdf`, `tests/artifacts/e2e/e2e_folio_browser_saved.pdf`
- [x] **통과** — 주석(한글 UTF-16BE 스티키 노트 포함)·서명(드로잉/타이핑/PKCS#12 인증서)·이미지·페이지 회전(0/90/180/270°)·추출·암호(AES-256)·폼 편집 회귀 보존  
  - 증거: `upstreams/folio/test/bake.test.mjs`, `upstreams/folio/test/features.test.mjs`, `upstreams/folio/test/korean.test.mjs`
- [x] **통과** — `Whiteout`이 실제 `Redaction`인 것처럼 표시되지 않음 (상단 보안 배너 + 툴 선택 시 상태바 명시 경고 + 테스트 검증)  
  - 증거: `tool-box/src/features/pdf-write/PdfWriteFeature.jsx`, `tests/artifacts/e2e/02_pdf_write_folio_korean.png`

---

## CyberChef Studio + Recipe Publish (`gchq/CyberChef` @ `v11.6.0` / `f464d62c`)

- [x] **통과** — 공식 4분할 작업대와 브라우저 원본 레시피 실행 동작  
  - 증거: `tests/artifacts/e2e/03_cyberchef_publish_modal.png`
- [x] **통과** — 복잡한 Recipe(`From Base64 → Gunzip → JSON Beautify`) 저장 및 Studio로 다시 열기(`?openRecipe=`)  
  - 증거: `tests/e2e_browser_three_tools.py`, `tests/test_backend_and_recipes.py`
- [x] **통과** — 원문 입력/암호 키(`AES`, `HMAC`, `JWT`, PEM, 토큰)/외부 요청(`HTTP request`)을 보존·허용하지 않는 게시 JSON/URL 보안 검증  
  - 증거: `tool-box-ad/services/recipe_publish_service.py`, `tests/test_backend_and_recipes.py::test_recipe_publish_blocks_inputs_secrets_and_dangerous_ops`
- [x] **통과** — 다른 테스트 계정(`user2` / `User 2`)으로 공유 URL(`/tools/recipe/:id`) 접근 및 브라우저 로컬 워커 단순 실행 확인  
  - 증거: `tests/artifacts/e2e/04_cyberchef_recipe_runner.png`
- [x] **통과** — 게시 목록/비공개(`owner`)/비활성화(`disabled`)/삭제/버전(`v1`, `v2`, `?v=1` 고정) 권한 테스트  
  - 증거: `tests/test_backend_and_recipes.py::test_recipe_publish_acl_and_versioning_roundtrip`

---

## Floating Drop (`schlagmichdoch/PairDrop` @ `v1.11.3` / `372814cf`)

- [ ] **미검증 (사내 물리적 2-PC / 교차 VLAN / VPN 실망 필요)** — **서로 다른 사내 물리 PC** 간 동일 VLAN / 이종 VLAN / VPN 구간 연결 매트릭스 실측  
  - 비고: 현재 단일 개발 PC(`localhost` / `<dev-host>`) 상에서 서로 분리된 2개 브라우저 컨텍스트 간 실제 WebRTC `RTCPeerConnection` + `RTCDataChannel`(`host ↔ host`) 연결을 검증 완료했으며, 사내 반입 즉시 실행할 수 있는 `scripts/diagnose_webrtc_matrix.mjs` 가이드를 함께 제공함.
- [x] **통과 (단일 PC 멀티 브라우저 컨텍스트 WebRTC 실전송 기준)** — 실제 **1MB** 및 **50MB** 바이너리 파일 WebRTC DataChannel 전송(`50MB: 9.16초, 5.46 MB/s`), 수신 바이트 **SHA-256 100% 일치**  
  - 증거: `tests/artifacts/e2e/e2e_verification_report.json`, `tests/artifacts/e2e/06_floating_drop_receiver_completed.png`
- [x] **통과** — B가 떠 있는 파일을 클릭해 `가져가기` 요청 → A 승인 후 실제 전송; 미승인/거절 시 파일 전송 시작되지 않음  
  - 증거: `tests/artifacts/e2e/05_floating_drop_host_approval.png`, `tests/test_pairdrop_signaling.mjs`
- [x] **통과** — 전사 IP 자동 발견(`join-ip-room`) 차단 및 초대되지 않은 다른 직원에게 파일 목록 메타데이터 비노출  
  - 증거: `tests/test_pairdrop_signaling.mjs`
- [x] **통과** — WebRTC P2P 후보(`host ↔ host`, RTT) 실시간 조회 및 UI 표시 구현  
  - 증거: `services/pairdrop/public/scripts/floating-drop-engine.js`, `06_floating_drop_receiver_completed.png`
- [ ] **미검증 (사내 보안 승인 전 OFF 유지)** — 회사 승인 시 `WS_FALLBACK=true` 활성화 및 운영 서버 네트워크 사용량 측정 (현재 지침에 따라 기본 `WS_FALLBACK=false` 유지)
- [x] **통과** — 거절/연결 단절/방 종료 시 애니메이션이 성공을 표시하지 않고 즉시 실패/중단 상태로 전환  
  - 증거: `services/pairdrop/public/scripts/floating-drop-engine.js`, `FloatingDropFeature.jsx`
- [x] **통과** — `prefers-reduced-motion: reduce` 환경에서 애니메이션 비활성화 및 하단 접근성 파일 목록/상태 정상 표시  
  - 증거: `tool-box/src/features/floating-drop/FloatingDrop.css`
- [x] **통과** — 반응형 레이아웃, 키보드(`Enter`/`Space`) 버블 조작, 파일 드래그&드롭 및 `+ 전송할 파일 선택` 버튼 동작
- [x] **통과** — 호스트 입장 코드(`XXXX-XXXX`, 5회 오입력 시 Rate Limit 잠금) 및 192-bit 초대 URL, 늦게 입장한 수신자에게 기존 파일 메타데이터 동기화, 서버 파일 본문 저장 0건 검증  
  - 증거: `tests/test_pairdrop_signaling.mjs`, `tests/e2e_browser_three_tools.py`
- [x] **통과** — 요청별 승인 기본값(`autoApprove=false`) 및 호스트의 명시적 자동 승인 토글 동작, 호스트 동시 업로드 제한(`MAX_CONCURRENT_UPLOADS=2`) 및 대기열 구현
- [x] **통과** — 호스트 `공유 종료` 클릭 또는 탭 종료(재연결 유예 경과) 시 룸/목록 즉시 폐기 및 신규 입장 차단, 이미 다운로드 완료한 수신자 파일 유지  
  - 증거: `tests/test_pairdrop_signaling.mjs`, `tests/e2e_browser_three_tools.py`
- [ ] **미검증 (사내 법무·보안팀 정책 확정 필요)** — 사내 DLP 정책 연동 기준 확정 및 PairDrop **GPL-3.0** 사내 소스 고지/배포 방식 법무 최종 승인

---

## AI Text Masking 및 Shared Security Policy

- [x] **통과** — `/tools/text-masking` 보호 라우트와 텍스트 마스킹 API가 공통 인증 및 `CommonResponse` 계약을 사용함
- [x] **통과** — 동결된 `policy.schema.json` v1.0 계약을 강제하며 한글, 멀티라인, CRLF, 이모지에 대한 코드포인트·UTF-16 오프셋 매핑을 제공함
- [x] **통과** — 원문 텍스트, 세그먼트, LLM 응답 또는 마스킹 결과를 DB 및 애플리케이션 로그에 저장하지 않음
- [x] **통과** — 모든 마스킹 응답은 검토 필요 상태를 기본값으로 하고 자동 반출을 허용하지 않음
- [x] **통과** — 합성 반도체 데이터셋 232건과 4개 벤치마크 모드를 검증함
  - 증거: `benchmarks/datasets/semi_security_eval_v1_summary.json`, `benchmarks/results/BENCHMARK_REPORT.md`
- [ ] **미검증** — 사내 승인된 운영 LLM 엔드포인트의 정확도·지연시간·가용성 실측
- [ ] **미검증** — 실제 사내 민감 데이터 분류 기준과 전사 강제 정책 거버넌스 확정
