# CLAUDE.md

이 저장소에서 작업할 때 아래 규칙을 따른다.

## 현재 범위

- PDF Write: `tool-box/src/features/pdf-write/`, `upstreams/folio/`, `scripts/build_folio.mjs`
- CyberChef: `tool-box/src/features/cyberchef/`, `tool-box-ad/api/recipe_publish.py`, `scripts/build_cyberchef.py`
- Floating Drop: `tool-box/src/features/floating-drop/`, `services/pairdrop/`
- AI Text Masking: `tool-box/src/features/text-masking/`, `tool-box/src/features/masking-policy/`,
  `tool-box-ad/api/text_masking.py`, `tool-box-ad/api/masking_policies.py`
- 공통 Policy Pack: `liteidp/masking-kit/contracts/policy.schema.json`,
  `policy_packs/`, `benchmarks/`

## 작업 원칙

- 기존 기능과 라우트를 우선 유지한다.
- 데모 애니메이션을 실제 전송 성공 판정이나 보안 승인으로 대체하지 않는다.
- 파일 본문을 서버에 저장하거나 로그에 남기지 않는다.
- 외부 CDN, 공개 STUN/TURN, 미승인 LLM 엔드포인트를 기본값으로 추가하지 않는다.
- 마스킹 원문·LLM 응답·결과를 DB 또는 애플리케이션 로그에 기록하지 않는다.
- 원본 업스트림 코드를 임의로 재작성하지 않고 고정 버전과 라이선스를 유지한다.
- `extra='forbid'`를 포함한 동결 Policy Schema를 준수한다.
- 사용자가 명시적으로 요청하지 않는 한 문서, 빌드 산출물, 개인 설정 파일을 커밋하지 않는다.

## 필수 검증

```bash
pytest -v tests/test_backend_and_recipes.py tests/test_policy_benchmark_and_packs.py tests/test_text_masking_and_policies.py
node --test tests/test_pairdrop_signaling.mjs
cd tool-box && npm run build
```

변경 범위가 도구별로 명확하면 해당 테스트를 먼저 실행하고 전체 회귀가 필요할 때만 전체 스위트를 실행한다.

## 라우트와 API

- `/tools/pdf-write`
- `/tools/cyberchef`
- `/tools/recipe/:recipeId`
- `/tools/floating-drop`
- `/tools/text-masking`

백엔드 라우터는 모듈 레벨 `router`를 `tool-box-ad/app.py`에 정적 등록한다.
사용자 응답은 기존 `CommonResponse(success, data, message)` 계약을 따른다.

## 커밋

- 관련 변경을 한 논리적 커밋으로 묶는다.
- 커밋 메시지는 Conventional Commits를 사용한다.
- 커밋 전에 `git diff --stat`, `git diff --check`, 관련 테스트와 상태를 확인한다.
- 푸시 전 원격 브랜치와 작업트리 상태를 재확인한다.
