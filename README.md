# Tool Box — 3 Tools Integration Kit (2026-11)

**이번 확정 대상 3개:** `PDF Write (Folio)` + `CyberChef Studio / Recipe Publish` + `Floating Drop (PairDrop 기반 WebRTC 파일 전송)`.

> ⛔ **SafeShare는 이번 작업 대상에서 제거했습니다.** 사용자가 정정한 최종 요구사항을 따릅니다. 기존 Tool Box가 운영 중인 Claude Skills는 공통 개발 플랫폼으로만 고려하며, 새 스킬을 강제 개발하지 않습니다.

## 한눈에 보기

| 도구 | 기존 원본 활용 | 추가 개발 | 초기 배포 형태 |
| --- | --- | --- | --- |
| PDF Write | `doktorigi/folio` MIT | 한글 작성·저장 오류 보강, Tool Box 인증/테마 | 정적 빌드 + React 얇은 래퍼 |
| CyberChef | `gchq/CyberChef` Apache-2.0 | 레시피 메타·권한·버전·게시, 간편 입력/결과 UI | 정적 빌드 + FastAPI/MySQL |
| **Floating Drop** | `schlagmichdoch/PairDrop` GPL-3.0 | 초대 룸에서 파일 버블 `가져가기`, 소유자 승인, 애니메이션, 직접/중계 연결 상태 | 별도 Node 서비스 + Nginx 프록시 + Tool Box 라우트 |

## Gemini에게 전달하는 방법

1. ZIP 전체를 회사 개발 환경의 **툴박스 프로젝트 루트 옆**에 압축 해제합니다. `scaffold`가 아니라 **계획/지시/체험용 자료**입니다. 기존 운영 소스에 바로 덮어쓰지 않습니다.
2. [00_GEMINI_START_PROMPT.md](00_GEMINI_START_PROMPT.md)를 그대로 Gemini/Claude Code에 입력합니다.
3. Gemini가 **최신 프로젝트를 직접 분석한 결과와 수정 계획을 먼저 제시**한 다음, 각 도구를 순서대로 원본에 가깝게 이식하도록 지시합니다.
4. `demos/floating-drop-ux-demo.html`을 Edge에서 직접 열어 원하는 파일 아이콘 애니메이션을 체험합니다. **전송은 시뮬레이션**이며 WebRTC 연결을 구현한 데모가 아닙니다.

## 포함 자료

- `00_GEMINI_START_PROMPT.md`: 한 번에 전달하는 핵심 지시문
- `docs/01_ARCHITECTURE.md`: React/CRA/FastAPI/MySQL/Nginx 기준 제안 구조
- `docs/02_FOLIO_PLAN.md`: Folio 원본 이식·한국어 대응
- `docs/03_CYBERCHEF_PLAN.md`: CyberChef 레시피 게시
- `docs/04_FLOATING_DROP_PLAN.md`: PairDrop 원본 재사용, 파일 아트/전송 애니메이션 UX
- `docs/05_SECURITY_NETWORK.md`: 사내 WebRTC 성공 반영, 필요 시 WebSocket fallback, 보안/저장 정책
- `docs/06_ACCEPTANCE_TESTS.md`: 도구별 테스트/수용 기준
- `prompts/`: 각 단계별 세부 Gemini 프롬프트
- `demos/floating-drop-ux-demo.html`: **실제 업로드·버블 배치·애니메이션 동작하는** 프런트엔드 인터랙션 시안 (통신 기능 미구현)
- `scripts/get_upstreams.sh`: 공식 원본 코드를 지정 폴더에 가져오는 예시 (사내망 접속 가능할 때 사용, 배포 작업 전 커밋 고정)

## 의도적으로 포함하지 않은 것

- 업스트림 Folio/CyberChef/PairDrop 소스와 빌드 결과: 각 공식 저장소에서 직접 받아야 합니다. 작성 시점/릴리스별 상태가 바뀌므로 개발 에이전트가 해당 코드·라이선스·호환성을 확인하게 했습니다.
- 기존 사내 툴박스의 최신 소스, SSO 설정, 회사 Nginx 설정
- 실제 P2P 연결/파일 서버 업로드 API: 사내 네트워크·DLP 정책을 확인하기 전 임의 전송 기능을 만들어 보안상 허점을 만들지 않기 위함입니다.

