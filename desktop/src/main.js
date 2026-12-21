const { app, BrowserWindow, Tray, Menu, nativeImage, ipcMain, clipboard } = require('electron');
const path = require('node:path');
const fs = require('node:fs');
const { execFile } = require('node:child_process');
const { pathToFileURL } = require('node:url');
const P = require('./paths');
const wizard = require('./wizard');
const { TvBuddyService, configuredPort } = require('./service');
let window, tray, quitting = false, busy = false, state = {}, message = '', pythonVersion = '检测中';
const home = path.join(__dirname, 'shell/shell.html');
const homeUrl = pathToFileURL(home).href;
const service = new TvBuddyService(() => publish());
function snapshot() {
  const port = state.port || 9900;
  return {
    service: service.snapshot(), message, busy,
    version: app.getVersion(), pythonVersion,
    channelCount: state.channelCount || 0,
    playlistUrl: state.playlistPath ? P.apiUrl(port, state.playlistPath) : '',
    epgUrl: state.epgPath ? P.apiUrl(port, state.epgPath) : '',
    panelUrl: P.panelUrl(port), username: state.username || 'admin',
    initialPassword: state.initialPassword || '',
    autostart: app.getLoginItemSettings().openAtLogin,
  };
}
function publish() {
  if (window && !window.isDestroyed()) window.webContents.send('desktop:state', snapshot());
}
function show(page = 'home') {
  window.show();
  if (window.isMinimized()) window.restore();
  window.focus();
  window.webContents.send('desktop:page', page);
}
async function start() {
  if (busy) return;
  busy = true;
  message = '正在启动广播服务';
  publish();
  try {
    await wizard.prepare();
    state.port = await configuredPort();
    await service.start(state.port);
    state = await wizard.configure(state, state.port, (text) => { message = text; publish(); });
    message = '关闭窗口会保留后台服务；使用“退出”可完全关闭。';
  } catch (error) { message = error.message; }
  finally { busy = false; publish(); }
}
function secureHandle(channel, handler) {
  ipcMain.handle(channel, (event, ...args) => {
    if (event.sender !== window.webContents || event.senderFrame?.url !== homeUrl) throw new Error('不允许的调用来源');
    return handler(...args);
  });
}
if (!app.requestSingleInstanceLock()) app.quit();
else {
  fs.mkdirSync(P.dataDir, { recursive: true });
  app.setPath('userData', path.join(P.dataDir, 'desktop'));
  app.on('second-instance', () => window && show());
  app.on('web-contents-created', (_event, contents) => {
    contents.setWindowOpenHandler(() => ({ action: 'deny' }));
    contents.on('will-attach-webview', (event, preferences, params) => {
      if (params.src !== P.panelUrl(state.port || 9900)) { event.preventDefault(); return; }
      delete preferences.preload;
      preferences.nodeIntegration = false;
      preferences.contextIsolation = true;
      preferences.sandbox = true;
    });
  });
  app.whenReady().then(async () => {
    state = await wizard.loadState();
    window = new BrowserWindow({
      width: 1120, height: 800, minWidth: 800, minHeight: 600,
      title: 'TV-Buddy', backgroundColor: '#171a1c',
      webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true, webviewTag: true },
    });
    window.setMenuBarVisibility(false);
    window.webContents.on('will-navigate', (event) => event.preventDefault());
    window.on('close', (event) => { if (!quitting) { event.preventDefault(); window.hide(); } });
    const appIconPath = path.join(__dirname, '../build/icon.png');
    const trayIconPath = path.join(__dirname, '../build/tray-icon.png');
    window.setIcon(appIconPath);
    tray = new Tray(nativeImage.createFromPath(trayIconPath).resize({ width: 16, height: 16 }));
    tray.setToolTip('TV-Buddy 广播服务');
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: '打开首页', click: () => show() },
      { label: '打开管理面板', click: () => show('panel') },
      { label: '重启服务', click: async () => { if (!busy) { await service.stop(); await start(); } } },
      { type: 'separator' },
      { label: '退出', click: () => app.quit() },
    ]));
    tray.on('double-click', () => show());
    secureHandle('desktop:state', snapshot);
    secureHandle('desktop:action', async (action) => {
      if (action === 'quit') { app.quit(); return; }
      if (busy) return;
      if (action === 'start') await start();
      else if (action === 'stop' || action === 'restart') {
        await service.stop();
        if (action === 'restart') await start();
      } else throw new Error('未知操作');
      publish();
    });
    secureHandle('desktop:copy', (kind) => {
      const value = snapshot()[kind];
      if (!['playlistUrl', 'epgUrl', 'initialPassword'].includes(kind) || !value) return false;
      clipboard.writeText(value); return true;
    });
    secureHandle('desktop:autostart', (enabled) => {
      if (typeof enabled !== 'boolean') throw new Error('无效参数');
      app.setLoginItemSettings({ openAtLogin: enabled, path: process.execPath });
      publish();
    });
    secureHandle('desktop:dismiss', async () => { delete state.initialPassword; await wizard.saveState(state); publish(); });
    await window.loadFile(home);
    if (process.argv.includes('--smoke-test')) {
      app.quit();
      return;
    }
    execFile(path.join(P.pythonDir, 'python.exe'), ['--version'], { windowsHide: true }, (error, stdout) => {
      pythonVersion = error ? '不可用' : stdout.trim(); publish();
    });
    await start();
  }).catch((error) => { console.error(error); app.quit(); });
  app.on('before-quit', (event) => {
    if (quitting) return;
    event.preventDefault(); quitting = true;
    service.stop().finally(() => app.quit());
  });
}
