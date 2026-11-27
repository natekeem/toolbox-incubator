import {WebSocketServer} from "ws";
import Peer from "./peer.js";
import {hasher} from "./upstream/helper.js";
import {verifyToolBoxAssertion} from "./sso-guard.js";
import ShareRoomManager from "./share-room-manager.js";

export default class PairDropWsServer {

    constructor(server, conf) {
        this._conf = conf;
        this._rooms = {}; // { roomId: { [peerId]: Peer } }
        this._keepAliveTimers = {};

        this._shareRooms = new ShareRoomManager({
            ttlMs: conf.roomTtlMs || 2 * 3600 * 1000,
            hostGraceMs: conf.hostGraceMs || 15000,
            maxFileBytes: conf.maxFileBytes || 100 * 1024 * 1024,
            sendFn: (peer, msg) => this._send(peer, msg),
            onJoinPairDropRoom: (peer, roomId) => this._joinPublicRoom(peer, roomId),
            onLeavePairDropRoom: (peer, roomId) => {
                if (peer.publicRoomId === roomId) {
                    this._leavePublicRoom(peer, true);
                }
            },
        });

        this._wss = new WebSocketServer({
            server,
            maxPayload: conf.wsFallback ? 2 * 1024 * 1024 : 256 * 1024,
            verifyClient: (info, cb) => {
                const ssoUser = verifyToolBoxAssertion(info.req.headers["x-toolbox-assertion"]);
                if (!ssoUser) {
                    cb(false, 401, "Unauthorized: SSO assertion required");
                    return;
                }
                info.req.ssoUser = ssoUser;
                cb(true);
            },
        });

        this._wss.on("connection", (socket, request) => {
            const ssoUser = request.ssoUser || verifyToolBoxAssertion(request.headers["x-toolbox-assertion"]);
            if (!ssoUser) {
                socket.close(1008, "SSO assertion required");
                return;
            }
            this._onConnection(new Peer(socket, request, conf, ssoUser));
        });
    }

    _onConnection(peer) {
        peer.socket.on("message", (message) => this._onMessage(peer, message));
        peer.socket.on("close", () => this._disconnect(peer));
        peer.socket.onerror = (e) => console.error(e);

        this._keepAlive(peer);

        this._send(peer, {
            type: "ws-config",
            wsConfig: {
                rtcConfig: this._conf.rtcConfig,
                wsFallback: this._conf.wsFallback,
            },
        });

        this._send(peer, {
            type: "display-name",
            displayName: peer.name.displayName,
            deviceName: peer.name.deviceName,
            peerId: peer.id,
            peerIdHash: hasher.hashCodeSalted(peer.id),
            ssoUser: peer.ssoUser,
        });
    }

    _onMessage(sender, rawMessage) {
        let message;
        try {
            message = JSON.parse(rawMessage);
        } catch {
            return;
        }

        switch (message.type) {
            case "disconnect":
                this._disconnect(sender);
                break;
            case "pong":
                this._setKeepAliveTimerToNow(sender);
                break;
            case "join-ip-room":
                // Corporate policy: global IP auto-discovery is strictly disabled!
                if (!this._conf.disableIpRoom) {
                    this._joinRoom(sender, "ip", sender.ip);
                }
                break;
            // ---- Custom Floating Drop Share Room Extensions ----
            case "fd-create-room":
                this._shareRooms.createRoom(sender);
                break;
            case "fd-join-room":
                this._shareRooms.joinRoom(sender, message);
                break;
            case "fd-leave-room":
                this._shareRooms.leaveCurrentRoom(sender, "left");
                break;
            case "fd-close-room":
                this._shareRooms.closeRoomByHost(sender);
                break;
            case "fd-publish-manifest":
                this._shareRooms.publishManifest(sender, message.files);
                break;
            case "fd-set-auto-approve":
                this._shareRooms.setAutoApprove(sender, message.autoApprove);
                break;
            case "fd-claim-request":
                this._shareRooms.requestClaim(sender, message);
                break;
            case "fd-claim-decision":
                this._shareRooms.decideClaim(sender, message);
                break;
            case "fd-transfer-queued":
            case "fd-transfer-starting":
            case "fd-transfer-verified":
            case "fd-transfer-cancelled":
                this._shareRooms.relayRoomControl(sender, message);
                break;
            // ---- Upstream PairDrop WebRTC Signaling & Optional Approved WS Relay ----
            case "signal":
                this._signalAndRelay(sender, message);
                break;
            case "request":
            case "header":
            case "partition":
            case "partition-received":
            case "progress":
            case "files-transfer-response":
            case "file-transfer-complete":
            case "message-transfer-complete":
            case "text":
            case "display-name-changed":
            case "ws-chunk":
                if (this._conf.wsFallback) {
                    this._signalAndRelay(sender, message);
                }
                break;
        }
    }

