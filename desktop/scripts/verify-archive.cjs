const fs = require('node:fs');
const fsp = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const { execFileSync, spawn } = require('node:child_process');

const archive = process.argv[2];
if (!archive) throw new Error('用法：node scripts/verify-archive.cjs <desktop-zip>');
const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'tvb-desktop-archive-'));
const extracted = path.join(tempRoot, 'app');
fs.mkdirSync(extracted);

function extractArchive(source, destination) {
  const command = '& { param($source, $destination); Add-Type -AssemblyName System.IO.Compression.FileSystem; [IO.Compression.ZipFile]::ExtractToDirectory([IO.Path]::GetFullPath($source), [IO.Path]::GetFullPath($destination)) }';
  execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', command, source, destination], { stdio: 'inherit', windowsHide: true });
}

function required(root, relative) {
  const target = path.join(root, relative);
  if (!fs.existsSync(target)) throw new Error(`归档缺少 ${relative}`);
  return target;
}

async function waitForExit(child, timeoutMs) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { child.kill(); reject(new Error('桌面进程未在验证期限内退出')); }, timeoutMs);
    child.once('exit', (code, signal) => { clearTimeout(timer); resolve({ code, signal }); });
  });
}

(async () => {
  const archivePath = path.resolve(archive);
  extractArchive(archivePath, path.resolve(extracted));
  const entries = fs.readdirSync(extracted);
  const appRoot = entries.length === 1 && fs.statSync(path.join(extracted, entries[0])).isDirectory()
    ? path.join(extracted, entries[0])
    : extracted;
  required(appRoot, 'TV-Buddy.exe');
  required(appRoot, 'resources/tv-buddy.exe');
  required(appRoot, 'resources/python/python.exe');
  required(appRoot, 'resources/assets/group_radio.json');
  if (fs.existsSync(path.join(appRoot, 'data'))) throw new Error('归档不得包含运行时 data 目录');
  const child = spawn(path.join(appRoot, 'TV-Buddy.exe'), ['--smoke-test'], { cwd: appRoot, windowsHide: true, stdio: 'ignore' });
  const result = await waitForExit(child, 30000);
  if (result.code !== null && result.code !== 0) throw new Error(`桌面程序启动失败，退出码 ${result.code}`);
  console.log(`Archive structure and startup check passed: ${archivePath}`);
})().catch(async (error) => {
  await fsp.rm(tempRoot, { recursive: true, force: true });
  console.error(error.message);
  process.exitCode = 1;
});
