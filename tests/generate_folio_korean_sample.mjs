import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
const requireFromFolio = createRequire(new URL('../upstreams/folio/package.json', import.meta.url));
const { PDFDocument, StandardFonts } = requireFromFolio('pdf-lib');
import { bake, stampPages } from '../upstreams/folio/src/bake.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const fontLoader = async (fileName) => {
  if (fileName.startsWith('NotoSansKR-')) {
    return readFile(resolve(ROOT, 'assets/fonts/noto-sans-kr', fileName));
  }
  return readFile(resolve(ROOT, 'upstreams/folio/node_modules/dejavu-fonts-ttf/ttf', fileName));
};

const doc = await PDFDocument.create();
doc.addPage([595, 842]);
await stampPages(doc, [0], { text: '사내 문서 편집 검증 · {n}/{N}', pos: 'header-right', size: 10 }, fontLoader);
const outBytes = await bake(
  await doc.save(),
  [{
    items: [
      { type: 'text', x: 50, y: 80, size: 18, color: '#0f172a', text: '한글 테스트 가나다', font: StandardFonts.HelveticaBold },
      { type: 'text', x: 50, y: 120, size: 14, color: '#1e293b', text: '작성자: 김철수 · 일자: 2026년 11월 28일', font: StandardFonts.Helvetica },
      { type: 'text', x: 50, y: 155, size: 14, color: '#334155', text: '숫자·특수문자: !@#$%^&*() ₩12,500 [승인완료]', font: StandardFonts.Courier },
      { type: 'note', x: 50, y: 200, w: 22, h: 22, who: '김철수', text: '한글 스티키 노트 주석 검증' },
    ],
  }],
  fontLoader
);

await mkdir(resolve(ROOT, 'tests/artifacts'), { recursive: true });
const outPath = resolve(ROOT, 'tests/artifacts/folio_korean_verified.pdf');
await writeFile(outPath, outBytes);
console.log('Saved sample Korean PDF:', outPath, 'bytes:', outBytes.byteLength);
