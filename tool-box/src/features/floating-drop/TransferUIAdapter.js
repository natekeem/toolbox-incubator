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
