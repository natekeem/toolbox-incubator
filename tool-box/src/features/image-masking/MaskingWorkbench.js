import React, { useEffect, useRef, useState } from 'react';
import { ComparisonDivider } from '../masking-policy/WorkspaceControls';
import { createPortal } from 'react-dom';
import { clampBox, mandatoryCovered, renderMask, unionBox } from './maskingGeometry';
import { post } from '../../api/client';
import { CATEGORY_KO_NAMES } from '../text-masking/textMaskingUtils';
import { detectFile } from './useMaskingBatch';

const toolTips = { select: '클릭으로 선택, Shift+클릭으로 추가 선택', rectangle: '끌어서 사각형 추가',
  ellipse: '끌어서 타원 추가', polygon: '꼭짓점을 클릭하고 Enter로 완성' };
const emptyImage = { regions: [], required: [], past: [], future: [], receipts: [], reviewed: false };
const manual = (bbox, shape = 'rectangle', points) => ({
  id: crypto.randomUUID(), category: '수동 영역', bbox, shape, points, sources: [], rule_ids: [],
});
const alter = (item, regions) => ({
  ...item, regions, reviewed: false, past: [...item.past.slice(-39), item.regions], future: [],
});

export function canExport(item) {
  return item?.result && item.reviewed && mandatoryCovered(item.required, item.regions) &&
    item.result.exportable !== false &&
    (item.result.status === 'completed' || item.result.partial_export_allowed);
}

export async function exportPng(item) {
  const form = new FormData();
  const receipts = [item.result.review_receipt, ...item.receipts];
  const regions = item.regions.filter(region => region.applied !== false).map(region => ({
    bbox: region.bbox, category: region.category, shape: region.shape, color: region.color,
    style: region.style, points: region.points,
  }));
  form.append('file', item.file, 'upload');
  form.append('review', JSON.stringify({ receipts, regions, checked: item.reviewed }));
  const token = window.localStorage.getItem('tb.token');
  const response = await fetch('/api/image-masking/export', { method: 'POST', body: form, cache: 'no-store',
    headers: token ? { Authorization: 'Bearer ' + token } : {} });
  if (!response.ok) {
    const payload = await response.json();
    throw new Error(payload.detail || 'PNG를 생성할 수 없습니다.');
  }
  return response.blob();
}

