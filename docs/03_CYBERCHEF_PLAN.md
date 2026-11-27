# 03 — CyberChef Studio + Recipe Publish

원본: https://github.com/gchq/CyberChef (Apache-2.0). 데모: https://gchq.github.io/CyberChef/

## 두 단계로 구분

### 1단계: 원본 작업대 배포

- 원본을 고정 SHA로 받기. 빌드 및 경로 맞춤. 작업 목록/Recipe/입력/출력 4분할 UI를 보존.
- 브라우저 처리와 저장/다운로드/Worker가 정상 동작하는지 확인. 원본과 달리 단순 UI로 직접 재구현하지 않기.
- 원본 공유 URL은 `recipe`와 `input`을 동시에 포함할 수 있으므로 **일반 URL을 그대로 복사해 내부 게시 API에 보내지 않는다.**

### 2단계: Recipe Publish

- 편집기에서 **레시피 정의만** 추출해 JSON으로 전송. 입력 원문, 암호, 키, 예제 파일, 실행 결과는 기본 저장하지 않기. 레시피 매개변수에 비밀값이 직접 들어가는지 탐지·검토.
- 생성자 계정, 이름, 설명, category, 레시피 정의, 버전, 상태(draft/published/disabled), 접근 범위, 작성/수정일 저장.
- 서버에서 레시피 JSON 구조와 허용 operation을 검사; 위험한 작업이나 너무 큰 인코딩 체인은 게시 전 제한/승인.
- URL 예시 `/tools/recipe/{id}`. 공유 페이지에는 복잡한 Recipe 편집 UI 없이 **이름 → 입력 → 실행 → 결과** 제공. 실행은 검증된 CyberChef 브라우저 엔진을 사용.
- 저장한 레시피를 다시 원본 편집기로 열기. 수정은 새 버전으로 남기고 기존 공유 링크의 의미를 정의(고정 버전/최신 버전 중 택일).

## MySQL 설계 예시 (최신 repo 표준으로 조정)

```sql
CREATE TABLE toolbox_recipes (
  id VARCHAR(36) PRIMARY KEY,
  title VARCHAR(150) NOT NULL,
  description TEXT NULL,
  author_id VARCHAR(128) NOT NULL,
  recipe_json JSON NOT NULL,
  status ENUM('draft','published','disabled') NOT NULL DEFAULT 'draft',
  visibility ENUM('owner','authenticated') NOT NULL DEFAULT 'owner',
  version INT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);
```

위 SQL은 제품 구조 예시이고 기존 MySQL 버전 및 migration 규칙에 맞게 바꾸십시오. 게시 수정 이력에 대한 별도 버전 테이블은 필요시 구축합니다. 원본 입력 데이터는 테이블에 두지 않습니다.

## 안전 및 수용 기준

- `From Base64 → Gunzip → JSON Beautify` 등 정상 레시피를 게시하고 다른 계정에서 실행.
- 게시/수정/삭제 권한 점검. 비로그인/API 직접 접근 및 임의 ID 접근에 대한 서버 보호.
- URL, DB, 서버 로그, 오류 보고에 사용자의 입력/패스워드/토큰이 노출되지 않음.
- 인터넷 없이 내부 CDN 자산으로 실행, 기존 CyberChef 원본 기능 보존.
