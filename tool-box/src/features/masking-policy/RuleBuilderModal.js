import React, { useState } from 'react';
import maskingPolicyApi from '../../api/maskingPolicyApi';
import { WorkspaceDialog } from './WorkspaceControls';

import { ruleTypes } from './PolicyDetails';

const BUILDER_MODES = [
  { id: 'examples', label: '예시 입력', hint: '찾을 값과 제외할 값을 한 줄씩 입력하세요. 추천 규칙의 탐지 방식과 검증 결과를 비교할 수 있습니다.' },
  { id: 'selection', label: '본문에서 선택', hint: '본문에서 가릴 부분을 드래그하면 선택한 값과 주변 항목명으로 규칙을 추천합니다.' },
  { id: 'column', label: '표의 열로 추천', hint: '열 이름과 실제 값의 예시로 열 이름 일치, 정규식 등 적용 가능한 규칙을 추천합니다.' },
  { id: 'keyword', label: ruleTypes.keyword[0] },
  { id: 'regex', label: ruleTypes.regex[0] },
  { id: 'label_context', label: '항목명과 값 · 문맥 탐지' },
  { id: 'semantic', label: ruleTypes.semantic[0] },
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

  const resetValidation = () => {
    setErrorMsg('');
    setCandidates([]);
    setSelectedCandidateIdx(0);
    setDirectTestResult(null);
    setDirectCandidateRule(null);
  };

  const handleSampleMouseUp = (e) => {
    const el = e.currentTarget;
    if (typeof el.selectionStart === 'number' && typeof el.selectionEnd === 'number' && el.selectionEnd > el.selectionStart) {
      // Convert UTF-16 textarea indices to Python codepoint indices for backend
      const pre = Array.from(sampleSnippet.slice(0, el.selectionStart)).length;
      const selStr = sampleSnippet.slice(el.selectionStart, el.selectionEnd);
      const len = Array.from(selStr).length;
      if (selRange.start !== pre || selRange.end !== pre + len) resetValidation();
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

  const selectedMode = BUILDER_MODES.find(item => item.id === mode);
  const method = mode === 'label_context' ? directSubtype : mode;
  return (
    <WorkspaceDialog title="규칙 빌더 (Rule Builder)" label="Rule Builder" testId="rule-builder-modal"
      className="tm-rule-builder-modal" onClose={onClose} footer={isInferenceMode ? (
              <button
                type="button"
                className="tb-btn tb-btn-primary"
                data-testid="rb-infer-btn"
                disabled={busy}
                onClick={handleGenerateCandidates}
              >
                {busy ? '패턴 추론 및 검증 중…' : '규칙 후보 생성 및 자동 테스트'}
              </button>
            ) : (
              <button
                type="button"
                className="tb-btn tb-btn-primary"
                data-testid="rb-test-direct-btn"
                disabled={busy}
                onClick={handleTestDirectRule}
              >
                {busy ? '검증 중…' : '규칙 테스트 및 충돌 검사'}
              </button>
            )}>
        <div className="pm-builder-modes" role="tablist" aria-label="규칙 만들기">
          {['추천받기', '직접 지정'].map((group, index) => <div key={group} className={isInferenceMode === (index === 0) ? "active" : ""}>
            <strong>{group}</strong>
            {BUILDER_MODES.filter(item => Boolean(item.hint) === (index === 0)).map(item =>
              <button key={item.id} type="button" role="tab" disabled={busy}
                aria-selected={mode === item.id} data-testid={`rb-mode-${item.id}`}
                onClick={() => {
                  if (mode === item.id) return;
                  setMode(item.id);
                  resetValidation();
                }}>{item.label}</button>)}
          </div>)}
        </div>
        <p className="pm-method-note">{selectedMode.hint || ruleTypes[method][1]}</p>

        {errorMsg && (
          <div className="tb-alert error" role="alert">
            {errorMsg}
          </div>
        )}

        <div className="tm-rb-grid">
          <fieldset key={mode} className="tm-rb-left" disabled={busy} onChange={resetValidation}>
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
                  샘플 텍스트 · {selRange.preview ? `선택한 범위 ${Array.from(selRange.preview).length}자` : '가릴 부분을 드래그하세요'}
                </label>
                <textarea
                  id="rb-sample-sel"
                  data-testid="rb-selection-textarea"
                  rows={3}
                  value={sampleSnippet}
                  onChange={e => { setSampleSnippet(e.target.value); setSelRange({ start: null, end: null, preview: '' }); }}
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
                      <option value="label_value">항목명과 값</option>
                      <option value="context">문맥 탐지 · 항목명</option>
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
                  <label htmlFor="rb-pos">긍정 예시 · 찾을 값 (한 줄에 하나)</label>
                  <textarea
                    id="rb-pos"
                    data-testid="rb-positive-examples"
                    rows={3}
                    value={positiveText}
                    onChange={(e) => setPositiveText(e.target.value)}
                  />
                </div>
                <div className="tb-field">
                  <label htmlFor="rb-neg">부정 예시 · 제외할 값 (한 줄에 하나)</label>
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

          </fieldset>

          <div className="tm-rb-right">
            <h3 className="tm-section-subtitle">{isInferenceMode ? '추천 규칙과 검증 결과' : '규칙 검증 결과'}</h3>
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
                        {ruleTypes[cand.rule_v2.type]?.[0] || cand.rule_v2.type}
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
                {isInferenceMode ? '예시를 입력하고 후보를 생성하면 탐지 방식별 결과가 표시됩니다.' : '왼쪽에서 규칙을 지정하고 테스트하면 예시별 결과와 충돌 여부를 확인할 수 있습니다.'}
              </p>
            )}
          </div>
        </div>
    </WorkspaceDialog>
  );
}
