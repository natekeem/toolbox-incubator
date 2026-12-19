export const MAX_BYTES = 20 * 1024 * 1024;
export const TYPES = ['image/png', 'image/jpeg', 'image/webp'];

export async function sha256(file) {
  const hash = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('');
}

export function clampBox(box, width, height) {
  let [x1, y1, x2, y2] = box.map(Math.round);
  x1 = Math.max(0, Math.min(width - 1, x1));
  y1 = Math.max(0, Math.min(height - 1, y1));
  x2 = Math.max(x1 + 1, Math.min(width, x2));
  y2 = Math.max(y1 + 1, Math.min(height, y2));
  return [x1, y1, x2, y2];
}

export function regionPath(ctx, region) {
  const [x, y, right, bottom] = region.bbox;
  const w = right - x, h = bottom - y;
  ctx.beginPath();
  if (region.shape === 'ellipse') ctx.ellipse(x + w/2, y + h/2, w/2, h/2, 0, 0, 2*Math.PI);
  else if (region.shape === 'polygon') {
    const [[a, b], ...points] = region.points || [[.5, 0], [1, .3], [.8, 1], [.2, 1], [0, .3]];
    ctx.moveTo(x + w*a, y + h*b);
    points.forEach(([px, py]) => ctx.lineTo(x + w*px, y + h*py));
    ctx.closePath();
  } else ctx.rect(x, y, w, h);
}

export function renderMask(canvas, image, regions) {
  if (canvas.width !== image.width) canvas.width = image.width;
  if (canvas.height !== image.height) canvas.height = image.height;
  const ctx = canvas.getContext('2d', { alpha: false });
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0);
  for (const region of regions) {
    if (region.applied === false) continue;
    const [x, y, right, bottom] = region.bbox;
    const width = right-x, height = bottom-y;
    ctx.save();
    regionPath(ctx, region);
    ctx.clip();
    const color = /^#[0-9a-f]{6}$/i.test(region.color || '') ? region.color : '#000000';
    ctx.fillStyle = color;
    ctx.fillRect(x, y, width, height);
    ctx.fillStyle = Number.parseInt(color.slice(1), 16) > 0x888888 ? '#111111' : '#ffffff';
    if (region.style === 'pattern') {
      for (let col = x + 5; col < right; col += 12) ctx.fillRect(col, y, 3, height);
    }
    if (region.style === 'label' && width >= 12 && height >= 10) {
      ctx.font = Math.min(18, height-4) + 'px sans-serif';
      ctx.textBaseline = 'middle';
      ctx.fillText(region.category, x+3, y+height/2, width-6);
    }
    ctx.restore();
  }
}

export function unionBox(regions) {
  const values = regions.map(r => r.bbox);
  return [Math.min(...values.map(b => b[0])), Math.min(...values.map(b => b[1])),
    Math.max(...values.map(b => b[2])), Math.max(...values.map(b => b[3]))];
}

export function mandatoryCovered(detected, edited) {
  return detected.every(r => !r.mandatory || edited.some(e =>
    e.applied !== false && (!e.shape || e.shape === 'rectangle') &&
    e.bbox[0] <= r.bbox[0] && e.bbox[1] <= r.bbox[1] &&
    e.bbox[2] >= r.bbox[2] && e.bbox[3] >= r.bbox[3]));
}
