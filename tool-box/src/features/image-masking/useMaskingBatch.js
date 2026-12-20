import { useEffect, useRef, useState } from 'react';
import { get } from '../../api/client';
import { MAX_BYTES, sha256, TYPES } from './maskingGeometry';

const limits = { max_files: 5, max_file_bytes: MAX_BYTES, max_batch_bytes: 50 * 1024 * 1024 };
const fresh = { result: null, regions: [], initialRegions: null, required: [], receipts: [], past: [], future: [], reviewed: false };
const mib = bytes => Math.floor(bytes / (1024 * 1024));

async function thumbnail(file) {
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, 224 / bitmap.width, 88 / bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/png"));
    return blob ? URL.createObjectURL(blob) : null;
  } catch { return null; }
  finally { bitmap?.close(); }
}

function retryDelay(signal, seconds) {
  return new Promise(resolve => {
    const finish = () => { clearTimeout(timer); signal.removeEventListener("abort", finish); resolve(); };
    const timer = setTimeout(finish, seconds * 1000);
    signal.addEventListener("abort", finish, { once: true });
    if (signal.aborted) finish();
  });
}

export async function detectFile(item, policyIds, settings, version, signal, onStatus) {
  const form = new FormData();
  form.append('file', item.file, 'upload');
  policyIds.forEach(id => form.append('policy_id', id));
  form.append('settings', JSON.stringify(settings));
  if (version) form.append('policy_version', version);
  const token = window.localStorage.getItem('tb.token');
  const jobId = crypto.randomUUID();
  const headers = { 'X-Image-Job': jobId };
  if (token) headers.Authorization = 'Bearer ' + token;
  const request = () => fetch('/api/image-masking/detect', {
    method: 'POST', body: form, signal, cache: 'no-store', headers,
  });
  let polling = false, finished = false;
  const timer = onStatus && setInterval(async () => {
    if (polling || signal.aborted) return;
    polling = true;
    try {
      const state = await fetch('/api/image-masking/status/' + jobId, { headers, signal, cache: 'no-store' });
      if (state.ok && !finished) onStatus((await state.json()).state);
    } catch { /* The regular request owns error reporting. */ }
    finally { polling = false; }
  }, 750);
  let response;
  try {
    response = await request();
    const seconds = Number(response.headers.get('Retry-After'));
    if ([409, 429, 503].includes(response.status) && seconds > 0 && seconds <= 10) {
      onStatus?.('queued');
      await response.body?.cancel();
      await retryDelay(signal, seconds);
      response = await request();
    }
  } finally { finished = true; clearInterval(timer); }
  const payload = await response.json();
  if (!response.ok || !payload.success) {
    throw new Error(payload.detail || '이미지를 처리할 수 없습니다.');
  }
  const result = payload.data;
  if (result.requires_review !== true || result.image.coordinate_system !== 'pixel_xyxy_exclusive' ||
      result.image.sha256 !== item.digest) throw new Error('분석 결과와 원본이 일치하지 않습니다.');
  return result;
}

