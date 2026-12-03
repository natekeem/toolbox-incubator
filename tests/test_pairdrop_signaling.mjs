// Automated signaling & security tests for standalone PairDrop corporate extensions
import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const requireFromPd = createRequire(resolve(ROOT, 'services/pairdrop/package.json'));
const WebSocket = requireFromPd('ws');

const TEST_PORT = 3099;
const TEST_SECRET = crypto.randomBytes(32).toString('hex');

function signAssertion(user, expOffsetSec = 120) {
  const now = Math.floor(Date.now() / 1000);
  const payload = {
    iss: 'toolbox-bff',
    aud: 'pairdrop-service',
    sub: user.id,
    name: user.name,
    dept: user.dept,
    role: user.role || 'employee',
    iat: now,
    exp: now + expOffsetSec,
  };
  const body = Buffer.from(JSON.stringify(payload), 'utf8').toString('base64url');
  const sig = crypto.createHmac('sha256', TEST_SECRET).update(body, 'ascii').digest('base64url');
  return `${body}.${sig}`;
}

function connectPeer(user) {
  const inbox = [];
  const waiters = [];
  const headers = user ? { 'X-ToolBox-Assertion': signAssertion(user), 'X-Forwarded-For': '198.51.100.40' } : {};
  const ws = new WebSocket(`ws://127.0.0.1:${TEST_PORT}/server?webrtc_supported=true`, { headers });

  ws.on('message', (raw) => {
    const msg = JSON.parse(raw.toString());
    const wIdx = waiters.findIndex((w) => w.pred(msg));
    if (wIdx !== -1) {
      const w = waiters.splice(wIdx, 1)[0];
      clearTimeout(w.timer);
      w.resolve(msg);
      return;
    }
    inbox.push(msg);
  });

  const nextMsg = (pred, timeoutMs = 4000) => {
    const idx = inbox.findIndex(pred);
    if (idx !== -1) return Promise.resolve(inbox.splice(idx, 1)[0]);
    return new Promise((resolveP, rejectP) => {
      const timer = setTimeout(() => rejectP(new Error('Timeout waiting for WS message')), timeoutMs);
      waiters.push({ pred, resolve: resolveP, timer });
    });
  };

  return new Promise((resolveOpen, rejectOpen) => {
    ws.once('open', () => resolveOpen({ ws, inbox, nextMsg, send: (obj) => ws.send(JSON.stringify(obj)) }));
    ws.once('close', (code) => rejectOpen(new Error(`Closed early: ${code}`)));
    ws.once('error', rejectOpen);
  });
}

