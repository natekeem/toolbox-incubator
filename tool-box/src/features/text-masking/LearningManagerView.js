import React, { useCallback, useEffect, useState } from 'react';
import maskingPolicyApi from '../../api/maskingPolicyApi';
import { useAuth } from '../../auth/AuthContext';

import { ruleTypes } from '../masking-policy/PolicyDetails';
import { CATEGORY_KO_NAMES } from './textMaskingUtils';
import './LearningManager.css';

const states = {
  recorded: '대기 중', candidate_generated: '대기 중', pending: '대기 중',
  in_review: '검토 중', tested: '테스트 완료', approved: '승인 · 반영',
  rejected: '반려', rolled_back: '롤백', reviewed: '검토 완료',
};
const expected = {
  false_positive: '원문 유지', false_negative: '마스킹', repeated_miss: '같은 형식 전체 마스킹',
  wrong_category: '카테고리 수정', span_boundary_error: '마스킹 범위 조정',
};
const typeName = item => FEEDBACK_TYPES.find(type => type.id === item?.feedback_type)?.label || item?.feedback_type;
const date = value => value?.slice(0, 10);
const stageOf = status => ['recorded', 'candidate_generated', 'pending'].includes(status) ? '대기 중'
  : ['in_review', 'tested'].includes(status) ? '검토 중' : '완료';
const source = fb => fb.detector_engine === 'image-layout' ? '이미지' : '텍스트·표';
const scopeName = fb => fb.scope === 'personal' ? '개인' : '전사 제안';
const exampleShape = shape => shape.replace(/\[(UPPER|LOWER|DIGIT|KO|SYM):(\d+)\]/g,
  (_, kind, size) => ({ UPPER: 'A', LOWER: 'a', DIGIT: '0', KO: '가', SYM: '◇' })[kind].repeat(Math.min(12, +size)) + (+size > 12 ? '…' : ''));
const method = rule => ruleTypes[rule?.type]?.[0] || rule?.type || (rule?.title ? '내장 탐지기' : '미기록');
const ruleName = rule => rule?.title || CATEGORY_KO_NAMES[rule?.category] || rule?.category || '미기록';
const condition = rule => [rule?.values?.join(', '), rule?.pattern, rule?.instruction].filter(Boolean).join(' · ');
const shapeLabel = shape => shape.replace(/\[(UPPER|LOWER|DIGIT|KO|SYM):(\d+)\]/g,
  (_, kind, size) => ({ UPPER: '영문 대문자', LOWER: '영문 소문자', DIGIT: '숫자', KO: '한글', SYM: '기호' })[kind] + ' ' + size + '자');
const emptyTests = { positive: '', negative: '' };
const lines = value => value.split(/\r?\n/).map(v => v.trim()).filter(Boolean);
function testPayload(draft) {
  const positive = lines(draft.positive);
  const negative = lines(draft.negative);
  if (positive.length > 15 || negative.length > 15 || [...positive, ...negative].some(v => Array.from(v).length > 256)) {
    throw new Error('테스트 데이터는 항목별 15줄, 한 줄에 256자까지 입력할 수 있습니다.');
  }
  return { positive_examples: positive, negative_examples: negative };
}

function TestFields({ draft, change, disabled }) {
  return <div className="lf-test-fields">
    {['positive', 'negative'].map(key => <label key={key}>
      {key === 'positive' ? '탐지할 값' : '제외할 값'} <small>{lines(draft[key]).length}/15</small>
      <textarea rows={3} disabled={disabled} value={draft[key]} data-testid={'lf-' + key}
        placeholder="가상 예시를 한 줄에 하나씩" onChange={e => change({ ...draft, [key]: e.target.value })} />
    </label>)}
  </div>;
}