export default function MaskingWorkbench({ item = emptyImage, patch, policyIds, settings, download, copy, activity, log, busy, feedback, stale, view, policies }) {
  const [bitmap, setBitmap] = useState(null);
  const [imageError, setImageError] = useState('');
  const [selected, setSelected] = useState([]);
  const [zoom, setZoom] = useState(view.zoom ?? null);
  const [linked, setLinked] = useState(view.linked ?? true);
  const [sourceZoom, setSourceZoom] = useState(view.sourceZoom ?? null);
  const [tips, setTips] = useState(view.tips ?? true);
  const [tooltip, setTooltip] = useState(null);
  const tooltipTimer = useRef(null);
  const hideTip = () => {
    clearTimeout(tooltipTimer.current);
    setTooltip(null);
  };
  useEffect(() => {
    function dismiss(event) {
      if (event.key !== 'Escape') return;
      clearTimeout(tooltipTimer.current);
      setTooltip(null);
    }
    window.addEventListener('keydown', dismiss);
    return () => {
      window.removeEventListener('keydown', dismiss);
      clearTimeout(tooltipTimer.current);
    };
  }, []);
  function showTip(event, region) {
    hideTip();
    if (!tips || hand || action.current || pan.current || tool !== 'select') return;
    const target = event.currentTarget;
    tooltipTimer.current = setTimeout(() => {
      if (!target.isConnected || action.current || pan.current) return;
      const rect = target.getBoundingClientRect();
      setTooltip({ region, left: Math.max(8, Math.min(rect.left, window.innerWidth - 268)),
        top: rect.bottom + 120 < window.innerHeight ? rect.bottom + 8 : Math.max(8, rect.top - 116) });
    }, 240);
  }
  const [hand, setHand] = useState(false);
  const spaceHeld = useRef(false);
  const pan = useRef(null);
  const [compare, setCompare] = useState(true);
  const [original, setOriginal] = useState(false);
  const [focus, setFocus] = useState(false);
  const [tool, setTool] = useState('select');
  const [draft, setDraft] = useState(null);
  const [vertices, setVertices] = useState([]);
  const [scanning, setScanning] = useState(false);
  const [feedbackType, setFeedbackType] = useState('missed');
  const [feedbackPattern, setFeedbackPattern] = useState('');
  const [sendingFeedback, setSendingFeedback] = useState(false);
  const resultCanvas = useRef(null), originalCanvas = useRef(null);
  const preview = useRef(null), source = useRef(null), stage = useRef(null);
  const action = useRef(null), scan = useRef(null);
  const result = item.result;
  const file = item.file;
  const expectedWidth = result?.image.width;
  const expectedHeight = result?.image.height;
  const dimensionsMismatch = Boolean(bitmap && expectedWidth &&
    (bitmap.width !== expectedWidth || bitmap.height !== expectedHeight));
  const width = expectedWidth || bitmap?.width || 1;
  const height = expectedHeight || bitmap?.height || 1;
  const chosen = item.regions.filter(r => selected.includes(r.id));
  useEffect(() => { Object.assign(view, { zoom, linked, tips, sourceZoom }); }, [view, zoom, linked, tips, sourceZoom]);
  useEffect(() => {
    preview.current?.scrollTo(...(view.resultScroll || [0, 0]));
    source.current?.scrollTo(...(view.sourceScroll || [0, 0]));
  }, [view]);

  useEffect(() => {
    if (!file) return;
    let keep = true, decoded;
    createImageBitmap(file, { imageOrientation: 'from-image' }).then(image => {
      if (!keep) { image.close(); return; }
      decoded = image;
      setBitmap(image);
    }).catch(() => { if (keep) setImageError('원본을 열 수 없습니다.'); });
    return () => { keep = false; decoded?.close(); scan.current?.abort(); };
  }, [file]);

  useEffect(() => {
    if (bitmap && originalCanvas.current) renderMask(originalCanvas.current, bitmap, []);
  }, [bitmap, compare, focus, file]);

  useEffect(() => {
    if (!bitmap || dimensionsMismatch || !resultCanvas.current) return;
    let regions = draft ? item.regions.map(r => draft.id === r.id ? draft : r) : item.regions;
    if (draft && !draft.id) regions = [...regions, draft];
    renderMask(resultCanvas.current, bitmap, original ? [] : regions);
  }, [bitmap, dimensionsMismatch, item.regions, draft, original, focus, result]);

  const change = fn => patch(item.id, current => current.result === item.result ? fn(current) : current);
  const commit = fn => change(current => {
    const regions = fn(current.regions);
    return mandatoryCovered(current.required, regions) ? alter(current, regions) : current;
  });
  function updateSelected(changes) {
    commit(regions => regions.map(r => selected.includes(r.id) ? { ...r, ...changes } : r));
  }
  function undo() {
    change(current => !current.past.length ? current : { ...current, reviewed: false,
      regions: current.past.at(-1), past: current.past.slice(0, -1), future: [current.regions, ...current.future] });
  }
  function redo() {
    change(current => !current.future.length ? current : { ...current, reviewed: false,
      regions: current.future[0], future: current.future.slice(1), past: [...current.past, current.regions] });
  }
  function remove() {
    commit(regions => regions.filter(r => !selected.includes(r.id)));
    setSelected([]);
  }
  function duplicate() {
    const copies = chosen.map(region => {
      const [a,b,c,d] = region.bbox;
      const dx = Math.min(12, width-c), dy = Math.min(12, height-d);
      return { ...region, id: crypto.randomUUID(), bbox: [a+dx,b+dy,c+dx,d+dy] };
    });
    commit(regions => [...regions, ...copies]);
    setSelected(copies.map(r => r.id));
  }
  function merge() {
    const merged = { ...manual(unionBox(chosen)), category: chosen[0].category };
    commit(regions => [...regions.filter(r => !selected.includes(r.id)), merged]);
    setSelected([merged.id]);
  }
  function selectAligned(axis) {
    const selectedBox = unionBox(chosen);
    const from = selectedBox[axis], to = selectedBox[axis+2];
    setSelected(item.regions.filter(region => {
      const a = region.bbox[axis], b = region.bbox[axis+2];
      return (a+b)/2 >= from && (a+b)/2 < to;
    }).map(region => region.id));
  }
  function toggle() {
    const apply = chosen.some(r => r.applied === false);
    commit(regions => regions.map(r => selected.includes(r.id) && !r.mandatory ? { ...r, applied: apply } : r));
  }

  function point(e) {
    const rect = stage.current.getBoundingClientRect();
    return [Math.max(0, Math.min(width, Math.round((e.clientX-rect.left)*width/rect.width))),
      Math.max(0, Math.min(height, Math.round((e.clientY-rect.top)*height/rect.height)))];
  }
  function begin(e, region, resize = false) {
    hideTip();
    if (original || e.button !== 0) return;
    if (tool === 'polygon') {
      setVertices(points => [...points, point(e)]);
      return;
    }
    if (!region && tool === 'select') { setSelected([]); return; }
    if (region && tool !== 'select') return;
    e.stopPropagation();
    e.preventDefault();
    e.currentTarget.closest('.im-workbench')?.focus({ preventScroll: true });
    if (region) {
      const multi = e.shiftKey || e.ctrlKey || e.metaKey;
      setSelected(list => multi ? list.includes(region.id) ? list.filter(id => id !== region.id) : [...list, region.id] : [region.id]);
      if (multi) return;
    }
    e.currentTarget.setPointerCapture(e.pointerId);
    action.current = { id: e.pointerId, point: point(e), region, resize };
  }
  function displacement(e) {
    const [x,y] = point(e);
    const { point: [a,b], region, resize } = action.current;
    const dx = x-a, dy = y-b;
    if (Math.abs(dx) + Math.abs(dy) < 3) return null;
    if (!region) return { bbox: clampBox([Math.min(x,a), Math.min(y,b), Math.max(x,a), Math.max(y,b)], width, height), shape: tool };
    const [l,t,r,d] = region.bbox;
    const mx = Math.max(-l, Math.min(dx, width-r)), my = Math.max(-t, Math.min(dy, height-d));
    return { ...region, bbox: resize ? clampBox([l,t,r+dx,d+dy], width, height) : [l+mx,t+my,r+mx,d+my] };
  }
  function move(e) {
    if (action.current?.id === e.pointerId) setDraft(displacement(e));
  }
  function end(e) {
    if (action.current?.id !== e.pointerId) return;
    const next = displacement(e);
    action.current = null;
    setDraft(null);
    if (!next) return;
    if (next.id) commit(regions => regions.map(r => r.id === next.id ? next : r));
    else addRegion(manual(next.bbox, next.shape));
  }
  function addRegion(region) {
    commit(regions => [...regions, region]);
    setSelected([region.id]);
    setTool('select');
  }
  function finishPolygon() {
    if (vertices.length < 3) return;
    const xs = vertices.map(p => p[0]), ys = vertices.map(p => p[1]);
    const bbox = clampBox([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], width, height);
    const [x,y,right,bottom] = bbox;
    addRegion(manual(bbox, 'polygon', vertices.map(([a,b]) => [(a-x)/(right-x), (b-y)/(bottom-y)])));
    setVertices([]);
  }

  function shortcut(event) {
    if (!bitmap || dimensionsMismatch || event.target.closest('input,select,textarea,button,summary,dialog,[contenteditable="true"],.sm-work-log')) return;
    if (event.key === '+' || event.key === '-' || event.key === '0' || event.key === '1') {
      event.preventDefault();
      if (event.key === '0') setViewZoom(null);
      else if (event.key === '1') setViewZoom(1);
      else zoomBy(event.key === '+' ? 1.25 : .8);
      return;
    }
    if (!result) return;
    if (!event.ctrlKey && !event.metaKey && !event.altKey && !original) {
      const mode = { v: 'select', r: 'rectangle', e: 'ellipse', p: 'polygon' }[event.key.toLowerCase()];
      if (mode) { event.preventDefault(); setTool(mode); setVertices([]); return; }
    }
    const direction = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
    if (direction && chosen.length && !original && !event.ctrlKey && !event.metaKey) {
      event.preventDefault();
      const step = event.shiftKey ? 10 : 1;
      const dx = direction[0] * step, dy = direction[1] * step;
      if (chosen.every(({ bbox: [x, y, r, b] }) => x + dx >= 0 && y + dy >= 0 && r + dx <= width && b + dy <= height)) {
        commit(regions => regions.map(region => selected.includes(region.id) ?
          { ...region, bbox: region.bbox.map((value, i) => value + (i % 2 ? dy : dx)) } : region));
      }
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
      event.preventDefault();
      if (event.shiftKey) redo(); else undo();
    } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'y') { event.preventDefault(); redo(); }
    else if (event.key === 'Escape') { hideTip(); setVertices([]); setTool('select'); setFocus(false); setSelected([]); }
    else if (event.key === 'Delete' && chosen.length) { event.preventDefault(); remove(); }
    else if (event.key === 'Enter' && tool === 'polygon') finishPolygon();
    else if (event.key === ' ') { event.preventDefault(); spaceHeld.current = true; }
  }

  function sync(from, to, side) {
    view[side] = [from.scrollLeft, from.scrollTop];
    if (linked && to.current) {
      if (Math.abs(to.current.scrollLeft - from.scrollLeft) > 1) to.current.scrollLeft = from.scrollLeft;
      if (Math.abs(to.current.scrollTop - from.scrollTop) > 1) to.current.scrollTop = from.scrollTop;
    }
  }

  function fitScale(viewport) {
    return Math.min(1, viewport.clientWidth / width, viewport.clientHeight / height);
  }

  function zoomBy(factor) {
    const viewport = source.current || preview.current;
    if (!viewport || !bitmap) return;
    const next = value => Math.max(.02, Math.min(4, (value ?? fitScale(viewport)) * factor));
    if (linked || !source.current) setZoom(next);
    else setSourceZoom(next);
  }

  function setViewZoom(value) {
    setZoom(value);
    setSourceZoom(value);
  }

  function viewportEvents() {
    return {
      onPointerDownCapture: event => {
        if ((!hand && !spaceHeld.current) || event.button !== 0) return;
        event.preventDefault();
        event.stopPropagation();
        const el = event.currentTarget;
        pan.current = { id: event.pointerId, x: event.clientX + el.scrollLeft, y: event.clientY + el.scrollTop };
        el.setPointerCapture(event.pointerId);
      },
      onPointerMove: event => {
        if (pan.current?.id !== event.pointerId) return;
        event.currentTarget.scrollTo(pan.current.x - event.clientX, pan.current.y - event.clientY);
      },
      onLostPointerCapture: () => { pan.current = null; },
    };
  }
  useEffect(() => {
    const panes = [source.current, preview.current].filter(Boolean);
    const wheel = event => {
      if (!bitmap || !event.ctrlKey || !event.currentTarget.clientWidth) return;
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.25 : .8;
      const fit = fitScale(event.currentTarget);
      const setPaneZoom = !linked && event.currentTarget === source.current ? setSourceZoom : setZoom;
      setPaneZoom(value => Math.max(.02, Math.min(4, (value ?? fit) * factor)));
    };
    panes.forEach(pane => pane.addEventListener('wheel', wheel, { passive: false }));
    return () => panes.forEach(pane => pane.removeEventListener('wheel', wheel));
  }, [bitmap, compare, width, height, linked, focus]);

  function zoomSelection() {
    const [x,y,r,b] = unionBox(chosen);
    const viewport = preview.current;
    const next = Math.min(4, viewport.clientWidth/(r-x+40), viewport.clientHeight/(b-y+40));
    setZoom(next);
    requestAnimationFrame(() => {
      viewport.scrollTo((x+r)*next/2-viewport.clientWidth/2, (y+b)*next/2-viewport.clientHeight/2);
      if (preview.current) sync(preview.current, source, 'resultScroll');
    });
  }

  async function redetect() {
    if (stale) return;
    const controller = new AbortController();
    scan.current = controller;
    setScanning(true);
    log('info', '선택 영역 재탐지를 시작했습니다.');
    try {
      const data = await detectFile(item, policyIds, { ...settings, crop: unionBox(chosen) }, item.result.policy_version, controller.signal);
      if (controller.signal.aborted) return;
      const existing = new Set(item.regions.map(r => r.category + ':' + r.bbox.join(',')));
      const found = data.regions.filter(r => !existing.has(r.category + ':' + r.bbox.join(',')))
        .map(r => ({ ...r, block_group: null, id: crypto.randomUUID() }));
      change(current => ({ ...alter(current, [...current.regions, ...found]),
        required: [...current.required, ...found.filter(r => r.mandatory)],
        receipts: [...current.receipts, data.review_receipt] }));
      log('success', found.length ? found.length + '개 영역을 추가했습니다.' : '추가 영역을 찾지 못했습니다.');
    } catch (error) { if (!controller.signal.aborted) log('error', error.message); }
    finally { if (!controller.signal.aborted) setScanning(false); }
  }

  async function sendFeedback() {
    setSendingFeedback(true);
    try {
      const region = chosen[0];
      const report = await post('/api/image-masking/feedback', { event: feedbackType, rule_ids: region?.rule_ids || [],
        review_receipt: item.result.review_receipt, category: region?.category || null, pattern: feedbackPattern || null,
        policy_id: policyIds.length === 1 && policyIds[0].startsWith('pol-') ? policyIds[0] : null,
        grid_cell: region ? [Math.floor(5*region.bbox[0]/width), Math.floor(5*region.bbox[1]/height)] : null });
      log('success', report.candidate_created ? '학습 및 개선에 규칙 후보를 추가했습니다.' : '개선 피드백을 저장했습니다.');
    } catch (error) { log('error', error.message); }
    finally { setSendingFeedback(false); }
  }

  const sourceScale = linked ? zoom : sourceZoom;
  const stageStyle = (w, h, scale) => ({
    '--im-image-aspect': w / h,
    '--im-image-width': w + 'px',
    width: scale === null ? undefined : w * scale + 'px',
    aspectRatio: w / h,
  });
  const required = mandatoryCovered(item.required, item.regions);
  const permitted = result?.status === 'completed' || result?.partial_export_allowed;
  useEffect(() => {
    if (imageError || dimensionsMismatch) log('error', imageError || '원본과 탐지 영역의 이미지 크기가 일치하지 않습니다.');
  }, [imageError, dimensionsMismatch, log]);
  useEffect(() => {
    if (result && !permitted) log('warning', '현재 탐지 상태에서는 파일을 저장할 수 없습니다.');
    if (result?.exportable === false) log('warning', '필수 탐지 상태를 확인할 수 없습니다. 다시 탐지해 주세요.');
  }, [result, permitted, log]);
  useEffect(() => {
    if (!required) log('warning', '필수 탐지 영역을 모두 덮어야 파일을 저장할 수 있습니다.');
  }, [required, log]);

  const viewTools = <div className="im-view-tools" aria-label="이미지 보기 도구">
    <button disabled={!bitmap} onClick={() => setViewZoom(null)}>화면 맞춤</button>
    <button disabled={!bitmap} onClick={() => setViewZoom(1)}>실제 크기</button>
    <button disabled={!bitmap} aria-pressed={hand} onClick={() => setHand(v => !v)}>화면 이동</button>
    <details className="im-view-options">
      <summary>보기 옵션</summary>
      <fieldset disabled={!bitmap} className="im-toolbar">
        <button aria-label="축소" onClick={() => zoomBy(.8)}>−</button>
        <span>{(compare ? sourceScale : zoom) === null ? '맞춤' : Math.round((compare ? sourceScale : zoom) * 100) + '%'}</span>
        <button aria-label="확대" onClick={() => zoomBy(1.25)}>+</button>
        <button aria-pressed={compare} onClick={() => setCompare(v => !v)}>나란히 비교</button>
        <button aria-pressed={linked} onClick={() => { if (linked) setSourceZoom(zoom); setLinked(!linked); }}>확대·이동 동기화</button>
        <button aria-pressed={tips} onClick={() => { hideTip(); setTips(v => !v); }}>영역 설명</button>
        <button disabled={!result} aria-pressed={original} onClick={() => setOriginal(v => !v)}>{original ? '마스킹 보기' : '원본 보기'}</button>
        <button disabled={!chosen.length} onClick={zoomSelection}>선택 영역 확대</button>
        <button onClick={() => setFocus(v => !v)}>{focus ? '전체 화면 닫기' : '전체 화면'}</button>
      </fieldset>
    </details>
  </div>;
  return <section className={'im-workbench' + (focus ? ' im-full' : '')} tabIndex={0} onKeyDown={shortcut}
    onKeyUp={event => { if (event.key === ' ') spaceHeld.current = false; }}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) spaceHeld.current = false; }}
    aria-label="이미지 편집기">
    {tooltip && tips && createPortal(
      <div role="tooltip" className="im-region-tip" style={{ left: tooltip.left, top: tooltip.top }}>
        <strong>{CATEGORY_KO_NAMES[tooltip.region.category] || tooltip.region.category}</strong>
        <div>{(tooltip.region.rule_ids || []).map(id =>
          policies.find(policy => policy.rule_ids?.includes(id))?.name).filter(Boolean)
          .filter((name, index, all) => all.indexOf(name) === index).join(', ')
          || policies.filter(policy => policyIds.includes(policy.id)).map(policy => policy.name).join(', ')
          || (tooltip.region.mandatory ? '필수 탐지 규칙' : '영역 정보')}</div>
        <div>{(tooltip.region.sources || []).join(', ') || '수동 지정'}
          {tooltip.region.confidence_score != null && ' · ' + tooltip.region.confidence_score.toFixed(2)}</div>
        <div>{tooltip.region.mandatory ? '필수 마스킹' : '선택 마스킹'}</div>
      </div>, document.body)}
    <div className="im-edit-grid">
      <div className="im-comparison-stack">
      <div className={'im-previews' + (compare ? ' compare sm-comparison' : '')}>
        {compare && <div className="im-preview-card"><header><h3>원본</h3>{viewTools}</header><div className={'im-viewport' + (sourceScale === null ? ' is-fit' : '')} ref={source} {...viewportEvents()} onScroll={event => sync(event.currentTarget, preview, 'sourceScroll')}>
          {file ? <div className="im-stage" style={stageStyle(bitmap?.width || width, bitmap?.height || height, sourceScale)}>
            <canvas ref={originalCanvas} aria-label="원본 이미지" hidden={!bitmap} />
          </div> : <div className="im-empty-state">이미지 없음</div>}
        </div>{file && <span className="im-document-caption" title={file.name}>{file.name}</span>}</div>}
        {compare && <ComparisonDivider />}
        <div className="im-preview-card"><header><h3>{original ? '원본 비교' : '마스킹 결과'}</h3>{!compare && viewTools}</header><div className={'im-viewport' + (zoom === null ? ' is-fit' : '')} ref={preview} {...viewportEvents()} onScroll={event => { hideTip(); sync(event.currentTarget, source, 'resultScroll'); }}>
          {!result || dimensionsMismatch ? <div className="im-empty-state" role="status">{
            ['queued', 'uploading', 'processing'].includes(item.status) ? '탐지 중…' : '결과 없음'
          }</div> : <div className={'im-stage tool-' + tool} ref={stage} style={stageStyle(width, height, zoom)}
            onPointerDown={e => begin(e)} onPointerMove={move} onPointerUp={end}
            onPointerCancel={() => { action.current = null; setDraft(null); }}>
            <canvas ref={resultCanvas} aria-label="마스킹 미리보기"/>
            {!original && item.regions.map(region => {
              const current = draft?.id === region.id ? draft : region;
              const [a,b,c,d] = current.bbox;
              const isSelected = selected.includes(region.id);
              return <div key={region.id} data-region-id={region.id}
                onPointerEnter={event => showTip(event, region)} onPointerLeave={hideTip}
                className={'im-region' + (isSelected ? ' selected' : '') + (region.applied === false ? ' uncovered' : '')}
                style={{ left: a/width*100+'%', top: b/height*100+'%', width: (c-a)/width*100+'%', height: (d-b)/height*100+'%' }}
                onPointerDown={e => { if (tool === 'select') begin(e, region); }}
                onDoubleClick={() => commit(list => list.map(r => r.id === region.id && !r.mandatory ? { ...r, applied: r.applied === false } : r))}>
                {isSelected && <span className="im-handle" onPointerDown={e => begin(e, region, true)}/>}
              </div>;
            })}
            {vertices.map(([x,y], i) => <i key={i} className="im-vertex" style={{ left: x/width*100+'%', top: y/height*100+'%' }}/>)}
          </div>}
        </div></div>
      </div>
      {activity}
      </div>
      <aside className="im-panel" aria-label="결과 옵션">
        <h3>결과 옵션</h3>
        <div className="im-panel-body">
        <div className="im-result-fields">
        <section className="im-option-group"><h4>영역 도구</h4>
        <div className="im-toolbar">
          {[['select','선택'],['rectangle','사각형'],['ellipse','타원'],['polygon','다각형']].map(([id, name]) =>
            <button key={id} title={toolTips[id]} aria-pressed={tool === id} disabled={!result || dimensionsMismatch || original} onClick={() => { setTool(id); setVertices([]); }}>{name}</button>)}
          {tool === 'polygon' && <button onClick={finishPolygon} disabled={vertices.length < 3}>다각형 완성</button>}
        </div>
        </section>
        <section className="im-region-list im-option-group" aria-label="영역 목록">
        <h4>영역 목록</h4>
        <p className="im-region-count">전체 {item.regions.length}개 · 적용 {item.regions.filter(r => r.applied !== false).length}개 · 필수 {item.required.length}개</p>
        <ul>{!item.regions.length && <li className="im-region-empty">표시할 영역이 없습니다.</li>}{item.regions.map(r => <li key={r.id}>
          <button aria-pressed={selected.includes(r.id)} onClick={e => setSelected(list => e.shiftKey || e.ctrlKey || e.metaKey
            ? list.includes(r.id) ? list.filter(id => id !== r.id) : [...list, r.id] : [r.id])}>
            <strong>{CATEGORY_KO_NAMES[r.category] || r.category}{r.mandatory ? ' · 필수' : ''}</strong>
            {selected.includes(r.id) && <small>{r.bbox.join(', ')}</small>}
            {selected.includes(r.id) && r.sources?.length > 0 && <small>{r.sources.join(' · ')} · {r.rule_ids.join(', ')}
              {r.coverage === 'ocr_block' && ' · OCR 블록 전체'}
              {r.ocr_confidence != null && ' · OCR 점수 ' + r.ocr_confidence.toFixed(2)}</small>}
          </button></li>)}</ul></section>
        <section className="im-region-properties im-option-group">
          <h4>선택 영역 속성 <small>{chosen.length ? chosen.length + '개 선택' : '선택 없음'}</small></h4>
          <fieldset className="im-toolbar" disabled={!chosen.length || !result || dimensionsMismatch || original}>
          <label>카테고리 <select value={chosen[0]?.category || '수동 영역'} onChange={e => updateSelected({ category: e.target.value })}>
            {[...new Set(['수동 영역', ...item.regions.map(r => r.category)])].map(category => <option key={category}>{category}</option>)}
          </select></label>
          <label>모양 <select value={chosen[0]?.shape || 'rectangle'} onChange={e => updateSelected({ shape: e.target.value })}>
            <option value="rectangle">사각형</option><option value="ellipse">타원</option><option value="polygon">다각형</option>
          </select></label>
          <label>표현 <select value={chosen[0]?.style || 'solid'} onChange={e => updateSelected({ style: e.target.value })}>
            <option value="solid">단색</option><option value="pattern">패턴</option><option value="label">라벨</option>
          </select></label>
          <label>색상 <input type="color" value={chosen[0]?.color || '#000000'} onChange={e => updateSelected({ color: e.target.value })}/></label>
          <button onClick={() => updateSelected({ color: '#000000' })}>검정</button>
          <button onClick={() => updateSelected({ color: '#ffffff' })}>흰색</button>
          </fieldset>
        </section>
        <section className="im-option-group"><h4>영역 편집</h4>
        <fieldset className="im-toolbar" disabled={!result || dimensionsMismatch}>
          <button onClick={undo} disabled={!item.past.length}>실행 취소</button><button onClick={redo} disabled={!item.future.length}>다시 실행</button>
          <button onClick={toggle} disabled={!chosen.some(r => !r.mandatory)}>선택 적용·해제</button>
          <button onClick={remove} disabled={!chosen.length}>선택 삭제</button>
        </fieldset>
        </section>
        <details className="im-more-edit"><summary>세부 편집</summary>
        <fieldset className="im-toolbar" disabled={!result || dimensionsMismatch || original}>
          <button onClick={duplicate} disabled={!chosen.length}>복제</button>
          <button onClick={merge} disabled={chosen.length < 2}>병합</button>
          <button disabled={!item.regions.length} onClick={() => commit(list => list.map(r => ({ ...r, applied: true })))}>전체 적용</button>
          <button disabled={!item.regions.some(r => !r.mandatory)} title="필수 영역은 유지됩니다"
            onClick={() => commit(list => list.map(r => r.mandatory ? r : { ...r, applied: false }))}>전체 해제</button>
          <button onClick={redetect} disabled={stale || !chosen.length || scanning || busy || item.receipts.length >= 11}>부분 재탐지</button>
        </fieldset>
        <label className="im-toolbar">영역 선택 <select aria-label="영역 선택" value="" disabled={!chosen.length} onChange={event => {
          const mode = event.target.value;
          if (mode === 'row' || mode === 'column') { selectAligned(mode === 'row' ? 1 : 0); return; }
          const field = mode === 'category' ? 'category' : 'block_group';
          const groups = new Set(chosen.map(region => region[field]).filter(Boolean));
          setSelected(item.regions.filter(region => groups.has(region[field])).map(region => region.id));
        }}>
          <option value="">선택 확장</option>
          <option value="row" title="선택 영역과 높이가 겹치는 범위">같은 행 선택</option>
          <option value="column" title="선택 영역과 가로 위치가 겹치는 범위">같은 열 선택</option>
          <option value="ocr" disabled={!chosen.some(region => region.block_group)}>동일한 인식 텍스트 선택</option>
          <option value="category">동일 카테고리 선택</option>
        </select></label>
        </details>
        {feedback && result && !dimensionsMismatch && <details><summary>개선 피드백</summary><div className="im-toolbar"><label>개선 피드백 <select value={feedbackType} onChange={e => setFeedbackType(e.target.value)}>
          {[['missed','탐지 누락'],['false_positive','잘못된 탐지'],['resized','크기 수정'],['added','영역 추가'],
            ['deleted','영역 삭제'],['recategorized','카테고리 수정'],['repeated_miss','반복 누락'],['repeated_value','반복 값'],['layout','레이아웃 수정'],['ocr_error','OCR 오류']]
            .map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select></label><label>값 형식<select value={feedbackPattern} onChange={e => setFeedbackPattern(e.target.value)}>
          <option value="">형식 지정 안 함</option><option value="reference_code">영문 코드와 번호</option>
          <option value="account">계좌번호 형식</option></select></label><button onClick={sendFeedback} disabled={sendingFeedback}>피드백 저장</button>
        </div></details>}
        </div>
        </div>
        <div className="tm-release-bar im-release-bar">
        <label className="im-review"><input type="checkbox" checked={item.reviewed}
          disabled={!result || dimensionsMismatch || stale || !required || original || !bitmap || scanning} onChange={e => { const reviewed = e.target.checked; change(current => ({ ...current, reviewed })); }}/>
          영역과 탐지 상태를 검토했습니다.</label>
        <div className="tm-badge-row im-export-actions">
          <button className="tb-btn" disabled={busy || dimensionsMismatch || stale || !canExport(item) || original || !bitmap || scanning}
            onClick={copy}>이미지 복사</button>
          <button className="tb-btn tb-btn-primary" disabled={busy || dimensionsMismatch || stale || !canExport(item) || original || !bitmap || scanning}
            onClick={download}>PNG 다운로드</button>
        </div>
        </div>
      </aside>
    </div>
  </section>;
}
