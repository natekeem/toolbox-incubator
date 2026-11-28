/**
 * Floating Drop Engine Controller (GPL-3.0, part of standalone services/pairdrop)
 *
 * Wraps upstream PairDrop `ServerConnection`, `PeersManager`, `RTCPeer`, `FileChunker`, and `FileDigester`
 * without replacing PairDrop's WebRTC DataChannel transport, while adding:
 * - Private host-owned invite room creation/joining
 * - Metadata-only room file manifest publishing (0 server bytes)
 * - Participant claim request -> Host approval (per-request default, opt-in autoApprove)
 * - Host concurrent upload limiter (MAX_CONCURRENT_UPLOADS = 2) & FIFO queue
 * - Real ICE candidate-pair inspection (`host` / `srflx` / `relay`) & SHA-256 verification
 */
(function () {
  'use strict';

  const MAX_CONCURRENT_UPLOADS = 2;
  const MAX_FILES_PER_ROOM = 500;
  const MAX_FILE_BYTES = 100 * 1024 * 1024; // Must match ShareRoomManager maxFileBytes guard

  // Fix endpoint resolution when loaded at `/pairdrop/engine.html`
  ServerConnection.prototype._endpoint = function () {
    const protocol = location.protocol.startsWith('https') ? 'wss' : 'ws';
    const basePath = location.pathname.replace(/\/[^/]*$/, '/');
    const wsUrl = new URL(protocol + '://' + location.host + basePath + 'server');
    wsUrl.searchParams.append('webrtc_supported', window.isRtcSupported ? 'true' : 'false');
    const peerId = sessionStorage.getItem('peer_id');
    const peerIdHash = sessionStorage.getItem('peer_id_hash');
    if (peerId && peerIdHash) {
      wsUrl.searchParams.append('peer_id', peerId);
      wsUrl.searchParams.append('peer_id_hash', peerIdHash);
    }
    return wsUrl.toString();
  };

  // Intercept `fd-*` room extension messages before upstream switch
  const origServerOnMessage = ServerConnection.prototype._onMessage;
  ServerConnection.prototype._onMessage = function (rawMsg) {
    try {
      const parsed = JSON.parse(rawMsg);
      if (parsed && typeof parsed.type === 'string' && parsed.type.startsWith('fd-')) {
        Events.fire(parsed.type, parsed);
        return;
      }
    } catch {}
    return origServerOnMessage.call(this, rawMsg);
  };

  // Emit per-peer progress events with exact peerId
  const origOnDownloadProgress = Peer.prototype._onDownloadProgress;
  Peer.prototype._onDownloadProgress = function (progress) {
    origOnDownloadProgress.call(this, progress);
    Events.fire('fd-peer-progress', { peerId: this._peerId, progress });
  };

  async function sha256Hex(fileOrBlob) {
    if (fileOrBlob.size > 100 * 1024 * 1024 || !window.crypto?.subtle) return '';
    const buf = await fileOrBlob.arrayBuffer();
    const digest = await window.crypto.subtle.digest('SHA-256', buf);
    return Array.from(new Uint8Array(digest))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('');
  }

  async function inspectTransport(peerObj, wsFallbackEnabled) {
    if (!peerObj) return { mode: 'unknown', candidateType: 'unknown', rttMs: null };
    if (!peerObj.rtcSupported || !peerObj._conn) {
      return {
        mode: wsFallbackEnabled ? 'ws-relay' : 'disconnected',
        candidateType: wsFallbackEnabled ? 'websocket' : 'none',
        rttMs: null,
      };
    }
    try {
      const stats = await peerObj._conn.getStats();
      let selectedPair = null;
      stats.forEach((report) => {
        if (report.type === 'transport' && report.selectedCandidatePairId) {
          selectedPair = stats.get(report.selectedCandidatePairId);
        }
      });
      if (!selectedPair) {
        stats.forEach((report) => {
          if (report.type === 'candidate-pair' && (report.state === 'succeeded' || report.nominated)) {
            selectedPair = report;
          }
        });
      }
      if (selectedPair) {
        const localCand = stats.get(selectedPair.localCandidateId);
        const remoteCand = stats.get(selectedPair.remoteCandidateId);
        const lType = localCand?.candidateType || 'host';
        const rType = remoteCand?.candidateType || 'host';
        const isRelay = lType === 'relay' || rType === 'relay';
        return {
          mode: isRelay ? 'webrtc-turn' : 'webrtc-p2p',
          candidateType: `${lType} ↔ ${rType}`,
          localCandidateType: lType,
          remoteCandidateType: rType,
          rttMs: typeof selectedPair.currentRoundTripTime === 'number'
            ? Math.round(selectedPair.currentRoundTripTime * 1000)
            : null,
        };
      }
    } catch {}
    return { mode: 'webrtc-p2p', candidateType: 'rtc-datachannel', rttMs: null };
  }

  // Initialize upstream PairDrop networking singletons
  new PersistentStorage();
  new BrowserTabsConnector();
  const server = new ServerConnection();
  const peersManager = new PeersManager(server);

  const listeners = new Set();
  function emit(event, payload) {
    for (const fn of listeners) {
      try {
        fn(event, payload);
      } catch (e) {
        console.error(e);
      }
    }
  }

  const state = {
    wsConnected: false,
    selfPeerId: '',
    selfDisplayName: '',
    ssoUser: null,
    wsFallback: false,
    room: null, // serialized room state
    isHost: false,
    localFiles: new Map(), // fileId -> { fileId, file, name, size, mime, sha256 }
    connectedPeers: new Set(), // peerIds with open RTCDataChannel (or WSPeer)
    peerTransports: new Map(), // peerId -> transport info
    activeUploads: new Map(),  // peerId -> { claimId, fileId, file, sha256 }
    uploadQueue: [],           // [{ claimId, fileId, requesterPeerId }]
    authorizedIncoming: new Map(), // hostPeerId -> { claimId, fileId, sha256, totalSize, fileName }
  };

  async function waitForPeerChannel(peerId, timeoutMs = 10000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      const p = peersManager.peers[peerId];
      if (p) {
        if (!p.rtcSupported && state.wsFallback) return p;
        if (p._channel && p._channel.readyState === 'open') return p;
        if (p._isCaller && (!p._conn || p._conn.connectionState === 'disconnected')) {
          p.refresh();
        }
      }
      await new Promise((r) => setTimeout(r, 120));
    }
    throw new Error('상대 기기와의 WebRTC P2P 데이터 채널 연결 시간이 초과되었습니다.');
  }

  async function pumpUploadQueue() {
    while (state.activeUploads.size < MAX_CONCURRENT_UPLOADS && state.uploadQueue.length > 0) {
      const nextIdx = state.uploadQueue.findIndex((q) => !state.activeUploads.has(q.requesterPeerId));
      if (nextIdx === -1) break;
      const job = state.uploadQueue.splice(nextIdx, 1)[0];

      // Notify remaining queued receivers of updated queue positions
      state.uploadQueue.forEach((queuedJob, idx) => {
        server.send({
          type: 'fd-transfer-queued',
          to: queuedJob.requesterPeerId,
          claimId: queuedJob.claimId,
          fileId: queuedJob.fileId,
          queuePosition: idx + 1,
        });
      });

      const entry = state.localFiles.get(job.fileId);
      if (!entry) {
        emit('transferFailed', { claimId: job.claimId, fileId: job.fileId, peerId: job.requesterPeerId, reason: '호스트 로컬 파일이 제거되었습니다.' });
        continue;
      }

      state.activeUploads.set(job.requesterPeerId, {
        claimId: job.claimId,
        fileId: job.fileId,
        file: entry.file,
        totalBytes: entry.size,
        sha256: entry.sha256,
      });

      (async () => {
        try {
          emit('transferConnecting', {
            claimId: job.claimId,
            fileId: job.fileId,
            peerId: job.requesterPeerId,
            fileName: entry.name,
            totalBytes: entry.size,
          });

          const peerObj = await waitForPeerChannel(job.requesterPeerId, 12000);
          const transport = await inspectTransport(peerObj, state.wsFallback);
          state.peerTransports.set(job.requesterPeerId, transport);
          emit('transportSelected', { claimId: job.claimId, peerId: job.requesterPeerId, transport });

          server.send({
            type: 'fd-transfer-starting',
            to: job.requesterPeerId,
            claimId: job.claimId,
            fileId: job.fileId,
            fileName: entry.name,
            totalBytes: entry.size,
            sha256: entry.sha256,
          });

          await new Promise((r) => setTimeout(r, 60));
          await peerObj.requestFileTransfer([entry.file]);
          emit('offerSent', { claimId: job.claimId, fileId: job.fileId, peerId: job.requesterPeerId });
        } catch (err) {
          state.activeUploads.delete(job.requesterPeerId);
          emit('transferFailed', {
            claimId: job.claimId,
            fileId: job.fileId,
            peerId: job.requesterPeerId,
            reason: err.message || String(err),
          });
          pumpUploadQueue();
        }
      })();
    }
  }

  function enqueueApprovedClaim(claim) {
    if (!state.localFiles.has(claim.fileId)) {
      server.send({
        type: 'fd-claim-decision',
        claimId: claim.claimId,
        approved: false,
        reason: '호스트에서 해당 파일이 비워졌습니다.',
      });
      return;
    }
    server.send({
      type: 'fd-claim-decision',
      claimId: claim.claimId,
      approved: true,
    });
    state.uploadQueue.push({
      claimId: claim.claimId,
      fileId: claim.fileId,
      requesterPeerId: claim.requesterPeerId,
    });
    if (state.activeUploads.size >= MAX_CONCURRENT_UPLOADS || state.activeUploads.has(claim.requesterPeerId)) {
      const pos = state.uploadQueue.length;
      server.send({
        type: 'fd-transfer-queued',
        to: claim.requesterPeerId,
        claimId: claim.claimId,
        fileId: claim.fileId,
        queuePosition: pos,
      });
      emit('transferQueued', { claimId: claim.claimId, fileId: claim.fileId, peerId: claim.requesterPeerId, queuePosition: pos });
    }
    pumpUploadQueue();
  }

  // ---- Upstream & Custom Event Bindings ----
  Events.on('ws-connected', () => {
    state.wsConnected = true;
    emit('wsStatus', { connected: true });
  });

  Events.on('ws-disconnected', () => {
    state.wsConnected = false;
    emit('wsStatus', { connected: false });
  });

  Events.on('ws-config', (e) => {
    state.wsFallback = Boolean(e.detail?.wsFallback);
    emit('wsConfig', { wsFallback: state.wsFallback, rtcConfig: e.detail?.rtcConfig });
  });

  Events.on('display-name', (e) => {
    state.selfPeerId = e.detail.peerId;
    state.selfDisplayName = e.detail.displayName;
    state.ssoUser = e.detail.ssoUser || null;
    emit('identity', {
      peerId: state.selfPeerId,
      displayName: state.selfDisplayName,
      ssoUser: state.ssoUser,
    });
  });

  Events.on('peer-connected', async (e) => {
    const peerId = e.detail.peerId;
    state.connectedPeers.add(peerId);
    const transport = await inspectTransport(peersManager.peers[peerId], state.wsFallback);
    state.peerTransports.set(peerId, transport);
    emit('peerChannelState', { peerId, connected: true, transport });
  });

  Events.on('peer-disconnected', (e) => {
    const peerId = typeof e.detail === 'string' ? e.detail : e.detail?.peerId;
    if (!peerId) return;
    state.connectedPeers.delete(peerId);
    if (state.activeUploads.has(peerId)) {
      const up = state.activeUploads.get(peerId);
      state.activeUploads.delete(peerId);
      emit('transferFailed', {
        claimId: up.claimId,
        fileId: up.fileId,
        peerId,
        reason: '전송 중 상대방과의 P2P 연결이 끊어졌습니다.',
      });
      pumpUploadQueue();
    }
    if (state.authorizedIncoming.has(peerId)) {
      const inc = state.authorizedIncoming.get(peerId);
      state.authorizedIncoming.delete(peerId);
      emit('transferFailed', {
        claimId: inc.claimId,
        fileId: inc.fileId,
        peerId,
        reason: '전송 중 호스트와의 P2P 연결이 끊어졌습니다.',
      });
    }
    emit('peerChannelState', { peerId, connected: false });
  });

  // Receiver side: PairDrop incoming `files-transfer-request` over RTCDataChannel
  Events.on('files-transfer-request', async (e) => {
    const { peerId, request } = e.detail;
    const auth = state.authorizedIncoming.get(peerId);
    if (auth) {
      const peerObj = peersManager.peers[peerId];
      const transport = await inspectTransport(peerObj, state.wsFallback);
      state.peerTransports.set(peerId, transport);
      emit('transportSelected', { claimId: auth.claimId, peerId, transport });
      emit('offerAccepted', {
        claimId: auth.claimId,
        fileId: auth.fileId,
        peerId,
        totalBytes: request.totalSize,
      });
      Events.fire('respond-to-files-transfer-request', { to: peerId, accepted: true });
    } else {
      // Direct unsolicited push (if host pushes directly): ask receiver UI before accepting!
      emit('incomingPushOffer', { peerId, request });
    }
  });

  // Real byte progress on both sender and receiver
  Events.on('fd-peer-progress', (e) => {
    const { peerId, progress } = e.detail;
    const hostUpload = state.activeUploads.get(peerId);
    const recvDownload = state.authorizedIncoming.get(peerId);
    const ctx = hostUpload || recvDownload;
    if (!ctx) return;
    const total = ctx.totalBytes || 0;
    const bytes = Math.round(Math.min(1, Math.max(0, progress)) * total);
    emit('transferProgress', {
      claimId: ctx.claimId,
      fileId: ctx.fileId,
      peerId,
      progress: Math.min(1, Math.max(0, progress)),
      bytesTransferred: bytes,
      totalBytes: total,
    });
  });

  // Receiver side: PairDrop FileDigester completed assembling the File!
  Events.on('files-received', async (e) => {
    const { peerId, files } = e.detail;
    const auth = state.authorizedIncoming.get(peerId);
    state.authorizedIncoming.delete(peerId);
    const receivedFile = files?.[0];
    if (!receivedFile) return;

    const computedSha = await sha256Hex(receivedFile);
    const expectedSha = auth?.sha256 || '';
    const shaMatch = !expectedSha || !computedSha || computedSha === expectedSha;

    if (!shaMatch) {
      server.send({
        type: 'fd-transfer-verified',
        to: peerId,
        claimId: auth?.claimId || '',
        fileId: auth?.fileId || '',
        verified: false,
        sha256: computedSha,
      });
      emit('transferFailed', {
        claimId: auth?.claimId || '',
        fileId: auth?.fileId || '',
        peerId,
        reason: '수신 파일 SHA-256 무결성 검증에 실패했습니다.',
      });
      return;
    }

    const blobUrl = URL.createObjectURL(receivedFile);
    server.send({
      type: 'fd-transfer-verified',
      to: peerId,
      claimId: auth?.claimId || '',
      fileId: auth?.fileId || '',
      verified: true,
      sha256: computedSha,
      bytesReceived: receivedFile.size,
    });

    emit('transferCompleted', {
      role: 'receiver',
      claimId: auth?.claimId || '',
      fileId: auth?.fileId || '',
      peerId,
      fileName: receivedFile.name,
      fileSize: receivedFile.size,
      sha256: computedSha,
      sha256Verified: Boolean(expectedSha && computedSha === expectedSha),
      blobUrl,
      transport: state.peerTransports.get(peerId) || { mode: 'webrtc-p2p' },
    });
  });

  // ---- Share Room Signaling Events ----
  const handleRoomSync = (room, extra = {}) => {
    state.room = room;
    state.isHost = room.hostPeerId === state.selfPeerId;
    emit('roomUpdated', { room, isHost: state.isHost, ...extra });
  };

  Events.on('fd-room-created', (e) => handleRoomSync(e.detail.room, { created: true }));
  Events.on('fd-room-joined', (e) =>
    handleRoomSync(e.detail.room, {
      joined: true,
      hostReconnectedNeedsReselect: Boolean(e.detail.hostReconnectedNeedsReselect),
    })
  );
  Events.on('fd-room-updated', (e) => handleRoomSync(e.detail.room));

  Events.on('fd-manifest-updated', (e) => {
    if (state.room) {
      state.room = { ...state.room, files: e.detail.files || [] };
      emit('manifestUpdated', { files: state.room.files });
    }
  });

  Events.on('fd-claim-ack', (e) => {
    emit('claimSent', e.detail.claim);
  });

  Events.on('fd-claim-requested', (e) => {
    const { claim, autoApprove } = e.detail;
    emit('claimRequested', { claim, autoApprove });
    if (autoApprove) {
      enqueueApprovedClaim(claim);
    }
  });

  Events.on('fd-claim-decision', (e) => {
    const d = e.detail;
    if (!d.approved) {
      emit('claimRejected', {
        claimId: d.claimId,
        fileId: d.fileId,
        fileName: d.fileName,
        reason: d.reason || '호스트가 전송 요청을 거절했습니다.',
      });
    } else {
      emit('claimApproved', d);
    }
  });

  Events.on('fd-transfer-queued', (e) => {
    emit('transferQueued', e.detail);
  });

  Events.on('fd-transfer-starting', (e) => {
    const d = e.detail;
    state.authorizedIncoming.set(d.fromPeerId, {
      claimId: d.claimId,
      fileId: d.fileId,
      fileName: d.fileName,
      totalBytes: d.totalBytes,
      sha256: d.sha256 || '',
    });
    emit('transferStarting', d);
  });

  Events.on('fd-transfer-verified', (e) => {
    const d = e.detail;
    const up = state.activeUploads.get(d.fromPeerId);
    state.activeUploads.delete(d.fromPeerId);
    if (d.verified) {
      emit('transferCompleted', {
        role: 'sender',
        claimId: d.claimId,
        fileId: d.fileId,
        peerId: d.fromPeerId,
        fileName: up?.file?.name || '',
        fileSize: d.bytesReceived || up?.totalBytes || 0,
        sha256: d.sha256 || up?.sha256 || '',
        sha256Verified: Boolean(d.sha256),
        transport: state.peerTransports.get(d.fromPeerId) || { mode: 'webrtc-p2p' },
      });
    } else {
      emit('transferFailed', {
        claimId: d.claimId,
        fileId: d.fileId,
        peerId: d.fromPeerId,
        reason: '수신자 측 SHA-256 해시가 일치하지 않습니다.',
      });
    }
    pumpUploadQueue();
  });

  Events.on('fd-host-reconnecting', (e) => {
    emit('hostReconnecting', e.detail);
  });

  Events.on('fd-room-closed', (e) => {
    state.room = null;
    state.isHost = false;
    state.localFiles.clear();
    state.uploadQueue = [];
    for (const [peerId, up] of state.activeUploads.entries()) {
      emit('transferFailed', {
        claimId: up.claimId,
        fileId: up.fileId,
        peerId,
        reason: '공유방이 종료되어 진행 중인 전송이 중단되었습니다.',
      });
    }
    for (const [peerId, inc] of state.authorizedIncoming.entries()) {
      emit('transferFailed', {
        claimId: inc.claimId,
        fileId: inc.fileId,
        peerId,
        reason: '호스트 공유방이 종료되어 수신이 중단되었습니다.',
      });
    }
    state.activeUploads.clear();
    state.authorizedIncoming.clear();
    emit('roomClosed', e.detail);
  });

  Events.on('fd-error', (e) => {
    emit('engineError', e.detail);
  });

  // Expose clean controller API to same-origin TransferUIAdapter
  window.__floatingDropEngine = {
    subscribe(fn) {
      listeners.add(fn);
      // Immediately replay current connection/identity snapshot
      fn('snapshot', {
        wsConnected: state.wsConnected,
        peerId: state.selfPeerId,
        displayName: state.selfDisplayName,
        ssoUser: state.ssoUser,
        wsFallback: state.wsFallback,
        room: state.room,
        isHost: state.isHost,
      });
      return () => listeners.delete(fn);
    },
    createRoom() {
      server.send({ type: 'fd-create-room' });
    },
    joinRoom({ roomToken, joinCode }) {
      server.send({ type: 'fd-join-room', roomToken, joinCode });
    },
    leaveRoom() {
      server.send({ type: 'fd-leave-room' });
      state.room = null;
      state.isHost = false;
      state.localFiles.clear();
    },
    closeRoom() {
      server.send({ type: 'fd-close-room' });
    },
    setAutoApprove(autoApprove) {
      server.send({ type: 'fd-set-auto-approve', autoApprove: Boolean(autoApprove) });
    },
    async addHostFiles(fileList) {
      const incoming = Array.from(fileList || []);
      const rejectedOversize = [];
      let addedCount = 0;

      // Also purge any stale invalid entries if present so state.localFiles is always clean
      for (const [fid, entry] of state.localFiles.entries()) {
        if (!entry || entry.size > MAX_FILE_BYTES || entry.size < 0) {
          state.localFiles.delete(fid);
        }
      }

      for (const file of incoming) {
        if (!file) continue;
        if (file.size > MAX_FILE_BYTES || file.size < 0) {
          rejectedOversize.push(file.name);
          continue;
        }
        if (state.localFiles.size >= MAX_FILES_PER_ROOM) break;
        const fileId = 'f_' + Math.random().toString(36).slice(2, 10) + '_' + Date.now().toString(36);
        const sha256 = await sha256Hex(file);
        state.localFiles.set(fileId, {
          fileId,
          file,
          name: file.name,
          size: file.size,
          mime: file.type || 'application/octet-stream',
          sha256,
        });
        addedCount += 1;
      }

      if (addedCount > 0) {
        this.syncManifest();
      }
      if (rejectedOversize.length > 0) {
        const preview = rejectedOversize.slice(0, 2).join(', ') + (rejectedOversize.length > 2 ? ` 외 ${rejectedOversize.length - 2}개` : '');
        emit('engineError', {
          code: 'FILE_TOO_LARGE',
          message: `허용 용량 한도(100MB)를 초과한 파일은 제외되었습니다: ${preview}`,
        });
      }
    },
    removeHostFile(fileId) {
      state.localFiles.delete(fileId);
      this.syncManifest();
    },
    clearHostFiles() {
      state.localFiles.clear();
      this.syncManifest();
    },
    syncManifest() {
      const manifest = Array.from(state.localFiles.values()).map(({ fileId, name, size, mime, sha256 }) => ({
        fileId,
        name,
        size,
        mime,
        sha256,
      }));
      server.send({ type: 'fd-publish-manifest', files: manifest });
    },
    requestFileClaim(fileId) {
      server.send({ type: 'fd-claim-request', fileId });
    },
    respondToClaim(claim, approved) {
      if (approved) {
        enqueueApprovedClaim(claim);
      } else {
        server.send({
          type: 'fd-claim-decision',
          claimId: claim.claimId,
          approved: false,
          reason: '호스트가 요청을 거절했습니다.',
        });
      }
    },
    getDebugState() {
      return {
        wsConnected: state.wsConnected,
        selfPeerId: state.selfPeerId,
        wsFallback: state.wsFallback,
        roomId: state.room?.roomId || null,
        connectedPeers: Array.from(state.connectedPeers),
        transports: Object.fromEntries(state.peerTransports.entries()),
        activeUploads: state.activeUploads.size,
        queuedUploads: state.uploadQueue.length,
      };
    },
  };

  if (window.parent && window.parent !== window) {
    window.parent.postMessage({ type: 'pairdrop-engine:ready' }, window.location.origin);
  }
})();
