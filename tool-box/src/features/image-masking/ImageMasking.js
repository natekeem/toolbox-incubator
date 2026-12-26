import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import maskingPolicyApi from '../../api/maskingPolicyApi';
import { WorkspaceConfirm, WorkspaceGuide } from '../masking-policy/WorkspaceControls';
import WorkspaceLog, { useWorkspaceLog } from '../masking-policy/WorkspaceLog';
import MaskingSidebar from '../masking-policy/MaskingSidebar';
import PolicyDetails from '../masking-policy/PolicyDetails';
import PolicySelection, { autoPolicyIds, compressImageGroups, groupsForRules } from '../masking-policy/PolicySelection';
import ToolLayout from '../../components/common/ToolLayout';
import useToolEvent from '../../hooks/useToolEvent';
import { useAuth } from '../../auth/AuthContext';
import WithMaskingPolicies from '../masking-policy/WithMaskingPolicies';
import MaskingWorkbench, { canExport, exportPng } from './MaskingWorkbench';
import { sha256, TYPES } from './maskingGeometry';
import { buildZip } from './maskingZip';
import { useMaskingBatch } from './useMaskingBatch';
import './ImageMasking.css';

const progress = { ready: '대기', queued: '대기열', uploading: '전송 중', processing: '탐지 중', cancelled: '취소됨', failed: '실패', done: '완료' };
const warningLabels = {
  ocr_downscaled: '큰 이미지를 축소해서 탐지했습니다. 작은 글자는 확대해 검토하세요.',
  code_detector_unavailable: '코드 탐지기를 사용할 수 없습니다.', code_detector_failed: '코드 위치 탐지에 실패했습니다.',
  no_ocr_blocks: '읽을 수 있는 문자가 없습니다.', low_ocr_confidence: '정확도가 낮은 문자가 있습니다.',
  semantic_detection_disabled: '선택한 정책의 의미 분류가 실행되지 않았습니다.',
  text_llm_unavailable: '문자 AI 모델이 연결되지 않았습니다.', vision_llm_unavailable: '이미지 AI 모델이 연결되지 않았습니다.',
  text_llm_failed: '문자 AI 분류 실패', vision_llm_failed: '이미지 AI 분류 실패',
};
const defaults = { mode: 'balanced', sensitivity: 'normal', vision: false, medical_layout: false, codes: false };

export default function ImageMasking({ active }) {
  const { user } = useAuth();
  return <WithMaskingPolicies key={user.id} Component={ImageEditor} active={active}/>;
}

