const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');

async function fixture() {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'tvb-stage-test-'));
  const assets = path.join(root, 'assets');
  const python = path.join(root, 'python');
  const stageRoot = path.join(root, 'desktop');
  await fs.mkdir(assets, { recursive: true });
  await fs.mkdir(python, { recursive: true });
  await fs.mkdir(stageRoot, { recursive: true });
  for (const name of ['fm.py', 'fm_epg.py', 'fm_epg_stdout.py', 'group_radio.json']) {
    await fs.writeFile(path.join(assets, name), `${name}\n`);
  }
  await fs.writeFile(path.join(root, 'LICENSE'), 'license\n');
  await fs.writeFile(path.join(root, 'tv-buddy.exe'), 'server\n');
  await fs.writeFile(path.join(python, 'python.exe'), 'python\n');
  await fs.writeFile(path.join(python, 'python3.exe'), 'python3\n');
  return { root, assets, python, stageRoot, server: path.join(root, 'tv-buddy.exe'), license: path.join(root, 'LICENSE') };
}

test('stages only from explicit inputs and copies all runtime files', async () => {
  const paths = await fixture();
  const { stage } = await import('../scripts/stage.mjs');
  await stage({ ...paths, checkPython: false });
  assert.equal(await fs.readFile(path.join(paths.stageRoot, 'vendor/tv-buddy.exe'), 'utf8'), 'server\n');
  assert.equal(await fs.readFile(path.join(paths.stageRoot, 'vendor/python/python.exe'), 'utf8'), 'python\n');
  assert.equal(await fs.readFile(path.join(paths.stageRoot, 'vendor/assets/group_radio.json'), 'utf8'), 'group_radio.json\n');
  assert.equal(await fs.readFile(path.join(paths.stageRoot, 'vendor/assets/TV-Buddy-LICENSE.txt'), 'utf8'), 'license\n');
});

test('rejects a missing explicit server binary before changing the stage', async () => {
  const paths = await fixture();
  const vendor = path.join(paths.stageRoot, 'vendor');
  await fs.mkdir(vendor, { recursive: true });
  await fs.writeFile(path.join(vendor, 'old-marker.txt'), 'keep\n');
  const { stage } = await import('../scripts/stage.mjs');
  await assert.rejects(
    stage({ ...paths, server: path.join(paths.root, 'missing.exe'), checkPython: false }),
    /TV_BUDDY_SERVER_BINARY|服务端可执行文件/
  );
  assert.equal(await fs.readFile(path.join(vendor, 'old-marker.txt'), 'utf8'), 'keep\n');
});
