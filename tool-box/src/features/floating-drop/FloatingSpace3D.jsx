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
    return { badge: 'PDF', category: '문서', hex: '#ef4444', soft: '#fee2e2', threeColor: 0xef4444 };
  }
  if (['doc', 'docx', 'hwp', 'hwpx', 'txt', 'md', 'rtf'].includes(ext)) {
    return { badge: rawExt, category: '문서', hex: '#3b82f6', soft: '#dbeafe', threeColor: 0x3b82f6 };
  }
  if (['ppt', 'pptx'].includes(ext)) {
    return { badge: rawExt, category: '문서', hex: '#f97316', soft: '#ffedd5', threeColor: 0xf97316 };
  }
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'mp4', 'mov', 'webm'].includes(ext)) {
    return { badge: rawExt, category: '미디어', hex: '#8b5cf6', soft: '#ede9fe', threeColor: 0x8b5cf6 };
  }
  if (['xls', 'xlsx', 'csv', 'tsv', 'json', 'sql'].includes(ext)) {
    return { badge: rawExt, category: '데이터', hex: '#10b981', soft: '#d1fae5', threeColor: 0x10b981 };
  }
  if (['zip', '7z', 'rar', 'gz', 'tar', 'tgz'].includes(ext)) {
    return { badge: rawExt, category: '압축·기타', hex: '#f59e0b', soft: '#fef3c7', threeColor: 0xf59e0b };
  }
  return { badge: rawExt || 'BIN', category: '압축·기타', hex: '#0ea5e9', soft: '#e0f2fe', threeColor: 0x0ea5e9 };
}

function middleEllipsis(str = '', maxLen = 24) {
  if (str.length <= maxLen) return str;
  const keepFront = Math.ceil((maxLen - 1) * 0.58);
  const keepBack = Math.floor((maxLen - 1) * 0.42);
  return `${str.slice(0, keepFront)}…${str.slice(-keepBack)}`;
}

/**
 * Paints a high-DPI tactile Apple-style document/parcel card texture for Three.js Cover Flow.
 */
