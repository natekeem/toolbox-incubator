import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';

function getFileVisualSpec(name = '') {
  const ext = (name.split('.').pop() || '').toLowerCase();
  if (['pdf', 'doc', 'docx', 'ppt', 'pptx', 'hwp', 'txt', 'md'].includes(ext)) {
    return { kind: 'DOC', color: 0x60a5fa, emissive: 0x1d4ed8, accent: '#60a5fa', shape: 'octa' };
  }
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'mp4', 'mov', 'webm'].includes(ext)) {
    return { kind: 'MEDIA', color: 0xa78bfa, emissive: 0x5b21b6, accent: '#a78bfa', shape: 'dodeca' };
  }
  if (['xls', 'xlsx', 'csv', 'json', 'parquet', 'sql'].includes(ext)) {
    return { kind: 'DATA', color: 0x34d399, emissive: 0x047857, accent: '#34d399', shape: 'icosa' };
  }
  if (['zip', '7z', 'rar', 'gz', 'tar', 'tgz'].includes(ext)) {
    return { kind: 'ARC', color: 0xfbbf24, emissive: 0xb45309, accent: '#fbbf24', shape: 'box' };
  }
  return { kind: 'BIN', color: 0x38bdf8, emissive: 0x0369a1, accent: '#38bdf8', shape: 'icosa' };
}

function createSoftParticleTexture() {
  const c = document.createElement('canvas');
  c.width = 64;
  c.height = 64;
  const g = c.getContext('2d');
  const grad = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  grad.addColorStop(0, 'rgba(255,255,255,1)');
  grad.addColorStop(0.28, 'rgba(190,225,255,0.82)');
  grad.addColorStop(0.68, 'rgba(96,165,250,0.22)');
  grad.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = grad;
  g.fillRect(0, 0, 64, 64);
  const tex = new THREE.CanvasTexture(c);
  tex.needsUpdate = true;
  return tex;
}

function makeOrbitRing(radius, segments, colorHex, opacity, tiltX = 0, tiltZ = 0) {
  const pts = [];
  for (let i = 0; i <= segments; i++) {
    const theta = (i / segments) * Math.PI * 2;
    pts.push(new THREE.Vector3(Math.cos(theta) * radius, 0, Math.sin(theta) * radius));
  }
  const geo = new THREE.BufferGeometry().setFromPoints(pts);
  const mat = new THREE.LineBasicMaterial({
    color: colorHex,
    transparent: true,
    opacity,
    depthWrite: false,
  });
  const line = new THREE.LineLoop(geo, mat);
  line.rotation.x = tiltX;
  line.rotation.z = tiltZ;
  return line;
}

function FileBadgeIcon({ kind, accent }) {
  return (
    <span
      className="fd3d-orb-badge"
      style={{
        '--orb-accent': accent,
      }}
      aria-hidden="true"
    >
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
        {kind === 'DOC' && (
          <>
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
            <line x1="8" y1="13" x2="16" y2="13" />
            <line x1="8" y1="17" x2="13" y2="17" />
          </>
        )}
        {kind === 'MEDIA' && (
          <>
            <rect x="3" y="3" width="18" height="18" rx="3" />
            <circle cx="8.5" cy="8.5" r="1.5" />
            <polyline points="21 15 16 10 5 21" />
          </>
        )}
        {kind === 'DATA' && (
          <>
            <ellipse cx="12" cy="5" rx="8" ry="3" />
            <path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5" />
            <path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3" />
          </>
        )}
        {kind === 'ARC' && (
          <>
            <path d="M21 8v13H3V8" />
            <rect x="1" y="3" width="22" height="5" rx="1" />
            <line x1="10" y1="12" x2="14" y2="12" />
          </>
        )}
        {kind === 'BIN' && (
          <>
            <path d="M12 2L2 7l10 5 10-5-10-5z" />
            <path d="M2 17l10 5 10-5" />
            <path d="M2 12l10 5 10-5" />
          </>
        )}
      </svg>
      <small>{kind}</small>
    </span>
  );
}

