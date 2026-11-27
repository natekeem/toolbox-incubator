# PairDrop Corporate Modifications Notice (GPL-3.0 Compliance)

- **Upstream Repository**: https://github.com/schlagmichdoch/PairDrop
- **Upstream Version / Tag**: `v1.11.3`
- **Upstream Commit SHA**: `372814cf19d13dcc77300b23f4ff9f638458bb42`
- **License**: GNU General Public License v3.0 (`LICENSE`)
- **Modification Date**: 2026-11-28

## Separation & License Boundary
This directory (`services/pairdrop/`) is operated as a **separate standalone Node.js process** (`127.0.0.1:3009`) behind the corporate reverse proxy and is not statically linked or bundled into proprietary `tool-box` / `tool-box-ad` application binaries. Under GPL-3.0, the complete source code of this modified PairDrop service (including `LICENSE` and this `MODIFICATIONS.md` notice) must remain available to internal recipients/users to whom the service client scripts are conveyed.

## Summary of Custom Extensions Over Upstream PairDrop `v1.11.3`
Upstream PairDrop provides WebSocket signaling, IP/public/paired rooms, and WebRTC `RTCPeer` (`FileChunker` / `FileDigester`) transfer primitives. The following features are **custom corporate extensions** added for Tool Box `Floating Drop` and are NOT default upstream PairDrop behaviors:

1. **Global Corporate IP Auto-Discovery Disabled (`DISABLE_IP_ROOM=true`)**:
   - Upstream PairDrop maps all RFC1918 private IPs (`10.x`, `172.16-31.x`, `192.168.x`) into `'127.0.0.1'` and automatically joins every user into a shared IP room.
   - Modified `ws-server.js` disables `join-ip-room` by default so files and devices are NEVER visible to all employees.
2. **Tool Box SSO Assertion Verification (`server/sso-guard.js`)**:
   - Rejects any HTTP or WebSocket request lacking a valid HMAC-SHA256 signed `X-ToolBox-Assertion` header from the Tool Box reverse proxy.
   - Binds each `Peer` display name to the verified employee identity (`name`, `dept`).
3. **Intranet-Safe Default `RTC_CONFIG` & `WS_FALLBACK=false`**:
   - Defaults to `rtc_config.intranet.json` (`iceServers: []`) so unapproved external Google STUN (`stun.l.google.com:19302`) is never contacted unless explicitly configured by infra/security.
   - Keeps `WS_FALLBACK=false` by default so file bytes never traverse the server without explicit security approval.
4. **Ephemeral Host-Owned Share Room & Claim/Approve Signaling (`server/share-room-manager.js`, `public/scripts/floating-drop-engine.js`)**:
   - Host room creation (`192-bit` random `roomToken` + rate-limited `XXXX-XXXX` invite code + TTL).
   - Metadata-only file manifest broadcast (`name`, `size`, `mime`, `sha256` — **zero file bytes uploaded to server**), synced automatically to late joiners.
   - Participant `가져가기` (`fd-claim-request`) -> Host per-request approval (`fd-claim-decision`, or explicit host opt-in `autoApprove`) -> triggers upstream `RTCPeer.requestFileTransfer()` over `RTCDataChannel`.
   - Immediate room/manifest destruction on Host `공유 종료` (`fd-close-room`) or after a short reconnect grace period (`PAIRDROP_HOST_GRACE_MS`, default 15s) when Host's tab/browser closes.
