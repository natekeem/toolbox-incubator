# 01 — 통합 아키텍처

> 2026-08-13 시점에 제공된 구조 조사 보고서 기반. **현재 프로젝트 최신 코드로 반드시 재확인**하십시오.

## 기준 구조

- 프런트: `tool-box/` React 18, JavaScript, CRA/CRACO, `src/features/`, `src/styles/theme.css`, `src/styles/components.css`, `src/api/client.js`.
- 백엔드: `tool-box-ad/` FastAPI, MySQL `tool_registry`, `api/`, `services/`, `migrations/`.
- 프록시: Nginx 정적 앱 + FastAPI API 프록시, SSO/AD/OIDC/JWT.
- 실무적으로 PDF Write/CyberChef는 **원본 빌드된 정적 파일**을 보호된 경로에 두는 편이 이식 간단. PairDrop은 Node 시그널링/중계 서버를 유지한 별도 서비스.

```text
tool-box-workspace/
  tool-box/
    src/features/pdf-write/              # Tool Box 프런트 래퍼
    src/features/cyberchef/              # 원본 앱 임베드 래퍼 + 게시 목록
    src/features/floating-drop/           # 원본 PairDrop UI 커스텀 진입점
    src/styles/theme.css                 # 기존 디자인 토큰 재사용
    public/tool-integrations/pdf-write/   # Folio 원본 빌드 (보호 설정 필요)
    public/tool-integrations/cyberchef/   # CyberChef 원본 빌드
  tool-box-ad/
    api/recipe_publish.py                 # 기존 인증/권한이 적용된 CRUD API
    services/recipe_publish_service.py
    migrations/xxx_recipe_publish.sql
  services/pairdrop/                       # 별도 upstream clone/build, root app과 소스 분리
  docs/new-tools/                          # 라이선스/SHA/네트워크 검증/테스트 보고
```

## 데이터 경계

| 처리 | 기본 데이터 경로 | 서버 저장 |
| --- | --- | --- |
| Folio | 브라우저에서 PDF 오픈/수정/다운로드 | 없음 |
| CyberChef | 브라우저에서 입력 처리/레시피 적용 | 없음 |
| Recipe Publish | 브라우저에서 레시피 편집 → 서버에 **레시피 정의만** 게시 | 레시피 JSON, 버전, 작성자, ACL |
| Floating Drop WebRTC | 브라우저 A ↔ 브라우저 B P2P | 원칙적으로 없음 |
| Floating Drop TURN | 브라우저 A ↔ TURN ↔ 브라우저 B | 영구 저장 없음, 서버 네트워크 통과 |
| Floating Drop WS fallback | 브라우저 A ↔ PairDrop 서버 ↔ 브라우저 B | 영구 저장 없이 바이트 중계, 서버 데이터 가시성/트래픽 유의 |

## 인증·프록시

- Tool Box `ProtectedRoute`는 메뉴 렌더링만 막는다. 직접 URL(`/tool-integrations/...`) 접근, `/api/recipe-*` API, PairDrop WebSocket 업그레이드를 **프록시/백엔드에서도 인증**해야 한다.
- PairDrop 연결은 origin/cookie/header 정책과 WebSocket Upgrade, 정상 SSO 인증을 실제 운영 배포 구성에서 확인해야 한다. **Nginx 설정을 추측해서 임의의 인증 우회 경로를 만들지 말 것.**
- 다른 출처 iframe은 스크립트/스토리지/다운로드 제한을 받을 수 있다. 단독 탭 라우트도 비교 후 선택.
- 브라우저 WebRTC에 필요한 외부 STUN/TURN 기본 설정이 회사 정책과 충돌할 수 있으므로 `RTC_CONFIG`를 검토한다.

## 구현 경계

- **원본 엔진:** GitHub 공식 저장소를 특정 SHA로 fork/빌드, 원본 기능 회귀 테스트.
- **툴박스 UI:** 헤더·설명·메뉴·테마 토큰 등 바깥 shell, 원본 툴바는 보존.
- **추가 기능:** CyberChef Publish는 내부 API, Floating Drop은 원본 PairDrop 프런트엔드에 사용자가 원하는 인터랙션을 적용.
- **Tool Box Skill:** 기존 6개 스킬의 실제 패턴 확인. 모든 신도구가 스킬 내보내기를 이번 범위에 구현할 필요는 없다.

## 배포 전략

Phase 별 독립 커밋, 도구별 feature flag, reverse proxy 신규 경로 충돌 검사, 셀프 호스팅 라이선스 고지, 모니터링/로그 개인정보 제외, 명확한 롤백 순서.
