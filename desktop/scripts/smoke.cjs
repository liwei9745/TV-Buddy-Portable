const fs = require('node:fs');
const fsp = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const root = path.resolve(__dirname, '..');
const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'tvb-desktop-smoke-'));
const P = {
  dataDir, dbPath: path.join(dataDir, 'tv-buddy.db'), statePath: path.join(dataDir, 'app-state.json'),
  tvBuddyPath: path.join(root, 'vendor/tv-buddy.exe'), pythonDir: path.join(root, 'vendor/python'),
  assetsDir: path.join(root, 'vendor/assets'), apiUrl: (port, route) => `http://127.0.0.1:${port}${route}`,
};
function load(name) {
  const result = { exports: {} };
  vm.runInNewContext(fs.readFileSync(path.join(root, 'src', name), 'utf8'), {
    require: (id) => id === './paths' ? P : require(id), module: result,
    process, fetch, AbortSignal, setTimeout, console,
  });
  return result.exports;
}
(async () => {
  const server = require('node:net').createServer();
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  await new Promise((resolve) => server.close(resolve));
  const cli = (...args) => execFileSync(P.tvBuddyPath, [...args, '--db', P.dbPath], { cwd: dataDir, windowsHide: true, stdio: 'pipe' });
  cli('config', 'reset');
  cli('config', 'set', 'server.bind', `127.0.0.1:${port}`);
  cli('config', 'set', 'epg.enabled', 'true');
  const wizard = load('wizard.js');
  const { TvBuddyService, configuredPort } = load('service.js');
  assert.equal(await configuredPort(), port);
  const service = new TvBuddyService();
  try {
    await wizard.prepare();
    await service.start(port);
    const state = await wizard.configure({}, port, console.log);
    assert.equal(state.done, true);
    assert.equal(state.channelCount, 1625);
    const response = await fetch(P.apiUrl(port, state.playlistPath));
    assert.equal(response.status, 200);
    const playlist = await response.text();
    assert.equal((playlist.match(/^#EXTINF/gm) || []).length, 1625);
    const saved = await wizard.loadState();
    const repeated = await wizard.configure(saved, port, console.log);
    assert.equal(repeated.playlistPath, state.playlistPath);
    await service.stop();
    await service.start(port);
    assert.equal((await fetch(P.apiUrl(port, state.playlistPath))).status, 200);
    const epgResponse = await fetch(P.apiUrl(port, state.epgPath));
    assert.equal(epgResponse.status, 200);
    const xml = await epgResponse.text();
    assert.ok(xml.includes('<tv'));
    const channels = (xml.match(/<channel\b/g) || []).length;
    const programmes = (xml.match(/<programme\b/g) || []).length;
    assert.ok(channels > 0 && programmes > 0);
    console.log(JSON.stringify({ result: 'PASS', playlistChannels: 1625, epgChannels: channels, programmes, restart: true }));
  } finally {
    await service.stop();
    console.log(`Isolated test data: ${dataDir}`);
  }
})().catch((error) => { console.error(error.message); process.exitCode = 1; });
