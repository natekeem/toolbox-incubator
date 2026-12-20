import React, { useEffect, useRef, useState } from 'react';
import { ComparisonDivider } from '../masking-policy/WorkspaceControls';
import { clampBox, mandatoryCovered, renderMask, unionBox } from './maskingGeometry';
import { post } from '../../api/client';
import { CATEGORY_KO_NAMES } from '../text-masking/textMaskingUtils';
import { detectFile } from './useMaskingBatch';
import ImageFeedbackDialog from './ImageFeedbackDialog';
import ImageRegionTooltip from './ImageRegionTooltip';
import { groupsForRules, policyGroupName } from '../masking-policy/PolicySelection';

const toolTips = { rectangle: '끌어서 사각형 추가',
  ellipse: '끌어서 타원 추가', polygon: '꼭짓점을 클릭하고 Enter로 완성' };
const emptyImage = { regions: [], required: [], past: [], future: [], receipts: [], reviewed: false };
const manual = (bbox, shape = 'rectangle', points) => ({
  id: crypto.randomUUID(), category: '수동 영역', bbox, shape, points, sources: [], rule_ids: [],
});
function keepRequired(regions, required) {
  const uncovered = required.filter(region => !mandatoryCovered([region], regions));
  if (!uncovered.length) return regions;
  const ids = new Set(uncovered.map(region => region.id));
  return [...regions.filter(region => !ids.has(region.id)), ...uncovered];
}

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
  const [showText, setShowText] = useState(view.showText ?? true);
  const [ocrSelection, setOcrSelection] = useState(null);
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
  function ocrTip(block) {
    const [left, top, right, bottom] = block.bbox;
    const matches = item.regions.filter(region => {
      const [x, y, r, b] = region.bbox;
      return left < r && right > x && top < b && bottom > y;
    });
    return { ...block, text: !original && matches.some(region => region.applied !== false) ? undefined : block.text,
      rule_ids: matches.flatMap(region => region.rule_ids || []) };
  }

  function showTip(event, region) {
    hideTip();
    if (action.current || pan.current || tool !== 'select') return;
    const target = event.currentTarget;
    tooltipTimer.current = setTimeout(() => {
      if (!target.isConnected || action.current || pan.current) return;
      setTooltip({ region, anchor: target.getBoundingClientRect() });
    }, 240);
  }
  const spaceHeld = useRef(false);
  const pan = useRef(null);
  const [compare, setCompare] = useState(true);
  const [original, setOriginal] = useState(false);
  const [tool, setTool] = useState('select');
  const [draft, setDraft] = useState(null);
  const [vertices, setVertices] = useState([]);
  const [scanning, setScanning] = useState(false);
  const [feedbackTarget, setFeedbackTarget] = useState(null);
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
  const ocrBlocks = result?.ocr_blocks || [];
  const selectedBlock = showText && ocrSelection?.result === result
    ? ocrBlocks.find(block => block.id === ocrSelection.id) : null;
  useEffect(() => { Object.assign(view, { zoom, linked, showText, sourceZoom }); }, [view, zoom, linked, showText, sourceZoom]);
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
  }, [bitmap, compare, file]);

  useEffect(() => {
    if (!bitmap || dimensionsMismatch || !resultCanvas.current) return;
    let regions = draft ? item.regions.map(r => draft.id === r.id ? draft : r) : item.regions;
    if (draft && !draft.id) regions = [...regions, draft];
    renderMask(resultCanvas.current, bitmap, original ? [] : regions);
  }, [bitmap, dimensionsMismatch, item.regions, draft, original, result]);

  const change = fn => patch(item.id, current => current.result === item.result ? fn(current) : current);
  const canEditHistory = Boolean(result && !dimensionsMismatch && !busy && !scanning);
  const initialRegions = result ? keepRequired(item.initialRegions || result.regions, item.required) : [];
  const canReset = canEditHistory && (initialRegions.length !== item.regions.length ||
    initialRegions.some((region, index) => item.regions[index] !== region));

  function applyEdit(update, message) {
    let applied = false;
    change(current => {
      const next = update(current);
      applied = next !== current;
      return next;
    });
    if (applied) log('info', message);
    return applied;
  }

  function commit(update, message) {
    let blocked = false;
    applyEdit(current => {
      const regions = update(current.regions);
      if (regions.length === current.regions.length && regions.every((region, index) => region === current.regions[index])) return current;
      blocked = !mandatoryCovered(current.required, regions);
      return blocked ? current : alter(current, regions);
    }, message);
    if (blocked) log('warning', '필수 탐지 영역이 가려지도록 모양과 범위를 유지해 주세요.');
  }

  function updateSelected(changes) {
    commit(regions => regions.map(r => selected.includes(r.id) ? { ...r, ...changes } : r), '마스킹 표현을 변경했습니다.');
  }
  function undo() {
    if (!canEditHistory) return;
    applyEdit(current => !current.past.length ? current : { ...current, reviewed: false,
      regions: keepRequired(current.past.at(-1), current.required),
      past: current.past.slice(0, -1), future: [current.regions, ...current.future] }, '마스킹 편집을 실행 취소했습니다.');
  }
  function redo() {
    if (!canEditHistory) return;
    applyEdit(current => !current.future.length ? current : { ...current, reviewed: false,
      regions: keepRequired(current.future[0], current.required),
      past: [...current.past, current.regions], future: current.future.slice(1) }, '마스킹 편집을 다시 실행했습니다.');
  }
  function resetEdits() {
    if (!canReset) return;
    applyEdit(current => alter(current, keepRequired(current.initialRegions || current.result.regions, current.required)),
      '초기 마스킹 결과로 복원했습니다.');
    clearSelection();
    setDraft(null);
    setVertices([]);
    setTool('select');
    setOriginal(false);
  }
  function remove() {
    commit(regions => regions.filter(r => !selected.includes(r.id)), '선택한 마스킹 영역을 삭제했습니다.');
    setSelected([]);
  }
  function duplicate() {
    const copies = chosen.map(region => {
      const [a,b,c,d] = region.bbox;
      const dx = Math.min(12, width-c), dy = Math.min(12, height-d);
      return { ...region, id: crypto.randomUUID(), bbox: [a+dx,b+dy,c+dx,d+dy] };
    });
    commit(regions => [...regions, ...copies], '선택한 마스킹 영역을 복제했습니다.');
    setSelected(copies.map(r => r.id));
  }
  function merge() {
    const merged = { ...manual(unionBox(chosen)), category: chosen[0].category };
    commit(regions => [...regions.filter(r => !selected.includes(r.id)), merged], '선택한 마스킹 영역을 병합했습니다.');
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
    commit(regions => regions.map(r => selected.includes(r.id) && !r.mandatory ? { ...r, applied: apply } : r), apply ? '선택 영역에 마스킹을 적용했습니다.' : '선택 영역의 마스킹을 해제했습니다.');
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
    if (!region && tool === 'select') return;
    if (region && tool !== 'select') return;
    e.stopPropagation();
    e.preventDefault();
    e.currentTarget.closest('.im-workbench')?.focus({ preventScroll: true });
    if (region) {
      setOcrSelection(null);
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
    const { resize } = action.current;
    action.current = null;
    setDraft(null);
    if (!next) return;
    if (next.id) commit(regions => regions.map(r => r.id === next.id ? next : r),
      resize ? '마스킹 영역의 크기를 변경했습니다.' : '마스킹 영역을 이동했습니다.');
    else addRegion(manual(next.bbox, next.shape));
  }
  function addRegion(region) {
    commit(regions => [...regions, region], '마스킹 영역을 추가했습니다.');
    setSelected([region.id]);
    setTool('select');
    setOcrSelection(null);
  }
  function finishPolygon() {
    if (vertices.length < 3) return;
    const xs = vertices.map(p => p[0]), ys = vertices.map(p => p[1]);
    const bbox = clampBox([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], width, height);
    const [x,y,right,bottom] = bbox;
    addRegion(manual(bbox, 'polygon', vertices.map(([a,b]) => [(a-x)/(right-x), (b-y)/(bottom-y)])));
    setVertices([]);
  }

  function clearSelection() {
    setSelected([]);
    setOcrSelection(null);
  }

  function selectRegion(event, region) {
    setOcrSelection(null);
    setSelected(list => event.shiftKey || event.ctrlKey || event.metaKey
      ? list.includes(region.id) ? list.filter(id => id !== region.id) : [...list, region.id] : [region.id]);
  }

  function boxStyle([a, b, c, d]) {
    return { left: a / width * 100 + '%', top: b / height * 100 + '%',
      width: (c - a) / width * 100 + '%', height: (d - b) / height * 100 + '%' };
  }

  function ocrBox([left, top, right, bottom]) {
    const glyphHeight = bottom - top;
    const horizontal = Math.max(5, Math.min(28, Math.ceil(glyphHeight * .22)));
    const vertical = Math.max(3, Math.min(16, Math.ceil(glyphHeight * .15)));
    return clampBox([left - horizontal, top - vertical, right + horizontal, bottom + vertical], width, height);
  }

  function applySelectedMask() {
    if (selectedBlock) {
      setOriginal(false);
      addRegion(manual(ocrBox(selectedBlock.bbox)));
      return;
    }
    commit(regions => regions.map(region => region.id === feedbackRegion.id
      ? { ...region, applied: true } : region), '선택한 마스킹 영역을 다시 적용했습니다.');
  }

  function selectDrawingTool(id) {
    clearSelection();
    setVertices([]);
    setTool(current => current === id ? 'select' : id);
  }

  function shortcut(event) {
    if (!bitmap || dimensionsMismatch || event.target.closest('input,select,textarea,dialog,[contenteditable]:not([contenteditable="false"]),.sm-work-log')) return;
    const key = event.key.toLowerCase();
    if (result && (event.ctrlKey || event.metaKey) && !event.altKey && ['z', 'y'].includes(key)) {
      event.preventDefault();
      if (key === 'y' || event.shiftKey) redo(); else undo();
      return;
    }
    if (event.target.closest('button,summary') && event.key !== 'Escape') return;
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
          { ...region, bbox: region.bbox.map((value, i) => value + (i % 2 ? dy : dx)) } : region), '마스킹 영역을 이동했습니다.');
      }
      return;
    }
    if (event.key === 'Escape') { hideTip(); setVertices([]); setTool('select'); clearSelection(); }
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

  function viewportEvents(isResult = false) {
    return {
      onPointerDownCapture: event => {
        pan.current = null;
        if (!bitmap || event.button !== 0 || event.pointerType === 'touch') return;
        if (!spaceHeld.current && ((isResult && tool !== 'select') || event.target.closest('.im-region, .im-region-feedback-anchor'))) return;
        const el = event.currentTarget;
        const canScroll = el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight;
        if (!canScroll) return;
        pan.current = { id: event.pointerId, x: event.clientX, y: event.clientY,
          left: el.scrollLeft, top: el.scrollTop, moved: false };
        if (spaceHeld.current) {
          event.preventDefault();
          event.stopPropagation();
          el.setPointerCapture(event.pointerId);
        }
      },
      onPointerMove: event => {
        const drag = pan.current;
        if (drag?.id !== event.pointerId) return;
        const dx = event.clientX - drag.x;
        const dy = event.clientY - drag.y;
        if (!drag.moved && Math.abs(dx) + Math.abs(dy) < 4) return;
        const el = event.currentTarget;
        if (!drag.moved) { drag.moved = true; el.setPointerCapture(event.pointerId); hideTip(); }
        el.scrollTo(drag.left - dx, drag.top - dy);
      },
      onPointerCancel: () => { pan.current = null; },
      onPointerLeave: () => { if (!pan.current?.moved) pan.current = null; },
      onClick: event => {
        const dragged = pan.current?.moved;
        pan.current = null;
        if (isResult && tool === 'select' && !dragged && !event.target.closest('.im-region, button')) clearSelection();
      },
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
  }, [bitmap, compare, width, height, linked]);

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

  async function sendFeedback(event, pattern) {
    const { region } = feedbackTarget;
    const report = await post('/api/image-masking/feedback', { event, rule_ids: region.rule_ids?.slice(0, 20) || [],
      review_receipt: item.result.review_receipt, category: region.category || null, pattern: pattern || null,
      grid_cell: [Math.floor(5 * region.bbox[0] / width), Math.floor(5 * region.bbox[1] / height)] });
    log('success', report.candidate_created ? '학습 및 개선에 규칙 후보를 추가했습니다.' : '영역 피드백을 보냈습니다.');
  }

  const feedbackRegion = selectedBlock || (!original && chosen.length === 1 ? draft || chosen[0] : null);
  const canMaskSelection = selectedBlock
    ? !mandatoryCovered([{ ...selectedBlock, mandatory: true }], item.regions)
    : feedbackRegion?.applied === false;
  const canGiveFeedback = Boolean(result?.review_receipt && !stale && !busy && !dimensionsMismatch);
  function openFeedback(region, isOcr = false) {
    if (!region || !canGiveFeedback) return;
    hideTip();
    const kind = isOcr ? 'ocr' : region.sources?.length ? 'mask' : 'manual';
    setFeedbackTarget({ kind, region, name: isOcr ? 'OCR 텍스트 영역 ' + region.id
      : CATEGORY_KO_NAMES[region.category] || region.category });
  }

  const feedbackBox = feedbackRegion && (selectedBlock ? ocrBox(selectedBlock.bbox) : feedbackRegion.bbox);
  const belowFeedback = feedbackBox && feedbackBox[1] < height * .13;
  const alignFeedbackRight = feedbackBox && feedbackBox[0] + feedbackBox[2] >= width;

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
    <button disabled={!bitmap} aria-label="축소" onClick={() => zoomBy(.8)}>−</button>
    <button disabled={!bitmap} aria-label="화면 맞춤" onClick={() => setViewZoom(null)}>{(compare ? sourceScale : zoom) === null ? '맞춤' : Math.round((compare ? sourceScale : zoom) * 100) + '%'}</button>
    <button disabled={!bitmap} aria-label="확대" onClick={() => zoomBy(1.25)}>+</button>
    <button disabled={!bitmap} onClick={() => setViewZoom(1)}>실제 크기</button>
    <button disabled={!bitmap} aria-label="나란히 비교" title="나란히 비교" aria-pressed={compare}
      onClick={() => setCompare(value => !value)}>비교</button>
    {compare && <button disabled={!bitmap} aria-label="확대·이동 동기화" title="확대·이동 동기화" aria-pressed={linked}
      onClick={() => { if (linked) setSourceZoom(zoom); setLinked(!linked); }}>동기화</button>}
  </div>;
  return <section className="im-workbench" tabIndex={0} onKeyDown={shortcut}
    onKeyUp={event => { if (event.key === ' ') spaceHeld.current = false; }}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) spaceHeld.current = false; }}
    aria-label="이미지 편집기">
    {tooltip && <ImageRegionTooltip region={tooltip.region} anchor={tooltip.anchor}
      groupNames={groupsForRules(tooltip.region.rule_ids || [], policies).map(policyGroupName)}
      name={CATEGORY_KO_NAMES[tooltip.region.category] || tooltip.region.category || 'OCR 텍스트 영역'}
      policyNames={[...new Set((tooltip.region.rule_ids || []).map(id =>
        policies.find(policy => policy.rule_ids?.includes(id))?.name ||
          (id.startsWith('pii.') && policyIds.includes('policy.default') ? '기본 보안 정책' : null)).filter(Boolean))]} />}
    <div className="im-edit-grid">
      <div className="im-comparison-stack">
      <div className={'im-previews' + (compare ? ' compare sm-comparison' : '')}>
        {compare && <div className="im-preview-card"><header><h3>원본</h3>{viewTools}</header><div className={'im-viewport' + (sourceScale === null ? ' is-fit' : '')} ref={source} {...viewportEvents()} onScroll={event => sync(event.currentTarget, preview, 'sourceScroll')}>
          {file ? <div className="im-stage" style={stageStyle(bitmap?.width || width, bitmap?.height || height, sourceScale)}>
            <canvas ref={originalCanvas} aria-label="원본 이미지" hidden={!bitmap} />
          </div> : <div className="im-empty-state">이미지 없음</div>}
        </div>{file && <span className="im-document-caption" title={file.name}>{file.name}</span>}</div>}
        {compare && <ComparisonDivider />}
        <div className="im-preview-card"><header><h3>마스킹 결과</h3>{!compare && viewTools}
          <div className="im-view-tools im-result-tools">
            <button disabled={!canEditHistory || !item.past.length} aria-label="실행 취소" aria-keyshortcuts="Control+Z Meta+Z" title="실행 취소 (Ctrl+Z)" onClick={undo}>↶</button>
            <button disabled={!canEditHistory || !item.future.length} aria-label="다시 실행" aria-keyshortcuts="Control+Shift+Z Meta+Shift+Z Control+Y Meta+Y" title="다시 실행 (Ctrl+Shift+Z)" onClick={redo}>↷</button>
            <button disabled={!canReset} title="초기 마스킹 결과로 복원" onClick={resetEdits}>초기화</button>
            <button disabled={!result || !ocrBlocks.length} aria-pressed={showText}
              onClick={() => { setShowText(value => !value); hideTip(); }}>OCR 테두리</button>
            <button disabled={!result} aria-pressed={original} onClick={() => setOriginal(value => !value)}>
              {original ? '마스킹 보기' : '원본 보기'}
            </button>
          </div>
        </header><div className={'im-viewport' + (zoom === null ? ' is-fit' : '')} ref={preview} {...viewportEvents(true)} onScroll={event => { hideTip(); sync(event.currentTarget, source, 'resultScroll'); }}>
          {!result || dimensionsMismatch ? <div className="im-empty-state" role="status">{
            ['queued', 'uploading', 'processing'].includes(item.status) ? '탐지 중…' : '결과 없음'
          }</div> : <div className={'im-stage tool-' + tool} ref={stage} style={stageStyle(width, height, zoom)}
            onPointerDown={e => begin(e)} onPointerMove={move} onPointerUp={end}
            onPointerCancel={() => { action.current = null; setDraft(null); }}>
            <canvas ref={resultCanvas} aria-label="마스킹 미리보기"/>
            {showText && ocrBlocks.map((block, index) => <button type="button" key={block.id}
              className="im-ocr-block" data-testid="image-ocr-block"
              style={boxStyle(ocrBox(block.bbox))} aria-pressed={selectedBlock?.id === block.id}
              aria-label={'OCR 텍스트 영역 ' + (index + 1)}
              onPointerEnter={event => showTip(event, ocrTip(block))} onPointerLeave={hideTip}
              onFocus={event => showTip(event, ocrTip(block))} onBlur={hideTip}
              onPointerDown={event => event.stopPropagation()}
              onClick={() => { setSelected([]); setOcrSelection({ id: block.id, result }); hideTip(); }} />)}
            {!original && item.regions.map(region => {
              const current = draft?.id === region.id ? draft : region;
              const isSelected = selected.includes(region.id);
              return <div key={region.id} data-region-id={region.id}
                onPointerEnter={event => showTip(event, region)} onPointerLeave={hideTip}
                className={'im-region' + (isSelected ? ' selected' : '') + (region.applied === false ? ' uncovered' : '')}
                style={boxStyle(current.bbox)}
                onPointerDown={e => { if (tool === 'select') begin(e, region); }}
                onDoubleClick={() => {
                  if (region.mandatory) return;
                  commit(list => list.map(r => r.id === region.id ? { ...r, applied: r.applied === false } : r),
                    region.applied === false ? '마스킹 영역을 다시 적용했습니다.' : '마스킹 영역을 해제했습니다.');
                }}>
                {isSelected && <span className="im-handle" onPointerDown={e => begin(e, region, true)}/>}
              </div>;
            })}
            {feedbackBox && tool === 'select' && <div
              className={'im-region-feedback-anchor' + (belowFeedback ? ' is-below' : '') + (alignFeedbackRight ? ' align-end' : '')}
              style={boxStyle(feedbackBox)}>
              <div className="im-region-actions" onPointerDown={event => event.stopPropagation()}>
                {canMaskSelection && <button type="button" disabled={!canEditHistory} onClick={applySelectedMask}>마스킹 추가</button>}
                {feedback && <button type="button" disabled={!canGiveFeedback}
                  onClick={() => openFeedback(feedbackRegion, Boolean(selectedBlock))}>영역 피드백</button>}
              </div>
            </div>}
            {vertices.map(([x,y], i) => <i key={i} className="im-vertex" style={{ left: x/width*100+'%', top: y/height*100+'%' }}/>)}
          </div>}
        </div></div>
      </div>
      {activity}
      </div>
      <aside className="im-panel" aria-label="결과 옵션">
        <h3>결과 옵션</h3>
        <div className="im-panel-body" onScroll={hideTip}>
        <div className="im-result-fields">
        <section className="im-option-group">
          <h4>마스킹 추가</h4>
          <fieldset className="im-toolbar im-shape-tools" aria-label="추가할 영역 모양"
            disabled={!result || dimensionsMismatch || original}>
            {[['rectangle', '사각형'], ['ellipse', '타원'], ['polygon', '다각형']].map(([id, name]) =>
              <button type="button" key={id} title={toolTips[id]} aria-pressed={tool === id}
                onClick={() => selectDrawingTool(id)}>{name}</button>)}
            {tool === 'polygon' && <button type="button" className="im-finish-drawing"
              onClick={finishPolygon} disabled={vertices.length < 3}>다각형 완성</button>}
          </fieldset>
        </section>
        <section className="im-region-properties im-option-group">
          <h4>마스킹 표현 <small>{chosen.length ? chosen.length + '개 선택' : '선택 없음'}</small></h4>
          <fieldset className="im-appearance" disabled={!chosen.length || !result || dimensionsMismatch || original}>
            <label>모양 <select aria-label="모양" value={chosen[0]?.shape || 'rectangle'}
              onChange={event => updateSelected({ shape: event.target.value })}>
              <option value="rectangle">사각형</option><option value="ellipse">타원</option><option value="polygon">다각형</option>
            </select></label>
            <label>채움 <select aria-label="채움" value={chosen[0]?.style || 'solid'}
              onChange={event => updateSelected({ style: event.target.value })}>
              <option value="solid">단색</option><option value="pattern">패턴</option><option value="label">라벨</option>
            </select></label>
            <label>색상 <input type="color" aria-label="색상" value={chosen[0]?.color || '#000000'}
              onChange={event => updateSelected({ color: event.target.value })}/></label>
          </fieldset>
        </section>
        <section className="im-option-group">
          <h4>영역 편집</h4>
          <fieldset className="im-toolbar im-edit-actions" disabled={!result || dimensionsMismatch || original}>
            <button onClick={duplicate} disabled={!chosen.length}>복제</button>
            <button onClick={merge} disabled={chosen.length < 2}>병합</button>
          </fieldset>
          <fieldset className="im-toolbar im-selection-actions" disabled={!result || dimensionsMismatch || original}>
            <button onClick={toggle} disabled={!chosen.some(r => !r.mandatory)}>선택 적용·해제</button>
            <button onClick={remove} disabled={!chosen.length}>선택 삭제</button>
            <select aria-label="영역 선택" value="" disabled={!chosen.length} onChange={event => {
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
            </select>
          </fieldset>
        </section>
        <section className="im-option-group">
          <h4>적용 및 재탐지</h4>
          <fieldset className="im-toolbar im-shape-tools" disabled={!result || dimensionsMismatch || original}>
            <button disabled={!item.regions.length} onClick={() => commit(list => list.map(r => r.applied === false ? { ...r, applied: true } : r), '전체 마스킹 영역을 적용했습니다.')}>전체 적용</button>
            <button disabled={!item.regions.some(r => !r.mandatory)} title="필수 영역은 유지됩니다"
              onClick={() => commit(list => list.map(r => r.mandatory || r.applied === false ? r : { ...r, applied: false }), '선택 가능한 마스킹 영역을 모두 해제했습니다.')}>전체 해제</button>
            <button onClick={redetect} disabled={stale || !chosen.length || scanning || busy || item.receipts.length >= 11}>부분 재탐지</button>
          </fieldset>
        </section>
        <section className="im-region-list im-option-group" aria-label="영역 목록">
          <h4>영역 목록</h4>
          <p className="im-region-count">전체 {item.regions.length}개 · 적용 {item.regions.filter(r => r.applied !== false).length}개 · 필수 {item.required.length}개</p>
          <ul onScroll={hideTip}>{!item.regions.length && <li className="im-region-empty">표시할 영역이 없습니다.</li>}
            {item.regions.map((region, index) => {
              const name = CATEGORY_KO_NAMES[region.category] || region.category;
              const pressed = selected.includes(region.id);
              return <li key={region.id} className={pressed ? 'is-selected' : undefined}>
                <button type="button" className="im-region-row" aria-pressed={pressed}
                  onClick={event => selectRegion(event, region)}
                  onPointerEnter={event => showTip(event, region)} onPointerLeave={hideTip}
                  onFocus={event => showTip(event, region)} onBlur={hideTip}>
                  <span title={name}>{name}</span>
                  {region.mandatory && <small>필수</small>}
                  {region.applied === false && <small>해제</small>}
                </button>
                {feedback && <button type="button" className="im-row-feedback" disabled={!canGiveFeedback}
                  aria-label={name + ' (' + (index + 1) + ') 피드백'} onClick={() => openFeedback(region)}>피드백</button>}
              </li>;
            })}
          </ul>
        </section>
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
    {feedbackTarget && <ImageFeedbackDialog target={feedbackTarget} send={sendFeedback}
      onDismiss={() => setFeedbackTarget(null)} />}
  </section>;
}
