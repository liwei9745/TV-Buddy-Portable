const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const os = require('node:os');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const moduleResult = { exports: {} };
const testPaths = {
  apiUrl: (port, route) => `http://127.0.0.1:${port}${route}`,
  tvBuddyPath: process.execPath,
  dbPath: path.join(os.tmpdir(), 'tv-buddy-service-test.db'),
  dataDir: os.tmpdir(),
  pythonDir: path.join(os.tmpdir(), 'tv-buddy-service-test-python'),
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/service.js'), 'utf8'), {
  require: (name) => name === './paths' ? testPaths : require(name),
  module: moduleResult, process, fetch, AbortSignal, setTimeout, console,
});
const { TvBuddyService } = moduleResult.exports;

test('port conflict explains the existing process and does not spawn another server', async () => {
  const blocker = require('node:net').createServer();
  await new Promise((resolve) => blocker.listen(0, '0.0.0.0', resolve));
  const port = blocker.address().port;
  const service = new TvBuddyService();
  try {
    await assert.rejects(service.start(port), new RegExp(`端口 ${port} 已被占用`));
    assert.equal(service.child, null);
    assert.equal(service.state, 'error');
  } finally {
    await new Promise((resolve, reject) => blocker.close((error) => error ? reject(error) : resolve()));
  }
});

test('readiness rejects when the owned process has already exited', async () => {
  const service = new TvBuddyService();
  service.state = 'starting';
  service.probe = async () => true;
  await assert.rejects(service.waitReady(100), /进程已退出/);
  assert.notEqual(service.state, 'running');
});

test('startup timeout terminates the owned process and retains the error status', async () => {
  const service = new TvBuddyService();
  const child = spawn(process.execPath, ['-e', 'setInterval(()=>{},1000)'], { windowsHide: true });
  await once(child, 'spawn');
  service.child = child;
  service.state = 'starting';
  try {
    await assert.rejects(service.waitReady(0), /启动超时/);
    assert.equal(service.child, null);
    assert.equal(service.state, 'error');
    assert.equal(child.exitCode !== null || child.signalCode !== null, true);
  } finally {
    if (child.exitCode === null && child.signalCode === null) {
      const exited = once(child, 'exit');
      child.kill();
      await exited;
    }
  }
});

test('port conflict message explains safe recovery without stopping another process', () => {
  const service = fs.readFileSync(path.join(__dirname, '../src/service.js'), 'utf8');
  assert.match(service, /端口 \$\{this\.port\} 已被占用/);
  assert.match(service, /管理面板/);
  assert.match(service, /更改监听端口/);
  assert.doesNotMatch(service, /taskkill|Stop-Process/);
});
