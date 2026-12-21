const fs = require('node:fs/promises');
const path = require('node:path');
const P = require('./paths');

async function loadState() {
  try { return JSON.parse(await fs.readFile(P.statePath, 'utf8')); }
  catch (error) { if (error.code === 'ENOENT') return {}; throw error; }
}
let pendingSave = Promise.resolve();
function saveState(state) {
  const json = JSON.stringify(state, null, 2);
  pendingSave = pendingSave.catch(() => {}).then(async () => {
    await fs.writeFile(`${P.statePath}.tmp`, json);
    await fs.rename(`${P.statePath}.tmp`, P.statePath);
  });
  return pendingSave;
}
async function prepare() {
  await fs.mkdir(P.dataDir, { recursive: true });
  for (const [name, dir] of [['fm.py', 'resolvers'], ['fm_epg.py', 'epg/scripts'], ['fm_epg_stdout.py', 'epg/scripts']]) {
    const target = path.join(P.dataDir, 'cache', dir);
    await fs.mkdir(target, { recursive: true });
    try { await fs.copyFile(path.join(P.assetsDir, name), path.join(target, name), 1); }
    catch (error) { if (error.code !== 'EEXIST') throw error; }
  }
}
async function configure(state, port, progress) {
  if (state.done) return state;
  progress('正在初始化管理员和频道');
  const credentials = await fs.readFile(path.join(P.dataDir, 'cache/admin_initial_credentials.txt'), 'utf8');
  const username = credentials.match(/^username:\s*(.+)$/m)?.[1].trim();
  const password = credentials.match(/^password:\s*(.+)$/m)?.[1].trim();
  if (!username || !password) throw new Error('无法读取初始管理员凭据');
  let token;
  async function api(route, body, timeoutMs = 30000) {
    const response = await fetch(P.apiUrl(port, `/api/panel${route}`), {
      method: body === undefined ? 'GET' : 'POST',
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || `初始化接口 ${route} 返回 ${response.status}`);
    return result;
  }
  token = (await api('/login', { username, password })).token;
  const group = JSON.parse(await fs.readFile(path.join(P.assetsDir, 'group_radio.json'), 'utf8'));
  if (!state.imported) {
    await api('/groups/import', [group]);
    state.imported = true;
    await saveState(state);
  }
  progress('正在生成订阅地址');
  const { users } = await api('/users');
  const admin = users.find((user) => user.username === username);
  if (!admin) throw new Error('未找到初始化管理员');
  const { tokens } = await api(`/users/${admin.id}/tokens`);
  let subscription = tokens.find((item) => item.label === 'TV-Buddy 桌面版');
  if (!subscription) subscription = (await api(`/users/${admin.id}/tokens`, { label: 'TV-Buddy 桌面版' })).token;
  Object.assign(state, {
    port, channelCount: group.channels.length,
    playlistPath: subscription.playlist_url, epgPath: subscription.epg_url,
    initialPassword: password, username,
  });
  await saveState(state);
  progress('正在配置节目单');
  await api('/epg/sources', {
    id: 'fmepg', name: '广播节目单', enabled: true, kind: 'script', urls: [],
    refresh_secs: 21600, priority: 0, script: 'fm_epg_stdout.py', output_files: [], timeout_secs: 600, tz_shift_mins: 0,
  });
  progress('正在首次采集节目单，请稍候（最长约 10 分钟）');
  const deadline = Date.now() + 660000;
  while (true) {
    try {
      await api('/epg/sources/fmepg/refresh', {}, Math.max(1, deadline - Date.now()));
      break;
    } catch (error) {
      if (error.message !== 'EPG 采集进行中') throw error;
    }
    progress('后台正在采集节目单，请稍候；账号和订阅地址已可使用');
    let status;
    do {
      if (Date.now() >= deadline) throw new Error('等待节目单采集超时，请稍后重试');
      await new Promise((resolve) => setTimeout(resolve, 1000));
      status = await api('/epg/status');
    } while (status.running);
    if (status.last_error && !status.last_error.includes('缺少缓存，请先采集')) throw new Error(status.last_error);
    if (!status.last_error && status.last_success && status.channels > 0 && status.programmes > 0) break;
    if (Date.now() >= deadline) throw new Error('等待节目单采集超时，请稍后重试');
  }
  state.done = true;
  await saveState(state);
  return state;
}
module.exports = { loadState, saveState, prepare, configure };