export function useMaskingBatch(policyIds, settings, track) {
  const [items, setItems] = useState([]);
  const [activeId, setActive] = useState(null);
  const [caps, setCaps] = useState(limits);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState('');
  const local = useRef([]);
  const active = useRef(null);
  const runVersion = useRef(null);
  const generation = useRef(0);
  const uploading = useRef(false);
  const configKey = JSON.stringify([policyIds, settings]);
  const update = fn => {
    local.current = fn(local.current);
    setItems(local.current);
  };
  const patch = (id, fn) => update(list => list.map(item => item.id === id ? fn(item) : item));

  useEffect(() => {
    let alive = true;
    get('/api/image-masking/capabilities').then(data => { if (alive) setCaps(data); }).catch(() => {});
    return () => {
      alive = false;
      generation.current++;
      active.current?.abort();
      local.current.forEach(item => URL.revokeObjectURL(item.url));
    };
  }, []);

  async function add(files) {
    if (uploading.current) return;
    uploading.current = true;
    setAdding(true);
    setError('');
    const current = generation.current;
    try {
      for (const file of files) {
        if (generation.current !== current) return;
        const list = local.current;
        if (list.length >= caps.max_files) { setError('최대 ' + caps.max_files + '장까지 추가할 수 있습니다.'); break; }
        if (!TYPES.includes(file.type) || file.size > caps.max_file_bytes) {
          setError('파일당 ' + mib(caps.max_file_bytes) + ' MiB 이하의 PNG, JPEG, WebP를 선택하세요.');
          continue;
        }
        if (list.reduce((sum, item) => sum + item.file.size, 0) + file.size > caps.max_batch_bytes) {
          setError('전체 파일 용량은 ' + mib(caps.max_batch_bytes) + ' MiB 이하여야 합니다.');
          continue;
        }
        const digest = await sha256(file);
        if (generation.current !== current) return;
        if (local.current.some(item => item.digest === digest)) { setError('이미 추가된 이미지를 건너뛰었습니다.'); continue; }
        const url = await thumbnail(file);
        if (generation.current !== current) { if (url) URL.revokeObjectURL(url); return; }
        const id = crypto.randomUUID();
        const item = { ...fresh, id, file, digest, url, status: 'ready' };
        setActive(previous => previous || id);
        update(previous => [...previous, item]);
      }
    } finally { uploading.current = false; setAdding(false); }
  }

  function cancel() {
    active.current?.abort();
    active.current = null;
    update(list => list.map(item => ['queued', 'processing', 'uploading'].includes(item.status) ? { ...item, status: 'cancelled' } : item));
    setBusy(false);
  }

  function resetResults() {
    cancel();
    runVersion.current = null;
    update(list => list.map(item => ({ ...item, ...fresh, status: 'ready', error: '' })));
  }

  function clear() {
    generation.current++;
    cancel();
    local.current.forEach(item => URL.revokeObjectURL(item.url));
    update(() => []);
    setActive(null);
    setError('');
    runVersion.current = null;
  }

  function remove(id) {
    URL.revokeObjectURL(local.current.find(item => item.id === id).url);
    update(list => list.filter(item => item.id !== id));
    if (activeId === id) setActive(local.current[0]?.id || null);
    if (!local.current.length) runVersion.current = null;
  }

  async function run(ids = null, { rerun = false, keepManual = true } = {}) {
    if (active.current || !policyIds.length) return;
    const queue = local.current.filter(item => (rerun || ['ready', 'failed', 'cancelled'].includes(item.status)) && (!ids || ids.includes(item.id)));
    if (!queue.length) return;
    const job = new AbortController();
    active.current = job;
    runVersion.current = null;
    setBusy(true);
    setError('');
    const waiting = new Set(queue.map(item => item.id));
    update(list => list.map(item => waiting.has(item.id) ? { ...item, status: 'queued' } : item));
    for (const item of queue) {
      if (job.signal.aborted) return;
      patch(item.id, current => ({ ...current, status: 'uploading', reviewed: false, error: '' }));
      try {
        const result = await detectFile(item, policyIds, settings, runVersion.current, job.signal, status => {
          if (!job.signal.aborted) patch(item.id, current => ({ ...current, status }));
        });
        if (job.signal.aborted) return;
        runVersion.current = result.policy_version;
        patch(item.id, current => {
          const regions = [...result.regions, ...(keepManual ? current.regions.filter(region => !region.sources?.length) : [])];
          return { ...current, ...fresh, status: 'done', result, configKey, regions,
            initialRegions: regions, required: result.regions.filter(region => region.mandatory) };
        });
        track();
      } catch (error) {
        if (job.signal.aborted) return;
        patch(item.id, current => ({ ...current, status: 'failed', error: error.message }));
      }
    }
    if (active.current === job) { active.current = null; setBusy(false); }
  }

  return { items, configKey, patchReviews: () => update(list => list.map(item => ({ ...item, reviewed: false }))), item: items.find(i => i.id === activeId), setActive, caps, busy, adding, error, setError,
    add, remove, clear, run, cancel, resetResults, patch };
}
