# Tool Box 신규 도구 통합 보고서 (`FINAL_INTEGRATION_REPORT.md`)

작성일: 2026-11-28  
대상 도구: **PDF Write (Folio)** · **CyberChef Studio + Recipe Publish** · **Floating Drop (PairDrop 기반)** · **AI Text Masking**
*(SafeShare 및 신규 Claude Skill 내보내기는 최종 지시에 따라 범위에서 제외함)*

---

## 1. 생성·수정 파일 목록 및 단계별 Git 커밋 이력

### 주요 디렉터리 및 파일
- **분석·라이선스·운영 문서**:
  - `docs/NEW_TOOLS_DISCOVERY.md` — 업스트림 실코드 분석, 데이터/인증 경계, 아키텍처 설계
  - `docs/THIRD_PARTY_LICENSES.md` — 업스트림 고정 SHA, 서브디펜던시 라이선스, 외부 STUN/CDN 0건 감사, GPL-3.0 준수 지침
  - `docs/06_ACCEPTANCE_TESTS.md` — `통과` / `미검증` 구분 수용 테스트 결과서
  - `deploy/nginx/toolbox-three-tools.conf` — 운영 Nginx `auth_request` 정적 자산·API·WebSocket 보호 설정
- **프런트엔드 (`tool-box/`)**:
  - `src/auth/AuthContext.jsx`, `src/components/ToolBoxHeader.jsx`, `src/pages/ToolBoxHome.jsx`, `src/styles/theme.css`, `src/styles/components.css`, `src/api/client.js`
  - `src/features/pdf-write/PdfWriteFeature.jsx` — Folio 임베드 래퍼, 테마 동기화, Whiteout/Redact 보안 경고
  - `src/features/cyberchef/CyberChefStudioFeature.jsx`, `RecipeRunnerPage.jsx`, `CyberChef.css` — CyberChef 스튜디오, 순수 레시피 게시 모달/카탈로그, 공유 URL 로컬 워커 실행기
  - `src/features/floating-drop/FloatingDropFeature.jsx`, `TransferUIAdapter.js`, `FloatingDrop.css` — 떠다니는 파일 버블 공간 UI, 요청별 승인, 실시간 바이트 진행률 및 SHA-256 상태 표시
- **백엔드 (`tool-box-ad/`)**:
  - `app.py`, `auth.py`, `db.py` — SSO 세션/JWT 검증, `/api/auth/verify`, 보호된 `/tool-integrations/*` 및 `/pairdrop/*` HTTP·WS 프록시
  - `api/tools.py`, `api/recipe_publish.py`, `services/recipe_publish_service.py`, `services/allowed_cyberchef_ops.json` — `tool_registry` Feature Flag, CyberChef 레시피 CRUD·버전 이력·입력/비밀키/외부통신 차단 스캐너
  - `migrations/001_toolbox_three_tools.sql` — MySQL 8.0 표준 DDL 및 롤백 SQL
- **독립 시그널링 서비스 (`services/pairdrop/`)**:
  - `server/index.js`, `server.js`, `ws-server.js`, `peer.js`, `sso-guard.js`, `share-room-manager.js`, `rtc_config.intranet.json`
  - `public/engine.html`, `public/scripts/floating-drop-engine.js`, `LICENSE` (GPL-3.0), `MODIFICATIONS.md`
- **재현 빌드·패치·자동 검증 스위트**:
  - `patches/folio-korean-toolbox.patch`, `scripts/prepare_noto_sans_kr.py`, `scripts/build_folio.mjs`, `scripts/build_cyberchef.py`, `scripts/dev_stack.py`, `scripts/diagnose_webrtc_matrix.mjs`, `scripts/get_upstreams.ps1`
  - `tests/test_backend_and_recipes.py`, `tests/test_pairdrop_signaling.mjs`, `tests/e2e_browser_three_tools.py`, `tests/artifacts/e2e/*`

---

## 2. 원본 오픈소스 버전·커밋·라이선스 및 고지 방법

| 도구 | 원본 저장소 | 고정 버전 / Commit SHA | 라이선스 | 고지 및 격리 조치 |
| --- | --- | --- | --- | --- |
| **PDF Write** | `doktorigi/folio` | `v0.7.0` (`b366581f27953a18b057a15d7c3fb028011e8eb6`) | **MIT** + **SIL OFL 1.1** (`Noto Sans KR`) | 배포 경로 내 `LICENSE-Folio-MIT.txt`, `fonts/LICENSE-NotoSansKR-OFL.txt` 동봉 |
| **CyberChef** | `gchq/CyberChef` | `v11.6.0` (`f464d62c7c943cda9749a765932a7548ba9bfb16`) | **Apache-2.0** | 공식 릴리스(`SHA-256: 6b6518c6...`) 원형 보존 및 `LICENSE-CyberChef-Apache-2.0.txt` 동봉 |
| **Floating Drop** | `schlagmichdoch/PairDrop` | `v1.11.3` (`372814cf19d13dcc77300b23f4ff9f638458bb42`) | **GPL-3.0-only** | `services/pairdrop/` 별도 프로세스/프레임 격리, `LICENSE` 전문 및 `MODIFICATIONS.md` 변경 내역 명시 (법무 검토 필수) |

