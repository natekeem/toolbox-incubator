/**
 * AI Text Masking Phase 3 Frontend Utilities, Operator Metadata & Synthetic Domain Samples.
 * Preserves exact Python code-point (`start`, `end`) and JS UTF-16 (`utf16_start`, `utf16_end`) offsets.
 */

export const WARNING_LABELS = {
  text_llm_unavailable: 'AI 정밀 탐지 엔진(LLM)이 연결되지 않아 결정론·구조 탐지 결과만 반영되었습니다.',
  semantic_detection_disabled: '선택한 정책에서 Semantic LLM 분류가 비활성화되어 있습니다.',
  text_llm_timeout: 'Semantic LLM 응답 시간이 초과되어 결정론 탐지 결과만 반영되었습니다.',
  text_llm_failed: 'Semantic LLM 응답 검증에 실패하여 결정론 탐지 결과만 반영되었습니다.',
  text_llm_invalid_selection: 'Semantic LLM 응답 중 검증되지 않은 세그먼트가 제외되었습니다.',
  text_llm_token_budget_exceeded: '입력 길이가 LLM 토큰 예산을 초과하여 앞부분 세그먼트만 AI 분류되었습니다.',
};

export const PRIMARY_OPERATORS = [
  { id: 'asterisk', label: '별표 (****)', shortLabel: '별표' },
  { id: 'category_label', label: '라벨 ([MASKED])', shortLabel: '라벨' },
  { id: 'pseudonym', label: '가명처리 (일관 치환)', shortLabel: '가명처리' },
];

export const ADVANCED_OPERATORS = [
  { id: 'custom_char', label: '사용자 지정 문자 (███)' },
  { id: 'custom_label', label: '사용자 지정 라벨 ([대외비])' },
  { id: 'redact_delete', label: '전체 삭제 (공란)' },
  { id: 'partial_mask', label: '부분 마스킹 (홍*동 / 필수항목 제한)' },
  { id: 'synthetic_random', label: '무작위 합성값 (비일관 치환)' },
  { id: 'hmac_token', label: 'HMAC 토큰화 ([TOK:...])' },
  { id: 'numeric_bucket', label: '수치 범주화 (구간화)' },
  { id: 'date_generalize', label: '날짜 일반화 (연-월/분기)' },
  { id: 'column_drop', label: '컬럼 삭제 (표 전용)' },
];

export const ALL_OPERATORS = [...PRIMARY_OPERATORS, ...ADVANCED_OPERATORS];

export const CATEGORY_KO_NAMES = {
  person_name: '이름',
  patient_name: '환자명',
  account_holder: '예금주',
  identity_number: '주민등록번호',
  foreigner_reg_no: '외국인등록번호',
  passport_number: '여권번호',
  driver_license: '운전면허번호',
  birth_date: '생년월일',
  personal_id: '개인ID',
  phone: '전화번호',
  extension_number: '내선번호',
  email: '이메일',
  address: '주소',
  postal_code: '우편번호',
  bank_account: '계좌번호',
  account_number: '계좌번호',
  card_number: '카드번호',
  financial_info: '금융정보',
  patient_id: '환자번호',
  diagnosis: '진단명',
  disease_code: '질병코드',
  medical_record: '진료기록',
  prescription: '처방정보',
  employee_id: '사번',
  org_unit: '조직',
  job_title: '직급',
  business_reg_no: '사업자번호',
  corp_reg_no: '법인번호',
  contract_id: '계약번호',
  customer_supplier: '거래처',
  customer_data: '고객사',
  credential: '인증정보',
  private_key: '개인키',
  connection_string: '연결문자열',
  ip_address: 'IP주소',
  mac_address: 'MAC주소',
  infra_endpoint: '내부경로',
  project_id: '과제코드',
  product_project: '제품과제',
  equipment_id: '설비ID',
  equipment_facility: '설비시설',
  mes_log: 'MES로그',
  process_parameter: '공정조건',
  process_recipe: '공정레시피',
  yield_metric: '수율지표',
  yield_defect: '수율불량',
  defect_analysis: '불량분석',
  quality_capa: '품질CAPA',
  production_capacity: '생산캐파',
  product_roadmap: '미공개일정',
  contract_pricing: '계약단가',
  rnd_specification: '기술사양',
  tabular_pii: '표 개인정보',
  manual_redaction: '수동지정',
};

