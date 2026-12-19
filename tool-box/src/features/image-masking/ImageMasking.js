import React, { useEffect, useRef, useState } from 'react';
import ToolLayout from '../../components/common/ToolLayout';
import useToolEvent from '../../hooks/useToolEvent';
import { post } from '../../api/client';
import { useAuth } from '../../auth/AuthContext';
import WithMaskingPolicies from '../masking-policy/WithMaskingPolicies';
import { clampBox, MAX_BYTES, renderMask, sha256, TYPES } from './maskingGeometry';
import './ImageMasking.css';

const warnings = {
  semantic_detection_disabled: '의미 기반 탐지는 꺼져 있습니다.',
  no_ocr_blocks: '읽을 수 있는 문자를 찾지 못했습니다.',
  low_ocr_confidence: '일부 문자의 인식 신뢰도가 낮습니다.',
};

export default function ImageMasking() {
  const { user } = useAuth();
  return <WithMaskingPolicies key={user.id} Component={ImageEditor} />;
}

function ImageEditor({ policies, onRefreshPolicies }) {
  const { trackToolRun } = useToolEvent('image-masking');
  const [file, setFile] = useState(null);
  const [policyId, setPolicyId] = useState('policy.default');
  const [result, setResult] = useState(null);
  const [regions, setRegions] = useState([]);
  const [selected, setSelected] = useState('');
  const [original, setOriginal] = useState(false);
  const [reviewed, setReviewed] = useState(false);
  const [zoom, setZoom] = useState(100);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const input = useRef(null);
  const image = useRef(null);
  const canvas = useRef(null);
  const drag = useRef(null);
  const generation = useRef(0);
  useEffect(() => () => { generation.current++; image.current?.close(); }, []);
  useEffect(() => {
    if (result && canvas.current) renderMask(canvas.current, image.current, original ? [] : regions);
  }, [result, regions, original]);

  function clearAnalysis() {
    generation.current++;
    image.current?.close();
    image.current = null;
    drag.current = null;
    setResult(null);
    setRegions([]);
    setSelected('');
    setReviewed(false);
    setOriginal(false);
    setBusy(false);
    setError('');
    setZoom(100);
  }
  function chooseFile(next) {
    clearAnalysis();
    input.current.value = '';
    if (next && (!TYPES.includes(next.type) || next.size > MAX_BYTES)) {
      setFile(null);
      setError('12 MiB 이하의 PNG, JPEG, WebP 파일을 선택하세요.');
    } else setFile(next);
  }
  async function run() {
    const policy = policies.find(p => p.id === policyId);
    if (!file || !policy) return;
    clearAnalysis();
    const active = generation.current;
    setBusy(true);
    try {
      const form = new FormData();
      form.append('file', file, 'upload');
      form.append('policy_id', policy.id);
      const response = await post('/api/image-masking/detect', form);
      const data = response.data;
      if (!response.success || data?.requires_review !== true ||
          data?.image?.coordinate_system !== 'pixel_xyxy_exclusive' ||
          data.image.sha256 !== await sha256(file)) throw new Error('분석 결과와 원본 이미지가 일치하지 않습니다.');
      if (active !== generation.current) return;
      const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
      if (active !== generation.current) { bitmap.close(); return; }
      if (bitmap.width !== data.image.width || bitmap.height !== data.image.height) {
        bitmap.close();
        throw new Error('보정된 이미지 크기가 탐지 좌표와 일치하지 않습니다.');
      }
      image.current = bitmap;
      setRegions(data.regions);
      setResult(data);
      trackToolRun();
    } catch (err) {
      if (active === generation.current) setError(err.message || '탐지에 실패했습니다.');
    } finally {
      if (active === generation.current) setBusy(false);
    }
  }

  function point(event) {
    const rect = canvas.current.getBoundingClientRect();
    return [Math.round((event.clientX - rect.left) * result.image.width / rect.width),
      Math.round((event.clientY - rect.top) * result.image.height / rect.height)];
  }
  function down(event, region, resize) {
    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { id: region.id, pointer: event.pointerId, start: point(event), box: region.bbox, resize };
    setSelected(region.id);
    setReviewed(false);
  }
  function move(event) {
    const action = drag.current;
    if (!action || action.pointer !== event.pointerId) return;
    const [x, y] = point(event);
    const dx = x - action.start[0], dy = y - action.start[1];
    const [a, b, c, d] = action.box;
    const { width, height } = result.image;
    const left = Math.min(Math.max(0, a + dx), width - (c - a));
    const top = Math.min(Math.max(0, b + dy), height - (d - b));
    const bbox = action.resize ? clampBox([a, b, c + dx, d + dy], width, height)
      : [left, top, left + c - a, top + d - b];
    setRegions(list => list.map(r => r.id === action.id ? { ...r, bbox } : r));
    setReviewed(false);
  }
  function add() {
    const { width, height } = result.image;
    const id = 'manual-' + crypto.randomUUID();
    const bbox = clampBox([width / 3, height / 3, width / 2, height / 2], width, height);
    setRegions(list => [...list, { id, bbox, category: '수동 영역' }]);
    setSelected(id);
    setOriginal(false);
    setReviewed(false);
  }
  function remove() {
    setRegions(list => list.filter(r => r.id !== selected));
    setSelected('');
    setReviewed(false);
  }
  async function download() {
    if (!reviewed || !result || original) return;
    const active = generation.current;
    const output = document.createElement('canvas');
    renderMask(output, image.current, regions);
    const blob = await new Promise(resolve => output.toBlob(resolve, 'image/png'));
    if (!blob) return setError('PNG를 생성할 수 없습니다.');
    if (generation.current !== active) return;
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = 'masked-image.png';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  return <ToolLayout title="AI Image Masking" description="탐지된 영역을 원본과 비교하고 필요한 부분을 가린 뒤 PNG로 저장하세요." toolId="image-masking" wide>
    <section className="im-tool">
      <div className="im-inputs">
        <label className="im-drop" onDragOver={e => e.preventDefault()} onDrop={e => {
          e.preventDefault(); chooseFile(e.dataTransfer.files[0]);
        }}>
          <strong>{file ? file.name : '이미지를 놓거나 파일 선택'}</strong>
          <small>PNG · JPEG · WebP / 최대 12 MiB · 1,200만 픽셀</small>
          <input ref={input} type="file" aria-label="이미지 업로드" accept={TYPES.join(',')} onChange={e => chooseFile(e.target.files[0])} />
        </label>
        <label className="im-policy">탐지 정책<select value={policyId} onChange={e => { clearAnalysis(); setPolicyId(e.target.value); }}>
          {policies.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select></label>
        <button className="im-primary" disabled={!file || !policies.some(p => p.id === policyId) || busy} onClick={run}>{busy ? '문자 탐지 중…' : '자동 마스킹'}</button>
        <button disabled={!file && !error} onClick={() => chooseFile(null)}>초기화</button>
      </div>
      {error && <p role="alert" className="im-error">{error}</p>}
      {!policies.length && <p role="status">사용 가능한 정책을 확인하고 있습니다. <button onClick={onRefreshPolicies}>목록 다시 불러오기</button></p>}
      {busy && <p role="status">문자와 마스킹 좌표를 찾고 있습니다.</p>}
      {result && <>
        <p role="status" className="im-notice"><strong>{result.status === 'partial' ? '일부 탐지만 수행됨' : '탐지 완료'} · 검토 필요</strong>
          {' '}{result.warnings.map(w => warnings[w] || w).join(' ')}
        </p>
        <div className="im-editor"><div className="im-preview">
          <div className="im-toolbar"><button onClick={() => setOriginal(v => !v)}>{original ? '마스킹 보기' : '원본 보기'}</button>
            <button aria-label="축소" disabled={zoom <= 50} onClick={() => setZoom(v => v - 25)}>−</button>
            <output>{zoom}%</output><button aria-label="확대" disabled={zoom >= 250} onClick={() => setZoom(v => v + 25)}>+</button></div>
          <div className="im-viewport"><div className="im-stage" style={{ width: zoom + '%' }}
            onPointerMove={move} onLostPointerCapture={() => { drag.current = null; }}>
            <canvas ref={canvas} aria-label={original ? '원본 이미지' : '마스킹 미리보기'} />
            {!original && regions.map(r => {
              const [a,b,c,d] = r.bbox, { width, height } = result.image;
              return <div key={r.id} className={'im-region' + (selected === r.id ? ' selected' : '')}
                style={{ left: a/width*100+'%', top: b/height*100+'%', width: (c-a)/width*100+'%', height: (d-b)/height*100+'%' }}
                onPointerDown={e => down(e, r, false)}>
                <span className="im-handle" onPointerDown={e => down(e, r, true)} />
              </div>;
            })}
          </div></div>
        </div><aside className="im-panel"><h2>마스킹 영역 <span>{regions.length}</span></h2>
          <div className="im-toolbar"><button onClick={add}>영역 추가</button><button onClick={remove} disabled={!selected}>선택 삭제</button></div>
          <ul>{regions.map(r => <li key={r.id}><button aria-pressed={selected === r.id} onClick={() => setSelected(r.id)}>
            <strong>{r.category}</strong><small>{r.bbox.join(', ')}</small>
          </button></li>)}</ul>
          <label><input type="checkbox" checked={reviewed} disabled={original} onChange={e => setReviewed(e.target.checked)} /> 영역과 경고를 검토했습니다.</label>
          <button className="im-primary" disabled={!reviewed || original} onClick={download}>PNG 다운로드</button>
        </aside></div>
      </>}
    </section>
  </ToolLayout>;
}
