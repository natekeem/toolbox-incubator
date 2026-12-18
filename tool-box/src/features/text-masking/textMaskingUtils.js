/**
 * AI Text Masking 프론트엔드 오프셋·하이라이트·치환 유틸리티 및 가상 반도체 샘플 세트.
 * 백엔드에서 내려주는 `utf16_start` / `utf16_end` (JavaScript UTF-16 코드 유닛 오프셋)와
 * `start` / `end` (Python Unicode 코드포인트 오프셋)를 모두 보존합니다.
 */

export const WARNING_LABELS = {
  text_llm_unavailable: 'Semantic 텍스트 LLM 미연결 (규칙 기반 탐지만 수행됨 — 의미 기반 항목 직접 검토 필수)',
  semantic_detection_disabled: '정책에서 Semantic 텍스트 LLM 분류가 비활성화됨 (`enable_text_llm=false`)',
  text_llm_timeout: 'Semantic 텍스트 LLM 응답 시간 초과 (부분 탐지 결과 — 수동 검토 필수)',
  text_llm_failed: 'Semantic 텍스트 LLM 호출 또는 응답 검증 실패 (부분 탐지 결과 — 수동 검토 필수)',
  text_llm_invalid_selection: 'Semantic 모델 응답 중 유효하지 않은 세그먼트/규칙 ID가 제외됨',
};

export const SYNTHETIC_TEXT_SAMPLES = [
  {
    id: 'semi-process-yield',
    label: '🧪 가상 공정 조건·수율 보고서',
    presetIds: ['preset.semi-project-equip', 'preset.semi-process-recipe', 'preset.semi-yield-defect'],
    text: [
      '🚀 [가상 엔지니어링 일일 노트 — Synthetic Demo Only]',
      '작성자: 홍길동 수석연구원 (사번 EMP-2026-0412) / 연락처: user1@example.com / 010-1234-5678',
      '대상 과제: PROJECT-ALPHA (LOT-N2X-8801, 설비 EQP-EUV-09-CH2)',
      'Recipe: RCP-ET24-905A | Ar/CF4 120/35 sccm, Chamber 45mTorr, Bias 410W',
      'Prime Yield: 86.4% (전주 대비 edge bridge 결함 DEF-BRIDGE-04 증가로 2.8%p 하락)',
      '일반 참고: 수율(Yield)이란 웨이퍼 상 전체 다이 중 정상 동작 다이의 비율을 뜻합니다.',
      '반복 식별자 확인: PROJECT-ALPHA 관련 로그 서버 10.24.88.15 점검 완료 🧪',
    ].join('\n'),
  },
  {
    id: 'semi-roadmap-customer',
    label: '📅 가상 제품 로드맵·고객사 메모',
    presetIds: ['preset.semi-project-equip', 'preset.semi-roadmap-customer'],
    text: [
      '# 가상 차세대 제품 일정 요약 (Synthetic Fixture)',
      '- 코드명: CODENAME-AURORA (연계 과제 PRJ-N2X-DEMO)',
      '- 파트너사: CUST-ORION-LABS (전용 SKU-ORION-990X 검증 샘플)',
      '- Tape-out: 2027-Q3 목표, Risk Production: 2028-Q1 예정',
      '- 담당 PM: 김민수 책임 (010-9876-5432, token=demo_synth_tok_9981)',
      '- 일반 설명: 반도체 개발 단계는 설계, 테이프아웃, 양산 검증 순으로 진행됩니다.',
    ].join('\n'),
  },
  {
    id: 'markdown-code-emoji',
    label: '💻 마크다운·코드블록·이모지 복합 로그',
    presetIds: ['preset.semi-project-equip', 'preset.semi-process-recipe', 'preset.semi-yield-defect'],
    text: [
      '## 🔒 설비 진단 스니펫 (👨‍🔬 가상 테스트)',
      '장비식별자: Tool-ID: EQP-ALD-12-A / 운영자 이메일 admin@example.com',
      '```json',
      '{',
      '  "project": "PROJECT-TITAN",',
      '  "recipe_id": "RCP-ALD9-102B",',
      '  "gateway_ip": "192.168.40.21",',
      '  "api_key": "api_key=synth_not_a_real_secret_001",',
      '  "fa_ticket": "FA-CASE-2026-DEMO"',
      '}',
      '```',
      'Anneal step setpoint: 935C, N2 1150 sccm, 30 Torr for 40 sec.',
    ].join('\n'),
  },
];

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

export function formatMaskReplacement(category, spanLength, maskStyle = 'category_tag') {
  if (maskStyle === 'fixed_redacted') return '[REDACTED]';
  if (maskStyle === 'redact_blocks') {
    const len = Math.max(4, Math.min(Number(spanLength) || 6, 16));
    return '█'.repeat(len);
  }
  const clean = String(category || 'SENSITIVE')
    .trim()
    .replace(/[^A-Za-z0-9_.-]+/g, '_')
    .toUpperCase();
  return `[MASKED:${clean || 'SENSITIVE'}]`;
}

/**
 * 활성화된 탐지 구간들을 병합하고, 원본 문자열의 끝(뒤)에서 앞쪽으로 치환하여
 * 앞쪽 오프셋 밀림 없이 마스킹 결과 문자열을 재계산합니다.
 */
export function recomputeMaskedTextFromEnd(originalText, detections, activeIdSet, maskStyle = 'category_tag') {
  const src = String(originalText || '');
  if (!src || !Array.isArray(detections) || detections.length === 0) {
    return src;
  }
  const active = detections
    .filter(
      (d) =>
        activeIdSet.has(d.id) &&
        typeof d.utf16_start === 'number' &&
        typeof d.utf16_end === 'number' &&
        d.utf16_start >= 0 &&
        d.utf16_end > d.utf16_start &&
        d.utf16_end <= src.length
    )
    .sort((a, b) => a.utf16_start - b.utf16_start || b.utf16_end - a.utf16_end);

  if (active.length === 0) return src;

  const merged = [];
  for (const item of active) {
    if (merged.length === 0 || item.utf16_start >= merged[merged.length - 1].utf16_end) {
      merged.push({
        utf16_start: item.utf16_start,
        utf16_end: item.utf16_end,
        category: item.category,
        replacement: formatMaskReplacement(
          item.category,
          item.length || item.utf16_end - item.utf16_start,
          maskStyle
        ),
      });
    } else {
      const last = merged[merged.length - 1];
      if (item.utf16_end - item.utf16_start > last.utf16_end - last.utf16_start) {
        last.category = item.category;
      }
      last.utf16_end = Math.max(last.utf16_end, item.utf16_end);
      last.replacement = formatMaskReplacement(
        last.category,
        last.utf16_end - last.utf16_start,
        maskStyle
      );
    }
  }

  let out = src;
  for (let i = merged.length - 1; i >= 0; i -= 1) {
    const span = merged[i];
    out = out.slice(0, span.utf16_start) + span.replacement + out.slice(span.utf16_end);
  }
  return out;
}

/**
 * 원본 문자열을 안전한 React 텍스트 조각 배열로 분할합니다 (`dangerouslySetInnerHTML` 미사용).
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
    fragments.push({
      key: `hit-${det.id}`,
      type: 'hit',
      text: src.slice(det.utf16_start, det.utf16_end),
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