---

## 3. 각 도구의 라우트, 접근 통제 및 검증 스크린샷

| 도구 | 프런트 라우트 | 보호된 정적/프록시 경로 | 접근 제한 | 검증 스크린샷 |
| --- | --- | --- | --- | --- |
| **공통 홈** | `/` | `/api/tools` | SSO 필수 (`ProtectedRoute` + API `401`) | `tests/artifacts/e2e/01_toolbox_home_dark.png`, `01b_toolbox_home_light.png` |
| **PDF Write** | `/tools/pdf-write` | `/tool-integrations/pdf-write/*` | SSO 필수 (비로그인 시 정적 파일 직접 요청도 `401`) | `tests/artifacts/e2e/02_pdf_write_folio_korean.png` |
| **CyberChef Studio** | `/tools/cyberchef` | `/tool-integrations/cyberchef/*`, `/api/recipes` | SSO 필수, 작성자/관리자 수정·삭제 인가 | `tests/artifacts/e2e/03_cyberchef_publish_modal.png` |
| **Recipe 공유 실행** | `/tools/recipe/:id` (`?v=`) | `/api/recipes/:id` | `authenticated` 또는 `owner` 전용 | `tests/artifacts/e2e/04_cyberchef_recipe_runner.png` |
| **Floating Drop** | `/tools/floating-drop` (`?room=`) | `/pairdrop/*`, `ws(s)://.../pairdrop/server` | SSO 필수 + 서명된 `X-ToolBox-Assertion` + 초대 룸 멤버십 | `tests/artifacts/e2e/05_floating_drop_host_approval.png`, `06_floating_drop_receiver_completed.png` |

---

## 4. 핵심 기능 실측 결과

1. **Folio 한글 텍스트 저장·재열기**:
   - `bake.js`에서 `StandardFonts` → `DejaVu` → `NotoSansKR-Regular/Bold` 서브셋 임베딩 폴백 및 주석 `PDFHexString.fromText()`(UTF-16BE) 적용 완료.
   - 실측: Microsoft Edge 브라우저 내 Folio에서 `한글 테스트 가나다`, `담당자: 김철수 · 2026년 11월`, `특수문자 !@#$%^&*() ₩12,500` 추가 후 저장(`7,955 bytes` 서브셋 PDF) → Folio 재열기 및 외부 `pypdf` 텍스트 추출 시 `?` 발생 **0건**, 전 문자 100% 일치.
2. **CyberChef 게시 레시피 실행**:
   - 작성자(`User 1`)가 Input 창에 민감 문자열을 둔 상태에서 `From Base64 → Gunzip → JSON Beautify`를 게시해도 Input 데이터는 0바이트도 전송/저장되지 않음.
   - 동료(`User 2`)가 공유 URL 접속 후 Gzip+Base64 페이로드를 실행했을 때 브라우저 내부 `ChefWorker`가 `Compression.js`·`Code.js`를 로컬 로드해 **5ms** 만에 정확한 정렬 JSON을 반환함.
3. **Floating Drop 파일 전송 실측**:
   - 현재 개발 PC(`localhost` / `<dev-host>`)를 통한 독립 브라우저 세션(`User 1` ↔ `User 2`) 간 실제 PairDrop `RTCPeerConnection` + `RTCDataChannel` 전송 완료:
     - **1MB 바이너리**: `SHA-256 e7221d4b...` 송수신 100% 일치 (미승인 상태에서는 전송 미시작 확인).
     - **50MB 바이너리**: **9.16초 (`5.46 MB/s`)**, `SHA-256 30db4597...` 송수신 100% 일치.
   - **한계 명시**: 물리적으로 분리된 **사내 2대 PC / 교차 VLAN / VPN 구간** 실측은 사내망 반입 후 반드시 수행해야 하므로 `미검증`으로 구분함.

---

## 5. Floating Drop 연결 경로·자원 한도·데이터 보관 정책

