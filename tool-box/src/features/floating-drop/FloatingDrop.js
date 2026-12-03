import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import ToolLayout from '../../components/common/ToolLayout';
import useToolEvent from '../../hooks/useToolEvent';
import { TransferUIAdapter, formatBytes, transportLabel } from './floatingDropUtils';
import FloatingSpace3D, { classifyFileCategory, getFileStyleMeta } from './FloatingSpace3D';
import './FloatingDrop.css';

const TOOL_ID = 'floating-drop';

export default function FloatingDrop() {
  const { trackToolRun } = useToolEvent(TOOL_ID);
  const [searchParams, setSearchParams] = useSearchParams();
  const roomTokenFromUrl = searchParams.get('room') || '';

  const engineFrameRef = useRef(null);
  const adapterRef = useRef(null);
  const fileInputRef = useRef(null);
  const autoJoinedRef = useRef('');
  const lastFocusedIdxRef = useRef(0);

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

  const [activeCategory, setActiveCategory] = useState('전체');
  const [focusedFileId, setFocusedFileId] = useState('');
  const [fileQuery, setFileQuery] = useState('');

  const [pendingClaims, setPendingClaims] = useState([]);
  const [transfers, setTransfers] = useState({});
  const [completedDownloads, setCompletedDownloads] = useState([]);
  const [peerChannels, setPeerChannels] = useState({});

  useEffect(() => {
    if (wsConnected) {
      setConnectSlow(false);
      return undefined;
    }
    const timer = setTimeout(() => setConnectSlow(true), 5000);
    return () => clearTimeout(timer);
  }, [wsConnected]);

  // Auto-dismiss transient info banners so UI stays clean
  useEffect(() => {
    if (!bannerInfo) return undefined;
    const t = setTimeout(() => setBannerInfo(''), 4500);
    return () => clearTimeout(t);
  }, [bannerInfo]);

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
            setBannerInfo('호스트 세션이 복구되었습니다. 새로고침 후에는 공유할 파일을 다시 선택해 주세요.');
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
          setBannerInfo(`'${payload.fileName}' 전송 승인을 요청했습니다.`);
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
          setBannerInfo(`'${payload.fileName}' 승인이 완료되어 P2P 채널을 연결합니다…`);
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
              payload.sha256Verified ? ' · SHA-256 검증됨' : ''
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
          setBannerError('');
          setFileQuery('');
          setActiveCategory('전체');
          if (searchParams.get('room')) {
            searchParams.delete('room');
            setSearchParams(searchParams, { replace: true });
          }
          setBannerInfo(
            payload.reason === 'host-disconnected'
              ? '호스트 연결이 종료되어 공유방이 닫혔습니다. (수신 완료 파일은 유지됩니다.)'
              : '공유방이 종료되었습니다.'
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

  useEffect(() => {
    if (!engineReady || !wsConnected || !roomTokenFromUrl || room) return;
    if (autoJoinedRef.current === roomTokenFromUrl) return;
    autoJoinedRef.current = roomTokenFromUrl;
    adapterRef.current?.joinRoom({ roomToken: roomTokenFromUrl });
  }, [engineReady, wsConnected, roomTokenFromUrl, room]);

  // Keep track of focused index and point to the PREVIOUS file (never jump back to index 0!) when removing a file
  useEffect(() => {
    const list = room?.files || [];
    if (!list.length) {
      setFocusedFileId('');
      lastFocusedIdxRef.current = 0;
      return;
    }
    const curIdx = list.findIndex((f) => f.fileId === focusedFileId);
    if (curIdx >= 0) {
      lastFocusedIdxRef.current = curIdx;
    } else {
      const prevIdx = Math.max(0, Math.min(list.length - 1, lastFocusedIdxRef.current - 1));
      lastFocusedIdxRef.current = prevIdx;
      setFocusedFileId(list[prevIdx].fileId);
    }
  }, [room?.files, focusedFileId]);

  const handleAddHostFiles = useCallback(async (incomingFiles) => {
    if (!incomingFiles?.length) return;
    // Clear any previous sticky error banner before processing the new batch!
    setBannerError('');
    await adapterRef.current?.addHostFiles(incomingFiles);
  }, []);

  const handleRemoveHostFile = useCallback(
    (fileId) => {
      const all = room?.files || [];
      const visible =
        activeCategory === '전체'
          ? all
          : all.filter((f) => classifyFileCategory(f.name) === activeCategory);
      const idx = visible.findIndex((f) => f.fileId === fileId);
      if (idx > 0 && visible[idx - 1]) {
        // Point naturally to the immediately preceding file!
        setFocusedFileId(visible[idx - 1].fileId);
      } else if (idx === 0 && visible[1]) {
        setFocusedFileId(visible[1].fileId);
      }
      setBannerError('');
      adapterRef.current?.removeHostFile(fileId);
    },
    [room?.files, activeCategory]
  );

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
    setBannerError('');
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

  const retrySignalingConnection = () => {
    setConnectSlow(false);
    if (engineFrameRef.current) {
      engineFrameRef.current.src = `/pairdrop/engine.html?t=${Date.now()}`;
    }
  };

  return (
    <ToolLayout
      title="Floating Drop"
      description="초대 룸 기반 WebRTC P2P 직접 파일 전송 (서버 파일 저장 없음)"
      toolId={TOOL_ID}
      superWide
    >
    <div className="tool-floating-drop-shell">
      <iframe
        ref={engineFrameRef}
        title="PairDrop Signaling & WebRTC Engine"
        src="/pairdrop/engine.html?v=20261128c"
        className="tool-floating-drop-hidden-frame"
        onLoad={bindAdapter}
      />

      {/* 1. Centered Signaling Connection Modal */}
      {!wsConnected && !room ? (
        <div className="tool-floating-drop-connecting-stage" role="status" aria-live="polite">
          <div className="tool-floating-drop-connecting-popup">
            <div className="tool-floating-drop-sonar-wrap" aria-hidden="true">
              <span className="tool-floating-drop-sonar-ring r1" />
              <span className="tool-floating-drop-sonar-ring r2" />
              <span className="tool-floating-drop-sonar-core">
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

            <div className="tool-floating-drop-connecting-steps">
              <div className="tool-floating-drop-step-row done">
                <span className="tool-floating-drop-step-check">✓</span>
                <span>사내 SSO 사용자 인증 세션 확인 완료</span>
              </div>
              <div className={`tool-floating-drop-step-row ${engineReady ? 'done' : 'active'}`}>
                <span className="tool-floating-drop-step-check">{engineReady ? '✓' : '•'}</span>
                <span>PairDrop 로컬 P2P 엔진 초기화 {engineReady ? '완료' : '중…'}</span>
              </div>
              <div className="tool-floating-drop-step-row active">
                <span className="tool-floating-drop-step-spinner" />
                <span>실시간 시그널링 서버 핸드셰이크 연결 중…</span>
              </div>
            </div>

            {connectSlow && (
              <div className="tool-floating-drop-retry-wrap">
                <button type="button" className="tb-btn tb-btn-primary" onClick={retrySignalingConnection}>
                  ↻ 연결 다시 시도
                </button>
              </div>
            )}
          </div>
        </div>
      ) : (
        <>
          {/* Compact Single-Line Dismissible Banner Strip */}
          {(wsFallbackActive || hostReconnectingMsg || bannerError || bannerInfo) && (
            <div className="tool-floating-drop-status-strip">
              {wsFallbackActive && (
                <div className="tool-floating-drop-inline-alert warn" role="alert">
                  <span>⚠️ <strong>WebSocket 중계 활성:</strong> P2P 불가 시 중계 메모리를 경유할 수 있습니다.</span>
                </div>
              )}
              {hostReconnectingMsg && (
                <div className="tool-floating-drop-inline-alert warn" role="alert">
                  <span>⏳ {hostReconnectingMsg}</span>
                </div>
              )}
              {bannerError && (
                <div className="tool-floating-drop-inline-alert error" role="alert">
                  <span>⚠️ {bannerError}</span>
                  <button type="button" className="tool-floating-drop-alert-close" aria-label="알림 닫기" onClick={() => setBannerError('')}>
                    ✕
                  </button>
                </div>
              )}
              {bannerInfo && !bannerError && (
                <div className="tool-floating-drop-inline-alert ok" role="status">
                  <span>{bannerInfo}</span>
                  <button type="button" className="tool-floating-drop-alert-close" aria-label="알림 닫기" onClick={() => setBannerInfo('')}>
                    ✕
                  </button>
                </div>
              )}
            </div>
          )}

          {/* 2. Refined Apple AirDrop-Inspired Main Waiting / Lobby Screen */}
          {!room ? (
            <div className="tool-floating-drop-lobby-stage">
              <div className="tool-floating-drop-lobby-showcase">
                <div className="tool-floating-drop-lobby-top-badges">
                  <span className="tb-badge ok">🟢 P2P 채널 준비됨 · {selfInfo.displayName || 'SSO 인증됨'}</span>
                  <span className="tb-badge">종단간 WebRTC 직송</span>
                  <span className="tb-badge">서버 파일 저장 0 Byte</span>
                </div>

                <h1>Floating Drop</h1>
                <p className="tool-floating-drop-lobby-lead">
                  사내 클라우드나 메신저 서버에 파일을 남기지 않고, 브라우저 간 <strong>1:1 암호화 데이터 채널(WebRTC)</strong>로 문서를 즉시 주고받는 프라이빗 공유 데스크입니다.
                </p>

                <div className="tool-floating-drop-flow-steps" aria-label="P2P 전송 3단계 구조">
                  <div className="tool-floating-drop-flow-step">
                    <span className="tool-floating-drop-flow-num">01</span>
                    <div>
                      <strong>공유 데스크 개설</strong>
                      <span>일회성 8자리 초대 코드 발급 및 로컬 파일 배치</span>
                    </div>
                  </div>
                  <div className="tool-floating-drop-flow-arrow" aria-hidden="true">→</div>
                  <div className="tool-floating-drop-flow-step">
                    <span className="tool-floating-drop-flow-num">02</span>
                    <div>
                      <strong>동료 입장 · 카드 탐색</strong>
                      <span>3D 트레이에서 필요한 파일만 골라 받기 요청</span>
                    </div>
                  </div>
                  <div className="tool-floating-drop-flow-arrow" aria-hidden="true">→</div>
                  <div className="tool-floating-drop-flow-step">
                    <span className="tool-floating-drop-flow-num">03</span>
                    <div>
                      <strong>승인 즉시 P2P 직송</strong>
                      <span>SHA-256 무결성 검증과 함께 기기 간 직접 전달</span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="tool-floating-drop-lobby-grid">
                <section className="tool-floating-drop-action-card host">
                  <div className="tool-floating-drop-action-head">
                    <div className="tool-floating-drop-action-icon blue" aria-hidden="true">
                      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                        <polyline points="17 8 12 3 7 8" />
                        <line x1="12" y1="3" x2="12" y2="15" />
                      </svg>
                    </div>
                    <span className="tb-badge">보내는 사람 (호스트)</span>
                  </div>

                  <div>
                    <h2>새 공유 데스크 열기</h2>
                    <p>
                      내 PC의 파일을 서버 업로드 없이 3D 트레이에 올려두고, 초대한 동료에게만 안전하게 전달합니다.
                    </p>
                  </div>

                  <ul className="tool-floating-drop-feature-points">
                    <li>최대 500개 문서·미디어 동시 게시 (개별 최대 100MB)</li>
                    <li>건별 승인 기본 적용 · 원클릭 참여자 자동 승인 지원</li>
                    <li>방 닫기 즉시 공유 메타데이터 완전 소멸</li>
                  </ul>

                  <button
                    type="button"
                    className="tb-btn tb-btn-primary tool-floating-drop-cta-btn"
                    onClick={() => {
                      setBannerError('');
                      trackToolRun();
                      adapterRef.current?.createRoom();
                    }}
                  >
                    방 만들기 (초대 코드 생성) →
                  </button>
                </section>

                <section className="tool-floating-drop-action-card guest">
                  <div className="tool-floating-drop-action-head">
                    <div className="tool-floating-drop-action-icon indigo" aria-hidden="true">
                      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4" />
                        <polyline points="10 17 15 12 10 7" />
                        <line x1="15" y1="12" x2="3" y2="12" />
                      </svg>
                    </div>
                    <span className="tb-badge">받는 사람 (참여자)</span>
                  </div>

                  <div>
                    <h2>초대 코드 또는 링크로 입장</h2>
                    <p>
                      호스트에게 전달받은 8자리 입장 코드(예: <code>K7MP-4X9Q</code>)나 초대 URL을 붙여넣어 바로 연결합니다.
                    </p>
                  </div>

                  <form onSubmit={handleJoinByCode} className="tool-floating-drop-join-form">
                    <input
                      aria-label="공유방 입장 코드 입력"
                      value={joinCodeInput}
                      onChange={(e) => setJoinCodeInput(e.target.value)}
                      placeholder="ABCD-1234 또는 초대 링크 입력"
                      className="tool-floating-drop-code-input"
                    />
                    <button type="submit" className="tb-btn tb-btn-primary tool-floating-drop-join-btn" disabled={!joinCodeInput.trim()}>
                      코드로 입장
                    </button>
                  </form>
                </section>
              </div>
            </div>
          ) : (
            /* 3. Active Share Room — Fitted to Single Screen Without Page Scroll! */
            <div className="tool-floating-drop-room-workspace">
              <section className="tool-floating-drop-toolbar" aria-label="공유방 제어 및 초대 정보">
                <div className="tool-floating-drop-toolbar-left">
                  <span className="tb-badge ok">{isHost ? '방장 (호스트)' : '참여자'}</span>
                  <span className="tool-floating-drop-room-code-label">
                    입장 코드 <code>{room.joinCode}</code>
                  </span>
                  <button
                    type="button"
                    className="tb-btn tool-floating-drop-sm-btn"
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

                <div className="tool-floating-drop-toolbar-right">
                  {isHost && (
                    <>
                      <label
                        className="tool-floating-drop-auto-approve"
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
                          if (e.target.files?.length) handleAddHostFiles(e.target.files);
                          e.target.value = '';
                        }}
                      />
                      <button
                        type="button"
                        className="tb-btn tool-floating-drop-sm-btn"
                        disabled={!room.files?.length}
                        onClick={() => {
                          setBannerError('');
                          adapterRef.current?.clearHostFiles();
                        }}
                      >
                        목록 비우기
                      </button>
                      <button
                        type="button"
                        className="tb-btn tb-btn-primary tool-floating-drop-sm-btn"
                        onClick={() => fileInputRef.current?.click()}
                      >
                        ＋ 전송할 파일 선택
                      </button>
                      <button
                        type="button"
                        className="tb-btn tb-btn-danger tool-floating-drop-sm-btn"
                        onClick={() => adapterRef.current?.closeRoom()}
                      >
                        공유 종료 (방 닫기)
                      </button>
                    </>
                  )}

                  {!isHost && (
                    <button
                      type="button"
                      className="tb-btn tool-floating-drop-sm-btn"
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

              {/* Compact Host Approval Strip when claims arrive */}
              {isHost && pendingClaims.length > 0 && (
                <div className="tool-floating-drop-approval-bar" role="region" aria-label="전송 승인 대기 요청">
                  <div className="tool-floating-drop-approval-head">
                    <strong>🔔 수신 승인 요청 ({pendingClaims.length}건)</strong>
                    {pendingClaims.length > 1 && (
                      <button type="button" className="tb-btn tb-btn-primary tool-floating-drop-xs-btn" onClick={handleApproveAllClaims}>
                        ✓ 전체 일괄 승인
                      </button>
                    )}
                  </div>
                  <div className="tool-floating-drop-approval-scroll">
                    {pendingClaims.map((claim) => (
                      <div key={claim.claimId} className="tool-floating-drop-approval-row">
                        <span className="tool-floating-drop-approval-text">
                          <strong>{claim.requesterName}</strong> → <strong title={claim.fileName}>{claim.fileName}</strong> ({formatBytes(claim.fileSize)})
                        </span>
                        <span className="tool-floating-drop-approval-btns">
                          <button type="button" className="tb-btn tb-btn-primary tool-floating-drop-xs-btn" onClick={() => handleDecision(claim, true)}>
                            ✓ 전송 승인
                          </button>
                          <button type="button" className="tb-btn tb-btn-danger tool-floating-drop-xs-btn" onClick={() => handleDecision(claim, false)}>
                            거절
                          </button>
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* 3D Studio Desk & Cover Flow Stage */}
              <FloatingSpace3D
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
                onRemoveFile={handleRemoveHostFile}
                onDropFiles={handleAddHostFiles}
                onOpenFilePicker={() => fileInputRef.current?.click()}
                onDragStateChange={setDragging}
              />

              {/* Bottom Fixed-Height Split Grid: Compact Finder Table (Left) + Scrollable Transfer Log (Right) */}
              <div className="tool-floating-drop-bottom-grid">
                <section className="tb-card tool-floating-drop-files-panel">
                  <div className="tool-floating-drop-panel-header">
                    <h2>
                      공유 파일 목록 ({filteredListFiles.length}
                      {filteredListFiles.length !== (room.files?.length || 0) ? ` / 전체 ${room.files?.length || 0}` : ''}개)
                    </h2>

                    <div className="tool-floating-drop-panel-tools">
                      {(room.files?.length || 0) > 3 && (
                        <input
                          type="search"
                          value={fileQuery}
                          onChange={(e) => setFileQuery(e.target.value)}
                          placeholder="파일명 검색…"
                          aria-label="공유 파일 검색"
                          className="tool-floating-drop-file-search"
                        />
                      )}
                      {!isHost && filteredListFiles.length > 1 && (
                        <button type="button" className="tb-btn tool-floating-drop-xs-btn" onClick={handleRequestAllVisible}>
                          전체 받기 요청
                        </button>
                      )}
                    </div>
                  </div>

                  {filteredListFiles.length === 0 ? (
                    <div className="tool-floating-drop-empty-list">
                      {(room.files?.length || 0) === 0
                        ? '아직 올려둔 파일이 없습니다. 위 트레이에 파일을 끌어다 놓거나 [＋ 전송할 파일 선택]을 눌러 추가하세요.'
                        : '검색 조건에 맞는 파일이 없습니다.'}
                    </div>
                  ) : (
                    <div className="tool-floating-drop-file-scroll" role="list">
                      {filteredListFiles.map((f, idx) => {
                        const st = fileStatusMap[f.fileId];
                        const meta = getFileStyleMeta(f.name);
                        const isFocused = f.fileId === focusedFileId;
                        const busy =
                          st && ['awaiting-approval', 'approved', 'queued', 'connecting', 'transferring'].includes(st.status);

                        return (
                          <div
                            key={f.fileId}
                            role="listitem"
                            className={`tool-floating-drop-orb tool-floating-drop-file-row ${isFocused ? 'focused' : ''} ${!isHost ? 'interactive' : ''}`}
                            onClick={(e) => {
                              if (e.target.closest('button')) return;
                              if (!isHost) {
                                handleOrbAction(f);
                              } else {
                                setFocusedFileId(f.fileId);
                              }
                            }}
                          >
                            <span className="tool-floating-drop-row-idx">{idx + 1}</span>
                            <span className="tool-floating-drop-row-ext" aria-hidden="true">
                              {meta.badge}
                            </span>

                            <span className="tool-floating-drop-row-title" title={f.name}>
                              {f.name}
                            </span>

                            <span className="tool-floating-drop-row-size">{formatBytes(f.size)}</span>

                            <span className="tool-floating-drop-row-action">
                              {!isHost ? (
                                <button
                                  type="button"
                                  className="tb-btn tb-btn-primary tool-floating-drop-row-btn"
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
                                  className="tool-floating-drop-row-del"
                                  aria-label={`${f.name} 목록에서 제거`}
                                  title="목록에서 제거"
                                  onClick={() => handleRemoveHostFile(f.fileId)}
                                >
                                  제거
                                </button>
                              )}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </section>

                <section className="tb-card tool-floating-drop-transfer-panel">
                  <div className="tool-floating-drop-panel-header">
                    <h2>
                      실시간 전송 상태 및 연결 경로
                      {activeTransferList.length > 0 && ` (${activeTransferList.length})`}
                    </h2>
                    <span className="tool-floating-drop-license-tag" title="services/pairdrop/LICENSE (GPL-3.0-only)">
                      PairDrop P2P · 372814cf
                    </span>
                  </div>

                  {activeTransferList.length === 0 && completedDownloads.length === 0 ? (
                    <div className="tool-floating-drop-empty-list">
                      아직 시작된 파일 전송이 없습니다. 동료가 요청하고 호스트가 승인하면 실시간 P2P 진행률이 여기에 기록됩니다.
                    </div>
                  ) : (
                    <div className="tool-floating-drop-transfer-scroll">
                      {completedDownloads.length > 0 && (
                        <div className="tool-floating-drop-completed-strip">
                          {completedDownloads.map((d) => (
                            <a key={d.claimId} href={d.blobUrl} download={d.fileName} className="tool-floating-drop-completed-pill">
                              💾 {d.fileName} ({formatBytes(d.fileSize)}) 다시 저장
                            </a>
                          ))}
                        </div>
                      )}
                      {activeTransferList.map((t) => (
                        <div key={t.claimId} className="tool-floating-drop-transfer-row">
                          <div className="tool-floating-drop-transfer-top">
                            <strong className="tool-floating-drop-transfer-name" title={t.fileName || t.fileId}>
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

                          <div className="tool-floating-drop-transfer-meta">
                            {transportLabel(t.transport)}
                            {t.totalBytes > 0 && (
                              <> · {formatBytes(t.bytesTransferred || 0)} / {formatBytes(t.totalBytes)}</>
                            )}
                            {t.sha256Verified && ' · SHA-256 일치 ✓'}
                          </div>

                          <progress className="tool-floating-drop-progress" max={100} value={t.percent || 0} aria-label="전송 진행률" />

                          {t.error && <div className="tool-floating-drop-transfer-err">{t.error}</div>}
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              </div>
            </div>
          )}
        </>
      )}
    </div>
    </ToolLayout>
  );
}
