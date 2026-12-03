import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';

export function classifyFileCategory(name = '') {
  const ext = (name.split('.').pop() || '').toLowerCase();
  if (['pdf', 'doc', 'docx', 'ppt', 'pptx', 'hwp', 'hwpx', 'txt', 'md', 'rtf'].includes(ext)) return '문서';
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp', 'mp4', 'mov', 'webm', 'mp3', 'wav'].includes(ext)) return '미디어';
  if (['xls', 'xlsx', 'csv', 'tsv', 'json', 'xml', 'yaml', 'yml', 'sql', 'parquet'].includes(ext)) return '데이터';
  return '압축·기타';
}

export function getFileStyleMeta(name = '') {
  const rawExt = (name.split('.').pop() || 'FILE').toUpperCase().slice(0, 5);
  const ext = rawExt.toLowerCase();
  if (ext === 'pdf') {
    return { badge: 'PDF', category: '문서', hex: '#ef4444', lightTint: '#fff1f2', threeColor: 0xef4444 };
  }
  if (['doc', 'docx', 'hwp', 'hwpx', 'txt', 'md', 'rtf'].includes(ext)) {
    return { badge: rawExt, category: '문서', hex: '#2563eb', lightTint: '#eff6ff', threeColor: 0x2563eb };
  }
  if (['ppt', 'pptx'].includes(ext)) {
    return { badge: rawExt, category: '문서', hex: '#ea580c', lightTint: '#fff7ed', threeColor: 0xea580c };
  }
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'mp4', 'mov', 'webm'].includes(ext)) {
    return { badge: rawExt, category: '미디어', hex: '#7c3aed', lightTint: '#f5f3ff', threeColor: 0x7c3aed };
  }
  if (['xls', 'xlsx', 'csv', 'tsv', 'json', 'sql'].includes(ext)) {
    return { badge: rawExt, category: '데이터', hex: '#059669', lightTint: '#ecfdf5', threeColor: 0x059669 };
  }
  if (['zip', '7z', 'rar', 'gz', 'tar', 'tgz'].includes(ext)) {
    return { badge: rawExt, category: '압축·기타', hex: '#d97706', lightTint: '#fffbeb', threeColor: 0xd97706 };
  }
  return { badge: rawExt || 'BIN', category: '압축·기타', hex: '#0284c7', lightTint: '#f0f9ff', threeColor: 0x0284c7 };
}

function middleEllipsis(str = '', maxLen = 22) {
  if (str.length <= maxLen) return str;
  const keepFront = Math.ceil((maxLen - 1) * 0.58);
  const keepBack = Math.floor((maxLen - 1) * 0.42);
  return `${str.slice(0, keepFront)}…${str.slice(-keepBack)}`;
}

/**
 * True 3D Rounded-Corner Extruded Card Geometry with normalized [0..1] planar UVs.
 */
function createRoundedCardGeometry(w, h, depth, r) {
  const x = -w / 2;
  const y = -h / 2;
  const shape = new THREE.Shape();
  shape.moveTo(x + r, y);
  shape.lineTo(x + w - r, y);
  shape.quadraticCurveTo(x + w, y, x + w, y + r);
  shape.lineTo(x + w, y + h - r);
  shape.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  shape.lineTo(x + r, y + h);
  shape.quadraticCurveTo(x, y + h, x, y + h - r);
  shape.lineTo(x, y + r);
  shape.quadraticCurveTo(x, y, x + r, y);

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: true,
    bevelSegments: 4,
    steps: 1,
    bevelSize: 0.008,
    bevelThickness: 0.008,
    curveSegments: 18,
  });
  geo.center();
  geo.computeBoundingBox();
  const bb = geo.boundingBox;
  const spanX = (bb.max.x - bb.min.x) || 1;
  const spanY = (bb.max.y - bb.min.y) || 1;
  const pos = geo.attributes.position;
  const uv = geo.attributes.uv;
  for (let i = 0; i < pos.count; i++) {
    uv.setXY(i, (pos.getX(i) - bb.min.x) / spanX, (pos.getY(i) - bb.min.y) / spanY);
  }
  uv.needsUpdate = true;
  return geo;
}

/**
 * High-DPI document card texture with crisp paper border so shingled side stacks clearly separate sheet-by-sheet!
 */