test('PairDrop standalone service enforces SSO assertions, blocks global IP discovery, isolates rooms, rate-limits codes, and destroys room on host exit', async (t) => {
  const proc = spawn('node', ['server/index.js', '--localhost-only'], {
    cwd: resolve(ROOT, 'services/pairdrop'),
    env: {
      ...process.env,
      PORT: String(TEST_PORT),
      PAIRDROP_ASSERTION_SECRET: TEST_SECRET,
      PAIRDROP_HOST_GRACE_MS: '450',
      WS_FALLBACK: 'false',
    },
    stdio: 'pipe',
  });
  t.after(() => proc.kill());

  // Wait for /healthz
  for (let i = 0; i < 30; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${TEST_PORT}/healthz`);
      if (r.ok) break;
    } catch {}
    await new Promise((r) => setTimeout(r, 100));
  }

  // 1) Unauthenticated HTTP & WS must be rejected
  const unauthHttp = await fetch(`http://127.0.0.1:${TEST_PORT}/config`);
  assert.equal(unauthHttp.status, 401);
  await assert.rejects(() => connectPeer(null));

  // 2) Connect Host (User 1), Participant (User 2), and Uninvited Employee (Admin User) on same test IP
  const host = await connectPeer({ id: 'user1', name: 'User 1', dept: 'Team A' });
  const guest = await connectPeer({ id: 'user2', name: 'User 2', dept: 'Team B' });
  const outsider = await connectPeer({ id: 'admin', name: 'Admin User', dept: 'Platform Ops' });
  t.after(() => {
    host.ws.close();
    guest.ws.close();
    outsider.ws.close();
  });

  await host.nextMsg((m) => m.type === 'display-name');
  await guest.nextMsg((m) => m.type === 'display-name');
  await outsider.nextMsg((m) => m.type === 'display-name');

  // Attempt global `join-ip-room` — must NOT discover any peers!
  host.send({ type: 'join-ip-room' });
  guest.send({ type: 'join-ip-room' });
  await new Promise((r) => setTimeout(r, 200));
  assert.equal(host.inbox.some((m) => m.type === 'peers' || m.type === 'peer-joined'), false);

  // 3) Host creates private room & publishes metadata (while rejecting raw bytes)
  host.send({ type: 'fd-create-room' });
  const created = await host.nextMsg((m) => m.type === 'fd-room-created');
  assert.ok(created.room.roomToken.length >= 32);
  assert.match(created.room.joinCode, /^[A-Z0-9]{4}-[A-Z0-9]{4}$/);
  assert.equal(created.room.autoApprove, false);

  // Reject manifest containing file bytes
  host.send({
    type: 'fd-publish-manifest',
    files: [{ fileId: 'bad1', name: 'secret.bin', size: 10, bytes: 'AABBCC' }],
  });
  const manifestErr = await host.nextMsg((m) => m.type === 'fd-error');
  assert.equal(manifestErr.code, 'MANIFEST_INVALID');

  // Valid metadata-only manifest
  host.send({
    type: 'fd-publish-manifest',
    files: [
      { fileId: 'f1', name: '설계서.pdf', size: 1048576, mime: 'application/pdf', sha256: 'a'.repeat(64) },
      { fileId: 'f2', name: '데이터.xlsx', size: 524288, mime: 'application/vnd.ms-excel', sha256: 'b'.repeat(64) },
    ],
  });
  await host.nextMsg((m) => m.type === 'fd-manifest-updated');

  // Outsider must NOT receive host's manifest
  assert.equal(outsider.inbox.some((m) => m.type === 'fd-manifest-updated'), false);

  // 4) Outsider brute-forces 5 wrong codes -> 6th attempt hits RATE_LIMIT
  for (let k = 0; k < 5; k++) {
    outsider.send({ type: 'fd-join-room', joinCode: `ZZZZ-ZZZ${k + 2}` });
    const err = await outsider.nextMsg((m) => m.type === 'fd-error');
    assert.equal(err.code, 'INVALID_ROOM');
  }
  outsider.send({ type: 'fd-join-room', joinCode: created.room.joinCode });
  const rateErr = await outsider.nextMsg((m) => m.type === 'fd-error');
  assert.equal(rateErr.code, 'RATE_LIMIT');

  // 5) Late-joining Guest joins via joinCode and immediately sees existing 2 files!
  guest.send({ type: 'fd-join-room', joinCode: created.room.joinCode });
  const joined = await guest.nextMsg((m) => m.type === 'fd-room-joined');
  assert.equal(joined.room.files.length, 2);
  assert.equal(joined.room.files[0].name, '설계서.pdf');

  // 6) Guest requests claim -> Host sees pending request -> Rejects first, Approves second
  guest.send({ type: 'fd-claim-request', fileId: 'f1' });
  const req1 = await host.nextMsg((m) => m.type === 'fd-claim-requested');
  assert.equal(req1.autoApprove, false);
  assert.ok(req1.claim.requesterName.includes('User 2'));

  host.send({ type: 'fd-claim-decision', claimId: req1.claim.claimId, approved: false, reason: '검토 중' });
  const dec1 = await guest.nextMsg((m) => m.type === 'fd-claim-decision');
  assert.equal(dec1.approved, false);

  guest.send({ type: 'fd-claim-request', fileId: 'f2' });
  const req2 = await host.nextMsg((m) => m.type === 'fd-claim-requested');
  host.send({ type: 'fd-claim-decision', claimId: req2.claim.claimId, approved: true });
  const dec2 = await guest.nextMsg((m) => m.type === 'fd-claim-decision');
  assert.equal(dec2.approved, true);
  assert.equal(dec2.fileId, 'f2');

  // 7) Host tab closes unexpectedly -> Guest receives reconnecting notice, then room auto-destroys after grace period
  host.ws.close();
  const reconnecting = await guest.nextMsg((m) => m.type === 'fd-host-reconnecting');
  assert.equal(reconnecting.graceMs, 450);

  const closed = await guest.nextMsg((m) => m.type === 'fd-room-closed');
  assert.equal(closed.reason, 'host-disconnected');

  // Joining closed room with old roomToken must fail
  const latePeer = await connectPeer({ id: 'user2', name: 'User 2', dept: 'Team B' });
  t.after(() => latePeer.ws.close());
  await latePeer.nextMsg((m) => m.type === 'display-name');
  latePeer.send({ type: 'fd-join-room', roomToken: created.room.roomToken });
  const expiredErr = await latePeer.nextMsg((m) => m.type === 'fd-error');
  assert.equal(expiredErr.code, 'INVALID_ROOM');
});
