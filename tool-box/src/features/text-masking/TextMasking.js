import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import maskingPolicyApi from '../../api/maskingPolicyApi';
import textMaskingApi from '../../api/textMaskingApi';
import { useAuth } from '../../auth/AuthContext';
import ToolLayout from '../../components/common/ToolLayout';
import useToolEvent from '../../hooks/useToolEvent';
import PolicyManagerView from '../masking-policy/PolicyManagerView';
import PolicySelection, { groupsForRules, policyGroupName, policyRuleIds } from '../masking-policy/PolicySelection';
import SegmentedSwitch from '../masking-policy/SegmentedSwitch';
import { ComparisonDivider, WorkspaceConfirm, WorkspaceGuide } from '../masking-policy/WorkspaceControls';
import MaskingSidebar from '../masking-policy/MaskingSidebar';
import PolicyDetails, { PolicyRuleList } from '../masking-policy/PolicyDetails';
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
  const [gallerySearch, setGallerySearch] = useState('');
  const [recipeDetailId, setRecipeDetailId] = useState('');
  const [restoredTablePlan, setRestoredTablePlan] = useState(null);
  const [tablePlanDirty, setTablePlanDirty] = useState(false);
  const tablePlanDraft = useRef(null);
  const [tableOutputFresh, setTableOutputFresh] = useState(true);
  const [selectedRecipeId, setSelectedRecipeId] = useState('');
  const [recipeModalOpen, setRecipeModalOpen] = useState(false);
  const recipeDialogRef = useRef(null);
  useEffect(() => {
    if (recipeModalOpen && !recipeDialogRef.current.open) recipeDialogRef.current.showModal();
  }, [recipeModalOpen]);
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
      const anchor = popover.parentElement.querySelector('.tm-hit-token').getBoundingClientRect();
      const panel = editor.getBoundingClientRect();
      const inset = 6;
      popover.style.maxWidth = Math.max(0, Math.min(288, panel.width - inset * 2)) + 'px';
      const left = Math.max(panel.left + inset, Math.min(anchor.left, panel.right - popover.offsetWidth - inset));
      const above = anchor.top - popover.offsetHeight - inset;
      const preferredTop = above >= panel.top + inset ? above : anchor.bottom + inset;
      const top = Math.max(panel.top + inset, Math.min(preferredTop, panel.bottom - popover.offsetHeight - inset));
      popover.style.left = left + 'px';
      popover.style.top = top + 'px';
    }
    position();
    const dismiss = event => {
      if (event.type === 'keydown' ? event.key === 'Escape' : !event.target.closest('.tm-hit-wrap, .tm-hit-list button')) {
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
  const initialTextResult = useRef(null);
  const [visibleHitCount, setVisibleHitCount] = useState(40);

  useEffect(() => { setVisibleHitCount(40); }, [apiResult, categoryFilter, detectionSearch]);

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
  const effectivePresetIds = useMemo(() => automatic ? catalog.presets.map(preset => preset.id) : selectedPresetIds,
    [automatic, catalog.presets, selectedPresetIds]);
  const effectivePolicyIds = useMemo(() => automatic ? [] : selectedPolicyIds, [automatic, selectedPolicyIds]);
  const tableAnalysis = {
    text: inputText, include_user_defaults: includeUserDefaults, preset_ids: effectivePresetIds,
    policy_ids: effectivePolicyIds, sensitivity, operator,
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
    || (apiResult.analysis && detectionFingerprint(currentAnalysis) !== detectionFingerprint(apiResult.analysis))));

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
    if (busy || historyIndex <= 0) return;
    const prevIdx = historyIndex - 1;
    const snap = historyStack[prevIdx];
    if (!snap) return;
    setHistoryIndex(prevIdx);
    setDetections(snap.detections);
    setActiveIdSet(new Set(snap.activeIds));
    setDirectEditedText(snap.directEditedText);
    setHumanReviewed(false);
    setRightViewMode(snap.directEditedText === null ? 'highlight' : 'direct_edit');
    log('info', '마스킹 결과 편집을 실행 취소했습니다.');
  };

  const handleRedo = () => {
    if (busy || historyIndex < 0 || historyIndex >= historyStack.length - 1) return;
    const nextIdx = historyIndex + 1;
    const snap = historyStack[nextIdx];
    if (!snap) return;
    setHistoryIndex(nextIdx);
    setDetections(snap.detections);
    setActiveIdSet(new Set(snap.activeIds));
    setDirectEditedText(snap.directEditedText);
    setHumanReviewed(false);
    setRightViewMode(snap.directEditedText === null ? 'highlight' : 'direct_edit');
    log('info', '마스킹 결과 편집을 다시 실행했습니다.');
  };

  const initialResult = initialTextResult.current;
  const canResetResult = Boolean(apiResult && initialResult && !busy && (
    detections !== initialResult.detections || directEditedText !== null ||
    activeIdSet.size !== initialResult.activeIds.length || initialResult.activeIds.some(id => !activeIdSet.has(id))
  ));
  function restoreInitialResult() {
    if (!canResetResult) return;
    pushEditSnapshot(initialResult.detections, new Set(initialResult.activeIds));
    setFocusedDetId('');
    setRightViewMode('highlight');
    log('info', '처음 탐지한 마스킹 영역으로 복원했습니다.');
  }

  function handleResultHistoryShortcut(event) {
    if (centerViewMode !== 'text' || !(event.ctrlKey || event.metaKey) || event.altKey) return;
    if (event.target.closest('textarea, input, select, [contenteditable="true"], dialog')) return;
    const key = event.key.toLowerCase();
    if (key !== 'z' && key !== 'y') return;
    event.preventDefault();
    if (key === 'y' || event.shiftKey) handleRedo();
    else handleUndo();
  }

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
      if (analyzedText !== analysis.text) origScrollRef.current?.scrollTo(0, 0);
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
      initialTextResult.current = initSnap;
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
    log('info', next.has(detId) ? '선택한 영역에 마스킹을 적용했습니다.' : '선택한 영역의 마스킹을 해제했습니다.');
  };

  function clearSameValueDetections(value) {
    const next = new Set(activeIdSet);
    for (const hit of detections) {
      if (!hit.mandatory && analyzedText.slice(hit.utf16_start, hit.utf16_end) === value) next.delete(hit.id);
    }
    if (next.size === activeIdSet.size) return;
    pushEditSnapshot(detections, next, null);
    log('info', '동일값 영역의 선택형 마스킹을 해제했습니다.');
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
    log('info', '동일값 영역에 마스킹을 적용했습니다.');
  };

  const setAllDetectionsActive = (makeActive) => {
    const next = new Set(detections.filter(hit => makeActive || hit.mandatory).map(hit => hit.id));
    if (next.size === activeIdSet.size && [...next].every(id => activeIdSet.has(id))) return;
    pushEditSnapshot(detections, next, null);
    log('info', makeActive ? '전체 탐지 영역에 마스킹을 적용했습니다.' : '선택형 탐지 영역의 마스킹을 해제했습니다.');
  };

  // Apply or save Masking Recipe (Section 14)
  const handleSelectRecipe = (recId, confirmed = false) => {
    const rec = recipes.find(recipe => recipe.id === recId);
    if (!rec) { setSelectedRecipeId(recId); return; }
    const stored = rec.verify_conditions || {};
    const switchesToTable = stored.kind !== 'policy_collection' && centerViewMode !== 'table' &&
      ['csv', 'tsv'].includes(rec.input_format);
    if (switchesToTable && !confirmed && (inputText || apiResult)) {
      confirmWorkspaceSwitch('table', () => handleSelectRecipe(recId, true));
      return;
    }
    if (switchesToTable) switchToEmptyMode('table');
    setSelectedRecipeId(recId);
    if (Array.isArray(rec.preset_ids)) setSelectedPresetIds(rec.preset_ids);
    setSelectedPolicyIds(stored.policy_ids || (rec.policy_id ? [rec.policy_id] : []));
    setHumanReviewed(false);
    if (stored.kind === 'policy_collection') {
      showToast(`정책 모음 '${rec.title}'을 작업에 적용했습니다.`);
      setActiveTab('workspace');
      return;
    }
    if (apiResult?.tableResult) clearResult();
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
      ...(kind === 'work_template' && centerViewMode === 'table' ? tablePlanDraft.current : {}),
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
      setGallerySearch('');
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
  const tableOutputPending = Boolean(apiResult?.tableResult && !tableOutputFresh);
  const canExport = Boolean(apiResult?.review_receipt && humanReviewed && transformReady && finalMaskedOutput
    && !isStaleSinceRun && !tableOutputPending);
  useEffect(() => () => { exportEpoch.current++; }, [apiResult, finalMaskedOutput, canExport]);
  const highlightFragments = useMemo(
    () => buildHighlightFragments(analyzedText, displayedDetections, activeIdSet),
    [analyzedText, displayedDetections, activeIdSet]
  );

  function matchesDetectionFilter(fragment) {
    const hit = fragment.detection;
    const query = detectionSearch.trim().toLowerCase();
    return (categoryFilter === 'all' || hit.category === categoryFilter) &&
      (!query || fragment.text.toLowerCase().includes(query) ||
        fragment.maskedText.toLowerCase().includes(query) || hit.category.toLowerCase().includes(query));
  }
  const matchingHits = highlightFragments.filter(fragment => fragment.type !== 'plain' && matchesDetectionFilter(fragment));

  function focusResultHit(id) {
    if (focusedDetId === id) {
      setFocusedDetId('');
      return;
    }
    const target = resScrollRef.current?.querySelector('[data-testid="hit-span-' + CSS.escape(id) + '"]');
    if (!target) return;
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    setFocusedDetId(id);
  }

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
    initialTextResult.current = null;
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

  function confirmWorkspaceSwitch(mode, onConfirm) {
    const label = mode === 'table' ? '표' : '텍스트';
    setConfirmation({
      title: `${label} 모드로 전환할까요?`,
      message: `현재 원본과 결과를 초기화하고 빈 ${mode === 'table' ? '표' : '텍스트 편집기'}를 엽니다.`,
      confirmLabel: '초기화하고 전환',
      onConfirm,
    });
  }

  function switchToEmptyMode(mode) {
    clearWorkspace();
    setCenterViewMode(mode);
  }

  function selectWorkspaceMode(mode) {
    if (centerViewMode === mode) return;
    if (inputText || apiResult || (centerViewMode === 'table' && (restoredTablePlan || tablePlanDirty))) {
      confirmWorkspaceSwitch(mode, () => switchToEmptyMode(mode));
    } else {
      switchToEmptyMode(mode);
    }
  }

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
    setTablePlanDirty(false);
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
    const ids = det.rule_ids?.length ? det.rule_ids : [det.rule_id];
    const personal = rulePolicies.filter(policy => policy.group === 'personal' &&
      ids.some(id => policy.rule_ids.includes(id)));
    setFeedbackDraft({
      policy_id: personal.length === 1 ? personal[0].id : '',
      feedback_type: fbType,
      category: det.category,
      related_rule_id: det.rule_id || (det.rule_ids && det.rule_ids[0]) || '',
      ephemeral_token: rawTok,
    });
    setActiveTab('learning');
  };

  const galleryEntries = recipes.filter(recipe =>
    [recipe.title, recipe.description].some(value => value?.toLowerCase().includes(gallerySearch.trim().toLowerCase())));
  const gallerySelection = galleryEntries.find(item => item.id === recipeDetailId) || galleryEntries[0];

  return (
    <ToolLayout toolId={TOOL_ID} superWide>
      <div className="tm-shell" data-testid="text-masking-shell">
        {/* Top Navigation Subbar */}
        <header className="tm-topbar sm-control-card tm-common-toolbar" hidden={activeTab !== 'workspace'}>
          <div className="sm-control-actions">
            <select aria-label="샘플 불러오기" data-testid="sample-select" className="tb-btn" value=""
              onChange={event => {
                const sample = SYNTHETIC_TEXT_SAMPLES.find(entry => entry.id === event.target.value);
                if (sample) handleLoadSample(sample);
              }}>
              <option value="">샘플 불러오기</option>
              {SYNTHETIC_TEXT_SAMPLES.filter(sample => Boolean(sample.isTable) === (centerViewMode === 'table')).map(sample =>
                <option key={sample.id} value={sample.id}>{sample.label}</option>)}
            </select>
            <input ref={fileInputRef} type="file" hidden
              accept=".txt,.log,.csv,.tsv,.json,.jsonl,.md,.py,.js,.ts,.yaml,.yml,.env,.sql" onChange={handleLoadLocalFile} />
            <button type="button" className="tb-btn" data-testid="load-file-btn"
              onClick={() => fileInputRef.current?.click()}>파일 열기</button>
            <SegmentedSwitch label="작업 형식" value={centerViewMode} onChange={selectWorkspaceMode} items={[
              { value: 'text', label: '텍스트', testId: 'center-mode-text' },
              { value: 'table', label: '표', testId: 'center-mode-table' },
            ]} />
          </div>
          <button type="button" className="tb-btn" data-testid="open-guide-modal-btn"
            onClick={() => guideRef.current.showModal()}>가이드</button>
        </header>

        {toastMsg && (
          <div className="tm-toast" role="status" data-testid="tm-toast">
            {toastMsg}
          </div>
        )}

        {/* TAB 1: WORKSPACE (Collapsible Left Policy Panel + Center Original + Right Direct Result Editor) */}
        <div className="tm-workspace-slot" hidden={activeTab !== "workspace"}>
          <div className={`tm-workspace sm-card-layout tm-text-workspace ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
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
                    disabled={automatic}
                    value={policySearch}
                    onChange={(e) => setPolicySearch(e.target.value)}
                  />
                  <section className="tm-side-section tm-library-picker" aria-labelledby="tm-library-title">
                    <strong id="tm-library-title">정책 모음 · 작업 템플릿</strong>
                    <select aria-label="정책 모음 또는 작업 템플릿 불러오기" data-testid="recipe-select"
                      className="tm-full-select" value={selectedRecipeId}
                      onChange={event => handleSelectRecipe(event.target.value)}>
                      <option value="">불러오기</option>
                      {['policy_collection', 'work_template'].map(kind => {
                        const entries = recipes.filter(recipe => (recipe.verify_conditions?.kind || 'work_template') === kind);
                        if (!entries.length) return null;
                        return <optgroup key={kind} label={kind === 'policy_collection' ? '정책 모음' : '작업 템플릿'}>
                          {entries.map(recipe => <option key={recipe.id} value={recipe.id}>{recipe.title}</option>)}
                        </optgroup>;
                      })}
                    </select>
                  </section>
                  <section className="tm-side-section tm-detection-policy" aria-label="탐지 정책">
                    <div className="tm-row-between">
                      <strong>탐지 정책</strong>
                      <span className="tm-muted-sm">{automatic ? '자동' : selectedPresetIds.length + selectedPolicyIds.length + '개 선택'}</span>
                    </div>
                  <PolicySelection automatic={automatic} matchedGroups={detectedGroups} scanned={Boolean(apiResult && !isStaleSinceRun)}
                    options={groupPolicies}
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

                  </div>

                  <div className="tm-individual-policy-list">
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

                  </div>
                  </PolicySelection>
                  </section>

                  {/* 5) Detection Mode & Honest Engine Status */}
                  <div className="tm-side-section">
                    <strong>탐지 방식</strong>
                    <div className="tm-mode-stack" role="group" aria-label="탐지 방식">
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
                          aria-pressed={detectionMode === m.id} title={m.sub}
                          onClick={() => {
                            setDetectionMode(m.id);
                            setHumanReviewed(false);
                          }}
                        >
                          <span>{m.title}</span>

                        </button>
                      ))}
                    </div>
                    {detectionMode === 'ai_precision' && <span className="tm-muted-xs">
                      {capabilities.semantic_llm_ready ? '문자 AI 연결됨' : '문자 AI 미연결 · 규칙 탐지로 처리'}
                    </span>}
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
            <div className="tm-workarea tm-workarea-with-log" onKeyDown={handleResultHistoryShortcut}>
              {centerViewMode === 'table' ? (
                  <TabularMaskingPane
                    key={resetKey}
                    rawText={inputText}
                    restoredPlan={restoredTablePlan}
                    optionsContainer={tableOptions}
                    runContainer={tableRunContainer}
                    onReset={resetWorkspace}
                    onToggleSync={() => setSyncScroll(value => !value)}
                    onToggleWrap={() => setWrapLines(value => !value)}
                    onLog={log}
                    inputDelimiter={tableDelimiter}
                    tableResult={isStaleSinceRun ? null : apiResult?.tableResult}
                    outputPending={tableOutputPending && !isStaleSinceRun}
                    onEditText={(text, delimiter) => {
                      setInputText(text);
                      setTableDelimiter(delimiter);
                      clearResult();
                    }}
                    onPlanEdited={() => {
                      setTablePlanDirty(true);
                      clearResult();
                    }}
                    onOutputChanged={() => {
                      exportEpoch.current++;
                      setHumanReviewed(false);
                      setTableOutputFresh(false);
                    }}
                    onDefaultOperator={setOperator}
                    planDraftRef={tablePlanDraft}
                    wrapLines={wrapLines}
                    syncScroll={syncScroll}
                    includeUserDefaults={includeUserDefaults}
                    presetIds={effectivePresetIds}
                    policyIds={tableAnalysis.policy_ids}
                    defaultOperator={operator}
                    sensitivity={sensitivity}
                    onApplyMaskedCsv={(tableRes, analysis) => {
                      setTableOutputFresh(true);
                      setHumanReviewed(false);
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
                  />
              ) : (
            <div className={'tm-split-panes sm-comparison' + (wrapLines ? '' : ' tm-no-wrap')}>
              {/* CENTER PANE: Original Editor / Table Mode */}
              <section className="tm-editor-pane" aria-label="원본 텍스트 편집기">
                <header className="tm-pane-toolbar tm-text-card-head">
                  <div className="tm-card-head-line">
                    <h3>원본</h3>
                    <span className="tm-muted-sm" data-testid="input-char-count">{inputCodePointLen.toLocaleString()}자</span>
                    <button type="button" className="tb-btn tm-compact-action" data-testid="clear-input-btn"
                      onClick={resetWorkspace} disabled={!inputText && !apiResult}>전체 삭제</button>
                  </div>
                  <div className="tm-card-head-tools">
                    <input type="search" className="tm-inline-search" data-testid="orig-search-input" aria-label="원본 검색"
                      placeholder="원본 검색" value={origSearch} onChange={event => setOrigSearch(event.target.value)} />
                    {origSearch && <span className="tm-muted-xs">{origSearchMatchCount}건</span>}
                    <label className="tm-view-check"><input type="checkbox" checked={syncScroll} aria-label="스크롤 동기화"
                      onChange={event => setSyncScroll(event.target.checked)} />동기화</label>
                    <label className="tm-view-check"><input type="checkbox" checked={wrapLines}
                      onChange={event => setWrapLines(event.target.checked)} />줄바꿈</label>
                  </div>
                </header>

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
                <header className="tm-pane-toolbar tm-text-card-head">
                  <div className="tm-card-head-line">
                    <h3>마스킹 결과</h3>
                    <div className="tm-result-history" role="group" aria-label="결과 편집 이력">
                      <button type="button" className="tb-btn" data-testid="undo-masking-btn" aria-label="실행 취소"
                        title="실행 취소 (Ctrl+Z)" disabled={busy || historyIndex <= 0} onClick={handleUndo}>↶</button>
                      <button type="button" className="tb-btn" data-testid="redo-masking-btn" aria-label="다시 실행"
                        title="다시 실행 (Ctrl+Shift+Z)" disabled={busy || historyIndex < 0 || historyIndex >= historyStack.length - 1}
                        onClick={handleRedo}>↷</button>
                      <button type="button" className="tb-btn" data-testid="reset-result-btn"
                        title="처음 탐지한 마스킹 영역으로 복원" disabled={!canResetResult}
                        onClick={restoreInitialResult}>초기화</button>
                    </div>
                  </div>
                  <div className="tm-card-head-tools tm-text-result-tools">
                    <div className="tm-pill-tabs compact" role="group" aria-label="결과 보기">
                      <button type="button" data-testid="right-mode-highlight"
                        className={`tm-pill-tab ${rightViewMode === 'highlight' && directEditedText === null ? 'active' : ''}`}
                        aria-pressed={rightViewMode === 'highlight' && directEditedText === null}
                        disabled={directEditedText !== null}
                        title={directEditedText !== null ? '편집을 취소하거나 결과를 초기화하면 하이라이트를 볼 수 있습니다.' : undefined}
                        onClick={() => setRightViewMode('highlight')}>하이라이트</button>
                      <button type="button" data-testid="right-mode-direct"
                        className={`tm-pill-tab ${rightViewMode === 'direct_edit' ? 'active' : ''}`}
                        aria-pressed={rightViewMode === 'direct_edit'}
                        onClick={() => setRightViewMode('direct_edit')}>직접 편집</button>
                    </div>
                    {apiResult && <span className={`tb-badge ${apiResult.status === 'completed' ? 'ok' : 'warn'}`}
                      data-testid="masking-result-status">{apiResult.status === 'completed' ? '탐지 완료' : '부분 탐지'}</span>}
                  </div>
                </header>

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
                      const dimmed = !matchesDetectionFilter(frag);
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
                            title={focusedDetId === det.id ? undefined :
                              [frag.isActive ? (frag.maskedText || '삭제됨') : catLabel, ...groups].join(' · ')}
                            aria-label={catLabel + (frag.isActive ? ' 마스킹됨' : ' 마스킹 해제됨')}
                            aria-expanded={focusedDetId === det.id}
                            onClick={() => focusResultHit(det.id)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === ' ') {
                                e.preventDefault();
                                focusResultHit(det.id);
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
                              <span className="tm-hit-popover-head">
                                <strong>{catLabel}</strong>
                                <button type="button" className="tm-hit-popover-close" aria-label="닫기"
                                  onClick={() => setFocusedDetId('')}>×</button>
                              </span>
                              {!!groups.length && <small>탐지 그룹 · {groups.join(', ')}</small>}
                              <span className="tm-hit-popover-actions">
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
                                <button type="button" onClick={() => handleSendToFeedback(det, 'false_positive')}>
                                  오탐 신고
                                </button>
                              </span>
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
                      if (directEditedText === null) log('info', '마스킹 결과를 직접 편집했습니다.');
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
                    <div ref={setTableOptions} />
                  </> : <>
                <section className="tm-option-group tm-result-settings">
                  <div className="tm-row-between">
                    <h4>변환 방식</h4>
                    <button type="button" className="tm-text-btn" data-testid="toggle-advanced-operator-btn"
                      aria-expanded={advancedOpOpen} onClick={() => setAdvancedOpOpen(value => !value)}>
                      {advancedOpOpen ? '접기' : '전체 방식'}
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
                </section>
                <section className="tm-option-group">
                  <h4>직접 추가</h4>
                  <div className="tm-manual-edit">
                    <input className="tm-inline-search" data-testid="manual-phrase-input" aria-label="가릴 문자열"
                      placeholder="가릴 문자열" value={manualPhrase} onChange={event => setManualPhrase(event.target.value)} />
                    <button type="button" className="tb-btn" data-testid="add-manual-phrase-btn" disabled={!manualPhrase.trim()}
                      onClick={() => addAllOccurrencesOfPhrase(manualPhrase, manualCategory)}>동일값 가리기</button>
                  </div>
                </section>
                <section className="tm-option-group tm-hit-directory" aria-label="탐지 영역">
                  <div className="tm-row-between">
                    <h4>탐지 영역</h4>
                    <span className="tm-muted-sm">{activeIdSet.size}개 적용 / {detections.length}개</span>
                  </div>
                  <div className="tm-bulk-actions">
                    <button type="button" className="tb-btn" data-testid="apply-all-detections-btn"
                      disabled={detections.length === 0} onClick={() => setAllDetectionsActive(true)}>전체 적용</button>
                    <button type="button" className="tb-btn" data-testid="clear-all-detections-btn"
                      disabled={!detections.some(hit => !hit.mandatory && activeIdSet.has(hit.id))}
                      onClick={() => setAllDetectionsActive(false)} title="필수 영역은 유지합니다.">전체 해제</button>
                  </div>
                  {apiResult && <>
                    <input type="search" className="tm-inline-search" data-testid="detection-search-input"
                      aria-label="탐지 항목 검색" placeholder="탐지 항목 검색" value={detectionSearch}
                      onChange={event => setDetectionSearch(event.target.value)} />
                    <div className="tm-cat-filter-row" data-testid="category-filter-bar">
                      <button type="button" className={`tm-cat-chip ${categoryFilter === 'all' ? 'active' : ''}`}
                        aria-pressed={categoryFilter === 'all'} onClick={() => setCategoryFilter('all')}>전체 ({detections.length})</button>
                      {Object.entries(categoryStats.counts).map(([cat, count]) =>
                        <button key={cat} type="button" data-testid={`cat-filter-${cat}`}
                          className={`tm-cat-chip ${categoryFilter === cat ? 'active' : ''}`} aria-pressed={categoryFilter === cat}
                          onClick={() => setCategoryFilter(cat)}>{CATEGORY_KO_NAMES[cat] || cat} ({count})</button>)}
                    </div>
                  </>}
                  <ul className="tm-hit-list">
                    {!matchingHits.length && <li className="tm-muted-sm">{apiResult ? '일치하는 영역 없음' : '탐지 결과 없음'}</li>}
                    {matchingHits.slice(0, visibleHitCount).map(({ detection: hit }) =>
                      <li key={hit.id}>
                        <button type="button" aria-pressed={focusedDetId === hit.id}
                          disabled={rightViewMode !== 'highlight' || directEditedText !== null}
                          onClick={() => focusResultHit(hit.id)}>
                          <span>{CATEGORY_KO_NAMES[hit.category] || hit.category}</span>
                          <small>{hit.mandatory ? '필수' : activeIdSet.has(hit.id) ? '적용' : '해제'}</small>
                        </button>
                      </li>)}
                    {matchingHits.length > visibleHitCount && <li>
                      <button type="button" onClick={() => setVisibleHitCount(count => count + 40)}>더 보기</button>
                    </li>}
                  </ul>
                </section>
                  </>}
                </div>
                {/* Bottom Review Confirmation & Export Bar */}
                <div className="tm-release-bar">
                  <label className="tm-inline-check">
                    <input
                      type="checkbox"
                      data-testid="human-review-checkbox"
                      disabled={(!apiResult && directEditedText === null) || isStaleSinceRun || !transformReady || tableOutputPending}
                      checked={humanReviewed}
                      onChange={(e) => setHumanReviewed(e.target.checked)}
                    />
                    <span>누락 여부 및 마스킹 결과를 직접 검토했습니다.</span>
                  </label>

                  <div className="tm-export-actions">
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
          <div className="tm-manager-layout pm-workbench pm-gallery" data-testid="masking-template-manager">
            <aside className="tm-manager-sidebar">
              <strong>정책 갤러리</strong>
              <input type="search" className="tm-search-input" aria-label="갤러리 검색" placeholder="모음 또는 템플릿 검색"
                value={gallerySearch} onChange={event => setGallerySearch(event.target.value)} />
              <div className="tm-manager-list">
                {['policy_collection', 'work_template'].map(kind => {
                  const collection = kind === 'policy_collection';
                  const entries = galleryEntries.filter(recipe => (recipe.verify_conditions?.kind || 'work_template') === kind);
                  return <div key={kind} className="tm-list-group">
                    <div className="tm-row-between">
                      <h3 className="tm-group-caption">{collection ? '정책 모음' : '작업 템플릿'} · {entries.length}</h3>
                      <button type="button" className="tb-btn" onClick={() => openLibraryEditor(kind)}>
                        {collection ? '새 정책 모음' : '새 작업 템플릿'}
                      </button>
                    </div>
                    <p className="tm-muted-sm">{collection ? '함께 적용할 정책을 묶습니다.' : '정책과 변환 방식, 입출력 형식을 저장합니다.'}</p>
                    {entries.map(recipe => <button type="button" className="tm-policy-entry" key={recipe.id}
                      aria-current={recipe.id === gallerySelection?.id} onClick={() => setRecipeDetailId(recipe.id)}>
                      {recipe.title}
                    </button>)}
                  </div>;
                })}
              </div>
            </aside>
            <section key={gallerySelection?.id} className="tm-manager-main">
              {!gallerySelection && <article>
                <h2>{gallerySearch ? '검색 결과가 없습니다.' : '저장된 항목이 없습니다.'}</h2>
                <p>{gallerySearch ? '검색어를 바꿔 보세요.' : '왼쪽에서 새 정책 모음이나 작업 템플릿을 만드세요.'}</p>
              </article>}
              {gallerySelection && (() => {
                const recipe = gallerySelection;
                const collection = recipe.verify_conditions?.kind === 'policy_collection';
                const ids = recipe.verify_conditions?.policy_ids || (recipe.policy_id ? [recipe.policy_id] : []);
                const policies = savedPolicies.filter(policy => ids.includes(policy.id));
                const presets = catalog.presets.filter(item => recipe.preset_ids?.includes(item.id));
                const linked = [...policies, ...presets];
                const rules = [...new Map(linked.flatMap(policy => policy.rules_v2 || []).map(rule => [rule.id, rule])).values()];
                return <article className="pm-gallery-detail" key={recipe.id}>
                  <header className="tm-row-between tm-wrap">
                    <div>
                      <small>{collection ? '정책 모음' : '작업 템플릿'} · {recipe.owner_name || user?.name || currentUserId} · v{recipe.version}</small>
                      <h2>{recipe.title}</h2>
                      {recipe.description && <p>{recipe.description}</p>}
                    </div>
                    <div className="tm-card-actions">
                      <button type="button" className="tb-btn" onClick={() => openLibraryEditor(collection ? 'policy_collection' : 'work_template', recipe)}>설정 편집</button>
                      <button type="button" className="tb-btn tb-btn-primary" onClick={() => handleSelectRecipe(recipe.id)}>현재 작업에 적용</button>
                    </div>
                  </header>
                  {!collection && <>
                    <dl className="pm-settings">
                      <div><dt>입력 형식</dt><dd>{recipe.input_format === 'auto' ? '자동 인식' : recipe.input_format.toUpperCase()}</dd></div>
                      <div><dt>출력 형식</dt><dd>{recipe.output_format === 'same' ? '입력과 동일' : recipe.output_format.toUpperCase()}</dd></div>
                      <div><dt>기본 변환</dt><dd>{ALL_OPERATORS.find(item => item.id === recipe.default_operator)?.label || recipe.default_operator}</dd></div>
                      <div><dt>탐지 민감도</dt><dd>{recipe.sensitivity ?? '기본'}</dd></div>
                    </dl>
                    {(recipe.verify_conditions?.table_columns || []).length > 0 && <>
                      <h3>열별 처리</h3>
                      <ul>{recipe.verify_conditions.table_columns.map(column => <li key={column.index}>
                        {column.index + 1}열 · {({ auto: '자동 탐지', keep: '유지 · 정책 검사', mask: '전체 마스킹', drop: '출력에서 제외' })[column.action || 'auto']}
                        {column.operator && ' · ' + (ALL_OPERATORS.find(operator => operator.id === column.operator)?.label || column.operator)}
                        {column.header && ' · 출력 이름 ' + column.header}
                      </li>)}</ul>
                    </>}
                  </>}
                  <h3>포함 정책 · {linked.length}개</h3>
                  <div className="pm-linked">
                    {linked.map(policy => <span key={policy.id}>{policy.title}</span>)}
                    {!linked.length && <small>추가로 연결된 정책이 없습니다.</small>}
                  </div>
                  {rules.length > 0 && <>
                    <h3>탐지 규칙 · {rules.length}개</h3>
                    <PolicyRuleList policy={{}} rules={rules} catalog={catalog} />
                  </>}
                </article>;
              })()}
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
          <dialog ref={recipeDialogRef} className="sm-dialog-surface sm-library-dialog" aria-label="정책 모음 또는 작업 템플릿 저장"
            data-testid="save-recipe-modal" onClose={() => setRecipeModalOpen(false)}>
              <header className="sm-dialog-header">
                <h2 className="tm-modal-title">정책 모음 또는 작업 템플릿 저장</h2>
              </header>
              <div className="sm-dialog-body sm-library-body">
              <p className="tm-muted-sm">
                정책 모음에는 함께 적용할 정책을 저장합니다. 작업 템플릿에는 탐지 설정, 변환 방식, 입력·출력 형식도 저장합니다.
              </p>
              {recipeDraft.kind !== 'policy_collection' &&
                Boolean((recipeDraft.table_columns || recipeDraft.verify_conditions?.table_columns)?.length) &&
                <p className="sm-guide-example">표에서 지정한 열별 처리 설정도 이 작업 템플릿에 포함됩니다.</p>}
              <label className="tb-field">종류 <select className="tm-full-select" value={recipeDraft.kind || 'work_template'}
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
                  <label>탐지 방식 <select className="tm-full-select" value={recipeDraft.processing_mode || detectionMode}
                    onChange={event => setRecipeDraft(draft => ({ ...draft, processing_mode: event.target.value }))}>
                    <option value="fast">빠른 탐지</option>
                    <option value="balanced">균형 탐지</option>
                    <option value="ai_precision">AI 정밀 탐지</option>
                  </select></label>
                  <label>변환 방식 <select className="tm-full-select" value={recipeDraft.default_operator || operator}
                    onChange={event => setRecipeDraft(draft => ({ ...draft, default_operator: event.target.value }))}>
                    {ALL_OPERATORS.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}
                  </select></label>
                  <label>입력 형식 <select className="tm-full-select" value={recipeDraft.input_format || (centerViewMode === 'table' ? 'csv' : 'auto')}
                    onChange={event => setRecipeDraft(draft => ({ ...draft, input_format: event.target.value }))}>
                    <option value="auto">자동 인식</option><option value="txt">텍스트</option>
                    <option value="csv">CSV</option><option value="tsv">TSV</option>
                  </select></label>
                  <label>출력 형식 <select className="tm-full-select" value={recipeDraft.output_format || (centerViewMode === 'table' ? tableFormat : 'same')}
                    onChange={event => setRecipeDraft(draft => ({ ...draft, output_format: event.target.value }))}>
                    <option value="same">입력과 동일</option><option value="txt">텍스트</option>
                    <option value="csv">CSV</option><option value="tsv">TSV</option>
                  </select></label>
                </div>}
              </div>
              {runError && <p role="alert">{runError}</p>}
              </div>
              <footer className="sm-dialog-footer">
                <button type="button" className="tb-btn" onClick={() => setRecipeModalOpen(false)}>닫기</button>
                <button
                  type="button"
                  className="tb-btn tb-btn-primary"
                  data-testid="confirm-save-recipe-btn"
                  onClick={handleSaveRecipe}
                >
                  {recipeDraft.kind === 'policy_collection' ? '정책 모음 저장' : '템플릿 저장'}
                </button>
              </footer>
          </dialog>
        )}

        <WorkspaceConfirm request={confirmation} onDismiss={() => setConfirmation(null)} />
        <WorkspaceGuide dialogRef={guideRef} title="텍스트 마스킹 가이드" testId="guide-modal" steps={[
          { title: '원본 준비', description: '텍스트를 붙여넣거나 파일을 여세요. CSV·TSV는 표에서 셀 단위로 편집할 수 있습니다.' },
          { title: '정책 선택과 탐지', description: '자동 탐지로 시작하거나 정책 그룹·개별 정책을 고른 뒤 왼쪽 하단에서 실행하세요.' },
          { title: '결과 확인과 저장', description: '오른쪽에서 변환 방식을 바꾸고 원본과 결과를 비교하세요. 검토를 확인하면 복사하거나 다운로드할 수 있습니다.' },
        ]}>
          <section className="sm-guide-example" aria-label="변환 예시">
            <strong>변환 예시 · 별표</strong>
            <div><code>문의 qa@example.test</code><span aria-hidden="true">→</span><code>문의 ***************</code></div>
          </section>
          <details className="sm-guide-details"><summary>표 편집과 템플릿</summary>
            <p>셀을 선택하면 오른쪽에 해당 열 설정이 열립니다. 행 번호나 열 머리글 가장자리의 +로 행·열을 추가할 수 있습니다. 반복 작업 설정은 정책 관리의 정책 모음·작업 템플릿 관리에서 새 작업 템플릿으로 저장하세요.</p>
          </details>
          <details className="sm-guide-details"><summary>탐지 방식과 민감도</summary>
            <p>빠른 탐지는 규칙과 사전을 사용하고 균형 탐지는 구조와 문맥도 확인합니다. AI 정밀 탐지는 사내 승인 모델이 연결되어 있을 때 사용합니다. 민감도는 비필수 후보를 거르는 기준입니다.</p>
          </details>
          <details className="sm-guide-details"><summary>지원 형식과 로컬 처리</summary>
            <p>TXT, LOG, CSV, TSV, JSON, JSONL, Markdown과 일반 소스·설정 파일을 열 수 있습니다. 대용량 로그와 CSV는 정책 관리에서 Agent Bundle을 받아 로컬에서 처리하세요.</p>
            <p>가명처리한 값도 다른 정보와 결합하면 재식별될 수 있습니다. 외부 공개 전에 결과와 공유 범위를 확인하세요.</p>
          </details>
        </WorkspaceGuide>
      </div>
    </ToolLayout>
  );
}
