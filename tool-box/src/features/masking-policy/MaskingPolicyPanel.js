import React, { useCallback, useEffect, useState } from 'react';
import maskingPolicyApi from '../../api/maskingPolicyApi';
import { useAuth } from '../../auth/AuthContext';
import './MaskingPolicyPanel.css';

const EMPTY_RULE_DRAFT = {
  id: '',
  type: 'keyword',
  category: 'project_id',
  valuesText: '',
  pattern: '',
  instruction: '',
  positiveText: '',
  negativeText: '',
};

function splitLinesOrCommas(raw, byNewlineOnly = false) {
  const parts = byNewlineOnly ? String(raw || '').split(/\r?\n/) : String(raw || '').split(/[\r\n,]+/);
  return parts.map((s) => s.trim()).filter(Boolean);
}

function buildRuleObjectFromDraft(draft) {
  const id = String(draft.id || '').trim();
  const category = String(draft.category || '').trim();
  const type = draft.type;
  if (!id) throw new Error('규칙 ID(영문/숫자/점/하이픈)를 입력해 주세요.');
  if (!/^[a-zA-Z0-9_.-]+$/.test(id)) {
    throw new Error('규칙 ID는 영문, 숫자, 밑줄(_), 점(.), 하이픈(-)만 사용할 수 있습니다.');
  }
  if (id.startsWith('builtin.')) {
    throw new Error('builtin. 접두사는 시스템 내장 규칙 예약어이므로 사용할 수 없습니다.');
  }
  if (!category) throw new Error('분류 카테고리(예: project_id, yield_metric)를 입력해 주세요.');

  const base = {
    id,
    type,
    category,
    values: [],
    pattern: '',
    instruction: '',
    positive_examples: [],
    negative_examples: [],
  };

  if (type === 'keyword' || type === 'context') {
    const vals = splitLinesOrCommas(draft.valuesText, false);
    if (vals.length === 0) throw new Error('최소 1개 이상의 키워드/컨텍스트 구문을 입력해 주세요.');
    base.values = vals;
  } else if (type === 'regex') {
    const pat = String(draft.pattern || '').trim();
    if (!pat) throw new Error('정규식(Regex) 패턴을 입력해 주세요.');
    base.pattern = pat;
  } else if (type === 'semantic') {
    const inst = String(draft.instruction || '').trim();
    if (!inst) throw new Error('시맨틱 탐지 지침(Instruction)을 입력해 주세요.');
    base.instruction = inst;
    base.positive_examples = splitLinesOrCommas(draft.positiveText, true).slice(0, 10);
    base.negative_examples = splitLinesOrCommas(draft.negativeText, true).slice(0, 10);
  }
  return base;
}

function ruleToDraft(rule) {
  return {
    id: rule.id || '',
    type: rule.type || 'keyword',
    category: rule.category || '',
    valuesText: Array.isArray(rule.values) ? rule.values.join(', ') : '',
    pattern: rule.pattern || '',
    instruction: rule.instruction || '',
    positiveText: Array.isArray(rule.positive_examples) ? rule.positive_examples.join('\n') : '',
    negativeText: Array.isArray(rule.negative_examples) ? rule.negative_examples.join('\n') : '',
  };
}

