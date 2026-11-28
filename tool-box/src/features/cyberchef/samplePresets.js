/**
 * Curated multi-tool sample recipes for CyberChef Studio (13 practical presets).
 * Covers high-frequency Korean enterprise & developer workflows (processed 100% locally in browser).
 */
export const SAMPLE_RECIPE_CATEGORIES = [
  '전체',
  '한글 · 텍스트 정리',
  '로그 · 페이로드',
  '네트워크 · 데이터',
  '개인정보 보호',
  '인증 · 보안',
  '포렌식 · 무결성',
];

export const CYBERCHEF_SAMPLE_PRESETS = [
  {
    id: 'sample-unescape-korean-json',
    title: '깨진 한글 유니코드(\\uXXXX) 및 HTML 엔티티 복원 · 정렬',
    category: '한글 · 텍스트 정리',
    badge: '3단계 조합 · 인기',
    goal: 'API 응답이나 크롤링·레거시 로그에서 \\uC0AC\\uB0B4 또는 &#49436; 처럼 깨져 보이는 한글과 특수기호를 원래 글자로 복원하고 보기 좋게 정렬합니다.',
    expectedResultHint: '"사내 보안 점검 & 시스템 공지", "전사 임직원", "<KST>" 등 모든 한글과 기호가 정상 복원된 JSON이 출력됩니다.',
    stepsDetail: [
      { op: 'Unescape Unicode Characters', role: '\\uAC00 형태의 유니코드 이스케이프 코드를 실제 한글로 복원' },
      { op: 'From HTML Entity', role: '&amp;, &lt;, &#51204; 등 HTML 문자 엔티티를 원래 기호·한글로 변환' },
      { op: 'JSON Beautify', role: '복원된 한 줄 응답 데이터를 계층 구조로 들여쓰기 정렬' },
    ],
    recipe_json: [
      { op: 'Unescape Unicode Characters', args: ['\\u'] },
      { op: 'From HTML Entity', args: [] },
      { op: 'JSON Beautify', args: ['  ', false, true] },
    ],
    sampleInput:
      '{"notice":"\\uC0AC\\uB0B4 \\uBCF4\\uC548 \\uC810\\uAC80 &amp; \\uC2DC\\uC2A4\\uD15C \\uACF5\\uC9C0","schedule":"2026-11-29 22:00 ~ 24:00 &lt;KST&gt;","target":"&#51204;&#49324; &#51076;&#51649;&#50896;","contact":"sec-ops@toolbox.internal"}',
  },
  {
    id: 'sample-email-extract-dedup',
    title: '문서·메일 본문에서 이메일 주소만 추출 · 소문자 통일 · 중복 제거',
    category: '한글 · 텍스트 정리',
    badge: '4단계 조합 · 인기',
    goal: '회의록, 품의서, 메일 수신자란에서 이름·부서·기호가 뒤섞인 텍스트를 붙여넣으면 순수 이메일 명단만 깔끔하게 정리합니다.',
    expectedResultHint: '대소문자가 섞여 중복 기재된 이메일들이 소문자로 통일·정렬되어 고유 수신자 목록만 남습니다.',
    stepsDetail: [
      { op: 'Extract email addresses', role: '복잡한 본문 속에서 이메일 주소 형식만 모두 추출' },
      { op: 'To Lower case', role: '대소문자가 섞인 이메일 계정을 소문자로 일괄 통일' },
      { op: 'Sort', role: '추출된 이메일 목록을 알파벳순으로 정렬' },
      { op: 'Unique', role: '중복된 수신자 이메일을 제거하여 1건씩만 유지' },
    ],
    recipe_json: [
      { op: 'Extract email addresses', args: [false, false, false] },
      { op: 'To Lower case', args: [] },
      { op: 'Sort', args: ['Line feed', false, 'Alphabetical (case insensitive)'] },
      { op: 'Unique', args: ['Line feed', false] },
    ],
    sampleInput: [
      '참석자: 김민수 프로 <Minsu.Kim@toolbox.internal>, 이서연 선임(seoyeon.lee@toolbox.internal);',
      '협조 부서: 박준호 책임 [junho.park@partner-kr.co.kr], 김민수 <minsu.kim@toolbox.internal>',
      '추가 참조: 정유진 매니저 (Yujin.Jung@toolbox.internal), 이서연 <SEOYEON.LEE@toolbox.internal>',
    ].join('\n'),
  },
  {
    id: 'sample-config-diff',
    title: '배포 전·후 설정 파일 / 문구 변경점(Diff) 줄 단위 비교',
    category: '한글 · 텍스트 정리',
    badge: '2단계 조합 · 인기',
    goal: '구분선(---) 위·아래에 변경 전 텍스트와 변경 후 텍스트를 넣으면 불필요한 줄 끝 공백을 정리한 뒤 추가·삭제된 줄을 색상으로 비교합니다.',
    expectedResultHint: '변경된 타임아웃 수치, 포트, 신규 추가된 보안 옵션 줄이 초록색(추가)/빨간색(삭제)으로 선명하게 하이라이트됩니다.',
    stepsDetail: [
      { op: 'Find / Replace', role: '비교 오탐을 유발하는 각 줄 끝의 불필요한 공백·탭 문자 제거' },
      { op: 'Diff', role: '--- 구분선 기준 전·후 본문을 줄(Line) 단위로 비교하여 차이점 하이라이트' },
    ],
    recipe_json: [
      { op: 'Find / Replace', args: [{ option: 'Regex', string: '[ \\t]+$' }, '', true, false, true, false] },
      { op: 'Diff', args: ['\\n---\\n', 'Line', true, true, false, false] },
    ],
    sampleInput: [
      '# [변경 전] 운영 게이트웨이 설정',
      'server.port=8080   ',
      'session.timeout=1800',
      'auth.mfa.enabled=false',
      'cors.allowed=https://intra.corp.kr',
      '---',
      '# [변경 후] 운영 게이트웨이 설정',
      'server.port=8443',
      'session.timeout=3600',
      'auth.mfa.enabled=true',
      'cors.allowed=https://intra.corp.kr',
      'audit.log.retention_days=90',
    ].join('\n'),
  },
  {
    id: 'sample-b64-gunzip-json',
    title: '압축된 API/클라우드 로그 복원 및 JSON 정렬',
    category: '로그 · 페이로드',
    badge: '3단계 조합',
    goal: 'Base64로 인코딩된 Gzip 압축 페이로드를 바이너리 해제 후 읽기 쉬운 계층형 JSON으로 복원합니다.',
    expectedResultHint: '압축 해제된 사내 게이트웨이 트레이스 JSON 객체(한글 부서명·경로 포함)가 2칸 들여쓰기로 출력됩니다.',
    stepsDetail: [
      { op: 'From Base64', role: 'Base64 문자열을 원본 Gzip 압축 바이트 스트림으로 디코딩' },
      { op: 'Gunzip', role: 'Gzip 헤더 압축을 해제하여 원본 UTF-8 JSON 문자열 복원' },
      { op: 'JSON Beautify', role: '한 줄로 압축된 JSON을 2칸 들여쓰기 계층 구조로 정렬' },
    ],
    recipe_json: [
      { op: 'From Base64', args: ['A-Za-z0-9+/=', true, false] },
      { op: 'Gunzip', args: [] },
      { op: 'JSON Beautify', args: ['  ', false, true] },
    ],
    sampleInput:
      'H4sIAAAAAAACCqtWKk4tKstMTlWyUlAKyc/Pccqv0HVPLEktT6xU0lFQSs0rA8kUFOWn6GYX6RqCxEqKEpNTPVNA4iVFukYGRmaGhkYWuhYWJmDpHKDuvORK32KgAhMjoEAp0Aogu1opJbWgBKTrde+GN3O3vG0Bkjvetk55vWzNmwUtb7qWvO1pABlQlJ8Ddk5qbkFOfmVqqlItyCFlqXklICOjq5WS81NACowMDIASBYklGSDV+okFmfolQB8Ug9TjU1SUmpxZkApUFlsLAAtkJkD/AAAA',
  },
  {
    id: 'sample-epoch-to-kst',
    title: '로그 속 유닉스 타임스탬프(Epoch) 추출 → 한국 표준시(KST) 일괄 변환',
    category: '로그 · 페이로드',
    badge: '3단계 조합 · 인기',
    goal: '여러 줄의 이벤트/DB 로그에서 10자리 Epoch 타임스탬프 숫자를 뽑아 한국 시간대(Asia/Seoul, KST) 날짜·시각으로 일괄 변환합니다.',
    expectedResultHint: '각 타임스탬프가 2026-11-28 09:33:20 KST 형태의 한국 표준시 문자열로 줄 맞춰 변환됩니다.',
    stepsDetail: [
      { op: 'Regular expression', role: '로그 문장 속에서 10자리 유닉스 타임스탬프 숫자만 목록으로 추출' },
      { op: 'Fork', role: '추출된 여러 줄의 타임스탬프를 한 줄씩 개별 분기하여 연속 처리' },
      { op: 'Translate DateTime Format', role: 'UTC 기준 초(X) 단위를 한국 시간대(Asia/Seoul) 포맷으로 변환' },
    ],
    recipe_json: [
      {
        op: 'Regular expression',
        args: ['User defined', '\\b1\\d{9}\\b', true, true, false, false, false, false, 'List matches'],
      },
      { op: 'Fork', args: ['\\n', '\\n', true] },
      {
        op: 'Translate DateTime Format',
        args: ['UNIX timestamp (seconds)', 'X', 'UTC', 'YYYY-MM-DD HH:mm:ss [KST]', 'Asia/Seoul'],
      },
    ],
    sampleInput: [
      'event=SESSION_START user=emp-1002 ts=1795826000',
      'event=POLICY_CHECK  user=emp-1002 ts=1795829600',
      'event=TOKEN_REFRESH user=emp-1002 ts=1795912400',
    ].join('\n'),
  },
  {
    id: 'sample-weblog-ip-stats',
    title: '웹 서버 접속 로그 외부 IP 추출 · 대역 정렬 · 호출 횟수 집계',
    category: '로그 · 페이로드',
    badge: '3단계 조합',
    goal: '대량 웹 액세스 로그에서 사설/루프백 IP를 제외한 외부 공인 IP만 뽑아 대역별로 정렬하고 요청 빈도를 집계합니다.',
    expectedResultHint: '공인 IPv4 대역순으로 정렬된 고유 IP 목록 앞에 각 IP의 접속 횟수(예: 3 203.0.113.42)가 함께 표시됩니다.',
    stepsDetail: [
      { op: 'Extract IP addresses', role: '로그 본문에서 로컬/사설 IP(127.0.0.1 등)를 제외하고 외부 IPv4만 추출' },
      { op: 'Sort', role: '문자열 순서가 아닌 실제 IPv4 옥텟(대역) 숫자 순서로 정렬' },
      { op: 'Unique', role: '중복 IP를 통합하면서 각 IP별 등장 횟수(Display count) 산출' },
    ],
    recipe_json: [
      { op: 'Extract IP addresses', args: [true, false, true, false, false, false] },
      { op: 'Sort', args: ['Line feed', false, 'IP address'] },
      { op: 'Unique', args: ['Line feed', true] },
    ],
    sampleInput: [
      '203.0.113.42 - - [28/Nov/2026:14:10:02 +0900] "POST /api/auth/login HTTP/1.1" 401 184',
      '198.51.100.17 - - [28/Nov/2026:14:10:05 +0900] "GET /api/tools HTTP/1.1" 200 1420',
      '127.0.0.1 - - [28/Nov/2026:14:10:06 +0900] "GET /healthz HTTP/1.1" 200 15',
      '203.0.113.8 - - [28/Nov/2026:14:10:09 +0900] "GET /api/recipes HTTP/1.1" 200 892',
      '203.0.113.42 - - [28/Nov/2026:14:10:11 +0900] "POST /api/auth/login HTTP/1.1" 401 184',
      '198.51.100.17 - - [28/Nov/2026:14:10:15 +0900] "GET /tools/cyberchef HTTP/1.1" 200 3510',
      '203.0.113.42 - - [28/Nov/2026:14:10:18 +0900] "POST /api/auth/login HTTP/1.1" 200 612',
    ].join('\n'),
  },
  {
    id: 'sample-json-jpath-to-csv',
    title: '중첩 API JSON 응답에서 목록만 뽑아 엑셀(CSV) 표로 변환',
    category: '네트워크 · 데이터',
    badge: '2단계 조합 · 인기',
    goal: '복잡한 API JSON 응답에서 실제 데이터 배열($.data.members)만 추출한 뒤 엑셀에 바로 붙여넣거나 열 수 있는 CSV 표로 변환합니다.',
    expectedResultHint: '불필요한 상단 메타데이터가 제거되고 emp_id,name,dept,grade 컬럼 헤더를 갖춘 깔끔한 CSV 표가 생성됩니다.',
    stepsDetail: [
      { op: 'JPath expression', role: '$.data.members 경로로 중첩 JSON 안쪽의 대상 배열만 추출' },
      { op: 'JSON to CSV', role: '추출된 JSON 객체 배열을 쉼표(,) 구분 표준 CSV 표 포맷으로 변환' },
    ],
    recipe_json: [
      { op: 'JPath expression', args: ['$.data.members', '\\n'] },
      { op: 'JSON to CSV', args: [',', '\\r\\n'] },
    ],
    sampleInput: JSON.stringify(
      {
        status: 'OK',
        requestId: 'req-2026-7710',
        data: {
          totalCount: 3,
          members: [
            { emp_id: 'emp-1001', name: '김태현', dept: '보안아키텍처팀', grade: '책임' },
            { emp_id: 'emp-1002', name: '이서연', dept: '데이터인텔리전스팀', grade: '선임' },
            { emp_id: 'emp-1003', name: '박준호', dept: '사내인프라운영팀', grade: '책임' },
          ],
        },
      },
      null,
      2
    ),
  },
  {
    id: 'sample-csv-to-json',
    title: '엑셀/DB 추출 CSV 표 데이터를 API 요청용 JSON 배열로 변환',
    category: '네트워크 · 데이터',
    badge: '2단계 조합',
    goal: '첫 줄이 컬럼명인 CSV 데이터를 키-값 객체 배열(Array of Dictionaries)로 파싱하고 들여쓰기된 JSON으로 변환합니다.',
    expectedResultHint: '각 행이 {"emp_id": "...", "name": "...", ...} 객체로 매핑된 표준 JSON 배열이 출력됩니다.',
    stepsDetail: [
      { op: 'CSV to JSON', role: '첫 행 헤더를 키(Key)로 삼아 각 레코드를 JSON 객체 배열로 변환' },
      { op: 'JSON Beautify', role: 'API 테스트 도구에 바로 붙여넣을 수 있도록 들여쓰기 포맷팅' },
    ],
    recipe_json: [
      { op: 'CSV to JSON', args: [',', '\\n', 'Array of dictionaries'] },
      { op: 'JSON Beautify', args: ['  ', false, true] },
    ],
    sampleInput: [
      'emp_id,name,department,role,status',
      'emp-1001,김태현,보안아키텍처팀,admin,active',
      'emp-1002,이서연,데이터인텔리전스팀,analyst,active',
      'emp-1003,박준호,사내인프라운영팀,engineer,active',
    ].join('\n'),
  },
  {
    id: 'sample-url-decode-parse',
    title: '퍼센트 인코딩 한글 URL 복원 및 쿼리 파라미터 분해',
    category: '네트워크 · 데이터',
    badge: '2단계 조합',
    goal: '%EC%... 형태로 인코딩된 복잡한 웹/API 요청 주소를 한글 원문으로 디코딩하고 호스트·경로·인자 목록으로 분해합니다.',
    expectedResultHint: 'Protocol, Hostname, Port, Path name과 함께 한글 검색어 및 JSON 필터 파라미터가 항목별로 깔끔하게 정리됩니다.',
    stepsDetail: [
      { op: 'URL Decode', role: '%XX 퍼센트 인코딩 및 + 기호를 한글과 원래 특수문자로 복원' },
      { op: 'Parse URI', role: '복원된 URL을 프로토콜·호스트·포트·경로·Arguments 키=값 표로 분해' },
    ],
    recipe_json: [
      { op: 'URL Decode', args: [true] },
      { op: 'Parse URI', args: [] },
    ],
    sampleInput:
      'https://portal.toolbox.internal:8443/api/v2/audit/search?dept=%EB%8D%B0%EC%9D%B4%ED%84%B0%EC%9D%B8%ED%85%94%EB%A6%AC%EC%A0%84%EC%8A%A4%ED%8C%80&keyword=%EB%B3%B4%EC%95%88+%EB%A1%9C%EA%B7%B8+%EC%A0%90%EA%B2%80&from=2026-11-01&filter=%7B%22severity%22%3A%22HIGH%22%2C%22limit%22%3A50%7D',
  },
  {
    id: 'sample-pii-masking',
    title: '개인정보(주민등록번호 · 휴대폰 · 이메일) 일괄 비식별 마스킹',
    category: '개인정보 보호',
    badge: '3단계 조합 · 인기',
    goal: '운영 로그나 고객 문의 본문을 테스트 환경·외부 부서에 공유하기 전 민감 개인정보 3종을 연속 정규식으로 마스킹합니다.',
    expectedResultHint: '주민번호 뒷자리(900512-*******), 연락처 가운데 자리(010-****-5432), 이메일 계정(ki***@...)이 마스킹됩니다.',
    stepsDetail: [
      { op: 'Find / Replace', role: '주민등록번호 패턴(6자리-7자리) 감지 후 뒷자리 7글자 마스킹' },
      { op: 'Find / Replace', role: '휴대폰 번호 패턴(01X-XXXX-XXXX) 감지 후 국번 가운데 자리 마스킹' },
      { op: 'Find / Replace', role: '이메일 주소 아이디 앞 2글자만 남기고 도메인 앞부분 마스킹' },
    ],
    recipe_json: [
      {
        op: 'Find / Replace',
        args: [{ option: 'Regex', string: '(\\d{6})-[1-4]\\d{6}' }, '$1-*******', true, false, true, false],
      },
      {
        op: 'Find / Replace',
        args: [{ option: 'Regex', string: '(01[016789])-\\d{3,4}-(\\d{4})' }, '$1-****-$2', true, false, true, false],
      },
      {
        op: 'Find / Replace',
        args: [
          { option: 'Regex', string: '([A-Za-z0-9._%+-]{2})[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\\.[A-Za-z]{2,})' },
          '$1***@$2',
          true,
          false,
          true,
          false,
        ],
      },
    ],
    sampleInput: [
      '[고객상담 티켓 #2026-8812]',
      '1. 신청인: 김민준 / 생년월일(주민번호): 900512-1234567',
      '2. 비상 연락처: 010-9876-5432 / 이메일: kim.minjun@samsung-example.co.kr',
      '3. 추가 담당자: 이지은 (010-3344-8899, jieun.lee@partner-corp.com)',
      '4. 요청 내용: 사내 계정 권한 변경 승인 요청 건',
    ].join('\n'),
  },
  {
    id: 'sample-jwt-inspect',
    title: 'SSO / OAuth JWT 토큰 해독 및 클레임(Payload) 정렬',
    category: '인증 · 보안',
    badge: '2단계 조합',
    goal: '인증 헤더의 JWT 토큰에서 사용자 사번·이름·부서·권한·만료시각(exp) 클레임을 즉시 확인합니다.',
    expectedResultHint: 'JWT Payload 내 한글 성명(이서연), 부서(데이터인텔리전스팀), 역할 배열 및 발급·만료 타임스탬프가 키 순서대로 정렬됩니다.',
    stepsDetail: [
      { op: 'JWT Decode', role: '서명 키 없이 JWT의 Payload(클레임) 구간을 Base64URL 디코딩' },
      { op: 'JSON Beautify', role: '클레임 키를 알파벳순으로 정렬하고 들여쓰기 포맷 적용' },
    ],
    recipe_json: [
      { op: 'JWT Decode', args: [] },
      { op: 'JSON Beautify', args: ['  ', true, true] },
    ],
    sampleInput:
      'eyJhbGciOiAiSFMyNTYiLCAidHlwIjogIkpXVCJ9.eyJzdWIiOiAiZW1wLTEwMDIiLCAibmFtZSI6ICLsnbTshJzsl7AiLCAiZGVwdCI6ICLrjbDsnbTthLDsnbjthZTrpqzsoITsiqTtjIAiLCAicm9sZXMiOiBbImVtcGxveWVlIiwgImFuYWx5c3QiXSwgImlzcyI6ICJzc28udG9vbGJveC5pbnRlcm5hbCIsICJpYXQiOiAxNzY0MjkwMDAwLCAiZXhwIjogMTc2NDM3NjQwMH0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c',
  },
  {
    id: 'sample-sha256-integrity',
    title: '배포 패키지 / 전문 무결성 SHA-256 해시 산출 (대문자 HEX)',
    category: '포렌식 · 무결성',
    badge: '2단계 조합',
    goal: '보안성 검토서나 릴리스 노트의 체크섬 대조를 위해 입력 전문/파일의 SHA-256 해시를 계산하고 대문자 16진수로 변환합니다.',
    expectedResultHint: '64자리 대문자 SHA-256 체크섬 문자열이 산출되어 공문·릴리스 해시값과 즉시 비교할 수 있습니다.',
    stepsDetail: [
      { op: 'SHA2', role: '입력 데이터에 대해 256비트 SHA-2 보안 해시 다이제스트 계산' },
      { op: 'To Upper case', role: '체크섬 대조 가독성을 위해 영문 16진수(a-f)를 대문자(A-F)로 변환' },
    ],
    recipe_json: [
      { op: 'SHA2', args: ['256', 64, 160] },
      { op: 'To Upper case', args: ['All'] },
    ],
    sampleInput: 'release=ToolBox-2026.11.28;artifact=toolbox-portal-bundle.tar.gz;build=3841643',
  },
  {
    id: 'sample-hexdump-strings',
    title: '패킷/메모리 Hexdump 복원 및 평문 문자열 추출 · 정렬',
    category: '포렌식 · 무결성',
    badge: '3단계 조합',
    goal: '네트워크 패킷이나 바이너리 덤프(Hexdump)에서 원본 바이트를 복원한 뒤 숨어 있는 도메인·경로·설정 문자열만 추출합니다.',
    expectedResultHint: '바이너리 제어문자가 제거되고 X-Internal-Node, https://api.toolbox.internal 등 의미 있는 평문만 정렬되어 나타납니다.',
    stepsDetail: [
      { op: 'From Hexdump', role: '오프셋과 16진수 바이트 표기로 된 Hexdump를 원시 바이트로 복원' },
      { op: 'Strings', role: '5글자 이상의 출력 가능한 ASCII 문자열만 중복 없이 필터링 추출' },
      { op: 'Sort', role: '추출된 문자열 목록을 대소문자 구분 없이 알파벳순으로 정렬' },
    ],
    recipe_json: [
      { op: 'From Hexdump', args: [] },
      { op: 'Strings', args: ['Single byte', 5, 'All printable chars (A)', false, false, true] },
      { op: 'Sort', args: ['Line feed', false, 'Alphabetical (case insensitive)'] },
    ],
    sampleInput: [
      '00000000  7f 45 4c 46 02 01 01 00  68 74 74 70 73 3a 2f 2f  |.ELF....https://|',
      '00000010  61 70 69 2e 74 6f 6f 6c  62 6f 78 2e 69 6e 74 65  |api.toolbox.inte|',
      '00000020  72 6e 61 6c 2f 76 31 2f  73 79 6e 63 00 00 ff 01  |rnal/v1/sync....|',
      '00000030  58 2d 49 6e 74 65 72 6e  61 6c 2d 4e 6f 64 65 3a  |X-Internal-Node:|',
      '00000040  20 6b 72 2d 73 65 6f 75  6c 2d 70 72 6f 64 2d 30  | kr-seoul-prod-0|',
      '00000050  33 00 00 43 4f 4e 46 5f  4d 4f 44 45 3d 53 41 46  |3..CONF_MODE=SAF|',
      '00000060  45 5f 52 45 4c 41 59 00  00 00 00 00              |E_RELAY.....|',
    ].join('\n'),
  },
];
