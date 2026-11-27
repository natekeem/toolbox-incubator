# Gemini 단계별 작업 — CyberChef + Recipe Publish

`docs/03_CYBERCHEF_PLAN.md`를 읽고 원본 CyberChef를 빌드해 기존 Tool Box 보호 경로에 배포하세요. **기존 4분할 작업대를 다시 작성하지 말고** 빌드 원본을 유지하세요.

Recipe Publish는 신규 개발입니다. `recipe` 정의만 서버에 저장, 계정/권한/버전/상태를 MySQL로 관리, 게시 URL은 간단한 입력→실행→결과 UI로 제공합니다. 원본 URL에 포함될 수 있는 input 값이나 암호/토큰/키를 DB/URL에 저장하지 말고 검증하세요. 게시 실행은 신뢰할 수 있는 CyberChef 브라우저 엔진을 재사용하세요. 입력 파일은 기본적으로 서버에 업로드하지 않습니다.

완료 보고: upstream SHA, 배포 경로, React/Nginx/SSO 연동, CRUD/API 인증, Publish의 입력 제외 검증, 실제 레시피 테스트 증거.