export const SYNTHETIC_TEXT_SAMPLES = [
  {
    id: 'semi-process-yield',
    label: '반도체 공정·수율 보고서',
    isTable: false,
    presetIds: ['preset.semi-project-equip', 'preset.semi-process-recipe', 'preset.semi-yield-defect'],
    text: [
      '🚀 [가상 엔지니어링 일일 리포트 — Synthetic Sample]',
      '작성자: 홍길동 수석연구원 (사번 EMP-2026-0412) / 연락처: user1@example.com / 010-1234-5678',
      '대상 과제: PROJECT-ALPHA (LOT-N2X-8801, 설비 EQP-EUV-09-CH2)',
      'Recipe:',
      '  RCP-ET24-905A | Ar/CF4 120/35 sccm, Chamber 45mTorr, Bias 410W',
      'Prime Yield: 86.4% (전주 대비 결함 DEF-BRIDGE-04 증가로 2.8%p 하락)',
      '일반 참고: 수율(Yield)이란 웨이퍼 상 전체 다이 중 정상 동작 다이의 비율을 뜻합니다.',
      '반복 확인: PROJECT-ALPHA 관련 내부 서버 10.24.88.15 점검 완료 🧪',
    ].join('\n'),
  },
  {
    id: 'general-pii-finance',
    label: '개인정보·금융·계약 문서',
    isTable: false,
    presetIds: ['preset.biz-general-pii', 'preset.biz-finance-proof', 'preset.biz-contract-purchase'],
    text: [
      '[가상 거래처 정산 및 인적사항 확인서]',
      '신청자: 박지훈 과장 (주민등록번호: 900101-1234567 / 여권: M123A4567)',
      '연락처: 010.4455.8899 / 이메일: finance.lead [at] example.com',
      '주소: 서울특별시 강남구 테헤란로 152 한빛타워 12층 1203호 (우편번호: 06236)',
      '입금 계좌: 신한은행 110-482-991023 (예금주: 박지훈)',
      '법인카드: 4111-1111-1111-1111 / 사업자등록번호: 220-81-62517',
      '계약번호: CNTR-2026-0912 / 공급단가: 300mm 웨이퍼 장당 $16,800',
    ].join('\n'),
  },
  {
    id: 'medical-chart',
    label: '의료·진단 차트 메모',
    isTable: false,
    presetIds: ['preset.biz-medical-diag'],
    text: [
      '[가상 임상 진료 요약서 — Synthetic Medical Sample]',
      '환자명: 최유진 / 환자번호: MRN-20268814 / 생년월일: 1988-05-14',
      '보호자 연락처: 010-5566-1122',
      '진단명: 상세불명의 급성 기관지염 / 질병코드: J20.9',
      '진료소견: 3일 전부터 기침 및 발열 증상 지속되어 호흡기 내과 외래 내원함.',
      '처방내역: 아목시실린캡슐 500mg 1일 3회 5일분 식후 복용',
    ].join('\n'),
  },
  {
    id: 'csv-employee-mes',
    label: 'CSV 표 데이터 (MES·인사)',
    isTable: true,
    presetIds: ['preset.biz-tabular-data', 'preset.biz-mes-equip-log'],
    text: [
      '사번,성명,연락처,설비ID,LOT번호,레시피,수율',
      'EMP-2026-0412,홍길동,010-1234-5678,EQP-EUV-09-CH2,LOT-N2X-8801,RCP-ET24-905A,86.4%',
      'EMP-2026-0819,최유진,010-5566-1122,EQP-ALD-12-CH1,LOT-N2X-8802,RCP-ALD9-102B,91.2%',
      'EMP-2026-1104,김민수,010-9876-5432,EQP-CMP-04-PL1,LOT-N2X-8803,RCP-CMP4-210A,88.7%',
    ].join('\n'),
  },
  {
    id: 'csv-analysis-utility',
    label: 'CSV 분석용 합성 데이터',
    isTable: true,
    presetIds: ['preset.biz-mes-equip-log'],
    text: [
      '담당 연락처,사번,설비ID,프로젝트ID,일자,측정값,처리량,상태,분류,설명,공정조건',
      'analyst1@example.com,EMP-2026-0412,EQP-EUV-09-CH2,PRJ-ALPHA-4821,2026-09-10,12.4,64,정상,A,예정 점검 완료,RCP-ET24-905A',
      'analyst1@example.com,EMP-2026-0412,EQP-EUV-09-CH2,PRJ-ALPHA-4821,2026-09-11,12.7,62,정상,A,"시험 완료, 재측정",RCP-ET24-905A',
      'analyst2@example.com,EMP-2026-0819,EQP-ALD-12-CH1,PRJ-BETA-6784,2026-09-12,15.1,58,확인 필요,B,센서 교정 예정,RCP-ALD9-102B',
    ].join('\n'),
  },
  {
    id: 'infra-code-log',
    label: '서버 로그·설정 시크릿',
    isTable: false,
    presetIds: ['preset.biz-system-server-log', 'preset.biz-source-config'],
    text: [
      '# 가상 서비스 환경 설정 및 장애 로그 (Synthetic Log)',
      'DATABASE_URL=postgresql://svc_app:SynthPass!2026@db-prod.internal.corp:5432/mesdb',
      'OPENAI_API_KEY=sk-proj-SynthDemoToken998877665544332211',
      'Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ1c2VyMSJ9.synthsig99',
      '[2026-12-19T10:15:00Z] host=collector-01.internal.kr ip=172.16.12.9 path=/var/log/mes/collector.log',
      ' 참고: UI 패키지 버전 release version 2.4.10.1 은 정상 문자열이므로 오탐하지 않습니다.',
    ].join('\n'),
  },
];

