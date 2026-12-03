/**
 * TransferUIAdapter — Clean MIT/Proprietary-safe adapter between Tool Box React UI
 * and the standalone GPL-3.0 PairDrop engine frame (`/pairdrop/engine.html`).
 *
 * No GPL-3.0 code is bundled into `tool-box`; all WebRTC/WebSocket signaling runs inside
 * the isolated `/pairdrop/engine.html` service boundary.
 */
export class TransferUIAdapter {
  constructor(iframeEl, onEvent) {
    this.iframeEl = iframeEl;
    this.onEvent = onEvent;
    this._unsubscribe = null;
  }

  attach() {
    const engine = this.iframeEl?.contentWindow?.__floatingDropEngine;
    if (!engine) return false;
    if (this._unsubscribe) this._unsubscribe();
    this._unsubscribe = engine.subscribe((event, payload) => {
      this.onEvent(event, payload);
    });
    return true;
  }

  detach() {
    if (this._unsubscribe) {
      this._unsubscribe();
      this._unsubscribe = null;
    }
  }

  get engine() {
    return this.iframeEl?.contentWindow?.__floatingDropEngine || null;
  }

  createRoom() {
    this.engine?.createRoom();
  }

  joinRoom(params) {
    this.engine?.joinRoom(params);
  }

  leaveRoom() {
    this.engine?.leaveRoom();
  }

  closeRoom() {
    this.engine?.closeRoom();
  }

  setAutoApprove(flag) {
    this.engine?.setAutoApprove(flag);
  }

  addHostFiles(files) {
    return this.engine?.addHostFiles(files);
  }

  removeHostFile(fileId) {
    this.engine?.removeHostFile(fileId);
  }

  clearHostFiles() {
    this.engine?.clearHostFiles();
  }

  requestFileClaim(fileId) {
    this.engine?.requestFileClaim(fileId);
  }

  respondToClaim(claim, approved) {
    this.engine?.respondToClaim(claim, approved);
  }
}

export function formatBytes(n) {
  const bytes = Number(n || 0);
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1073741824) return `${(bytes / 1048576).toFixed(2)} MB`;
  return `${(bytes / 1073741824).toFixed(2)} GB`;
}

export function transportLabel(transport) {
  if (!transport) return 'P2P 연결 대기';
  if (transport.mode === 'webrtc-p2p') {
    return (
      `WebRTC P2P 직송 (${transport.candidateType || 'host'})` +
      (transport.rttMs !== null && transport.rttMs !== undefined ? ` · ${transport.rttMs}ms` : '')
    );
  }
  if (transport.mode === 'webrtc-turn') {
    return `WebRTC TURN 중계 (${transport.candidateType || 'relay'})`;
  }
  if (transport.mode === 'ws-relay') {
    return '⚠️ WebSocket 서버 중계 모드';
  }
  return transport.mode;
}
