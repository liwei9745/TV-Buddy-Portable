const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');

test('builder and Electron use the approved A logo assets', () => {
  const builder = fs.readFileSync(path.join(root, 'electron-builder.yml'), 'utf8');
  const main = fs.readFileSync(path.join(root, 'src/main.js'), 'utf8');
  const icon = fs.readFileSync(path.join(root, 'build/icon.svg'), 'utf8');
  const tray = fs.readFileSync(path.join(root, 'build/tray-icon.svg'), 'utf8');
  assert.match(builder, /icon:\s*build\/icon\.ico/);
  assert.match(main, /build[\\/]icon\.png/);
  assert.match(main, /build[\\/]tray-icon\.png/);
  assert.match(icon, /#183b70/i);
  assert.match(icon, /#71e7ed/i);
  assert.match(tray, /currentColor/);
  assert.equal(fs.readFileSync(path.join(root, 'build/icon.ico'))[0], 0);
  assert.ok(fs.statSync(path.join(root, 'build/icon.ico')).size > 100);
});
