import { cpSync, existsSync, mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const SERVICE_DIR = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const UPSTREAM_DIR = resolve(SERVICE_DIR, '../../upstreams/PairDrop');

if (!existsSync(UPSTREAM_DIR)) {
  console.error('Upstream PairDrop not found at', UPSTREAM_DIR);
  process.exit(1);
}

// Copy GPL-3.0 license and third-party notices
cpSync(resolve(UPSTREAM_DIR, 'LICENSE'), resolve(SERVICE_DIR, 'LICENSE'));
if (existsSync(resolve(UPSTREAM_DIR, 'licenses'))) {
  cpSync(resolve(UPSTREAM_DIR, 'licenses'), resolve(SERVICE_DIR, 'licenses'), { recursive: true });
}

// Copy unmodified upstream helper & client networking scripts (`network.js`, `util.js`, `libs/*`)
mkdirSync(resolve(SERVICE_DIR, 'server/upstream'), { recursive: true });
cpSync(resolve(UPSTREAM_DIR, 'server/helper.js'), resolve(SERVICE_DIR, 'server/upstream/helper.js'));

mkdirSync(resolve(SERVICE_DIR, 'public/scripts'), { recursive: true });
for (const f of ['network.js', 'util.js', 'browser-tabs-connector.js', 'persistent-storage.js']) {
  cpSync(resolve(UPSTREAM_DIR, 'public/scripts', f), resolve(SERVICE_DIR, 'public/scripts', f));
}
cpSync(resolve(UPSTREAM_DIR, 'public/scripts/libs'), resolve(SERVICE_DIR, 'public/scripts/libs'), { recursive: true });

console.log('[pairdrop] Synced upstream GPL-3.0 LICENSE, helper.js, and client network.js/util.js');
