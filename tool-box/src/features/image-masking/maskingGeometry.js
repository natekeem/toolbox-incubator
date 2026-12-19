export const MAX_BYTES = 12 * 1024 * 1024;
export const TYPES = ['image/png', 'image/jpeg', 'image/webp'];
export async function sha256(file) {
  const hash = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('');
}
export function clampBox(box, width, height) {
  let [x1, y1, x2, y2] = box.map(Math.round);
  x1 = Math.max(0, Math.min(width - 1, x1)); y1 = Math.max(0, Math.min(height - 1, y1));
  x2 = Math.max(x1 + 1, Math.min(width, x2)); y2 = Math.max(y1 + 1, Math.min(height, y2));
  return [x1, y1, x2, y2];
}
export function renderMask(canvas, image, regions) {
  canvas.width = image.width; canvas.height = image.height;
  const ctx = canvas.getContext('2d', { alpha: false });
  ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, canvas.width, canvas.height); ctx.drawImage(image, 0, 0);
  ctx.fillStyle = '#000';
  for (const { bbox } of regions) {
    const [x1, y1, x2, y2] = clampBox(bbox, image.width, image.height);
    ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
  }
}