function buildCardCanvasTexture(file, formatBytes, isLight) {
  const meta = getFileStyleMeta(file.name);
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 672;
  const g = c.getContext('2d');

  const bgGrad = g.createLinearGradient(0, 0, 0, c.height);
  if (isLight) {
    bgGrad.addColorStop(0, '#ffffff');
    bgGrad.addColorStop(0.75, '#fcfdff');
    bgGrad.addColorStop(1, '#f4f7fc');
  } else {
    bgGrad.addColorStop(0, '#1f2b42');
    bgGrad.addColorStop(1, '#141d2f');
  }
  g.fillStyle = bgGrad;
  g.fillRect(0, 0, c.width, c.height);

  // Crisp outer paper hairline so overlapping stacked documents show distinct individual sheet edges!
  g.strokeStyle = isLight ? 'rgba(100, 116, 139, 0.28)' : 'rgba(148, 182, 245, 0.34)';
  g.lineWidth = 5;
  g.beginPath();
  g.roundRect(8, 8, c.width - 16, c.height - 16, 38);
  g.stroke();

  // Top accent badge
  g.fillStyle = meta.hex;
  g.beginPath();
  g.roundRect(42, 44, 118, 44, 13);
  g.fill();

  g.fillStyle = '#ffffff';
  g.font = '800 22px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR", sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(meta.badge, 101, 67);

  // Category label on top-right
  g.textAlign = 'right';
  g.fillStyle = isLight ? '#64748b' : '#94a3b8';
  g.font = '600 20px -apple-system, BlinkMacSystemFont, "Noto Sans KR", sans-serif';
  g.fillText(meta.category, c.width - 44, 66);

  const previewTop = 126;
  const previewH = 312;
  g.fillStyle = isLight ? meta.lightTint : 'rgba(11, 18, 34, 0.62)';
  g.beginPath();
  g.roundRect(42, previewTop, c.width - 84, previewH, 24);
  g.fill();

  g.strokeStyle = isLight ? 'rgba(15, 23, 42, 0.05)' : 'rgba(255, 255, 255, 0.05)';
  g.lineWidth = 2;
  g.stroke();

  if (meta.category === '문서') {
    if (isLight) {
      g.fillStyle = '#ffffff';
      g.beginPath();
      g.roundRect(66, previewTop + 22, c.width - 132, previewH - 44, 16);
      g.fill();
    }
    g.fillStyle = meta.hex;
    g.globalAlpha = isLight ? 0.85 : 0.45;
    g.beginPath();
    g.roundRect(88, previewTop + 48, 150, 14, 7);
    g.fill();
    g.globalAlpha = 1;

    const lineColor = isLight ? '#dbe4f0' : '#334155';
    g.fillStyle = lineColor;
    [88, 120, 152, 184, 216, 246].forEach((dy, i) => {
      const w = i === 5 ? 170 : i % 2 === 0 ? 332 : 292;
      g.beginPath();
      g.roundRect(88, previewTop + dy, w, 11, 5.5);
      g.fill();
    });
  } else if (meta.category === '미디어') {
    const artGrad = g.createLinearGradient(42, previewTop, c.width - 42, previewTop + previewH);
    artGrad.addColorStop(0, isLight ? '#ede9fe' : '#312e81');
    artGrad.addColorStop(1, isLight ? '#dbeafe' : '#0f172a');
    g.fillStyle = artGrad;
    g.beginPath();
    g.roundRect(60, previewTop + 18, c.width - 120, previewH - 36, 18);
    g.fill();

    g.fillStyle = isLight ? '#8b5cf6' : '#818cf8';
    g.beginPath();
    g.arc(148, previewTop + 96, 27, 0, Math.PI * 2);
    g.fill();

    g.fillStyle = isLight ? 'rgba(124, 58, 237, 0.28)' : 'rgba(129, 140, 248, 0.34)';
    g.beginPath();
    g.moveTo(60, previewTop + previewH - 18);
    g.lineTo(188, previewTop + 144);
    g.lineTo(298, previewTop + 222);
    g.lineTo(366, previewTop + 168);
    g.lineTo(c.width - 60, previewTop + previewH - 18);
    g.closePath();
    g.fill();
  } else if (meta.category === '데이터') {
    const barColors = ['#10b981', '#34d399', '#059669', '#6ee7b7', '#10b981'];
    const heights = [92, 152, 120, 194, 164];
    heights.forEach((bh, i) => {
      g.fillStyle = barColors[i];
      g.globalAlpha = 0.88;
      g.beginPath();
      g.roundRect(96 + i * 68, previewTop + 250 - bh, 42, bh, 9);
      g.fill();
    });
    g.globalAlpha = 1;
  } else {
    g.strokeStyle = meta.hex;
    g.globalAlpha = 0.48;
    g.lineWidth = 9;
    g.beginPath();
    g.moveTo(c.width / 2, previewTop + 28);
    g.lineTo(c.width / 2, previewTop + previewH - 28);
    g.moveTo(74, previewTop + previewH / 2);
    g.lineTo(c.width - 74, previewTop + previewH / 2);
    g.stroke();
    g.globalAlpha = 1;

    g.fillStyle = isLight ? '#ffffff' : '#1e293b';
    g.beginPath();
    g.roundRect(c.width / 2 - 44, previewTop + previewH / 2 - 44, 88, 88, 20);
    g.fill();
    g.strokeStyle = meta.hex;
    g.lineWidth = 4;
    g.stroke();
  }

  g.textAlign = 'left';
  g.fillStyle = isLight ? '#0f172a' : '#f8fafc';
  g.font = '700 25px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR", sans-serif';
  g.fillText(middleEllipsis(file.name, 21), 44, 502);

  g.fillStyle = isLight ? '#64748b' : '#94a3b8';
  g.font = '600 21px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR", sans-serif';
  g.fillText(formatBytes(file.size), 44, 548);

  g.fillStyle = isLight ? '#e2e8f0' : 'rgba(148, 163, 184, 0.22)';
  g.fillRect(44, 586, c.width - 88, 2);

  g.fillStyle = meta.hex;
  g.font = '700 17px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR", sans-serif';
  g.fillText('DIRECT P2P OBJECT', 44, 620);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  return tex;
}

