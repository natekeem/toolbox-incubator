import crypto from "node:crypto";

const CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; // unambiguous uppercase alphanumeric
const MAX_FILES_PER_ROOM = 500;
const MAX_FILE_BYTES_DEFAULT = 100 * 1024 * 1024; // 100 MB test/policy guard (configurable)

function generateJoinCode() {
    const bytes = crypto.randomBytes(8);
    let out = "";
    for (let i = 0; i < 8; i++) {
        out += CODE_ALPHABET[bytes[i] % CODE_ALPHABET.length];
        if (i === 3) out += "-";
    }
    return out; // e.g., K7MP-4X9Q (~40 bits entropy + SSO auth + strict attempt rate limit)
}

export default class ShareRoomManager {
    constructor({ ttlMs = 2 * 3600 * 1000, hostGraceMs = 15000, maxFileBytes = MAX_FILE_BYTES_DEFAULT, sendFn, onJoinPairDropRoom, onLeavePairDropRoom }) {
        this.ttlMs = ttlMs;
        this.hostGraceMs = hostGraceMs;
        this.maxFileBytes = maxFileBytes;
        this._send = sendFn;
        this._joinPdRoom = onJoinPairDropRoom;
        this._leavePdRoom = onLeavePairDropRoom;

        this.roomsById = new Map();     // internalRoomId -> roomRecord
        this.tokenIndex = new Map();    // roomToken -> internalRoomId
        this.codeIndex = new Map();     // normalizedJoinCode -> internalRoomId
        this.joinFailures = new Map();  // actorKey -> { count, resetAt }
    }

    _actorKey(peer) {
        return peer.ssoUser?.id || peer.ip || peer.id;
    }

    _checkJoinRateLimit(peer) {
        const key = this._actorKey(peer);
        const now = Date.now();
        const rec = this.joinFailures.get(key);
        if (rec && rec.resetAt > now && rec.count >= 5) {
            return false;
        }
        return true;
    }

    _recordJoinFailure(peer) {
        const key = this._actorKey(peer);
        const now = Date.now();
        const rec = this.joinFailures.get(key);
        if (!rec || rec.resetAt <= now) {
            this.joinFailures.set(key, { count: 1, resetAt: now + 5 * 60 * 1000 });
        } else {
            rec.count += 1;
        }
    }

