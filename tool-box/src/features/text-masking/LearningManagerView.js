import React, { useCallback, useEffect, useState } from 'react';
import maskingPolicyApi from '../../api/maskingPolicyApi';
import { useAuth } from '../../auth/AuthContext';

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
    learning_mode_notice: '',
    feedbacks: [],
    candidates: [],
    policy_versions: [],
    metrics: {},
  });
  const [savedPolicies, setSavedPolicies] = useState([]);
  const [testDraft, setTestDraft] = useState(null);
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
      const [dash, pols] = await Promise.all([
        maskingPolicyApi.getLearningDashboard(adminView),
        maskingPolicyApi.listSavedPolicies(),
      ]);
      setDashboard(dash || { feedbacks: [], candidates: [], policy_versions: [], metrics: {} });
      const pList = Array.isArray(pols?.policies) ? pols.policies : [];
      setSavedPolicies(pList);
      setCompanyPolicies([...(pols?.shared_policies || []), ...(pols?.corporate_policies || [])]);
    } catch (err) {
      setErrorMsg(err.message || '학습 및 피드백 현황을 불러오지 못했습니다.');
    }
  }, [adminView]);

  useEffect(() => {
    loadAll();
  }, [loadAll, user?.id]);

  useEffect(() => {
    if (initialFeedbackDraft) {
      setFeedbackType(initialFeedbackDraft.feedback_type || 'false_negative');
      setCategory(initialFeedbackDraft.category || 'project_id');
      setEphemeralToken(initialFeedbackDraft.ephemeral_token || '');
      setPrefixLabel(initialFeedbackDraft.prefix_label || '');
      setRelatedRuleId(initialFeedbackDraft.related_rule_id || '');
      setTargetPolicyId(initialFeedbackDraft.policy_id || '');
      setScope(initialFeedbackDraft.scope || 'personal');
    }
  }, [initialFeedbackDraft]);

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
      });
      setEphemeralToken('');
      if (typeof onClearDraft === 'function') onClearDraft();
      await loadAll();
      setStatusMsg(
        created.candidate ? '개선 요청을 접수하고 규칙 후보를 만들었습니다.' : '개선 요청을 접수했습니다.'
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
        review_note: action === 'approve' ? '학습 탭에서 테스트 확인 후 승인' : '',
        ...(action === 'test' && {
          positive_examples: testDraft.positive.split(/\r?\n/).map(value => value.trim()).filter(Boolean),
          negative_examples: testDraft.negative.split(/\r?\n/).map(value => value.trim()).filter(Boolean),
        }),
      });
      if (action === 'test') setTestDraft(null);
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

  const m = dashboard.metrics || {};

  return (
    <div className="tm-learning-root" data-testid="learning-manager-view">
      <header className="tm-row-between">
        <h2>{adminView ? '관리자 개선 요청 검토' : '학습 및 개선 요청'}</h2>
        {isAdmin && <button type="button" className="tb-btn" onClick={adminView ? onOpenMine : onOpenAdmin}>
          {adminView ? '내 개선 요청으로 돌아가기' : '관리자 검토 페이지'}
        </button>}
      </header>
      <p>접수 {m.total_feedback || 0}건 · 검토 대기 {m.pending_candidates || 0}건</p>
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

      <div className="tm-learning-grid">
        {/* Left: Explicit Feedback Submission */}
        {!adminView && <form className="tm-subpanel" onSubmit={handleSubmitFeedback} data-testid="feedback-form">
          <h3 className="tm-pane-heading">명시적 탐지 피드백 및 규칙 제안</h3>
          <p className="tm-muted-sm">
            원본 문서와 민감 원문 문자열은 DB에 자동 저장되지 않으며, 추상화된 형태 패턴(예: <code>[UPPER:3]-[DIGIT:4]</code>)만 기록됩니다.
          </p>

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

          <label>제출 범위 <select value={scope} onChange={event => { setScope(event.target.value); setTargetPolicyId(''); }}>
            <option value="personal">내 정책 개선</option>
            <option value="global_proposal">관리자에게 전사 개선 요청</option>
          </select></label>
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
              <label htmlFor="lf-tok">패턴 추출용 샘플 토큰 (메모리에서 즉시 일반화 후 폐기)</label>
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
              피드백 기록 및 규칙 후보 생성
            </button>
          </div>
        </form>}

        {/* Right: Rule Candidates Approval Queue & Rollback */}
        {adminView && <div className="tm-subpanel">
          <h3 className="tm-pane-heading">개선 규칙 후보 검토 · 승인 · 롤백</h3>
          {dashboard.candidates?.length === 0 ? (
            <p className="tm-muted-sm" data-testid="lf-empty-candidates">
              생성된 규칙 개선 후보가 없습니다.
            </p>
          ) : (
            <div className="tm-candidate-queue" data-testid="lf-candidates-list">
              {dashboard.candidates.map((cand) => (
                <div
                  key={cand.id}
                  className="tm-candidate-item"
                  data-testid={`lf-candidate-${cand.id}`}
                >
                  <div className="tm-row-between">
                    <div>
                      <strong>{cand.rule_v2.id}</strong> · {cand.target_scope === 'personal' ? '개인' : '전사 제안'}{' '}
                      <span className="tb-badge">{cand.rule_v2.type}</span>{' '}
                      <span className="tb-badge warn">{cand.rule_v2.category}</span>
                    </div>
                    <span
                      className={`tb-badge ${
                        cand.status === 'approved'
                          ? 'ok'
                          : cand.status === 'pending'
                          ? 'warn'
                          : 'danger'
                      }`}
                    >
                      {({ pending: '접수', in_review: '검토 중', tested: '테스트 완료',
                        approved: `승인 · 반영 v${cand.applied_policy_version}`, rolled_back: '롤백', rejected: '반려' })[cand.status]}
                    </span>
                  </div>

                  <code className="tm-code-preview">
                    {cand.rule_v2.pattern || (cand.rule_v2.values || []).join(', ')}
                  </code>

                  <div className="tm-badge-row">
                    <span className={`tb-badge ${cand.test_report?.redos_safe ? 'ok' : 'danger'}`}>
                      {cand.test_report?.redos_safe ? 'ReDoS 통과' : 'ReDoS 실패'}
                    </span>
                    <span className="tb-badge">
                      긍정 {cand.test_report?.positive_matched || 0}/{cand.test_report?.positive_total || 0}
                    </span>
                    <span className="tb-badge">
                      오탐 {cand.test_report?.false_positive_count || 0}건
                    </span>
                  </div>

                  {testDraft?.id === cand.id && <div className="tm-subpanel">
                    <label>합성 긍정 예시<textarea value={testDraft.positive} onChange={event =>
                      setTestDraft({ ...testDraft, positive: event.target.value })} /></label>
                    <label>합성 부정 예시<textarea value={testDraft.negative} onChange={event =>
                      setTestDraft({ ...testDraft, negative: event.target.value })} /></label>
                    <button type="button" className="tb-btn" disabled={busy || !testDraft.positive.trim() || !testDraft.negative.trim()}
                      onClick={() => handleReviewCandidate(cand, 'test')}>테스트 실행</button>
                  </div>}
                  <div className="tm-card-actions">
                    {['pending', 'in_review', 'tested'].includes(cand.status) && (cand.target_scope === 'personal' || isAdmin) && (
                      <>
                        {cand.status === 'pending' && <button type="button" className="tb-btn" disabled={busy}
                          onClick={() => handleReviewCandidate(cand, 'start_review')}>검토 시작</button>}
                        <button type="button" className="tb-btn" disabled={busy}
                          onClick={() => setTestDraft({ id: cand.id, positive: '', negative: '' })}>합성 예시 테스트</button>
                        <button
                          type="button"
                          className="tb-btn tb-btn-primary"
                          data-testid={`lf-approve-${cand.id}`}
                          disabled={busy}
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
                </div>
              ))}
            </div>
          )}
        </div>}
        {!adminView && <div className="tm-subpanel">
          <h3>내 개선 요청 이력</h3>
          <div className="tm-compact-list" data-testid="lf-feedback-history">
            {!dashboard.feedbacks?.length && <p className="tm-muted-sm">제출한 요청이 없습니다.</p>}
            {(dashboard.feedbacks || []).map(feedback => <div key={feedback.id} className="tm-compact-row">
              <strong>{FEEDBACK_TYPES.find(type => type.id === feedback.feedback_type)?.label || feedback.feedback_type}</strong>
              <span>{feedback.category}</span>
              <span className="tm-muted-sm">{({ recorded: '접수', pending: '접수', in_review: '검토 중',
                tested: '테스트 완료', approved: '승인 · 반영', rejected: '반려', rolled_back: '롤백' })[feedback.status] || feedback.status}</span>
              <time>{feedback.created_at?.slice(0, 10)}</time>
            </div>)}
          </div>
        </div>}
      </div>

      {/* Feedback History & Policy Version Audit Trail */}
      {adminView && <div className="tm-learning-grid">
        <div className="tm-subpanel">
          <strong>전체 피드백 ({dashboard.feedbacks?.length || 0}건)</strong>
          <div className="tm-compact-list" data-testid="lf-feedback-history">
            {(dashboard.feedbacks || []).slice(0, 15).map((fb) => (
              <div key={fb.id} className="tm-compact-row">
                <span className="tb-badge">{fb.feedback_type}</span>
                <strong>{fb.category}</strong>
                <code>{fb.generalized_shape || '(문맥 피드백)'}</code>
                <span className="tm-muted-sm">{fb.status}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="tm-subpanel">
          <strong>정책 버전 변경 이력 ({dashboard.policy_versions?.length || 0}건)</strong>
          <div className="tm-compact-list">
            {(dashboard.policy_versions || []).slice(0, 15).map((pv, idx) => (
              <div key={`${pv.policy_id}-${pv.version}-${idx}`} className="tm-compact-row">
                <span className="tb-badge ok">v{pv.version}</span>
                <strong>{pv.title}</strong>
                <span className="tm-muted-sm">{pv.change_note}</span>
              </div>
            ))}
          </div>
        </div>
      </div>}
    </div>
  );
}