/**
 * Refined Architectural 3D Studio Floor Texture (replaces the flat 1D oval cylinder!).
 * Renders a soft radial-feathered perspective grid + delicate concentric stage rings + spotlight reflection pool
 * that fades seamlessly into the background with zero harsh cutoff edges.
 */
function buildStudioFloorTexture(isLight) {
  const c = document.createElement('canvas');
  c.width = 1024;
  c.height = 1024;
  const g = c.getContext('2d');
  const cx = 512;
  const cy = 512;

  // 1. Soft ambient studio reflection pool in the center
  const baseGlow = g.createRadialGradient(cx, cy, 20, cx, cy, 480);
  if (isLight) {
    baseGlow.addColorStop(0, 'rgba(59, 130, 246, 0.11)');
    baseGlow.addColorStop(0.38, 'rgba(148, 163, 184, 0.08)');
    baseGlow.addColorStop(0.75, 'rgba(203, 213, 225, 0.03)');
    baseGlow.addColorStop(1, 'rgba(255, 255, 255, 0)');
  } else {
    baseGlow.addColorStop(0, 'rgba(56, 189, 248, 0.16)');
    baseGlow.addColorStop(0.36, 'rgba(37, 99, 235, 0.09)');
    baseGlow.addColorStop(0.72, 'rgba(15, 23, 42, 0.04)');
    baseGlow.addColorStop(1, 'rgba(15, 23, 42, 0)');
  }
  g.fillStyle = baseGlow;
  g.fillRect(0, 0, 1024, 1024);

  // 2. Delicate architectural perspective grid lines
  g.strokeStyle = isLight ? 'rgba(71, 85, 105, 0.085)' : 'rgba(148, 163, 184, 0.09)';
  g.lineWidth = 1.25;
  const step = 48;
  for (let p = step; p < 1024; p += step) {
    g.beginPath();
    g.moveTo(p, 0);
    g.lineTo(p, 1024);
    g.stroke();
    g.beginPath();
    g.moveTo(0, p);
    g.lineTo(1024, p);
    g.stroke();
  }

  // 3. Subtle concentric studio precision rings
  [145, 265, 390].forEach((r, idx) => {
    g.strokeStyle = isLight
      ? `rgba(37, 99, 235, ${0.12 - idx * 0.03})`
      : `rgba(96, 165, 250, ${0.16 - idx * 0.04})`;
    g.lineWidth = idx === 0 ? 1.8 : 1.2;
    g.beginPath();
    g.arc(cx, cy, r, 0, Math.PI * 2);
    g.stroke();
  });

  // 4. Smooth radial alpha feather mask (`destination-in`) so the floor melts seamlessly into infinity!
  g.globalCompositeOperation = 'destination-in';
  const mask = g.createRadialGradient(cx, cy, 90, cx, cy, 495);
  mask.addColorStop(0, 'rgba(0,0,0,1)');
  mask.addColorStop(0.58, 'rgba(0,0,0,0.75)');
  mask.addColorStop(0.84, 'rgba(0,0,0,0.22)');
  mask.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = mask;
  g.fillRect(0, 0, 1024, 1024);
  g.globalCompositeOperation = 'source-over';

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  return tex;
}

function createContactShadowTexture() {
  const c = document.createElement('canvas');
  c.width = 128;
  c.height = 128;
  const g = c.getContext('2d');
  const grad = g.createRadialGradient(64, 64, 4, 64, 64, 60);
  grad.addColorStop(0, 'rgba(15, 23, 42, 0.44)');
  grad.addColorStop(0.52, 'rgba(15, 23, 42, 0.15)');
  grad.addColorStop(1, 'rgba(15, 23, 42, 0)');
  g.fillStyle = grad;
  g.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  tex.needsUpdate = true;
  return tex;
}

/**
 * Computes progressive shingled Cover Flow X offset so real adjacent documents overlap naturally
 * like a fanned physical deck of papers on both left and right wings (no fake blank blocks!).
 */
function computeShingledOffset(absRel) {
  if (absRel === 0) return 0;
  let x = 1.28; // first side card offset from center spotlight
  let step = 0.58;
  for (let k = 2; k <= absRel; k++) {
    x += step;
    // Smooth geometric compression: side documents overlap tighter & tighter into a realistic paper stack!
    step = Math.max(0.085, step * 0.68);
  }
  return x;
}