function Comparison({ original, candidate, creating, related }) {
  const proposed = candidate?.rule_v2;
  const change = {
    false_negative: ['탐지 누락', '마스킹'], repeated_miss: ['반복 누락', '동일 형식 마스킹'],
    false_positive: ['과다 마스킹', '원문 유지'], wrong_category: ['분류 오류', '분류 수정'],
    span_boundary_error: ['범위 오류', '범위 조정'],
  }[related.feedback_type] || ['현재 기준', '추가 탐지'];
  const target = creating ? (related.scope === 'personal' ? '개인 보완 정책 생성' : '전사 필수 보완 정책 생성') : '기존 정책에 규칙 추가';
  return <>
    <div className="lf-compare">
      {[original, proposed].map((rule, index) => <div key={index}>
        <strong>{index ? 'TO BE' : 'AS IS'}</strong>
        <p>{index ? (proposed ? target : '수동 검토') : related.title}</p>
        <mark>{index ? '목표 · ' : '신고 · '}{change[index]}</mark>
        {rule && <strong>{method(rule)}</strong>}
        {condition(rule) && <code>{condition(rule)}</code>}
        {rule?.negative_context_terms?.length > 0 && <small>제외 · {rule.negative_context_terms.join(', ')}</small>}
      </div>)}
    </div>
    {proposed && related.feedback_type === 'false_positive' && <p className="lf-warning">규칙 추가만으로 기존 오탐이 해제되지는 않습니다.</p>}
  </>;
}

const FEEDBACK_TYPES = [
  { id: 'false_negative', label: '탐지 누락 (미탐)' },
  { id: 'false_positive', label: '오탐 (정상 문구 과마스킹)' },
  { id: 'wrong_category', label: '카테고리 분류 오류' },
  { id: 'span_boundary_error', label: '마스킹 범위(경계) 오류' },
  { id: 'repeated_miss', label: '동일 유형 반복 누락' },
  { id: 'user_rule_proposal', label: '사용자 정의 규칙 제안' },
  { id: 'llm_rule_proposal', label: 'AI 보조 규칙 후보 제안' },
];

