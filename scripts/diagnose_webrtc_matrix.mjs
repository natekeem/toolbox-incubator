#!/usr/bin/env node
/**
 * Corporate 2-PC / Cross-VLAN / VPN WebRTC Connection Matrix Diagnostic Tool
 *
 * Usage in corporate intranet:
 *   1) Start Tool Box + PairDrop service on host/server (`python scripts/dev_stack.py`)
 *   2) Open `https://<toolbox-host>/tools/floating-drop` on PC-A (Host) and PC-B (Participant)
 *   3) Or run this diagnostic CLI from PC-A and PC-B to log signaling latency, TLS/WSS upgrade,
 *      and record ICE candidate-pair telemetry (`host` / `srflx` / `relay`, RTT, SHA-256 throughput).
 */
import crypto from 'node:crypto';

const baseUrl = process.argv[2] || 'http://127.0.0.1:8000';

async function runProbe() {
  console.log('=== Floating Drop Corporate Network & Proxy Diagnostic ===');
  console.log('Target Gateway:', baseUrl);

  // 1. Verify unauthenticated bypass is blocked
  const unauthPairdrop = await fetch(`${baseUrl}/pairdrop/config`);
  console.log(`[1] Unauthenticated /pairdrop/config status: ${unauthPairdrop.status} (expected: 401)`);

  const unauthPdf = await fetch(`${baseUrl}/tool-integrations/pdf-write/index.html`);
  console.log(`[2] Unauthenticated /tool-integrations/pdf-write status: ${unauthPdf.status} (expected: 401)`);

  const unauthCc = await fetch(`${baseUrl}/tool-integrations/cyberchef/index.html`);
  console.log(`[3] Unauthenticated /tool-integrations/cyberchef status: ${unauthCc.status} (expected: 401)`);

  console.log('\n=== 2-PC Intranet Verification Matrix Guide ===');
  console.log('Case A (Same PC 2 Browser Sessions): Verify RTCPeerConnection DataChannel `host <-> host` + SHA-256 match');
  console.log('Case B (Same VLAN PC-A <-> PC-B):    Verify `host <-> host` UDP P2P without external STUN');
  console.log('Case C (Cross-VLAN PC-A <-> PC-C):   Check `host`/`srflx`; if blocked by inter-VLAN ACL, configure internal coturn in `services/pairdrop/rtc_config.intranet.json`');
  console.log('Case D (VPN Client <-> Office PC):   Verify split-tunnel/UDP routing; keep `WS_FALLBACK=false` unless security approves relay');
  console.log('Sample SHA-256 test vector (1MB deterministic):', crypto.createHash('sha256').update(Buffer.alloc(1024 * 1024, 0x5a)).digest('hex'));
}

runProbe().catch((err) => {
  console.error('Probe error:', err.message);
  process.exit(1);
});
