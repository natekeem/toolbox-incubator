import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import textMaskingApi from '../../api/textMaskingApi';
import { useAuth } from '../../auth/AuthContext';
import ToolLayout from '../../components/common/ToolLayout';
import useToolEvent from '../../hooks/useToolEvent';
import MaskingPolicyPanel from '../masking-policy/MaskingPolicyPanel';
import {
  buildHighlightFragments,
  countCodePoints,
  formatMaskReplacement,
  recomputeMaskedTextFromEnd,
  SYNTHETIC_TEXT_SAMPLES,
  utf16IndexToCodePointIndex,
  WARNING_LABELS,
} from './textMaskingUtils';
import './TextMasking.css';

const TOOL_ID = 'text-masking';
const MAX_CODE_POINTS = 200000;

export default function TextMasking() {
  const { trackToolRun } = useToolEvent(TOOL_ID);
  const { user } = useAuth();
  const currentUserId = user?.id || '';
  const fileInputRef = useRef(null);

  const [composition, setComposition] = useState({
    include_user_defaults: true,
    preset_ids: ['preset.semi-project-equip', 'preset.semi-process-recipe'],
    policy_ids: [],
    policy: {
      version: '1.0',
      rules: [],
      enable_text_llm: true,
      enable_vision_llm: false,
      padding_px: 4,
    },
  });

  const [inputText, setInputText] = useState(SYNTHETIC_TEXT_SAMPLES[0].text);
  const [maskStyle, setMaskStyle] = useState('category_tag');
  const [busy, setBusy] = useState(false);
  const [runError, setRunError] = useState('');
  const [copyStatus, setCopyStatus] = useState('');

  // Last evaluated snapshot (`analyzedText` prevents offset drift if user hasn't re-run yet)
  const [analyzedText, setAnalyzedText] = useState('');
  const [apiResult, setApiResult] = useState(null);
  const [detections, setDetections] = useState([]);
  const [activeIdSet, setActiveIdSet] = useState(() => new Set());
  const [humanReviewed, setHumanReviewed] = useState(false);
  const [detectOnlyMode, setDetectOnlyMode] = useState(false);

  // Manual span addition state
  const [manualPhrase, setManualPhrase] = useState('');
  const [manualCategory, setManualCategory] = useState('manual_redaction');

  const inputCodePointLen = useMemo(() => countCodePoints(inputText), [inputText]);
  const isStaleSinceRun = Boolean(apiResult && analyzedText !== inputText);

  const handleCompositionChange = useCallback((nextComp) => {
    setComposition(nextComp);
  }, []);

  useEffect(() => {
    setApiResult(null);
    setDetections([]);
    setActiveIdSet(new Set());
    setHumanReviewed(false);
    setRunError('');
    setCopyStatus('');
  }, [currentUserId]);

  const handleLoadSample = (sample) => {
    setInputText(sample.text);
    setApiResult(null);
    setDetections([]);
    setActiveIdSet(new Set());
    setHumanReviewed(false);
    setRunError('');
    setCopyStatus('');
  };

  const handleLocalTextFile = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      setRunError('텍스트 파일은 2MB 이하(.txt, .md, .log, .json, .csv)만 불러올 수 있습니다.');
      return;
    }
    const content = await file.text();
    if (countCodePoints(content) > MAX_CODE_POINTS) {
      setRunError(`입력 텍스트는 최대 ${MAX_CODE_POINTS.toLocaleString()}자(유니코드 코드포인트)까지 지원합니다.`);
      return;
    }
    setInputText(content);
    setApiResult(null);
    setDetections([]);
    setActiveIdSet(new Set());
    setHumanReviewed(false);
    setRunError('');
  };

  const executeMasking = async (detectOnly = false) => {
    if (!inputText.trim()) {
      setRunError('마스킹 또는 탐지할 텍스트를 입력해 주세요.');
      return;
    }
    if (inputCodePointLen > MAX_CODE_POINTS) {
      setRunError(`입력 텍스트 길이(${inputCodePointLen.toLocaleString()}자)가 최대 한도(${MAX_CODE_POINTS.toLocaleString()}자)를 초과했습니다.`);
      return;
    }
    setBusy(true);
    setRunError('');
    setCopyStatus('');
    setHumanReviewed(false);
    setDetectOnlyMode(detectOnly);

    try {
      const payload = {
        text: inputText,
        include_user_defaults: composition.include_user_defaults,
        preset_ids: composition.preset_ids,
        policy_ids: composition.policy_ids,
        policy: composition.policy,
        mask_style: maskStyle,
      };
      const res = detectOnly
        ? await textMaskingApi.detectText(payload)
        : await textMaskingApi.maskText(payload);

      if (!res || res.requires_review !== true || !['completed', 'partial'].includes(res.status)) {
        throw new Error('서버 마스킹 응답 계약 검증에 실패했습니다.');
      }

      const detList = Array.isArray(res.detections) ? res.detections : [];
      setAnalyzedText(inputText);
      setApiResult(res);
      setDetections(detList);
      setActiveIdSet(new Set(detList.map((d) => d.id)));
      trackToolRun();
    } catch (err) {
      setRunError(err.message || '텍스트 마스킹 실행 중 오류가 발생했습니다.');
      setApiResult(null);
      setDetections([]);
      setActiveIdSet(new Set());
    } finally {
      setBusy(false);
    }
  };

  const toggleDetection = (detId) => {
    setHumanReviewed(false);
    setActiveIdSet((prev) => {
      const next = new Set(prev);
      if (next.has(detId)) next.delete(detId);
      else next.add(detId);
      return next;
    });
  };

  const setAllDetectionsActive = (active) => {
    setHumanReviewed(false);
    if (active) {
      setActiveIdSet(new Set(detections.map((d) => d.id)));
    } else {
      setActiveIdSet(new Set());
    }
  };

  const handleAddManualPhrase = () => {
    const phrase = manualPhrase;
    if (!phrase || !phrase.trim() || !analyzedText) return;
    const target = phrase.trim();
    const matches = [];
    let fromIdx = 0;
    while (fromIdx <= analyzedText.length) {
      const found = analyzedText.indexOf(target, fromIdx);
      if (found < 0) break;
      const uStart = found;
      const uEnd = found + target.length;
      const cpStart = utf16IndexToCodePointIndex(analyzedText, uStart);
      const cpEnd = utf16IndexToCodePointIndex(analyzedText, uEnd);
      const id = `manual-${Date.now()}-${found}`;
      matches.push({
        id,
        start: cpStart,
        end: cpEnd,
        utf16_start: uStart,
        utf16_end: uEnd,
        length: cpEnd - cpStart,
        category: manualCategory.trim() || 'manual_redaction',
        categories: [manualCategory.trim() || 'manual_redaction'],
        rule_ids: ['manual.reviewer'],
        sources: ['manual'],
        replacement: formatMaskReplacement(manualCategory, cpEnd - cpStart, maskStyle),
        whole_segment_fallback: false,
      });
      fromIdx = uEnd;
    }
    if (matches.length === 0) {
      setRunError(`원본 텍스트에서 '${target}' 문자열을 찾을 수 없습니다.`);
      return;
    }
    setRunError('');
    setHumanReviewed(false);
    setDetections((prev) => [...prev, ...matches]);
    setActiveIdSet((prev) => {
      const next = new Set(prev);
      for (const m of matches) next.add(m.id);
      return next;
    });
    setManualPhrase('');
  };

  const finalMaskedOutput = useMemo(() => {
    if (!apiResult || detectOnlyMode) return '';
    return recomputeMaskedTextFromEnd(analyzedText, detections, activeIdSet, maskStyle);
  }, [apiResult, detectOnlyMode, analyzedText, detections, activeIdSet, maskStyle]);

  const highlightFragments = useMemo(
    () => buildHighlightFragments(analyzedText, detections, activeIdSet),
    [analyzedText, detections, activeIdSet]
  );

  const handleCopyMasked = async () => {
    if (!humanReviewed || !finalMaskedOutput || isStaleSinceRun) return;
    await navigator.clipboard?.writeText(finalMaskedOutput);
    setCopyStatus('검토 완료된 마스킹 결과를 클립보드에 복사했습니다.');
    setTimeout(() => setCopyStatus(''), 2600);
  };

  const handleDownloadMasked = () => {
    if (!humanReviewed || !finalMaskedOutput || isStaleSinceRun) return;
    const blob = new Blob([finalMaskedOutput], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'masked-output.txt';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <ToolLayout
      title="AI Text Masking"
      description="Regex·Keyword·Context·Semantic 하이브리드 보안 정책 기반 개인정보 및 기술정보 텍스트 마스킹·검토 도구"
      toolId={TOOL_ID}
      wide
    >
      <div className="tool-text-masking-root">
        {/* Mandatory Safety Boundary Banner */}
        <div className="tool-text-masking-banner" role="region" aria-label="보안 및 수동 검토 안내">
          <div>
            <span className="tool-text-masking-banner-strong">⚠️ 보안 검토 필수 (`requires_review=true`): </span>
            자동 탐지(정규식·키워드·컨텍스트·Semantic AI)는 보조 수단이며 외부 반출·공유 안전성을 자동 보증하지 않습니다.
            원문과 결과는 서버 DB나 로그에 저장되지 않으며, 복사·저장 전 반드시 누락 여부를 직접 확인하세요.
          </div>
          <span className="tb-badge ok">ToolBox Backend 직접 처리 · 원문 무저장(`no-store`)</span>
        </div>

        {/* Shared Security Policy Selector, Preset Composer & Personal Policy CRUD */}
        <MaskingPolicyPanel
          key={currentUserId || 'anon'}
          onCompositionChange={handleCompositionChange}
          showImageOptions={false}
        />

        {/* Sample Loader & Execution Controls */}
        <div className="tb-card tool-text-masking-pane">
          <div className="tool-text-masking-toolbar">
            <div className="tool-text-masking-row">
              <span className="tool-text-masking-meta">가상 반도체 예제 불러오기:</span>
              {SYNTHETIC_TEXT_SAMPLES.map((sample) => (
                <button
                  key={sample.id}
                  type="button"
                  className="tb-btn"
                  data-testid={`sample-btn-${sample.id}`}
                  onClick={() => handleLoadSample(sample)}
                >
                  {sample.label}
                </button>
              ))}
            </div>

            <div className="tool-text-masking-row">
              <label htmlFor="tm-mask-style" className="tool-text-masking-meta">
                치환 표기 형식:
              </label>
              <select
                id="tm-mask-style"
                data-testid="mask-style-select"
                className="tb-btn"
                value={maskStyle}
                onChange={(e) => setMaskStyle(e.target.value)}
              >
                <option value="category_tag">[MASKED:CATEGORY] 태그</option>
                <option value="redact_blocks">████████ 블록 가림</option>
                <option value="fixed_redacted">[REDACTED] 단일 표기</option>
              </select>

              <input
                ref={fileInputRef}
                type="file"
                accept=".txt,.md,.log,.json,.csv"
                hidden
                onChange={handleLocalTextFile}
              />
              <button type="button" className="tb-btn" onClick={() => fileInputRef.current?.click()}>
                📂 텍스트 파일 읽기
              </button>
              <button
                type="button"
                className="tb-btn"
                data-testid="clear-input-btn"
                onClick={() => {
                  setInputText('');
                  setApiResult(null);
                  setDetections([]);
                  setActiveIdSet(new Set());
                  setHumanReviewed(false);
                  setRunError('');
                }}
              >
                비우기
              </button>
            </div>
          </div>

          {runError && (
            <div className="tb-alert error" role="alert" data-testid="text-masking-error">
              {runError}
            </div>
          )}

          {isStaleSinceRun && (
            <div className="tb-alert warn" role="status">
              입력 원문이 마지막 마스킹 실행 이후 수정되었습니다. 최신 원문 기준으로 다시 [텍스트 마스킹 실행]을 눌러 주세요.
            </div>
          )}

          <div className="tool-text-masking-workspace-grid">
            {/* Left: Input Text */}
            <div className="tool-text-masking-pane">
              <div className="tool-text-masking-pane-head">
                <h2 className="tool-text-masking-pane-title">1. 원문 텍스트 입력</h2>
                <span className="tool-text-masking-meta">
                  {inputCodePointLen.toLocaleString()} / {MAX_CODE_POINTS.toLocaleString()} chars
                </span>
              </div>
              <textarea
                aria-label="마스킹할 원문 텍스트"
                data-testid="text-masking-input"
                className="tool-text-masking-textarea"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder="개인정보 또는 기술정보가 포함된 텍스트를 붙여넣으세요. (서버 로그 및 DB에 저장되지 않습니다)"
              />
              <div className="tool-text-masking-toolbar">
                <span className="tool-text-masking-meta">
                  한국어 · 멀티라인 · 마크다운/코드 · 이모지(UTF-16 서로게이트) 정확 오프셋 지원
                </span>
                <div className="tool-text-masking-row">
                  <button
                    type="button"
                    className="tb-btn"
                    data-testid="run-detect-only-btn"
                    disabled={busy || !inputText.trim()}
                    onClick={() => executeMasking(true)}
                  >
                    🔍 탐지만 실행
                  </button>
                  <button
                    type="button"
                    className="tb-btn tb-btn-primary"
                    data-testid="run-text-masking-btn"
                    disabled={busy || !inputText.trim()}
                    onClick={() => executeMasking(false)}
                  >
                    {busy ? '마스킹 분석 중…' : '🛡️ 텍스트 마스킹 실행'}
                  </button>
                </div>
              </div>
            </div>

            {/* Right: Masked Result Output */}
            <div className="tool-text-masking-pane">
              <div className="tool-text-masking-pane-head">
                <h2 className="tool-text-masking-pane-title">2. 마스킹 결과 미리보기</h2>
                {apiResult && (
                  <div className="tool-text-masking-row">
                    <span
                      className={`tb-badge ${apiResult.status === 'completed' ? 'ok' : 'warn'}`}
                      data-testid="masking-result-status"
                    >
                      상태: {apiResult.status}
                    </span>
                    <span className="tb-badge" data-testid="masking-detection-count">
                      활성 {activeIdSet.size} / 탐지 {detections.length}건
                    </span>
                    <span className="tb-badge">{apiResult.elapsed_ms} ms</span>
                  </div>
                )}
              </div>

              <textarea
                aria-label="마스킹된 결과 텍스트"
                data-testid="text-masking-output"
                className="tool-text-masking-output-area"
                readOnly
                value={
                  !apiResult
                    ? ''
                    : detectOnlyMode
                    ? '[탐지 전용 모드] 하단 하이라이트 및 탐지 목록에서 오프셋과 규칙 매칭 결과를 확인하세요.'
                    : finalMaskedOutput
                }
                placeholder="[텍스트 마스킹 실행]을 클릭하면 탐지 구간이 치환된 결과가 여기에 표시됩니다."
              />

              {copyStatus && (
                <div className="tb-alert ok" role="status" data-testid="copy-success-alert">
                  {copyStatus}
                </div>
              )}

              <div className="tool-text-masking-gate-bar">
                <label className="tool-text-masking-gate-check">
                  <input
                    type="checkbox"
                    data-testid="human-review-checkbox"
                    disabled={!apiResult || detectOnlyMode || isStaleSinceRun}
                    checked={humanReviewed}
                    onChange={(e) => setHumanReviewed(e.target.checked)}
                  />
                  <span>탐지 항목·경고 메시지 및 미탐지 가능성을 사람이 직접 검토했습니다.</span>
                </label>

                <div className="tool-text-masking-row">
                  <button
                    type="button"
                    className="tb-btn tb-btn-primary"
                    data-testid="copy-masked-btn"
                    disabled={!humanReviewed || !finalMaskedOutput || isStaleSinceRun}
                    onClick={handleCopyMasked}
                  >
                    📋 마스킹 결과 복사
                  </button>
                  <button
                    type="button"
                    className="tb-btn"
                    data-testid="download-masked-btn"
                    disabled={!humanReviewed || !finalMaskedOutput || isStaleSinceRun}
                    onClick={handleDownloadMasked}
                  >
                    💾 TXT 다운로드
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Review & Interactive Detection Inspector */}
        {apiResult && (
          <section className="tb-card tool-text-masking-review-card" aria-label="탐지 구간 상세 검토" data-testid="review-inspector-section">
            <div className="tool-text-masking-pane-head">
              <div>
                <h2 className="tool-text-masking-pane-title">
                  3. 탐지 구간 하이라이트 검토 및 개별 조정 ({detections.length}건)
                </h2>
                <span className="tool-text-masking-meta">
                  적용된 정책 레이어: {(apiResult.policy_sources || []).join(' → ')} · 입력 SHA-256:{' '}
                  {apiResult.text_meta?.sha256?.slice(0, 16)}…
                </span>
              </div>
              <div className="tool-text-masking-row">
                <button type="button" className="tb-btn" onClick={() => setAllDetectionsActive(true)}>
                  전체 마스킹 적용
                </button>
                <button type="button" className="tb-btn" onClick={() => setAllDetectionsActive(false)}>
                  전체 해제
                </button>
              </div>
            </div>

            {/* Warnings Alert when status === 'partial' */}
            {apiResult.warnings?.length > 0 && (
              <div className="tb-alert warn" role="alert" data-testid="masking-warnings-alert">
                <strong>⚠️ 부분 완료(`status=partial`) — 자동 반출 차단 대상:</strong>
                <ul>
                  {apiResult.warnings.map((w) => (
                    <li key={w}>
                      <code>{w}</code> — {WARNING_LABELS[w] || '일부 탐지 단계에 경고가 발생했습니다. 원문을 반드시 정밀 검토하세요.'}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Visual Inline Highlight over Original Text */}
            <div>
              <div className="tool-text-masking-meta">
                원문 하이라이트 (클릭하여 개별 마스킹 포함/제외 전환 · 빨간색: 결정론 규칙 · 파란색: Semantic AI):
              </div>
              <div className="tool-text-masking-highlight-box" data-testid="highlight-preview-box">
                {highlightFragments.map((frag) => {
                  if (frag.type === 'plain') {
                    return <React.Fragment key={frag.key}>{frag.text}</React.Fragment>;
                  }
                  const det = frag.detection;
                  const isSemanticOnly =
                    Array.isArray(det.sources) &&
                    det.sources.includes('text_llm') &&
                    !det.sources.includes('rule');
                  const hitClass = [
                    'tool-text-masking-hit',
                    isSemanticOnly ? 'semantic' : '',
                    !frag.isActive ? 'inactive' : '',
                  ]
                    .filter(Boolean)
                    .join(' ');
                  return (
                    <span
                      key={frag.key}
                      role="button"
                      tabIndex={0}
                      className={hitClass}
                      title={`[${det.category}] 규칙: ${(det.rule_ids || []).join(', ')} | 오프셋 cp[${det.start},${det.end}) utf16[${det.utf16_start},${det.utf16_end})`}
                      onClick={() => toggleDetection(det.id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          toggleDetection(det.id);
                        }
                      }}
                    >
                      {frag.text}
                    </span>
                  );
                })}
              </div>
            </div>

            {/* Manual Redaction Addition */}
            <div className="tool-text-masking-manual-bar">
              <strong className="tool-text-masking-meta">수동 마스킹 어구 추가:</strong>
              <input
                aria-label="수동으로 추가 마스킹할 원문 문자열"
                data-testid="manual-phrase-input"
                className="tool-text-masking-manual-input"
                value={manualPhrase}
                onChange={(e) => setManualPhrase(e.target.value)}
                placeholder="자동 탐지에서 누락된 민감 문자열을 입력하면 모든 일치 구간을 마스킹합니다."
              />
              <input
                aria-label="수동 마스킹 카테고리"
                className="tool-text-masking-inline-cat tb-btn"
                value={manualCategory}
                onChange={(e) => setManualCategory(e.target.value)}
                placeholder="manual_redaction"
              />
              <button
                type="button"
                className="tb-btn"
                data-testid="add-manual-phrase-btn"
                disabled={!manualPhrase.trim()}
                onClick={handleAddManualPhrase}
              >
                + 수동 구간 추가
              </button>
            </div>

            {/* Detailed Detection Table */}
            <div className="tool-text-masking-detection-list" data-testid="detections-list">
              {detections.length === 0 ? (
                <p className="tool-text-masking-meta">현재 선택된 정책으로 탐지된 민감 구간이 없습니다.</p>
              ) : (
                detections.map((det) => {
                  const checked = activeIdSet.has(det.id);
                  const matchedSlice = analyzedText.slice(det.utf16_start, det.utf16_end);
                  return (
                    <div
                      key={det.id}
                      className={`tool-text-masking-detection-item ${checked ? '' : 'excluded'}`}
                      data-testid={`detection-row-${det.id}`}
                    >
                      <div className="tool-text-masking-detection-left">
                        <input
                          type="checkbox"
                          aria-label={`${det.id} 마스킹 포함 여부`}
                          checked={checked}
                          onChange={() => toggleDetection(det.id)}
                        />
                        <span className="tb-badge warn">{det.category}</span>
                        {(det.sources || []).map((src) => (
                          <span key={src} className={`tb-badge ${src === 'text_llm' ? '' : 'ok'}`}>
                            {src === 'text_llm' ? 'Semantic LLM' : src === 'manual' ? '수동 추가' : '결정론 Rule'}
                          </span>
                        ))}
                        {det.whole_segment_fallback && (
                          <span className="tb-badge warn" title="정확 부분 문자열 불확실로 세그먼트 전체를 보수적으로 마스킹함">
                            전체 세그먼트 보호
                          </span>
                        )}
                        <code className="tool-text-masking-snippet">{matchedSlice}</code>
                      </div>

                      <div className="tool-text-masking-row">
                        <span className="tool-text-masking-meta">
                          규칙: {(det.rule_ids || []).join(', ')} · cp[{det.start}:{det.end}] · utf16[{det.utf16_start}:
                          {det.utf16_end}]
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </section>
        )}
      </div>
    </ToolLayout>
  );
}