export default function LearningManagerView({ initialFeedbackDraft, onClearDraft, onPoliciesChanged, adminView = false, onOpenAdmin, onOpenMine }) {
  const { user } = useAuth();
  const [dashboard, setDashboard] = useState({
    feedbacks: [],
    candidates: [],
    policy_versions: [],
  });
  const [screen, setScreen] = useState(initialFeedbackDraft && !adminView ? 'new' : 'list');
  const [selectedId, setSelectedId] = useState('');
  const [stage, setStage] = useState('전체');
  const [query, setQuery] = useState('');
  const [catalog, setCatalog] = useState({});
  const [loading, setLoading] = useState(true);
  const [savedPolicies, setSavedPolicies] = useState([]);
  const [testDraft, setTestDraft] = useState(emptyTests);
  const [trial, setTrial] = useState(null);
  const [testedDraft, setTestedDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  // Feedback submission form
  const [feedbackType, setFeedbackType] = useState(initialFeedbackDraft?.feedback_type || 'false_negative');
  const [category, setCategory] = useState(initialFeedbackDraft?.category || 'project_id');
  const [ephemeralToken, setEphemeralToken] = useState(initialFeedbackDraft?.ephemeral_token || '');
  const [prefixLabel, setPrefixLabel] = useState(initialFeedbackDraft?.prefix_label || '');
  const [relatedRuleId, setRelatedRuleId] = useState(initialFeedbackDraft?.related_rule_id || '');
  const [targetPolicyId, setTargetPolicyId] = useState(initialFeedbackDraft?.policy_id || '');
  const [scope, setScope] = useState(initialFeedbackDraft?.scope || 'personal');
  const [companyPolicies, setCompanyPolicies] = useState([]);
  const isAdmin = user?.role === 'admin';
  const [explicitConsent, setExplicitConsent] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [dash, pols, library] = await Promise.all([
        maskingPolicyApi.getLearningDashboard(adminView),
        maskingPolicyApi.listSavedPolicies(),
        maskingPolicyApi.getPolicyCatalog(),
      ]);
      setCatalog(library);
      const feedbacks = new Map(dash.feedbacks.map(item => [item.id, item]));
      const candidates = new Map(dash.candidates.map(item => [item.id, item]));
      let page = dash;
      for (let offset = 100; page.feedbacks.length === 100; offset += 100) {
        page = await maskingPolicyApi.getLearningDashboard(adminView, offset);
        const before = feedbacks.size;
        page.feedbacks.forEach(item => feedbacks.set(item.id, item));
        page.candidates.forEach(item => candidates.set(item.id, item));
        if (feedbacks.size === before) break;
      }
      setDashboard({ ...dash, feedbacks: [...feedbacks.values()], candidates: [...candidates.values()] });
      const pList = Array.isArray(pols?.policies) ? pols.policies : [];
      setSavedPolicies(pList);
      setCompanyPolicies([...(pols?.shared_policies || []), ...(pols?.corporate_policies || [])]);
    } catch (err) {
      setErrorMsg(err.message || '학습 및 피드백 현황을 불러오지 못했습니다.');
    } finally {
      setLoading(false);
    }
  }, [adminView]);

  useEffect(() => {
    loadAll();
  }, [loadAll, user?.id]);

  useEffect(() => {
    if (initialFeedbackDraft && !adminView) {
      setScreen('new');
      setFeedbackType(initialFeedbackDraft.feedback_type || 'false_negative');
      setCategory(initialFeedbackDraft.category || 'project_id');
      setEphemeralToken(initialFeedbackDraft.ephemeral_token || '');
      setPrefixLabel(initialFeedbackDraft.prefix_label || '');
      setRelatedRuleId(initialFeedbackDraft.related_rule_id || '');
      setTargetPolicyId(initialFeedbackDraft.policy_id || '');
      setScope(initialFeedbackDraft.scope || 'personal');
    }
  }, [initialFeedbackDraft, adminView]);

  const handleSubmitFeedback = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const created = await maskingPolicyApi.submitLearningFeedback({
        feedback_type: feedbackType,
        scope,
        category: category.trim() || 'custom_sensitive',
        related_rule_id: relatedRuleId.trim(),
        policy_id: targetPolicyId,
        ephemeral_token: ephemeralToken.trim(),
        minimized_context: prefixLabel.trim() ? { prefix_label: prefixLabel.trim() } : {},
        explicit_consent: explicitConsent,
        retention_days: 7,
        auto_generate_candidate: true,
        ...testPayload(testDraft),
      });
      setEphemeralToken('');
      setExplicitConsent(false);
      setRelatedRuleId('');
      setScope('personal');
      setTargetPolicyId('');
      setPrefixLabel('');
      setQuery('');
      setStage('전체');
      setTestDraft(emptyTests);
      setScreen('list');
      if (typeof onClearDraft === 'function') onClearDraft();
      await loadAll();
      setStatusMsg(
        created.candidate ? '개선 요청을 접수하고 규칙 후보를 만들었습니다.' : '수동 검토로 접수했습니다. 생성된 규칙이 없어 테스트를 실행하지 않았습니다.'
      );
    } catch (err) {
      setErrorMsg(err.message || '피드백 저장에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const handleReviewCandidate = async (cand, action) => {
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const updated = await maskingPolicyApi.reviewLearningCandidate(cand.id, {
        action,
        target_policy_id: cand.target_policy_id || null,
        review_note: action === 'approve' ? '관리자 검토 페이지에서 승인' : '',
        ...(action === 'test' ? testPayload(testDraft) : {}),
      });
      if (action === 'test') setTestedDraft(testDraft);
      await loadAll();
      if (typeof onPoliciesChanged === 'function') onPoliciesChanged();
      setStatusMsg(
        action === 'approve'
          ? `규칙 후보 '${updated.rule_v2.id}'이(가) 승인되어 정책 v${updated.applied_policy_version}에 반영되었습니다.`
          : ({ reject: '후보를 반려했습니다.', start_review: '검토를 시작했습니다.', test: '합성 예시 테스트 결과를 기록했습니다.' })[action]
      );
    } catch (err) {
      setErrorMsg(err.message || '후보 처리에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const handleRollback = async (cand) => {
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      await maskingPolicyApi.rollbackLearningCandidate(cand.id);
      await loadAll();
      if (typeof onPoliciesChanged === 'function') onPoliciesChanged();
      setStatusMsg(`적용되었던 규칙 '${cand.rule_v2.id}'을(를) 이전 정책 버전으로 안전하게 롤백했습니다.`);
    } catch (err) {
      setErrorMsg(err.message || '롤백에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const byId = new Map(dashboard.candidates.map(item => [item.id, item]));
  const presets = catalog.presets || [];
  const policyNames = new Map([...presets, ...savedPolicies, ...companyPolicies].map(item => [item.id, item.title]));
  policyNames.set('policy.default', '기본 보안 정책');
  const rows = dashboard.feedbacks.map(fb => {
    const candidate = byId.get(fb.candidate_id);
    const status = candidate?.status || fb.status;
    const baseline = catalog.default_pii_catalog?.some(rule => rule.id === fb.related_rule_id);
    const title = fb.policy_title || policyNames.get(fb.policy_id) || fb.policy_id || (baseline ? '기본 보안 정책' : '정책 미지정');
    return { ...fb, candidate, status, title, stage: stageOf(status) };
  });
  const related = rows.find(row => row.id === selectedId);
  const cand = related?.candidate;
  const original = related?.related_rule_id && [
    ...(catalog.default_pii_catalog || []), ...presets.flatMap(item => item.rules_v2 || []),
  ].find(rule => rule.id === related.related_rule_id);
  const report = trial || cand?.test_report;
  const recording = adminView && related?.stage !== '완료';
  const hasTests = !!(testDraft.positive.trim() || testDraft.negative.trim());
  const dirty = testDraft !== testedDraft && hasTests;
  const runTests = async () => {
    if (recording) return handleReviewCandidate(cand, 'test');
    setBusy(true);
    setErrorMsg('');
    try {
      const result = await maskingPolicyApi.testRuleCandidate({ rule: cand.rule_v2, ...testPayload(testDraft) });
      setTrial(result);
      setTestedDraft(testDraft);
    } catch (err) {
      setErrorMsg(err.message || '테스트 실패');
    } finally {
      setBusy(false);
    }
  };
  const passed = report?.positive_total && report?.negative_total &&
    report.positive_matched === report.positive_total && !report.false_positive_count;
  const creating = cand && !cand.pre_apply_policy_version && !related.policy_title &&
    (!related.policy_id || related.policy_id === 'policy.default' || presets.some(item => item.id === related.policy_id));
  const matching = rows.filter(row => [row.title, row.category, row.related_rule_id, typeName(row),
    source(row), scopeName(row), states[row.status], date(row.created_at), row.candidate?.owner_name]
    .join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  const visible = matching.filter(row => stage === '전체' || row.stage === stage);
  const show = (next, id = '') => {
    setStatusMsg('');
    setErrorMsg('');
    setSelectedId(id);
    setTestDraft(emptyTests);
    setTrial(null);
    setTestedDraft(null);
    setScreen(next);
    if (screen === 'new') {
      onClearDraft?.();
      setEphemeralToken('');
      setRelatedRuleId('');
      setScope('personal');
      setTargetPolicyId('');
      setPrefixLabel('');
      setExplicitConsent(false);
    }
  };
  const complete = async () => {
    setBusy(true);
    setErrorMsg('');
    try {
      await maskingPolicyApi.completeLearningFeedback(related.id);
      await loadAll();
      setStatusMsg('정책 변경 없이 검토를 완료했습니다.');
    } catch (err) {
      setErrorMsg(err.message || '완료 처리에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="tm-learning-root lf" data-testid="learning-manager-view">
      <header className="lf-header">
        <div>
          <h2>{adminView ? '관리자 개선 요청 검토' : '내 개선 요청'}</h2>
          <p>{screen === 'list' ? '접수 내역을 선택하면 문제 사례와 개선안, 처리 결과를 확인할 수 있습니다.'
            : screen === 'new' ? '제출한 사례는 검토 후 탐지 규칙 개선에 사용됩니다.' : typeName(related)}</p>
        </div>
        <div className="tm-card-actions">
          {screen !== 'list' ? <button type="button" className="tb-btn" disabled={busy} onClick={() => show('list')}>← 접수 목록</button> : <>
            {isAdmin && <button type="button" className="tb-btn" onClick={adminView ? onOpenMine : onOpenAdmin}>
              {adminView ? '내 개선 요청으로 돌아가기' : '관리자 검토 페이지'}
            </button>}
            {!adminView && <button type="button" className="tb-btn tb-btn-primary" onClick={() => show('new')}>새 개선 요청</button>}
          </>}
        </div>
      </header>
      {errorMsg && (
        <div className="tb-alert error" role="alert">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div className="tb-alert ok" role="status" data-testid="learning-status-alert">
          {statusMsg}
        </div>
      )}

      {screen === 'list' && <section className="lf-panel">
        <div className="lf-tools">
          <div className="lf-tabs" role="group" aria-label="처리 상태">
            {['전체', '대기 중', '검토 중', '완료'].map(key => <button type="button" key={key}
              aria-pressed={stage === key} onClick={() => setStage(key)}>{key}
              <b>{key === '전체' ? matching.length : matching.filter(row => row.stage === key).length}</b></button>)}
          </div>
          <input type="search" aria-label="이력 검색" placeholder="정책, 유형, 규칙 ID, 날짜 검색" value={query} onChange={e => setQuery(e.target.value)} />
        </div>
        <div className="lf-table-wrap" data-testid="lf-feedback-history">
          <table aria-label="개선 요청 접수 목록">
            <thead><tr>{['접수일', '출처', '요청 유형', '접수 정책 · 카테고리', '개선안', '처리 상태', ''].map(name => <th key={name}>{name}</th>)}</tr></thead>
            <tbody>{visible.map(row => <tr key={row.id} onClick={() => show('detail', row.id)}>
              <td>{date(row.created_at)}</td><td>{source(row)}<small>{scopeName(row)}</small></td>
              <td><button type="button">{typeName(row)}</button>{adminView && <small>{row.candidate?.owner_name}</small>}</td>
              <td>{row.title}<small>{row.category}</small></td>
              <td>{row.candidate ? ruleTypes[row.candidate.rule_v2.type]?.[0] || row.candidate.rule_v2.type : '수동 검토'}</td>
              <td><span className="lf-state" data-state={row.status}>{states[row.status] || row.status}</span></td>
              <td aria-hidden="true">›</td>
            </tr>)}</tbody>
          </table>
          {!visible.length && <p className="lf-empty">{loading ? '접수 목록을 불러오는 중입니다.' : rows.length ? '조회 조건과 일치하는 요청이 없습니다.' : '접수된 요청이 없습니다.'}</p>}
        </div>
      </section>}
      {screen === 'new' && <div className="lf-grid">
        {!adminView && <form className="tm-subpanel" onSubmit={handleSubmitFeedback} data-testid="feedback-form">
          <h3 className="tm-pane-heading">새 개선 요청</h3>
          {relatedRuleId && <p>신고한 규칙 · {relatedRuleId}</p>}
          <p className="tm-muted-sm">
            예를 들어 <code>LOT-1234</code>는 문자와 숫자의 형식으로 기록됩니다. 주변 라벨에는 민감한 값을 넣지 마세요.
          </p>

          <div className="tm-two-col">
          <div className="tb-field">
            <label htmlFor="lf-type">피드백 유형</label>
            <select
              id="lf-type"
              data-testid="lf-type-select"
              value={feedbackType}
              onChange={(e) => setFeedbackType(e.target.value)}
            >
              {FEEDBACK_TYPES.map((ft) => (
                <option key={ft.id} value={ft.id}>
                  {ft.label}
                </option>
              ))}
            </select>
          </div>

          <label className="tb-field">제출 범위 <select value={scope} onChange={event => { setScope(event.target.value); setTargetPolicyId(''); }}>
            <option value="personal">내 정책 개선</option>
            <option value="global_proposal">관리자에게 전사 개선 요청</option>
          </select></label>
          </div>
          <div className="tm-two-col">
            <div className="tb-field">
              <label htmlFor="lf-cat">대상 카테고리</label>
              <input
                id="lf-cat"
                data-testid="lf-category-input"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="project_id / employee_id"
              />
            </div>
            <div className="tb-field">
              <label htmlFor="lf-pol">대상 정책</label>
              <select
                id="lf-pol"
                data-testid="lf-target-policy-select"
                value={targetPolicyId}
                onChange={(e) => setTargetPolicyId(e.target.value)}
              >
                <option value="">{scope === 'personal' ? '승인 시 내 보완 정책 생성' : '관리자 보완 정책 검토'}</option>
                {(targetPolicyId.startsWith('preset.') || targetPolicyId === 'policy.default') && <option value={targetPolicyId}>{targetPolicyId}</option>}
                {(scope === 'personal' ? savedPolicies : companyPolicies).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title} (v{p.version})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="tm-two-col">
            <div className="tb-field">
              <label htmlFor="lf-tok">패턴을 추출할 샘플 값</label>
              <input
                id="lf-tok"
                data-testid="lf-token-input"
                value={ephemeralToken}
                onChange={(e) => setEphemeralToken(e.target.value)}
                placeholder="예: LOT-GAA3-9910"
              />
            </div>
            <div className="tb-field">
              <label htmlFor="lf-lbl">주변 라벨 단서 (선택)</label>
              <input
                id="lf-lbl"
                data-testid="lf-prefix-input"
                value={prefixLabel}
                onChange={(e) => setPrefixLabel(e.target.value)}
                placeholder="예: 배치번호"
              />
            </div>
          </div>

          <h3>테스트 데이터 입력 <small>선택 · 생성된 규칙에 적용</small></h3>
          <TestFields draft={testDraft} change={setTestDraft} disabled={busy} />
          <label className="tm-inline-check">
            <input
              type="checkbox"
              checked={explicitConsent}
              onChange={(e) => setExplicitConsent(e.target.checked)}
            />
            <span className="tm-muted-sm">
              (선택) 최소화된 토큰을 서버 비밀키로 암호화하여 7일간만 보존하는 것에 명시적으로 동의합니다.
            </span>
          </label>

          <div className="tm-row-end">
            <button
              type="submit"
              className="tb-btn tb-btn-primary"
              data-testid="lf-submit-feedback-btn"
              disabled={busy}
            >
              개선 요청 제출
            </button>
          </div>
        </form>}

      </div>}
      {screen === 'detail' && related && <div className="lf-grid lf-detail" data-testid="lf-candidates-list">
        <section className="tm-subpanel">
          <header><h3>01　대상 탐지 기준</h3><span className="lf-state" data-state={related.status}>{states[related.status]}</span></header>
          <div className="lf-body">
            <dl>
              <dt>정책명</dt><dd>{related.title}{related.policy_id && /^\d+(\.\d+)*$/.test(related.policy_version) && ' · v' + related.policy_version}</dd>
              <dt>규칙명</dt><dd>{original ? ruleName(original) : '연결된 규칙 없음'}{original?.mandatory && ' · 필수'}</dd>
              {original && <><dt>탐지 방법</dt><dd>{method(original)}</dd></>}
              {condition(original) && <><dt>탐지 조건</dt><dd>{condition(original)}</dd></>}
              {related.related_rule_id && <><dt>규칙 ID</dt><dd><code>{related.related_rule_id}</code></dd></>}
              <dt>카테고리</dt><dd>{CATEGORY_KO_NAMES[related.category] || related.category}</dd>
            </dl>
          </div>
        </section>
        <section className="tm-subpanel">
          <header><h3>02　신고한 문제</h3><small>{date(related.created_at)} · {source(related)} · {scopeName(related)}</small></header>
          <div className="lf-body">
            <dl>
              <dt>신고 유형</dt><dd>{typeName(related)}</dd>
              <dt>대상 텍스트</dt><dd>{related.generalized_shape ? <><mark>{exampleShape(related.generalized_shape)}</mark> <small>형식 예시</small></> : '형식 미기록'}</dd>
              {related.generalized_shape && <><dt>문자 구성</dt><dd>{shapeLabel(related.generalized_shape)}</dd></>}
              {related.minimized_context?.grid_cell && <><dt>이미지 위치</dt><dd>5 × 5 격자 · {related.minimized_context.grid_cell[1] + 1}행 {related.minimized_context.grid_cell[0] + 1}열</dd></>}
              <dt>기대 동작</dt><dd>{expected[related.feedback_type] || '새 규칙 추가'}</dd>
              <dt>추천 방법</dt><dd>{cand ? method(cand.rule_v2) : '수동 검토'}</dd>
            </dl>
          </div>
        </section>
        <section className="tm-subpanel">
          <header><h3>03　개선안</h3><small>{cand && ruleName(cand.rule_v2)}</small></header>
          <div className="lf-body">
            <Comparison original={original} candidate={cand} creating={creating} related={related} />
            {cand && <small>추천 규칙 ID · {cand.rule_v2.id}</small>}
            {adminView && dashboard.policy_versions.length > 0 && <details><summary>정책 버전 이력 · 최근 {dashboard.policy_versions.length}건</summary>
              {dashboard.policy_versions.map(pv => <article key={pv.policy_id + '-' + pv.version}>
                <strong>{pv.title} · v{pv.version}</strong><p>{date(pv.created_at)} · {pv.change_note}</p>
              </article>)}
            </details>}
          </div>
        </section>
        <section className="tm-subpanel lf-review">
          <header><h3>04　테스트 및 결과</h3><small>{!cand ? '수동 검토' : recording ? '승인 검토용' : '추가 실행은 미리보기'}</small></header>
          {!cand ? <div className="lf-body">
            <p>{related.status === 'reviewed' ? '정책 변경 없이 검토 완료' : '테스트할 규칙 후보 없음 · 수동 검토'}</p>
            {adminView && related.status === 'recorded' && !related.candidate_id &&
              <button className="tb-btn" type="button" disabled={busy} onClick={complete}>정책 변경 없이 검토 완료</button>}
          </div> : <div className="tm-candidate-item" data-testid={`lf-candidate-${cand.id}`}>
            <div className="lf-body">
              <div className="tm-badge-row">
                <span>{scopeName(related)} · {cand.status === 'approved' ? '승인 · 반영 v' + cand.applied_policy_version : states[cand.status]}</span>
                <span className="tb-badge">{trial ? '미리보기' : '기록된 결과'}</span>
                <span className="tb-badge">{report?.positive_total ? `탐지 ${report.positive_matched}/${report.positive_total}` : '긍정 예시 없음'}</span>
                <span className="tb-badge">{report?.negative_total ? `오탐 ${report.false_positive_count}/${report.negative_total}` : '부정 예시 없음'}</span>
                <span className="tb-badge">{!report ? '미검증' : report.redos_safe ? '정규식 안전 검사 통과' : '안전 검사 실패'}</span>
              </div>
              <strong>테스트 데이터 입력 {recording && <small>· 양쪽 모두 입력</small>}</strong>
              <TestFields draft={testDraft} disabled={busy} change={value => { setTestDraft(value); setTrial(null); }} />
              {testedDraft === testDraft && <div className="lf-results">
                {['positive', 'negative'].map(key => report?.[key + '_results']?.map(item =>
                  <span key={key + item.index} className={item.missed || item.false_positive ? 'fail' : ''}>
                    {key === 'positive' ? (item.missed ? '누락' : '탐지') : (item.false_positive ? '오탐' : '제외')} · {lines(testDraft[key])[item.index]}
                  </span>))}
              </div>}
              {related.scope !== 'personal' && recording && !passed && <p>전사 반영에는 양쪽 예시 모두 통과해야 합니다.</p>}
            </div>
            <footer>
              <button type="button" className="tb-btn" disabled={busy || !hasTests || (recording && (!testDraft.positive.trim() || !testDraft.negative.trim()))} onClick={runTests}>테스트 실행</button>
              {adminView && (
                  <div className="tm-card-actions">
                    {['pending', 'in_review', 'tested'].includes(cand.status) && (cand.target_scope === 'personal' || isAdmin) && (
                      <>
                        {cand.status === 'pending' && <button type="button" className="tb-btn" disabled={busy}
                          onClick={() => handleReviewCandidate(cand, 'start_review')}>검토 시작</button>}
                        <button
                          type="button"
                          className="tb-btn tb-btn-primary"
                          data-testid={`lf-approve-${cand.id}`}
                          disabled={busy || dirty || (related.scope !== 'personal' && !passed)}
                          onClick={() => handleReviewCandidate(cand, 'approve')}
                        >
                          승인 및 정책 반영
                        </button>
                        <button
                          type="button"
                          className="tb-btn"
                          data-testid={`lf-reject-${cand.id}`}
                          disabled={busy}
                          onClick={() => handleReviewCandidate(cand, 'reject')}
                        >
                          거절
                        </button>
                      </>
                    )}
                    {cand.status === 'approved' && (cand.target_scope === 'personal' || isAdmin) && (
                      <button
                        type="button"
                        className="tb-btn tb-btn-danger"
                        data-testid={`lf-rollback-${cand.id}`}
                        disabled={busy}
                        onClick={() => handleRollback(cand)}
                      >
                        롤백 (이전 버전 복원)
                      </button>
                    )}
                  </div>
              )}
            </footer>
          </div>}
        </section>
      </div>}
    </div>
  );
}
