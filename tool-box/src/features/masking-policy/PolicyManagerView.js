import React, { useRef, useCallback, useEffect, useMemo, useState } from 'react';
import maskingPolicyApi from '../../api/maskingPolicyApi';
import { useAuth } from '../../auth/AuthContext';
import { PolicyRuleList } from './PolicyDetails';
import RuleBuilderModal from './RuleBuilderModal';
import { WorkspaceDialog } from './WorkspaceControls';

const detectorGroups = {
  identity: '개인 식별', contact_address: '연락처·주소', financial: '금융',
  medical: '의료', corporate: '임직원·기업', auth_infra: '인증·인프라',
};

const detectorExamples = {
  identity: '이름: 홍길동', contact_address: 'sample@example.test', financial: '계좌번호: 000-0000-0000',
  medical: '환자번호: PT-0001', corporate: '사번: EMP-2026-0412', auth_infra: 'IP 주소: 192.0.2.10',
};

function PolicyField({ name, children }) {
  return <div className="tm-policy-field"><h3>{name}</h3><div>{children}</div></div>;
}

export default function PolicyManagerView({ onPoliciesChanged, onOpenLibrary }) {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';

  const [catalog, setCatalog] = useState({ default_pii_catalog: [], presets: [], builtins: [] });
  const [savedPolicies, setSavedPolicies] = useState([]);
  const [corporatePolicies, setCorporatePolicies] = useState([]);
  const [sharedPolicies, setSharedPolicies] = useState([]);
  const [shareRequests, setShareRequests] = useState([]);
  const [builtinId, setBuiltinId] = useState('policy.default');
  const [directoryError, setDirectoryError] = useState('');
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [filterScope, setFilterScope] = useState('builtin');

  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [busy, setBusy] = useState(false);

  // Active editing draft
  const [editingId, setEditingId] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [scope, setScope] = useState('personal');
  const [isDefault, setIsDefault] = useState(false);
  const [enabled, setEnabled] = useState(true);
  const [presetIds, setPresetIds] = useState([]);
  const [rulesV2, setRulesV2] = useState([]);
  const [changeNote, setChangeNote] = useState('');

  // Version history, diff & preview modals/drawers
  const [versions, setVersions] = useState([]);
  const [diffResult, setDiffResult] = useState(null);
  const [resolvedPreview, setResolvedPreview] = useState(null);
  const [ruleBuilderOpen, setRuleBuilderOpen] = useState(false);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [importJsonText, setImportJsonText] = useState('');

  const loadAll = useCallback(async () => {
    setLoading(true);
    const [catalogResult, savedResult, shareResult] = await Promise.allSettled([
      maskingPolicyApi.getPolicyCatalog(),
      maskingPolicyApi.listSavedPolicies(),
      maskingPolicyApi.listShareRequests(),
    ]);
    if (catalogResult.status === 'fulfilled' && catalogResult.value) setCatalog(catalogResult.value);
    if (savedResult.status === 'fulfilled') {
      const saved = savedResult.value;
      setSharedPolicies(saved?.shared_policies || []);
      setSavedPolicies(saved?.policies || []);
      setCorporatePolicies(saved?.corporate_policies || []);
    }
    if (shareResult.status === 'fulfilled') setShareRequests(shareResult.value?.requests || []);
    const failures = [
      catalogResult.status === 'rejected' && '기본 제공 정책',
      savedResult.status === 'rejected' && '저장된 정책',
      shareResult.status === 'rejected' && '공유 요청',
    ].filter(Boolean);
    setDirectoryError(failures.length ? failures.join(' · ') + ' 목록을 불러오지 못했습니다.' : '');
    setLoading(false);
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll, user?.id]);

  const notifyParent = () => {
    if (typeof onPoliciesChanged === 'function') onPoliciesChanged();
  };

  const editor = useRef(null);
  const versionRequest = useRef(0);
  const handleSelectPolicyForEdit = async (pol, focus = false) => {
    const request = ++versionRequest.current;
    setVersions([]);
    setResolvedPreview(null);
    if (focus) setStatusMsg('');
    editor.current?.scrollTo(0, 0);
    if (focus) requestAnimationFrame(() => editor.current?.querySelector('#pm-title')?.focus());
    setBuiltinId(null);
    setEditingId(pol.id);
    setTitle(pol.title || '');
    setDescription(pol.description || '');
    setScope(pol.scope || 'personal');
    setIsDefault(Boolean(pol.is_default));
    setEnabled(pol.enabled !== false);
    setPresetIds(Array.isArray(pol.preset_ids) ? pol.preset_ids : []);
    setRulesV2(Array.isArray(pol.rules_v2) ? pol.rules_v2 : pol.policy?.rules || []);
    setChangeNote('');
    setDiffResult(null);
    setErrorMsg('');
    try {
      const verResp = await maskingPolicyApi.listPolicyVersions(pol.id);
      if (request !== versionRequest.current) return;
      setVersions(Array.isArray(verResp?.versions) ? verResp.versions : []);
    } catch {
      if (request === versionRequest.current) setVersions([]);
    }
  };

  const handleNewDraft = () => {
    versionRequest.current++;
    editor.current?.scrollTo(0, 0);
    setBuiltinId(null);
    setFilterScope('personal');
    setEditingId('');
    setTitle('');
    setDescription('');
    setScope('personal');
    setIsDefault(false);
    setEnabled(true);
    setPresetIds([]);
    setRulesV2([]);
    setChangeNote('');
    setVersions([]);
    setDiffResult(null);
    setResolvedPreview(null);
    setStatusMsg('');
    setErrorMsg('');
  };

  const handleSavePolicy = async () => {
    const selection = versionRequest.current;
    if (!title.trim()) {
      setErrorMsg('정책 제목을 입력해 주세요.');
      return;
    }
    setBusy(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const payload = {
        title: title.trim(),
        description: description.trim(),
        scope: isAdmin ? scope : 'personal',
        is_default: isDefault,
        enabled,
        preset_ids: presetIds,
        rules_v2: rulesV2,
        change_note: changeNote.trim() || (editingId ? '정책 규칙 및 설정 업데이트' : '신규 정책 생성'),
      };
      let saved;
      if (editingId) {
        saved = await maskingPolicyApi.updateSavedPolicy(editingId, payload);
        setStatusMsg(`정책 '${saved.title}'이(가) v${saved.version}(으)로 업데이트되었습니다.`);
      } else {
        saved = await maskingPolicyApi.createSavedPolicy(payload);
        setStatusMsg(`신규 정책 '${saved.title}' (v${saved.version})이(가) 생성되었습니다.`);
      }
      const refreshEditor = selection === versionRequest.current ? handleSelectPolicyForEdit(saved) : null;
      await Promise.all([loadAll(), refreshEditor]);
      notifyParent();
    } catch (err) {
      setErrorMsg(err.message || '정책 저장에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const handleClone = async (pol) => {
    setBusy(true);
    setErrorMsg('');
    try {
      const cloned = await maskingPolicyApi.cloneSavedPolicy(pol.id);
      await loadAll();
      notifyParent();
      await handleSelectPolicyForEdit(cloned);
      setStatusMsg(`정책 '${cloned.title}' 복제본이 생성되었습니다.`);
    } catch (err) {
      setErrorMsg(err.message || '정책 복제에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const handleToggleEnabledQuick = async (pol) => {
    setBusy(true);
    setErrorMsg('');
    try {
      await maskingPolicyApi.updateSavedPolicy(pol.id, {
        enabled: !pol.enabled,
        change_note: !pol.enabled ? '정책 활성화' : '정책 비활성화',
      });
      if (editingId === pol.id) setEnabled(!pol.enabled);
      await loadAll();
      notifyParent();
    } catch (err) {
      setErrorMsg(err.message || '상태 변경에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (pol) => {
    setBusy(true);
    setErrorMsg('');
    try {
      await maskingPolicyApi.deleteSavedPolicy(pol.id);
      if (editingId === pol.id) handleNewDraft();
      await loadAll();
      notifyParent();
      setStatusMsg(`정책 '${pol.title}'을(를) 삭제했습니다.`);
    } catch (err) {
      setErrorMsg(err.message || '삭제에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const handleCompareVersion = async (verNum) => {
    if (!editingId || versions.length < 1) return;
    const latestVer = versions[0]?.version || 1;
    if (verNum === latestVer) return;
    try {
      const d = await maskingPolicyApi.diffPolicyVersions(editingId, verNum, latestVer);
      setDiffResult(d);
    } catch (err) {
      setErrorMsg(err.message || '버전 비교에 실패했습니다.');
    }
  };

  const handleRestoreVersion = async (verNum) => {
    if (!editingId) return;
    setBusy(true);
    setErrorMsg('');
    try {
      const restored = await maskingPolicyApi.restorePolicyVersion(
        editingId,
        verNum,
        `v${verNum} 버전으로 복원`
      );
      await loadAll();
      notifyParent();
      await handleSelectPolicyForEdit(restored);
      setStatusMsg(`v${verNum} 구성을 복원하여 v${restored.version}(으)로 저장했습니다.`);
    } catch (err) {
      setErrorMsg(err.message || '버전 복원에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const handlePreviewComposition = async () => {
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await maskingPolicyApi.resolvePolicy({
        include_user_defaults: false,
        preset_ids: presetIds,
        policy_ids: [],
        rules_v2: rulesV2,
      });
      setResolvedPreview(res);
    } catch (err) {
      setErrorMsg(err.message || '정책 조합 미리보기에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const handleExportJson = () => {
    const exportObj = {
      title: title || 'exported-policy',
      preset_ids: presetIds,
      version: '2.0',
      rules_v2: rulesV2,
    };
    const blob = new Blob([JSON.stringify(exportObj, null, 2)], { type: 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${(title || 'masking-policy').replace(/\s+/g, '_')}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const handleExportBundle = async () => {
    if (!editingId) return;
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await maskingPolicyApi.exportPolicyBundle({
        include_user_defaults: false,
        policy_ids: [editingId],
      });
      const blob = new Blob([JSON.stringify(res.bundle, null, 2)], { type: 'application/json;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `policy-bundle-${res.bundle.bundle_id}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setStatusMsg(`무결성 서명된 Policy Bundle(${res.bundle.bundle_id})을 내보냈습니다.`);
    } catch (err) {
      setErrorMsg(err.message || 'Policy Bundle 내보내기에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  const handleImportJson = async () => {
    setErrorMsg('');
    try {
      const parsed = JSON.parse(importJsonText);
      const nextRules = Array.isArray(parsed.rules_v2)
        ? parsed.rules_v2
        : Array.isArray(parsed.rules)
        ? parsed.rules
        : [];
      await maskingPolicyApi.validatePolicy(
        { version: '1.0', rules: [] },
        nextRules
      );
      if (parsed.title) setTitle(String(parsed.title));
      if (Array.isArray(parsed.preset_ids)) setPresetIds(parsed.preset_ids);
      setRulesV2(nextRules);
      setImportModalOpen(false);
      setStatusMsg(`정책 JSON 검증 완료: ${nextRules.length}개 규칙을 불러왔습니다.`);
    } catch (err) {
      setErrorMsg(err.message || '유효하지 않은 정책 JSON입니다.');
    }
  };

  const submitShare = async () => {
    setErrorMsg('');
    try {
      await maskingPolicyApi.submitShareRequest(editingId);
      await loadAll();
      setStatusMsg('관리자에게 현재 버전의 전사 공유를 요청했습니다.');
    } catch (error) { setErrorMsg(error.message); }
  };

  const reviewShare = async (request, approved) => {
    setErrorMsg('');
    try {
      await maskingPolicyApi.reviewShareRequest(request.id, approved);
      await loadAll();
      notifyParent();
    } catch (error) { setErrorMsg(error.message); }
  };

  const cloneBuiltin = async () => {
    try {
      const saved = await maskingPolicyApi.createSavedPolicy({
        title: builtin.title + ' 복제본', description: builtin.description,
        preset_ids: [builtin.id],
      });
      await loadAll();
      notifyParent();
      await handleSelectPolicyForEdit(saved);
    } catch (error) { setErrorMsg(error.message); }
  };

  const readOnly = Boolean(editingId && scope.startsWith('corporate_') && !isAdmin);
  const q = searchQuery.trim().toLowerCase();
  const filteredPersonal = useMemo(
    () =>
      savedPolicies.filter(
        (p) =>
          (filterScope === 'all' || filterScope === 'personal') &&
          (!q || p.title.toLowerCase().includes(q) || (p.description || '').toLowerCase().includes(q))
      ),
    [savedPolicies, filterScope, q]
  );

  const filteredCorp = useMemo(
    () =>
      corporatePolicies.filter(
        (p) =>
          (filterScope === 'all' || filterScope === 'corporate') &&
          (!q || p.title.toLowerCase().includes(q) || (p.description || '').toLowerCase().includes(q))
      ),
    [corporatePolicies, filterScope, q]
  );

  const baseline = {
    id: 'policy.default', title: '기본 보안 정책', description: '개인정보와 인증정보를 6개 분야의 내장 탐지기로 확인합니다.',
    preset_version: catalog.extended_schema_version || '2.0',
    rules_v2: [],
  };

  const filteredPresets = useMemo(
    () =>
      catalog.presets.filter(
        (p) =>
          (filterScope === 'all' || filterScope === 'builtin') &&
          (!q || p.title.toLowerCase().includes(q) || p.description.toLowerCase().includes(q))
      ),
    [catalog.presets, filterScope, q]
  );

  const builtin = builtinId === baseline.id ? baseline : catalog.presets.find(item => item.id === builtinId);
  const builtinEntries = [...(!q || (baseline.title + ' ' + baseline.description).includes(q) ? [baseline] : []), ...filteredPresets];
  const locked = Boolean(builtin || readOnly);
  const builtinDefault = builtin?.id === baseline.id;
  const currentRules = builtin?.rules_v2 || rulesV2;
  const selectedPresets = (builtin ? builtin.preset_ids || [] : presetIds)
    .map(id => catalog.presets.find(policy => policy.id === id)).filter(Boolean);


  return (
    <div className="tm-manager-layout pm-workbench" data-testid="policy-manager-view">
      {/* Left Catalog & Policy Directory */}
      <aside className="tm-manager-sidebar">
        <div className="tm-row-between">
          <strong>정책 찾기</strong>
          <button
            type="button"
            className="tb-btn tb-btn-primary"
            data-testid="pm-new-policy-btn"
            onClick={handleNewDraft}
          >
            + 새 정책
          </button>
        </div>


        <input
          className="tm-search-input"
          data-testid="pm-search-input"
          aria-label="정책 검색"
          placeholder="정책 이름 또는 설명 검색"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />

        <div className="pm-scopes" role="group" aria-label="정책 범위">
          {[
            { id: 'builtin', label: '기본 제공' },
            { id: 'shared', label: '전사 공유' },
            { id: 'corporate', label: '전사 필수' },
            { id: 'personal', label: '내 정책' },
            { id: 'all', label: '전체' },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              aria-label={tab.label}
              aria-pressed={filterScope === tab.id}
              onClick={() => {
                setFilterScope(tab.id);
                if (tab.id === 'builtin' && !builtinId) {
                  versionRequest.current++;
                  setBuiltinId(baseline.id);
                  editor.current?.scrollTo(0, 0);
                }
              }}
            >
              {tab.label}<small>{({
                builtin: catalog.presets.length + 1, personal: savedPolicies.length, shared: sharedPolicies.length,
                corporate: corporatePolicies.length,
                all: catalog.presets.length + 1 + savedPolicies.length + sharedPolicies.length + corporatePolicies.length,
              })[tab.id]}</small>
            </button>
          ))}
        </div>

        <div className="tm-manager-list">
          {directoryError && <div className="tm-directory-notice" role="status">
            <span>{directoryError}</span>
            <button type="button" className="tb-btn" onClick={loadAll}>다시 불러오기</button>
          </div>}
          {(filterScope === 'all' || filterScope === 'builtin') && <div className="tm-list-group">
            <h3 className="tm-group-caption">기본 제공 정책</h3>
            {!builtinEntries.length && <p className="tm-muted-sm">검색 결과 없음</p>}
            {builtinEntries.map(policy => <button key={policy.id} type="button"
              className="tm-policy-entry tm-preset-name" aria-current={builtinId === policy.id ? 'true' : undefined}
              onClick={() => {
                versionRequest.current++;
                setBuiltinId(policy.id);
                setErrorMsg('');
                setStatusMsg('');
                editor.current?.scrollTo(0, 0);
              }}>
              {policy.title}
            </button>)}
          </div>}
          {filterScope === 'corporate' && !filteredCorp.length && <p className="tm-muted-sm">전사 필수 정책 없음</p>}

          {filteredCorp.length > 0 && (
            <div className="tm-list-group">
              <div className="tm-group-caption">전사 공통 필수 정책 ({filteredCorp.length})</div>
              {filteredCorp.map((pol) => (
                <div
                  key={pol.id}
                  className={`tm-policy-card ${!builtin && editingId === pol.id ? 'active' : ''}`}
                  data-testid={`pm-corp-card-${pol.id}`}
                >
                  <div className="tm-row-between">
                    <button
                      type="button"
                      className="tm-link-btn"
                      onClick={() => handleSelectPolicyForEdit(pol)}
                    >
                      🔒 {pol.title}
                    </button>
                    <span className="tb-badge danger">필수 v{pol.version}</span>
                  </div>
                  <div className="tm-card-actions">
                    <button type="button" className="tb-btn" onClick={() => handleClone(pol)}>
                      복제
                    </button>
                    {isAdmin && (
                      <button type="button" className="tb-btn tb-btn-danger" onClick={() => handleDelete(pol)}>
                        삭제
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {(filterScope === 'all' || filterScope === 'shared') && <div className="tm-list-group">
            <div className="tm-group-caption">전사 공유 정책</div>
            {sharedPolicies.filter(policy => !q || (policy.title + ' ' + (policy.description || '')).toLowerCase().includes(q)).map(policy =>
              <button type="button" className="tm-policy-entry sm-shared-policy-entry" key={policy.id}
                aria-current={!builtin && editingId === policy.id ? 'true' : undefined}
                onClick={() => handleSelectPolicyForEdit(policy)}>
                <strong>{policy.title}</strong><small>v{policy.version}</small>
              </button>)}
            {!sharedPolicies.length && <p className="tm-muted-sm">등록된 전사 공유 정책이 없습니다.</p>}
            <details className="sm-share-requests">
              <summary>전사 공유 요청 ({shareRequests.length})</summary>
              {shareRequests.map(request => <div className="tm-policy-card" key={request.id}>
                <strong>{request.title} · v{request.source_version}</strong>
                <span> · {({ pending: '승인 대기', approved: '승인', rejected: '반려' })[request.status]}</span>
                {isAdmin && request.status === 'pending' && <div className="tm-card-actions">
                  <button type="button" className="tb-btn" onClick={() => reviewShare(request, true)}>공유 승인</button>
                  <button type="button" className="tb-btn" onClick={() => reviewShare(request, false)}>반려</button>
                </div>}
              </div>)}
            </details>
          </div>}
          <div className="tm-list-group" hidden={filterScope !== "all" && filterScope !== "personal"}>
            <div className="tm-group-caption">내 개인 정책 ({filteredPersonal.length})</div>
            {loading ? (
              <div className="tm-muted-sm">불러오는 중…</div>
            ) : filteredPersonal.length === 0 ? (
              <div className="tm-muted-sm" data-testid="pm-empty-personal">
                저장된 개인 정책이 없습니다.
              </div>
            ) : (
              filteredPersonal.map((pol) => (
                <div
                  key={pol.id}
                  className={`tm-policy-card ${!builtin && editingId === pol.id ? 'active' : ''}`}
                  data-testid={`pm-policy-card-${pol.id}`}
                >
                  <div className="tm-row-between">
                    <button
                      type="button"
                      className="tm-link-btn"
                      data-testid={`pm-select-policy-${pol.id}`}
                      onClick={() => handleSelectPolicyForEdit(pol)}
                    >
                      {pol.title}
                    </button>
                    <div className="tm-badge-row">
                      {pol.is_default && <span className="tb-badge ok">기본</span>}
                      <span className="tb-badge">v{pol.version}</span>
                    </div>
                  </div>
                  <div className="tm-muted-sm">{pol.enabled ? '활성' : '비활성'} · 규칙 {pol.rule_count}개 · 프리셋 {pol.preset_ids?.length || 0}종</div>
                  <div className="tm-card-actions">
                    <button type="button" className="tb-btn pm-edit" data-testid={`pm-edit-policy-${pol.id}`}
                      onClick={() => handleSelectPolicyForEdit(pol, true)}>편집</button>
                    <button
                      type="button"
                      className="tb-btn"
                      disabled={busy}
                      onClick={() => handleToggleEnabledQuick(pol)}
                    >
                      {pol.enabled ? '비활성화' : '활성화'}
                    </button>
                    <button
                      type="button"
                      className="tb-btn"
                      data-testid={`pm-clone-policy-${pol.id}`}
                      onClick={() => handleClone(pol)}
                    >
                      복제
                    </button>
                    <button
                      type="button"
                      className="tb-btn tb-btn-danger"
                      data-testid={`pm-delete-policy-${pol.id}`}
                      onClick={() => handleDelete(pol)}
                    >
                      삭제
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

        </div>
        <button type="button" className="tb-btn" onClick={onOpenLibrary}>정책 모음·작업 템플릿 관리</button>
      </aside>

      <section ref={editor} className="tm-manager-main tm-policy-form" aria-label={builtin ? '기본 제공 정책 상세' : '정책 설정'}>
        <header className="tm-row-between tm-wrap">
          <div>
            <h2 className="tm-pane-heading">{builtin ? '정책 구성' : editingId ? (readOnly ? title : '정책 편집') : '새 정책 만들기'}</h2>
            <p className="tm-muted-sm">{builtin ? '기본 제공 · 읽기 전용 · v' + builtin.preset_version
              : readOnly ? '읽기 전용' : '기본 제공 정책을 연결하고 필요한 탐지 규칙을 추가할 수 있습니다.'}</p>
          </div>
          <div className="tm-badge-row">
            {builtin ? <>
              {builtinDefault
                ? <button type="button" className="tb-btn" onClick={handleNewDraft}>새 정책에 규칙 추가</button>
                : <button type="button" className="tb-btn" onClick={cloneBuiltin}>내 정책으로 복제</button>}
              <button type="button" className="tb-btn" onClick={() => {
                const rule = currentRules[0];
                window.dispatchEvent(new CustomEvent('masking-policy-feedback', { detail: {
                  scope: 'global_proposal', policy_id: builtin.id, category: rule?.category,
                  related_rule_id: rule?.id || '', feedback_type: 'false_negative',
                } }));
              }}>개선 요청</button>
            </> : <>
              {editingId && scope === 'personal' && <button type="button" className="tb-btn" onClick={submitShare}>전사 공유 요청</button>}
              <button type="button" className="tb-btn tb-btn-primary" data-testid="pm-save-policy-btn"
                disabled={busy || readOnly} onClick={handleSavePolicy}>
                {editingId ? '변경사항 저장' : '정책 저장'}
              </button>
            </>}
          </div>
        </header>

        {errorMsg && <div className="tb-alert error" role="alert" data-testid="pm-error-alert">{errorMsg}</div>}
        {statusMsg && <div className="tb-alert ok" role="status" data-testid="pm-status-alert">{statusMsg}</div>}

        <div className="tm-policy-fields">
          <PolicyField name="정책 이름">
            {locked ? <strong>{builtin?.title || title}</strong> :
              <input className="tm-search-input" id="pm-title" aria-label="정책 이름" data-testid="pm-title-input" value={title}
                onChange={event => setTitle(event.target.value)} placeholder="예: 출하 현황 공유용" />}
          </PolicyField>
          <PolicyField name="설명">
            {locked ? <div>{(builtin ? builtin.description : description) || '설명 없음'}
                {builtin?.group === 'semiconductor' && <p className="pm-example-note">가상 프로젝트와 식별자를 사용한 예시 규칙입니다.</p>}</div> :
              <input className="tm-search-input" id="pm-desc" aria-label="설명" data-testid="pm-desc-input" value={description}
                onChange={event => setDescription(event.target.value)} placeholder="예: 출하 보고서의 연락처와 프로젝트 코드를 보호합니다." />}
          </PolicyField>
          <PolicyField name="공유 범위">
            {locked ? <span>{builtin ? '기본 제공' : scope === 'corporate_shared' ? '전사 공유' : '전사 필수'}</span> :
              <select className="tm-search-input" id="pm-scope" aria-label="공유 범위" data-testid="pm-scope-select" value={scope}
                onChange={event => setScope(event.target.value)} disabled={!isAdmin || (editingId && scope === 'corporate_shared')}>
                {scope === 'corporate_shared' && <option value="corporate_shared">전사 공유</option>}
                <option value="personal">내 정책</option>
                {isAdmin && <option value="corporate_mandatory">전사 필수</option>}
              </select>}
          </PolicyField>
          <PolicyField name={builtinDefault ? "기본 탐지기" : "실행 시 함께 검사"}>
            <p>{builtinDefault
              ? '6개 분야 중 ‘필수’ 항목은 항상 검사합니다. 나머지는 기본 보안 정책을 켰을 때 검사합니다.'
              : '이 정책의 규칙과 별도로 필수 항목과 활성화된 전사 필수 정책을 항상 검사합니다. 선택 항목은 마스킹 화면에서 ‘기본 보안 정책’을 켜면 함께 검사합니다.'}</p>
            {builtinDefault ? <div className="tm-detector-groups">
              {Object.entries(detectorGroups).map(([group, name]) => {
                const rules = catalog.default_pii_catalog?.filter(rule => rule.group === group) || [];
                return <details key={group}>
                  <summary>{name} ({rules.length})</summary>
                  <ul>{rules.map(rule => <li key={rule.id}>{rule.title}{rule.mandatory && ' · 필수'}</li>)}</ul>
                  <p className="tm-muted-sm">합성 예시 <code>{detectorExamples[group]}</code>
                    {group === 'contact_address' && <> → <code>[MASKED:EMAIL]</code></>}
                  </p>
                </details>;
              })}
            </div> : null}
          </PolicyField>
          <PolicyField name="연결된 정책">
            {selectedPresets.length ? <ul>{selectedPresets.map(preset => <li key={preset.id}>{preset.title}</li>)}</ul> :
              <p className="tm-muted-sm">연결된 정책 없음</p>}
            {!locked && <details>
              <summary>기본 제공 정책 연결 ({presetIds.length})</summary>
              <div className="tm-policy-attachments">
                {catalog.presets.map(preset => <label key={preset.id} className="sm-policy-row">
                  <input type="checkbox" aria-label={preset.title + ' 연결'} checked={presetIds.includes(preset.id)}
                    onChange={() => setPresetIds(previous => previous.includes(preset.id)
                      ? previous.filter(id => id !== preset.id) : [...previous, preset.id])} />
                  <span className="sm-policy-name">{preset.title}</span>
                </label>)}
              </div>
            </details>}
            {!locked && <p className="tm-muted-sm">연결한 정책의 규칙을 함께 적용합니다.</p>}
          </PolicyField>
          <PolicyField name="탐지 규칙">
            {builtinDefault ? <p>기본 탐지기의 규칙은 위 6개 분야에서 확인할 수 있습니다.</p> : <>
              <div className="tm-row-between tm-wrap">
                <strong>{builtin ? '기본 제공 규칙' : '사용자 정의 규칙'} ({currentRules.length}개)</strong>
                {!locked && <button type="button" className="tb-btn" data-testid="pm-open-rule-builder-btn"
                  onClick={() => setRuleBuilderOpen(true)}>+ 규칙 만들기</button>}
              </div>
              <PolicyRuleList policy={{ preset_ids: selectedPresets.map(preset => preset.id) }} rules={currentRules}
                catalog={catalog} onRemove={locked ? undefined : id => setRulesV2(previous => previous.filter(rule => rule.id !== id))} />
              {!currentRules.length && !selectedPresets.length && <p className="tm-muted-sm">
                예를 들어 과제코드에 <code>DEMO-1234</code>를 찾으려면 카테고리와 탐지 예시를 지정하고 규칙을 추가하세요.
              </p>}
            </>}
          </PolicyField>
          {!builtin && <PolicyField name="적용 및 이력">
            <fieldset className="tm-policy-edit-fields" disabled={readOnly}>
              <div className="tm-check-strip">
                <label className="tm-inline-check"><input type="checkbox" data-testid="pm-default-checkbox" checked={isDefault}
                  onChange={event => setIsDefault(event.target.checked)} /> 내 기본 정책으로 지정</label>
                <label className="tm-inline-check"><input type="checkbox" checked={enabled}
                  onChange={event => setEnabled(event.target.checked)} /> 정책 활성화</label>
              </div>
              <label className="tm-option-field">변경 메모
                <input className="tm-search-input" id="pm-note" data-testid="pm-change-note-input" value={changeNote}
                  onChange={event => setChangeNote(event.target.value)} placeholder="예: 과제코드 규칙 추가" />
              </label>
            </fieldset>
          </PolicyField>}
        </div>

        {!builtin && <details className="tm-subpanel tm-policy-advanced">
          <summary>고급 도구</summary>
          <div className="tm-badge-row">
            {!readOnly && <button type="button" className="tb-btn" data-testid="pm-open-import-btn"
              onClick={() => setImportModalOpen(true)}>정책 JSON 가져오기</button>}
            <button type="button" className="tb-btn" onClick={handleExportJson}>정책 JSON 내보내기</button>
            <button type="button" className="tb-btn" data-testid="pm-preview-composition-btn"
              disabled={busy} onClick={handlePreviewComposition}>조합·충돌 검사</button>
          </div>
          <div>
            <button type="button" className="tb-btn" data-testid="pm-export-bundle-btn"
              disabled={busy || !editingId} onClick={handleExportBundle}>로컬 Agent용 정책 다운로드</button>
            <p className="tm-muted-sm">웹 화면에서는 저장한 정책을 바로 사용합니다. 다운로드 파일은 명령줄 Agent로 일괄 마스킹할 때 저장된 정책과 필수 규칙을 불러오는 서명된 JSON입니다.</p>
          </div>
        </details>}

        {/* Composition & Conflict Preview */}
        {!builtin && resolvedPreview && (
          <div className="tm-subpanel" data-testid="pm-resolved-preview">
            <div className="tm-row-between">
              <strong>조합 미리보기 및 충돌 검사 결과 (v1.0 호환 규칙 {resolvedPreview.custom_rule_count}개 / v2 {resolvedPreview.v2_rule_count}개)</strong>
              <button type="button" className="tb-btn" onClick={() => setResolvedPreview(null)}>
                닫기
              </button>
            </div>
            {resolvedPreview.conflicts?.length > 0 ? (
              <div className="tb-alert warn">
                {resolvedPreview.conflicts.map((c, idx) => (
                  <div key={idx}>{c.message}</div>
                ))}
              </div>
            ) : (
              <div className="tb-alert ok">규칙 ID 충돌 및 필수 정책 약화 위반이 없습니다.</div>
            )}
            <textarea
              readOnly
              rows={5}
              className="tm-mono-textarea"
              value={JSON.stringify(resolvedPreview.policy, null, 2)}
            />
          </div>
        )}

        {/* Version History, Diff & Rollback */}
        {!builtin && editingId && versions.length > 0 && (
          <div className="tm-subpanel" data-testid="pm-version-history">
            <strong>버전 이력 및 이전 버전 복원 ({versions.length}개 버전)</strong>
            <div className="tm-version-list">
              {versions.map((v, idx) => (
                <div key={v.version} className="tm-version-row" data-testid={`pm-version-row-${v.version}`}>
                  <div>
                    <span className="tb-badge">v{v.version}</span>{' '}
                    <strong>{v.title}</strong> — <span className="tm-muted-sm">{v.change_note || '변경 기록'}</span>
                    <div className="tm-muted-sm">
                      {v.editor_name} · {v.created_at} · 규칙 {v.rule_count}개
                    </div>
                  </div>
                  {idx > 0 && (
                    <div className="tm-badge-row">
                      <button
                        type="button"
                        className="tb-btn"
                        data-testid={`pm-diff-version-${v.version}`}
                        onClick={() => handleCompareVersion(v.version)}
                      >
                        현재 버전과 비교
                      </button>
                      <button
                        type="button"
                        className="tb-btn"
                        data-testid={`pm-restore-version-${v.version}`}
                        disabled={busy || readOnly}
                          onClick={() => handleRestoreVersion(v.version)}
                      >
                        이 버전으로 복원
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>

            {diffResult && (
              <div className="tm-diff-box" data-testid="pm-version-diff-box">
                <strong>
                  v{diffResult.from_version} → v{diffResult.to_version} 변경 비교:
                </strong>{' '}
                추가된 규칙 {diffResult.rule_diff.added_count}개 · 삭제된 규칙 {diffResult.rule_diff.removed_count}개 · 수정된 규칙 {diffResult.rule_diff.modified_count}개
              </div>
            )}
          </div>
        )}

      </section>

      {ruleBuilderOpen && (
        <RuleBuilderModal
          existingRules={rulesV2}
          onApproveRule={(newRule) => {
            setRulesV2((prev) => [...prev.filter((r) => r.id !== newRule.id), newRule]);
            setStatusMsg(`검증된 규칙 '${newRule.id}'을(를) 현재 정책 초안에 추가했습니다. [정책 저장]을 눌러 반영하세요.`);
          }}
          onClose={() => setRuleBuilderOpen(false)}
        />
      )}

      {importModalOpen && (
        <WorkspaceDialog title="정책 JSON 가져오기" onClose={() => setImportModalOpen(false)}
          footer={<button type="button" className="tb-btn tb-btn-primary" onClick={handleImportJson}>스키마 검증 및 반영</button>}>
            <div className="tb-field">
              <label>Policy v1.0 또는 v2.0 JSON 붙여넣기</label>
              <textarea
                rows={7}
                className="tm-mono-textarea"
                value={importJsonText}
                onChange={(e) => setImportJsonText(e.target.value)}
                placeholder='{"title":"샘플 정책","rules_v2":[{"id":"custom.lot","type":"regex","category":"equipment_id","pattern":"\\bLOT-[0-9]{4}\\b"}]}'
              />
            </div>
        </WorkspaceDialog>
      )}
    </div>
  );
}
