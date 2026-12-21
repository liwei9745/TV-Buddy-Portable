const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');

const root = path.resolve(__dirname, '../build');
const sizes = [16, 24, 32, 48, 64, 128, 256];
const rgba = (hex) => [
  Number.parseInt(hex.slice(1, 3), 16),
  Number.parseInt(hex.slice(3, 5), 16),
  Number.parseInt(hex.slice(5, 7), 16),
  255,
];
const blue = rgba('#183b70');
const cyan = rgba('#71e7ed');
const white = [255, 255, 255, 255];

function pixel(buffer, size, x, y, color) {
  if (x < 0 || y < 0 || x >= size || y >= size) return;
  const offset = (y * size + x) * 4;
  buffer.set(color, offset);
}

function fillRoundRect(buffer, size, x0, y0, x1, y1, radius, color) {
  for (let y = y0; y < y1; y += 1) {
    for (let x = x0; x < x1; x += 1) {
      const dx = Math.max(x0 + radius - x, 0, x - (x1 - radius - 1));
      const dy = Math.max(y0 + radius - y, 0, y - (y1 - radius - 1));
      if (dx * dx + dy * dy <= radius * radius) pixel(buffer, size, x, y, color);
    }
  }
}

function line(buffer, size, x0, y0, x1, y1, width, color) {
  const steps = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0)) * 2;
  for (let i = 0; i <= steps; i += 1) {
    const t = steps ? i / steps : 0;
    const x = x0 + (x1 - x0) * t;
    const y = y0 + (y1 - y0) * t;
    for (let dy = -width; dy <= width; dy += 1) {
      for (let dx = -width; dx <= width; dx += 1) {
        if (dx * dx + dy * dy <= width * width) pixel(buffer, size, Math.round(x + dx), Math.round(y + dy), color);
      }
    }
  }
}

function iconPixels(size, monochrome = false) {
  const buffer = Buffer.alloc(size * size * 4, 0);
  const scale = size / 128;
  const p = (value) => Math.max(1, Math.round(value * scale));
  const tile = monochrome ? white : blue;
  const mark = monochrome ? white : cyan;
  fillRoundRect(buffer, size, p(4), p(4), p(124), p(124), p(29), tile);
  for (let y = p(29); y <= p(87); y += 1) {
    for (let x = p(24); x <= p(104); x += 1) {
      const border = x < p(32) || x > p(96) || y < p(37) || y > p(79);
      if (border) pixel(buffer, size, x, y, monochrome ? [0, 0, 0, 255] : white);
    }
  }
  for (let y = p(44); y <= p(75); y += 1) {
    const width = Math.max(1, Math.round((y - p(44)) * 0.65));
    const left = p(53) + (y < p(58) ? -Math.round(width * 0.08) : 0);
    const right = p(53) + width + Math.round((y > p(62) ? (p(75) - y) * 0.55 : 0));
    for (let x = left; x <= right; x += 1) pixel(buffer, size, x, y, mark);
  }
  line(buffer, size, p(49), p(99), p(79), p(99), p(3.5), monochrome ? [0, 0, 0, 255] : white);
  return buffer;
}

function pngChunk(type, data) {
  const typeBuffer = Buffer.from(type, 'ascii');
  const body = Buffer.concat([typeBuffer, data]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(body), 0);
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length, 0);
  return Buffer.concat([length, body, crc]);
}

function crc32(buffer) {
  let crc = 0xffffffff;
  for (const byte of buffer) {
    crc ^= byte;
    for (let i = 0; i < 8; i += 1) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function trayPixels(size) {
  const buffer = Buffer.alloc(size * size * 4, 0);
  const scale = size / 16;
  const p = (value) => Math.max(1, Math.round(value * scale));
  line(buffer, size, p(5), p(1), p(8), p(3), p(1), white);
  line(buffer, size, p(8), p(3), p(11), p(1), p(1), white);
  fillRoundRect(buffer, size, p(1.5), p(4), p(14.5), p(14), p(3), white);
  for (let y = p(6); y <= p(12); y += 1) {
    const right = p(5.5) + Math.round((y - p(6)) * 0.75);
    for (let x = p(5.5); x <= right; x += 1) pixel(buffer, size, x, y, [0, 0, 0, 255]);
  }
  return buffer;
}

function png(size, monochrome = false, tray = false) {
  const rows = Buffer.alloc((size * 4 + 1) * size);
  const pixels = tray ? trayPixels(size) : iconPixels(size, monochrome);
  for (let y = 0; y < size; y += 1) {
    rows[y * (size * 4 + 1)] = 0;
    pixels.copy(rows, y * (size * 4 + 1) + 1, y * size * 4, (y + 1) * size * 4);
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(size, 0);
  header.writeUInt32BE(size, 4);
  header[8] = 8;
  header[9] = 6;
  return Buffer.concat([
    Buffer.from('\x89PNG\r\n\x1a\n', 'binary'),
    pngChunk('IHDR', header),
    pngChunk('IDAT', zlib.deflateSync(rows, { level: 9 })),
    pngChunk('IEND', Buffer.alloc(0)),
  ]);
}

function ico() {
  const images = sizes.map((size) => png(size));
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(images.length, 4);
  const entries = Buffer.alloc(images.length * 16);
  let offset = 6 + entries.length;
  images.forEach((image, index) => {
    const size = sizes[index];
    const base = index * 16;
    entries[base] = size === 256 ? 0 : size;
    entries[base + 1] = size === 256 ? 0 : size;
    entries[base + 2] = 0;
    entries[base + 3] = 0;
    entries.writeUInt16LE(1, base + 4);
    entries.writeUInt16LE(32, base + 6);
    entries.writeUInt32LE(image.length, base + 8);
    entries.writeUInt32LE(offset, base + 12);
    offset += image.length;
  });
  return Buffer.concat([header, entries, ...images]);
}

fs.mkdirSync(root, { recursive: true });
fs.writeFileSync(path.join(root, 'icon.ico'), ico());
fs.writeFileSync(path.join(root, 'icon.png'), png(256));
fs.writeFileSync(path.join(root, 'tray-icon.png'), png(16, false, true));
