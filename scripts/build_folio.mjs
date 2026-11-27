import { cpSync, mkdirSync, rmSync } from 'node:fs';
import { execSync } from 'node:child_process';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const FOLIO_DIR = resolve(ROOT, 'upstreams/folio');
const TARGET_DIR = resolve(ROOT, 'tool-box/public/tool-integrations/pdf-write');

console.log('[build_folio] Building Folio with Noto Sans KR subset support...');
execSync('npm run build', { cwd: FOLIO_DIR, stdio: 'inherit' });

rmSync(TARGET_DIR, { recursive: true, force: true });
mkdirSync(TARGET_DIR, { recursive: true });
cpSync(resolve(FOLIO_DIR, 'dist'), TARGET_DIR, { recursive: true });
cpSync(resolve(FOLIO_DIR, 'LICENSE'), resolve(TARGET_DIR, 'LICENSE-Folio-MIT.txt'));
console.log('[build_folio] Synced static build to', TARGET_DIR);
