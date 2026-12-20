import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import maskingPolicyApi from '../../api/maskingPolicyApi';
import textMaskingApi from '../../api/textMaskingApi';
import { useAuth } from '../../auth/AuthContext';
import ToolLayout from '../../components/common/ToolLayout';
import useToolEvent from '../../hooks/useToolEvent';
import PolicyManagerView from '../masking-policy/PolicyManagerView';
import PolicySelection, { groupsForRules, policyGroupName, policyRuleIds } from '../masking-policy/PolicySelection';
import { ComparisonDivider, WorkspaceConfirm, WorkspaceGuide } from '../masking-policy/WorkspaceControls';
import MaskingSidebar from '../masking-policy/MaskingSidebar';
import PolicyDetails from '../masking-policy/PolicyDetails';
import RuleBuilderModal from '../masking-policy/RuleBuilderModal';
import LearningManagerView from './LearningManagerView';
import WorkspaceLog, { useWorkspaceLog } from '../masking-policy/WorkspaceLog';
import TabularMaskingPane from './TabularMaskingPane';
import {
  ADVANCED_OPERATORS,
  ALL_OPERATORS,
  applyMaskingEdits,
  buildHighlightFragments,
  CATEGORY_KO_NAMES,
  collectMaskingEdits,
  countCodePoints,
  formatLocalOperatorFallback,
  looksLikeTabularText,
  PRIMARY_OPERATORS,
  SYNTHETIC_TEXT_SAMPLES,
  utf16IndexToCodePointIndex,
  WARNING_LABELS,
} from './textMaskingUtils';
import './TextMasking.css';

const TOOL_ID = 'text-masking';
function detectionFingerprint({ operator, custom_char, custom_label, date_granularity, category_operators, ...analysis }) {
  return JSON.stringify(analysis);
}
const DEFAULT_MAX_CHARS = 1000000;
const UNSUPPORTED_EXT_RE = /\.(xlsx|xls|pdf|docx|doc|pptx|hwp|hwpx)$/i;