- **실제 연결 경로**: `WebRTC P2P 직접 연결 (host ↔ host)` 기본 (`WS_FALLBACK=false`, 외부 Google STUN 제거).
- **서버 자원 및 용량 한도**:
  - 서버 디스크/DB 파일 저장: **없음 (0 bytes)**. 호스트 브라우저 `File` 객체에서만 스트리밍.
  - 방당 최대 게시 파일 수: **20개**, 단일 파일 기본 정책 한도: **100MB** (`PAIRDROP_MAX_FILE_BYTES`로 조정 가능).
  - 호스트 동시 P2P 업로드 제한: 세션당 최대 **2개** (`MAX_CONCURRENT_UPLOADS = 2`), 초과 요청은 자동 FIFO 대기열 처리.
  - 입장 코드 방어: 192-bit `roomToken` URL 또는 8자리 영숫자 코드(`XXXX-XXXX`, 5분 내 5회 실패 시 잠금, 방 기본 만료 TTL 2시간).
- **영구 보관 및 로그 정책**: 파일 본문이나 임의 파일 내용을 서버 로그에 남기지 않으며, 호스트 `공유 종료` 또는 연결 종료(유예 기본 15초) 시 룸 메타데이터를 메모리에서 즉시 소거함.

---

## 6. 보안 및 DLP 정책 검토 결과

- **정적 자산·WS 우회 차단**: Nginx `auth_request /_auth_verify` 및 FastAPI 게이트웨이 양단에서 쿠키/JWT 인증 없이는 정적 HTML/JS와 WebSocket 핸드셰이크(`verifyClient` HTTP 401)가 모두 차단됨.
- **전사 파일 자동 노출 원천 제거**: 원본 PairDrop의 사설 IP 통합 룸(`127.0.0.1`) 자동 참가 로직을 비활성화(`DISABLE_IP_ROOM=true`)하여 초대받지 않은 직원은 방이나 파일 존재 자체를 볼 수 없음.
- **Whiteout 오용 방지**: Folio의 `Whiteout`은 시각적 가림일 뿐 텍스트가 남아 있음을 상단 경고 배너와 상태바에서 명확히 안내하고 영구 삭제용 `Redact` 도구를 구분함.
- **DLP 유의사항**: WebRTC P2P는 브라우저 간 암호화(DTLS/SCTP) 직접 전송이므로 네트워크 프록시 기반 DLP가 패킷 본문을 검사하지 못할 수 있음. 사내 보안팀의 P2P 허용 등급/파일 크기 정책 확인 후 공개 범위를 결정해야 함.

---

## 7. 롤백 절차 (도구별 독립 롤백)

1. **즉시 런타임 롤백 (무중단, 5초 이내)**:
   - 관리자 계정으로 Tool Box 홈 화면 또는 `PATCH /api/tools/{pdf-write|cyberchef|floating-drop}/toggle` (`{"enabled": false}`) 호출 → 해당 도구의 메뉴 노출, 정적 번들 접근(`503`), 프록시/WS 연결이 즉시 차단되며 다른 기존 도구에는 영향이 없음.
2. **인프라/DB 롤백**:
   - PairDrop 중지: `services/pairdrop` 프로세스 종료 및 Nginx `/pairdrop/` 블록 비활성화.
   - CyberChef DB 롤백: `tool-box-ad/migrations/001_toolbox_three_tools.sql` 하단 주석의 역순 DDL 실행.
   - Git 커밋 롤백: 도구별로 커밋이 분리되어 있으므로 개별 `git revert` 가능.

---

## 8. 도구별 정식 운영 반영 가능 여부 판정 및 남은 Blocker

| 도구 | 현시점 운영 준비도 | 사내 정식 오픈 전 남은 확인 사항 (Blocker) |
| --- | --- | --- |
| **1. PDF Write (Folio)** | **즉시 스테이징/운영 반영 가능** | 사내 SSO Nginx `/tool-integrations/pdf-write/` 경로 연결 확인만 수행하면 즉시 오픈 가능 |
| **2. CyberChef Studio + Publish** | **즉시 스테이징/운영 반영 가능** | 운영 MySQL에 `001_toolbox_three_tools.sql` 적용 및 사내 실제 `get_current_user` 의존성 연결 후 오픈 가능 |
| **3. Floating Drop** | **사내 스테이징 검증 후 조건부 오픈** | ① **사내 물리적 2-PC / 타 VLAN / VPN 실제 파일 전송 매트릭스 재현 검증** 필수<br>② **PairDrop GPL-3.0** 사내 배포/소스 공개 방식에 대한 법무·오픈소스팀 확인<br>③ 사내 DLP/보안팀의 P2P 파일 전송 용량·허용 범위 승인 (`WS_FALLBACK`은 승인 전 반드시 `false` 유지) |