    _signalAndRelay(sender, message) {
        const room = message.roomType === "ip" ? sender.ip : message.roomId;
        if (message.to && Peer.isValidUuid(message.to) && this._rooms[room]) {
            const recipient = this._rooms[room][message.to];
            if (!recipient) return;
            delete message.to;
            message.sender = {
                id: sender.id,
                rtcSupported: sender.rtcSupported,
            };
            this._send(recipient, message);
        }
    }

    _disconnect(sender) {
        if (sender._disconnected) return;
        sender._disconnected = true;

        this._cancelKeepAlive(sender);
        delete this._keepAliveTimers[sender.id];

        this._shareRooms.onPeerDisconnected(sender);
        this._leavePublicRoom(sender, true);

        try {
            sender.socket.terminate();
        } catch {}
    }

    _joinPublicRoom(peer, publicRoomId) {
        this._leavePublicRoom(peer);
        this._joinRoom(peer, "public-id", publicRoomId);
        peer.publicRoomId = publicRoomId;
    }

    _leavePublicRoom(peer, disconnect = false) {
        if (!peer.publicRoomId) return;
        const roomId = peer.publicRoomId;
        peer.publicRoomId = null;
        this._leaveRoom(peer, "public-id", roomId, disconnect);
    }

    _joinRoom(peer, roomType, roomId) {
        if (this._rooms[roomId] && this._rooms[roomId][peer.id]) {
            this._leaveRoom(peer, roomType, roomId);
        }
        if (!this._rooms[roomId]) {
            this._rooms[roomId] = {};
        }
        // Notify existing room peers & send existing peers list to newcomer (upstream PairDrop contract)
        const otherPeers = [];
        for (const otherPeerId in this._rooms[roomId]) {
            const otherPeer = this._rooms[roomId][otherPeerId];
            otherPeers.push(otherPeer.getInfo());
            this._send(otherPeer, {
                type: "peer-joined",
                peer: peer.getInfo(),
                roomType,
                roomId,
            });
        }
        this._send(peer, {
            type: "peers",
            peers: otherPeers,
            roomType,
            roomId,
        });
        this._rooms[roomId][peer.id] = peer;
    }

    _leaveRoom(peer, roomType, roomId, disconnect = true) {
        if (!this._rooms[roomId] || !this._rooms[roomId][peer.id]) return;
        delete this._rooms[roomId][peer.id];

        if (Object.keys(this._rooms[roomId]).length === 0) {
            delete this._rooms[roomId];
        } else {
            for (const otherId in this._rooms[roomId]) {
                this._send(this._rooms[roomId][otherId], {
                    type: "peer-left",
                    peerId: peer.id,
                    roomType,
                    roomId,
                    disconnect,
                });
            }
        }
    }

    _send(peer, message) {
        if (!peer || !peer.socket || peer.socket.readyState !== 1) return;
        peer.socket.send(JSON.stringify(message));
    }

    _keepAlive(peer) {
        this._cancelKeepAlive(peer);
        const timeout = 30000;
        if (!this._keepAliveTimers[peer.id]) {
            this._keepAliveTimers[peer.id] = { lastBeat: Date.now(), timer: null };
        }
        if (Date.now() - this._keepAliveTimers[peer.id].lastBeat > 2 * timeout) {
            this._disconnect(peer);
            return;
        }
        this._send(peer, { type: "ping" });
        this._keepAliveTimers[peer.id].timer = setTimeout(() => this._keepAlive(peer), timeout);
    }

    _setKeepAliveTimerToNow(peer) {
        if (this._keepAliveTimers[peer.id]) {
            this._keepAliveTimers[peer.id].lastBeat = Date.now();
        }
    }

    _cancelKeepAlive(peer) {
        if (this._keepAliveTimers[peer.id]?.timer) {
            clearTimeout(this._keepAliveTimers[peer.id].timer);
        }
    }
}