export default function TextMasking({ activeTab, setActiveTab }) {
  const { trackToolRun } = useToolEvent(TOOL_ID);
  const { user } = useAuth();
  const currentUserId = user?.id || '';

  const fileInputRef = useRef(null);
  const origScrollRef = useRef(null);
  const resScrollRef = useRef(null);
  const syncLockRef = useRef(false);
  const exportEpoch = useRef(0);

  // Top-level navigation tabs: 'workspace' | 'policies' | 'learning'
  const guideRef = useRef(null);
  const [confirmation, setConfirmation] = useState(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  // Catalog, capabilities, saved policies & recipes
  const [catalog, setCatalog] = useState({ default_pii_catalog: [], presets: [] });
  const [savedPolicies, setSavedPolicies] = useState([]);
  const [corporatePolicies, setCorporatePolicies] = useState([]);
  const [recipes, setRecipes] = useState([]);
  const [recipeDetailId, setRecipeDetailId] = useState('');
  const [restoredTablePlan, setRestoredTablePlan] = useState(null);
  const [selectedRecipeId, setSelectedRecipeId] = useState('');
  const [recipeModalOpen, setRecipeModalOpen] = useState(false);
  const [recipeDraft, setRecipeDraft] = useState({
    title: '',
    description: '',
    input_format: 'auto',
    drop_columns: [],
    column_operators: {},
  });
  const [capabilities, setCapabilities] = useState({
    deterministic_ready: true,
    structural_analyzer_ready: true,
    semantic_llm_ready: false,
    semantic_provider_kind: 'unconfigured',
    max_web_chars: DEFAULT_MAX_CHARS,
  });

  // Left sidebar policy & execution controls
  const [policySearch, setPolicySearch] = useState('');
  const [enableDefaultPii, setEnableDefaultPii] = useState(true);
  const [disabledOptionalPii, setDisabledOptionalPii] = useState([]);
  const [piiDetailOpen, setPiiDetailOpen] = useState(false);
  const [includeUserDefaults, setIncludeUserDefaults] = useState(true);
  const [automatic, setAutomatic] = useState(true);
  const [selectedPresetIds, setPresetIds] = useState([
    'preset.semi-project-equip',
    'preset.semi-process-recipe',
    'preset.semi-yield-defect',
  ]);
  const [selectedPolicyIds, setPolicyIds] = useState([]);
  const setSelectedPresetIds = ids => { setAutomatic(false); setPresetIds(ids); };
  const setSelectedPolicyIds = ids => { setAutomatic(false); setPolicyIds(ids); };
  const [inlineRulesV2, setInlineRulesV2] = useState([]);

  const [detectionMode, setDetectionMode] = useState('balanced');
  const [sensitivity, setSensitivity] = useState(65);
  const [operator, setOperator] = useState('category_label');
  const [advancedOpOpen, setAdvancedOpOpen] = useState(false);
  const [customChar, setCustomChar] = useState('█');
  const [customLabel, setCustomLabel] = useState('비공개');
  const [dateGranularity, setDateGranularity] = useState('month');
  const [categoryOperators, setCategoryOperators] = useState({});

  // Center pane state (Original text / Table UX)
  const [inputText, setInputText] = useState('');
  const [tableRunContainer, setTableRunContainer] = useState(null);
  const [centerViewMode, setCenterViewMode] = useState('text'); // 'text' | 'table'
  const [tableDelimiter, setTableDelimiter] = useState(null);
  const [tableOptions, setTableOptions] = useState(null);
  const [resetKey, setResetKey] = useState(0);
  const [tableFormat, setTableFormat] = useState('csv');
  const fileReadEpoch = useRef(0);
  const analysisEpoch = useRef(0);
  const [origSearch, setOrigSearch] = useState('');
  const [selectedOrigText, setSelectedOrigText] = useState('');

  // Right pane state (Interactive Highlight Review & Direct Text Editor + Undo/Redo)
  const [entries, log] = useWorkspaceLog();
  const [busy, setBusy] = useState(false);
  const [runError, setRunError] = useState('');
  const [toastMsg, setToastMsg] = useState('');
  const [analyzedText, setAnalyzedText] = useState('');
  const [apiResult, setApiResult] = useState(null);
  const [detections, setDetections] = useState([]);
  const [activeIdSet, setActiveIdSet] = useState(() => new Set());
  const [directEditedText, setDirectEditedText] = useState(null); // non-null when user edits output text directly
  const [rightViewMode, setRightViewMode] = useState('highlight'); // 'highlight' | 'direct_edit'
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [detectionSearch, setDetectionSearch] = useState('');
  const [focusedDetId, setFocusedDetId] = useState('');
  const popoverRef = useRef(null);
  const [syncScroll, setSyncScroll] = useState(true);
  const [wrapLines, setWrapLines] = useState(false);

  useEffect(() => { setFocusedDetId(''); }, [activeTab, inputText]);
  useEffect(() => {
    if (focusedDetId && !detections.some(hit => hit.id === focusedDetId)) setFocusedDetId('');
  }, [detections, focusedDetId]);
  useEffect(() => {
    if (!focusedDetId) return;
    const popover = popoverRef.current;
    function position() {
      if (!popover) return;
      const editor = resScrollRef.current;
      if (!editor) return;
      const anchor = popover.parentElement.getBoundingClientRect();
      const panel = editor.getBoundingClientRect();
      const inset = 6;
      popover.style.maxWidth = Math.max(0, panel.width - inset * 2) + 'px';
      const left = Math.max(panel.left + inset, Math.min(anchor.left, panel.right - popover.offsetWidth - inset));
      const top = Math.max(panel.top + inset, anchor.top - popover.offsetHeight - 4);
      popover.style.left = left + 'px';
      popover.style.top = top + 'px';
    }
    position();
    const dismiss = event => {
      if (event.type === 'keydown' ? event.key === 'Escape' : !event.target.closest('.tm-hit-wrap')) {
        setFocusedDetId('');
      }
    };
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('keydown', dismiss);
    window.addEventListener('resize', position);
    window.addEventListener('scroll', position, true);
    return () => {
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('keydown', dismiss);
      window.removeEventListener('resize', position);
      window.removeEventListener('scroll', position, true);
    };
  }, [focusedDetId]);
  const [manualPhrase, setManualPhrase] = useState('');
  const [manualCategory, setManualCategory] = useState('manual_redaction');
  const [humanReviewed, setHumanReviewed] = useState(false);
  const [keepManualSpans, setKeepManualSpans] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [operatorPreview, setOperatorPreview] = useState(null);

  // Undo / Redo history stack (`[{ detections, activeIds, directEditedText }]`)
  const [historyStack, setHistoryStack] = useState([]);
  const [historyIndex, setHistoryIndex] = useState(-1);

  // Modals / cross-tab drafts
  const [quickRuleBuilderOpen, setQuickRuleBuilderOpen] = useState(false);
  const [feedbackDraft, setFeedbackDraft] = useState(null);

  useEffect(() => {
    const openFeedback = event => { setFeedbackDraft(event.detail); setActiveTab('learning'); };
    window.addEventListener('masking-policy-feedback', openFeedback);
    return () => window.removeEventListener('masking-policy-feedback', openFeedback);
  }, [setActiveTab]);

  const maxChars = capabilities.max_web_chars || DEFAULT_MAX_CHARS;
  const inputCodePointLen = useMemo(() => countCodePoints(inputText), [inputText]);
  const effectivePresetIds = automatic ? catalog.presets.map(preset => preset.id) : selectedPresetIds;
  const tableAnalysis = {
    text: inputText, include_user_defaults: includeUserDefaults, preset_ids: effectivePresetIds,
    policy_ids: automatic ? [] : selectedPolicyIds, sensitivity, operator,
  };
  const textAnalysis = {
    ...tableAnalysis,
    rules_v2: inlineRulesV2.length > 0 ? inlineRulesV2 : null,
    enable_default_pii: enableDefaultPii,
    disabled_optional_pii_ids: disabledOptionalPii,
    detection_mode: detectionMode,
    custom_char: customChar,
    custom_label: customLabel,
    date_granularity: dateGranularity,
    category_operators: categoryOperators,
  };
  const currentAnalysis = apiResult?.tableResult ? tableAnalysis : textAnalysis;
  const isStaleSinceRun = Boolean(apiResult && (analyzedText !== inputText
    || (apiResult.analysis && (apiResult.tableResult
      ? JSON.stringify(currentAnalysis) !== JSON.stringify(apiResult.analysis)
      : detectionFingerprint(currentAnalysis) !== detectionFingerprint(apiResult.analysis)))));

  const groupPolicies = [
    { id: 'policy.default', group: 'default' },
    ...catalog.presets,
    ...savedPolicies.filter(policy => policy.enabled !== false).map(policy => ({
      ...policy, group: policy.scope === 'corporate_shared' ? 'corporate_shared' : 'personal',
    })),
    ...corporatePolicies.filter(policy => policy.enabled).map(policy => ({ ...policy, group: 'corporate_mandatory' })),
  ];
  const chosenPolicyOptions = [...selectedPresetIds, ...selectedPolicyIds, ...(enableDefaultPii ? ['policy.default'] : [])];
  function selectPolicyGroup(ids) {
    const picked = groupPolicies.filter(entry => ids.includes(entry.id) && entry.group !== 'corporate_mandatory');
    const saved = picked.filter(entry => ['personal', 'corporate_shared'].includes(entry.group)).map(entry => entry.id);
    if (saved.length > 30) {
      setRunError('저장된 정책은 최대 30개까지 선택할 수 있습니다.');
      return;
    }
    setSelectedPresetIds(picked.filter(entry => entry.id.startsWith('preset.')).map(entry => entry.id));
    setSelectedPolicyIds(saved);
    setEnableDefaultPii(ids.includes('policy.default'));
    setIncludeUserDefaults(ids.includes('policy.default'));
  }
  const analyzedPresets = new Set(apiResult?.analysis?.preset_ids || []);
  const analyzedPolicies = new Set(apiResult?.analysis?.policy_ids || []);
  const rulePolicies = groupPolicies.filter(policy => analyzedPresets.has(policy.id) ||
    analyzedPolicies.has(policy.id) || policy.group === 'corporate_mandatory' ||
    (apiResult?.analysis?.include_user_defaults && policy.is_default)).map(policy => ({
      ...policy, rule_ids: [...policyRuleIds(policy), ...(policy.preset_ids || []).flatMap(id =>
        catalog.presets.find(preset => preset.id === id)?.rule_ids || [])],
    }));
  const hitGroups = hit => groupsForRules(hit.rule_ids || [hit.rule_id], rulePolicies).map(policyGroupName);
  const detectedGroups = !isStaleSinceRun && apiResult ? groupsForRules(
    apiResult.tableResult?.matched_rule_ids ||
      (apiResult.detections || []).flatMap(hit => hit.rule_ids || [hit.rule_id]), rulePolicies,
  ) : [];

  const showToast = (msg) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg(''), 2800);
  };

  const loadMetadata = useCallback(async () => {
    try {
      const [cat, polResp, recResp, caps] = await Promise.all([
        maskingPolicyApi.getPolicyCatalog(),
        maskingPolicyApi.listSavedPolicies(),
        maskingPolicyApi.listMaskingRecipes(),
        textMaskingApi.getCapabilities(),
      ]);
      setCatalog(cat || { default_pii_catalog: [], presets: [] });
      setSavedPolicies([...(polResp?.policies || []), ...(polResp?.shared_policies || []).filter(policy => policy.enabled)]);
      setCorporatePolicies(Array.isArray(polResp?.corporate_policies) ? polResp.corporate_policies : []);
      setRecipes(Array.isArray(recResp?.recipes) ? recResp.recipes : []);
      if (caps) setCapabilities((prev) => ({ ...prev, ...caps }));
    } catch {
      // Handled gracefully on explicit user actions
    }
  }, []);

  useEffect(() => {
    setPolicyIds([]);
    setAutomatic(true);
    setInlineRulesV2([]);
    setApiResult(null);
    setDetections([]);
    setActiveIdSet(new Set());
    setDirectEditedText(null);
    setHistoryStack([]);
    setHistoryIndex(-1);
    setHumanReviewed(false);
    setRunError('');
    loadMetadata();
  }, [currentUserId, loadMetadata]);

  // Strict security invariant (Section 19): invalidate manual review checkbox on ANY input/policy/setting change
  useEffect(() => {
    setHumanReviewed(false);
  }, [
    inputText,
    enableDefaultPii,
    disabledOptionalPii,
    includeUserDefaults,
    selectedPresetIds,
    selectedPolicyIds,
    inlineRulesV2,
    detectionMode,
    sensitivity,
    operator,
    customChar,
    customLabel,
    dateGranularity,
    categoryOperators,
  ]);

  const pushEditSnapshot = useCallback(
    (nextDetections, nextActiveSet, nextDirectText = null) => {
      const snap = {
        detections: nextDetections,
        activeIds: Array.from(nextActiveSet),
        directEditedText: nextDirectText,
      };
      setDetections(nextDetections);
      setActiveIdSet(new Set(nextActiveSet));
      setDirectEditedText(nextDirectText);
      setHumanReviewed(false);
      setHistoryStack((prev) => {
        const sliced = prev.slice(0, historyIndex + 1);
        const nextStack = [...sliced, snap].slice(-40);
        setHistoryIndex(nextStack.length - 1);
        return nextStack;
      });
    },
    [historyIndex]
  );

  const handleUndo = () => {
    if (historyIndex <= 0) return;
    const prevIdx = historyIndex - 1;
    const snap = historyStack[prevIdx];
    if (!snap) return;
    setHistoryIndex(prevIdx);
    setDetections(snap.detections);
    setActiveIdSet(new Set(snap.activeIds));
    setDirectEditedText(snap.directEditedText);
    setHumanReviewed(false);
  };

  const handleRedo = () => {
    if (historyIndex < 0 || historyIndex >= historyStack.length - 1) return;
    const nextIdx = historyIndex + 1;
    const snap = historyStack[nextIdx];
    if (!snap) return;
    setHistoryIndex(nextIdx);
    setDetections(snap.detections);
    setActiveIdSet(new Set(snap.activeIds));
    setDirectEditedText(snap.directEditedText);
    setHumanReviewed(false);
  };

  // Synchronized scroll between Center Original pane & Right Result pane (proportional ratio handles length diffs)
  const handleSyncScroll = (sourceEl, targetEl) => {
    if (!syncScroll || syncLockRef.current || !sourceEl || !targetEl) return;
    const maxSrc = sourceEl.scrollHeight - sourceEl.clientHeight;
    const maxTgt = targetEl.scrollHeight - targetEl.clientHeight;
    syncLockRef.current = true;
    const ratio = maxSrc > 0 ? sourceEl.scrollTop / maxSrc : 0;
    targetEl.scrollLeft = sourceEl.scrollLeft;
    targetEl.scrollTop = Math.round(ratio * maxTgt);
    requestAnimationFrame(() => {
      syncLockRef.current = false;
    });
  };

  const handleLoadSample = (sample) => {
    analysisEpoch.current++;
    setBusy(false);
    fileReadEpoch.current++;
    setRestoredTablePlan(null);
    setResetKey(key => key + 1);
    setTableDelimiter(sample.isTable ? ',' : null);
    setInputText(sample.text);
    if (Array.isArray(sample.presetIds)) {
      setSelectedPresetIds(sample.presetIds);
    }
    setCenterViewMode(sample.isTable ? 'table' : 'text');
    setApiResult(null);
    setDetections([]);
    setActiveIdSet(new Set());
    setDirectEditedText(null);
    setHistoryStack([]);
    setHistoryIndex(-1);
    setHumanReviewed(false);
    setRunError('');
  };

  const handleLoadLocalFile = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (UNSUPPORTED_EXT_RE.test(file.name)) {
      setRunError(
        `복합 문서(${file.name})는 숨김 시트·주석·수식·메타데이터의 완전 비식별화가 보장되지 않아 직접 업로드할 수 없습니다. TXT, CSV, TSV, JSON, JSONL, LOG, MD 형식을 사용해 주세요.`
      );
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setRunError(
        '웹 편집기는 5MB 이하 파일에 최적화되어 있습니다. 대용량 파일은 로컬 스트리밍 Agent CLI(mask_text.py)를 사용해 주세요.'
      );
      return;
    }
    const epoch = ++fileReadEpoch.current;
    const buf = await file.arrayBuffer();
    if (epoch !== fileReadEpoch.current) return;
    let content = '';
    try {
      content = new TextDecoder('utf-8', { fatal: true }).decode(buf);
    } catch {
      content = new TextDecoder('euc-kr').decode(buf);
    }
    if (content.charCodeAt(0) === 0xfeff) {
      content = content.slice(1);
    }
    if (countCodePoints(content) > maxChars) {
      setRunError(`입력 길이가 웹 상한(${maxChars.toLocaleString()}자)을 초과했습니다. 로컬 Agent CLI를 사용해 주세요.`);
      return;
    }
    analysisEpoch.current++;
    setBusy(false);
    setRestoredTablePlan(null);
    setResetKey(key => key + 1);
    const extension = file.name.split('.').pop().toLowerCase();
    const isTableFile = ['csv', 'tsv'].includes(extension) || looksLikeTabularText(content);
    setTableDelimiter(extension === 'tsv' ? '\t' : extension === 'csv' ? ',' : null);
    setInputText(content);
    setCenterViewMode(isTableFile ? 'table' : 'text');
    setApiResult(null);
    setDetections([]);
    setActiveIdSet(new Set());
    setDirectEditedText(null);
    setRunError('');
  };

  const executeMasking = async () => {
    if (!inputText.trim()) {
      setRunError('마스킹할 텍스트를 입력해 주세요.');
      return;
    }
    if (inputCodePointLen > maxChars) {
      setRunError(`입력 텍스트(${inputCodePointLen.toLocaleString()}자)가 최대 한도(${maxChars.toLocaleString()}자)를 초과했습니다.`);
      return;
    }
    const epoch = ++analysisEpoch.current;
    setBusy(true);
    setRunError('');
    setHumanReviewed(false);

    try {
      const analysis = textAnalysis;
      const res = await textMaskingApi.maskText(analysis);
      if (epoch !== analysisEpoch.current) return;

      if (!res || res.requires_review !== true || !['completed', 'partial'].includes(res.status)) {
        throw new Error('서버 응답 계약 검증에 실패했습니다.');
      }

      const previousManual = keepManualSpans && analyzedText === analysis.text
        ? detections.filter(hit => hit.source === 'manual' && activeIdSet.has(hit.id)) : [];
      const currentHits = Array.isArray(res.detections) ? res.detections : [];
      const detList = [...currentHits, ...previousManual.filter(manual => !currentHits.some(hit =>
        hit.utf16_start < manual.utf16_end && manual.utf16_start < hit.utf16_end))];
      const initActive = new Set(detList.map((d) => d.id));
      setAnalyzedText(inputText);
      setApiResult({ ...res, analysis });
      setCategoryFilter('all');
      setDetectionSearch('');
      setRightViewMode('highlight');

      const initSnap = {
        detections: detList,
        activeIds: Array.from(initActive),
        directEditedText: null,
      };
      setDetections(detList);
      setActiveIdSet(initActive);
      setDirectEditedText(null);
      setHistoryStack([initSnap]);
      setHistoryIndex(0);
      if (res.engine_capabilities) {
        setCapabilities((prev) => ({ ...prev, ...res.engine_capabilities }));
      }
      trackToolRun();
    } catch (err) {
      if (epoch !== analysisEpoch.current) return;
      setRunError(err.message || '텍스트 마스킹 실행 중 오류가 발생했습니다.');
    } finally {
      if (epoch === analysisEpoch.current) setBusy(false);
    }
  };

  const toggleSingleDetection = (detId) => {
    if (detections.some((d) => d.id === detId && d.mandatory)) return;
    const next = new Set(activeIdSet);
    if (next.has(detId)) next.delete(detId);
    else next.add(detId);
    pushEditSnapshot(detections, next, null);
  };

  function clearSameValueDetections(value) {
    const next = new Set(activeIdSet);
    for (const hit of detections) {
      if (!hit.mandatory && analyzedText.slice(hit.utf16_start, hit.utf16_end) === value) next.delete(hit.id);
    }
    pushEditSnapshot(detections, next, null);
  }

  const addAllOccurrencesOfPhrase = (rawPhrase, catName = 'manual_redaction') => {
    const target = String(rawPhrase || '').trim();
    const baseText = analyzedText || inputText;
    if (!target || !baseText) return;
    if (!analyzedText) {
      setAnalyzedText(baseText);
      setApiResult({
        status: 'completed',
        requires_review: true,
        warnings: [],
        elapsed_ms: 0,
      });
    }

    const matches = [];
    let fromIdx = 0;
    while (fromIdx <= baseText.length) {
      const found = baseText.indexOf(target, fromIdx);
      if (found < 0) break;
      const uStart = found;
      const uEnd = found + target.length;
      const exists = detections.some((d) => (d.utf16_start === uStart && d.utf16_end === uEnd)
        || (d.mandatory && d.utf16_start < uEnd && d.utf16_end > uStart));
      if (!exists) {
        const cpStart = utf16IndexToCodePointIndex(baseText, uStart);
        const cpEnd = utf16IndexToCodePointIndex(baseText, uEnd);
        matches.push({
          id: `manual-${Date.now()}-${found}`,
          detection_id: `manual-${Date.now()}-${found}`,
          start: cpStart,
          end: cpEnd,
          utf16_start: uStart,
          utf16_end: uEnd,
          length: cpEnd - cpStart,
          category: catName || 'manual_redaction',
          categories: [catName || 'manual_redaction'],
          rule_id: 'manual.user',
          rule_ids: ['manual.user'],
          source: 'manual',
          sources: ['manual'],
          confidence_type: 'manual',
          confidence_score: 1.0,
          mandatory: false,
          forbid_partial_or_reversible: false,
          replacement: formatLocalOperatorFallback(target, catName, operator, {
            customChar,
            customLabel,
            categoryOperators,
          }),
          applied_operator: operator,
          whole_segment_fallback: false,
        });
      }
      fromIdx = uEnd;
    }

    if (matches.length === 0 && !detections.some((d) => baseText.slice(d.utf16_start, d.utf16_end) === target)) {
      setRunError('원본 텍스트에 일치하는 구간이 없습니다.');
      return;
    }

    setRunError('');
    const nextDets = [...detections, ...matches];
    const nextActive = new Set(activeIdSet);
    for (const d of nextDets) {
      if (baseText.slice(d.utf16_start, d.utf16_end) === target) {
        nextActive.add(d.id);
      }
    }
    pushEditSnapshot(nextDets, nextActive, null);
    setManualPhrase('');
    showToast('동일한 값 전체에 마스킹을 적용했습니다.');
  };

  const setAllDetectionsActive = (makeActive) => {
    const next = makeActive ? new Set(detections.map((d) => d.id)) : new Set();
    pushEditSnapshot(detections, next, null);
  };

  // Apply or save Masking Recipe (Section 14)
  const handleSelectRecipe = (recId, confirmed = false) => {
    const rec = recipes.find(recipe => recipe.id === recId);
    if (!rec) { setSelectedRecipeId(recId); return; }
    const stored = rec.verify_conditions || {};
    const switchesToTable = stored.kind !== 'policy_collection' && centerViewMode !== 'table' &&
      ['csv', 'tsv'].includes(rec.input_format);
    if (switchesToTable && !confirmed && (inputText || apiResult)) {
      confirmTableSwitch(() => handleSelectRecipe(recId, true));
      return;
    }
    if (switchesToTable) switchToEmptyTable();
    setSelectedRecipeId(recId);
    if (Array.isArray(rec.preset_ids)) setSelectedPresetIds(rec.preset_ids);
    setSelectedPolicyIds(stored.policy_ids || (rec.policy_id ? [rec.policy_id] : []));
    setHumanReviewed(false);
    if (stored.kind === 'policy_collection') {
      showToast(`정책 모음 '${rec.title}'을 작업에 적용했습니다.`);
      setActiveTab('workspace');
      return;
    }
    setRestoredTablePlan({ ...stored, column_operators: rec.column_operators, drop_columns: rec.drop_columns });
    if (['csv', 'tsv', 'txt'].includes(rec.output_format)) setTableFormat(rec.output_format);
    if (rec.processing_mode) setDetectionMode(rec.processing_mode);
    if (typeof rec.sensitivity === 'number') setSensitivity(rec.sensitivity);
    if (rec.default_operator) setOperator(rec.default_operator);
    if (rec.category_operators) setCategoryOperators(rec.category_operators);
    showToast(`작업 템플릿 '${rec.title}'을 작업에 적용했습니다.`);
    setActiveTab('workspace');
  };

  function openLibraryEditor(kind, recipe) {
    setRunError('');
    setRecipeDraft(recipe ? {
      ...recipe,
      kind,
      policy_ids: recipe.verify_conditions?.policy_ids || (recipe.policy_id ? [recipe.policy_id] : []),
    } : {
      title: '', description: '', kind, preset_ids: selectedPresetIds, policy_ids: selectedPolicyIds,
    });
    setRecipeModalOpen(true);
  }

  function toggleLibraryPolicy(field, id) {
    setRecipeDraft(draft => {
      const ids = draft[field] || (field === 'preset_ids' ? selectedPresetIds : selectedPolicyIds);
      return { ...draft, [field]: ids.includes(id) ? ids.filter(value => value !== id) : [...ids, id] };
    });
  }

  const handleSaveRecipe = async () => {
    if (!recipeDraft.title.trim()) {
      setRunError('저장할 이름을 입력해 주세요.');
      return;
    }
    setRunError('');
    const kind = recipeDraft.kind || 'work_template';
    const collection = kind === 'policy_collection';
    const policyIds = recipeDraft.policy_ids || selectedPolicyIds;
    const { table_columns: previousColumns, ...previousConditions } = recipeDraft.verify_conditions || {};
    const settings = {
      title: recipeDraft.title.trim(),
      description: recipeDraft.description.trim(),
      policy_id: policyIds[0] || '',
      preset_ids: recipeDraft.preset_ids || selectedPresetIds,
      input_format: collection ? 'auto' : recipeDraft.input_format || (centerViewMode === 'table' ? 'csv' : 'auto'),
      output_format: collection ? 'same' : recipeDraft.output_format || (centerViewMode === 'table' ? tableFormat : 'same'),
      verify_conditions: {
        ...previousConditions, block_on_residual: true, kind, policy_ids: policyIds,
        ...(!collection && { table_columns: recipeDraft.table_columns || previousColumns || [] }),
      },
      processing_mode: recipeDraft.processing_mode || detectionMode,
      sensitivity: recipeDraft.sensitivity ?? sensitivity,
      default_operator: recipeDraft.default_operator || operator,
    };
    try {
      const saved = recipeDraft.id
        ? await maskingPolicyApi.updateMaskingRecipe(recipeDraft.id, settings)
        : await maskingPolicyApi.createMaskingRecipe({
          ...settings, category_operators: categoryOperators,
          column_operators: recipeDraft.column_operators || {},
          drop_columns: recipeDraft.drop_columns || [],
          pseudonym_scope: 'document',
        });
      await loadMetadata();
      setSelectedRecipeId(saved.id);
      setRecipeDetailId(saved.id);
      setRecipeModalOpen(false);
      showToast(`'${saved.title}'을 저장했습니다.`);
    } catch (err) {
      setRunError(err.message || '설정을 저장하지 못했습니다.');
    }
  };

  // Recompute masked output string from active spans (unless user edited output text directly)
  const renderOptions = useMemo(() => ({
    operator, custom_char: customChar, custom_label: customLabel,
    date_granularity: dateGranularity, category_operators: categoryOperators,
  }), [operator, customChar, customLabel, dateGranularity, categoryOperators]);
  const renderKey = JSON.stringify(renderOptions);
  useEffect(() => { if (busy) log('info', '텍스트 마스킹을 시작했습니다.'); }, [busy, log]);
  useEffect(() => { if (runError) log('error', runError, 'text-masking-error'); }, [runError, log]);
  useEffect(() => {
    if (isStaleSinceRun) log('warning', '원본 또는 탐지 설정이 변경되었습니다. 다시 실행하고 검토해 주세요.');
  }, [isStaleSinceRun, log]);
  useEffect(() => {
    if (!apiResult) return;
    if (apiResult.tableResult) {
      const table = apiResult.tableResult;
      log('success', `표 마스킹 완료 · ${table.rows_processed}행 · ${table.masked_cell_count}개 셀 치환`);
    } else {
      log(apiResult.status === 'completed' ? 'success' : 'warning',
        apiResult.status === 'completed' ? '텍스트 탐지를 완료했습니다.' : '텍스트 부분 탐지를 완료했습니다.');
    }
    apiResult.warnings?.forEach(warning => log('warning', WARNING_LABELS[warning] || warning, 'masking-warnings-alert'));
  }, [apiResult, log]);

  const operatorsChanged = apiResult?.analysis && !apiResult.tableResult &&
    Object.keys(renderOptions).some(name => JSON.stringify(renderOptions[name]) !== JSON.stringify(apiResult.analysis[name]));
  const needsTransform = Boolean(operatorsChanged && apiResult?.review_receipt && detections.some(hit => !hit.mandatory));
  const transformReady = !needsTransform || (operatorPreview?.analysis === apiResult && operatorPreview?.spans === detections &&
    operatorPreview?.key === renderKey);
  useEffect(() => {
    if (!needsTransform) return;
    let current = true;
    const timer = setTimeout(async () => {
      try {
        const spans = detections.filter(hit => !hit.mandatory).map(({ id, category, utf16_start, utf16_end }) =>
          ({ id, category, utf16_start, utf16_end }));
        const values = await textMaskingApi.transformText({
          analysis: apiResult.analysis, review_receipt: apiResult.review_receipt, spans, ...renderOptions,
        });
        if (current) setOperatorPreview({ analysis: apiResult, spans: detections, key: renderKey, values });
      } catch (error) {
        if (current) setRunError(error.message || '변환 결과를 갱신할 수 없습니다.');
      }
    }, 180);
    return () => { current = false; clearTimeout(timer); };
  }, [needsTransform, apiResult, detections, renderKey, renderOptions]);
  const displayedDetections = useMemo(() => {
    if (!needsTransform || !transformReady) return detections;
    return detections.map(hit => Object.hasOwn(operatorPreview.values, hit.id) ?
      { ...hit, replacement: operatorPreview.values[hit.id], applied_operator: undefined } : hit);
  }, [needsTransform, transformReady, detections, operatorPreview]);
  const maskingEdits = useMemo(() => (
    collectMaskingEdits(analyzedText, displayedDetections, activeIdSet, operator, {
      customChar,
      customLabel,
      categoryOperators,
    })
  ), [analyzedText, displayedDetections, activeIdSet, operator, customChar, customLabel, categoryOperators]);

  const computedMaskedText = apiResult ? applyMaskingEdits(analyzedText, maskingEdits) : '';
  const finalMaskedOutput = directEditedText !== null ? directEditedText : computedMaskedText;
  const readOnlyResult = Boolean(apiResult?.tableResult || detections.some((d) => d.mandatory));
  useEffect(() => {
    if (!transformReady && !runError) log('info', '변환 결과를 갱신하고 있습니다.');
  }, [transformReady, runError, log]);
  const canExport = Boolean(apiResult?.review_receipt && humanReviewed && transformReady && finalMaskedOutput && !isStaleSinceRun);
  useEffect(() => () => { exportEpoch.current++; }, [apiResult, finalMaskedOutput, canExport]);
  const highlightFragments = useMemo(
    () => buildHighlightFragments(analyzedText, displayedDetections, activeIdSet),
    [analyzedText, displayedDetections, activeIdSet]
  );

  // Category counts & restricted mandatory categories (where partial_mask is prohibited)
  const categoryStats = useMemo(() => {
    const counts = {};
    const restricted = new Set();
    for (const d of detections) {
      counts[d.category] = (counts[d.category] || 0) + 1;
      if (d.forbid_partial_or_reversible) restricted.add(d.category);
    }
    return { counts, restricted };
  }, [detections]);

  const origSearchMatchCount = useMemo(() => {
    const q = origSearch.trim();
    if (!q || !inputText) return 0;
    return inputText.toLowerCase().split(q.toLowerCase()).length - 1;
  }, [origSearch, inputText]);

  const pSearch = policySearch.trim().toLowerCase();
  const businessPresets = useMemo(
    () =>
      (catalog.presets || []).filter(
        (p) =>
          p.group === 'business' &&
          (!pSearch || p.title.toLowerCase().includes(pSearch) || p.description.toLowerCase().includes(pSearch))
      ),
    [catalog.presets, pSearch]
  );
  const semiPresets = useMemo(
    () =>
      (catalog.presets || []).filter(
        (p) =>
          p.group === 'semiconductor' &&
          (!pSearch || p.title.toLowerCase().includes(pSearch) || p.description.toLowerCase().includes(pSearch))
      ),
    [catalog.presets, pSearch]
  );
  const visibleSavedPolicies = useMemo(
    () =>
      savedPolicies.filter(
        (p) => p.enabled !== false && (!pSearch || p.title.toLowerCase().includes(pSearch))
      ),
    [savedPolicies, pSearch]
  );

  const clearResult = () => {
    exportEpoch.current++;
    analysisEpoch.current++;
    setBusy(false);
    setApiResult(null);
    setAnalyzedText('');
    setDetections([]);
    setActiveIdSet(new Set());
    setDirectEditedText(null);
    setOperatorPreview(null);
    setHumanReviewed(false);
    setHistoryStack([]);
    setHistoryIndex(-1);
    setRunError('');
  };

  function confirmTableSwitch(onConfirm) {
    setConfirmation({
      title: '표 모드로 전환할까요?',
      message: '현재 원본과 결과를 초기화하고 빈 표를 엽니다.',
      confirmLabel: '초기화하고 전환',
      onConfirm,
    });
  }

  function switchToEmptyTable() {
    clearWorkspace();
    setCenterViewMode('table');
  }

  const openTable = () => {
    if (centerViewMode === 'table') return;
    if (inputText || apiResult) confirmTableSwitch(switchToEmptyTable);
    else switchToEmptyTable();
  };

  const resetWorkspace = () => setConfirmation({
    title: '전체 초기화할까요?',
    message: '현재 원본과 마스킹 결과, 편집 내역을 모두 지웁니다.',
    confirmLabel: '전체 초기화',
    onConfirm: () => {
      clearWorkspace();
      log('info', '원본과 마스킹 결과를 초기화했습니다.');
    },
  });

  function clearWorkspace() {
    fileReadEpoch.current++;
    if (fileInputRef.current) fileInputRef.current.value = '';
    setRestoredTablePlan(null);
    setResetKey(key => key + 1);
    setInputText('');
    setTableDelimiter(null);
    setOrigSearch('');
    setSelectedOrigText('');
    setManualPhrase('');
    setFocusedDetId('');
    setCategoryFilter('all');
    setDetectionSearch('');
    clearResult();
  }

  const handleExport = async (download) => {
    if (!canExport || exporting) return;
    const epoch = exportEpoch.current;
    setExporting(true);
    setRunError('');
    try {
      const result = await textMaskingApi.exportText({
        analysis: apiResult.analysis,
        review_receipt: apiResult.review_receipt,
        checked: true,
        ...(apiResult.tableResult && { table_format: tableFormat }),
        ...(directEditedText === null ? { edits: maskingEdits } : { edited_text: directEditedText }),
      });
      if (epoch !== exportEpoch.current) return;
      if (!download) {
        await navigator.clipboard.writeText(result.masked_text);
        log('success', '검토한 마스킹 결과를 복사했습니다.');
        return;
      }
      const ext = apiResult.tableResult ? tableFormat : 'txt';
      const url = URL.createObjectURL(new Blob([result.masked_text], { type: 'text/plain;charset=utf-8' }));
      const link = document.createElement('a');
      link.href = url;
      link.download = `masked-output.${ext}`;
      link.click();
      log('success', '검토한 파일 다운로드를 시작했습니다.');
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setHumanReviewed(false);
      setRunError(err.message || '검토한 결과를 저장할 수 없습니다.');
    } finally {
      setExporting(false);
    }
  };

  const handleSendToFeedback = (det, fbType) => {
    const rawTok = analyzedText ? analyzedText.slice(det.utf16_start, det.utf16_end) : '';
    setFeedbackDraft({
      feedback_type: fbType,
      category: det.category,
      related_rule_id: det.rule_id || (det.rule_ids && det.rule_ids[0]) || '',
      ephemeral_token: rawTok,
    });
    setActiveTab('learning');
  };

  return (
    <ToolLayout toolId={TOOL_ID} superWide>
      <div className="tm-shell" data-testid="text-masking-shell">
        {/* Top Navigation Subbar */}
        <header className="tm-topbar sm-control-card tm-common-toolbar" hidden={activeTab !== 'workspace'}>
          <div className="sm-control-actions">
                    <select
                      aria-label="샘플 불러오기"
                      data-testid="sample-select"
                      className="tb-btn"
                      value=""
                      onChange={(e) => {
                        const found = SYNTHETIC_TEXT_SAMPLES.find((s) => s.id === e.target.value);
                        if (found) handleLoadSample(found);
                      }}
                    >
                      <option value="">샘플 불러오기</option>
                      {SYNTHETIC_TEXT_SAMPLES.filter(sample => Boolean(sample.isTable) === (centerViewMode === 'table')).map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.label}
                        </option>
                      ))}
                    </select>

                    <div className="tm-pill-tabs compact">
                      <button
                        type="button"
                        data-testid="center-mode-text"
                        className={`tm-pill-tab ${centerViewMode === 'text' ? 'active' : ''}`}
                        onClick={() => { if (centerViewMode === 'table') clearResult(); setCenterViewMode('text'); }}
                      >
                        텍스트
                      </button>
                      <button
                        type="button"
                        data-testid="center-mode-table"
                        className={`tm-pill-tab ${centerViewMode === 'table' ? 'active' : ''}`}
                        onClick={openTable}
                      >
                        표(CSV/TSV)
                      </button>
                    </div>
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".txt,.log,.csv,.tsv,.json,.jsonl,.md,.py,.js,.ts,.yaml,.yml,.env,.sql"
                      hidden
                      onChange={handleLoadLocalFile}
                    />
                    <button
                      type="button"
                      className="tb-btn"
                      data-testid="load-file-btn"
                      onClick={() => fileInputRef.current?.click()}
                    >
                      파일 열기
                    </button>
                    {centerViewMode === 'text' && (
                    <button
                      type="button"
                      className="tb-btn"
                      data-testid="clear-input-btn"
                      onClick={resetWorkspace}
                    >
                      전체 삭제
                    </button>
                    )}
                    <label><input type="checkbox" checked={syncScroll} onChange={event => setSyncScroll(event.target.checked)} /> 스크롤 동기화</label>
                    <label><input type="checkbox" checked={wrapLines} onChange={event => setWrapLines(event.target.checked)} /> 줄바꿈</label>
          </div>
          <div className="tm-topbar-right">
            <select
              aria-label="Masking Recipe 불러오기"
              data-testid="recipe-select"
              className="tb-btn tm-recipe-select"
              value={selectedRecipeId}
              onChange={(e) => handleSelectRecipe(e.target.value)}
            >
              <option value="">모음 또는 템플릿 선택 ({recipes.length})</option>
              {recipes.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.title}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="tb-btn"
              data-testid="open-save-recipe-btn"
              onClick={() => {
                setRecipeDraft({
                  title: '',
                  description: '',
                  input_format: centerViewMode === 'table' ? 'csv' : 'auto',
                  drop_columns: [],
                  column_operators: {},
                });
                setRecipeModalOpen(true);
              }}
            >
              템플릿 저장
            </button>
            <button
              type="button"
              className="tb-btn"
              data-testid="open-guide-modal-btn"
              onClick={() => guideRef.current.showModal()}
            >
              가이드
            </button>
          </div>
        </header>

        {toastMsg && (
          <div className="tm-toast" role="status" data-testid="tm-toast">
            {toastMsg}
          </div>
        )}

        {/* TAB 1: WORKSPACE (Collapsible Left Policy Panel + Center Original + Right Direct Result Editor) */}
        <div className="tm-workspace-slot" hidden={activeTab !== "workspace"}>
          <div className={`tm-workspace sm-card-layout ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
            {/* Left Collapsible Sidebar */}
            <MaskingSidebar toggleTestId="toggle-sidebar-btn" collapsed={sidebarCollapsed} onToggle={() => setSidebarCollapsed(value => !value)} footer={<>

                {!sidebarCollapsed && detections.some(hit => hit.source === 'manual') && <label className="tm-inline-check">
                  <input type="checkbox" checked={keepManualSpans} onChange={event => setKeepManualSpans(event.target.checked)} />
                  재탐지 시 직접 추가한 범위 유지
                </label>}
                {centerViewMode === 'table' ? <div ref={setTableRunContainer} /> : <button
                  type="button"
                  className="tb-btn tb-btn-primary tm-run-cta"
                  data-testid="run-text-masking-btn"
                  disabled={busy || !inputText.trim() || (automatic && !catalog.presets.length)}
                  onClick={executeMasking}
                >
                  {busy ? '마스킹 분석 중…' : '마스킹 실행'}
                </button>}
            </>}>
                  {/* Policy Search */}
                  <input
                    className="tm-search-input"
                    data-testid="sidebar-policy-search"
                    placeholder="정책·프리셋 검색…"
                    value={policySearch}
                    onChange={(e) => setPolicySearch(e.target.value)}
                  />
                  <PolicySelection automatic={automatic} matchedGroups={detectedGroups} scanned={Boolean(apiResult && !isStaleSinceRun)}
                    search={policySearch} options={groupPolicies}
                    selected={chosenPolicyOptions} onSelect={selectPolicyGroup} onAutomatic={enabled => {
                      setAutomatic(enabled);
                      if (enabled) { setEnableDefaultPii(true); setIncludeUserDefaults(true); }
                    }}>
                  <div className="tm-row-between">
                    <button type="button" className="tm-text-btn" onClick={() => {
                      const saved = [...new Set([...selectedPolicyIds, ...visibleSavedPolicies.map(policy => policy.id)])];
                      if (saved.length > 30) {
                        setRunError('개인 정책은 최대 30개까지 선택할 수 있습니다.');
                        return;
                      }
                      setSelectedPolicyIds(saved);
                      setSelectedPresetIds([...new Set([...selectedPresetIds,
                        ...businessPresets.map(policy => policy.id), ...semiPresets.map(policy => policy.id)])]);
                      setIncludeUserDefaults(true);
                      setEnableDefaultPii(true);
                      setDisabledOptionalPii([]);
                    }}>전체 선택</button>
                    <button type="button" className="tm-text-btn" onClick={() => {
                      setSelectedPresetIds([]);
                      setSelectedPolicyIds([]);
                      setIncludeUserDefaults(false);
                      setEnableDefaultPii(false);
                    }}>전체 해제</button>
                    <span>{selectedPresetIds.length + selectedPolicyIds.length}개 선택</span>
                  </div>

                  {/* 1) Default PII */}
                  <div className="tm-side-section">
                    <div className="tm-row-between">
                      <label className="tm-inline-check">
                        <input
                          type="checkbox"
                          data-testid="enable-default-pii-checkbox"
                          checked={enableDefaultPii}
                          onChange={(e) => { setAutomatic(false); setEnableDefaultPii(e.target.checked); }}
                        />
                        <strong>기본 보안 정책</strong>
                      </label>
                      <button
                        type="button"
                        className="tm-text-btn"
                        onClick={() => setPiiDetailOpen((v) => !v)}
                      >
                        {piiDetailOpen ? '접기' : '세부'}
                      </button>
                    </div>
                    {piiDetailOpen && (
                      <div className="tm-pii-detail-list">
                        {(catalog.default_pii_catalog || []).map((item) => {
                          const isChecked = item.mandatory || !disabledOptionalPii.includes(item.id);
                          return (
                            <label key={item.id} className="tm-mini-check">
                              <input
                                type="checkbox"
                                checked={isChecked}
                                disabled={item.mandatory}
                                onChange={(e) => {
                                  if (item.mandatory) return;
                                  setDisabledOptionalPii((prev) =>
                                    e.target.checked ? prev.filter((x) => x !== item.id) : [...prev, item.id]
                                  );
                                }}
                              />
                              <span>
                                {item.mandatory ? '🔒 ' : ''}
                                {item.title}
                              </span>
                            </label>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {/* 2) Business Presets */}
                  <div className="tm-side-section">
                    <div className="tm-row-between">
                      <strong>업무 프리셋 ({businessPresets.length})</strong>
                      <button
                        type="button"
                        className="tm-text-btn"
                        onClick={() =>
                          setSelectedPresetIds((prev) => {
                            const bIds = businessPresets.map((p) => p.id);
                            const allSelected = bIds.every((id) => prev.includes(id));
                            return allSelected
                              ? prev.filter((id) => !bIds.includes(id))
                              : Array.from(new Set([...prev, ...bIds]));
                          })
                        }
                      >
                        전체전환
                      </button>
                    </div>
                    <div className="tm-side-checklist">
                      {businessPresets.map((p) => (
                        <label key={p.id} className="sm-policy-row" title={p.description}>
                          <input
                            type="checkbox"
                            data-testid={`preset-checkbox-${p.id}`}
                            checked={selectedPresetIds.includes(p.id)}
                            onChange={() =>
                              setSelectedPresetIds((prev) =>
                                prev.includes(p.id) ? prev.filter((x) => x !== p.id) : [...prev, p.id]
                              )
                            }
                          />
                          <span className="sm-policy-name">{p.title}</span><PolicyDetails policy={p} />
                        </label>
                      ))}
                    </div>
                  </div>

                  {/* 3) Semiconductor Presets */}
                  <div className="tm-side-section">
                    <div className="tm-row-between">
                      <strong>반도체 프리셋 ({semiPresets.length})</strong>
                      <button
                        type="button"
                        className="tm-text-btn"
                        data-testid="select-all-semi-presets-btn"
                        onClick={() =>
                          setSelectedPresetIds((prev) => {
                            const sIds = semiPresets.map((p) => p.id);
                            const allSelected = sIds.every((id) => prev.includes(id));
                            return allSelected
                              ? prev.filter((id) => !sIds.includes(id))
                              : Array.from(new Set([...prev, ...sIds]));
                          })
                        }
                      >
                        전체전환
                      </button>
                    </div>
                    <div className="tm-side-checklist">
                      {semiPresets.map((p) => (
                        <label key={p.id} className="sm-policy-row" title={p.description}>
                          <input
                            type="checkbox"
                            data-testid={`preset-checkbox-${p.id}`}
                            checked={selectedPresetIds.includes(p.id)}
                            onChange={() =>
                              setSelectedPresetIds((prev) =>
                                prev.includes(p.id) ? prev.filter((x) => x !== p.id) : [...prev, p.id]
                              )
                            }
                          />
                          <span className="sm-policy-name">{p.title}</span><PolicyDetails policy={p} />
                        </label>
                      ))}
                    </div>
                  </div>

                  {/* 4) Personal & Corporate Policies */}
                  <div className="tm-side-section">
                    <div className="tm-row-between">
                      <strong>저장된 정책 ({visibleSavedPolicies.length})</strong>
                      <button
                        type="button"
                        className="tm-text-btn"
                        onClick={() => setQuickRuleBuilderOpen(true)}
                      >
                        + 빠른 규칙
                      </button>
                    </div>
                    <label className="tm-mini-check">
                      <input
                        type="checkbox"
                        checked={includeUserDefaults}
                        onChange={(e) => { setAutomatic(false); setIncludeUserDefaults(e.target.checked); }}
                      />
                      <span>내 기본 정책 자동 적용</span>
                    </label>
                    {corporatePolicies.filter((c) => c.enabled).map((cp) => (
                      <div key={cp.id} className="sm-policy-row">
                        <input type="checkbox" checked disabled aria-label="전사 필수" /><span className="sm-policy-name">{cp.title}</span> <PolicyDetails policy={cp} catalog={catalog} mandatory />
                      </div>
                    ))}
                    <div className="tm-side-checklist" data-testid="sidebar-saved-policies">
                      {visibleSavedPolicies.map((sp) => (
                        <label key={sp.id} className="sm-policy-row">
                          <input
                            type="checkbox"
                            data-testid={`saved-policy-checkbox-${sp.id}`}
                            checked={selectedPolicyIds.includes(sp.id)}
                            onChange={() =>
                              setSelectedPolicyIds((prev) =>
                                prev.includes(sp.id) ? prev.filter((x) => x !== sp.id) : [...prev, sp.id]
                              )
                            }
                          />
                          <span>
                            {sp.title} (v{sp.version})
                          </span><PolicyDetails policy={sp} catalog={catalog} />
                        </label>
                      ))}
                    </div>
                  </div>

                  </PolicySelection>

                  {/* 5) Detection Mode & Honest Engine Status */}
                  <div className="tm-side-section">
                    <strong>탐지 방식</strong>
                    <div className="tm-mode-stack">
                      {[
                        { id: 'fast', title: '빠른 탐지', sub: '규칙 · 사전 · 문맥' },
                        { id: 'balanced', title: '균형 탐지', sub: '표 스키마 · 구조 분석' },
                        {
                          id: 'ai_precision',
                          title: 'AI 정밀 탐지',
                          sub: capabilities.semantic_llm_ready ? 'Semantic LLM 연결됨' : 'LLM 미연결 (결정론 폴백)',
                        },
                      ].map((m) => (
                        <button
                          key={m.id}
                          type="button"
                          data-testid={`mode-btn-${m.id}`}
                          className={`tm-mode-btn ${detectionMode === m.id ? 'active' : ''}`}
                          onClick={() => {
                            setDetectionMode(m.id);
                            setHumanReviewed(false);
                          }}
                        >
                          <span>{m.title}</span>
                          <small>{m.sub}</small>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* 6) Sensitivity Threshold Slider (Explicitly NOT accuracy probability) */}
                  <div className="tm-side-section">
                    <div className="tm-row-between">
                      <strong title="실제 탐지 확률이 아닌 비필수 후보 필터 기준값입니다. 필수 규칙은 낮춰도 비활성화되지 않습니다.">
                        탐지 민감도
                      </strong>
                      <span className="tb-badge" data-testid="sensitivity-value-badge">
                        기준 {sensitivity}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      step={5}
                      data-testid="sensitivity-slider"
                      value={sensitivity}
                      onChange={(e) => {
                        setSensitivity(Number(e.target.value));
                        setHumanReviewed(false);
                      }}
                    />
                    <div className="tm-muted-xs">필수 보호 규칙은 민감도와 무관하게 상시 적용됩니다.</div>
                  </div>


            </MaskingSidebar>

            {/* Center + Right Split Workspace */}
            <div className="tm-workarea tm-workarea-with-log">
              {centerViewMode === 'table' ? (
                  <TabularMaskingPane
                    key={resetKey}
                    rawText={inputText}
                    restoredPlan={restoredTablePlan}
                    optionsContainer={tableOptions}
                    runContainer={tableRunContainer}
                    onReset={resetWorkspace}
                    onLog={log}
                    inputDelimiter={tableDelimiter}
                    tableResult={isStaleSinceRun ? null : apiResult?.tableResult}
                    onEditText={(text, delimiter) => {
                      setInputText(text);
                      setTableDelimiter(delimiter);
                      clearResult();
                    }}
                    onPlanEdited={clearResult}
                    wrapLines={wrapLines}
                    syncScroll={syncScroll}
                    includeUserDefaults={includeUserDefaults}
                    presetIds={effectivePresetIds}
                    policyIds={tableAnalysis.policy_ids}
                    defaultOperator={operator}
                    sensitivity={sensitivity}
                    onApplyMaskedCsv={(tableRes, analysis) => {
                      setAnalyzedText(inputText);
                      setApiResult({
                        status: 'completed',
                        requires_review: true,
                        warnings: [],
                        elapsed_ms: 0,
                        verification: tableRes.verification,
                        review_receipt: tableRes.review_receipt,
                        tableResult: tableRes,
                        tableExtension: tableRes.delimiter === '\t' ? 'tsv' : 'csv',
                        analysis,
                      });
                      setDetections([]);
                      setActiveIdSet(new Set());
                      setDirectEditedText(tableRes.masked_text);
                      setTableFormat(tableRes.delimiter === '\t' ? 'tsv' : 'csv');
                      setHistoryStack([
                        { detections: [], activeIds: [], directEditedText: tableRes.masked_text },
                      ]);
                      setHistoryIndex(0);
                    }}
                    onSaveTableRecipe={(tblDraft) => {
                      setRecipeDraft((prev) => ({
                        ...prev,
                        ...tblDraft,
                      }));
                      setRecipeModalOpen(true);
                    }}
                  />
              ) : (
            <div className={'tm-split-panes sm-comparison' + (wrapLines ? '' : ' tm-no-wrap')}>
              {/* CENTER PANE: Original Editor / Table Mode */}
              <section className="tm-editor-pane" aria-label="원본 텍스트 편집기">
                <div className="tm-pane-toolbar">
                  <div className="tm-badge-row">
                    <strong>원본</strong>
                    <span className="tm-muted-sm" data-testid="input-char-count">
                      {inputCodePointLen.toLocaleString()}자
                    </span>
                  </div>

                  <div className="tm-badge-row">
                    <input
                      className="tm-inline-search"
                      data-testid="orig-search-input"
                      placeholder="원본 검색…"
                      value={origSearch}
                      onChange={(e) => setOrigSearch(e.target.value)}
                    />
                    {origSearch && <span className="tb-badge">{origSearchMatchCount}건</span>}

                  </div>
                </div>

                {selectedOrigText && centerViewMode === 'text' && (
                  <div className="tm-selection-bar" data-testid="orig-selection-bar">
                    <span className="tm-muted-sm">
                      선택 구간: <code>{selectedOrigText.slice(0, 32)}</code>
                    </span>
                    <div className="tm-badge-row">
                      <button
                        type="button"
                        className="tb-btn"
                        data-testid="mask-selected-all-btn"
                        onClick={() => {
                          addAllOccurrencesOfPhrase(selectedOrigText, manualCategory);
                          setSelectedOrigText('');
                        }}
                      >
                        동일 값 전체 마스킹
                      </button>
                      <button
                        type="button"
                        className="tb-btn"
                        onClick={() => setQuickRuleBuilderOpen(true)}
                      >
                        규칙 생성
                      </button>
                      <button
                        type="button"
                        className="tb-btn"
                        onClick={() => {
                          setFeedbackDraft({
                            feedback_type: 'false_negative',
                            category: 'custom_sensitive',
                            ephemeral_token: selectedOrigText,
                          });
                          setActiveTab('learning');
                        }}
                      >
                        누락 피드백
                      </button>
                    </div>
                  </div>
                )}

                  <textarea
                    ref={origScrollRef}
                    aria-label="마스킹할 원본 텍스트"
                    data-testid="text-masking-input"
                    wrap={wrapLines ? 'soft' : 'off'}
                    className="tm-main-textarea"
                    value={inputText}
                    onChange={event => setInputText(event.target.value)}
                    onScroll={(e) => handleSyncScroll(e.currentTarget, resScrollRef.current)}
                    onSelect={(e) => {
                      const el = e.currentTarget;
                      const sel = el.value.slice(el.selectionStart, el.selectionEnd).trim();
                      setSelectedOrigText(sel.length >= 2 && sel.length <= 120 ? sel : '');
                    }}
                    placeholder="비식별화할 텍스트, 로그, JSON, 마크다운 또는 CSV를 붙여넣거나 파일을 불러오세요."
                  />
              </section>

              <ComparisonDivider />

              {/* RIGHT PANE: Unified Interactive Highlight Review & Direct Result Editor */}
              <section className="tm-editor-pane tm-result-pane" aria-label="마스킹 결과 직접 편집기">
                <div className="tm-pane-toolbar">
                  <div className="tm-badge-row">
                    <strong>마스킹 결과</strong>
                    {apiResult && (
                      <span
                        className={`tb-badge ${apiResult.status === 'completed' ? 'ok' : 'warn'}`}
                        data-testid="masking-result-status"
                      >
                        {apiResult.status === 'completed' ? '탐지 완료' : '부분 탐지'} · 활성 {activeIdSet.size}/{detections.length}
                      </span>
                    )}
                  </div>

                </div>

                {/* Main Right Surface: Interactive Highlight Review OR Direct Editable Output */}
                {!apiResult && directEditedText === null ? (
                  <div className="tm-empty-result">
                    결과 없음
                  </div>
                ) : rightViewMode === 'highlight' && directEditedText === null ? (
                  <div
                    ref={resScrollRef}
                    className="tm-highlight-editor"
                    data-testid="highlight-preview-box"
                    onScroll={(e) => handleSyncScroll(e.currentTarget, origScrollRef.current)}
                  >
                    {highlightFragments.map((frag) => {
                      if (frag.type === 'plain') {
                        return <React.Fragment key={frag.key}>{frag.text}</React.Fragment>;
                      }
                      const det = frag.detection;
                      const catMatch = categoryFilter === 'all' || det.category === categoryFilter;
                      const searchQ = detectionSearch.trim().toLowerCase();
                      const searchMatch =
                        !searchQ ||
                        frag.text.toLowerCase().includes(searchQ) ||
                        frag.maskedText.toLowerCase().includes(searchQ) ||
                        det.category.toLowerCase().includes(searchQ);
                      const dimmed = !catMatch || !searchMatch;
                      const catLabel = CATEGORY_KO_NAMES[det.category] || det.category;
                      const groups = hitGroups(det);

                      return (
                        <span key={frag.key} className={`tm-hit-wrap ${dimmed ? 'dimmed' : ''}`}>
                          <span
                            role="button"
                            tabIndex={0}
                            data-testid={`hit-span-${det.id}`}
                            className={`tm-hit-token ${frag.isActive ? 'masked' : 'unmasked'} ${
                              det.mandatory ? 'mandatory' : ''
                            }`}
                            title={[frag.isActive ? (frag.maskedText || '삭제됨') : catLabel, ...groups].join(' · ')}
                            aria-label={catLabel + (frag.isActive ? ' 마스킹됨' : ' 마스킹 해제됨')}
                            onClick={() => setFocusedDetId(det.id)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === ' ') {
                                e.preventDefault();
                                setFocusedDetId(det.id);
                              }
                            }}
                          >
                            {frag.isActive ? frag.text.split(/(\r\n|\r|\n)/).map((line, index) =>
                              index % 2 ? line : <span key={index} className="tm-hit-fixed"
                                style={{ '--mask-columns': Array.from(line).reduce((width, character) =>
                                  width + (/[^\u0000-\u00ff]/u.test(character) ? 2 : 1), 0) }}>
                                {index === 0 ? frag.maskedText || ' ' : ' '}
                              </span>) : frag.text}
                          </span>
                          {focusedDetId === det.id && (
                            <span ref={popoverRef} role="group" aria-label="영역 작업" className="tm-hit-popover" data-testid={`hit-actions-${det.id}`}>
                              {!!groups.length && <small className="sm-hit-policy-groups">탐지 정책 그룹 · {groups.join(', ')}</small>}
                              <button type="button" disabled={det.mandatory}
                                onClick={() => toggleSingleDetection(det.id)}>
                                {frag.isActive ? '이 항목 해제' : '이 항목 적용'}
                              </button>
                              <button type="button" onClick={() => {
                                addAllOccurrencesOfPhrase(frag.text, det.category);
                                setFocusedDetId('');
                              }}>동일값 전체 적용</button>
                              <button type="button" disabled={det.mandatory}
                                onClick={() => { clearSameValueDetections(frag.text); setFocusedDetId(''); }}>
                                동일값 전체 해제
                              </button>
                              <button
                                type="button"
                                onClick={() => handleSendToFeedback(det, 'false_positive')}
                              >
                                오탐 신고
                              </button>
                              <button type="button" onClick={() => setFocusedDetId('')}>닫기</button>
                            </span>
                          )}
                        </span>
                      );
                    })}
                  </div>
                ) : (
                  <textarea
                    ref={resScrollRef}
                    aria-label="마스킹된 결과 직접 편집기"
                    data-testid="text-masking-output"
                    wrap={wrapLines ? 'soft' : 'off'}
                    className="tm-main-textarea tm-output-textarea"
                    value={finalMaskedOutput}
                    readOnly={readOnlyResult}
                    title={readOnlyResult ? '필수 영역은 하이라이트에서, 표는 원본 표에서 편집해 주세요.' : undefined}
                    onScroll={(e) => handleSyncScroll(e.currentTarget, origScrollRef.current)}
                    onChange={(e) => {
                      pushEditSnapshot(detections, activeIdSet, e.target.value);
                    }}
                  />
                )}

              </section>
            </div>
              )}
              <aside className="tm-output-options" aria-label="결과 옵션">
                <h3 className="tm-options-title">결과 옵션</h3>
                <div className="tm-options-content">
                  {centerViewMode === 'table' ? <>
                    <label className="tm-option-field">기본 변환
                      <select aria-label="표 기본 변환" value={operator} onChange={event => setOperator(event.target.value)}>
                        {ALL_OPERATORS.filter(item => item.id !== 'column_drop').map(item =>
                          <option key={item.id} value={item.id}>{item.label}</option>)}
                      </select>
                    </label>
                    <div ref={setTableOptions} />
                  </> : <>
                    <div className="tm-pill-tabs compact">
                      <button
                        type="button"
                        data-testid="right-mode-highlight"
                        className={`tm-pill-tab ${rightViewMode === 'highlight' ? 'active' : ''}`}
                        onClick={() => setRightViewMode('highlight')}
                      >
                        하이라이트
                      </button>
                      <button
                        type="button"
                        data-testid="right-mode-direct"
                        className={`tm-pill-tab ${rightViewMode === 'direct_edit' ? 'active' : ''}`}
                        onClick={() => setRightViewMode('direct_edit')}
                      >
                        직접 편집
                      </button>
                    </div>
                  <div className="tm-badge-row">
                    <button
                      type="button"
                      className="tb-btn"
                      data-testid="undo-masking-btn"
                      disabled={historyIndex <= 0}
                      onClick={handleUndo}
                      title="실행 취소 (Undo)"
                    >
                      ↶ 취소
                    </button>
                    <button
                      type="button"
                      className="tb-btn"
                      data-testid="redo-masking-btn"
                      disabled={historyIndex < 0 || historyIndex >= historyStack.length - 1}
                      onClick={handleRedo}
                      title="다시 실행 (Redo)"
                    >
                      ↷ 다시
                    </button>
                    <button
                      type="button"
                      className="tb-btn"
                      data-testid="apply-all-detections-btn"
                      disabled={detections.length === 0}
                      onClick={() => setAllDetectionsActive(true)}
                    >
                      전체 적용
                    </button>
                    <button
                      type="button"
                      className="tb-btn"
                      data-testid="clear-all-detections-btn"
                      disabled={detections.length === 0}
                      onClick={() => setAllDetectionsActive(false)}
                    >
                      전체 해제
                    </button>
                  </div>
                <details className="tm-result-settings">
                  <summary title="필수 영역의 변환을 바꾸려면 원하는 변환 방식으로 새로 탐지하세요.">변환 방식 · {ALL_OPERATORS.find(item => item.id === operator)?.shortLabel}</summary>
                  {/* 7) Transformation Operators (Primary 3 upfront + Advanced Drawer) */}
                  <div className="tm-side-section">
                    <div className="tm-row-between">
                      <strong>변환 방식</strong>
                      <button
                        type="button"
                        className="tm-text-btn"
                        data-testid="toggle-advanced-operator-btn"
                        onClick={() => setAdvancedOpOpen((v) => !v)}
                      >
                        {advancedOpOpen ? '기본만' : '고급 설정'}
                      </button>
                    </div>
                    <div className="tm-op-pills">
                      {PRIMARY_OPERATORS.map((op) => (
                        <button
                          key={op.id}
                          type="button"
                          data-testid={`operator-btn-${op.id}`}
                          className={`tm-op-pill ${operator === op.id ? 'active' : ''}`}
                          onClick={() => {
                            setOperator(op.id);
                            setHumanReviewed(false);
                          }}
                        >
                          {op.shortLabel}
                        </button>
                      ))}
                    </div>

                    {advancedOpOpen && (
                      <div className="tm-advanced-op-box" data-testid="advanced-operator-box">
                        <select
                          aria-label="전체 변환 Operator 선택"
                          data-testid="advanced-operator-select"
                          className="tm-full-select"
                          value={operator}
                          onChange={(e) => setOperator(e.target.value)}
                        >
                          {ALL_OPERATORS.filter((o) => o.id !== 'column_drop').map((op) => (
                            <option key={op.id} value={op.id}>
                              {op.label}
                            </option>
                          ))}
                        </select>

                        {operator === 'custom_char' && (
                          <input
                            className="tm-search-input"
                            maxLength={2}
                            value={customChar}
                            onChange={(e) => setCustomChar(e.target.value)}
                            placeholder="치환 문자 (예: █, #)"
                          />
                        )}
                        {operator === 'custom_label' && (
                          <input
                            className="tm-search-input"
                            maxLength={32}
                            value={customLabel}
                            onChange={(e) => setCustomLabel(e.target.value)}
                            placeholder="사용자 라벨 (예: 대외비)"
                          />
                        )}
                        {operator === 'date_generalize' && (
                          <select
                            className="tm-full-select"
                            value={dateGranularity}
                            onChange={(e) => setDateGranularity(e.target.value)}
                          >
                            <option value="month">연-월 (YYYY-MM)</option>
                            <option value="quarter">연-분기 (YYYY-Q1)</option>
                            <option value="year">연도 (YYYY)</option>
                            <option value="decade">10년 단위 (1990년대)</option>
                          </select>
                        )}

                        {Object.keys(categoryStats.counts).length > 0 && (
                          <div className="tm-cat-op-overrides">
                            <div className="tm-muted-xs">카테고리별 개별 변환 지정:</div>
                            {Object.keys(categoryStats.counts).map((cat) => {
                              const forbidPartial = categoryStats.restricted.has(cat);
                              return (
                                <div key={cat} className="tm-cat-op-row">
                                  <span>{CATEGORY_KO_NAMES[cat] || cat}</span>
                                  <select
                                    value={categoryOperators[cat] || ''}
                                    onChange={(e) =>
                                      setCategoryOperators((prev) => {
                                        const next = { ...prev };
                                        if (!e.target.value) delete next[cat];
                                        else next[cat] = e.target.value;
                                        return next;
                                      })
                                    }
                                  >
                                    <option value="">기본 따름</option>
                                    {ALL_OPERATORS.filter(
                                      (o) =>
                                        o.id !== 'column_drop' &&
                                        (!forbidPartial || o.id !== 'partial_mask')
                                    ).map((op) => (
                                      <option key={op.id} value={op.id}>
                                        {op.shortLabel || op.label}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </details>
                {/* Category Filter Chips + Detection Search + Manual Phrase / Same-Value Bulk Bar */}
                {apiResult && (
                  <div className="tm-review-subbar">
                    <div className="tm-cat-filter-row" data-testid="category-filter-bar">
                      <button
                        type="button"
                        className={`tm-cat-chip ${categoryFilter === 'all' ? 'active' : ''}`}
                        onClick={() => setCategoryFilter('all')}
                      >
                        전체 ({detections.length})
                      </button>
                      {Object.entries(categoryStats.counts).map(([cat, cnt]) => (
                        <button
                          key={cat}
                          type="button"
                          data-testid={`cat-filter-${cat}`}
                          className={`tm-cat-chip ${categoryFilter === cat ? 'active' : ''}`}
                          onClick={() => setCategoryFilter(cat)}
                        >
                          {CATEGORY_KO_NAMES[cat] || cat} ({cnt})
                        </button>
                      ))}
                    </div>

                    <div className="tm-manual-row">
                      <input
                        className="tm-inline-search"
                        data-testid="detection-search-input"
                        placeholder="탐지 항목 검색…"
                        value={detectionSearch}
                        onChange={(e) => setDetectionSearch(e.target.value)}
                      />
                      <input
                        className="tm-inline-search grow"
                        data-testid="manual-phrase-input"
                        placeholder="수동 추가 문자열 (동일 값 전체 마스킹)…"
                        value={manualPhrase}
                        onChange={(e) => setManualPhrase(e.target.value)}
                      />
                      <button
                        type="button"
                        className="tb-btn"
                        data-testid="add-manual-phrase-btn"
                        disabled={!manualPhrase.trim()}
                        onClick={() => addAllOccurrencesOfPhrase(manualPhrase, manualCategory)}
                      >
                        + 동일 값 마스킹
                      </button>
                    </div>
                  </div>
                )}
                  </>}
                </div>
                {/* Bottom Review Confirmation & Export Bar */}
                <div className="tm-release-bar">
                  <label className="tm-inline-check">
                    <input
                      type="checkbox"
                      data-testid="human-review-checkbox"
                      disabled={(!apiResult && directEditedText === null) || isStaleSinceRun || !transformReady}
                      checked={humanReviewed}
                      onChange={(e) => setHumanReviewed(e.target.checked)}
                    />
                    <span>누락 여부 및 마스킹 결과를 직접 검토했습니다.</span>
                  </label>

                  <div className="tm-badge-row">
                    {centerViewMode === 'table' && <select className="tb-btn" aria-label="표 출력 형식" value={tableFormat}
                      onChange={event => setTableFormat(event.target.value)}>
                      <option value="csv">CSV</option><option value="tsv">TSV (Excel)</option><option value="txt">텍스트</option>
                    </select>}
                    <button
                      type="button"
                      className="tb-btn tb-btn-primary"
                      data-testid="copy-masked-btn"
                      disabled={!canExport || exporting}
                      onClick={() => handleExport(false)}
                    >
                      결과 복사
                    </button>
                    <button
                      type="button"
                      className="tb-btn"
                      data-testid="download-masked-btn"
                      disabled={!canExport || exporting}
                      onClick={() => handleExport(true)}
                    >
                      파일 다운로드
                    </button>
                  </div>
                </div>
              </aside>
              <WorkspaceLog entries={entries} />
            </div>
          </div>
        </div>

        {activeTab === 'recipes' && (
          <div className="tm-manager-layout" data-testid="masking-template-manager">
            <aside className="tm-manager-sidebar tm-policy-template-list">
              {['policy_collection', 'work_template'].map(kind => {
                const entries = recipes.filter(recipe => (recipe.verify_conditions?.kind || 'work_template') === kind)
                  .sort((a, b) => Number(b.title.startsWith('[예시]')) - Number(a.title.startsWith('[예시]')));
                return <div key={kind} className="tm-list-group">
                  <div className="tm-row-between">
                    <h3 className="tm-group-caption">{kind === 'policy_collection' ? '정책 모음' : '작업 템플릿'}</h3>
                    <button type="button" className="tb-btn" onClick={() => openLibraryEditor(kind)}>
                      {kind === 'policy_collection' ? '새 정책 모음' : '새 작업 템플릿'}
                    </button>
                  </div>
                  {entries.length === 0 && <span className="tm-muted-sm">저장한 항목 없음</span>}
                  {entries.map(recipe => <button type="button" className="tm-policy-entry" key={recipe.id}
                    aria-current={recipe.id === (recipes.find(item => item.id === recipeDetailId) || recipes[0])?.id ? 'true' : undefined}
                    onClick={() => setRecipeDetailId(recipe.id)}>{recipe.title}</button>)}
                </div>;
              })}
            </aside>
            <section className="tm-manager-main">
              {!recipes.length && <article>
                <h2>저장된 정책 모음·작업 템플릿 없음</h2>
                <p>정책 모음은 선택한 정책을 저장합니다. 작업 템플릿에는 변환 방식과 출력 형식도 저장할 수 있습니다.</p>
                <p>텍스트 화면에서 정책을 선택한 뒤 상단의 템플릿 저장을 누르세요.</p>
              </article>}
              {recipes.filter(recipe => recipe.id === (recipes.find(item => item.id === recipeDetailId) || recipes[0])?.id).map(recipe => {
                const ids = recipe.verify_conditions?.policy_ids || (recipe.policy_id ? [recipe.policy_id] : []);
                const policies = savedPolicies.filter(policy => ids.includes(policy.id));
                const presets = catalog.presets.filter(item => recipe.preset_ids?.includes(item.id));
                const rules = [...policies, ...presets].flatMap(policy => policy.rules_v2 || []);
                return <article key={recipe.id}>
                  <h2>{recipe.title}</h2>
                  <p>{recipe.description}</p>
                  <p>개인 · {recipe.owner_name || user?.name || currentUserId} · v{recipe.version}</p>
                  <h3>포함 정책</h3>
                  <ul>{[...policies, ...presets].map(policy => <li key={policy.id}>{policy.title}</li>)}</ul>
                  <details><summary>탐지 규칙 ({rules.length})</summary>
                    <ul>{rules.map((rule, index) => <li key={rule.id + index}>{rule.title || rule.id} · {rule.type}</li>)}</ul>
                  </details>
                  {recipe.verify_conditions?.kind !== 'policy_collection' && <>
                    <p>입력 {recipe.input_format === 'auto' ? '자동 인식' : recipe.input_format.toUpperCase()}
                      {' → '}출력 {recipe.output_format === 'same' ? '입력과 동일' : recipe.output_format.toUpperCase()}</p>
                    <p>기본 변환 {ALL_OPERATORS.find(operator => operator.id === recipe.default_operator)?.label || recipe.default_operator}</p>
                    {(recipe.verify_conditions?.table_columns || []).length > 0 && <>
                      <h3>열별 처리</h3>
                      <ul>{recipe.verify_conditions.table_columns.map(column => <li key={column.index}>
                        {column.index + 1}열 · {({ auto: '자동 탐지', keep: '유지 · 정책 검사', mask: '전체 마스킹', drop: '출력에서 제외' })[column.action || 'auto']}
                        {column.operator && ' · ' + (ALL_OPERATORS.find(operator => operator.id === column.operator)?.label || column.operator)}
                        {column.header && ' · 출력 이름 ' + column.header}
                      </li>)}</ul>
                    </>}
                  </>}
                  <div className="tm-card-actions">
                    <button type="button" className="tb-btn tb-btn-primary" onClick={() => handleSelectRecipe(recipe.id)}>현재 작업에 적용</button>
                    <button type="button" className="tb-btn"
                      onClick={() => openLibraryEditor(recipe.verify_conditions?.kind || 'work_template', recipe)}>설정 편집</button>
                  </div>
                </article>;
              })}
            </section>
          </div>
        )}

        {/* TAB 2: SHARED POLICY MANAGER & 7-MODE RULE BUILDER */}
        {activeTab === 'policies' && (
          <PolicyManagerView onPoliciesChanged={loadMetadata} onOpenLibrary={() => setActiveTab('recipes')} />
        )}

        {/* TAB 3: ADAPTIVE LEARNING & FEEDBACK */}
        {(activeTab === 'learning' || activeTab === 'learning-admin') && (
          <LearningManagerView key={activeTab} adminView={activeTab === 'learning-admin'}
            onOpenAdmin={() => setActiveTab('learning-admin')} onOpenMine={() => setActiveTab('learning')}
            initialFeedbackDraft={feedbackDraft}
            onClearDraft={() => setFeedbackDraft(null)}
            onPoliciesChanged={loadMetadata}
          />
        )}

        {/* Quick Rule Builder Modal from Workspace */}
        {quickRuleBuilderOpen && (
          <RuleBuilderModal
            existingRules={inlineRulesV2}
            initialSelection={selectedOrigText}
            initialSampleText={inputText.slice(0, 4000)}
            onApproveRule={(newRule) => {
              setInlineRulesV2((prev) => [...prev.filter((r) => r.id !== newRule.id), newRule]);
              showToast(`규칙 '${newRule.id}'이(가) 현재 작업에 즉시 반영되었습니다.`);
            }}
            onClose={() => setQuickRuleBuilderOpen(false)}
          />
        )}

        {/* Save Masking Recipe Modal */}
        {recipeModalOpen && (
          <div className="tb-modal-backdrop" role="dialog" aria-modal="true" aria-label="정책 모음 또는 작업 템플릿 저장">
            <div className="tb-modal" data-testid="save-recipe-modal">
              <div className="tm-modal-header">
                <h2 className="tm-modal-title">정책 모음 또는 작업 템플릿 저장</h2>
                <button type="button" className="tb-btn" onClick={() => setRecipeModalOpen(false)}>
                  닫기
                </button>
              </div>
              <p className="tm-muted-sm">
                정책 모음에는 함께 적용할 정책을 저장합니다. 작업 템플릿에는 탐지 설정, 변환 방식, 입력·출력 형식도 저장합니다.
              </p>
              <label>종류 <select value={recipeDraft.kind || 'work_template'}
                onChange={event => setRecipeDraft(draft => ({ ...draft, kind: event.target.value }))}>
                <option value="work_template">작업 템플릿</option>
                <option value="policy_collection">정책 모음</option>
              </select></label>
              <div className="tb-field">
                <label htmlFor="rc-title">이름</label>
                <input
                  id="rc-title"
                  data-testid="recipe-title-input"
                  value={recipeDraft.title}
                  onChange={(e) => setRecipeDraft((p) => ({ ...p, title: e.target.value }))}
                  placeholder="예: MES 일일 설비로그 가명처리 Recipe"
                />
              </div>
              <div className="tb-field">
                <label htmlFor="rc-desc">설명</label>
                <input
                  id="rc-desc"
                  data-testid="recipe-desc-input"
                  value={recipeDraft.description}
                  onChange={(e) => setRecipeDraft((p) => ({ ...p, description: e.target.value }))}
                  placeholder="예: 사번 삭제 + 설비/LOT 가명처리 + 수율 구간화"
                />
              </div>
              <div className="sm-library-fields">
                <fieldset>
                  <legend>포함할 정책</legend>
                  <div className="sm-library-options">
                    {[...catalog.presets, ...savedPolicies.filter(policy => policy.enabled !== false)].map(policy => {
                      const field = policy.id.startsWith('preset.') ? 'preset_ids' : 'policy_ids';
                      const ids = recipeDraft[field] || (field === 'preset_ids' ? selectedPresetIds : selectedPolicyIds);
                      return <label key={policy.id}><input type="checkbox" checked={ids.includes(policy.id)}
                        onChange={() => toggleLibraryPolicy(field, policy.id)} />{policy.title}</label>;
                    })}
                  </div>
                </fieldset>
                {recipeDraft.kind !== 'policy_collection' && <div className="sm-template-settings">
                  <label>탐지 방식 <select value={recipeDraft.processing_mode || detectionMode}
                    onChange={event => setRecipeDraft(draft => ({ ...draft, processing_mode: event.target.value }))}>
                    <option value="fast">빠른 탐지</option>
                    <option value="balanced">균형 탐지</option>
                    <option value="ai_precision">AI 정밀 탐지</option>
                  </select></label>
                  <label>변환 방식 <select value={recipeDraft.default_operator || operator}
                    onChange={event => setRecipeDraft(draft => ({ ...draft, default_operator: event.target.value }))}>
                    {ALL_OPERATORS.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}
                  </select></label>
                  <label>입력 형식 <select value={recipeDraft.input_format || (centerViewMode === 'table' ? 'csv' : 'auto')}
                    onChange={event => setRecipeDraft(draft => ({ ...draft, input_format: event.target.value }))}>
                    <option value="auto">자동 인식</option><option value="txt">텍스트</option>
                    <option value="csv">CSV</option><option value="tsv">TSV</option>
                  </select></label>
                  <label>출력 형식 <select value={recipeDraft.output_format || (centerViewMode === 'table' ? tableFormat : 'same')}
                    onChange={event => setRecipeDraft(draft => ({ ...draft, output_format: event.target.value }))}>
                    <option value="same">입력과 동일</option><option value="txt">텍스트</option>
                    <option value="csv">CSV</option><option value="tsv">TSV</option>
                  </select></label>
                </div>}
              </div>
              {runError && <p role="alert">{runError}</p>}
              <div className="tm-row-end">
                <button
                  type="button"
                  className="tb-btn tb-btn-primary"
                  data-testid="confirm-save-recipe-btn"
                  onClick={handleSaveRecipe}
                >
                  템플릿 저장
                </button>
              </div>
            </div>
          </div>
        )}

        <WorkspaceConfirm request={confirmation} onDismiss={() => setConfirmation(null)} />
        <WorkspaceGuide dialogRef={guideRef} title="텍스트 마스킹 가이드" testId="guide-modal">
                <h3>1. 탐지 모드 및 민감도 기준</h3>
                <ul>
                  <li><strong>빠른 탐지:</strong> 정규식·사전·다중 줄 문맥·6대 영역 기본 PII 규칙을 즉시 실행합니다.</li>
                  <li><strong>균형 탐지:</strong> 표(CSV/TSV/마크다운/JSON) 스키마 및 구조적 문맥 분석을 함께 수행합니다.</li>
                  <li><strong>AI 정밀 탐지:</strong> 연결된 사내 승인 Semantic LLM을 보조 호출하여 비정형 서술형 기밀을 추가 탐지합니다. (LLM은 결정론 필수 탐지 결과를 절대 제거할 수 없습니다.)</li>
                  <li><strong>민감도(0~100):</strong> 실제 탐지 정확도 확률이 아닌 비필수 후보의 점수 기준값입니다. 주민등록번호·카드번호·인증키 등 필수 정책은 민감도를 낮춰도 비활성화되지 않습니다.</li>
                </ul>
                <h3>2. 가명처리(Pseudonymization)와 익명화(Anonymization)의 차이</h3>
                <ul>
                  <li><strong>가명처리는 완전한 익명화와 동일하지 않습니다:</strong> 동일 인물·과제·설비를 일관된 합성 가명(예: <code>최서준</code>, <code>PRJ-SYNTH-01</code>)으로 치환하여 문서 맥락을 유지하므로, 외부 배경지식 결합이나 등장 빈도 분석에 의한 재식별 가능성이 남을 수 있습니다.</li>
                  <li>외부 공개 시에는 빈도 분석 위험을 낮추는 <strong>별표·라벨·전체 삭제·무작위 합성값</strong>을 우선 검토하십시오.</li>
                  <li>원본-가명 매핑표와 원본 텍스트는 서버 DB나 로그에 절대 저장되지 않습니다(<code>Cache-Control: no-store</code>).</li>
                </ul>
                <h3>3. 지원 파일 형식 및 대용량 로컬 처리</h3>
                <ul>
                  <li><strong>검증 지원 형식:</strong> TXT, LOG, CSV, TSV, JSON, JSONL, Markdown, 소스코드·설정 파일(UTF-8/BOM/CP949 지원, CSV 수식 인젝션 방어 포함).</li>
                  <li><strong>미지원 복합 문서:</strong> XLSX, PDF, DOCX 등은 숨김 시트·주석·수식·메타데이터 내 잔존 위험 때문에 텍스트 치환만으로 안전하다고 표시하지 않습니다.</li>
                  <li><strong>대용량 파일:</strong> 수십 MB 이상의 로그/CSV는 서버나 LLM에 원문 전체를 보내지 않고, <code>정책 관리 → Agent Bundle 다운로드</code> 후 로컬 스트리밍 CLI(<code>mask_text.py inspect / plan / execute / verify</code>)로 처리하십시오.</li>
                </ul>
        </WorkspaceGuide>
      </div>
    </ToolLayout>
  );
}