## 절대 오해하면 안 되는 핵심 제약

- 사용자가 **사내 WebRTC가 실제로 작동함을 재확인**했습니다. WebRTC P2P를 기본 전송 경로로 사용합니다. 다만 별도 사용자 PC·VLAN·VPN에서도 동일하게 전송되는지는 운영 반영 전에 실증합니다.
- PairDrop은 **GPL-3.0**입니다. 소스 포크·수정·배포·번들링 방법은 회사 오픈소스 정책/법무 기준으로 확인합니다. 프런트/백엔드 전체를 임의 복사해 사내 폐쇄 코드와 합치는 방식은 피합니다.
- PairDrop `WS_FALLBACK=true`를 켜면 파일 바이트가 **중계 서버를 거칩니다.** P2P와 달리 서버 네트워크/메모리/보안 위험이 있습니다. 승인 전 기본값 OFF, 켠 경우 사용자에게 명확히 알립니다.
- 모든 사내 직원에게 공개되는 저장소가 아닙니다. **랜덤 초대 코드/URL을 아는 인증된 참여자에게 파일 목록을 보여주고, 참여자가 가져가기 요청 → 호스트 승인(또는 호스트의 명시적 자동 승인 설정) → P2P 전송** 흐름을 사용합니다. 호스트 탭/브라우저 종료 시 룸도 종료하며 이미 다운로드한 파일은 수신자 기기에 남습니다.

## 공식 참고 자료

- Folio: https://github.com/doktorigi/folio
- CyberChef: https://github.com/gchq/CyberChef
- CyberChef Node API: https://github.com/gchq/CyberChef/wiki/Node-API
- PairDrop: https://github.com/schlagmichdoch/PairDrop
- PairDrop 자체 호스팅: https://github.com/schlagmichdoch/PairDrop/blob/master/docs/host-your-own.md
- PairDrop 자주 묻는 질문: https://github.com/schlagmichdoch/PairDrop/blob/master/docs/faq.md

**현재 패키지는 '이식용 아키텍처 + AI 코딩 에이전트 지시서 + 실제로 작동하는 UX 데모'이며, 완성된 세 가지 사내 서비스를 포함한 배포 ZIP이 아닙니다.**

## 2026-11-28 변경: 임시 공유방 동작 확정

- **공유방 모델:** 호스트 1명이 생성하며 충분히 무작위인 룸 토큰/초대 URL을 발급; 사내 인증된 동료만 참여 가능. 6자리 숫자 코드만 단독 비밀로 쓰지 말고 추측 방지(긴 랜덤 토큰 또는 추가 인증/시도 제한/짧은 TTL) 적용.
- **호스트가 파일 선택:** 서버 업로드 아님. 호스트 브라우저가 `File` 객체를 보유하고 참여자에게 파일명·형식·크기 등 메타데이터만 알림. 전송 중에는 원본 파일 바이트를 호스트 브라우저에서 읽음.
- **참여자:** 뒤늦게 들어와도 호스트가 살아 있다면 원하는 파일을 개별 `가져가기`; 실제 WebRTC P2P는 수신자마다 독립적으로 일어나므로 동시 수신자 수에 비례해 호스트 업로드 부담 증가.
- **종료:** 호스트가 `공유 종료` 또는 호스트 연결 종료(짧은 재연결 유예 이후)를 하면 룸과 목록은 즉시 폐기. 진행 중 전송은 중단. 수신자에게 이미 저장된 파일은 삭제하지 않음. 호스트 새로고침 시 파일 선택을 다시 요구할 수 있음.
- **네트워크:** 사내 WebRTC 동작 확인; 기존 패키지의 '실패' 가정은 폐기. 그래도 2-PC/VLAN/VPN 테스트는 반드시 별도로 실시하고 WebSocket 중계는 기본 OFF.