    _sanitizeManifest(rawFiles) {
        if (!Array.isArray(rawFiles)) return [];
        const out = [];
        for (const f of rawFiles.slice(0, MAX_FILES_PER_ROOM)) {
            if (!f || typeof f !== "object") continue;
            // Strictly metadata ONLY — reject if raw bytes/chunks were mistakenly sent
            if ("bytes" in f || "chunk" in f || "dataUrl" in f || "blob" in f) {
                throw new Error("파일 본문 데이터는 시그널링 서버로 업로드할 수 없습니다.");
            }
            const size = Number(f.size || 0);
            if (!Number.isFinite(size) || size < 0 || size > this.maxFileBytes) {
                throw new Error(`허용 파일 용량 한도(${Math.round(this.maxFileBytes / 1048576)}MB)를 초과했거나 잘못된 크기입니다.`);
            }
            const safeName = String(f.name || "unnamed").replace(/[\u0000-\u001f<>:"/\\|?*]/g, "_").slice(0, 180);
            out.push({
                fileId: String(f.fileId || crypto.randomUUID()).slice(0, 64),
                name: safeName,
                size,
                mime: String(f.mime || "application/octet-stream").slice(0, 120),
                sha256: typeof f.sha256 === "string" && /^[a-f0-9]{64}$/i.test(f.sha256) ? f.sha256.toLowerCase() : "",
            });
        }
        return out;
    }

    _serializeRoomState(room) {
        const members = [];
        for (const p of room.members.values()) {
            members.push({
                peerId: p.id,
                displayName: p.name.displayName,
                deviceName: p.name.deviceName,
                userId: p.ssoUser?.id || "",
                dept: p.ssoUser?.dept || "",
                isHost: p.id === room.hostPeerId,
            });
        }
        return {
            roomId: room.internalRoomId,
            roomToken: room.roomToken,
            joinCode: room.joinCode,
            hostPeerId: room.hostPeerId,
            hostUser: room.hostUser,
            hostConnected: room.hostConnected,
            autoApprove: room.autoApprove,
            expiresAt: room.expiresAt,
            files: room.filesManifest,
            members,
        };
    }

    _broadcast(room, msg, excludePeerId = null) {
        for (const p of room.members.values()) {
            if (p.id === excludePeerId) continue;
            this._send(p, msg);
        }
    }

    createRoom(hostPeer) {
        this.leaveCurrentRoom(hostPeer, "switched-room");

        const internalRoomId = "fd_" + crypto.randomBytes(16).toString("hex");
        const roomToken = crypto.randomBytes(24).toString("base64url"); // 192-bit token
        let joinCode;
        do {
            joinCode = generateJoinCode();
        } while (this.codeIndex.has(joinCode.replace(/-/g, "")));

        const normalizedCode = joinCode.replace(/-/g, "");
        const expiresAt = Date.now() + this.ttlMs;

        const room = {
            internalRoomId,
            roomToken,
            joinCode,
            normalizedCode,
            hostPeerId: hostPeer.id,
            hostUserId: hostPeer.ssoUser?.id || hostPeer.id,
            hostUser: {
                id: hostPeer.ssoUser?.id || "",
                name: hostPeer.name.displayName,
                dept: hostPeer.ssoUser?.dept || "",
            },
            hostConnected: true,
            hostGraceTimer: null,
            ttlTimer: setTimeout(() => this.destroyRoom(internalRoomId, "room-expired"), this.ttlMs),
            autoApprove: false,
            filesManifest: [],
            claims: new Map(), // claimId -> { claimId, fileId, requesterPeerId, status }
            members: new Map([[hostPeer.id, hostPeer]]),
            expiresAt,
        };

        this.roomsById.set(internalRoomId, room);
        this.tokenIndex.set(roomToken, internalRoomId);
        this.codeIndex.set(normalizedCode, internalRoomId);

        hostPeer.shareRoomId = internalRoomId;
        this._joinPdRoom(hostPeer, internalRoomId);

        this._send(hostPeer, {
            type: "fd-room-created",
            room: this._serializeRoomState(room),
        });
    }

    joinRoom(peer, { roomToken, joinCode }) {
        if (!this._checkJoinRateLimit(peer)) {
            this._send(peer, {
                type: "fd-error",
                code: "RATE_LIMIT",
                message: "입장 코드 시도 횟수가 초과되었습니다. 5분 후 다시 시도해 주세요.",
            });
            return;
        }

        let internalRoomId = null;
        if (roomToken && typeof roomToken === "string") {
            internalRoomId = this.tokenIndex.get(roomToken.trim()) || null;
        } else if (joinCode && typeof joinCode === "string") {
            const norm = joinCode.toUpperCase().replace(/[^A-Z0-9]/g, "");
            internalRoomId = this.codeIndex.get(norm) || null;
        }

        const room = internalRoomId ? this.roomsById.get(internalRoomId) : null;
        if (!room || room.expiresAt <= Date.now()) {
            this._recordJoinFailure(peer);
            this._send(peer, {
                type: "fd-error",
                code: "INVALID_ROOM",
                message: "유효하지 않거나 이미 종료된 공유방입니다.",
            });
            return;
        }

        if (peer.shareRoomId && peer.shareRoomId !== internalRoomId) {
            this.leaveCurrentRoom(peer, "switched-room");
        }

        // Check if reconnecting host (same SSO userId when host was in grace period)
        if (!room.hostConnected && peer.ssoUser?.id && peer.ssoUser.id === room.hostUserId) {
            if (room.hostGraceTimer) {
                clearTimeout(room.hostGraceTimer);
                room.hostGraceTimer = null;
            }
            room.members.delete(room.hostPeerId);
            room.hostPeerId = peer.id;
            room.hostConnected = true;
            // Browser File handles do not survive full page reloads; clear stale manifest and prompt host
            room.filesManifest = [];
            room.members.set(peer.id, peer);
            peer.shareRoomId = internalRoomId;
            this._joinPdRoom(peer, internalRoomId);
            const state = this._serializeRoomState(room);
            this._send(peer, { type: "fd-room-joined", room: state, hostReconnectedNeedsReselect: true });
            this._broadcast(room, { type: "fd-room-updated", room: state }, peer.id);
            return;
        }

        room.members.set(peer.id, peer);
        peer.shareRoomId = internalRoomId;
        this._joinPdRoom(peer, internalRoomId);

        const state = this._serializeRoomState(room);
        this._send(peer, { type: "fd-room-joined", room: state });
        this._broadcast(room, { type: "fd-room-updated", room: state }, peer.id);
    }

    publishManifest(peer, files) {
        const room = peer.shareRoomId ? this.roomsById.get(peer.shareRoomId) : null;
        if (!room || room.hostPeerId !== peer.id) {
            this._send(peer, { type: "fd-error", code: "FORBIDDEN", message: "방 호스트만 파일 목록을 게시할 수 있습니다." });
            return;
        }
        try {
            room.filesManifest = this._sanitizeManifest(files);
        } catch (err) {
            this._send(peer, { type: "fd-error", code: "MANIFEST_INVALID", message: err.message });
            return;
        }
        this._broadcast(room, {
            type: "fd-manifest-updated",
            files: room.filesManifest,
        });
    }

    setAutoApprove(peer, autoApprove) {
        const room = peer.shareRoomId ? this.roomsById.get(peer.shareRoomId) : null;
        if (!room || room.hostPeerId !== peer.id) return;
        room.autoApprove = Boolean(autoApprove);
        this._broadcast(room, {
            type: "fd-room-updated",
            room: this._serializeRoomState(room),
        });
    }

    requestClaim(requesterPeer, { fileId }) {
        const room = requesterPeer.shareRoomId ? this.roomsById.get(requesterPeer.shareRoomId) : null;
        if (!room) {
            this._send(requesterPeer, { type: "fd-error", code: "NO_ROOM", message: "참여 중인 공유방이 없습니다." });
            return;
        }
        if (!room.hostConnected) {
            this._send(requesterPeer, { type: "fd-error", code: "HOST_OFFLINE", message: "호스트 연결이 일시 중단되어 요청할 수 없습니다." });
            return;
        }
        const hostPeer = room.members.get(room.hostPeerId);
        if (!hostPeer || hostPeer.id === requesterPeer.id) return;

        const fileMeta = room.filesManifest.find(f => f.fileId === fileId);
        if (!fileMeta) {
            this._send(requesterPeer, { type: "fd-error", code: "FILE_NOT_FOUND", message: "호스트가 해당 파일 공유를 중지했습니다." });
            return;
        }

        const claimId = "clm_" + crypto.randomBytes(10).toString("hex");
        const claim = {
            claimId,
            fileId: fileMeta.fileId,
            fileName: fileMeta.name,
            fileSize: fileMeta.size,
            sha256: fileMeta.sha256,
            requesterPeerId: requesterPeer.id,
            requesterName: requesterPeer.name.displayName,
            requesterDept: requesterPeer.ssoUser?.dept || "",
            status: "pending",
            createdAt: Date.now(),
        };
        room.claims.set(claimId, claim);

        this._send(requesterPeer, { type: "fd-claim-ack", claim });
        this._send(hostPeer, {
            type: "fd-claim-requested",
            claim,
            autoApprove: room.autoApprove,
        });
    }

    decideClaim(hostPeer, { claimId, approved, reason = "" }) {
        const room = hostPeer.shareRoomId ? this.roomsById.get(hostPeer.shareRoomId) : null;
        if (!room || room.hostPeerId !== hostPeer.id) return;
        const claim = room.claims.get(claimId);
        if (!claim) return;

        claim.status = approved ? "approved" : "rejected";
        const requester = room.members.get(claim.requesterPeerId);
        if (requester) {
            this._send(requester, {
                type: "fd-claim-decision",
                claimId,
                fileId: claim.fileId,
                fileName: claim.fileName,
                sha256: claim.sha256,
                hostPeerId: hostPeer.id,
                approved: Boolean(approved),
                reason: String(reason || ""),
            });
        }
    }

    relayRoomControl(sender, msg) {
        // Relays queue position, transfer-starting, and SHA-256 verification status strictly inside the room
        const room = sender.shareRoomId ? this.roomsById.get(sender.shareRoomId) : null;
        if (!room || !msg.to) return;
        const target = room.members.get(msg.to);
        if (!target) return;
        this._send(target, {
            ...msg,
            fromPeerId: sender.id,
        });
    }

    closeRoomByHost(hostPeer) {
        const room = hostPeer.shareRoomId ? this.roomsById.get(hostPeer.shareRoomId) : null;
        if (!room || room.hostPeerId !== hostPeer.id) return;
        this.destroyRoom(room.internalRoomId, "host-closed");
    }

    onPeerDisconnected(peer) {
        if (!peer.shareRoomId) return;
        const room = this.roomsById.get(peer.shareRoomId);
        if (!room) {
            peer.shareRoomId = null;
            return;
        }

        if (room.hostPeerId === peer.id) {
            room.hostConnected = false;
            this._leavePdRoom(peer, room.internalRoomId);
            this._broadcast(
                room,
                {
                    type: "fd-host-reconnecting",
                    graceMs: this.hostGraceMs,
                    message: "호스트 연결이 끊어졌습니다. 재연결 대기 중이며 복구되지 않으면 공유방이 자동 종료됩니다.",
                },
                peer.id
            );
            room.hostGraceTimer = setTimeout(() => {
                this.destroyRoom(room.internalRoomId, "host-disconnected");
            }, this.hostGraceMs);
        } else {
            this.leaveCurrentRoom(peer, "peer-disconnected");
        }
    }

    leaveCurrentRoom(peer, reason = "left") {
        const roomId = peer.shareRoomId;
        if (!roomId) return;
        peer.shareRoomId = null;
        this._leavePdRoom(peer, roomId);

        const room = this.roomsById.get(roomId);
        if (!room) return;

        if (room.hostPeerId === peer.id) {
            this.destroyRoom(roomId, reason === "switched-room" ? "host-closed" : reason);
            return;
        }

        room.members.delete(peer.id);
        this._broadcast(room, {
            type: "fd-room-updated",
            room: this._serializeRoomState(room),
        });
    }

    destroyRoom(internalRoomId, reason = "host-closed") {
        const room = this.roomsById.get(internalRoomId);
        if (!room) return;

        if (room.ttlTimer) clearTimeout(room.ttlTimer);
        if (room.hostGraceTimer) clearTimeout(room.hostGraceTimer);

        this.roomsById.delete(internalRoomId);
        this.tokenIndex.delete(room.roomToken);
        this.codeIndex.delete(room.normalizedCode);
        room.filesManifest = [];
        room.claims.clear();

        for (const p of room.members.values()) {
            p.shareRoomId = null;
            this._leavePdRoom(p, internalRoomId);
            this._send(p, {
                type: "fd-room-closed",
                roomId: internalRoomId,
                reason,
            });
        }
        room.members.clear();
    }
}