export default function MaskingPolicyPanel({ onCompositionChange, showImageOptions = false }) {
  const { user } = useAuth();
  const currentUserId = user?.id || '';
  const [catalog, setCatalog] = useState({ builtins: [], presets: [], max_rules: 50 });
  const [savedPolicies, setSavedPolicies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [statusMsg, setStatusMsg] = useState('');

  // Active additive composition selections
  const [includeUserDefaults, setIncludeUserDefaults] = useState(true);
  const [selectedPresetIds, setSelectedPresetIds] = useState(['preset.semi-project-equip', 'preset.semi-process-recipe']);
  const [selectedPolicyIds, setSelectedPolicyIds] = useState([]);

  // Inline custom rules & policy scalar settings
  const [customRules, setCustomRules] = useState([]);
  const [enableTextLlm, setEnableTextLlm] = useState(true);
  const [enableVisionLlm, setEnableVisionLlm] = useState(false);
  const [paddingPx, setPaddingPx] = useState(4);

  // Collapsible policy builder & rule editor state
  const [editorOpen, setEditorOpen] = useState(false);
  const [ruleDraft, setRuleDraft] = useState(EMPTY_RULE_DRAFT);
  const [editingRuleIdx, setEditingRuleIdx] = useState(-1);

  // Personal saved policy CRUD state
  const [editingPolicyId, setEditingPolicyId] = useState('');
  const [policyTitle, setPolicyTitle] = useState('');
  const [policyDesc, setPolicyDesc] = useState('');
  const [policyIsDefault, setPolicyIsDefault] = useState(false);
  const [busyCrud, setBusyCrud] = useState(false);

  // Resolved JSON preview
  const [resolvedPreview, setResolvedPreview] = useState(null);
  const [jsonImportOpen, setJsonImportOpen] = useState(false);
  const [rawJsonInput, setRawJsonInput] = useState('');

  const loadAll = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [catData, listData] = await Promise.all([
        maskingPolicyApi.getPolicyCatalog(),
        maskingPolicyApi.listSavedPolicies(),
      ]);
      setCatalog(catData || { builtins: [], presets: [], max_rules: 50 });
      setSavedPolicies(Array.isArray(listData?.policies) ? listData.policies : []);
    } catch (err) {
      setErrorMsg(err.message || '보안 정책 카탈로그를 불러오지 못했습니다.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setSelectedPolicyIds([]);
    setEditingPolicyId('');
    setPolicyTitle('');
    setPolicyDesc('');
    setPolicyIsDefault(false);
    setCustomRules([]);
    setResolvedPreview(null);
    setStatusMsg('');
    setErrorMsg('');
    loadAll();
  }, [currentUserId, loadAll]);

  useEffect(() => {
    if (typeof onCompositionChange === 'function') {
      onCompositionChange({
        include_user_defaults: includeUserDefaults,
        preset_ids: selectedPresetIds,
        policy_ids: selectedPolicyIds,
        policy: {
          version: '1.0',
          rules: customRules,
          enable_text_llm: enableTextLlm,
          enable_vision_llm: enableVisionLlm,
          padding_px: Number(paddingPx) || 4,
        },
      });
    }
  }, [
    onCompositionChange,
    includeUserDefaults,
    selectedPresetIds,
    selectedPolicyIds,
    customRules,
    enableTextLlm,
    enableVisionLlm,
    paddingPx,
  ]);

  const togglePreset = (presetId) => {
    setSelectedPresetIds((prev) =>
      prev.includes(presetId) ? prev.filter((id) => id !== presetId) : [...prev, presetId]
    );
  };

  const toggleSavedPolicy = (policyId) => {
    setSelectedPolicyIds((prev) =>
      prev.includes(policyId) ? prev.filter((id) => id !== policyId) : [...prev, policyId]
    );
  };

  const handleLoadSavedForEdit = (saved) => {
    setEditingPolicyId(saved.id);
    setPolicyTitle(saved.title);
    setPolicyDesc(saved.description || '');
    setPolicyIsDefault(Boolean(saved.is_default));
    setSelectedPresetIds(Array.isArray(saved.preset_ids) ? saved.preset_ids : []);
    const pol = saved.policy || {};
    setCustomRules(Array.isArray(pol.rules) ? pol.rules : []);
    setEnableTextLlm(pol.enable_text_llm !== false);
    setEnableVisionLlm(Boolean(pol.enable_vision_llm));
    setPaddingPx(typeof pol.padding_px === 'number' ? pol.padding_px : 4);
    setEditorOpen(true);
    setStatusMsg(`'${saved.title}' (v${saved.version}) 정책을 편집기에 불러왔습니다.`);
    setErrorMsg('');
  };

  const handleResetEditor = () => {
    setEditingPolicyId('');
    setPolicyTitle('');
    setPolicyDesc('');
    setPolicyIsDefault(false);
    setCustomRules([]);
    setRuleDraft(EMPTY_RULE_DRAFT);
    setEditingRuleIdx(-1);
    setStatusMsg('편집기를 새 정책 작성 상태로 초기화했습니다.');
    setErrorMsg('');
  };

  const handleUpsertRule = () => {
    setErrorMsg('');
    setStatusMsg('');
    try {
      const ruleObj = buildRuleObjectFromDraft(ruleDraft);
      const duplicateIdx = customRules.findIndex((r, idx) => r.id === ruleObj.id && idx !== editingRuleIdx);
      if (duplicateIdx >= 0) {
        throw new Error(`동일한 규칙 ID('${ruleObj.id}')가 이미 현재 사용자 규칙 목록에 존재합니다.`);
      }
      if (editingRuleIdx >= 0) {
        setCustomRules((prev) => prev.map((item, idx) => (idx === editingRuleIdx ? ruleObj : item)));
        setEditingRuleIdx(-1);
        setStatusMsg(`규칙 '${ruleObj.id}'을(를) 수정했습니다.`);
      } else {
        if (customRules.length >= 50) {
          throw new Error('사용자 정의 규칙은 최대 50개까지 추가할 수 있습니다.');
        }
        setCustomRules((prev) => [...prev, ruleObj]);
        setStatusMsg(`규칙 '${ruleObj.id}'을(를) 추가했습니다.`);
      }
      setRuleDraft(EMPTY_RULE_DRAFT);
    } catch (err) {
      setErrorMsg(err.message || String(err));
    }
  };

  const handleEditRuleAt = (idx) => {
    const target = customRules[idx];
    if (!target) return;
    setRuleDraft(ruleToDraft(target));
    setEditingRuleIdx(idx);
    setEditorOpen(true);
  };

  const handleRemoveRuleAt = (idx) => {
    const target = customRules[idx];
    setCustomRules((prev) => prev.filter((_, i) => i !== idx));
    if (editingRuleIdx === idx) {
      setEditingRuleIdx(-1);
      setRuleDraft(EMPTY_RULE_DRAFT);
    }
    if (target) {
      setStatusMsg(`규칙 '${target.id}'을(를) 목록에서 제거했습니다.`);
    }
  };

  const buildCurrentPolicyPayload = () => ({
    title: policyTitle.trim(),
    description: policyDesc.trim(),
    preset_ids: selectedPresetIds,
    is_default: policyIsDefault,
    policy: {
      version: '1.0',
      rules: customRules,
      enable_text_llm: enableTextLlm,
      enable_vision_llm: enableVisionLlm,
      padding_px: Number(paddingPx) || 4,
    },
  });

  const handleCreateNewPolicy = async () => {
    if (!policyTitle.trim()) {
      setErrorMsg('저장할 개인 정책 제목을 입력해 주세요.');
      return;
    }
    setBusyCrud(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const created = await maskingPolicyApi.createSavedPolicy(buildCurrentPolicyPayload());
      await loadAll();
      setEditingPolicyId(created.id);
      if (!selectedPolicyIds.includes(created.id)) {
        setSelectedPolicyIds((prev) => [...prev, created.id]);
      }
      setStatusMsg(`개인 보안 정책 '${created.title}' (v${created.version})이(가) DB에 저장되었습니다.`);
    } catch (err) {
      setErrorMsg(err.message || '정책 저장에 실패했습니다.');
    } finally {
      setBusyCrud(false);
    }
  };

  const handleUpdateExistingPolicy = async () => {
    if (!editingPolicyId) return;
    if (!policyTitle.trim()) {
      setErrorMsg('정책 제목을 입력해 주세요.');
      return;
    }
    setBusyCrud(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const updated = await maskingPolicyApi.updateSavedPolicy(editingPolicyId, buildCurrentPolicyPayload());
      await loadAll();
      setStatusMsg(`개인 보안 정책 '${updated.title}'이(가) v${updated.version}(으)로 업데이트되었습니다.`);
    } catch (err) {
      setErrorMsg(err.message || '정책 수정에 실패했습니다.');
    } finally {
      setBusyCrud(false);
    }
  };

  const handleDeleteSavedPolicy = async (saved) => {
    setBusyCrud(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      await maskingPolicyApi.deleteSavedPolicy(saved.id);
      setSelectedPolicyIds((prev) => prev.filter((id) => id !== saved.id));
      if (editingPolicyId === saved.id) {
        setEditingPolicyId('');
      }
      await loadAll();
      setStatusMsg(`개인 보안 정책 '${saved.title}'을(를) 삭제했습니다.`);
    } catch (err) {
      setErrorMsg(err.message || '정책 삭제에 실패했습니다.');
    } finally {
      setBusyCrud(false);
    }
  };

  const handlePreviewResolved = async () => {
    setBusyCrud(true);
    setErrorMsg('');
    try {
      const resolved = await maskingPolicyApi.resolvePolicy({
        include_user_defaults: includeUserDefaults,
        preset_ids: selectedPresetIds,
        policy_ids: selectedPolicyIds,
        inline_policy: {
          version: '1.0',
          rules: customRules,
          enable_text_llm: enableTextLlm,
          enable_vision_llm: enableVisionLlm,
          padding_px: Number(paddingPx) || 4,
        },
      });
      setResolvedPreview(resolved);
    } catch (err) {
      setErrorMsg(err.message || '정책 조합 검증에 실패했습니다.');
    } finally {
      setBusyCrud(false);
    }
  };

  const handleImportJson = async () => {
    setErrorMsg('');
    setStatusMsg('');
    try {
      const parsed = JSON.parse(rawJsonInput);
      const validated = await maskingPolicyApi.validatePolicy(parsed);
      const pol = validated.policy;
      setCustomRules(Array.isArray(pol.rules) ? pol.rules : []);
      setEnableTextLlm(pol.enable_text_llm !== false);
      setEnableVisionLlm(Boolean(pol.enable_vision_llm));
      setPaddingPx(typeof pol.padding_px === 'number' ? pol.padding_px : 4);
      setJsonImportOpen(false);
      setEditorOpen(true);
      setStatusMsg(`policy.schema.json 검증 통과: ${validated.rule_count}개 규칙을 불러왔습니다.`);
    } catch (err) {
      setErrorMsg(err.message || '유효하지 않은 Policy JSON입니다.');
    }
  };

  return (
    <section className="tb-card tool-masking-policy-panel" aria-label="공통 Security Policy 설정 및 조합">
      <div className="tool-masking-policy-head">
        <div>
          <div className="tool-masking-policy-badges">
            <span className="tb-badge ok">공통 Security Policy v1.0 (Text &amp; Image 호환)</span>
            <span className="tb-badge">내장 보호 규칙 {catalog.builtins.length}종 상시 적용</span>
            <span className="tb-badge">선택 프리셋 {selectedPresetIds.length}종</span>
            <span className="tb-badge">추가 사용자 규칙 {customRules.length}개</span>
          </div>
          <h2 className="tool-masking-policy-title">보안 마스킹 정책 선택 · 프리셋 조합 · 개인 정책 관리</h2>
          <p className="tool-masking-policy-sub">
            시스템 내장 PII 규칙 위에 내 기본 정책, 가상 반도체 프리셋, 저장된 개인 정책 및 인라인 규칙이 가산(Additive) 조합됩니다.
          </p>
        </div>

        <div className="tool-masking-policy-actions">
          <button
            type="button"
            className="tb-btn"
            data-testid="toggle-policy-editor-btn"
            onClick={() => setEditorOpen((v) => !v)}
          >
            {editorOpen ? '▲ 규칙·정책 편집기 닫기' : '⚙️ 규칙 추가 / 개인 정책 저장 편집기'}
          </button>
          <button
            type="button"
            className="tb-btn"
            data-testid="open-json-import-btn"
            onClick={() => setJsonImportOpen((v) => !v)}
          >
            📥 Policy JSON 가져오기
          </button>
          <button
            type="button"
            className="tb-btn"
            data-testid="preview-resolved-policy-btn"
            disabled={busyCrud}
            onClick={handlePreviewResolved}
          >
            🔍 유효 조합 JSON 검증
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="tb-alert error" role="alert" data-testid="policy-error-alert">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div className="tb-alert ok" role="status" data-testid="policy-status-alert">
          {statusMsg}
        </div>
      )}

      <div className="tool-masking-policy-toggles">
        <label className="tool-masking-policy-check">
          <input
            type="checkbox"
            checked={includeUserDefaults}
            onChange={(e) => setIncludeUserDefaults(e.target.checked)}
            data-testid="include-user-defaults-checkbox"
          />
          내 기본 지정 정책 자동 포함
        </label>

        <label className="tool-masking-policy-check">
          <input
            type="checkbox"
            checked={enableTextLlm}
            onChange={(e) => setEnableTextLlm(e.target.checked)}
            data-testid="enable-text-llm-checkbox"
          />
          Semantic 텍스트 LLM 분류 사용 (`enable_text_llm`)
        </label>

        {showImageOptions && (
          <>
            <label className="tool-masking-policy-check">
              <input
                type="checkbox"
                checked={enableVisionLlm}
                onChange={(e) => setEnableVisionLlm(e.target.checked)}
              />
              Image Vision LLM 2차 분류 (`enable_vision_llm`)
            </label>
            <label className="tool-masking-policy-check">
              이미지 박스 여백(`padding_px`):
              <input
                type="number"
                min={0}
                max={50}
                className="tool-masking-policy-inline-num"
                value={paddingPx}
                onChange={(e) => setPaddingPx(Number(e.target.value))}
              />
            </label>
          </>
        )}
      </div>

      {jsonImportOpen && (
        <div className="tool-masking-policy-box">
          <div className="tool-masking-policy-box-title">
            <span>contracts/policy.schema.json (v1.0) 호환 JSON 붙여넣기</span>
            <button type="button" className="tb-btn" onClick={() => setJsonImportOpen(false)}>
              닫기
            </button>
          </div>
          <textarea
            aria-label="가져올 Policy JSON"
            className="tool-masking-policy-json-box"
            value={rawJsonInput}
            onChange={(e) => setRawJsonInput(e.target.value)}
            placeholder='{"version":"1.0","rules":[{"id":"demo.project","type":"keyword","category":"project","values":["PROJECT-ALPHA"]}],"enable_text_llm":true,"enable_vision_llm":false,"padding_px":4}'
          />
          <div className="tool-masking-policy-actions">
            <button type="button" className="tb-btn tb-btn-primary" onClick={handleImportJson}>
              스키마 검증 및 규칙 반영
            </button>
          </div>
        </div>
      )}

      <div className="tool-masking-policy-grid">
        {/* Versioned Synthetic Presets */}
        <div className="tool-masking-policy-box">
          <div className="tool-masking-policy-box-title">
            <span>1. 가상 반도체 프리셋 선택 (다중 조합)</span>
            <div className="tool-masking-policy-actions">
              <button
                type="button"
                className="tb-btn"
                data-testid="select-all-presets-btn"
                onClick={() => setSelectedPresetIds(catalog.presets.map((p) => p.id))}
              >
                전체 선택
              </button>
              <button
                type="button"
                className="tb-btn"
                data-testid="clear-all-presets-btn"
                onClick={() => setSelectedPresetIds([])}
              >
                선택 해제
              </button>
            </div>
          </div>

          {loading ? (
            <p className="tool-masking-policy-empty">프리셋을 불러오는 중…</p>
          ) : (
            <div className="tool-masking-policy-list">
              {catalog.presets.map((preset) => {
                const checked = selectedPresetIds.includes(preset.id);
                return (
                  <div
                    key={preset.id}
                    className={`tool-masking-policy-item ${checked ? 'selected' : ''}`}
                    data-testid={`preset-card-${preset.id}`}
                  >
                    <div className="tool-masking-policy-item-top">
                      <label className="tool-masking-policy-check">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => togglePreset(preset.id)}
                          data-testid={`preset-checkbox-${preset.id}`}
                        />
                        <span>{preset.title}</span>
                      </label>
                      <div className="tool-masking-policy-badges">
                        <span className="tb-badge">v{preset.preset_version}</span>
                        <span className="tb-badge">{preset.rule_count}개 규칙</span>
                      </div>
                    </div>
                    <p className="tool-masking-policy-item-desc">{preset.description}</p>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* User Personal Saved Policies */}
        <div className="tool-masking-policy-box">
          <div className="tool-masking-policy-box-title">
            <span>2. 내 저장 개인 정책 ({savedPolicies.length}개)</span>
            <button
              type="button"
              className="tb-btn"
              onClick={() => {
                handleResetEditor();
                setEditorOpen(true);
              }}
            >
              + 새 정책 작성
            </button>
          </div>

          {savedPolicies.length === 0 ? (
            <p className="tool-masking-policy-empty" data-testid="empty-saved-policies">
              저장된 개인 보안 정책이 없습니다. 우측 상단 [규칙 추가 / 개인 정책 저장 편집기]를 열어 나만의 규칙 조합을 저장해 보세요.
            </p>
          ) : (
            <div className="tool-masking-policy-list" data-testid="saved-policies-list">
              {savedPolicies.map((saved) => {
                const checked = selectedPolicyIds.includes(saved.id);
                return (
                  <div
                    key={saved.id}
                    className={`tool-masking-policy-item ${checked ? 'selected' : ''}`}
                    data-testid={`saved-policy-card-${saved.id}`}
                  >
                    <div className="tool-masking-policy-item-top">
                      <label className="tool-masking-policy-check">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleSavedPolicy(saved.id)}
                          data-testid={`saved-policy-checkbox-${saved.id}`}
                        />
                        <span>{saved.title}</span>
                      </label>
                      <div className="tool-masking-policy-badges">
                        {saved.is_default && <span className="tb-badge ok">기본 정책</span>}
                        <span className="tb-badge">v{saved.version}</span>
                        <span className="tb-badge">규칙 {saved.rule_count}개</span>
                      </div>
                    </div>
                    {saved.description && (
                      <p className="tool-masking-policy-item-desc">{saved.description}</p>
                    )}
                    <div className="tool-masking-policy-actions">
                      <button
                        type="button"
                        className="tb-btn"
                        data-testid={`edit-saved-policy-${saved.id}`}
                        onClick={() => handleLoadSavedForEdit(saved)}
                      >
                        편집 불러오기
                      </button>
                      <button
                        type="button"
                        className="tb-btn tb-btn-danger"
                        data-testid={`delete-saved-policy-${saved.id}`}
                        disabled={busyCrud}
                        onClick={() => handleDeleteSavedPolicy(saved)}
                      >
                        삭제
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div>
            <div className="tool-masking-policy-item-desc">상시 활성 내장 규칙 (비활성화 불가):</div>
            <div className="tool-masking-policy-builtin-list">
              {catalog.builtins.map((b) => (
                <span key={b.id} className="tb-badge" title={`${b.type} · ${b.category}`}>
                  {b.id} ({b.type})
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Custom Rule Builder & Personal Policy Save Editor */}
      {editorOpen && (
        <div className="tool-masking-policy-editor" data-testid="policy-rule-editor">
          <div className="tool-masking-policy-box-title">
            <span>
              3. 사용자 정의 규칙 빌더 (Keyword · Regex · Context · Semantic)
              {editingPolicyId ? ` — 편집 중 ID: ${editingPolicyId}` : ''}
            </span>
            <button type="button" className="tb-btn" onClick={handleResetEditor}>
              편집 초기화
            </button>
          </div>

          <div className="tool-masking-policy-rule-form">
            <div className="tool-masking-policy-form-row">
              <div className="tb-field">
                <label htmlFor="mp-rule-id">규칙 ID (예: custom.wafer.code)</label>
                <input
                  id="mp-rule-id"
                  data-testid="rule-id-input"
                  value={ruleDraft.id}
                  onChange={(e) => setRuleDraft((d) => ({ ...d, id: e.target.value }))}
                  placeholder="custom.semi.rule1"
                  maxLength={80}
                />
              </div>

              <div className="tb-field">
                <label htmlFor="mp-rule-type">규칙 유형 (`type`)</label>
                <select
                  id="mp-rule-type"
                  data-testid="rule-type-select"
                  value={ruleDraft.type}
                  onChange={(e) => setRuleDraft((d) => ({ ...d, type: e.target.value }))}
                >
                  <option value="keyword">keyword (리터럴 키워드 사전)</option>
                  <option value="regex">regex (50ms 타임아웃 정규식)</option>
                  <option value="context">context (키워드 포함 줄 전체 마스킹)</option>
                  <option value="semantic">semantic (의미 기반 AI 문맥 규칙)</option>
                </select>
              </div>

              <div className="tb-field">
                <label htmlFor="mp-rule-cat">보안 카테고리 (`category`)</label>
                <input
                  id="mp-rule-cat"
                  data-testid="rule-category-input"
                  value={ruleDraft.category}
                  onChange={(e) => setRuleDraft((d) => ({ ...d, category: e.target.value }))}
                  placeholder="process_parameter / yield_metric"
                  maxLength={80}
                />
              </div>
            </div>

            {(ruleDraft.type === 'keyword' || ruleDraft.type === 'context') && (
              <div className="tb-field">
                <label htmlFor="mp-rule-values">
                  {ruleDraft.type === 'keyword'
                    ? '탐지할 리터럴 키워드 목록 (쉼표 또는 줄바꿈 구분)'
                    : '줄 전체를 마스킹할 컨텍스트 트리거 문구 (쉼표 또는 줄바꿈 구분)'}
                </label>
                <input
                  id="mp-rule-values"
                  data-testid="rule-values-input"
                  value={ruleDraft.valuesText}
                  onChange={(e) => setRuleDraft((d) => ({ ...d, valuesText: e.target.value }))}
                  placeholder={
                    ruleDraft.type === 'keyword'
                      ? 'PROJECT-ZEUS, CHAMBER-EUV-07'
                      : 'Chamber Recipe:, 목표수율:'
                  }
                />
              </div>
            )}

            {ruleDraft.type === 'regex' && (
              <div className="tb-field">
                <label htmlFor="mp-rule-pattern">정규식 패턴 (`pattern`, 최대 512자 · 실행 코드 불가)</label>
                <input
                  id="mp-rule-pattern"
                  data-testid="rule-pattern-input"
                  value={ruleDraft.pattern}
                  onChange={(e) => setRuleDraft((d) => ({ ...d, pattern: e.target.value }))}
                  placeholder="\\bWAFER-[A-Z0-9]{4,8}\\b"
                  maxLength={512}
                />
              </div>
            )}

            {ruleDraft.type === 'semantic' && (
              <>
                <div className="tb-field">
                  <label htmlFor="mp-rule-inst">시맨틱 분류 지침 (`instruction`)</label>
                  <textarea
                    id="mp-rule-inst"
                    data-testid="rule-instruction-input"
                    rows={2}
                    value={ruleDraft.instruction}
                    onChange={(e) => setRuleDraft((d) => ({ ...d, instruction: e.target.value }))}
                    placeholder="비공개 공정 수율 수치나 특정 LOT의 불량 원인 수치를 선택하고, 일반적인 용어 정의는 제외하세요."
                    maxLength={2000}
                  />
                </div>
                <div className="tool-masking-policy-form-row">
                  <div className="tb-field">
                    <label htmlFor="mp-rule-pos">탐지 예시 (`positive_examples`, 줄바꿈 구분)</label>
                    <textarea
                      id="mp-rule-pos"
                      data-testid="rule-positive-input"
                      rows={2}
                      value={ruleDraft.positiveText}
                      onChange={(e) => setRuleDraft((d) => ({ ...d, positiveText: e.target.value }))}
                      placeholder="신규 N2 데모 라인 수율이 83.2%로 하락함"
                    />
                  </div>
                  <div className="tb-field">
                    <label htmlFor="mp-rule-neg">제외 예시 (`negative_examples`, 줄바꿈 구분)</label>
                    <textarea
                      id="mp-rule-neg"
                      data-testid="rule-negative-input"
                      rows={2}
                      value={ruleDraft.negativeText}
                      onChange={(e) => setRuleDraft((d) => ({ ...d, negativeText: e.target.value }))}
                      placeholder="수율이란 양품 칩의 비율을 의미합니다."
                    />
                  </div>
                </div>
              </>
            )}

            <div className="tool-masking-policy-actions">
              <button
                type="button"
                className="tb-btn tb-btn-primary"
                data-testid="add-or-update-rule-btn"
                onClick={handleUpsertRule}
              >
                {editingRuleIdx >= 0 ? '✓ 규칙 수정 반영' : '+ 현재 정책에 규칙 추가'}
              </button>
              {editingRuleIdx >= 0 && (
                <button
                  type="button"
                  className="tb-btn"
                  onClick={() => {
                    setEditingRuleIdx(-1);
                    setRuleDraft(EMPTY_RULE_DRAFT);
                  }}
                >
                  규칙 편집 취소
                </button>
              )}
            </div>
          </div>

          {/* Current Custom Rules List */}
          <div className="tool-masking-policy-rule-chips" data-testid="custom-rules-list">
            {customRules.length === 0 ? (
              <p className="tool-masking-policy-empty">
                현재 인라인 추가된 사용자 규칙이 없습니다. 위 폼에서 규칙을 추가하면 마스킹 실행에 즉시 반영되며 개인 정책으로 저장할 수 있습니다.
              </p>
            ) : (
              customRules.map((r, idx) => (
                <div key={r.id} className="tool-masking-policy-rule-card" data-testid={`custom-rule-item-${r.id}`}>
                  <div>
                    <div className="tool-masking-policy-badges">
                      <strong>{r.id}</strong>
                      <span className="tb-badge">{r.type}</span>
                      <span className="tb-badge warn">{r.category}</span>
                    </div>
                    <div className="tool-masking-policy-rule-detail">
                      {r.type === 'regex' && `패턴: ${r.pattern}`}
                      {(r.type === 'keyword' || r.type === 'context') && `값: ${(r.values || []).join(', ')}`}
                      {r.type === 'semantic' && `지침: ${r.instruction}`}
                    </div>
                  </div>
                  <div className="tool-masking-policy-actions">
                    <button type="button" className="tb-btn" onClick={() => handleEditRuleAt(idx)}>
                      편집
                    </button>
                    <button type="button" className="tb-btn tb-btn-danger" onClick={() => handleRemoveRuleAt(idx)}>
                      제거
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Save / Update Personal Policy */}
          <div className="tool-masking-policy-save-bar">
            <div className="tool-masking-policy-form-row">
              <div className="tb-field">
                <label htmlFor="mp-save-title">개인 정책 저장 제목</label>
                <input
                  id="mp-save-title"
                  data-testid="save-policy-title-input"
                  value={policyTitle}
                  onChange={(e) => setPolicyTitle(e.target.value)}
                  placeholder="예: 내 반도체 공정·수율 마스킹 정책"
                  maxLength={150}
                />
              </div>
              <div className="tb-field">
                <label htmlFor="mp-save-desc">정책 메모 (원문/기밀 데이터 입력 금지)</label>
                <input
                  id="mp-save-desc"
                  data-testid="save-policy-desc-input"
                  value={policyDesc}
                  onChange={(e) => setPolicyDesc(e.target.value)}
                  placeholder="가상 프로젝트 및 챔버 레시피 보호용 조합"
                  maxLength={500}
                />
              </div>
            </div>

            <div className="tool-masking-policy-item-top">
              <label className="tool-masking-policy-check">
                <input
                  type="checkbox"
                  checked={policyIsDefault}
                  onChange={(e) => setPolicyIsDefault(e.target.checked)}
                  data-testid="save-policy-default-checkbox"
                />
                내 계정 기본 보안 정책(`is_default`)으로 지정
              </label>

              <div className="tool-masking-policy-actions">
                <button
                  type="button"
                  className="tb-btn tb-btn-primary"
                  data-testid="save-new-policy-btn"
                  disabled={busyCrud}
                  onClick={handleCreateNewPolicy}
                >
                  💾 새 개인 정책으로 저장
                </button>
                {editingPolicyId && (
                  <button
                    type="button"
                    className="tb-btn"
                    data-testid="update-existing-policy-btn"
                    disabled={busyCrud}
                    onClick={handleUpdateExistingPolicy}
                  >
                    🔄 현재 정책 업데이트 (버전 증가)
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Resolved Effective Policy Wire JSON Preview */}
      {resolvedPreview && (
        <div className="tool-masking-policy-box" data-testid="resolved-policy-preview">
          <div className="tool-masking-policy-box-title">
            <span>
              유효 조합 정책 검증 결과 (`contracts/policy.schema.json` v1.0 호환 · 총 {resolvedPreview.custom_rule_count}개 사용자/프리셋 규칙 + 내장 {resolvedPreview.builtin_rule_count}종)
            </span>
            <button type="button" className="tb-btn" onClick={() => setResolvedPreview(null)}>
              닫기
            </button>
          </div>
          <div className="tool-masking-policy-badges">
            {(resolvedPreview.sources || []).map((src) => (
              <span key={src} className="tb-badge">
                {src}
              </span>
            ))}
          </div>
          <textarea
            readOnly
            aria-label="조합된 Policy JSON"
            className="tool-masking-policy-json-box"
            value={JSON.stringify(resolvedPreview.policy, null, 2)}
          />
        </div>
      )}
    </section>
  );
}