export function looksLikeTabularText(text) {
  const s = String(text || '').trim();
  if (!s || s.startsWith('{') || s.startsWith('[') || s.startsWith('#')) return false;
  const lines = s.split(/\r?\n/).filter((ln) => ln.trim().length > 0);
  if (lines.length < 2) return false;
  const first = lines[0];
  const tabs = (first.match(/\t/g) || []).length;
  if (tabs >= 2) return true;
  const commas = (first.match(/,/g) || []).length;
  if (commas >= 2) {
    const secondCommas = (lines[1].match(/,/g) || []).length;
    return Math.abs(commas - secondCommas) <= 1;
  }
  return false;
}

export function countCodePoints(text) {
  return Array.from(String(text || '')).length;
}

export function utf16IndexToCodePointIndex(text, utf16Target) {
  const s = String(text || '');
  let cp = 0;
  let u16 = 0;
  while (u16 < s.length && u16 < utf16Target) {
    const code = s.codePointAt(u16);
    u16 += code > 0xffff ? 2 : 1;
    cp += 1;
  }
  return cp;
}

export function formatLocalOperatorFallback(rawSlice, category, operator = 'category_label', opts = {}) {
  const len = Math.max(4, Math.min(countCodePoints(rawSlice) || 6, 20));
  if (operator === 'asterisk') return '*'.repeat(len);
  if (operator === 'custom_char') {
    const ch = String(opts.customChar || '█')[0] || '█';
    return ch.repeat(Math.min(len, 16));
  }
  if (operator === 'custom_label') {
    const lbl = String(opts.customLabel || 'REDACTED').replace(/^\[|\]$/g, '').trim() || 'REDACTED';
    return `[${lbl}]`;
  }
  if (operator === 'redact_delete' || operator === 'column_drop') return '';
  if (operator === 'partial_mask') {
    const s = String(rawSlice || '');
    if (s.length <= 2) return '**';
    return s.slice(0, 1) + '*'.repeat(Math.max(2, s.length - 2)) + s.slice(-1);
  }
  const clean = String(category || 'SENSITIVE')
    .trim()
    .replace(/[^A-Za-z0-9_.-]+/g, '_')
    .toUpperCase();
  return `[MASKED:${clean || 'SENSITIVE'}]`;
}

export function formatMaskReplacement(category, spanLength, maskStyle = 'category_tag') {
  if (maskStyle === 'fixed_redacted') return '[REDACTED]';
  if (maskStyle === 'redact_blocks') {
    const len = Math.max(4, Math.min(Number(spanLength) || 6, 16));
    return '█'.repeat(len);
  }
  if (maskStyle === 'asterisk') {
    const len = Math.max(4, Math.min(Number(spanLength) || 6, 20));
    return '*'.repeat(len);
  }
  const clean = String(category || 'SENSITIVE')
    .trim()
    .replace(/[^A-Za-z0-9_.-]+/g, '_')
    .toUpperCase();
  return `[MASKED:${clean || 'SENSITIVE'}]`;
}

/**
 * Recompute final masked text from end to start using each detection's server-computed `replacement`
 * (preserving consistent pseudonyms, HMAC tokens, numeric buckets, and generalized dates!),
 * falling back cleanly to local operator formatting for client-side manual edits.
 */
