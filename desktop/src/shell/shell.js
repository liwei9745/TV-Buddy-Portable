let state;
const $ = (id) => document.getElementById(id);
const labels = { starting: '正在启动', running: '运行中', stopped: '已停止', stopping: '正在停止', error: '服务异常' };
function render(value) {
  state = value;
  $('status').textContent = $('badge').textContent = labels[value.service.state] || '准备中';
  $('count').textContent = value.channelCount.toLocaleString();
  $('port').textContent = value.service.port;
  $('message').textContent = value.service.error || value.message;
  $('playlist').value = value.playlistUrl;
  $('epg').value = value.epgUrl;
  $('passwordBox').hidden = !value.initialPassword;
  $('password').textContent = value.initialPassword;
  $('username').textContent = value.username;
  $('versions').textContent = `桌面版 ${value.version} · ${value.pythonVersion}`;
  $('autostart').checked = value.autostart;
  $('logs').textContent = value.service.logs.join('\n');
  document.querySelectorAll('[data-action]').forEach((button) => {
    button.disabled = button.dataset.action !== 'quit' && value.busy;
  });
  document.querySelectorAll('[data-copy]').forEach((button) => { button.disabled = !value[button.dataset.copy]; });
}
function page(name) {
  if (name === 'panel' && state?.service.state !== 'running') {
    $('feedback').textContent = '请先启动服务。'; return;
  }
  $('home').hidden = name === 'panel';
  $('panelHost').hidden = name !== 'panel';
  $('homeTab').setAttribute('aria-pressed', String(name === 'home'));
  $('panelTab').setAttribute('aria-pressed', String(name === 'panel'));
  if (name === 'panel' && !$('panelHost').firstChild) {
    const view = document.createElement('webview');
    view.setAttribute('partition', 'persist:panel');
    view.src = state.panelUrl;
    $('panelHost').appendChild(view);
  }
}
async function act(callback) {
  try { await callback(); }
  catch (error) { $('feedback').textContent = error.message; }
}
$('homeTab').onclick = () => page('home');
$('panelTab').onclick = $('openPanel').onclick = () => page('panel');
document.querySelectorAll('[data-action]').forEach((button) => {
  button.onclick = () => act(() => window.tvb.action(button.dataset.action));
});
document.querySelectorAll('[data-copy]').forEach((button) => {
  button.onclick = () => act(async () => { if (await window.tvb.copy(button.dataset.copy)) $('feedback').textContent = '已复制到剪贴板。'; });
});
$('autostart').onchange = () => act(() => window.tvb.autostart($('autostart').checked));
$('dismiss').onclick = () => act(() => window.tvb.dismissPassword());
window.tvb.onState(render);
window.tvb.onPage(page);
act(async () => render(await window.tvb.state()));
