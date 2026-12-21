import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';

const scriptPath = fileURLToPath(import.meta.url);
const root = path.resolve(path.dirname(scriptPath), '..');
const repositoryRoot = path.resolve(root, '..');
const runtimeFiles = ['fm.py', 'fm_epg.py', 'fm_epg_stdout.py', 'group_radio.json'];

async function assertFile(filePath, label) {
  try {
    const stat = await fs.stat(filePath);
    if (!stat.isFile()) throw new Error(`${label}不是文件：${filePath}`);
  } catch (error) {
    if (error.code === 'ENOENT') throw new Error(`${label}不存在：${filePath}`);
    throw error;
  }
}

async function assertDirectory(directoryPath, label) {
  try {
    const stat = await fs.stat(directoryPath);
    if (!stat.isDirectory()) throw new Error(`${label}不是目录：${directoryPath}`);
  } catch (error) {
    if (error.code === 'ENOENT') throw new Error(`${label}不存在：${directoryPath}`);
    throw error;
  }
}

function defaultInputs() {
  return {
    stageRoot: root,
    server: process.env.TV_BUDDY_SERVER_BINARY || path.join(repositoryRoot, 'target/release/tv-buddy.exe'),
    python: process.env.TV_BUDDY_PYTHON_DIR || path.join(root, 'vendor/python'),
    assets: process.env.TV_BUDDY_ASSETS_DIR || path.join(root, 'assets'),
    license: process.env.TV_BUDDY_LICENSE || path.join(repositoryRoot, 'LICENSE'),
  };
}

async function stage({ stageRoot = root, server, python, assets, license, checkPython = true }) {
  if (!server || !python || !assets || !license) {
    throw new Error('staging 需要 TV_BUDDY_SERVER_BINARY、TV_BUDDY_PYTHON_DIR、TV_BUDDY_ASSETS_DIR 和许可证输入');
  }
  await assertFile(server, '服务端可执行文件');
  await assertDirectory(python, 'Python 运行时目录');
  await assertDirectory(assets, '广播资产目录');
  await assertFile(license, '许可证文件');
  for (const name of runtimeFiles) await assertFile(path.join(assets, name), `广播资产 ${name}`);
  await assertFile(path.join(python, 'python.exe'), 'Python 可执行文件');

  const vendor = path.join(stageRoot, 'vendor');
  await fs.rm(vendor, { recursive: true, force: true });
  await fs.mkdir(path.join(vendor, 'assets'), { recursive: true });
  await fs.copyFile(license, path.join(vendor, 'assets', 'TV-Buddy-LICENSE.txt'));
  await fs.copyFile(server, path.join(vendor, 'tv-buddy.exe'));
  await fs.cp(python, path.join(vendor, 'python'), { recursive: true });
  const python3 = path.join(vendor, 'python', 'python3.exe');
  try { await fs.access(python3); }
  catch { await fs.copyFile(path.join(vendor, 'python', 'python.exe'), python3); }
  for (const name of runtimeFiles) {
    await fs.copyFile(path.join(assets, name), path.join(vendor, 'assets', name));
  }
  if (checkPython) {
    execFileSync(path.join(vendor, 'python', 'python.exe'), [
      '-c',
      'import ssl,sqlite3,urllib.request,xml.etree.ElementTree; print("Bundled Python ready")',
    ], { stdio: 'inherit', windowsHide: true });
  }
  return vendor;
}

async function stageFromEnvironment() {
  await stage({ ...defaultInputs(), checkPython: true });
  console.log('Desktop resources staged.');
}

if (process.argv[1] && path.resolve(process.argv[1]) === scriptPath) {
  stageFromEnvironment().catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}

export { stage, defaultInputs };
