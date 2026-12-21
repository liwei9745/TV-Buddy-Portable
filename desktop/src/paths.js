const path = require('path');
const { app } = require('electron');

const packaged = app.isPackaged;
const rootDir = packaged ? path.dirname(process.execPath) : path.join(__dirname, '..');
const resourceDir = packaged ? process.resourcesPath : path.join(rootDir, 'vendor');
const dataDir = path.join(rootDir, 'data');

module.exports = {
  rootDir,
  resourceDir,
  dataDir,
  dbPath: path.join(dataDir, 'tv-buddy.db'),
  statePath: path.join(dataDir, 'app-state.json'),
  tvBuddyPath: path.join(resourceDir, 'tv-buddy.exe'),
  pythonDir: path.join(resourceDir, 'python'),
  assetsDir: path.join(resourceDir, 'assets'),
  panelUrl: (port) => `http://127.0.0.1:${port}/panel`,
  apiUrl: (port, route) => `http://127.0.0.1:${port}${route}`,
};
