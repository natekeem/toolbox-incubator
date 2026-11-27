import crypto from "crypto";
import parser from "ua-parser-js";
import {animals, colors, uniqueNamesGenerator} from "unique-names-generator";
import {cyrb53, hasher} from "./upstream/helper.js";

export default class Peer {

    constructor(socket, request, conf, ssoUser = null) {
        this.conf = conf;
        this.socket = socket;
        this.ssoUser = ssoUser;

        this._setIP(request);
        this._setPeerId(request);
        this._setRtcSupported(request);
        this._setName(request);

        this.requestRate = 0;
        this.roomSecrets = [];
        this.pairKey = null;
        this.publicRoomId = null;
        this.shareRoomId = null;
    }

    rateLimitReached() {
        if (this.requestRate >= 10) {
            return true;
        }
        this.requestRate += 1;
        setTimeout(() => this.requestRate -= 1, 10000);
        return false;
    }

    _setIP(request) {
        if (request.headers['x-forwarded-for']) {
            this.ip = request.headers['x-forwarded-for'].split(/\s*,\s*/)[0];
        } else {
            this.ip = request.socket.remoteAddress ?? '';
        }
        if (this.ip.substring(0, 7) === "::ffff:") {
            this.ip = this.ip.substring(7);
        }
        // NOTE: Unlike upstream PairDrop, we do NOT merge all corporate RFC1918 IPs into a shared room,
        // because global IP auto-discovery is disabled (`disableIpRoom = true`) per corporate security policy.
    }

    _setPeerId(request) {
        const searchParams = new URL(request.url, "http://server").searchParams;
        let peerId = searchParams.get('peer_id');
        let peerIdHash = searchParams.get('peer_id_hash');
        if (peerId && Peer.isValidUuid(peerId) && this.isPeerIdHashValid(peerId, peerIdHash)) {
            this.id = peerId;
        } else {
            this.id = crypto.randomUUID();
        }
    }

    _setRtcSupported(request) {
        const searchParams = new URL(request.url, "http://server").searchParams;
        this.rtcSupported = searchParams.get('webrtc_supported') === "true";
    }

    _setName(req) {
        const ua = parser(req.headers['user-agent']);
        let deviceName = '';
        if (ua.os && ua.os.name) {
            deviceName = ua.os.name.replace('Mac OS', 'Mac') + ' ';
        }
        deviceName += ua.device.model ? ua.device.model : (ua.browser.name || 'Browser');

        const fallbackName = uniqueNamesGenerator({
            length: 2,
            separator: ' ',
            dictionaries: [colors, animals],
            style: 'capital',
            seed: cyrb53(this.id)
        });

        const displayName = this.ssoUser
            ? `${this.ssoUser.name}${this.ssoUser.dept ? ` (${this.ssoUser.dept})` : ''}`
            : fallbackName;

        this.name = {
            model: ua.device.model,
            os: ua.os.name,
            browser: ua.browser.name,
            type: ua.device.type,
            deviceName: deviceName.trim(),
            displayName,
            userId: this.ssoUser?.id || '',
            dept: this.ssoUser?.dept || '',
        };
    }

    getInfo() {
        return {
            id: this.id,
            name: this.name,
            rtcSupported: this.rtcSupported
        };
    }

    static isValidUuid(uuid) {
        return /^([0-9]|[a-f]){8}-(([0-9]|[a-f]){4}-){3}([0-9]|[a-f]){12}$/.test(uuid);
    }

    isPeerIdHashValid(peerId, peerIdHash) {
        return peerIdHash === hasher.hashCodeSalted(peerId);
    }

    addRoomSecret(roomSecret) {
        if (!this.roomSecrets.includes(roomSecret)) {
            this.roomSecrets.push(roomSecret);
        }
    }

    removeRoomSecret(roomSecret) {
        this.roomSecrets = this.roomSecrets.filter(s => s !== roomSecret);
    }
}