export function collectMaskingEdits(
  originalText,
  detections,
  activeIdSet,
  operator = 'category_label',
  operatorOpts = {}
) {
  const src = String(originalText || '');
  if (!src || !Array.isArray(detections) || detections.length === 0) {
    return [];
  }

  const mandatory = detections.filter(hit => hit.mandatory);
  const active = detections
    .filter(
      (d) =>
        (d.mandatory || (activeIdSet.has(d.id) && !mandatory.some(hit =>
          hit.utf16_start < d.utf16_end && hit.utf16_end > d.utf16_start))) &&
        typeof d.utf16_start === 'number' &&
        typeof d.utf16_end === 'number' &&
        d.utf16_start >= 0 &&
        d.utf16_end > d.utf16_start &&
        d.utf16_end <= src.length
    )
    .sort((a, b) => a.utf16_start - b.utf16_start || b.utf16_end - a.utf16_end);

  const merged = [];
  for (const item of active) {
    const catOp = (operatorOpts.categoryOperators && operatorOpts.categoryOperators[item.category]) || operator;
    const rawSl = src.slice(item.utf16_start, item.utf16_end);
    const useServerRep =
      typeof item.replacement === 'string' &&
      (item.mandatory || !item.applied_operator || item.applied_operator === catOp);
    const rep = useServerRep
      ? item.replacement
      : formatLocalOperatorFallback(rawSl, item.category, catOp, operatorOpts);

    if (merged.length === 0 || item.utf16_start >= merged[merged.length - 1].utf16_end) {
      merged.push({
        utf16_start: item.utf16_start,
        utf16_end: item.utf16_end,
        category: item.category,
        replacement: rep,
      });
    } else {
      const last = merged[merged.length - 1];
      if (item.utf16_end - item.utf16_start > last.utf16_end - last.utf16_start) {
        last.category = item.category;
        last.replacement = rep;
      }
      last.utf16_end = Math.max(last.utf16_end, item.utf16_end);
    }
  }

  return merged.map(({ utf16_start, utf16_end, replacement }) => ({ utf16_start, utf16_end, replacement }));
}

export function applyMaskingEdits(originalText, edits) {
  let out = originalText;
  for (let i = edits.length - 1; i >= 0; i -= 1) {
    const span = edits[i];
    out = out.slice(0, span.utf16_start) + span.replacement + out.slice(span.utf16_end);
  }
  return out;
}

/**
 * Build interactive inline fragments for the Right Result Review Editor (`dangerouslySetInnerHTML` never used).
 * When `showMaskedValues=true`, active spans render their masked replacement token inline (clickable to unmask!),
 * and inactive spans render their original substring with subtle strikethrough/unmasked outline (clickable to re-mask!).
 */
export function buildHighlightFragments(originalText, detections, activeIdSet) {
  const src = String(originalText || '');
  if (!src) return [];
  const valid = (Array.isArray(detections) ? detections : [])
    .filter(
      (d) =>
        typeof d.utf16_start === 'number' &&
        typeof d.utf16_end === 'number' &&
        d.utf16_start >= 0 &&
        d.utf16_end > d.utf16_start &&
        d.utf16_end <= src.length
    )
    .sort((a, b) => a.utf16_start - b.utf16_start || b.utf16_end - a.utf16_end);

  const nonOverlapping = [];
  for (const det of valid) {
    if (nonOverlapping.length === 0 || det.utf16_start >= nonOverlapping[nonOverlapping.length - 1].utf16_end) {
      nonOverlapping.push(det);
    }
  }

  const fragments = [];
  let cursor = 0;
  for (const det of nonOverlapping) {
    if (det.utf16_start > cursor) {
      fragments.push({
        key: `plain-${cursor}`,
        type: 'plain',
        text: src.slice(cursor, det.utf16_start),
      });
    }
    const rawSlice = src.slice(det.utf16_start, det.utf16_end);
    fragments.push({
      key: `hit-${det.id}`,
      type: 'hit',
      text: rawSlice,
      maskedText: typeof det.replacement === 'string' ? det.replacement : formatMaskReplacement(det.category, rawSlice.length),
      detection: det,
      isActive: activeIdSet.has(det.id),
    });
    cursor = det.utf16_end;
  }
  if (cursor < src.length) {
    fragments.push({
      key: `plain-${cursor}`,
      type: 'plain',
      text: src.slice(cursor),
    });
  }
  return fragments;
}
