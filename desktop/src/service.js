const { spawn } = require('child_process');
const fs = require('fs');
const paths = require('./paths');

const DEFAULT_PORT = 9900;
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function portFromBind(bind) {
  const match = bind.trim().match(/:(\d+)$/);
  const port = match ? Number(match[1]) : 0;
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error('服务监听地址中的端口无效');
  }
  return port;
}

async function configuredPort() {
  if (!fs.existsSync(paths.dbPath)) return DEFAULT_PORT;
  const { stdout } = await require('node:util').promisify(require('node:child_process').execFile)(
    paths.tvBuddyPath,
    ['config', 'get', 'server.bind', '--db', paths.dbPath],
    { cwd: paths.dataDir, windowsHide: true, timeout: 15000 },
  );
  return portFromBind(stdout);
}

class TvBuddyService {
  constructor(onChange) {
    this.onChange = onChange;
    this.child = null;
    this.state = 'stopped';
    this.error = '';
    this.port = DEFAULT_PORT;
    this.startedAt = 0;
    this.logs = [];
  }

  snapshot() {
    return {
      state: this.state,
      error: this.error,
      port: this.port,
      uptimeSec: this.startedAt ? Math.floor((Date.now() - this.startedAt) / 1000) : 0,
      logs: this.logs.slice(-20),
    };
  }

  notify() {
    this.onChange?.(this.snapshot());
  }

  addLog(line) {
    const text = String(line).trim();
    if (!text) return;
    this.logs.push(text);
    if (this.logs.length > 100) this.logs.shift();
  }

  async probe(port = this.port) {
    try {
      const response = await fetch(paths.apiUrl(port, '/api/health'), {
        signal: AbortSignal.timeout(1500),
      });
      return response.ok;
    } catch {
      return false;
    }
  }

  async waitReady(timeoutMs = 45000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      if (this.state === 'error') throw new Error(this.error || '服务启动失败');
      const child = this.child;
      if (!child || child.exitCode !== null || child.signalCode !== null) {
        throw new Error('服务进程已退出');
      }
      if (await this.probe()) {
        if (this.child !== child || child.exitCode !== null || child.signalCode !== null) {
          throw new Error('服务进程已退出');
        }
        this.state = 'running';
        this.startedAt = Date.now();
        this.notify();
        return true;
      }
      await wait(400);
    }
    await this.stop();
    this.state = 'error';
    this.error = '服务启动超时，请查看日志或确认端口未被占用';
    this.notify();
    throw new Error(this.error);
  }

  async start(port = this.port) {
    if (this.child) return this.waitReady();
    if (!fs.existsSync(paths.tvBuddyPath)) {
      this.state = 'error';
      this.error = `找不到服务文件：${paths.tvBuddyPath}`;
      this.notify();
      throw new Error(this.error);
    }

    this.port = Number(port) || DEFAULT_PORT;
    const available = await new Promise((resolve) => {
      const server = require('node:net').createServer();
      server.once('error', () => resolve(false));
      server.listen(this.port, '0.0.0.0', () => server.close(() => resolve(true)));
    });
    if (!available) {
      this.state = 'error';
      this.error = `端口 ${this.port} 已被占用。请关闭占用该端口的旧服务，或进入管理面板更改监听端口后重试。`;
      this.notify();
      throw new Error(this.error);
    }
    this.state = 'starting';
    this.error = '';
    this.logs = [];
    this.notify();

    const env = { ...process.env };
    if (fs.existsSync(paths.pythonDir)) {
      env.PATH = `${paths.pythonDir};${process.env.PATH || ''}`;
    }

    const child = spawn(paths.tvBuddyPath, [paths.dbPath], {
      cwd: paths.dataDir,
      env,
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    this.child = child;

    child.stdout.on('data', (chunk) => {
      String(chunk).split(/\r?\n/).forEach((line) => this.addLog(line));
    });
    child.stderr.on('data', (chunk) => {
      String(chunk).split(/\r?\n/).forEach((line) => this.addLog(line));
    });
    child.on('error', (error) => {
      this.addLog(error.message);
      this.state = 'error';
      this.error = error.message;
      this.child = null;
      this.notify();
    });
    child.on('exit', (code, signal) => {
      this.addLog(`服务退出：code=${code ?? '-'} signal=${signal ?? '-'}`);
      this.child = null;
      if (this.state !== 'stopping') {
        this.state = code === 0 ? 'stopped' : 'error';
        if (code !== 0) this.error = `服务异常退出（代码 ${code ?? '未知'}）`;
      } else {
        this.state = 'stopped';
      }
      this.startedAt = 0;
      this.notify();
    });

    return this.waitReady();
  }

  async stop() {
    if (!this.child) {
      this.state = 'stopped';
      this.startedAt = 0;
      this.notify();
      return;
    }
    this.state = 'stopping';
    this.notify();
    const child = this.child;
    child.kill();
    await wait(800);
    if (this.child === child) {
      child.kill('SIGKILL');
      this.child = null;
      this.state = 'stopped';
      this.startedAt = 0;
      this.notify();
    }
  }

  async restart(port = this.port) {
    await this.stop();
    return this.start(port);
  }

  isRunning() {
    return Boolean(this.child) && this.state === 'running';
  }
}

module.exports = { TvBuddyService, DEFAULT_PORT, portFromBind, configuredPort };
