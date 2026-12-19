// Store already compressed PNG entries and the metadata-only manifest.
const CRC_TABLE = Uint32Array.from({ length: 256 }, (_, value) => {
  let crc = value;
  for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  return crc;
});

function crc32(bytes) {
  let crc = -1;
  for (const byte of bytes) crc = (crc >>> 8) ^ CRC_TABLE[(crc ^ byte) & 0xff];
  return (crc ^ -1) >>> 0;
}

export async function buildZip(entries) {
  const parts = [], directory = [];
  let offset = 0, directorySize = 0;
  for (const { name, blob } of entries) {
    const filename = new TextEncoder().encode(name);
    const bytes = new Uint8Array(await blob.arrayBuffer());
    const crc = crc32(bytes);
    const local = new DataView(new ArrayBuffer(30));
    const center = new DataView(new ArrayBuffer(46));
    local.setUint32(0, 0x04034b50, true);
    local.setUint16(4, 20, true);
    local.setUint16(10, 0, true);
    local.setUint16(12, 33, true);
    local.setUint32(14, crc, true);
    local.setUint32(18, bytes.length, true);
    local.setUint32(22, bytes.length, true);
    local.setUint16(26, filename.length, true);
    center.setUint32(0, 0x02014b50, true);
    center.setUint16(4, 20, true);
    new Uint8Array(center.buffer).set(new Uint8Array(local.buffer, 4, 26), 6);
    center.setUint32(42, offset, true);
    parts.push(local.buffer, filename, blob);
    directory.push(center.buffer, filename);
    offset += local.byteLength + filename.length + bytes.length;
    directorySize += center.byteLength + filename.length;
  }
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true);
  end.setUint16(8, entries.length, true);
  end.setUint16(10, entries.length, true);
  end.setUint32(12, directorySize, true);
  end.setUint32(16, offset, true);
  return new Blob([...parts, ...directory, end.buffer], { type: 'application/zip' });
}