function save(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const imageSamples = {
  contact: { label: '합성 연락처 카드', lines: ['SAMPLE CONTACT', 'demo@example.test', '010-1234-5678'] },
  shipping: { label: '합성 출하 라벨', lines: ['SAMPLE SHIPMENT', 'DEMO-PRJ-0108', 'BOX-DEMO-027'] },
};

function sampleImage(sample) {
  const canvas = document.createElement('canvas');
  canvas.width = 900;
  canvas.height = 370;
  const context = canvas.getContext('2d');
  context.fillStyle = 'white';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = '#1b2839';
  context.font = '38px Arial';
  sample.lines.forEach((line, index) => context.fillText(line, 65, 82 + index * 92));
  return new Promise(resolve => canvas.toBlob(blob => resolve(blob
    ? new File([blob], sample.label + '.png', { type: 'image/png' }) : null), 'image/png'));
}

function ImageEditor({ policies, policiesLoading, policiesError, onRefreshPolicies, active }) {
  const { trackToolRun } = useToolEvent('image-masking');
  const [policyIds, setPolicyIds] = useState(['policy.default']);
  const [automatic, setAutomatic] = useState(true);
  const [settings, setSettings] = useState(defaults);
  const [query, setQuery] = useState('');
  const [panel, setPanel] = useState(true);
  const [keepManual, setKeepManual] = useState(true);
  const [entries, log] = useWorkspaceLog();
  const itemStates = useRef(new Map());
  const [exporting, setExporting] = useState(false);
  const [recipes, setRecipes] = useState([]);
  const [catalog, setCatalog] = useState(null);
  const [savedDetails, setSavedDetails] = useState([]);
  const dialog = useRef(null);
  const [resetRequested, setResetRequested] = useState(false);
  const input = useRef(null);
  const snapshots = useRef([]);
  const views = useRef(new Map());
  const emptyView = useRef({});
  const effectiveIds = automatic ? autoPolicyIds
    : policyIds.length ? compressImageGroups(policyIds, policies) : ['policy.mandatory'];
  const batch = useMaskingBatch(effectiveIds, { ...settings, include_ocr_text: true }, trackToolRun);
  const { item, items, caps } = batch;
  const runIds = item?.configKey ? JSON.parse(item.configKey)[0] : effectiveIds;
  const resolvedPolicies = policies.flatMap(option => {
    const included = option.source === 'corporate_mandatory' || runIds.includes(option.id) ||
      (option.source !== 'bundle' && runIds.includes('group.' + option.group)) ||
      (option.source === 'preset' && runIds.includes(autoPolicyIds[0])) ||
      (option.source === 'default' && runIds.includes(autoPolicyIds[0]));
    if (!included) return [];
    const details = catalog?.presets?.find(preset => preset.id === option.id) || savedDetails.find(policy => policy.id === option.id);
    const inherited = (details?.preset_ids || []).flatMap(id =>
      catalog?.presets?.find(preset => preset.id === id)?.rule_ids || []);
    return [{ ...option, rule_ids: [...inherited, ...(details?.rule_ids || []),
      ...(details?.rules_v2 || option.value?.rules || []).map(rule => rule.id)] }];
  });
  const matchedGroups = item?.configKey === batch.configKey
    ? groupsForRules(item.regions.flatMap(region => region.rule_ids || []), resolvedPolicies) : [];

  const { add } = batch;
  const addFiles = useRef(add);
  addFiles.current = add;
  useEffect(() => {
    if (!active) return;
    function paste(event) {
      if (document.querySelector('dialog[open]') ||
          event.target.closest?.('input, textarea, select, [contenteditable="true"]')) return;
      const data = event.clipboardData;
      if (!data) return;
      const files = Array.from(data.files).filter(file => file.type.startsWith('image/'));
      if (!files.length) {
        for (const item of data.items) {
          if (item.kind !== 'file' || !item.type.startsWith('image/')) continue;
          const file = item.getAsFile();
          if (file) files.push(file);
        }
      }
      if (!files.length) return;
      event.preventDefault();
      addFiles.current(files);
    }
    document.addEventListener('paste', paste);
    return () => document.removeEventListener('paste', paste);
  }, [active]);
  useEffect(() => {
    const before = itemStates.current;
    if (items.length < before.size) log('info', items.length ? '이미지를 목록에서 제거했습니다.' : '이미지 목록과 결과를 초기화했습니다.');
    items.forEach(file => {
      const old = before.get(file.id);
      if (old === file.status) return;
      if (file.status === 'ready') log('info', old ? '이미지 탐지 결과를 초기화했습니다.' : '이미지를 추가했습니다.');
      if (file.status === 'uploading') log('info', '이미지 탐지를 시작했습니다.');
      if (file.status === 'done') {
        const partial = file.result?.status === 'partial';
        log(partial ? 'warning' : 'success',
          (partial ? '부분 탐지' : '탐지 완료') + ' · ' + file.regions.length + '개 영역');
        file.result?.warnings?.forEach(warning => log('warning', warningLabels[warning] || warning));
      }
      if (file.status === 'cancelled') log('warning', '이미지 탐지를 취소했습니다.');
      if (file.status === 'failed') log('error', file.error || '이미지 탐지에 실패했습니다.');
    });
    itemStates.current = new Map(items.map(file => [file.id, file.status]));
  }, [items, log]);
  useEffect(() => { if (batch.error) log('error', batch.error); }, [batch.error, log]);
  const stale = Boolean(item?.result && item.configKey !== batch.configKey);
  const anyStale = items.some(file => file.result && file.configKey !== batch.configKey);
  useEffect(() => {
    if (anyStale) log('warning', '탐지 설정이 변경되었습니다. 재탐지한 뒤 저장할 수 있습니다.');
  }, [anyStale, log]);
  if (item && !views.current.has(item.id)) views.current.set(item.id, {});
  const selectable = options => options.filter(option => option.source !== 'corporate_mandatory').map(option => option.id);
  const done = items.filter(f => f.status === 'done');
  const failed = items.filter(f => f.status === 'failed');
  const completed = done.length + failed.length;
  const ready = items.some(f => ['ready', 'failed', 'cancelled'].includes(f.status));
  const options = policies.filter(option => (option.name + ' ' + option.id).toLocaleLowerCase().includes(query.toLocaleLowerCase()));
  snapshots.current = items;
  useEffect(() => () => { snapshots.current = []; }, []);
  useEffect(() => {
    if (!active) return;
    let current = true;
    onRefreshPolicies();
    maskingPolicyApi.listMaskingRecipes().then(data => {
      if (current) setRecipes(data?.recipes || []);
    }).catch(() => {});
    maskingPolicyApi.getPolicyCatalog().then(data => { if (current) setCatalog(data); }).catch(() => {});
    maskingPolicyApi.listSavedPolicies().then(data => {
      if (current) setSavedDetails([...(data?.policies || []), ...(data?.corporate_policies || []), ...(data?.shared_policies || [])]);
    }).catch(() => {});
    return () => { current = false; };
  }, [active, onRefreshPolicies]);
  useEffect(() => {
    function refreshPolicies() {
      if (document.visibilityState === 'visible') onRefreshPolicies();
    }
    document.addEventListener('visibilitychange', refreshPolicies);
    return () => document.removeEventListener('visibilitychange', refreshPolicies);
  }, [onRefreshPolicies]);

  function updateSettings(changes) {
    batch.patchReviews();
    setSettings(old => ({ ...old, ...changes }));
  }
  function selectPolicy(id) {
    selectGroup(policyIds.includes(id) ? policyIds.filter(option => option !== id) : [...policyIds, id]);
  }
  function selectGroup(ids) {
    if (compressImageGroups(ids, policies).length > 8) {
      batch.setError('한 번에 그룹과 개별 정책을 합해 최대 8개까지 선택할 수 있습니다.');
      return;
    }
    batch.patchReviews();
    setAutomatic(false);
    setPolicyIds(ids);
  }
  function applyRecipe(recipeId) {
    const recipe = recipes.find(entry => entry.id === recipeId);
    if (!recipe) return;
    const mode = recipe.processing_mode === 'ai_precision' ? 'semantic' : recipe.processing_mode;
    const configured = recipe.verify_conditions?.policy_ids || (recipe.policy_id ? [recipe.policy_id] : []);
    const ids = [...new Set([...(recipe.preset_ids || []), ...configured])];
    if (compressImageGroups(ids, policies).length > 8 || ids.some(id => !policies.some(option => option.id === id))) {
      batch.setError('이 레시피의 정책을 이미지 도구에서 사용할 수 없습니다.');
      return;
    }
    if (recipe.verify_conditions?.kind === 'policy_collection') {
      selectGroup(ids);
      return;
    }
    if (mode === 'semantic' && !caps.text_llm) {
      batch.setError('이 레시피는 연결된 문자 AI 모델이 필요합니다.');
      return;
    }
    setAutomatic(false);
    setPolicyIds(ids.length ? ids : ['policy.default']);
    updateSettings({
      mode,
      sensitivity: recipe.sensitivity >= 80 ? 'low' : recipe.sensitivity <= 45 ? 'high' : 'normal',
    });
  }
  async function download(all) {
    const selected = all ? items : [item];
    if (!selected.length || !selected.every(file => file?.configKey === batch.configKey && canExport(file))) return;
    setExporting(true);
    try {
      const entries = [];
      const manifest = [];
      for (const [index, file] of selected.entries()) {
        const blob = await exportPng(file);
        const name = all ? 'masked-' + String(index+1).padStart(2,'0') + '.png' : 'masked-image.png';
        entries.push({ name, blob });
        manifest.push({ name, sha256: await sha256(blob), status: file.result.status,
          policy_version: file.result.policy_version, regions: file.regions.filter(r => r.applied !== false).length });
      }
      const blob = all ? await buildZip([...entries, { name: 'manifest.json',
        blob: new Blob([JSON.stringify({ files: manifest }, null, 2)], { type: 'application/json' }) }]) : entries[0].blob;
      if (selected.every(file => snapshots.current.includes(file))) {
        save(blob, all ? 'masked-images.zip' : entries[0].name);
        log('success', all ? `검토한 이미지 ${selected.length}장 ZIP 다운로드를 시작했습니다.` : '검토한 PNG 다운로드를 시작했습니다.');
      }
    } catch (error) { batch.setError(error.message); }
    finally { setExporting(false); }
  }

  async function copyResult() {
    const selected = item;
    if (!selected || selected.configKey !== batch.configKey || !canExport(selected)) return;
    if (!navigator.clipboard?.write || typeof ClipboardItem === 'undefined') {
      batch.setError('이 브라우저는 이미지 복사를 지원하지 않습니다. PNG 다운로드를 이용해 주세요.');
      return;
    }
    setExporting(true);
    let image;
    try {
      image = exportPng(selected).then(blob => {
        if (!snapshots.current.includes(selected)) throw new Error('이미지가 바뀌었습니다. 다시 검토해 주세요.');
        return blob;
      });
      await navigator.clipboard.write([new ClipboardItem({ 'image/png': image })]);
      batch.setError('');
      log('success', '검토한 이미지를 복사했습니다.');
    } catch (error) {
      await image?.catch(() => {});
      batch.setError(error.message || '이미지를 복사하지 못했습니다.');
    } finally {
      setExporting(false);
    }
  }

  return <ToolLayout superWide toolId="image-masking">
    <section className="im-tool tm-shell">
      <header className="tm-topbar sm-control-card">
        <div className="sm-control-actions">
          <select className="tb-btn" aria-label="샘플 불러오기" value="" disabled={batch.busy || batch.adding}
            onChange={async event => {
              const sample = imageSamples[event.target.value];
              if (!sample) return;
              const file = await sampleImage(sample);
              if (file) batch.add([file]);
            }}>
            <option value="">샘플 불러오기</option>
            {Object.entries(imageSamples).map(([id, sample]) => <option key={id} value={id}>{sample.label}</option>)}
          </select>
          <input ref={input} type="file" multiple aria-label="이미지 업로드" accept={TYPES.join(',')} hidden
            onChange={event => { batch.add(Array.from(event.target.files)); event.target.value = ''; }} />
          <button className="tb-btn" disabled={batch.adding} onClick={() => input.current.click()}>파일 열기</button>
          <button className="tb-btn" disabled={!items.length} onClick={() => setResetRequested(true)}>전체 삭제</button>
        </div>
        <button className="tb-btn" onClick={() => dialog.current.showModal()}>가이드</button>
      </header>
      <WorkspaceConfirm request={resetRequested ? {
        title: '전체 초기화할까요?',
        message: '열린 이미지와 마스킹 결과, 편집 내역을 모두 지웁니다.',
        confirmLabel: '전체 초기화',
        onConfirm: batch.clear,
      } : null} onDismiss={() => setResetRequested(false)} />
      <WorkspaceGuide dialogRef={dialog} title="이미지 마스킹 가이드" steps={[
        { title: '이미지 추가', description: '파일을 열거나 Ctrl+V로 이미지를 붙여넣으세요. 샘플로 먼저 연습할 수도 있습니다.' },
        { title: '탐지와 영역 편집', description: '왼쪽 하단에서 자동 마스킹을 실행하세요. 영역을 끌어 옮기거나 모서리로 크기를 조절할 수 있습니다.' },
        { title: '결과 확인과 저장', description: '원본과 결과를 비교해 검토를 확인한 뒤 이미지를 복사하거나 PNG로 다운로드하세요.' },
      ]}>
        <section className="sm-guide-example" aria-label="OCR 편집 예시">
          <strong>탐지에서 빠진 글자 가리기</strong>
          <p>결과의 OCR 테두리를 켜고 글자 영역을 누른 뒤 <b>마스킹 추가</b>를 선택하세요. 같은 위치에서 인식 오류를 제보할 수도 있습니다.</p>
        </section>
        <details className="sm-guide-details"><summary>영역 편집 단축키</summary>
          <dl><dt><kbd>Shift</kbd> + 클릭</dt><dd>여러 영역 선택</dd>
            <dt><kbd>Space</kbd> / <kbd>Delete</kbd></dt><dd>선택 영역 적용·해제 / 삭제</dd>
            <dt><kbd>Ctrl</kbd> + <kbd>Z</kbd> / <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>Z</kbd></dt><dd>실행 취소 / 다시 실행</dd>
            <dt><kbd>Enter</kbd></dt><dd>다각형 그리기 완료</dd></dl>
        </details>
        <details className="sm-guide-details"><summary>화면 이동과 확대</summary>
          <p>빈 곳을 끌어 화면을 이동하세요. <kbd>Ctrl</kbd> + 휠로 확대하거나 <kbd>0</kbd>으로 화면에 맞출 수 있습니다.</p>
        </details>
      </WorkspaceGuide>
      <div className={'tm-workspace im-body sm-card-layout' + (panel ? '' : ' sidebar-collapsed')}>
        <MaskingSidebar className="im-policy" collapsed={!panel} onToggle={() => setPanel(value => !value)} footer={
            <button className="tb-btn tb-btn-primary tm-run-cta" disabled={batch.busy || batch.adding || !items.length ||
              (!automatic && policyIds.some(id => !policies.some(option => option.id === id)))} aria-label={ready || !items.length ? "자동 마스킹" : "전체 재탐지"} onClick={() => batch.run(null, { rerun: true, keepManual })}>{ready || !items.length ? '자동 마스킹' : '전체 재탐지'}</button>
        }>
            <input className="tm-search-input" type="search" aria-label="정책 검색" placeholder="정책 검색"
              disabled={automatic} value={query} onChange={e => setQuery(e.target.value)}/>
            <section className="tm-side-section tm-library-picker">
              <div className="tm-row-between">
                <strong>정책 모음 · 작업 템플릿</strong>
                <Link className="tm-text-btn" aria-label="정책 모음·작업 템플릿 관리" to="/tools/security-masking?tab=recipes">관리</Link>
              </div>
              <select aria-label="정책 모음 또는 작업 템플릿 불러오기" className="tm-full-select"
                value="" onChange={event => applyRecipe(event.target.value)}>
                <option value="">불러오기</option>
                {['policy_collection', 'work_template'].map(kind => {
                  const groupRecipes = recipes.filter(recipe => (recipe.verify_conditions?.kind || 'work_template') === kind);
                  return groupRecipes.length > 0 && <optgroup key={kind} label={kind === 'policy_collection' ? '정책 모음' : '작업 템플릿'}>
                    {groupRecipes.map(recipe => <option key={recipe.id} value={recipe.id}>{recipe.title}</option>)}
                  </optgroup>;
                })}
              </select>
            </section>
            <section className="tm-side-section" aria-label="탐지 정책">
            <div className="tm-row-between">
              <strong>탐지 정책</strong>
              <span className="tm-muted-sm">{automatic ? '자동' : policyIds.length + '개 선택'}</span>
            </div>
            <p className="im-policy-note">필수 규칙은 항상 적용됩니다.</p>
            <PolicySelection automatic={automatic} matchedGroups={matchedGroups} scanned={item?.configKey === batch.configKey}
              options={policies}
              selected={policyIds} onSelect={selectGroup} onAutomatic={enabled => { batch.patchReviews(); setAutomatic(enabled); }}>
              <div className="im-policy-actions">
                <button type="button" className="tm-text-btn" disabled={!options.length}
                  onClick={() => selectGroup([...new Set([...policyIds, ...selectable(options)])])}>전체 선택</button>
                <button type="button" className="tm-text-btn" disabled={!policyIds.length && !automatic}
                  onClick={() => selectGroup([])}>전체 해제</button>
              </div>
              <div className="im-policy-options">
                {options.map(option => {
                  const mandatory = option.source === 'corporate_mandatory';
                  const details = catalog?.presets?.find(preset => preset.id === option.id) ||
                    savedDetails.find(policy => policy.id === option.id) || option;
                  return <label key={option.id} className="sm-policy-row">
                    <input type="checkbox" value={option.id} disabled={mandatory}
                      checked={mandatory || policyIds.includes(option.id)} onChange={() => selectPolicy(option.id)}/>
                    <span className="sm-policy-name">{option.id === 'policy.default' ? '기본 보안 정책' : details.title || option.name}</span>
                    <PolicyDetails policy={details} catalog={catalog} mandatory={mandatory} />
                  </label>;
                })}
                {policiesLoading && !policies.length && <span className="tm-muted-sm" role="status">정책 불러오는 중…</span>}
                {!policiesLoading && policiesError && <button type="button" className="tb-btn" onClick={onRefreshPolicies}>목록 다시 불러오기</button>}
                {policies.length > 0 && !options.length && <span className="tm-muted-sm">검색 결과 없음</span>}
              </div>
            </PolicySelection>
            </section>
            <section className="tm-side-section im-detection-settings" aria-label="탐지 설정">
            <label className="im-field">탐지 방식 <select aria-label="탐지 방식" className="tm-full-select" value={settings.mode} onChange={e => updateSettings({ mode: e.target.value })}>
              <option value="fast">빠른 탐지</option><option value="balanced">균형 탐지</option>
              <option value="semantic" disabled={!caps.text_llm}>AI 정밀 탐지{caps.text_llm ? '' : ' · 연결 안 됨'}</option>
            </select></label>
            <label className="im-field">탐지 민감도 <select aria-label="탐지 민감도" className="tm-full-select" value={settings.sensitivity} onChange={e => updateSettings({ sensitivity: e.target.value })}>
              <option value="low">낮음</option><option value="normal">기본</option><option value="high">높음</option>
            </select></label>
            <details className="im-advanced"><summary>고급 탐지 설정</summary>
            <label className="im-check"><input type="checkbox" checked={settings.medical_layout} onChange={e => updateSettings({ medical_layout: e.target.checked })}/>의료 양식 탐지</label>
            <label className="im-check"><input type="checkbox" disabled={!caps.vision_llm} checked={settings.vision}
              onChange={e => updateSettings({ vision: e.target.checked })}/> 이미지 보완 탐지{caps.vision_llm ? '' : ' · 연결 안 됨'}</label>
            <label className="im-check"><input type="checkbox" checked={settings.codes} onChange={e => updateSettings({ codes: e.target.checked })}/>QR·바코드 위치 탐지</label>
            {items.some(file => file.result) && <label className="im-check"><input type="checkbox" checked={keepManual} onChange={event => setKeepManual(event.target.checked)}/>재탐지 시 직접 추가한 영역 유지</label>}
            </details>
            </section>
        </MaskingSidebar>
        <div className="im-main" onDragOver={event => {
          if (event.dataTransfer.types.includes('Files')) event.preventDefault();
        }} onDrop={event => {
          if (event.dataTransfer.files.length) {
            event.preventDefault();
            batch.add(Array.from(event.dataTransfer.files));
          }
        }}>
          <div className="im-file-strip">
          <div className="im-uploads" aria-label="업로드한 이미지">
            {!items.length && <span className="tm-muted-sm">파일 없음 · Ctrl+V로 이미지 붙여넣기</span>}
            {items.map(file => <div key={file.id} className={'im-file' + (file === item ? ' selected' : '')}>
              <button className="im-file-pick" aria-pressed={file === item} onClick={() => batch.setActive(file.id)}>
                {file.url ? <img src={file.url} alt=""/> : <span className="im-file-placeholder" aria-hidden="true"/>}<span className="im-file-caption"><strong title={file.file.name}>{file.file.name}</strong>
                  <small>{progress[file.status]}</small></span>
              </button>
              <div className="im-file-actions">
                {['cancelled','failed'].includes(file.status) && <button disabled={batch.busy} onClick={() => batch.run([file.id])}>재시도</button>}
                <button aria-label={file.file.name + ' 삭제'} disabled={batch.busy} onClick={() => batch.remove(file.id)}>×</button>
              </div>
            </div>)}
          </div>
          {!!items.length && <div className="im-toolbar im-batch">
            <label>처리 현황 <progress value={completed} max={items.length}/><span> {completed}/{items.length}</span></label>
            {batch.busy && <button onClick={batch.cancel}>처리 취소</button>}
            {failed.length > 1 && <button disabled={batch.busy} onClick={() => batch.run(failed.map(f => f.id))}>실패 이미지 재시도</button>}
            <button disabled={batch.busy || !done.length} onClick={batch.resetResults}>탐지 초기화</button>
            <button className="im-primary" disabled={exporting || !items.every(file => file.configKey === batch.configKey && canExport(file))} onClick={() => download(true)}>전체 ZIP 다운로드</button>
          </div>}
          </div>
          <MaskingWorkbench key={item?.id || 'empty'} view={item ? views.current.get(item.id) : emptyView.current}
            stale={stale} log={log} activity={<WorkspaceLog entries={entries} />} item={item} patch={batch.patch}
            settings={{ ...settings, include_ocr_text: true }} policyIds={effectiveIds} policies={resolvedPolicies} feedback={caps.feedback} busy={batch.busy || exporting} download={() => download(false)} copy={copyResult}/>
        </div>
      </div>
    </section>
  </ToolLayout>;
}