function buildCardCanvasTexture(file, formatBytes, isLight) {
  const meta = getFileStyleMeta(file.name);
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 672;
  const g = c.getContext('2d');

  // Card paper surface
  const bgGrad = g.createLinearGradient(0, 0, 0, c.height);
  if (isLight) {
    bgGrad.addColorStop(0, '#ffffff');
    bgGrad.addColorStop(1, '#f4f7fb');
  } else {
    bgGrad.addColorStop(0, '#1e2738');
    bgGrad.addColorStop(1, '#151d2c');
  }
  g.fillStyle = bgGrad;
  g.beginPath();
  g.roundRect(8, 8, c.width - 16, c.height - 16, 36);
  g.fill();

  // Subtle card border
  g.strokeStyle = isLight ? 'rgba(148, 163, 184, 0.42)' : 'rgba(148, 182, 245, 0.24)';
  g.lineWidth = 3;
  g.stroke();

  // Top accent header pill
  g.fillStyle = meta.hex;
  g.beginPath();
  g.roundRect(44, 46, 118, 44, 14);
  g.fill();

  g.fillStyle = '#ffffff';
  g.font = '800 22px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR", sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(meta.badge, 103, 69);

  // Subtle category label on top-right
  g.textAlign = 'right';
  g.fillStyle = isLight ? '#64748b' : '#94a3b8';
  g.font = '600 20px -apple-system, BlinkMacSystemFont, "Noto Sans KR", sans-serif';
  g.fillText(meta.category, c.width - 46, 68);

  // Center tactile preview motif by category
  const previewTop = 132;
  const previewH = 310;
  g.fillStyle = isLight ? '#eef3f9' : 'rgba(15, 23, 42, 0.58)';
  g.beginPath();
  g.roundRect(44, previewTop, c.width - 88, previewH, 22);
  g.fill();

  if (meta.category === '문서') {
    // Crisp editorial document lines
    g.fillStyle = meta.hex;
    g.globalAlpha = 0.22;
    g.fillRect(76, previewTop + 38, 190, 16);
    g.globalAlpha = 1;
    const lineColor = isLight ? '#cbd5e1' : '#334155';
    g.fillStyle = lineColor;
    [82, 114, 146, 178, 210, 242].forEach((dy, i) => {
      const w = i === 5 ? 180 : i % 2 === 0 ? 356 : 312;
      g.beginPath();
      g.roundRect(76, previewTop + dy, w, 12, 6);
      g.fill();
    });
  } else if (meta.category === '미디어') {
    // Sleek framed artwork / mountains & sun motif
    const artGrad = g.createLinearGradient(44, previewTop, c.width - 44, previewTop + previewH);
    artGrad.addColorStop(0, isLight ? '#ddd6fe' : '#312e81');
    artGrad.addColorStop(1, isLight ? '#bae6fd' : '#0f172a');
    g.fillStyle = artGrad;
    g.beginPath();
    g.roundRect(62, previewTop + 18, c.width - 124, previewH - 36, 16);
    g.fill();

    g.fillStyle = isLight ? '#a78bfa' : '#818cf8';
    g.beginPath();
    g.arc(150, previewTop + 98, 28, 0, Math.PI * 2);
    g.fill();

    g.fillStyle = isLight ? 'rgba(99, 102, 241, 0.35)' : 'rgba(129, 140, 248, 0.32)';
    g.beginPath();
    g.moveTo(62, previewTop + previewH - 18);
    g.lineTo(190, previewTop + 145);
    g.lineTo(300, previewTop + 225);
    g.lineTo(365, previewTop + 170);
    g.lineTo(c.width - 62, previewTop + previewH - 18);
    g.closePath();
    g.fill();
  } else if (meta.category === '데이터') {
    // Clean spreadsheet grid & mini bar chart
    const barColors = ['#10b981', '#34d399', '#059669', '#6ee7b7', '#10b981'];
    const heights = [96, 154, 122, 198, 168];
    heights.forEach((bh, i) => {
      g.fillStyle = barColors[i];
      g.globalAlpha = 0.82;
      g.beginPath();
      g.roundRect(96 + i * 68, previewTop + 252 - bh, 42, bh, 8);
      g.fill();
    });
    g.globalAlpha = 1;
  } else {
    // Tactile parcel strap motif
    g.strokeStyle = meta.hex;
    g.globalAlpha = 0.45;
    g.lineWidth = 10;
    g.beginPath();
    g.moveTo(c.width / 2, previewTop + 26);
    g.lineTo(c.width / 2, previewTop + previewH - 26);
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

  // Bottom typography: clean truncated filename + size
  g.textAlign = 'left';
  g.fillStyle = isLight ? '#0f172a' : '#f8fafc';
  g.font = '700 26px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR", sans-serif';
  g.fillText(middleEllipsis(file.name, 21), 46, 506);

  g.fillStyle = isLight ? '#64748b' : '#94a3b8';
  g.font = '500 22px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR", sans-serif';
  g.fillText(formatBytes(file.size), 46, 552);

  // Bottom subtle divider & P2P ready tag
  g.fillStyle = isLight ? '#cbd5e1' : 'rgba(148, 163, 184, 0.25)';
  g.fillRect(46, 588, c.width - 92, 2);

  g.fillStyle = meta.hex;
  g.font = '700 18px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR", sans-serif';
  g.fillText('DIRECT P2P OBJECT', 46, 622);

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
  grad.addColorStop(0, 'rgba(0, 0, 0, 0.46)');
  grad.addColorStop(0.55, 'rgba(0, 0, 0, 0.18)');
  grad.addColorStop(1, 'rgba(0, 0, 0, 0)');
  g.fillStyle = grad;
  g.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  tex.needsUpdate = true;
  return tex;
}

/**
 * Apple Finder Cover Flow × Studio Desk 3D View
 * Calm, grounded, tactile, zero jitter, and scales effortlessly from 1 to 500+ files.
 */
export default function FloatingSpace3D({
  theme = 'dark',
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

  // Active transfer state for smooth 3D courier sheet animation across the desk
  const activeTransfer = useMemo(() => {
    return Object.values(fileStatusMap).find((t) =>
      t && ['transferring', 'connecting', 'approved'].includes(t.status)
    ) || null;
  }, [fileStatusMap]);

  const liveRef = useRef({
    theme,
    isHost,
    stageFiles,
    focusedIndex,
    fileStatusMap,
    activeTransfer,
    dragging,
  });

  useEffect(() => {
    liveRef.current = {
      theme,
      isHost,
      stageFiles,
      focusedIndex,
      fileStatusMap,
      activeTransfer,
      dragging,
    };
  }, [theme, isHost, stageFiles, focusedIndex, fileStatusMap, activeTransfer, dragging]);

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
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.06;
    hostEl.innerHTML = '';
    hostEl.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 80);
    camera.position.set(0, 1.55, 8.6);
    camera.lookAt(0, 0.15, 0);

    // Calm Apple Studio softbox lighting
    const hemiLight = new THREE.HemisphereLight(0xf8fafc, 0x1e293b, 1.25);
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.65);
    keyLight.position.set(4.5, 8.5, 6.5);
    const fillLight = new THREE.DirectionalLight(0x93c5fd, 0.65);
    fillLight.position.set(-6, 4, 4);
    scene.add(hemiLight, keyLight, fillLight);

    // Architectural Studio Desk Surface & Subtle Tray Rim
    const deskGroup = new THREE.Group();
    scene.add(deskGroup);

    const deskGeo = new THREE.CylinderGeometry(6.8, 7.1, 0.16, 72);
    const deskMat = new THREE.MeshStandardMaterial({
      color: 0x131c2e,
      metalness: 0.25,
      roughness: 0.62,
    });
    const deskMesh = new THREE.Mesh(deskGeo, deskMat);
    deskMesh.position.set(0, -1.28, -0.4);
    deskMesh.scale.set(1.35, 1, 0.62);
    deskGroup.add(deskMesh);

    const rimGeo = new THREE.TorusGeometry(6.82, 0.018, 12, 96);
    const rimMat = new THREE.MeshBasicMaterial({
      color: 0x60a5fa,
      transparent: true,
      opacity: 0.22,
    });
    const rimMesh = new THREE.Mesh(rimGeo, rimMat);
    rimMesh.rotation.x = Math.PI * 0.5;
    rimMesh.position.set(0, -1.20, -0.4);
    rimMesh.scale.set(1.35, 0.62, 1);
    deskGroup.add(rimMesh);

    // Cover Flow 3D Cards + Left/Right Overflow Stack Decks (handles 100+ files at 60fps!)
    const cardsGroup = new THREE.Group();
    const stacksGroup = new THREE.Group();
    const transferGroup = new THREE.Group();
    scene.add(cardsGroup, stacksGroup, transferGroup);

    const cardWidth = 1.62;
    const cardHeight = 2.12;
    const cardDepth = 0.042;
    const cardGeo = new THREE.BoxGeometry(cardWidth, cardHeight, cardDepth);
    const shadowGeo = new THREE.PlaneGeometry(2.15, 0.72);
    const shadowTex = createContactShadowTexture();
    const shadowBaseMat = new THREE.MeshBasicMaterial({
      map: shadowTex,
      transparent: true,
      opacity: 0.42,
      depthWrite: false,
    });

    // Left & Right physical paper stack piles when total files exceed the visible Cover Flow window
    const makeStackPile = (side) => {
      const grp = new THREE.Group();
      const sheets = [];
      for (let i = 0; i < 6; i++) {
        const m = new THREE.MeshStandardMaterial({
          color: 0x1e293b,
          roughness: 0.42,
          metalness: 0.1,
        });
        const s = new THREE.Mesh(cardGeo, m);
        s.position.set(i * side * 0.035, i * 0.018, -i * 0.055);
        s.rotation.y = side * -0.68;
        grp.add(s);
        sheets.push(s);
      }
      grp.position.set(side * 4.55, -0.1, -1.55);
      grp.visible = false;
      stacksGroup.add(grp);
      return { grp, sheets };
    };
    const leftPile = makeStackPile(-1);
    const rightPile = makeStackPile(1);

    // 3D Flying Courier Sheet during active WebRTC P2P transfer
    const courierMat = new THREE.MeshStandardMaterial({
      color: 0x38bdf8,
      emissive: 0x0284c7,
      emissiveIntensity: 0.55,
      roughness: 0.2,
      metalness: 0.2,
    });
    const courierSheet = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.82, 0.03), courierMat);
    courierSheet.visible = false;
    transferGroup.add(courierSheet);

    // Cache textures & active sliding-window card meshes
    const textureCache = new Map(); // `${fileId}:${theme}` -> CanvasTexture
    const cardMeshMap = new Map(); // fileId -> { group, mesh, edgeMats, faceMat, shadow }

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
      const w = Math.max(320, rect.width);
      const h = Math.max(340, rect.height);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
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
        if (Math.abs(dx) > 42) {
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

      // Subtle cursor feedback when hovering a 3D document sheet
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
        // Clicking a side Cover Flow card smoothly glides it to center spotlight!
        onFocusFile?.(hitFileId);
      } else if (!st.isHost) {
        // Clicking the already-centered card on Receiver triggers download claim!
        onSelectFile?.(st.stageFiles[clickedIdx]);
      }
    };

    const onWheel = (e) => {
      const st = liveRef.current;
      if (st.stageFiles.length <= 1) return;
      // Allow horizontal trackpad swipe or wheel inside Cover Flow to flip cards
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
      const damp = 1 - Math.exp(-dt * 11.5);

      const st = liveRef.current;
      const isLight = st.theme === 'light';

      // Sync Studio Desk surface theme
      deskMat.color.setHex(isLight ? 0xe2e8f0 : 0x111a2c);
      rimMat.color.setHex(st.dragging ? 0x38bdf8 : isLight ? 0x64748b : 0x60a5fa);
      rimMat.opacity = st.dragging ? 0.72 : isLight ? 0.2 : 0.24;
      hemiLight.intensity = isLight ? 1.55 : 1.2;

      // Subtle camera parallax (very gentle, Apple-grade calm)
      const targetPan = pointerNdc.x > -10 ? pointerNdc.x * 0.18 : 0;
      cameraPanOffset += (targetPan - cameraPanOffset) * 0.06;
      camera.position.x = cameraPanOffset;
      camera.lookAt(0, 0.08, 0);

      // Sliding window of max 11 cards around focusedIndex -> 60fps even with 500+ files!
      const list = st.stageFiles || [];
      const focusIdx = st.focusedIndex;
      const winStart = Math.max(0, focusIdx - 5);
      const winEnd = Math.min(list.length - 1, focusIdx + 5);
      const visibleIds = new Set();
      for (let i = winStart; i <= winEnd; i++) {
        if (list[i]) visibleIds.add(list[i].fileId);
      }

      // Remove meshes outside the sliding window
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

      // Create/update visible Cover Flow 3D cards
      for (let i = winStart; i <= winEnd; i++) {
        const f = list[i];
        if (!f) continue;
        const rel = i - focusIdx;
        const absRel = Math.abs(rel);
        const sign = Math.sign(rel);

        // Cover Flow target pose
        const targetX = rel === 0 ? 0 : sign * (1.28 + absRel * 0.62);
        const targetY = rel === 0 ? 0.14 : -0.02;
        const targetZ = rel === 0 ? 1.05 : -0.32 - absRel * 0.24;
        const targetRotY = rel === 0 ? 0 : -sign * 0.58;
        const targetRotX = rel === 0 ? -0.04 : -0.02;
        const targetScale = rel === 0 ? 1.06 : Math.max(0.78, 0.94 - absRel * 0.03);

        let entry = cardMeshMap.get(f.fileId);
        const tex = getOrCreateTexture(f, st.theme);

        if (!entry) {
          const group = new THREE.Group();
          const edgeMat = new THREE.MeshStandardMaterial({
            color: isLight ? 0xcbd5e1 : 0x334155,
            roughness: 0.4,
            metalness: 0.2,
          });
          const faceMat = new THREE.MeshStandardMaterial({
            map: tex,
            roughness: 0.26,
            metalness: 0.06,
          });
          // BoxGeometry material order: +x, -x, +y, -y, +z (front), -z (back)
          const materials = [edgeMat, edgeMat, edgeMat, edgeMat, faceMat, edgeMat];
          const mesh = new THREE.Mesh(cardGeo, materials);
          mesh.userData.fileId = f.fileId;
          group.add(mesh);

          // Spawn cleanly at target position
          group.position.set(targetX, targetY, targetZ);
          group.rotation.set(targetRotX, targetRotY, 0);
          group.scale.setScalar(targetScale);

          const shadowMat = shadowBaseMat.clone();
          const shadow = new THREE.Mesh(shadowGeo, shadowMat);
          shadow.rotation.x = -Math.PI * 0.5;
          shadow.position.set(targetX, -1.18, targetZ);

          cardsGroup.add(group, shadow);
          entry = { group, mesh, edgeMat, faceMat, shadow, themeKey: st.theme };
          cardMeshMap.set(f.fileId, entry);
        } else if (entry.themeKey !== st.theme) {
          entry.faceMat.map = tex;
          entry.faceMat.needsUpdate = true;
          entry.edgeMat.color.setHex(isLight ? 0xcbd5e1 : 0x334155);
          entry.themeKey = st.theme;
        }

        // Smooth Apple spring glide to target pose
        entry.group.position.x += (targetX - entry.group.position.x) * damp;
        entry.group.position.y += (targetY - entry.group.position.y) * damp;
        entry.group.position.z += (targetZ - entry.group.position.z) * damp;
        entry.group.rotation.y += (targetRotY - entry.group.rotation.y) * damp;
        entry.group.rotation.x += (targetRotX - entry.group.rotation.x) * damp;
        const nextS = entry.group.scale.x + (targetScale - entry.group.scale.x) * damp;
        entry.group.scale.setScalar(nextS);

        entry.shadow.position.x = entry.group.position.x;
        entry.shadow.position.z = entry.group.position.z;
        entry.shadow.material.opacity = (isLight ? 0.22 : 0.45) * (rel === 0 ? 1.0 : 0.65);
      }

      // Show left/right physical stack piles when files > visible Cover Flow window
      leftPile.grp.visible = winStart > 0;
      rightPile.grp.visible = winEnd < list.length - 1;
      [leftPile, rightPile].forEach((pile) => {
        pile.sheets.forEach((s) => {
          s.material.color.setHex(isLight ? 0xf8fafc : 0x1e293b);
        });
      });

      // Smooth 3D Courier Document Arc during real WebRTC P2P transfer
      if (st.activeTransfer) {
        courierSheet.visible = true;
        const rawT = ((now * 0.00095) % 1);
        const dir = st.isHost ? rawT : 1 - rawT;
        const sx = st.isHost ? 0 : 4.2;
        const ex = st.isHost ? 4.2 : 0;
        const cx = THREE.MathUtils.lerp(sx, ex, rawT);
        const cy = 0.25 + Math.sin(rawT * Math.PI) * 1.35;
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
      shadowGeo.dispose();
      shadowTex.dispose();
      shadowBaseMat.dispose();
      deskGeo.dispose();
      deskMat.dispose();
      rimGeo.dispose();
      rimMat.dispose();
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
      className={`fd-space fd-studio-stage ${dragging ? 'dragging' : ''}`}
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
      {/* Real Three.js 3D Studio Desk & Cover Flow Canvas */}
      <div ref={canvasHostRef} className="fd-studio-canvas" aria-hidden="true" />

      {/* Top Bar: Segmented Stack Filter (Apple Desktop Stacks) + Peer Status Pills */}
      <div className="fd-studio-topbar">
        <div className="fd-stack-tabs" role="tablist" aria-label="파일 유형 스택 필터">
          {['전체', '문서', '미디어', '데이터', '압축·기타'].map((cat) => {
            const cnt = categoryCounts[cat] || 0;
            if (cat !== '전체' && cnt === 0) return null;
            return (
              <button
                key={cat}
                type="button"
                role="tab"
                aria-selected={activeCategory === cat}
                className={`fd-stack-tab ${activeCategory === cat ? 'active' : ''}`}
                onClick={() => onCategoryChange?.(cat)}
              >
                <span>{cat}</span>
                <em>{cnt}</em>
              </button>
            );
          })}
        </div>

        <div className="fd-peer-strip" aria-label="연결된 기기 상태">
          <div className="fd-device-pill self">
            <span className="fd-dot self" />
            <span>{selfInfo?.displayName || '내 기기'}</span>
            <small>{isHost ? '호스트' : '나'}</small>
          </div>
          {otherMembers.slice(0, 3).map((m) => {
            const connected = Boolean(peerChannels?.[m.peerId]?.connected);
            return (
              <div key={m.peerId} className={`fd-device-pill ${connected ? 'connected' : ''}`}>
                <span className={`fd-dot ${connected ? 'online' : 'pending'}`} />
                <span>{m.displayName}</span>
                <small>{connected ? '🟢 P2P 채널 연결됨' : '연결 준비 중'}</small>
              </div>
            );
          })}
          {otherMembers.length > 3 && (
            <div className="fd-device-pill">
              <span>외 {otherMembers.length - 3}명 ({connectedPeersCount}명 P2P 연결)</span>
            </div>
          )}
        </div>
      </div>

      {/* Empty Desk Guidance */}
      {files.length === 0 && (
        <div className="fd-studio-empty">
          <div className="fd-studio-empty-box">
            <strong>
              {isHost ? '공유할 파일을 이 책상 위에 끌어다 놓으세요' : `${hostName || '호스트'}님이 파일을 올려두면 여기에 표시됩니다`}
            </strong>
            <span>
              {isHost
                ? '수십~수백 개의 문서·사진·압축파일을 한꺼번에 올려도 유형별 스택과 3D 카드로 깔끔하게 정돈됩니다. (서버 업로드 없음)'
                : '원하는 문서를 넘겨보며 필요한 파일만 선택해 P2P 직접 전송으로 안전하게 내려받을 수 있습니다.'}
            </span>
          </div>
        </div>
      )}

      {/* Calm Apple Finder Cover Flow Bottom Dock (1 focused item at a time — zero clutter even for 100+ files!) */}
      {focusedFile && (
        <div className="fd-studio-dock">
          <div className="fd-dock-nav">
            <button
              type="button"
              className="fd-dock-arrow"
              disabled={focusedIndex <= 0}
              onClick={() => stepFocus(-1)}
              aria-label="이전 파일 보기"
            >
              ‹
            </button>
            <span className="fd-dock-counter">
              {focusedIndex + 1} / {stageFiles.length}
            </span>
            <button
              type="button"
              className="fd-dock-arrow"
              disabled={focusedIndex >= stageFiles.length - 1}
              onClick={() => stepFocus(1)}
              aria-label="다음 파일 보기"
            >
              ›
            </button>
          </div>

          <div className="fd-dock-meta">
            <span
              className="fd-ext-chip"
              style={{ background: focusedMeta?.hex || '#3b82f6' }}
            >
              {focusedMeta?.badge}
            </span>
            <div className="fd-dock-titles">
              <strong title={focusedFile.name}>{focusedFile.name}</strong>
              <span>
                {formatBytes(focusedFile.size)}
                {wsFallbackActive ? ' · P2P + 중계 허용' : ' · 종단간 P2P 직접 전송'}
              </span>
            </div>
          </div>

          {stageFiles.length > 3 && (
            <input
              type="range"
              className="fd-dock-scrubber"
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

          <div className="fd-dock-actions">
            {!isHost ? (
              <button
                type="button"
                className="tb-btn tb-btn-primary"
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
                className="tb-btn"
                onClick={() => onRemoveFile?.(focusedFile.fileId)}
              >
                트레이에서 빼기
              </button>
            )}
          </div>
        </div>
      )}

      {!webglReady && files.length > 0 && (
        <div className="fd-studio-fallback-note">기본 카드 뷰 모드</div>
      )}
    </section>
  );
}