export default function FloatingSpace3D({
  /* light theme fixed */
  isHost,
  wsFallbackActive,
  dragging,
  files = [],
  activeCategory = '전체',
  onCategoryChange,
  focusedFileId,
  onFocusFile,
  fileStatusMap = {},
  selfInfo,
  hostName,
  otherMembers = [],
  peerChannels = {},
  formatBytes,
  onSelectFile,
  onRemoveFile,
  onDropFiles,
  onOpenFilePicker,
  onDragStateChange,
}) {
  const stageRef = useRef(null);
  const canvasHostRef = useRef(null);
  const [webglReady, setWebglReady] = useState(true);

  const categoryCounts = useMemo(() => {
    const counts = { 전체: files.length, 문서: 0, 미디어: 0, 데이터: 0, '압축·기타': 0 };
    for (const f of files) {
      const cat = classifyFileCategory(f.name);
      counts[cat] = (counts[cat] || 0) + 1;
    }
    return counts;
  }, [files]);

  const stageFiles = useMemo(() => {
    if (activeCategory === '전체') return files;
    return files.filter((f) => classifyFileCategory(f.name) === activeCategory);
  }, [files, activeCategory]);

  const focusedIndex = useMemo(() => {
    if (!stageFiles.length) return 0;
    const idx = stageFiles.findIndex((f) => f.fileId === focusedFileId);
    return idx >= 0 ? idx : 0;
  }, [stageFiles, focusedFileId]);

  const focusedFile = stageFiles[focusedIndex] || null;
  const focusedStatus = focusedFile ? fileStatusMap[focusedFile.fileId] : null;
  const focusedMeta = focusedFile ? getFileStyleMeta(focusedFile.name) : null;

  const stepFocus = useCallback(
    (delta) => {
      if (!stageFiles.length) return;
      const next = Math.max(0, Math.min(stageFiles.length - 1, focusedIndex + delta));
      if (stageFiles[next]) onFocusFile?.(stageFiles[next].fileId);
    },
    [stageFiles, focusedIndex, onFocusFile]
  );

  const activeTransfer = useMemo(() => {
    return Object.values(fileStatusMap).find((t) =>
      t && ['transferring', 'connecting', 'approved'].includes(t.status)
    ) || null;
  }, [fileStatusMap]);

  const liveRef = useRef({
    isHost,
    stageFiles,
    focusedIndex,
    fileStatusMap,
    activeTransfer,
    dragging,
  });

  useEffect(() => {
    liveRef.current = {
        isHost,
      stageFiles,
      focusedIndex,
      fileStatusMap,
      activeTransfer,
      dragging,
    };
  }, [isHost, stageFiles, focusedIndex, fileStatusMap, activeTransfer, dragging]);

  useEffect(() => {
    const hostEl = canvasHostRef.current;
    const stageEl = stageRef.current;
    if (!hostEl || !stageEl) return undefined;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance',
      });
    } catch {
      setWebglReady(false);
      return undefined;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    hostEl.innerHTML = '';
    hostEl.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 80);
    camera.position.set(0, 1.42, 8.35);
    camera.lookAt(0, 0.10, 0);

    const hemiLight = new THREE.HemisphereLight(0xffffff, 0x334155, 1.45);
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.35);
    keyLight.position.set(4.5, 8.5, 6.5);
    const fillLight = new THREE.DirectionalLight(0x93c5fd, 0.55);
    fillLight.position.set(-6, 4, 4);
    scene.add(hemiLight, keyLight, fillLight);

    // Seamless Feathered Architectural 3D Perspective Studio Floor (replaces flat 1D oval cylinder!)
    const floorGeo = new THREE.PlaneGeometry(14.5, 8.2);
    const floorTexLight = buildStudioFloorTexture(true);
    const floorTexDark = buildStudioFloorTexture(false);
    const floorMat = new THREE.MeshBasicMaterial({
      map: 'light' === 'light' ? floorTexLight : floorTexDark,
      transparent: true,
      depthWrite: false,
      toneMapped: false,
    });
    const floorMesh = new THREE.Mesh(floorGeo, floorMat);
    floorMesh.rotation.x = -Math.PI * 0.5;
    floorMesh.position.set(0, -1.16, -0.35);
    scene.add(floorMesh);
    let currentFloorTheme = 'light';

    const cardWidth = 1.60;
    const cardHeight = 2.10;
    const cardDepth = 0.032;
    const cardGeo = createRoundedCardGeometry(cardWidth, cardHeight, cardDepth, 0.125);

    const cardsGroup = new THREE.Group();
    const idleFanGroup = new THREE.Group();
    const transferGroup = new THREE.Group();
    scene.add(cardsGroup, idleFanGroup, transferGroup);

    const shadowGeo = new THREE.PlaneGeometry(2.15, 0.72);
    const shadowTex = createContactShadowTexture();
    const shadowBaseMat = new THREE.MeshBasicMaterial({
      map: shadowTex,
      transparent: true,
      opacity: 0.36,
      depthWrite: false,
    });

    // Empty-state 3D fanned frosted document silhouettes
    const idleFanCards = [-1, 0, 1].map((slot) => {
      const mat = new THREE.MeshBasicMaterial({
        color: 0x1e293b,
        transparent: true,
        opacity: slot === 0 ? 0.34 : 0.2,
      });
      const edgeMat = new THREE.MeshBasicMaterial({
        color: 0x60a5fa,
        transparent: true,
        opacity: slot === 0 ? 0.36 : 0.2,
      });
      const m = new THREE.Mesh(cardGeo, [mat, edgeMat]);
      m.position.set(slot * 1.15, slot === 0 ? 0.12 : 0.0, slot === 0 ? -0.35 : -0.75);
      m.rotation.set(-0.08, -slot * 0.28, -slot * 0.09);
      m.scale.setScalar(slot === 0 ? 0.92 : 0.84);
      idleFanGroup.add(m);
      return { mesh: m, mat, edgeMat, slot };
    });

    const courierGeo = createRoundedCardGeometry(0.62, 0.82, 0.02, 0.06);
    const courierMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8 });
    const courierSheet = new THREE.Mesh(courierGeo, [courierMat, courierMat]);
    courierSheet.visible = false;
    transferGroup.add(courierSheet);

    const textureCache = new Map();
    const cardMeshMap = new Map();

    const getOrCreateTexture = (file, themeKey) => {
      const key = `${file.fileId}:${themeKey}`;
      if (textureCache.has(key)) return textureCache.get(key);
      const tex = buildCardCanvasTexture(file, formatBytes, themeKey === 'light');
      textureCache.set(key, tex);
      return tex;
    };

    const raycaster = new THREE.Raycaster();
    const pointerNdc = new THREE.Vector2(-99, -99);
    let cameraPanOffset = 0;
    let pointerDragStartX = null;
    let pointerDragMoved = false;

    const canvasEl = renderer.domElement;

    const resize = () => {
      const rect = stageEl.getBoundingClientRect();
      const w = Math.max(280, rect.width);
      const h = Math.max(200, rect.height);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      const hScale = h < 310 ? 1.12 : h < 360 ? 1.05 : 1.0;
      camera.position.z = 8.35 * hScale;
      camera.updateProjectionMatrix();
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(stageEl);

    const onPointerDown = (e) => {
      if (e.button !== 0) return;
      pointerDragStartX = e.clientX;
      pointerDragMoved = false;
    };

    const onPointerMove = (e) => {
      const rect = canvasEl.getBoundingClientRect();
      pointerNdc.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointerNdc.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      if (pointerDragStartX !== null) {
        const dx = e.clientX - pointerDragStartX;
        if (Math.abs(dx) > 40) {
          pointerDragMoved = true;
          pointerDragStartX = e.clientX;
          const st = liveRef.current;
          const nextIdx = THREE.MathUtils.clamp(
            st.focusedIndex + (dx < 0 ? 1 : -1),
            0,
            Math.max(0, st.stageFiles.length - 1)
          );
          if (st.stageFiles[nextIdx]) {
            onFocusFile?.(st.stageFiles[nextIdx].fileId);
          }
        }
        return;
      }

      const meshes = Array.from(cardMeshMap.values()).map((v) => v.mesh);
      if (meshes.length > 0) {
        raycaster.setFromCamera(pointerNdc, camera);
        const hits = raycaster.intersectObjects(meshes, false);
        canvasEl.style.cursor = hits.length > 0 ? 'pointer' : 'grab';
      } else {
        canvasEl.style.cursor = 'default';
      }
    };

    const onPointerUp = () => {
      const wasClick = pointerDragStartX !== null && !pointerDragMoved;
      pointerDragStartX = null;
      if (!wasClick) return;

      const meshes = Array.from(cardMeshMap.values()).map((v) => v.mesh);
      if (!meshes.length) return;
      raycaster.setFromCamera(pointerNdc, camera);
      const hits = raycaster.intersectObjects(meshes, false);
      const hitFileId = hits[0]?.object?.userData?.fileId;
      if (!hitFileId) return;

      const st = liveRef.current;
      const clickedIdx = st.stageFiles.findIndex((f) => f.fileId === hitFileId);
      if (clickedIdx < 0) return;

      if (clickedIdx !== st.focusedIndex) {
        onFocusFile?.(hitFileId);
      } else if (!st.isHost) {
        onSelectFile?.(st.stageFiles[clickedIdx]);
      }
    };

    const onWheel = (e) => {
      const st = liveRef.current;
      if (st.stageFiles.length <= 1) return;
      const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
      if (Math.abs(delta) < 18) return;
      e.preventDefault();
      const step = delta > 0 ? 1 : -1;
      const nextIdx = THREE.MathUtils.clamp(st.focusedIndex + step, 0, st.stageFiles.length - 1);
      if (nextIdx !== st.focusedIndex && st.stageFiles[nextIdx]) {
        onFocusFile?.(st.stageFiles[nextIdx].fileId);
      }
    };

    canvasEl.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    canvasEl.addEventListener('wheel', onWheel, { passive: false });

    let rafId = 0;
    let prevTime = performance.now();

    const animate = (now) => {
      rafId = requestAnimationFrame(animate);
      const dt = Math.min(0.05, (now - prevTime) / 1000);
      prevTime = now;
      const damp = 1 - Math.exp(-dt * 12);

      const st = liveRef.current;
      const isLight = 'light' === 'light';

      if (currentFloorTheme !== 'light') {
        floorMat.map = isLight ? floorTexLight : floorTexDark;
        floorMat.needsUpdate = true;
        currentFloorTheme = 'light';
      }
      floorMat.opacity = st.dragging ? 1.0 : 0.92;

      const targetPan = pointerNdc.x > -10 ? pointerNdc.x * 0.16 : 0;
      cameraPanOffset += (targetPan - cameraPanOffset) * 0.06;
      camera.position.x = cameraPanOffset;
      camera.lookAt(0, 0.08, 0);

      const list = st.stageFiles || [];
      const isEmpty = list.length === 0;
      idleFanGroup.visible = isEmpty;
      if (isEmpty) {
        const breath = Math.sin(now * 0.0018) * 0.045;
        idleFanCards.forEach(({ mesh, mat, edgeMat, slot }) => {
          mat.color.setHex(isLight ? 0xffffff : 0x1e2d4a);
          mat.opacity = st.dragging ? 0.55 : isLight ? (slot === 0 ? 0.78 : 0.52) : (slot === 0 ? 0.34 : 0.2);
          edgeMat.color.setHex(st.dragging ? 0x3b82f6 : isLight ? 0xbfdbfe : 0x475569);
          const lift = st.dragging ? 0.22 : 0;
          mesh.position.y = (slot === 0 ? 0.18 : 0.04) + breath * (slot === 0 ? 1.2 : 0.8) + lift;
          mesh.rotation.z = -slot * (st.dragging ? 0.14 : 0.09);
        });
      }

      // Render up to ±9 real textured documents around focusedIndex with progressive shingling!
      // Every overlapping card in the left & right stack is an actual document from the room (no fake blank blocks!).
      const MAX_WING = 9;
      const focusIdx = st.focusedIndex;
      const winStart = isEmpty ? 0 : Math.max(0, focusIdx - MAX_WING);
      const winEnd = isEmpty ? -1 : Math.min(list.length - 1, focusIdx + MAX_WING);
      const visibleIds = new Set();
      for (let i = winStart; i <= winEnd; i++) {
        if (list[i]) visibleIds.add(list[i].fileId);
      }

      for (const [fid, entry] of cardMeshMap.entries()) {
        if (!visibleIds.has(fid)) {
          cardsGroup.remove(entry.group);
          cardsGroup.remove(entry.shadow);
          entry.edgeMat.dispose();
          entry.faceMat.dispose();
          entry.shadow.material.dispose();
          cardMeshMap.delete(fid);
        }
      }

      for (let i = winStart; i <= winEnd; i++) {
        const f = list[i];
        if (!f) continue;
        const rel = i - focusIdx;
        const absRel = Math.abs(rel);
        const sign = Math.sign(rel);

        // Progressive shingled document fan: readable near center, tightly overlapping like real stacked papers further out!
        const targetX = sign * computeShingledOffset(absRel);
        const targetY = rel === 0 ? 0.15 : -0.01 - Math.min(0.06, absRel * 0.006);
        const targetZ = rel === 0 ? 1.04 : -0.24 - absRel * 0.145;
        const targetRotY = rel === 0 ? 0 : -sign * Math.min(0.74, 0.48 + absRel * 0.045);
        const targetRotX = rel === 0 ? -0.025 : -0.015;
        const targetRotZ = rel === 0 ? 0 : -sign * Math.min(0.022, absRel * 0.0028);
        const targetScale = rel === 0 ? 1.04 : Math.max(0.78, 0.94 - absRel * 0.018);

        let entry = cardMeshMap.get(f.fileId);
        const tex = getOrCreateTexture(f, 'light');

        if (!entry) {
          const group = new THREE.Group();
          const faceMat = new THREE.MeshBasicMaterial({
            map: tex,
            toneMapped: false,
          });
          const edgeMat = new THREE.MeshStandardMaterial({
            color: isLight ? 0xcbd5e1 : 0x3b4f74,
            roughness: 0.35,
            metalness: 0.08,
          });
          const mesh = new THREE.Mesh(cardGeo, [faceMat, edgeMat]);
          mesh.userData.fileId = f.fileId;
          group.add(mesh);

          group.position.set(targetX, targetY, targetZ);
          group.rotation.set(targetRotX, targetRotY, targetRotZ);
          group.scale.setScalar(targetScale);

          const shadowMat = shadowBaseMat.clone();
          const shadow = new THREE.Mesh(shadowGeo, shadowMat);
          shadow.rotation.x = -Math.PI * 0.5;
          shadow.position.set(targetX, -1.14, targetZ);

          cardsGroup.add(group, shadow);
          entry = { group, mesh, edgeMat, faceMat, shadow, themeKey: 'light' };
          cardMeshMap.set(f.fileId, entry);
        } else if (entry.themeKey !== 'light') {
          entry.faceMat.map = tex;
          entry.faceMat.needsUpdate = true;
          entry.edgeMat.color.setHex(isLight ? 0xcbd5e1 : 0x3b4f74);
          entry.themeKey = 'light';
        }

        // Gentle depth shading across overlapping stacked sheets so each document boundary reads crisply!
        if (rel === 0) {
          entry.faceMat.color.setHex(0xffffff);
        } else if (isLight) {
          const shade = Math.max(236, 253 - absRel * 2);
          entry.faceMat.color.setRGB(shade / 255, (shade + 1) / 255, 255 / 255);
        } else {
          const shade = Math.max(165, 228 - absRel * 7);
          entry.faceMat.color.setRGB((shade - 12) / 255, shade / 255, (shade + 18) / 255);
        }

        entry.group.position.x += (targetX - entry.group.position.x) * damp;
        entry.group.position.y += (targetY - entry.group.position.y) * damp;
        entry.group.position.z += (targetZ - entry.group.position.z) * damp;
        entry.group.rotation.y += (targetRotY - entry.group.rotation.y) * damp;
        entry.group.rotation.x += (targetRotX - entry.group.rotation.x) * damp;
        entry.group.rotation.z += (targetRotZ - entry.group.rotation.z) * damp;
        const nextS = entry.group.scale.x + (targetScale - entry.group.scale.x) * damp;
        entry.group.scale.setScalar(nextS);

        entry.shadow.position.x = entry.group.position.x;
        entry.shadow.position.z = entry.group.position.z;
        entry.shadow.material.opacity = (isLight ? 0.16 : 0.4) * (rel === 0 ? 1.0 : Math.max(0.22, 0.62 - absRel * 0.05));
      }

      if (st.activeTransfer) {
        courierSheet.visible = true;
        const rawT = (now * 0.00095) % 1;
        const dir = st.isHost ? rawT : 1 - rawT;
        const sx = st.isHost ? 0 : 4.2;
        const ex = st.isHost ? 4.2 : 0;
        const cx = THREE.MathUtils.lerp(sx, ex, rawT);
        const cy = 0.25 + Math.sin(rawT * Math.PI) * 1.25;
        const cz = THREE.MathUtils.lerp(1.0, 0.2, rawT);
        courierSheet.position.set(cx, cy, cz);
        courierSheet.rotation.set(-0.35, (dir - 0.5) * 0.8, -0.18);
      } else {
        courierSheet.visible = false;
      }

      renderer.render(scene, camera);
    };

    rafId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
      canvasEl.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
      canvasEl.removeEventListener('wheel', onWheel);
      for (const tex of textureCache.values()) tex.dispose();
      textureCache.clear();
      cardGeo.dispose();
      courierGeo.dispose();
      shadowGeo.dispose();
      shadowTex.dispose();
      shadowBaseMat.dispose();
      floorGeo.dispose();
      floorTexLight.dispose();
      floorTexDark.dispose();
      floorMat.dispose();
      renderer.dispose();
    };
  }, [formatBytes, onFocusFile, onSelectFile]);

  const connectedPeersCount = useMemo(
    () => otherMembers.filter((m) => peerChannels?.[m.peerId]?.connected).length,
    [otherMembers, peerChannels]
  );

  return (
    <section
      ref={stageRef}
      className={`tool-floating-drop-space tool-floating-drop-studio-stage ${dragging ? 'dragging' : ''}`}
      aria-label="3D 스튜디오 파일 트레이"
      onDragEnter={(e) => {
        if (!isHost) return;
        e.preventDefault();
        onDragStateChange?.(true);
      }}
      onDragOver={(e) => {
        if (!isHost) return;
        e.preventDefault();
        onDragStateChange?.(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) onDragStateChange?.(false);
      }}
      onDrop={(e) => {
        if (!isHost) return;
        e.preventDefault();
        onDragStateChange?.(false);
        if (e.dataTransfer?.files?.length) {
          onDropFiles?.(e.dataTransfer.files);
        }
      }}
    >
      <div ref={canvasHostRef} className="tool-floating-drop-studio-canvas" aria-hidden="true" />

      <div className="tool-floating-drop-studio-topbar">
        <div className="tool-floating-drop-stack-tabs" role="tablist" aria-label="파일 유형 스택 필터">
          {['전체', '문서', '미디어', '데이터', '압축·기타'].map((cat) => {
            const cnt = categoryCounts[cat] || 0;
            if (cat !== '전체' && cnt === 0) return null;
            return (
              <button
                key={cat}
                type="button"
                role="tab"
                aria-selected={activeCategory === cat}
                className={`tool-floating-drop-stack-tab ${activeCategory === cat ? 'active' : ''}`}
                onClick={() => onCategoryChange?.(cat)}
              >
                <span>{cat}</span>
                <em>{cnt}</em>
              </button>
            );
          })}
        </div>

        <div className="tool-floating-drop-peer-strip" aria-label="연결된 기기 상태">
          <div className="tool-floating-drop-device-pill self">
            <span className="tool-floating-drop-dot self" />
            <span>{selfInfo?.displayName || '내 기기'}</span>
            <small>{isHost ? '호스트' : '나'}</small>
          </div>
          {otherMembers.slice(0, 3).map((m) => {
            const connected = Boolean(peerChannels?.[m.peerId]?.connected);
            return (
              <div key={m.peerId} className={`tool-floating-drop-device-pill ${connected ? 'connected' : ''}`}>
                <span className={`tool-floating-drop-dot ${connected ? 'online' : 'pending'}`} />
                <span>{m.displayName}</span>
                <small>{connected ? 'P2P 연결됨' : '연결 대기'}</small>
              </div>
            );
          })}
          {otherMembers.length > 3 && (
            <div className="tool-floating-drop-device-pill">
              <span>외 {otherMembers.length - 3}명 ({connectedPeersCount}명 연결)</span>
            </div>
          )}
        </div>
      </div>

      {files.length === 0 && (
        <div className="tool-floating-drop-studio-empty">
          <div
            className={`tool-floating-drop-studio-empty-card ${isHost ? 'clickable' : ''}`}
            onClick={() => {
              if (isHost) onOpenFilePicker?.();
            }}
          >
            <div className="tool-floating-drop-empty-emblem" aria-hidden="true">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
                <path d="M12 18v-6" />
                <path d="M9.5 14.5 12 12l2.5 2.5" />
              </svg>
            </div>
            <strong>
              {isHost ? '공유할 파일을 트레이로 끌어오거나 클릭하세요' : `${hostName || '호스트'}님이 파일을 준비하고 있습니다`}
            </strong>
            <span>
              {isHost
                ? '문서·이미지·압축파일을 여러 개 한꺼번에 담아도 서버 저장 없이 3D 카드로 깔끔하게 정돈됩니다 (파일당 최대 100MB)'
                : '호스트가 트레이에 파일을 올려두면 3D 카드로 넘겨보며 필요한 항목만 즉시 P2P로 내려받을 수 있습니다'}
            </span>
            {isHost && (
              <button
                type="button"
                className="tb-btn tb-btn-primary tool-floating-drop-empty-cta"
                onClick={(e) => {
                  e.stopPropagation();
                  onOpenFilePicker?.();
                }}
              >
                ＋ 내 PC에서 파일 선택
              </button>
            )}
          </div>
        </div>
      )}

      {focusedFile && (
        <div className="tool-floating-drop-studio-dock">
          <div className="tool-floating-drop-dock-nav">
            <button
              type="button"
              className="tool-floating-drop-dock-arrow"
              disabled={focusedIndex <= 0}
              onClick={() => stepFocus(-1)}
              aria-label="이전 파일 보기"
            >
              ‹
            </button>
            <span className="tool-floating-drop-dock-counter">
              {focusedIndex + 1} / {stageFiles.length}
            </span>
            <button
              type="button"
              className="tool-floating-drop-dock-arrow"
              disabled={focusedIndex >= stageFiles.length - 1}
              onClick={() => stepFocus(1)}
              aria-label="다음 파일 보기"
            >
              ›
            </button>
          </div>

          <div className="tool-floating-drop-dock-meta">
            <span className="tool-floating-drop-ext-chip" >
              {focusedMeta?.badge}
            </span>
            <div className="tool-floating-drop-dock-titles">
              <strong title={focusedFile.name}>{focusedFile.name}</strong>
              <span>
                {formatBytes(focusedFile.size)}
                {wsFallbackActive ? ' · P2P + 중계 허용' : ' · 종단간 P2P 직접 전송'}
              </span>
            </div>
          </div>

          {stageFiles.length > 2 && (
            <input
              type="range"
              className="tool-floating-drop-dock-scrubber"
              aria-label="3D 카드 빠르게 넘기기"
              min={0}
              max={stageFiles.length - 1}
              value={focusedIndex}
              onChange={(e) => {
                const idx = Number(e.target.value);
                if (stageFiles[idx]) onFocusFile?.(stageFiles[idx].fileId);
              }}
            />
          )}

          <div className="tool-floating-drop-dock-actions">
            {!isHost ? (
              <button
                type="button"
                className="tb-btn tb-btn-primary tool-floating-drop-dock-btn"
                disabled={
                  focusedStatus &&
                  ['awaiting-approval', 'approved', 'queued', 'connecting', 'transferring'].includes(focusedStatus.status)
                }
                onClick={() => onSelectFile?.(focusedFile)}
              >
                {focusedStatus?.status === 'awaiting-approval'
                  ? '승인 대기 중…'
                  : focusedStatus?.status === 'transferring'
                  ? `수신 중 ${focusedStatus.percent}%`
                  : focusedStatus?.status === 'completed'
                  ? '다시 받기'
                  : '이 파일 받기'}
              </button>
            ) : (
              <button
                type="button"
                className="tb-btn tool-floating-drop-dock-btn"
                onClick={() => onRemoveFile?.(focusedFile.fileId)}
              >
                트레이에서 빼기
              </button>
            )}
          </div>
        </div>
      )}

      {!webglReady && files.length > 0 && (
        <div className="tool-floating-drop-studio-fallback-note">기본 카드 뷰 모드</div>
      )}
    </section>
  );
}
