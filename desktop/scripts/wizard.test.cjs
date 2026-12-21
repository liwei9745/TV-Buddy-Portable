const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');
const vm = require('node:vm');
async function scenario(epgFetch, check) {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'tvb-wizard-test-'));
  try {
    await fs.mkdir(path.join(dir, 'cache'));
    await fs.writeFile(path.join(dir, 'cache/admin_initial_credentials.txt'), 'username: admin\npassword: fixture-only\n');
    await fs.writeFile(path.join(dir, 'group_radio.json'), JSON.stringify({ channels: [{}] }));
    const result = { exports: {} };
    const paths = { dataDir: dir, assetsDir: dir, statePath: path.join(dir, 'state.json'), apiUrl: (_, route) => route };
    const state = {};
    vm.runInNewContext(await fs.readFile(path.join(__dirname, '../src/wizard.js'), 'utf8'), {
      module: result, require: (name) => name === './paths' ? paths : require(name), AbortSignal,
      setTimeout: (callback) => setTimeout(callback, 0),
      fetch: async (route) => {
        if (route.includes('/epg/')) return epgFetch(route, state, paths);
        const responses = {
          '/api/panel/login': { token: 'session' },
          '/api/panel/users': { users: [{ id: 'admin-id', username: 'admin' }] },
          '/api/panel/users/admin-id/tokens': { tokens: [{ label: 'TV-Buddy 桌面版', playlist_url: '/playlist', epg_url: '/epg' }] },
        };
        return { ok: true, json: async () => responses[route] || { ok: true } };
      },
    });
    await check(() => result.exports.configure(state, 9900, () => {}), state, result.exports, paths);
  } finally { await fs.rm(dir, { recursive: true, force: true }); }
}
test('credentials and subscriptions survive EPG failure with diagnostic detail', async () => {
  await scenario(async (route, state, paths) => {
    if (route.endsWith('/refresh')) {
      const saved = JSON.parse(await fs.readFile(paths.statePath, 'utf8'));
      assert.equal(saved.initialPassword, 'fixture-only');
      assert.equal(saved.playlistPath, '/playlist');
      return { ok: false, status: 400, json: async () => ({ error: '脚本不存在' }) };
    }
    return { ok: true, json: async () => ({ running: false }) };
  }, async (configure, state) => {
    await assert.rejects(configure, /脚本不存在/);
    assert.notEqual(state.done, true);
  });
});
test('concurrent EPG collection is awaited rather than treated as initialization failure', async () => {
  let polls = 0;
  await scenario(async (route) => {
    if (route.endsWith('/refresh')) return { ok: false, status: 400, json: async () => ({ error: 'EPG 采集进行中' }) };
    if (route.endsWith('/status')) return { ok: true, json: async () => (++polls === 1 ? { running: true } : { running: false, channels: 386, programmes: 10279, last_success: 123 }) };
    return { ok: true, json: async () => ({ ok: true }) };
  }, async (configure, state) => {
    await configure();
    assert.equal(state.done, true);
    assert.ok(polls >= 2);
  });
});
test('empty background cache regeneration is followed by a real collection', async () => {
  let refreshes = 0;
  await scenario(async (route) => {
    if (route.endsWith('/refresh')) {
      refreshes++;
      return refreshes === 1
        ? { ok: false, status: 400, json: async () => ({ error: 'EPG 采集进行中' }) }
        : { ok: true, json: async () => ({ channels: 386, programmes: 10279 }) };
    }
    if (route.endsWith('/status')) return { ok: true, json: async () => ({ running: false, last_error: '广播节目单：缺少缓存，请先采集', last_success: 123, channels: 386, programmes: 10279 }) };
    return { ok: true, json: async () => ({ ok: true }) };
  }, async (configure, state) => {
    await configure();
    assert.equal(state.done, true);
    assert.equal(refreshes, 2);
  });
});
test('overlapping state saves preserve the latest password dismissal', async () => {
  await scenario(async () => ({ ok: true, json: async () => ({}) }), async (_, state, wizard, paths) => {
    const writes = [];
    state.initialPassword = 'fixture-only';
    writes.push(wizard.saveState(state));
    delete state.initialPassword;
    state.done = true;
    writes.push(wizard.saveState(state));
    await Promise.all(writes);
    const saved = JSON.parse(await fs.readFile(paths.statePath, 'utf8'));
    assert.equal(saved.done, true);
    assert.equal(saved.initialPassword, undefined);
  });
});
test('background collection errors keep initialization incomplete', async () => {
  await scenario(async (route) => {
    if (route.endsWith('/refresh')) return { ok: false, status: 400, json: async () => ({ error: 'EPG 采集进行中' }) };
    if (route.endsWith('/status')) return { ok: true, json: async () => ({ running: false, last_error: '脚本执行失败' }) };
    return { ok: true, json: async () => ({ ok: true }) };
  }, async (configure, state) => {
    await assert.rejects(configure, /脚本执行失败/);
    assert.notEqual(state.done, true);
    assert.equal(state.initialPassword, 'fixture-only');
  });
});
test('first configuration requests EPG collection after saving its source', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'tvb-wizard-test-'));
  try {
    await fs.mkdir(path.join(dir, 'cache'));
    await fs.writeFile(path.join(dir, 'cache/admin_initial_credentials.txt'), 'username: admin\npassword: fixture-only\n');
    await fs.writeFile(path.join(dir, 'group_radio.json'), JSON.stringify({ channels: [{}] }));
    const calls = [];
    const result = { exports: {} };
    const paths = { dataDir: dir, assetsDir: dir, statePath: path.join(dir, 'state.json'), apiUrl: (_, route) => route };
    vm.runInNewContext(await fs.readFile(path.join(__dirname, '../src/wizard.js'), 'utf8'), {
      module: result, require: (name) => name === './paths' ? paths : require(name), AbortSignal,
      fetch: async (route) => {
        calls.push(route);
        const responses = {
          '/api/panel/login': { token: 'session' },
          '/api/panel/users': { users: [{ id: 'admin-id', username: 'admin' }] },
          '/api/panel/users/admin-id/tokens': { tokens: [{ label: 'TV-Buddy 桌面版', playlist_url: '/playlist', epg_url: '/epg' }] },
        };
        return { ok: true, json: async () => responses[route] || { ok: true } };
      },
    });
    await result.exports.configure({}, 9900, () => {});
    assert.ok(calls.includes('/api/panel/epg/sources/fmepg/refresh'), 'must fetch the first EPG rather than regenerate an empty cache');
    assert.ok(calls.indexOf('/api/panel/epg/sources/fmepg/refresh') > calls.indexOf('/api/panel/epg/sources'));
  } finally { await fs.rm(dir, { recursive: true, force: true }); }
});
