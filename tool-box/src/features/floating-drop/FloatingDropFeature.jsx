import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '../../auth/AuthContext';
import { TransferUIAdapter } from './TransferUIAdapter';
import FloatingSpace3D, { classifyFileCategory, getFileStyleMeta } from './FloatingSpace3D';
import './FloatingDrop.css';

function formatBytes(n) {
  const bytes = Number(n || 0);
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1073741824) return `${(bytes / 1048576).toFixed(2)} MB`;
  return `${(bytes / 1073741824).toFixed(2)} GB`;
}

function transportLabel(transport) {
  if (!transport) return 'P2P 연결 대기';
  if (transport.mode === 'webrtc-p2p') {
    return (
      `WebRTC P2P 직접 연결 (${transport.candidateType || 'host'})` +
      (transport.rttMs !== null && transport.rttMs !== undefined ? ` · ${transport.rttMs}ms` : '')
    );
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
  const { theme } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const roomTokenFromUrl = searchParams.get('room') || '';

  const engineFrameRef = useRef(null);
  const adapterRef = useRef(null);
  const fileInputRef = useRef(null);
  const autoJoinedRef = useRef('');

  const [engineReady, setEngineReady] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [wsFallbackActive, setWsFallbackActive] = useState(false);
  const [connectSlow, setConnectSlow] = useState(false);
  const [selfInfo, setSelfInfo] = useState({ peerId: '', displayName: '' });

  const [room, setRoom] = useState(null);
  const [isHost, setIsHost] = useState(false);
  const [joinCodeInput, setJoinCodeInput] = useState('');
  const [bannerError, setBannerError] = useState('');
  const [bannerInfo, setBannerInfo] = useState('');
  const [hostReconnectingMsg, setHostReconnectingMsg] = useState('');
  const [dragging, setDragging] = useState(false);

  // 3D Desk Cover Flow & Scalable File List Filter/Search State (supports 100+ files cleanly)
  const [activeCategory, setActiveCategory] = useState('전체');
  const [focusedFileId, setFocusedFileId] = useState('');
  const [fileQuery, setFileQuery] = useState('');

  // Host pending approval requests
  const [pendingClaims, setPendingClaims] = useState([]);
  // Transfer tracking by claimId
  const [transfers, setTransfers] = useState({});
  // Completed downloads persisted in receiver UI even if host later closes room
  const [completedDownloads, setCompletedDownloads] = useState([]);
  // Peer channel status: peerId -> { connected, transport }
  const [peerChannels, setPeerChannels] = useState({});

  // Show retry button inside centered signaling modal if connection takes > 5s
  useEffect(() => {
    if (wsConnected) {
      setConnectSlow(false);
      return undefined;
    }
    const timer = setTimeout(() => setConnectSlow(true), 5000);
    return () => clearTimeout(timer);
  }, [wsConnected]);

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
            [payload.peerId]: {
              connected: payload.connected,
              transport: payload.transport || prev[payload.peerId]?.transport,
            },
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
          if (payload.fileId) setFocusedFileId(payload.fileId);
          break;
        case 'offerAccepted':
          upsertTransfer(payload.claimId, {
            fileId: payload.fileId,
            peerId: payload.peerId,
            totalBytes: payload.totalBytes,
            status: 'transferring',
          });
          if (payload.fileId) setFocusedFileId(payload.fileId);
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
          setFileQuery('');
          setActiveCategory('전체');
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
    [searchParams, setSearchParams, upsertTransfer]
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

  // Keep focusedFileId valid when files are added/removed
  useEffect(() => {
    const list = room?.files || [];
    if (!list.length) {
      setFocusedFileId('');
      return;
    }
    if (!list.some((f) => f.fileId === focusedFileId)) {
      setFocusedFileId(list[0].fileId);
    }
  }, [room?.files, focusedFileId]);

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

  const filteredListFiles = useMemo(() => {
    const all = room?.files || [];
    const q = fileQuery.trim().toLowerCase();
    return all.filter((f) => {
      if (activeCategory !== '전체' && classifyFileCategory(f.name) !== activeCategory) return false;
      if (q && !f.name.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [room?.files, activeCategory, fileQuery]);

  const totalRoomBytes = useMemo(
    () => (room?.files || []).reduce((acc, f) => acc + Number(f.size || 0), 0),
    [room?.files]
  );

  const inviteUrl = room
    ? `${window.location.origin}/tools/floating-drop?room=${encodeURIComponent(room.roomToken)}`
    : '';

  const handleJoinByCode = (e) => {
    e.preventDefault();
    setBannerError('');
    const raw = joinCodeInput.trim();
    if (!raw) return;
    if (raw.includes('room=')) {
      const token = new URL(raw, window.location.origin).searchParams.get('room');
      adapterRef.current?.joinRoom({ roomToken: token });
    } else if (raw.length >= 20) {
      adapterRef.current?.joinRoom({ roomToken: raw });
    } else {
      adapterRef.current?.joinRoom({ joinCode: raw });
    }
  };

  const handleOrbAction = useCallback(
    (fileMeta) => {
      if (!fileMeta) return;
      setFocusedFileId(fileMeta.fileId);
      if (isHost) return;
      const cur = fileStatusMap[fileMeta.fileId];
      if (cur && ['awaiting-approval', 'approved', 'queued', 'connecting', 'transferring'].includes(cur.status)) {
        return;
      }
      setBannerError('');
      adapterRef.current?.requestFileClaim(fileMeta.fileId);
    },
    [isHost, fileStatusMap]
  );

  const handleRequestAllVisible = () => {
    if (isHost) return;
    filteredListFiles.forEach((f) => {
      const cur = fileStatusMap[f.fileId];
      if (!cur || !['awaiting-approval', 'approved', 'queued', 'connecting', 'transferring', 'completed'].includes(cur.status)) {
        adapterRef.current?.requestFileClaim(f.fileId);
      }
    });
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

  const handleApproveAllClaims = () => {
    const list = [...pendingClaims];
    setPendingClaims([]);
    list.forEach((claim) => {
      upsertTransfer(claim.claimId, {
        fileId: claim.fileId,
        fileName: claim.fileName,
        peerId: claim.requesterPeerId,
        totalBytes: claim.fileSize,
        status: 'approved',
      });
      adapterRef.current?.respondToClaim(claim, true);
    });
  };

  const addSampleFiles = async () => {
    const samples = [
      new File(['사내 아키텍처 검토 샘플 문서 본문 (P2P 테스트용)\n'.repeat(120)], '사내_아키텍처_검토안.pdf', { type: 'application/pdf' }),
      new File(['id,name,dept\n1001,김민수,플랫폼보안팀\n1002,이서연,데이터인텔리전스팀\n'], '참석자_명단_샘플.csv', { type: 'text/csv' }),
      new File(['PNG_PREVIEW_SAMPLE'.repeat(400)], '서비스_화면_시안.png', { type: 'image/png' }),
    ];
    await adapterRef.current?.addHostFiles(samples);
  };

  const retrySignalingConnection = () => {
    setConnectSlow(false);
    if (engineFrameRef.current) {
      engineFrameRef.current.src = `/pairdrop/engine.html?t=${Date.now()}`;
    }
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

      {/* Centered Signaling Connection Modal — prevents showing dead/disabled main UI while connecting */}
      {!wsConnected && !room ? (
        <div className="fd-connecting-stage" role="status" aria-live="polite">
          <div className="fd-connecting-popup">
            <div className="fd-sonar-wrap" aria-hidden="true">
              <span className="fd-sonar-ring r1" />
              <span className="fd-sonar-ring r2" />
              <span className="fd-sonar-core">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M5 12.55a11 11 0 0 1 14.08 0" />
                  <path d="M1.42 9a16 16 0 0 1 21.16 0" />
                  <path d="M8.53 16.11a6 6 0 0 1 6.95 0" />
                  <line x1="12" y1="20" x2="12.01" y2="20" />
                </svg>
              </span>
            </div>

            <h2>보안 P2P 시그널링 채널 연결 중…</h2>
            <p>
              사내 인증 세션을 확인하고 동료 기기와 직접 통신할 WebRTC 채널을 준비하고 있습니다.
              <br />
              연결이 완료되면 자동으로 공유 화면이 열립니다.
            </p>

            <div className="fd-connecting-steps">
              <div className="fd-step-row done">
                <span className="fd-step-check">✓</span>
                <span>사내 SSO 사용자 인증 세션 확인 완료</span>
              </div>
              <div className={`fd-step-row ${engineReady ? 'done' : 'active'}`}>
                <span className="fd-step-check">{engineReady ? '✓' : '•'}</span>
                <span>PairDrop 로컬 P2P 엔진 초기화 {engineReady ? '완료' : '중…'}</span>
              </div>
              <div className="fd-step-row active">
                <span className="fd-step-spinner" />
                <span>실시간 시그널링 서버 핸드셰이크 연결 중…</span>
              </div>
            </div>

            {connectSlow && (
              <div style={{ marginTop: 14 }}>
                <button type="button" className="tb-btn tb-btn-primary" onClick={retrySignalingConnection}>
                  ↻ 연결 다시 시도
                </button>
              </div>
            )}
          </div>
        </div>
      ) : (
        <>
          {wsFallbackActive && (
            <div className="tb-alert warn" role="alert">
              ⚠️ <strong>WebSocket 중계 모드 활성화됨:</strong> P2P 직접 연결 불가 시 파일 바이트가 중계 서버 메모리를 경유할 수 있습니다. 민감 자료 전송 시 보안 정책을 확인하세요.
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

          {/* Lobby View (only shown once wsConnected === true, so buttons are immediately responsive!) */}
          {!room ? (
            <>
              <div className="tb-card fd-lobby-hero">
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 8 }}>
                  <span className="tb-badge ok">🟢 시그널링 연결됨 ({selfInfo.displayName || '인증 완료'})</span>
                  <span className="tb-badge">종단간 WebRTC P2P 직접 전송</span>
                  <span className="tb-badge">서버 파일 저장 0</span>
                </div>
                <h1 style={{ margin: '2px 0 6px', fontSize: 24, letterSpacing: '-0.4px' }}>
                  Floating Drop — 사내 비공개 파일 공유 데스크
                </h1>
                <p style={{ margin: 0, color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                  호스트가 책상 트레이에 파일을 올려두면 초대된 동료만 입장해 카드를 넘겨보며{' '}
                  <strong>받기 요청 → 호스트 승인 → P2P 직접 전송</strong>으로 안전하게 전달받습니다.
                </p>
              </div>

              <div className="fd-lobby-grid">
                <section className="tb-card fd-lobby-option">
                  <span className="tb-badge">보내는 사람 (호스트)</span>
                  <h2>새 공유 데스크 열기</h2>
                  <p>
                    일회성 8자리 입장 코드와 보안 초대 링크를 생성합니다. 수십~수백 개의 파일도 서버 업로드 없이 브라우저 메모리에서 바로 공유할 수 있습니다.
                  </p>
                  <button
                    type="button"
                    className="tb-btn tb-btn-primary"
                    style={{ marginTop: 'auto', padding: '12px 16px' }}
                    onClick={() => {
                      setBannerError('');
                      adapterRef.current?.createRoom();
                    }}
                  >
                    방 만들기 (초대 코드 생성) →
                  </button>
                </section>

                <section className="tb-card fd-lobby-option">
                  <span className="tb-badge">받는 사람 (참여자)</span>
                  <h2>초대 코드 또는 링크로 입장</h2>
                  <p>
                    동료에게 전달받은 8자리 입장 코드(예: <code>K7MP-4X9Q</code>) 또는 초대 링크를 입력해 공유 데스크로 들어갑니다.
                  </p>
                  <form onSubmit={handleJoinByCode} style={{ display: 'flex', gap: 8, marginTop: 'auto' }}>
                    <input
                      aria-label="공유방 입장 코드 입력"
                      value={joinCodeInput}
                      onChange={(e) => setJoinCodeInput(e.target.value)}
                      placeholder="입장 코드 (예: ABCD-1234) 또는 초대 링크"
                      className="fd-code-input"
                    />
                    <button type="submit" className="tb-btn tb-btn-primary" disabled={!joinCodeInput.trim()}>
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
                    <strong>
                      입장 코드: <code style={{ fontSize: 15 }}>{room.joinCode}</code>
                    </strong>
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
                      참여자 {room.members?.length || 1}명 · 파일 {room.files?.length || 0}개 ({formatBytes(totalRoomBytes)})
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 5 }}>
                    {isHost
                      ? '파일을 여러 개 선택하거나 아래 데스크에 끌어다 놓으세요. 동료가 요청하면 승인 알림이 표시됩니다.'
                      : `호스트(${room.hostUser?.name || '동료'})의 공유 데스크입니다. 카드를 넘겨보거나 아래 목록에서 필요한 파일을 선택하세요.`}
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                  {isHost && (
                    <>
                      <label
                        className="fd-auto-approve"
                        title="켜면 초대 코드로 입장한 동료의 파일 요청을 별도 확인 없이 즉시 승인합니다."
                      >
                        <input
                          type="checkbox"
                          checked={Boolean(room.autoApprove)}
                          onChange={(e) => adapterRef.current?.setAutoApprove(e.target.checked)}
                        />
                        <span>참여자 자동 승인</span>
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

              {/* Host Approval Banner Queue (with Approve-All button when multiple files requested!) */}
              {isHost && pendingClaims.length > 0 && (
                <div
                  className="tb-card fd-approval-card"
                  role="region"
                  aria-label="전송 승인 대기 요청"
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 10, flexWrap: 'wrap' }}>
                    <h2 style={{ margin: 0, fontSize: 15 }}>
                      🔔 수신 승인 요청 ({pendingClaims.length}건) — 승인 전에는 파일이 전송되지 않습니다
                    </h2>
                    {pendingClaims.length > 1 && (
                      <button type="button" className="tb-btn tb-btn-primary" onClick={handleApproveAllClaims}>
                        ✓ 전체 일괄 승인 ({pendingClaims.length}건)
                      </button>
                    )}
                  </div>
                  <div className="fd-approval-list">
                    {pendingClaims.map((claim) => (
                      <div key={claim.claimId} className="fd-approval-item">
                        <div className="fd-approval-text">
                          <strong>{claim.requesterName}</strong>님이{' '}
                          <strong title={claim.fileName}>{claim.fileName}</strong> ({formatBytes(claim.fileSize)}) 전송을 요청했습니다.
                        </div>
                        <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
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

              {/* Apple Studio Desk & 3D Cover Flow Tray */}
              <FloatingSpace3D
                theme={theme}
                isHost={isHost}
                wsFallbackActive={wsFallbackActive}
                dragging={dragging}
                files={room.files || []}
                activeCategory={activeCategory}
                onCategoryChange={setActiveCategory}
                focusedFileId={focusedFileId}
                onFocusFile={setFocusedFileId}
                fileStatusMap={fileStatusMap}
                selfInfo={selfInfo}
                hostName={room.hostUser?.name}
                otherMembers={otherMembers}
                peerChannels={peerChannels}
                formatBytes={formatBytes}
                onSelectFile={handleOrbAction}
                onRemoveFile={(fileId) => adapterRef.current?.removeHostFile(fileId)}
                onDropFiles={(droppedFiles) => adapterRef.current?.addHostFiles(droppedFiles)}
                onDragStateChange={setDragging}
              />

              {/* Scalable Finder-Style File List (handles 100+ files & 200-char filenames with zero overflow!) + Real-Time Transfer Panel */}
              <div className="fd-bottom-grid">
                <section className="tb-card fd-files-panel">
                  <div className="fd-panel-header">
                    <div>
                      <h2 style={{ margin: 0, fontSize: 15 }}>
                        공유 파일 목록 ({filteredListFiles.length}
                        {filteredListFiles.length !== (room.files?.length || 0) ? ` / 전체 ${room.files?.length || 0}` : ''}개)
                      </h2>
                    </div>

                    <div className="fd-panel-tools">
                      {(room.files?.length || 0) > 4 && (
                        <input
                          type="search"
                          value={fileQuery}
                          onChange={(e) => setFileQuery(e.target.value)}
                          placeholder="파일명 검색…"
                          aria-label="공유 파일 검색"
                          className="fd-file-search"
                        />
                      )}
                      {!isHost && filteredListFiles.length > 1 && (
                        <button
                          type="button"
                          className="tb-btn"
                          style={{ padding: '5px 10px', fontSize: 12 }}
                          onClick={handleRequestAllVisible}
                        >
                          전체 받기 요청
                        </button>
                      )}
                    </div>
                  </div>

                  {filteredListFiles.length === 0 ? (
                    <div className="fd-empty-list">
                      {(room.files?.length || 0) === 0
                        ? '아직 올려둔 파일이 없습니다.'
                        : '검색 조건에 맞는 파일이 없습니다.'}
                    </div>
                  ) : (
                    <div className="fd-file-scroll" role="list">
                      {filteredListFiles.map((f) => {
                        const st = fileStatusMap[f.fileId];
                        const meta = getFileStyleMeta(f.name);
                        const isFocused = f.fileId === focusedFileId;
                        const busy =
                          st && ['awaiting-approval', 'approved', 'queued', 'connecting', 'transferring'].includes(st.status);

                        return (
                          <div
                            key={f.fileId}
                            role="listitem"
                            className={`fd-orb fd-file-row ${isFocused ? 'focused' : ''} ${!isHost ? 'interactive' : ''}`}
                            onMouseEnter={() => setFocusedFileId(f.fileId)}
                            onClick={(e) => {
                              if (e.target.closest('button')) return;
                              if (!isHost) {
                                handleOrbAction(f);
                              } else {
                                setFocusedFileId(f.fileId);
                              }
                            }}
                          >
                            <span
                              className="fd-row-ext"
                              style={{ '--ext-color': meta.hex }}
                              aria-hidden="true"
                            >
                              {meta.badge}
                            </span>

                            <div className="fd-row-main">
                              <div className="fd-row-title" title={f.name}>
                                {f.name}
                              </div>
                              <div className="fd-row-sub">
                                {formatBytes(f.size)}
                                {f.sha256 ? ` · SHA-256 ${f.sha256.slice(0, 10)}…` : ''}
                              </div>
                            </div>

                            <div className="fd-row-action">
                              {!isHost ? (
                                <button
                                  type="button"
                                  className="tb-btn tb-btn-primary fd-row-btn"
                                  disabled={busy}
                                  onClick={() => handleOrbAction(f)}
                                >
                                  {st?.status === 'awaiting-approval'
                                    ? '승인 대기'
                                    : st?.status === 'queued'
                                    ? `대기 #${st.queuePosition}`
                                    : st?.status === 'transferring'
                                    ? `${st.percent}%`
                                    : st?.status === 'completed'
                                    ? '완료 ✓'
                                    : '받기'}
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  className="tb-btn fd-row-btn"
                                  aria-label={`${f.name} 목록에서 제거`}
                                  onClick={() => adapterRef.current?.removeHostFile(f.fileId)}
                                >
                                  제거
                                </button>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </section>

                <section className="tb-card fd-transfer-panel">
                  <h2 style={{ margin: '0 0 12px', fontSize: 15 }}>실시간 전송 상태 및 연결 경로</h2>
                  {activeTransferList.length === 0 ? (
                    <div className="fd-empty-list">
                      아직 시작된 파일 전송이 없습니다. 동료가 요청하고 호스트가 승인하면 P2P 전송 진행률이 표시됩니다.
                    </div>
                  ) : (
                    <div className="fd-transfer-scroll">
                      {activeTransferList.map((t) => (
                        <div key={t.claimId} className="fd-transfer-card">
                          <div className="fd-transfer-top">
                            <strong className="fd-transfer-name" title={t.fileName || t.fileId}>
                              {t.fileName || t.fileId}
                            </strong>
                            <span
                              className={`tb-badge ${
                                t.status === 'completed'
                                  ? 'ok'
                                  : t.status === 'failed' || t.status === 'rejected'
                                  ? 'danger'
                                  : 'warn'
                              }`}
                            >
                              {t.status === 'awaiting-approval' && '승인 대기'}
                              {t.status === 'approved' && '수락됨'}
                              {t.status === 'queued' && `대기열 #${t.queuePosition}`}
                              {t.status === 'connecting' && 'P2P 연결 중'}
                              {t.status === 'transferring' && `전송 ${t.percent}%`}
                              {t.status === 'completed' && '전송 완료 ✓'}
                              {t.status === 'rejected' && '거절됨'}
                              {t.status === 'failed' && '실패/중단'}
                            </span>
                          </div>

                          <div className="fd-transfer-meta">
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
        </>
      )}

      {/* Receiver's already-completed downloads remain available even after Host closes room */}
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
                style={{ maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis' }}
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