export default function FloatingSpace3D({
  theme = 'dark',
  isHost,
  wsFallbackActive,
  dragging,
  files = [],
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
  orbRefs,
  peerRefs,
  prefersReducedMotion = false,
}) {
  const stageRef = useRef(null);
  const canvasHostRef = useRef(null);
  const [hoveredFileId, setHoveredFileId] = useState(null);
  const [pausedOrbit, setPausedOrbit] = useState(false);
  const [webglReady, setWebglReady] = useState(true);

  // Live mutable state read inside requestAnimationFrame without recreating the WebGL context
  const liveStateRef = useRef({
    theme,
    isHost,
    files,
    fileStatusMap,
    otherMembers,
    peerChannels,
    hoveredFileId,
    pausedOrbit,
    dragging,
  });

  useEffect(() => {
    liveStateRef.current = {
      theme,
      isHost,
      files,
      fileStatusMap,
      otherMembers,
      peerChannels,
      hoveredFileId,
      pausedOrbit,
      dragging,
    };
  }, [theme, isHost, files, fileStatusMap, otherMembers, peerChannels, hoveredFileId, pausedOrbit, dragging]);

  const cameraRigRef = useRef({
    targetAzimuth: 0.32,
    azimuth: 0.32,
    targetPolar: 1.06,
    polar: 1.06,
    targetRadius: 12.2,
    radius: 12.2,
    pointerX: 0,
    pointerY: 0,
    isDraggingOrbit: false,
    dragMoved: false,
    startX: 0,
    startY: 0,
  });

  const resetCameraView = useCallback(() => {
    const rig = cameraRigRef.current;
    rig.targetAzimuth = 0.32;
    rig.targetPolar = 1.06;
    rig.targetRadius = 12.2;
  }, []);

  const visibleFiles = useMemo(() => (files || []).slice(0, 10), [files]);
  const visiblePeers = useMemo(() => (otherMembers || []).slice(0, 4), [otherMembers]);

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
    renderer.toneMappingExposure = 1.15;
    hostEl.innerHTML = '';
    hostEl.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 120);

    // Studio 3-point lighting for crisp specular facets
    const ambientLight = new THREE.AmbientLight(0x9ec5ff, 0.85);
    const keyLight = new THREE.DirectionalLight(0xe0f2fe, 2.2);
    keyLight.position.set(8, 13, 9);
    const rimLight = new THREE.PointLight(0x6366f1, 2.6, 28);
    rimLight.position.set(-9, -4, -7);
    const corePointLight = new THREE.PointLight(0x38bdf8, 2.4, 20);
    corePointLight.position.set(0, 0.4, 0);
    scene.add(ambientLight, keyLight, rimLight, corePointLight);

    // Root world group
    const worldGroup = new THREE.Group();
    scene.add(worldGroup);

    // 1. Central Gravity Core (Crystalline Relay Hub + Counter-Rotating Gyro Rings)
    const coreGroup = new THREE.Group();
    worldGroup.add(coreGroup);

    const coreInnerGeo = new THREE.IcosahedronGeometry(0.92, 1);
    const coreInnerMat = new THREE.MeshPhysicalMaterial({
      color: 0x38bdf8,
      emissive: 0x1d4ed8,
      emissiveIntensity: 0.65,
      metalness: 0.25,
      roughness: 0.14,
      transmission: 0.35,
      thickness: 1.2,
      clearcoat: 1.0,
      clearcoatRoughness: 0.1,
    });
    const coreMesh = new THREE.Mesh(coreInnerGeo, coreInnerMat);
    coreGroup.add(coreMesh);

    const coreWireGeo = new THREE.IcosahedronGeometry(1.18, 1);
    const coreWireMat = new THREE.MeshBasicMaterial({
      color: 0x93c5fd,
      wireframe: true,
      transparent: true,
      opacity: 0.28,
    });
    const coreWire = new THREE.Mesh(coreWireGeo, coreWireMat);
    coreGroup.add(coreWire);

    const gyroMat1 = new THREE.MeshStandardMaterial({
      color: 0x60a5fa,
      emissive: 0x2563eb,
      emissiveIntensity: 0.5,
      metalness: 0.7,
      roughness: 0.25,
      transparent: true,
      opacity: 0.72,
    });
    const gyroRing1 = new THREE.Mesh(new THREE.TorusGeometry(1.52, 0.022, 16, 96), gyroMat1);
    gyroRing1.rotation.x = Math.PI * 0.42;
    coreGroup.add(gyroRing1);

    const gyroMat2 = new THREE.MeshStandardMaterial({
      color: 0xa78bfa,
      emissive: 0x4f46e5,
      emissiveIntensity: 0.45,
      metalness: 0.7,
      roughness: 0.3,
      transparent: true,
      opacity: 0.52,
    });
    const gyroRing2 = new THREE.Mesh(new THREE.TorusGeometry(1.86, 0.016, 16, 96), gyroMat2);
    gyroRing2.rotation.x = Math.PI * 0.62;
    gyroRing2.rotation.y = Math.PI * 0.22;
    coreGroup.add(gyroRing2);

    // 2. Concentric 3D Orbital Planes
    const orbitGroup = new THREE.Group();
    const ringRadii = [3.1, 4.45, 5.85, 7.2];
    const orbitRings = ringRadii.map((r, idx) => {
      const ring = makeOrbitRing(
        r,
        128,
        idx % 2 === 0 ? 0x60a5fa : 0x818cf8,
        0.22 - idx * 0.032,
        idx === 1 ? 0.08 : idx === 2 ? -0.06 : 0,
        idx === 1 ? -0.05 : 0.04
      );
      orbitGroup.add(ring);
      return ring;
    });
    worldGroup.add(orbitGroup);

    // 3. Ambient 3D Spatial Star/Dust Field
    const particleTex = createSoftParticleTexture();
    const starCount = 260;
    const starPositions = new Float32Array(starCount * 3);
    const starColors = new Float32Array(starCount * 3);
    const cA = new THREE.Color(0x93c5fd);
    const cB = new THREE.Color(0xc4b5fd);
    const cC = new THREE.Color(0x6ee7b7);
    for (let i = 0; i < starCount; i++) {
      const r = 2.4 + Math.random() * 11.5;
      const theta = Math.random() * Math.PI * 2;
      const ySpread = (Math.random() - 0.5) * 5.2;
      starPositions[i * 3] = Math.cos(theta) * r;
      starPositions[i * 3 + 1] = ySpread;
      starPositions[i * 3 + 2] = Math.sin(theta) * r;
      const pick = i % 5 === 0 ? cC : i % 2 === 0 ? cA : cB;
      starColors[i * 3] = pick.r;
      starColors[i * 3 + 1] = pick.g;
      starColors[i * 3 + 2] = pick.b;
    }
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute('position', new THREE.BufferAttribute(starPositions, 3));
    starGeo.setAttribute('color', new THREE.BufferAttribute(starColors, 3));
    const starMat = new THREE.PointsMaterial({
      size: 0.19,
      map: particleTex,
      vertexColors: true,
      transparent: true,
      opacity: 0.72,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const starField = new THREE.Points(starGeo, starMat);
    worldGroup.add(starField);

    // 4. Dynamic File Polyhedra & Peer Satellite Beacons & Active P2P Beams
    const filesGroup = new THREE.Group();
    const peersGroup = new THREE.Group();
    const beamsGroup = new THREE.Group();
    worldGroup.add(filesGroup, peersGroup, beamsGroup);

    const fileMeshMap = new Map(); // fileId -> { group, crystal, halo, tetherLine, baseAngle, orbitRadius, yOffset, speed, spec }
    const peerMeshMap = new Map(); // key ('self' | peerId) -> { group, mesh, ring, linkLine, pos: Vector3 }
    const beamMap = new Map(); // fileId -> { line, packetMesh, curvePoints }

    const sharedGeos = {
      octa: new THREE.OctahedronGeometry(0.42, 0),
      dodeca: new THREE.DodecahedronGeometry(0.40, 0),
      icosa: new THREE.IcosahedronGeometry(0.41, 0),
      box: new THREE.BoxGeometry(0.54, 0.54, 0.54),
      halo: new THREE.TorusGeometry(0.64, 0.018, 12, 56),
      peerSphere: new THREE.OctahedronGeometry(0.30, 1),
      peerRing: new THREE.TorusGeometry(0.50, 0.016, 12, 48),
      packet: new THREE.SphereGeometry(0.11, 14, 14),
    };

    const raycaster = new THREE.Raycaster();
    const ndcPointer = new THREE.Vector2(-99, -99);

    const syncSceneEntities = () => {
      const st = liveStateRef.current;
      const curFiles = (st.files || []).slice(0, 10);
      const keepFileIds = new Set(curFiles.map((f) => f.fileId));

      for (const [fid, entry] of fileMeshMap.entries()) {
        if (!keepFileIds.has(fid)) {
          filesGroup.remove(entry.group);
          filesGroup.remove(entry.tetherLine);
          entry.crystal.material.dispose();
          entry.halo.material.dispose();
          entry.tetherLine.geometry.dispose();
          entry.tetherLine.material.dispose();
          fileMeshMap.delete(fid);
        }
      }

      curFiles.forEach((f, idx) => {
        if (fileMeshMap.has(f.fileId)) return;
        const spec = getFileVisualSpec(f.name);
        const group = new THREE.Group();
        group.userData.fileId = f.fileId;

        const sizeMb = Math.max(0.02, Number(f.size || 1024) / (1024 * 1024));
        const sizeScale = THREE.MathUtils.clamp(0.88 + Math.log10(1 + sizeMb) * 0.24, 0.88, 1.38);

        const mat = new THREE.MeshPhysicalMaterial({
          color: spec.color,
          emissive: spec.emissive,
          emissiveIntensity: 0.48,
          metalness: 0.22,
          roughness: 0.18,
          clearcoat: 0.9,
          clearcoatRoughness: 0.15,
        });
        const crystal = new THREE.Mesh(sharedGeos[spec.shape] || sharedGeos.icosa, mat);
        crystal.scale.setScalar(sizeScale);
        crystal.userData.fileId = f.fileId;
        group.add(crystal);

        const haloMat = new THREE.MeshBasicMaterial({
          color: spec.color,
          transparent: true,
          opacity: 0.45,
        });
        const halo = new THREE.Mesh(sharedGeos.halo, haloMat);
        halo.scale.setScalar(sizeScale);
        halo.rotation.x = Math.PI * 0.5;
        group.add(halo);

        const tetherGeo = new THREE.BufferGeometry().setFromPoints([
          new THREE.Vector3(0, 0, 0),
          new THREE.Vector3(1, 0, 0),
        ]);
        const tetherMat = new THREE.LineBasicMaterial({
          color: spec.color,
          transparent: true,
          opacity: 0.22,
        });
        const tetherLine = new THREE.Line(tetherGeo, tetherMat);

        // Distribute evenly across orbital rings
        const ringIdx = idx % 2;
        const orbitRadius = 3.25 + ringIdx * 1.45 + (idx % 3) * 0.22;
        const baseAngle = (idx / Math.max(curFiles.length, 1)) * Math.PI * 2 + 0.55;
        const yOffset = ((idx % 3) - 1) * 0.52;
        const speed = (0.15 - ringIdx * 0.03) * (idx % 2 === 0 ? 1 : -0.85);

        filesGroup.add(group, tetherLine);
        fileMeshMap.set(f.fileId, {
          group,
          crystal,
          halo,
          tetherLine,
          baseAngle,
          orbitRadius,
          yOffset,
          speed,
          sizeScale,
          spec,
        });
      });

      // Sync Peer Satellites ('self' + up to 4 otherMembers)
      const peerDescriptors = [
        { key: 'self', isSelf: true, connected: true },
        ...(st.otherMembers || []).slice(0, 4).map((m) => ({
          key: m.peerId,
          isSelf: false,
          connected: Boolean(st.peerChannels?.[m.peerId]?.connected),
        })),
      ];
      const keepPeers = new Set(peerDescriptors.map((p) => p.key));
      for (const [pk, entry] of peerMeshMap.entries()) {
        if (!keepPeers.has(pk)) {
          peersGroup.remove(entry.group);
          peersGroup.remove(entry.linkLine);
          entry.mesh.material.dispose();
          entry.ring.material.dispose();
          entry.linkLine.geometry.dispose();
          entry.linkLine.material.dispose();
          peerMeshMap.delete(pk);
        }
      }

      peerDescriptors.forEach((pd, idx) => {
        let entry = peerMeshMap.get(pd.key);
        if (!entry) {
          const group = new THREE.Group();
          const mat = new THREE.MeshStandardMaterial({
            color: pd.isSelf ? 0x60a5fa : 0x34d399,
            emissive: pd.isSelf ? 0x1d4ed8 : 0x059669,
            emissiveIntensity: 0.65,
            metalness: 0.4,
            roughness: 0.25,
          });
          const mesh = new THREE.Mesh(sharedGeos.peerSphere, mat);
          const ringMat = new THREE.MeshBasicMaterial({
            color: pd.isSelf ? 0x93c5fd : 0x6ee7b7,
            transparent: true,
            opacity: 0.55,
          });
          const ring = new THREE.Mesh(sharedGeos.peerRing, ringMat);
          ring.rotation.x = Math.PI * 0.5;
          group.add(mesh, ring);

          const linkGeo = new THREE.BufferGeometry().setFromPoints([
            new THREE.Vector3(0, 0, 0),
            new THREE.Vector3(1, 0, 0),
          ]);
          const linkMat = new THREE.LineBasicMaterial({
            color: pd.isSelf ? 0x60a5fa : 0x34d399,
            transparent: true,
            opacity: 0.28,
          });
          const linkLine = new THREE.Line(linkGeo, linkMat);
          peersGroup.add(group, linkLine);
          entry = { group, mesh, ring, linkLine, pos: new THREE.Vector3() };
          peerMeshMap.set(pd.key, entry);
        }

        // Fixed scenic outer-orbit 3D anchor angles: Self at front-bottom-left, peers at outer corners
        const presetAngles = [2.30, 0.45, -0.58, -2.45, 1.38];
        const angle = presetAngles[idx % presetAngles.length];
        const radius = pd.isSelf ? 7.35 : 7.45;
        const y = pd.isSelf ? -0.45 : idx === 1 ? -0.35 : 0.45;
        entry.pos.set(Math.cos(angle) * radius, y, Math.sin(angle) * radius);
        entry.group.position.copy(entry.pos);

        // Update link line & connection color
        const posAttr = entry.linkLine.geometry.attributes.position;
        posAttr.setXYZ(0, 0, 0, 0);
        posAttr.setXYZ(1, entry.pos.x, entry.pos.y, entry.pos.z);
        posAttr.needsUpdate = true;

        if (!pd.isSelf) {
          entry.mesh.material.color.setHex(pd.connected ? 0x34d399 : 0x94a3b8);
          entry.mesh.material.emissive.setHex(pd.connected ? 0x059669 : 0x334155);
          entry.ring.material.color.setHex(pd.connected ? 0x6ee7b7 : 0x94a3b8);
          entry.linkLine.material.color.setHex(pd.connected ? 0x34d399 : 0x64748b);
          entry.linkLine.material.opacity = pd.connected ? 0.36 : 0.14;
        }
      });
    };

    const resize = () => {
      const rect = stageEl.getBoundingClientRect();
      const w = Math.max(320, rect.width);
      const h = Math.max(420, rect.height);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(stageEl);

    // Mouse / Pointer Orbit + Raycast Interaction on Canvas
    const canvasEl = renderer.domElement;
    const onPointerDown = (e) => {
      if (e.button !== 0) return;
      const rig = cameraRigRef.current;
      rig.isDraggingOrbit = true;
      rig.dragMoved = false;
      rig.startX = e.clientX;
      rig.startY = e.clientY;
    };

    const onPointerMove = (e) => {
      const rect = canvasEl.getBoundingClientRect();
      ndcPointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      ndcPointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      const rig = cameraRigRef.current;
      rig.pointerX = ndcPointer.x;
      rig.pointerY = ndcPointer.y;

      if (rig.isDraggingOrbit) {
        const dx = e.clientX - rig.startX;
        const dy = e.clientY - rig.startY;
        if (Math.abs(dx) > 3 || Math.abs(dy) > 3) rig.dragMoved = true;
        rig.startX = e.clientX;
        rig.startY = e.clientY;
        rig.targetAzimuth -= dx * 0.0065;
        rig.targetPolar = THREE.MathUtils.clamp(rig.targetPolar - dy * 0.0055, 0.52, 1.44);
        return;
      }

      // Raycast hover over 3D crystals
      const pickables = [];
      for (const entry of fileMeshMap.values()) pickables.push(entry.crystal);
      if (pickables.length > 0) {
        raycaster.setFromCamera(ndcPointer, camera);
        const hits = raycaster.intersectObjects(pickables, false);
        const hitId = hits[0]?.object?.userData?.fileId || null;
        if (hitId !== liveStateRef.current.hoveredFileId) {
          setHoveredFileId(hitId);
        }
        canvasEl.style.cursor = hitId && !liveStateRef.current.isHost ? 'pointer' : 'grab';
      } else {
        canvasEl.style.cursor = 'grab';
      }
    };

    const onPointerUp = () => {
      const rig = cameraRigRef.current;
      const wasClick = rig.isDraggingOrbit && !rig.dragMoved;
      rig.isDraggingOrbit = false;

      if (wasClick && !liveStateRef.current.isHost) {
        const pickables = [];
        for (const entry of fileMeshMap.values()) pickables.push(entry.crystal);
        raycaster.setFromCamera(ndcPointer, camera);
        const hits = raycaster.intersectObjects(pickables, false);
        const hitId = hits[0]?.object?.userData?.fileId;
        if (hitId) {
          const found = (liveStateRef.current.files || []).find((f) => f.fileId === hitId);
          if (found) onSelectFile?.(found);
        }
      }
    };

    const onWheel = (e) => {
      // Only zoom when user holds Ctrl/Alt or scrolls gently inside canvas
      if (!e.ctrlKey && Math.abs(e.deltaY) > 60) return;
      e.preventDefault();
      const rig = cameraRigRef.current;
      rig.targetRadius = THREE.MathUtils.clamp(rig.targetRadius + e.deltaY * 0.006, 8.2, 16.5);
    };

    canvasEl.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    canvasEl.addEventListener('wheel', onWheel, { passive: false });

    // Animation & 3D->2D Spatial Projection Loop
    const projVec = new THREE.Vector3();
    let rafId = 0;
    let prevTime = performance.now();
    let orbitClock = 0;

    const animate = (now) => {
      rafId = requestAnimationFrame(animate);
      const dt = Math.min(0.05, (now - prevTime) / 1000);
      prevTime = now;

      syncSceneEntities();
      const st = liveStateRef.current;
      const isLight = st.theme === 'light';

      // Theme-aware lighting & core material tint
      ambientLight.intensity = isLight ? 1.35 : 0.85;
      starMat.opacity = isLight ? 0.35 : 0.74;
      orbitRings.forEach((r, idx) => {
        r.material.opacity = isLight ? 0.28 - idx * 0.04 : 0.22 - idx * 0.032;
        r.material.color.setHex(isLight ? 0x3b82f6 : idx % 2 === 0 ? 0x60a5fa : 0x818cf8);
      });

      const hasTransferring = Object.values(st.fileStatusMap || {}).some((t) => t?.status === 'transferring');
      if (!prefersReducedMotion && !st.pausedOrbit) {
        orbitClock += dt * (st.hoveredFileId ? 0.28 : 1.0);
      }

      // Smooth damped spherical camera orbit + subtle pointer parallax
      const rig = cameraRigRef.current;
      rig.azimuth += (rig.targetAzimuth - rig.azimuth) * 0.085;
      rig.polar += (rig.targetPolar - rig.polar) * 0.085;
      rig.radius += (rig.targetRadius - rig.radius) * 0.09;

      const az = rig.azimuth + rig.pointerX * 0.05;
      const pol = THREE.MathUtils.clamp(rig.polar - rig.pointerY * 0.035, 0.48, 1.48);
      camera.position.set(
        rig.radius * Math.sin(pol) * Math.sin(az),
        rig.radius * Math.cos(pol),
        rig.radius * Math.sin(pol) * Math.cos(az)
      );
      camera.lookAt(0, -0.15, 0);

      // Animate Central Core
      const pulse = 1 + Math.sin(now * 0.0032) * (hasTransferring ? 0.075 : 0.035);
      coreMesh.scale.setScalar(st.dragging ? 1.18 : pulse);
      coreInnerMat.emissiveIntensity = hasTransferring ? 1.05 : st.dragging ? 1.15 : 0.62;
      coreMesh.rotation.y = now * 0.00045;
      coreWire.rotation.y = -now * 0.00032;
      coreWire.rotation.x = now * 0.00021;
      gyroRing1.rotation.z = now * (hasTransferring ? 0.0018 : 0.00075);
      gyroRing2.rotation.z = -now * (hasTransferring ? 0.0014 : 0.00055);
      starField.rotation.y = now * 0.00006;

      const stageW = canvasEl.clientWidth || 960;
      const stageH = canvasEl.clientHeight || 520;

      // Update 3D File Crystals + Active P2P Beams + Project HTML Spatial Pills
      const activeBeamIds = new Set();
      // Collect all 2D projected pill boxes (files + peers) and apply gentle anti-overlap separation
      const projectedBoxes = [];
      let fileIdx = 0;
      const totalFiles = fileMeshMap.size || 1;

      for (const [fid, entry] of fileMeshMap.entries()) {
        const angle =
          (fileIdx / totalFiles) * Math.PI * 2 +
          0.55 +
          orbitClock * entry.speed;
        const bobY = entry.yOffset + Math.sin(now * 0.0018 + fileIdx * 1.7) * 0.22;
        const wx = Math.cos(angle) * entry.orbitRadius;
        const wz = Math.sin(angle) * entry.orbitRadius;

        entry.group.position.set(wx, bobY, wz);
        entry.crystal.rotation.x = now * 0.0007 + fileIdx;
        entry.crystal.rotation.y = now * 0.0011 + fileIdx * 0.5;

        const fStatus = st.fileStatusMap?.[fid];
        const isHovered = st.hoveredFileId === fid;
        const targetScale = entry.sizeScale * (isHovered ? 1.26 : fStatus?.status === 'transferring' ? 1.16 : 1.0);
        entry.crystal.scale.lerp(new THREE.Vector3(targetScale, targetScale, targetScale), 0.14);

        if (fStatus?.status === 'transferring') {
          entry.halo.material.color.setHex(0x38bdf8);
          entry.halo.material.opacity = 0.88;
          entry.halo.rotation.z = now * 0.004;
        } else if (fStatus?.status === 'awaiting-approval') {
          entry.halo.material.color.setHex(0xfbbf24);
          entry.halo.material.opacity = 0.65 + Math.sin(now * 0.008) * 0.25;
        } else if (fStatus?.status === 'completed') {
          entry.halo.material.color.setHex(0x34d399);
          entry.halo.material.opacity = 0.78;
        } else {
          entry.halo.material.color.setHex(entry.spec.color);
          entry.halo.material.opacity = isHovered ? 0.85 : 0.42;
        }

        // Update radial tether line from core to file crystal
        const tAttr = entry.tetherLine.geometry.attributes.position;
        tAttr.setXYZ(0, 0, 0, 0);
        tAttr.setXYZ(1, wx, bobY, wz);
        tAttr.needsUpdate = true;
        entry.tetherLine.material.opacity = isHovered ? 0.48 : 0.16;

        // 3D Energy Conduit Beam during active P2P transfer
        if (fStatus && ['transferring', 'connecting', 'approved'].includes(fStatus.status)) {
          activeBeamIds.add(fid);
          const targetPeerKey = st.isHost ? (fStatus.peerId || 'self') : 'self';
          const peerEntry = peerMeshMap.get(targetPeerKey) || peerMeshMap.get('self');
          if (peerEntry) {
            let beam = beamMap.get(fid);
            if (!beam) {
              const bGeo = new THREE.BufferGeometry();
              const bMat = new THREE.LineBasicMaterial({
                color: 0x38bdf8,
                transparent: true,
                opacity: 0.88,
              });
              const line = new THREE.Line(bGeo, bMat);
              const pMat = new THREE.MeshBasicMaterial({ color: 0xe0f2fe });
              const packetMesh = new THREE.Mesh(sharedGeos.packet, pMat);
              beamsGroup.add(line, packetMesh);
              beam = { line, packetMesh };
              beamMap.set(fid, beam);
            }
            const startV = entry.group.position.clone();
            const endV = peerEntry.group.position.clone();
            const midV = startV.clone().lerp(endV, 0.5);
            midV.y += 1.35;
            const curve = new THREE.QuadraticBezierCurve3(startV, midV, endV);
            const pts = curve.getPoints(36);
            beam.line.geometry.dispose();
            beam.line.geometry = new THREE.BufferGeometry().setFromPoints(pts);
            const tProg = ((now * 0.0014) % 1);
            const pPos = curve.getPoint(tProg);
            beam.packetMesh.position.copy(pPos);
          }
        }

        // Project 3D world position just below crystal so the 3D crystal stays 100% visible above its pill
        const domEl = orbRefs.current?.[fid];
        if (domEl) {
          projVec.set(wx, bobY, wz).project(camera);
          const sx = (projVec.x * 0.5 + 0.5) * stageW;
          const sy = (-projVec.y * 0.5 + 0.5) * stageH + 38;
          const dist = camera.position.distanceTo(entry.group.position);
          const depthScale = THREE.MathUtils.clamp(11.8 / Math.max(dist, 6.5), 0.85, 1.06);
          const behindCore = wz < -1.2;
          projectedBoxes.push({
            el: domEl,
            x: sx,
            y: sy,
            w: 196,
            h: 54,
            scale: depthScale,
            zIndex: isHovered ? 45 : Math.round(28 - dist),
            opacity: isHovered ? '1' : behindCore ? '0.86' : '0.98',
          });
        }
        fileIdx++;
      }

      // Cleanup finished transfer beams
      for (const [fid, beam] of beamMap.entries()) {
        if (!activeBeamIds.has(fid)) {
          beamsGroup.remove(beam.line, beam.packetMesh);
          beam.line.geometry.dispose();
          beam.line.material.dispose();
          beam.packetMesh.material.dispose();
          beamMap.delete(fid);
        }
      }

      // Animate & Project Peer Satellite Nodes
      let pIdx = 0;
      for (const [pk, entry] of peerMeshMap.entries()) {
        entry.mesh.rotation.y = now * 0.0009 + pIdx;
        entry.ring.rotation.z = -now * 0.0008;
        const domPeer = peerRefs.current?.[pk];
        if (domPeer) {
          projVec.copy(entry.group.position).project(camera);
          const px = (projVec.x * 0.5 + 0.5) * stageW;
          const py = (-projVec.y * 0.5 + 0.5) * stageH + 34;
          projectedBoxes.push({
            el: domPeer,
            x: px,
            y: py,
            w: 186,
            h: 48,
            scale: 1,
            zIndex: 18,
            opacity: '1',
            isPeer: true,
          });
        }
        pIdx++;
      }

      // Screen-space collision relaxation (2 passes) so projected pills never overlap each other
      for (let pass = 0; pass < 2; pass++) {
        for (let i = 0; i < projectedBoxes.length; i++) {
          for (let j = i + 1; j < projectedBoxes.length; j++) {
            const a = projectedBoxes[i];
            const b = projectedBoxes[j];
            const minDx = (a.w + b.w) * 0.5 + 8;
            const minDy = (a.h + b.h) * 0.5 + 6;
            const dx = b.x - a.x;
            const dy = b.y - a.y;
            if (Math.abs(dx) < minDx && Math.abs(dy) < minDy) {
              const pushY = (minDy - Math.abs(dy)) * 0.52 * (dy >= 0 ? 1 : -1);
              const pushX = (minDx - Math.abs(dx)) * 0.18 * (dx >= 0 ? 1 : -1);
              a.x -= pushX;
              b.x += pushX;
              a.y -= pushY;
              b.y += pushY;
            }
          }
        }
      }

      for (const box of projectedBoxes) {
        const cx = THREE.MathUtils.clamp(box.x, 106, stageW - 106);
        const cy = THREE.MathUtils.clamp(box.y, 68, stageH - 36);
        box.el.style.transform =
          box.scale !== 1
            ? `translate3d(${cx.toFixed(1)}px, ${cy.toFixed(1)}px, 0) translate(-50%, -50%) scale(${box.scale.toFixed(3)})`
            : `translate3d(${cx.toFixed(1)}px, ${cy.toFixed(1)}px, 0) translate(-50%, -50%)`;
        box.el.style.zIndex = String(box.zIndex);
        box.el.style.opacity = box.opacity;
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
      Object.values(sharedGeos).forEach((g) => g.dispose());
      starGeo.dispose();
      starMat.dispose();
      particleTex.dispose();
      coreInnerGeo.dispose();
      coreInnerMat.dispose();
      coreWireGeo.dispose();
      coreWireMat.dispose();
      renderer.dispose();
    };
  }, [onSelectFile, orbRefs, peerRefs, prefersReducedMotion]);

  return (
    <section
      ref={stageRef}
      className={`fd-space fd3d-stage ${dragging ? 'dragging' : ''} ${!webglReady ? 'fallback-2d' : ''}`}
      aria-label="3D P2P 파일 공유 공간"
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
      {/* Real Three.js WebGL 3D Viewport */}
      <div ref={canvasHostRef} className="fd3d-canvas-host" aria-hidden="true" />

      {/* Clean Minimal Glass HUD Bar */}
      <div className="fd3d-hud-top">
        <div className="fd3d-hud-pill">
          <span className={`fd3d-live-dot ${wsFallbackActive ? 'warn' : ''}`} />
          <strong>3D Orbital P2P Space</strong>
          <span className="fd3d-hud-sep">·</span>
          <span>{wsFallbackActive ? 'WebSocket 중계 허용됨' : '종단간 WebRTC 직접 연결 · 서버 무저장'}</span>
        </div>

        <div className="fd3d-hud-controls">
          <span className="fd3d-hud-hint">드래그: 3D 회전 · Ctrl+휠: 줌</span>
          <button
            type="button"
            className="fd3d-hud-btn"
            onClick={() => setPausedOrbit((v) => !v)}
            title={pausedOrbit ? '공전 애니메이션 재생' : '공전 일시정지 (클릭 편의를 위해 고정)'}
          >
            {pausedOrbit ? '▶ 궤도 재생' : '⏸ 궤도 고정'}
          </button>
          <button
            type="button"
            className="fd3d-hud-btn"
            onClick={resetCameraView}
            title="카메라 시점을 기본 각도로 되돌립니다"
          >
            ↺ 시점 초기화
          </button>
        </div>
      </div>

      {/* Empty Space Subtle Guidance */}
      {visibleFiles.length === 0 && (
        <div className="fd3d-empty-overlay">
          <div className="fd3d-empty-card">
            <strong>
              {isHost ? '전송할 파일을 이 3D 공간에 놓거나 상단에서 선택하세요' : `호스트(${hostName || '동료'})가 파일을 준비 중입니다`}
            </strong>
            <span>
              {isHost
                ? '추가된 파일은 3D 궤도 노드로 배치되며, 동료가 요청해 승인할 때만 P2P 채널로 직접 전송됩니다.'
                : '파일이 게시되면 3D 크리스탈 노드가 궤도에 나타나며 클릭 즉시 가져가기를 요청할 수 있습니다.'}
            </span>
          </div>
        </div>
      )}

      {/* 3D-Projected Spatial File Pills (`.fd-orb` preserved for full accessibility & E2E parity) */}
      <div className="fd3d-overlay-layer">
        {visibleFiles.map((f, idx) => {
          const st = fileStatusMap[f.fileId];
          const spec = getFileVisualSpec(f.name);
          const isHovered = hoveredFileId === f.fileId;
          const fallbackPos = !webglReady
            ? { left: `${22 + (idx % 3) * 26}%`, top: `${28 + Math.floor(idx / 3) * 28}%` }
            : undefined;

          return (
            <div
              key={f.fileId}
              ref={(el) => {
                if (el) orbRefs.current[f.fileId] = el;
              }}
              style={fallbackPos}
              className={`fd-orb fd3d-orb ${!isHost ? 'interactive' : ''} ${isHovered ? 'hovered' : ''} ${
                st?.status === 'transferring'
                  ? 'transferring'
                  : st?.status === 'awaiting-approval'
                  ? 'awaiting'
                  : st?.status === 'completed'
                  ? 'completed'
                  : ''
              }`}
              role={!isHost ? 'button' : undefined}
              tabIndex={!isHost ? 0 : undefined}
              aria-label={!isHost ? `${f.name} (${formatBytes(f.size)}) 가져가기 요청` : f.name}
              onMouseEnter={() => setHoveredFileId(f.fileId)}
              onMouseLeave={() => setHoveredFileId((prev) => (prev === f.fileId ? null : prev))}
              onClick={(e) => {
                if (e.target.closest('.fd-orb-remove')) return;
                onSelectFile?.(f);
              }}
              onKeyDown={(e) => {
                if (!isHost && (e.key === 'Enter' || e.key === ' ')) {
                  e.preventDefault();
                  onSelectFile?.(f);
                }
              }}
            >
              <FileBadgeIcon kind={spec.kind} accent={spec.accent} />
              <div className="fd3d-orb-body">
                <div className="fd-orb-name" title={f.name}>{f.name}</div>
                <div className="fd-orb-meta">
                  <span>{formatBytes(f.size)}</span>
                  {!isHost && (
                    <span className="fd3d-orb-action">
                      {st?.status === 'awaiting-approval'
                        ? '· 승인 대기'
                        : st?.status === 'queued'
                        ? `· 대기열 #${st.queuePosition}`
                        : st?.status === 'transferring'
                        ? `· ${st.percent}% 전송 중`
                        : st?.status === 'completed'
                        ? '· 수신 완료 ✓'
                        : '· 클릭해 받기'}
                    </span>
                  )}
                </div>
                {st?.status === 'transferring' && (
                  <span className="fd3d-mini-bar">
                    <i style={{ width: `${st.percent || 0}%` }} />
                  </span>
                )}
              </div>
              {isHost && (
                <button
                  type="button"
                  className="fd-orb-remove"
                  aria-label={`${f.name} 목록에서 제거`}
                  onClick={() => onRemoveFile?.(f.fileId)}
                >
                  ×
                </button>
              )}
            </div>
          );
        })}

        {/* 3D-Projected Self Satellite Node */}
        <div
          className="fd-peer-card fd3d-peer self"
          style={!webglReady ? { left: '14%', bottom: '12%' } : undefined}
          ref={(el) => {
            if (el) peerRefs.current.self = el;
          }}
        >
          <span className="fd3d-peer-dot self" aria-hidden="true" />
          <div className="fd3d-peer-info">
            <strong>{selfInfo?.displayName || '내 기기'}</strong>
            <span>{isHost ? '호스트 노드 (발신)' : '내 기기 (수신)'}</span>
          </div>
        </div>

        {/* 3D-Projected Connected Colleague Satellite Nodes */}
        {visiblePeers.map((m, idx) => {
          const ch = peerChannels?.[m.peerId];
          return (
            <div
              key={m.peerId}
              ref={(el) => {
                if (el) peerRefs.current[m.peerId] = el;
              }}
              style={!webglReady ? { right: '14%', top: `${24 + idx * 24}%` } : undefined}
              className={`fd-peer-card fd3d-peer ${ch?.connected ? 'connected' : ''}`}
            >
              <span className={`fd3d-peer-dot ${ch?.connected ? 'online' : 'pending'}`} aria-hidden="true" />
              <div className="fd3d-peer-info">
                <strong>{m.displayName}</strong>
                <span>{ch?.connected ? '🟢 P2P 채널 연결됨' : '시그널링 연결 중'}</span>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
