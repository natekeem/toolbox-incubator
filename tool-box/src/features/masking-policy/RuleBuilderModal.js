import React, { useState } from 'react';
import maskingPolicyApi from '../../api/maskingPolicyApi';

const BUILDER_MODES = [
  { id: 'examples', label: '예시 기반 패턴 생성' },
  { id: 'keyword', label: '단어·문자열 사전' },
  { id: 'selection', label: '텍스트 영역 선택' },
  { id: 'column', label: '표 컬럼 패턴' },
  { id: 'label_context', label: '라벨·문맥 조건' },
  { id: 'semantic', label: '자연어 AI 규칙' },
  { id: 'regex', label: 'Regex 직접 입력' },
];

function splitCleanLines(raw) {
  return String(raw || '')
    .split(/\r?\n/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function splitCommaOrNewline(raw) {
  return String(raw || '')
    .split(/[\r\n,]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

export default function RuleBuilderModal({
  existingRules = [],
  initialSelection = '',
  initialSampleText = '',
  onApproveRule,
  onClose,
}) {
  const [mode, setMode] = useState(initialSelection ? 'selection' : 'examples');
  const [category, setCategory] = useState('project_id');
  const [ruleId, setRuleId] = useState('');
  const [positiveText, setPositiveText] = useState(
    initialSelection || 'WFR-LOT-7721\nWFR-LOT-8840\nWFR-LOT-9102'
  );
  const [negativeText, setNegativeText] = useState('일반 테스트 문장\nWFR-SAMPLE');
  const [sampleSnippet, setSampleSnippet] = useState(
    initialSampleText || '투입 내역 — 배치코드: WFR-LOT-7721 및 WFR-LOT-8840 검증'
  );
  const [selRange, setSelRange] = useState({ start: null, end: null, preview: initialSelection || '' });
  const [columnName, setColumnName] = useState('사번');
  const [columnValuesText, setColumnValuesText] = useState('EMP-2026-0412\nEMP-2026-0819\nEMP-2026-1104');

  // Direct rule fields
  const [directValues, setDirectValues] = useState('');
  const [directSubtype, setDirectSubtype] = useState('label_value');
  const [followLines, setFollowLines] = useState(2);
  const [negativeContext, setNegativeContext] = useState('');
  const [directPattern, setDirectPattern] = useState('');
  const [semanticInstruction, setSemanticInstruction] = useState('');

  const [candidates, setCandidates] = useState([]);
  const [selectedCandidateIdx, setSelectedCandidateIdx] = useState(0);
  const [directTestResult, setDirectTestResult] = useState(null);
  const [directCandidateRule, setDirectCandidateRule] = useState(null);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const handleSampleMouseUp = (e) => {
    const el = e.currentTarget;
    if (typeof el.selectionStart === 'number' && typeof el.selectionEnd === 'number' && el.selectionEnd > el.selectionStart) {
      // Convert UTF-16 textarea indices to Python codepoint indices for backend
      const pre = Array.from(sampleSnippet.slice(0, el.selectionStart)).length;
      const selStr = sampleSnippet.slice(el.selectionStart, el.selectionEnd);
      const len = Array.from(selStr).length;
      setSelRange({ start: pre, end: pre + len, preview: selStr });
    }
  };

  const handleGenerateCandidates = async () => {
    setBusy(true);
    setErrorMsg('');
    setCandidates([]);
    setDirectTestResult(null);
    try {
      const payload = {
        category: category.trim() || 'custom_sensitive',
        positive_examples: mode === 'column' ? [] : splitCleanLines(positiveText),
        negative_examples: splitCleanLines(negativeText),
        sample_snippet: mode === 'selection' ? sampleSnippet : '',
        selection_start: mode === 'selection' ? selRange.start : null,
        selection_end: mode === 'selection' ? selRange.end : null,
        column_name: mode === 'column' ? columnName.trim() : '',
        column_values: mode === 'column' ? splitCleanLines(columnValuesText) : [],
        existing_rules: existingRules,
      };
      const res = await maskingPolicyApi.inferRuleCandidates(payload);
      const list = Array.isArray(res?.candidates) ? res.candidates : [];
      setCandidates(list);
      setSelectedCandidateIdx(0);
      if (list.length === 0) {
        setErrorMsg('추론 가능한 규칙 후보가 없습니다. 예시 데이터를 1개 이상 입력해 주세요.');
      }
    } catch (err) {
      setErrorMsg(err.message || '규칙 후보 생성 중 오류가 발생했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const buildDirectRule = () => {
    const cleanId =
      ruleId.trim() ||
      `custom.${(category.trim() || 'rule').replace(/[^a-zA-Z0-9_-]/g, '_')}.${Date.now().toString(36).slice(-4)}`;
    if ( cleanId.startsWith('builtin.') ) {
      throw new Error('builtin. 접두사는 시스템 예약어입니다.');
    }
    const base = {
      id: cleanId,
      category: category.trim() || 'custom_sensitive',
      type: 'keyword',
      values: [],
      pattern: '',
      instruction: '',
      positive_examples: splitCleanLines(positiveText).slice(0, 5),
      negative_examples: splitCleanLines(negativeText).slice(0, 5),
      context_follow_lines: Number(followLines) || 0,
      negative_context_terms: splitCommaOrNewline(negativeContext),
    };

    if (mode === 'keyword') {
      const vals = splitCommaOrNewline(directValues || positiveText);
      if (!vals.length) throw new Error('탐지할 단어나 문자열을 1개 이상 입력해 주세요.');
      base.type = 'keyword';
      base.values = vals;
    } else if (mode === 'label_context') {
      const vals = splitCommaOrNewline(directValues);
      if (!vals.length) throw new Error('라벨 또는 문맥 트리거 어구를 입력해 주세요.');
      base.type = directSubtype;
      base.values = vals;
      base.pattern = directPattern.trim();
    } else if (mode === 'semantic') {
      if (!semanticInstruction.trim()) throw new Error('자연어 탐지 지침을 입력해 주세요.');
      base.type = 'semantic';
      base.instruction = semanticInstruction.trim();
    } else if (mode === 'regex') {
      if (!directPattern.trim()) throw new Error('정규식 패턴을 입력해 주세요.');
      base.type = 'regex';
      base.pattern = directPattern.trim();
    }
    return base;
  };

  const handleTestDirectRule = async () => {
    setBusy(true);
    setErrorMsg('');
    try {
      const ruleObj = buildDirectRule();
      const rep = await maskingPolicyApi.testRuleCandidate({
        rule: ruleObj,
        positive_examples: splitCleanLines(positiveText),
        negative_examples: splitCleanLines(negativeText),
        preview_snippet: sampleSnippet,
        existing_rules: existingRules,
      });
      setDirectCandidateRule(ruleObj);
      setDirectTestResult(rep);
    } catch (err) {
      setErrorMsg(err.message || '규칙 검증에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const isInferenceMode = ['examples', 'selection', 'column'].includes(mode);
  const activeCandidate = isInferenceMode ? candidates[selectedCandidateIdx] : null;
  const activeEval = isInferenceMode ? activeCandidate?.evaluation : directTestResult;
  const activeRuleToSave = isInferenceMode ? activeCandidate?.rule_v2 : directCandidateRule;

  return (
    <div className="tb-modal-backdrop" role="dialog" aria-modal="true" aria-label="Rule Builder">
      <div className="tb-modal tm-rule-builder-modal" data-testid="rule-builder-modal">
        <div className="tm-modal-header">
          <div>
            <h2 className="tm-modal-title">규칙 빌더 (Rule Builder)</h2>
            <p className="tm-muted-sm">
              예시 데이터, 영역 선택, 표 컬럼, 라벨 문맥 또는 정규식으로 규칙을 생성하고 ReDoS·충돌·오탐을 사전 검증합니다.
            </p>
          </div>
          <button type="button" className="tb-btn" onClick={onClose}>
            닫기
          </button>
        </div>

        <div className="tm-pill-tabs" role="tablist">
          {BUILDER_MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              role="tab"
              aria-selected={mode === m.id}
              data-testid={`rb-mode-${m.id}`}
              className={`tm-pill-tab ${mode === m.id ? 'active' : ''}`}
              onClick={() => {
                setMode(m.id);
                setErrorMsg('');
                setDirectTestResult(null);
              }}
            >
              {m.label}
            </button>
          ))}
        </div>

        {errorMsg && (
          <div className="tb-alert error" role="alert">
            {errorMsg}
          </div>
        )}

        <div className="tm-rb-grid">
          <div className="tm-rb-left">
            <div className="tm-two-col">
              <div className="tb-field">
                <label htmlFor="rb-cat">카테고리</label>
                <input
                  id="rb-cat"
                  data-testid="rb-category-input"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  placeholder="project_id / employee_id"
                />
              </div>
              {!isInferenceMode && (
                <div className="tb-field">
                  <label htmlFor="rb-id">규칙 ID (선택)</label>
                  <input
                    id="rb-id"
                    data-testid="rb-rule-id-input"
                    value={ruleId}
                    onChange={(e) => setRuleId(e.target.value)}
                    placeholder="자동 생성 가능"
                  />
                </div>
              )}
            </div>

            {mode === 'selection' && (
              <div className="tb-field">
                <label htmlFor="rb-sample-sel">
                  샘플 텍스트 (마우스로 민감 구간을 드래그 선택하세요 {selRange.preview ? `— 선택됨: "${selRange.preview}"` : ''})
                </label>
                <textarea
                  id="rb-sample-sel"
                  data-testid="rb-selection-textarea"
                  rows={3}
                  value={sampleSnippet}
                  onChange={(e) => setSampleSnippet(e.target.value)}
                  onMouseUp={handleSampleMouseUp}
                  onKeyUp={handleSampleMouseUp}
                />
              </div>
            )}

            {mode === 'column' && (
              <>
                <div className="tb-field">
                  <label htmlFor="rb-col-name">컬럼 헤더명</label>
                  <input
                    id="rb-col-name"
                    data-testid="rb-column-name-input"
                    value={columnName}
                    onChange={(e) => setColumnName(e.target.value)}
                  />
                </div>
                <div className="tb-field">
                  <label htmlFor="rb-col-vals">컬럼 샘플 데이터 (줄바꿈 구분)</label>
                  <textarea
                    id="rb-col-vals"
                    data-testid="rb-column-values-input"
                    rows={3}
                    value={columnValuesText}
                    onChange={(e) => setColumnValuesText(e.target.value)}
                  />
                </div>
              </>
            )}

            {mode === 'keyword' && (
              <div className="tb-field">
                <label htmlFor="rb-kw-vals">탐지할 단어·문자열 목록 (쉼표 또는 줄바꿈 구분)</label>
                <textarea
                  id="rb-kw-vals"
                  data-testid="rb-keyword-values-input"
                  rows={3}
                  value={directValues}
                  onChange={(e) => setDirectValues(e.target.value)}
                  placeholder="PROJECT-ZEUS, CHAMBER-EUV-07"
                />
              </div>
            )}

            {mode === 'label_context' && (
              <>
                <div className="tm-two-col">
                  <div className="tb-field">
                    <label htmlFor="rb-lc-sub">문맥 방식</label>
                    <select
                      id="rb-lc-sub"
                      value={directSubtype}
                      onChange={(e) => setDirectSubtype(e.target.value)}
                    >
                      <option value="label_value">라벨-값 매칭 (Label: Value)</option>
                      <option value="context">줄·연속 줄 전체 보호 (Context)</option>
                    </select>
                  </div>
                  <div className="tb-field">
                    <label htmlFor="rb-lc-lines">연속 줄 확장 (0~5줄)</label>
                    <input
                      id="rb-lc-lines"
                      type="number"
                      min={0}
                      max={5}
                      value={followLines}
                      onChange={(e) => setFollowLines(Number(e.target.value))}
                    />
                  </div>
                </div>
                <div className="tb-field">
                  <label htmlFor="rb-lc-vals">라벨 또는 트리거 문구 (쉼표 구분)</label>
                  <input
                    id="rb-lc-vals"
                    value={directValues}
                    onChange={(e) => setDirectValues(e.target.value)}
                    placeholder="사번, EMP_NO, 공정조건:"
                  />
                </div>
                <div className="tb-field">
                  <label htmlFor="rb-lc-neg">오탐 제외 단서어 (선택, 쉼표 구분)</label>
                  <input
                    id="rb-lc-neg"
                    value={negativeContext}
                    onChange={(e) => setNegativeContext(e.target.value)}
                    placeholder="요리, CyberChef, EXAMPLE"
                  />
                </div>
              </>
            )}

            {mode === 'semantic' && (
              <div className="tb-field">
                <label htmlFor="rb-sem-inst">자연어 탐지 지침 (AI 정밀 모드용)</label>
                <textarea
                  id="rb-sem-inst"
                  data-testid="rb-semantic-instruction"
                  rows={3}
                  value={semanticInstruction}
                  onChange={(e) => setSemanticInstruction(e.target.value)}
                  placeholder="비공개 공정 수율 수치나 고객 단가 협상 조건을 탐지하고 일반 교과서 정의는 제외하세요."
                />
              </div>
            )}

            {mode === 'regex' && (
              <div className="tb-field">
                <label htmlFor="rb-rx-pat">정규식 패턴 (50ms 타임아웃 보호 · 최대 512자)</label>
                <input
                  id="rb-rx-pat"
                  data-testid="rb-regex-pattern-input"
                  value={directPattern}
                  onChange={(e) => setDirectPattern(e.target.value)}
                  placeholder="\\bWFR-LOT-[0-9]{4}\\b"
                />
              </div>
            )}

            {mode !== 'column' && (
              <div className="tm-two-col">
                <div className="tb-field">
                  <label htmlFor="rb-pos">긍정 예시 (반드시 탐지되어야 함, 줄바꿈)</label>
                  <textarea
                    id="rb-pos"
                    data-testid="rb-positive-examples"
                    rows={3}
                    value={positiveText}
                    onChange={(e) => setPositiveText(e.target.value)}
                  />
                </div>
                <div className="tb-field">
                  <label htmlFor="rb-neg">부정 예시 (오탐되면 안 됨, 줄바꿈)</label>
                  <textarea
                    id="rb-neg"
                    data-testid="rb-negative-examples"
                    rows={3}
                    value={negativeText}
                    onChange={(e) => setNegativeText(e.target.value)}
                  />
                </div>
              </div>
            )}

            {isInferenceMode ? (
              <button
                type="button"
                className="tb-btn tb-btn-primary"
                data-testid="rb-infer-btn"
                disabled={busy}
                onClick={handleGenerateCandidates}
              >
                {busy ? '패턴 추론 및 검증 중…' : '✨ 규칙 후보 생성 및 자동 테스트'}
              </button>
            ) : (
              <button
                type="button"
                className="tb-btn tb-btn-primary"
                data-testid="rb-test-direct-btn"
                disabled={busy}
                onClick={handleTestDirectRule}
              >
                {busy ? '검증 중…' : '🔍 규칙 테스트 및 ReDoS·충돌 검사'}
              </button>
            )}
          </div>

          <div className="tm-rb-right">
            <h3 className="tm-section-subtitle">후보 선택 및 사전 검증 결과</h3>
            {isInferenceMode && candidates.length > 0 && (
              <div className="tm-rb-candidate-list" data-testid="rb-candidates-list">
                {candidates.map((cand, idx) => (
                  <button
                    key={cand.rule_v2.id}
                    type="button"
                    data-testid={`rb-candidate-${cand.rule_v2.type}`}
                    className={`tm-rb-candidate-card ${selectedCandidateIdx === idx ? 'selected' : ''}`}
                    onClick={() => setSelectedCandidateIdx(idx)}
                  >
                    <div className="tm-row-between">
                      <strong>{cand.title}</strong>
                      <span className={`tb-badge ${cand.evaluation.ready_for_approval ? 'ok' : 'warn'}`}>
                        {cand.rule_v2.type}
                      </span>
                    </div>
                    <div className="tm-muted-sm">{cand.explanation}</div>
                    <code className="tm-code-preview">
                      {cand.rule_v2.pattern || (cand.rule_v2.values || []).join(', ') || cand.rule_v2.instruction}
                    </code>
                  </button>
                ))}
              </div>
            )}

            {activeEval && activeRuleToSave ? (
              <div className="tm-rb-eval-box" data-testid="rb-eval-summary">
                <div className="tm-badge-row">
                  <span className={`tb-badge ${activeEval.redos_safe ? 'ok' : 'danger'}`}>
                    {activeEval.redos_safe ? 'ReDoS 안전' : `ReDoS 위험 (${activeEval.redos_status})`}
                  </span>
                  <span className="tb-badge">실행 {activeEval.elapsed_ms} ms</span>
                  <span className={`tb-badge ${activeEval.false_negative_count === 0 ? 'ok' : 'warn'}`}>
                    긍정 예시 {activeEval.positive_matched}/{activeEval.positive_total}
                  </span>
                  <span className={`tb-badge ${activeEval.false_positive_count === 0 ? 'ok' : 'danger'}`}>
                    부정 오탐 {activeEval.false_positive_count}건
                  </span>
                </div>

                {activeEval.conflicts?.length > 0 && (
                  <div className="tb-alert warn">
                    {activeEval.conflicts.map((c, i) => (
                      <div key={i}>{c.message}</div>
                    ))}
                  </div>
                )}

                <div className="tm-code-block">
                  <div><strong>ID:</strong> {activeRuleToSave.id}</div>
                  <div><strong>유형:</strong> {activeRuleToSave.type} · <strong>카테고리:</strong> {activeRuleToSave.category}</div>
                  {activeRuleToSave.pattern && <div><strong>패턴:</strong> <code>{activeRuleToSave.pattern}</code></div>}
                  {activeRuleToSave.values?.length > 0 && (
                    <div><strong>값:</strong> {activeRuleToSave.values.join(', ')}</div>
                  )}
                </div>

                <div className="tm-row-end">
                  <button
                    type="button"
                    className="tb-btn tb-btn-primary"
                    data-testid="rb-approve-rule-btn"
                    disabled={!activeEval.redos_safe}
                    onClick={() => {
                      onApproveRule(activeRuleToSave);
                      onClose();
                    }}
                  >
                    ✓ 검증 승인 및 정책에 추가
                  </button>
                </div>
              </div>
            ) : (
              <p className="tm-muted-sm">
                좌측에서 예시를 입력하고 [규칙 후보 생성 및 자동 테스트]를 클릭하면 긍정/부정 예시 정확도, 실행시간, ReDoS 안전성 및 충돌 여부가 표시됩니다.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
