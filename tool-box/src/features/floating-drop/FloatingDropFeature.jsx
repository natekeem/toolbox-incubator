import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { TransferUIAdapter } from './TransferUIAdapter';
import './FloatingDrop.css';

const ORB_SLOTS = [
  [0.08, 0.16],
  [0.52, 0.06],
  [0.34, 0.38],
  [0.72, 0.44],
  [0.14, 0.68],
  [0.54, 0.74],
  [0.80, 0.14],
  [0.04, 0.44],
];

function formatBytes(n) {
  const bytes = Number(n || 0);
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1048576).toFixed(2)} MB`;
}

function fileEmoji(name = '') {
  const ext = name.split('.').pop().toLowerCase();
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg'].includes(ext)) return '🖼️';
  if (ext === 'pdf') return '📕';
  if (['mp4', 'mov', 'webm'].includes(ext)) return '🎞️';
  if (['zip', '7z', 'rar', 'gz'].includes(ext)) return '🗜️';
  if (['xls', 'xlsx', 'csv'].includes(ext)) return '📊';
  if (['doc', 'docx', 'txt', 'md'].includes(ext)) return '📄';
  return '📦';
}

function transportLabel(transport) {
  if (!transport) return 'P2P 연결 대기';
  if (transport.mode === 'webrtc-p2p') {
    return `WebRTC P2P 직접 연결 (${transport.candidateType || 'host'})` +
      (transport.rttMs !== null && transport.rttMs !== undefined ? ` · ${transport.rttMs}ms` : '');
  }
  if (transport.mode === 'webrtc-turn') {
    return `WebRTC TURN 중계 (${transport.candidateType || 'relay'})`;
  }
  if (transport.mode === 'ws-relay') {
    return '⚠️ WebSocket 서버 중계 모드 (데이터가 시그널링 서버를 경유함)';
  }
  return transport.mode;
}

export default function FloatingDropFeature() {
  const [searchParams, setSearchParams] = useSearchParams();
  const roomTokenFromUrl = searchParams.get('room') || '';

  const engineFrameRef = useRef(null);
  const adapterRef = useRef(null);
  const fileInputRef = useRef(null);
  const orbRefs = useRef({});
  const peerRefs = useRef({});
  const autoJoinedRef = useRef('');

  const [engineReady, setEngineReady] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [wsFallbackActive, setWsFallbackActive] = useState(false);
  const [selfInfo, setSelfInfo] = useState({ peerId: '', displayName: '' });

  const [room, setRoom] = useState(null);
  const [isHost, setIsHost] = useState(false);
  const [joinCodeInput, setJoinCodeInput] = useState('');
  const [bannerError, setBannerError] = useState('');
  const [bannerInfo, setBannerInfo] = useState('');
  const [hostReconnectingMsg, setHostReconnectingMsg] = useState('');
  const [dragging, setDragging] = useState(false);

  // Host pending approval requests: [{ claim, receivedAt }]
  const [pendingClaims, setPendingClaims] = useState([]);
  // Transfer tracking by claimId: { claimId, fileId, fileName, peerId, status, percent, bytesTransferred, totalBytes, transport, sha256, sha256Verified, blobUrl, error }
  const [transfers, setTransfers] = useState({});
  // Completed downloads persisted in receiver UI even if host later closes room!
  const [completedDownloads, setCompletedDownloads] = useState([]);
  // Peer channel status: peerId -> { connected, transport }
  const [peerChannels, setPeerChannels] = useState({});

  const prefersReducedMotion = useMemo(
    () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches,
    []
  );

  // Trigger real flight animation ONLY when actual transfer begins (`offerSent` / `offerAccepted`)
  const triggerOrbFlight = useCallback(
    (fileId, targetKey, emoji = '📦') => {
      if (prefersReducedMotion) return;
      const sourceEl = orbRefs.current[fileId];
      const targetEl = peerRefs.current[targetKey] || peerRefs.current.self;
      if (!sourceEl || !targetEl || !sourceEl.animate) return;
      const start = sourceEl.getBoundingClientRect();
      const end = targetEl.getBoundingClientRect();
      const token = document.createElement('div');
      token.className = 'fd-flight-token';
      token.textContent = emoji;
      token.style.left = `${start.left + start.width / 2 - 29}px`;
      token.style.top = `${start.top + start.height / 2 - 27}px`;
      document.body.appendChild(token);
      const dx = end.left + end.width / 2 - (start.left + start.width / 2);
      const dy = end.top + end.height / 2 - (start.top + start.height / 2);
      token
        .animate(
          [
            { transform: 'translate(0, 0) scale(0.85)', opacity: 1 },
            { transform: `translate(${dx * 0.5}px, ${dy * 0.5 - 26}px) scale(1.12)`, opacity: 1 },
            { transform: `translate(${dx}px, ${dy}px) scale(0.55)`, opacity: 0.25 },
          ],
          { duration: 1100, easing: 'ease-in-out' }
        )
        .finished.then(() => token.remove(), () => token.remove());
      setTimeout(() => token.remove(), 1300);
    },
    [prefersReducedMotion]
  );

  const upsertTransfer = useCallback((claimId, patch) => {
    if (!claimId) return;
    setTransfers((prev) => ({
      ...prev,
      [claimId]: {
        ...(prev[claimId] || { claimId, percent: 0, bytesTransferred: 0, totalBytes: 0 }),
        ...patch,
      },
    }));
  }, []);

  const handleEngineEvent = useCallback(
    (event, payload) => {
      switch (event) {
        case 'snapshot':
          setWsConnected(Boolean(payload.wsConnected));
          setWsFallbackActive(Boolean(payload.wsFallback));
          if (payload.peerId) {
            setSelfInfo({ peerId: payload.peerId, displayName: payload.displayName });
          }
          if (payload.room) {
            setRoom(payload.room);
            setIsHost(Boolean(payload.isHost));
          }
          break;
        case 'wsStatus':
          setWsConnected(Boolean(payload.connected));
          break;
        case 'wsConfig':
          setWsFallbackActive(Boolean(payload.wsFallback));
          break;
        case 'identity':
          setSelfInfo({ peerId: payload.peerId, displayName: payload.displayName });
          break;
        case 'peerChannelState':
          setPeerChannels((prev) => ({
            ...prev,
            [payload.peerId]: { connected: payload.connected, transport: payload.transport || prev[payload.peerId]?.transport },
          }));
          break;
        case 'roomUpdated':
          setBannerError('');
          setHostReconnectingMsg('');
          setRoom(payload.room);
          setIsHost(Boolean(payload.isHost));
          if (payload.hostReconnectedNeedsReselect) {
            setBannerInfo('호스트 세션이 복구되었습니다. 브라우저 새로고침 후에는 보안을 위해 공유할 로컬 파일을 다시 선택해 주세요.');
          }
          break;
        case 'manifestUpdated':
          setRoom((prev) => (prev ? { ...prev, files: payload.files || [] } : prev));
          break;
        case 'claimSent':
          upsertTransfer(payload.claimId, {
            fileId: payload.fileId,
            fileName: payload.fileName,
            totalBytes: payload.fileSize,
            status: 'awaiting-approval',
            percent: 0,
          });
          setBannerInfo(`'${payload.fileName}' 가져가기 요청을 호스트에게 전송했습니다. 호스트 승인을 기다립니다.`);
          break;
        case 'claimRequested':
          if (!payload.autoApprove) {
            setPendingClaims((prev) => [...prev, payload.claim]);
          } else {
            upsertTransfer(payload.claim.claimId, {
              fileId: payload.claim.fileId,
              fileName: payload.claim.fileName,
              peerId: payload.claim.requesterPeerId,
              totalBytes: payload.claim.fileSize,
              status: 'approved',
            });
          }
          break;
        case 'claimApproved':
          upsertTransfer(payload.claimId, {
            fileId: payload.fileId,
            fileName: payload.fileName,
            peerId: payload.hostPeerId,
            status: 'approved',
          });
          setBannerInfo(`호스트가 '${payload.fileName}' 전송을 승인했습니다. WebRTC P2P 채널 연결 중…`);
          break;
        case 'claimRejected':
          upsertTransfer(payload.claimId, {
            fileId: payload.fileId,
            fileName: payload.fileName,
            status: 'rejected',
            error: payload.reason,
          });
          setBannerError(payload.reason);
          break;
        case 'transferQueued':
          upsertTransfer(payload.claimId, {
            fileId: payload.fileId,
            status: 'queued',
            queuePosition: payload.queuePosition,
          });
          break;
        case 'transferConnecting':
          upsertTransfer(payload.claimId, {
            fileId: payload.fileId,
            fileName: payload.fileName,
            peerId: payload.peerId,
            totalBytes: payload.totalBytes,
            status: 'connecting',
          });
          break;
        case 'transportSelected':
          upsertTransfer(payload.claimId, {
            transport: payload.transport,
          });
          break;
        case 'offerSent':
          upsertTransfer(payload.claimId, { status: 'transferring' });
          triggerOrbFlight(payload.fileId, payload.peerId, '📤');
          break;
        case 'offerAccepted':
          upsertTransfer(payload.claimId, {
            fileId: payload.fileId,
            peerId: payload.peerId,
            totalBytes: payload.totalBytes,
            status: 'transferring',
          });
          triggerOrbFlight(payload.fileId, 'self', '📥');
          break;
        case 'transferProgress':
          upsertTransfer(payload.claimId, {
            status: 'transferring',
            percent: Math.round((payload.progress || 0) * 100),
            bytesTransferred: payload.bytesTransferred,
            totalBytes: payload.totalBytes,
          });
          break;
        case 'transferCompleted':
          upsertTransfer(payload.claimId, {
            status: 'completed',
            percent: 100,
            bytesTransferred: payload.fileSize,
            totalBytes: payload.fileSize,
            sha256: payload.sha256,
            sha256Verified: payload.sha256Verified,
            transport: payload.transport,
            blobUrl: payload.blobUrl || '',
          });
          if (payload.role === 'receiver' && payload.blobUrl) {
            setCompletedDownloads((prev) => [
              {
                claimId: payload.claimId,
                fileName: payload.fileName,
                fileSize: payload.fileSize,
                sha256: payload.sha256,
                sha256Verified: payload.sha256Verified,
                blobUrl: payload.blobUrl,
                completedAt: new Date().toLocaleTimeString(),
              },
              ...prev,
            ]);
            // Trigger native browser file download cleanly
            const a = document.createElement('a');
            a.href = payload.blobUrl;
            a.download = payload.fileName;
            a.click();
          }
          setBannerInfo(
            `✓ '${payload.fileName}' 전송 완료 (${formatBytes(payload.fileSize)}${
              payload.sha256Verified ? ' · SHA-256 일치 검증됨' : ''
            })`
          );
          break;
        case 'transferFailed':
          upsertTransfer(payload.claimId, {
            status: 'failed',
            error: payload.reason,
          });
          setBannerError(`전송 중단/실패: ${payload.reason}`);
          break;
        case 'hostReconnecting':
          setHostReconnectingMsg(payload.message);
          break;
        case 'roomClosed':
          setRoom(null);
          setIsHost(false);
          setPendingClaims([]);
          setHostReconnectingMsg('');
          if (searchParams.get('room')) {
            searchParams.delete('room');
            setSearchParams(searchParams, { replace: true });
          }
          setBannerInfo(
            payload.reason === 'host-disconnected'
              ? '호스트 연결이 종료되어 임시 공유방과 게시 파일 목록이 자동 폐기되었습니다. (이미 다운로드 완료한 파일은 유지됩니다.)'
              : '공유방이 종료되어 파일 목록이 폐기되었습니다. (이미 다운로드 완료한 파일은 기기에 유지됩니다.)'
          );
          break;
        case 'engineError':
          setBannerError(payload.message || '요청 처리 중 오류가 발생했습니다.');
          break;
        default:
          break;
      }
    },
    [searchParams, setSearchParams, triggerOrbFlight, upsertTransfer]
  );

  const bindAdapter = useCallback(() => {
    if (!engineFrameRef.current) return;
    if (!adapterRef.current) {
      adapterRef.current = new TransferUIAdapter(engineFrameRef.current, handleEngineEvent);
    } else {
      adapterRef.current.onEvent = handleEngineEvent;
    }
    if (adapterRef.current.attach()) {
      setEngineReady(true);
    }
  }, [handleEngineEvent]);

  useEffect(() => {
    const onMsg = (ev) => {
      if (ev.origin === window.location.origin && ev.data?.type === 'pairdrop-engine:ready') {
        bindAdapter();
      }
    };
    window.addEventListener('message', onMsg);
    return () => {
      window.removeEventListener('message', onMsg);
      adapterRef.current?.detach();
    };
  }, [bindAdapter]);

  // Auto-join room when arriving via invite URL `/tools/floating-drop?room=<roomToken>`
  useEffect(() => {
    if (!engineReady || !wsConnected || !roomTokenFromUrl || room) return;
    if (autoJoinedRef.current === roomTokenFromUrl) return;
    autoJoinedRef.current = roomTokenFromUrl;
    adapterRef.current?.joinRoom({ roomToken: roomTokenFromUrl });
  }, [engineReady, wsConnected, roomTokenFromUrl, room]);

  const otherMembers = useMemo(
    () => (room?.members || []).filter((m) => m.peerId !== selfInfo.peerId),
    [room, selfInfo.peerId]
  );

  const activeTransferList = useMemo(
    () => Object.values(transfers).reverse(),
    [transfers]
  );

  const fileStatusMap = useMemo(() => {
    const map = {};
    for (const t of Object.values(transfers)) {
      if (t.fileId) map[t.fileId] = t;
    }
    return map;
  }, [transfers]);

  const inviteUrl = room
    ? `${window.location.origin}/tools/floating-drop?room=${encodeURIComponent(room.roomToken)}`
    : '';

  const handleJoinByCode = (e) => {
    e.preventDefault();
    setBannerError('');
    const raw = joinCodeInput.trim();
    if (!raw) return;
    // Accept either full invite URL, 32-char roomToken, or 8-char XXXX-XXXX code
    if (raw.includes('room=')) {
      const token = new URL(raw, window.location.origin).searchParams.get('room');
      adapterRef.current?.joinRoom({ roomToken: token });
    } else if (raw.length >= 20) {
      adapterRef.current?.joinRoom({ roomToken: raw });
    } else {
      adapterRef.current?.joinRoom({ joinCode: raw });
    }
  };

  const handleOrbAction = (fileMeta) => {
    if (isHost) return;
    const cur = fileStatusMap[fileMeta.fileId];
    if (cur && ['awaiting-approval', 'approved', 'queued', 'connecting', 'transferring'].includes(cur.status)) {
      return;
    }
    setBannerError('');
    adapterRef.current?.requestFileClaim(fileMeta.fileId);
  };

  const handleDecision = (claim, approved) => {
    setPendingClaims((prev) => prev.filter((c) => c.claimId !== claim.claimId));
    if (approved) {
      upsertTransfer(claim.claimId, {
        fileId: claim.fileId,
        fileName: claim.fileName,
        peerId: claim.requesterPeerId,
        totalBytes: claim.fileSize,
        status: 'approved',
      });
    }
    adapterRef.current?.respondToClaim(claim, approved);
  };

  const addSampleFiles = async () => {
    const samples = [
      new File(['사내 아키텍처 검토 샘플 문서 본문 (P2P 테스트용)\n'.repeat(120)], '사내_아키텍처_검토안.txt', { type: 'text/plain' }),
      new File(['id,name,dept\n1001,김민수,플랫폼보안팀\n1002,이서연,데이터인텔리전스팀\n'], '참석자_명단_샘플.csv', { type: 'text/csv' }),
    ];
    await adapterRef.current?.addHostFiles(samples);
  };

  return (
    <div className="fd-shell">
      {/* Isolated GPL-3.0 PairDrop v1.11.3 WebRTC/Signaling runtime frame */}
      <iframe
        ref={engineFrameRef}
        title="PairDrop Signaling & WebRTC Engine"
        src="/pairdrop/engine.html"
        style={{ width: 0, height: 0, border: 0, position: 'absolute', visibility: 'hidden' }}
        onLoad={bindAdapter}
      />

      {wsFallbackActive && (
        <div className="tb-alert warn" role="alert">
          ⚠️ <strong>WebSocket 중계 모드 활성화됨 (`WS_FALLBACK=true`):</strong> P2P 연결 불가 시 파일 바이트가 중계 서버 메모리를 통과할 수 있습니다. 민감/대용량 자료 전송 시 회사 보안 정책을 반드시 확인하세요.
        </div>
      )}

      {hostReconnectingMsg && (
        <div className="tb-alert warn" role="alert">
          ⏳ {hostReconnectingMsg}
        </div>
      )}

      {bannerError && (
        <div className="tb-alert error" role="alert">
          {bannerError}
        </div>
      )}

      {bannerInfo && (
        <div className="tb-alert ok" role="status">
          {bannerInfo}
        </div>
      )}

      {/* Lobby View when not inside a private room */}
      {!room ? (
        <>
          <div className="tb-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
              <div>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 6 }}>
                  <span className="tb-badge ok">WebRTC P2P 직접 전송 기본</span>
                  <span className="tb-badge">서버 파일 저장 0 · 전사 자동 노출 차단됨</span>
                  <span className={`tb-badge ${wsConnected ? 'ok' : 'warn'}`}>
                    {wsConnected ? `🟢 시그널링 연결됨 (${selfInfo.displayName})` : '⏳ 시그널링 연결 중…'}
                  </span>
                </div>
                <h1 style={{ margin: '4px 0', fontSize: 24 }}>Floating Drop — 사내 비공개 파일 공유 공간</h1>
                <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
                  호스트가 로컬 파일을 띄워 놓으면 초대된 동료만 들어와 원하는 파일 버블을 클릭해 <strong>가져가기 요청 → 호스트 승인 → WebRTC P2P 직접 전송</strong>으로 받습니다. 호스트가 탭을 닫거나 공유를 종료하면 방은 즉시 폐기됩니다.
                </p>
              </div>
            </div>
          </div>

          <div className="fd-lobby-grid">
            <section className="tb-card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <span className="tb-badge">호스트 (파일 공유자)</span>
              <h2 style={{ margin: 0, fontSize: 19 }}>🪐 새 임시 공유방 만들기</h2>
              <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: 13 }}>
                192-bit 보안 초대 링크와 일회성 8자리 입장 코드를 발급합니다. 선택한 파일은 브라우저 메모리에만 유지되며 서버 디스크/DB에 업로드되지 않습니다.
              </p>
              <button
                type="button"
                className="tb-btn tb-btn-primary"
                style={{ marginTop: 'auto', padding: '12px 16px' }}
                disabled={!wsConnected}
                onClick={() => {
                  setBannerError('');
                  adapterRef.current?.createRoom();
                }}
              >
                방 만들기 (초대 코드 생성) →
              </button>
            </section>

            <section className="tb-card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <span className="tb-badge">참여자 (파일 받는 동료)</span>
              <h2 style={{ margin: 0, fontSize: 19 }}>🔑 초대 코드 또는 링크로 입장</h2>
              <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: 13 }}>
                동료에게 전달받은 입장 코드(예: <code>K7MP-4X9Q</code>) 또는 초대 토큰/링크를 입력하세요. 사내 SSO 인증된 계정만 입장할 수 있습니다.
              </p>
              <form onSubmit={handleJoinByCode} style={{ display: 'flex', gap: 8, marginTop: 'auto' }}>
                <input
                  aria-label="공유방 입장 코드 입력"
                  value={joinCodeInput}
                  onChange={(e) => setJoinCodeInput(e.target.value)}
                  placeholder="입장 코드 (예: ABCD-1234) 또는 초대 링크"
                  style={{
                    flex: 1,
                    padding: '10px 12px',
                    borderRadius: 8,
                    border: '1px solid var(--border-color)',
                    background: 'var(--background-color)',
                    color: 'var(--text-color)',
                  }}
                />
                <button type="submit" className="tb-btn tb-btn-primary" disabled={!wsConnected || !joinCodeInput.trim()}>
                  코드로 입장
                </button>
              </form>
            </section>
          </div>
        </>
      ) : (
        /* Active Share Room View */
        <>
          <section className="fd-toolbar" aria-label="공유방 제어 및 초대 정보">
            <div>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                <span className="tb-badge ok">{isHost ? '방장 (호스트)' : '참여자'}</span>
                <strong>입장 코드: <code style={{ fontSize: 15 }}>{room.joinCode}</code></strong>
                <button
                  type="button"
                  className="tb-btn"
                  style={{ padding: '4px 9px', fontSize: 12 }}
                  onClick={() => {
                    navigator.clipboard?.writeText(inviteUrl);
                    setBannerInfo('보안 초대 URL이 클립보드에 복사되었습니다.');
                  }}
                >
                  🔗 초대 URL 복사
                </button>
                <span className="tb-badge">
                  참여자 {room.members?.length || 1}명 · 파일 {room.files?.length || 0}개
                </span>
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 5 }}>
                {isHost
                  ? '전송할 파일을 선택하세요 (서버 업로드 없음). 동료가 파일 버블을 클릭하면 승인 요청이 도착합니다.'
                  : `호스트(${room.hostUser?.name || '동료'})가 공유한 파일 버블을 클릭하면 가져가기를 요청합니다.`}
              </div>
            </div>

            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              {isHost && (
                <>
                  <label
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 6,
                      fontSize: 12,
                      padding: '7px 10px',
                      borderRadius: 8,
                      border: '1px solid var(--border-color)',
                      cursor: 'pointer',
                    }}
                    title="기본값 OFF. 켜면 이 초대방에 들어온 인증된 동료의 가져가기 요청을 즉시 승인합니다."
                  >
                    <input
                      type="checkbox"
                      checked={Boolean(room.autoApprove)}
                      onChange={(e) => adapterRef.current?.setAutoApprove(e.target.checked)}
                    />
                    <span>방 참여자 자동 승인</span>
                  </label>
                  <input
                    ref={fileInputRef}
                    type="file"
                    multiple
                    hidden
                    onChange={(e) => {
                      if (e.target.files?.length) adapterRef.current?.addHostFiles(e.target.files);
                      e.target.value = '';
                    }}
                  />
                  <button type="button" className="tb-btn" onClick={addSampleFiles}>
                    샘플 파일
                  </button>
                  <button
                    type="button"
                    className="tb-btn"
                    disabled={!room.files?.length}
                    onClick={() => adapterRef.current?.clearHostFiles()}
                  >
                    목록 비우기
                  </button>
                  <button
                    type="button"
                    className="tb-btn tb-btn-primary"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    ＋ 전송할 파일 선택
                  </button>
                  <button
                    type="button"
                    className="tb-btn tb-btn-danger"
                    onClick={() => adapterRef.current?.closeRoom()}
                  >
                    공유 종료 (방 닫기)
                  </button>
                </>
              )}

              {!isHost && (
                <button
                  type="button"
                  className="tb-btn"
                  onClick={() => {
                    adapterRef.current?.leaveRoom();
                    setRoom(null);
                    if (searchParams.get('room')) {
                      searchParams.delete('room');
                      setSearchParams(searchParams, { replace: true });
                    }
                  }}
                >
                  방 나가기
                </button>
              )}
            </div>
          </section>

          {/* Host Approval Banner Queue */}
          {isHost && pendingClaims.length > 0 && (
            <div className="tb-card" style={{ marginTop: 14, borderColor: 'var(--primary-color)' }} role="region" aria-label="전송 승인 대기 요청">
              <h2 style={{ margin: '0 0 10px', fontSize: 15 }}>
                🔔 수신 승인 요청 ({pendingClaims.length}건) — 승인 전에는 파일 바이트가 전송되지 않습니다
              </h2>
              <div style={{ display: 'grid', gap: 8 }}>
                {pendingClaims.map((claim) => (
                  <div
                    key={claim.claimId}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: 10,
                      flexWrap: 'wrap',
                      padding: '10px 12px',
                      borderRadius: 10,
                      background: 'var(--card-elevated)',
                      border: '1px solid var(--border-color)',
                    }}
                  >
                    <div>
                      <strong>{claim.requesterName}</strong>님이{' '}
                      <strong>{claim.fileName}</strong> ({formatBytes(claim.fileSize)}) 가져가기를 요청했습니다.
                    </div>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        type="button"
                        className="tb-btn tb-btn-primary"
                        onClick={() => handleDecision(claim, true)}
                      >
                        ✓ 전송 승인
                      </button>
                      <button
                        type="button"
                        className="tb-btn tb-btn-danger"
                        onClick={() => handleDecision(claim, false)}
                      >
                        거절
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Floating Files Space Canvas */}
          <section
            className={`fd-space ${dragging ? 'dragging' : ''}`}
            aria-label="떠다니는 파일 공유 공간"
            onDragEnter={(e) => {
              if (!isHost) return;
              e.preventDefault();
              setDragging(true);
            }}
            onDragOver={(e) => {
              if (!isHost) return;
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false);
            }}
            onDrop={(e) => {
              if (!isHost) return;
              e.preventDefault();
              setDragging(false);
              if (e.dataTransfer?.files?.length) {
                adapterRef.current?.addHostFiles(e.dataTransfer.files);
              }
            }}
          >
            <div className="fd-stage-label">
              <span>FLOATING FILE SPACE · {wsFallbackActive ? 'P2P 우선 + WS 중계 허용' : 'WebRTC P2P 전용 (WS_FALLBACK OFF)'}</span>
            </div>
            <div className="fd-center-ring" />

            {(!room.files || room.files.length === 0) && (
              <div className="fd-drop-hint">
                <strong style={{ display: 'block', fontSize: 18, marginBottom: 6 }}>
                  {isHost ? '전송할 파일을 여기로 끌어다 놓거나 선택하세요' : '호스트가 아직 파일을 띄우지 않았습니다'}
                </strong>
                <span style={{ fontSize: 13 }}>
                  {isHost
                    ? '선택한 파일은 서버에 저장되지 않고, 동료가 가져가기를 요청해 승인될 때만 P2P로 직접 전송됩니다.'
                    : '호스트가 파일을 선택하면 이 공간에 파일 버블이 실시간으로 나타납니다.'}
                </span>
              </div>
            )}

            <div className="fd-float-area">
              {(room.files || []).slice(0, 8).map((f, idx) => {
                const st = fileStatusMap[f.fileId];
                const emoji = fileEmoji(f.name);
                return (
                  <div
                    key={f.fileId}
                    ref={(el) => {
                      if (el) orbRefs.current[f.fileId] = el;
                    }}
                    className={`fd-orb ${!isHost ? 'interactive' : ''} ${
                      st?.status === 'transferring' ? 'transferring' : st?.status === 'completed' ? 'completed' : ''
                    }`}
                    style={{
                      left: `${Math.round(ORB_SLOTS[idx][0] * 78)}%`,
                      top: `${Math.round(ORB_SLOTS[idx][1] * 76)}%`,
                    }}
                    role={!isHost ? 'button' : undefined}
                    tabIndex={!isHost ? 0 : undefined}
                    aria-label={!isHost ? `${f.name} (${formatBytes(f.size)}) 가져가기 요청` : f.name}
                    onClick={(e) => {
                      if (e.target.closest('.fd-orb-remove')) return;
                      handleOrbAction(f);
                    }}
                    onKeyDown={(e) => {
                      if (!isHost && (e.key === 'Enter' || e.key === ' ')) {
                        e.preventDefault();
                        handleOrbAction(f);
                      }
                    }}
                  >
                    <span className="fd-orb-emoji" aria-hidden="true">{emoji}</span>
                    <div style={{ minWidth: 0 }}>
                      <div className="fd-orb-name" title={f.name}>{f.name}</div>
                      <div className="fd-orb-meta">
                        {formatBytes(f.size)}
                        {!isHost && (
                          <>
                            {' '}·{' '}
                            {st?.status === 'awaiting-approval'
                              ? '승인 대기'
                              : st?.status === 'queued'
                              ? `대기열 #${st.queuePosition}`
                              : st?.status === 'transferring'
                              ? `${st.percent}%`
                              : st?.status === 'completed'
                              ? '완료 ✓'
                              : '클릭해 가져가기'}
                          </>
                        )}
                      </div>
                    </div>
                    {isHost && (
                      <button
                        type="button"
                        className="fd-orb-remove"
                        aria-label={`${f.name} 목록에서 제거`}
                        onClick={() => adapterRef.current?.removeHostFile(f.fileId)}
                      >
                        ×
                      </button>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Self Peer Node */}
            <div
              className="fd-peer-card self"
              ref={(el) => {
                if (el) peerRefs.current.self = el;
              }}
            >
              <div className="fd-peer-avatar" aria-hidden="true">💻</div>
              <strong style={{ fontSize: 12 }}>{selfInfo.displayName || '내 기기'}</strong>
              <span style={{ fontSize: 10, opacity: 0.78 }}>{isHost ? '호스트 (보내는 쪽)' : '참여자 (받는 쪽)'}</span>
            </div>

            {/* Connected Room Members */}
            {otherMembers.slice(0, 3).map((m, idx) => {
              const ch = peerChannels[m.peerId];
              const positions = [
                { right: 20, top: 68 },
                { right: 20, bottom: 20 },
                { left: 20, top: 68 },
              ];
              return (
                <div
                  key={m.peerId}
                  ref={(el) => {
                    if (el) peerRefs.current[m.peerId] = el;
                  }}
                  className="fd-peer-card"
                  style={positions[idx]}
                >
                  <div className="fd-peer-avatar" aria-hidden="true">{m.isHost ? '👑' : '🧑‍💻'}</div>
                  <strong style={{ fontSize: 12 }}>{m.displayName}</strong>
                  <span style={{ fontSize: 10, opacity: 0.8 }}>
                    {ch?.connected ? '🟢 P2P 채널 연결됨' : '시그널링 대기'}
                  </span>
                </div>
              );
            })}
          </section>

          {/* Accessible File List + Real-Time Byte Progress & Integrity Panel */}
          <div className="fd-bottom-grid">
            <section className="tb-card">
              <h2 style={{ margin: '0 0 12px', fontSize: 15 }}>
                공유방 파일 목록 ({room.files?.length || 0}개 · 키보드/모바일 접근 지원)
              </h2>
              {(!room.files || room.files.length === 0) ? (
                <div style={{ color: 'var(--text-secondary)', fontSize: 13 }}>게시된 파일이 없습니다.</div>
              ) : (
                <div style={{ display: 'grid', gap: 8 }}>
                  {room.files.map((f) => {
                    const st = fileStatusMap[f.fileId];
                    return (
                      <div
                        key={f.fileId}
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          gap: 10,
                          padding: '9px 12px',
                          borderRadius: 10,
                          background: 'var(--card-elevated)',
                          border: '1px solid var(--border-color)',
                        }}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontWeight: 700, fontSize: 13, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                            {fileEmoji(f.name)} {f.name}
                          </div>
                          <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>
                            {formatBytes(f.size)}
                            {f.sha256 ? ` · SHA-256: ${f.sha256.slice(0, 12)}…` : ''}
                          </div>
                        </div>

                        {!isHost ? (
                          <button
                            type="button"
                            className="tb-btn tb-btn-primary"
                            disabled={
                              st && ['awaiting-approval', 'approved', 'queued', 'connecting', 'transferring'].includes(st.status)
                            }
                            onClick={() => handleOrbAction(f)}
                          >
                            {st?.status === 'awaiting-approval'
                              ? '승인 대기 중'
                              : st?.status === 'transferring'
                              ? `전송 ${st.percent}%`
                              : '가져가기 요청'}
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="tb-btn"
                            onClick={() => adapterRef.current?.removeHostFile(f.fileId)}
                          >
                            제거
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            <section className="tb-card">
              <h2 style={{ margin: '0 0 12px', fontSize: 15 }}>실시간 전송 상태 및 연결 경로</h2>
              {activeTransferList.length === 0 ? (
                <div style={{ color: 'var(--text-secondary)', fontSize: 13 }}>
                  아직 시작된 파일 전송이 없습니다. 승인 전에는 진행률이나 완료 애니메이션이 작동하지 않습니다.
                </div>
              ) : (
                <div style={{ display: 'grid', gap: 10, maxHeight: 260, overflowY: 'auto' }}>
                  {activeTransferList.map((t) => (
                    <div
                      key={t.claimId}
                      style={{
                        padding: '10px 12px',
                        borderRadius: 10,
                        background: 'var(--card-elevated)',
                        border: '1px solid var(--border-color)',
                        fontSize: 12,
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                        <strong>{t.fileName || t.fileId}</strong>
                        <span
                          className={`tb-badge ${
                            t.status === 'completed'
                              ? 'ok'
                              : t.status === 'failed' || t.status === 'rejected'
                              ? 'danger'
                              : 'warn'
                          }`}
                        >
                          {t.status === 'awaiting-approval' && '호스트 승인 대기'}
                          {t.status === 'approved' && '수락됨'}
                          {t.status === 'queued' && `대기열 #${t.queuePosition}`}
                          {t.status === 'connecting' && 'P2P 연결 중'}
                          {t.status === 'transferring' && `전송 ${t.percent}%`}
                          {t.status === 'completed' && '전송 완료 ✓'}
                          {t.status === 'rejected' && '요청 거절됨'}
                          {t.status === 'failed' && '전송 실패/중단'}
                        </span>
                      </div>

                      <div style={{ color: 'var(--text-secondary)', marginTop: 4, fontSize: 11 }}>
                        경로: {transportLabel(t.transport)}
                        {t.totalBytes > 0 && (
                          <> · {formatBytes(t.bytesTransferred || 0)} / {formatBytes(t.totalBytes)}</>
                        )}
                      </div>

                      <div
                        className="fd-progress-track"
                        role="progressbar"
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={t.percent || 0}
                      >
                        <span className="fd-progress-fill" style={{ width: `${t.percent || 0}%` }} />
                      </div>

                      {t.sha256Verified && (
                        <div style={{ color: 'var(--success-color)', fontSize: 11, marginTop: 4 }}>
                          ✓ 수신 바이트 SHA-256 무결성 일치 확인 ({t.sha256?.slice(0, 16)}…)
                        </div>
                      )}
                      {t.error && (
                        <div style={{ color: 'var(--danger-color)', fontSize: 11, marginTop: 4 }}>
                          {t.error}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </>
      )}

      {/* Receiver's already-completed downloads remain available even after Host closes room! */}
      {completedDownloads.length > 0 && (
        <section className="tb-card" style={{ marginTop: 16 }}>
          <h2 style={{ margin: '0 0 10px', fontSize: 15 }}>
            📥 내 기기에 수신 완료된 파일 ({completedDownloads.length}개 · 방 종료 후에도 유지됨)
          </h2>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            {completedDownloads.map((d) => (
              <a
                key={d.claimId}
                href={d.blobUrl}
                download={d.fileName}
                className="tb-btn"
              >
                💾 {d.fileName} ({formatBytes(d.fileSize)}{d.sha256Verified ? ' · SHA-256 ✓' : ''}) 다시 저장
              </a>
            ))}
          </div>
        </section>
      )}

      <div style={{ marginTop: 16, fontSize: 11, color: 'var(--text-secondary)', textAlign: 'right' }}>
        Powered by standalone PairDrop v1.11.3 signaling/WebRTC service (<code>372814cf</code>, GPL-3.0-only · <code>services/pairdrop/LICENSE</code> &amp; <code>MODIFICATIONS.md</code>)
      </div>
    </div>
  );
}
