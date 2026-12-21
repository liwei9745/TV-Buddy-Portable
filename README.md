# TV-Buddy Portable

基于 [HasonHuang/TV-Buddy](https://github.com/HasonHuang/TV-Buddy) 的跨平台部署衍生项目：Rust 服务端、内嵌网页管理面板，以及 Windows 兼容性改进。

> 本项目不是上游官方发行版。感谢上游作者 **Hason（HasonHuang）** 及所有贡献者提供 TV-Buddy 的核心服务、管理界面和部署工具。本项目保留原始 MIT 许可证及版权声明；新增改动不代表上游作者的承诺或背书。

## 下载与版本状态

- [版本下载（Releases）](https://github.com/liwei9745/TV-Buddy-Portable/releases)
- [构建状态（Actions）](https://github.com/liwei9745/TV-Buddy-Portable/actions)
- [上游项目](https://github.com/HasonHuang/TV-Buddy)

**以 Release 实际附件和对应 Actions 结果为准。** 仓库创建或工作流提交成功，不代表所有平台已经验证通过。没有 Release 时，可等待构建完成，或按下文自行编译。

| Release 附件 | 架构 | 说明 |
| --- | --- | --- |
| `tv-buddy-<版本>-windows-amd64.zip` | Windows x64 | 命令行服务端 EXE，浏览器管理 |
| `TV-Buddy-Desktop-windows-x64-<版本>.zip` | Windows x64 | Electron 桌面窗口与托盘，首次配置向导 |
| `tv-buddy-<版本>-windows-arm64.zip` | Windows ARM64 | 原生 ARM64 服务端构建 |
| `tv-buddy-<版本>-linux-amd64.tar.gz` / `linux-arm64.tar.gz` | Linux x64 / ARM64 | musl 静态链接服务端 |
| `tv-buddy-<版本>-macos-amd64.tar.gz` / `macos-arm64.tar.gz` | macOS Intel / Apple Silicon | 原生命令行服务端，未做 Apple 签名或公证 |

Release 中的 Windows 桌面 ZIP 是独立资产；其余附件均为命令行服务端包。桌面包尚未出现在 Releases 时，以实际附件为准。

这里的“跨平台”指上述桌面/服务器操作系统，不包括 Android、iOS、32 位路由器或所有 NAS 型号。NAS 使用前应确认 CPU 架构和运行环境。

### 服务端与桌面版的区别

- **服务端**：运行 `tv-buddy` / `tv-buddy.exe`，通过浏览器管理；前端已内嵌，不需要安装 Node.js、Rust 或单独数据库服务。
- **Windows 桌面封装**：Release 中独立的 `TV-Buddy-Desktop-windows-x64-<版本>.zip`，包含 Electron 窗口、托盘、内嵌服务端、Python 运行时和首次配置向导。解压到固定目录后双击 `TV-Buddy.exe`，首次启动会生成本机管理员账号密码并导入广播频道；密码只在首次配置后显示，进入管理面板后应立即修改。
- 桌面版数据保存在解压目录旁的 `data/`，备份或迁移时需关闭程序并一并保留该目录。关闭窗口会缩到托盘；使用首页或托盘菜单中的“退出”才会停止服务。
- 服务端压缩包不是 Electron 桌面包，也不会预置桌面版的广播频道。不要同时让桌面版和手动启动的服务端共用同一数据库或监听端口。
- 不发布开发者本机数据库、初始密码、访问令牌、订阅凭证或缓存。每个新实例自行生成管理员凭据。

## 能做什么

- 管理 IPTV 电视与广播频道、分组和远程订阅源。
- 导入 M3U 清单，生成带设备凭证的频道订阅。
- 处理 HLS、DASH、MPEG-TS 等播放链路；实际可用性取决于上游源、网络和工作模式。
- 配置 XMLTV / 脚本节目单，管理频道与 EPG 的绑定。
- 用户与设备授权、日志、缓存、台标、定时录制和回看等上游功能。

本项目不提供付费频道授权，不保证任意直播地址均可播放。请仅使用有权访问和转发的内容。

## 快速部署

先从 Releases 下载与系统、CPU 对应的压缩包，解压到固定目录。不要直接在压缩软件的临时目录中运行。每个实例使用独立数据目录，不能让两个进程同时操作同一数据库。

### Windows（PowerShell）

在解压后的目录打开 PowerShell，执行：

```powershell
.\tv-buddy.exe config set server.bind '127.0.0.1:9900' --db .\tv-buddy.db
.\tv-buddy.exe .\tv-buddy.db
```

保持终端运行，在浏览器打开 **http://127.0.0.1:9900/panel**。按 `Ctrl+C` 停止服务。服务端 EXE 不自带托盘，也不会自动注册 Windows 服务。

另开一个 PowerShell 窗口，在相同目录读取初始账号密码：

```powershell
Get-Content .\cache\admin_initial_credentials.txt
```

### Linux / macOS（Bash）

在解压后的目录执行：

```bash
chmod +x ./tv-buddy
./tv-buddy config set server.bind '127.0.0.1:9900' --db ./tv-buddy.db
./tv-buddy ./tv-buddy.db
```

浏览器打开 **http://127.0.0.1:9900/panel**。另开终端，在相同目录读取凭据：

```bash
cat ./cache/admin_initial_credentials.txt
```

macOS 发行包未签名、公证。如果系统阻止打开，请先确认下载来源和 SHA256，再通过系统“隐私与安全性”设置允许运行；不要全局关闭 Gatekeeper。

### Linux 后台服务

Linux 发布包若包含 `install.sh`，可先阅读脚本，再安装指定仓库的发行版：

```bash
sudo sh ./install.sh --repo liwei9745/TV-Buddy-Portable --no-nginx
```

安装脚本默认使用 `/opt/tv-buddy`，支持 systemd / OpenRC。该命令会安装文件、注册系统服务并启动程序；运行前确认不会覆盖现有实例。已有部署请先备份，并显式使用正确的安装目录。`install.sh` 不用于 Windows 或 macOS。

### 局域网与公网访问

上述手动部署命令只监听本机。确需局域网访问时，先停止服务，再将 `server.bind` 改为 `0.0.0.0:9900`，之后重新启动；浏览器使用服务器的实际 IP。只向需要的客户端开放防火墙端口。

Linux 安装脚本与容器的监听范围可能不同，部署后应核对配置。公网部署应使用 HTTPS 反向代理、强密码和访问限制，不要直接裸露管理端口。订阅 URL 包含凭证，不能贴到公开 issue、截图或日志中。

## 首次登录与使用

1. 首次启动创建数据库和管理员。账号通常为 `admin`，以 `cache/admin_initial_credentials.txt` 为准；密码随机生成，不存在本项目统一默认密码。
2. 登录管理面板，进入“用户与设备”，在 `admin` 行选择“重置密码”，设置自己的强密码。更改后旧凭据文件不代表当前有效密码。
3. 在“分组管理 → M3U 导入”粘贴自己的 M3U 文本；或新建分组并手动添加频道。批量导入时注意追加、合并、替换模式，替换可能改变已有配置。
4. 有远程 M3U 地址时，在“订阅源”新增并配置同步；确认同步结果后检查分组与频道。
5. 在“用户与设备”配置用户、设备凭证与频道权限，在“我的订阅”复制 M3U 和 EPG 地址，填入支持 IPTV 的播放器。
6. 在“节目指南”新增 XMLTV 或脚本 EPG 源，刷新后检查频道匹配；广播节目单不能替代电视节目单。

频道数量不是可播放数量。导入后请用自己有权使用的源测试播放、切换频道和节目单匹配。

## 可选依赖

| 依赖 | 何时需要 |
| --- | --- |
| Python 3 | Python 解析器、EPG 脚本源；服务端包不包含解释器 |
| FFmpeg | DASH 录制、部分封装处理和素材转换 |
| FFprobe | 媒体信息与分辨率检测 |
| Node.js / pnpm / Rust | 从源码构建时需要，运行发行版不需要 |

Python 会尝试从 PATH 寻找 `python3` 或 `python`。安装后重启服务，使进程获得新的 PATH。Windows 可用 `python --version` 检查；Linux/macOS 可用 `python3 --version` 检查。

不要运行来源不明的解析脚本。脚本在服务所在机器执行，应使用受限系统账号运行服务。FFmpeg 安装及再分发应遵循所用构建版本的许可证。

## Docker（自行构建）

本仓库保留 Dockerfile，但不承诺已发布本项目专属镜像；不要将上游镜像误认为包含本仓库的兼容性改动。

```bash
git clone https://github.com/liwei9745/TV-Buddy-Portable.git
cd TV-Buddy-Portable
docker build -t tv-buddy-portable .
docker run -d --name tv-buddy-portable --init \
  -p 127.0.0.1:9900:9900 \
  -v tv-buddy-portable-data:/data \
  tv-buddy-portable
docker exec tv-buddy-portable cat /data/cache/admin_initial_credentials.txt
```

容器中的数据目录为 `/data`。默认镜像不包含 Python，FFmpeg 也是可选依赖。脚本 EPG 需要自行扩展镜像安装 Python；有 FFmpeg 需求可构建时加 `--build-arg WITH_FFMPEG=1`。

## 升级与备份

1. 使用面板备份功能，或停止服务后备份整个实例数据目录。
2. 保留 `tv-buddy.db`、缓存、脚本、录制文件和工具目录；不要将开发机数据复制给其他用户。
3. 停止旧进程，替换服务端程序，再以原来的工作目录和数据库路径启动。
4. 检查登录、频道、订阅、EPG 和日志；失败时使用旧程序及匹配的数据备份回退。

不要在运行中只复制 SQLite 主文件作为完整备份，未合并的 WAL 可能包含新数据。不要随意删除数据库来“重置密码”，这会丢失频道、用户和设备配置。

## 常见问题

**打开页面失败**：确认进程仍在运行、端口没有冲突、地址使用 `/panel`；从其他机器访问时不要使用那台机器自己的 `127.0.0.1`。

**找不到初始密码**：确认当前工作目录和数据库路径，检查对应实例的 `cache/admin_initial_credentials.txt`。已有实例不会因为重启就重新生成新密码。

**导入成功但无法播放**：检查上游有效性、网络可达性、鉴权和请求头、频道工作模式及日志。导入只是保存配置，不是对上游的可用性保证。

**EPG 显示正在采集**：等待已有任务结束，不要连续重复触发；若提示缺少缓存，需要先执行一次采集。查看源的具体错误，而不是只看 HTTP 状态码。

**Python 或 FFmpeg 不可用**：先在服务账号环境中验证可执行文件。交互终端 PATH 与系统服务 PATH 可能不同。

## 从源码构建

先安装 Git、Rust 工具链、Node.js 和 pnpm 9。Windows 还需要 MSVC C++ 构建工具；Linux musl 目标需要对应 C 编译工具链。

```bash
git clone https://github.com/liwei9745/TV-Buddy-Portable.git
cd TV-Buddy-Portable
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend build
cargo build --release --locked
cargo test --locked --all-targets
```

前端构建必须在 Rust 编译前完成，面板资源会嵌入二进制。程序位于 `target/release/`，Windows 文件名带 `.exe`。

## 自动构建与发布

GitHub Actions 用于前端构建、Rust 检查、跨平台服务端打包和校验。普通提交用于验证，手动运行用于取得构建产物；推送 `v` 开头的版本标签触发 Release 发布。具体触发条件及目标以 `.github/workflows/ci.yml` 为准。

- 发布包包含程序、许可证、说明和 SHA256 校验文件。
- 可在 runner 原生运行的目标执行版本和健康检查；交叉编译目标需单独说明未实机验证。
- 不使用生产数据库、私人频道清单或固定管理员密码进行测试。
- 本仓库的二进制发布不依赖 Docker Hub 账号或令牌。
- Actions 日志与 Release 附件生成后才能确认该版本的平台支持情况。

## 致谢与许可证

特别感谢 **HasonHuang / Hason** 开源 [TV-Buddy](https://github.com/HasonHuang/TV-Buddy)。服务端、网页管理面板及大量功能来自上游；本仓库主要整理跨平台兼容、部署文档和发行流程，不将上游成果宣称为原创。

许可证为 [MIT](LICENSE)，保留 `Copyright (c) 2026 Hason`。第三方依赖按各自许可证使用。上游设计和技术文档保留在 `docs/`，其中涉及原仓库的发行地址、镜像和平台描述属于上游背景资料，以本 README 和本仓库实际发行结果为准。
