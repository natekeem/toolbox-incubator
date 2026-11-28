/**
 * Curated multi-tool sample recipes for CyberChef Studio.
 * Each preset demonstrates a realistic enterprise workflow combining 2~3 operations
 * with ready-to-bake sample input data (processed 100% locally in the browser).
 */
export const SAMPLE_RECIPE_CATEGORIES = [
  '전체',
  '로그 · 페이로드',
  '인증 · 보안',
  '개인정보 보호',
  '네트워크 · 데이터',
  '포렌식 · 무결성',
];

export const CYBERCHEF_SAMPLE_PRESETS = [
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
    id: 'sample-pii-masking',
    title: '개인정보(주민등록번호 · 휴대폰 · 이메일) 일괄 비식별 마스킹',
    category: '개인정보 보호',
    badge: '3단계 조합',
    goal: '운영 로그나 고객 문의 본문을 테스트 환경·외부 부서에 공유하기 전 민감 개인정보 3종을 연속 정규식으로 마스킹합니다.',
    expectedResultHint: '주민번호 뒷자리(900512-*******), 연락처 가운데 자리(010-****-5678), 이메일 계정(ki***@company.co.kr)이 마스킹됩니다.',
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
