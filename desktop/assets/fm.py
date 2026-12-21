#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# 央广 radio.cn 上游解析器(直播)—— iptv-proxy resolver 契约
#
#   用法:  python3 fm.py <broadCastId>
#     <broadCastId> : 广播频率号(对应原 PHP ?id=,默认 641)
#
# 无回看;缓存交给 iptv-proxy。
#
# 代理(可选): 只代理"向接口要地址"这一步(http.client 直发,纯标准库
# 实现 SOCKS5 隧道,支持无认证/账密;http 代理走 CONNECT 隧道)。
#   优先级: 环境变量 FM_PROXY > 下方 PROXY 常量;空 = 直连。
#   例: FM_PROXY=socks5h://user:pass@127.0.0.1:1080
#

import os
import sys
import ssl
import json
import socket
import base64
import struct
import urllib.parse
import http.client
from datetime import date

API_HOST = "ytapi.radio.cn"
API_PATH = "/ytsrv/srv/interactive/program/list"
HTTP_TIMEOUT = 6          # 单次超时;总尝试 2 次,压在面板 30 秒内
MAX_ATTEMPTS = 2
PROXY = ""                 # 长期固定代理写这里,如 socks5h://user:pass@host:port
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36")
# 候选字段优先级(2026-12-07 实测后改定):字段名是历史遗留、与内容对不上
# ——"Mp3"字段常给 HLS、真 MP3 端点多已下线;取链先按 URL 后缀分档,
# .m3u8 组内按此序取,整台没有 m3u8 时才用 .mp3 兜底。
LINK_KEYS = (
    "broadcastPlayUrlHighMp3",
    "playUrlHigh",
    "broadcastPlayUrlMp3",
    "broadcastPlayUrl",
)


def log(msg):
    sys.stderr.write(str(msg) + "\n")


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("代理连接中断")
        buf += chunk
    return buf


def socks5_connect(proxy, dst_host, dst_port, timeout):
    """纯标准库 SOCKS5 隧道:连上代理并 CONNECT 到目标,返回已通的 socket。
    域名交给代理解析(socks5h 语义),支持无认证与账密认证。"""
    sock = socket.create_connection((proxy.hostname, proxy.port or 1080),
                                    timeout=timeout)
    try:
        user = urllib.parse.unquote(proxy.username) if proxy.username else None
        pw = urllib.parse.unquote(proxy.password) if proxy.password else None
        methods = [0x00] + ([0x02] if user is not None else [])
        sock.sendall(bytes([0x05, len(methods)] + methods))
        ver, method = _recv_exact(sock, 2)
        if ver != 0x05 or method == 0xFF:
            raise ConnectionError("SOCKS5 协商失败")
        if method == 0x02:
            ub = user.encode()
            pb = (pw or "").encode()
            sock.sendall(b"\x01" + bytes([len(ub)]) + ub
                         + bytes([len(pb)]) + pb)
            if _recv_exact(sock, 2)[1] != 0x00:
                raise ConnectionError("SOCKS5 账密认证失败")
        host_b = dst_host.encode()
        sock.sendall(b"\x05\x01\x00\x03" + bytes([len(host_b)]) + host_b
                     + struct.pack(">H", dst_port))
        head = _recv_exact(sock, 4)
        if head[1] != 0x00:
            raise ConnectionError(f"SOCKS5 CONNECT 失败(rep={head[1]})")
        atyp = head[3]
        if atyp == 0x01:
            _recv_exact(sock, 4)
        elif atyp == 0x03:
            _recv_exact(sock, _recv_exact(sock, 1)[0])
        elif atyp == 0x04:
            _recv_exact(sock, 16)
        _recv_exact(sock, 2)
        return sock
    except Exception:
        sock.close()
        raise


class SocksHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, proxy, **kw):
        super().__init__(host, **kw)
        self._proxy = proxy

    def connect(self):
        self.sock = socks5_connect(self._proxy, self.host, self.port,
                                   self.timeout)
        self.sock = self._context.wrap_socket(self.sock,
                                              server_hostname=self.host)


def open_connection(proxy_url):
    """按代理配置返回一个连到 API 的 HTTPSConnection(未发送)。"""
    if not proxy_url:
        return http.client.HTTPSConnection(API_HOST, timeout=HTTP_TIMEOUT)
    p = urllib.parse.urlparse(proxy_url)
    if p.scheme in ("socks5", "socks5h"):
        return SocksHTTPSConnection(API_HOST, p, timeout=HTTP_TIMEOUT)
    if p.scheme == "http":
        conn = http.client.HTTPSConnection(p.hostname, p.port or 80,
                                           timeout=HTTP_TIMEOUT)
        headers = {}
        if p.username:
            cred = base64.b64encode(
                f"{urllib.parse.unquote(p.username)}:"
                f"{urllib.parse.unquote(p.password or '')}".encode()
            ).decode()
            headers["Proxy-Authorization"] = "Basic " + cred
        conn.set_tunnel(API_HOST, 443, headers=headers)
        return conn
    raise ValueError(f"不支持的代理协议: {p.scheme}")


def fetch_json(broadcast_id, proxy_url):
    today = date.today().strftime("%Y-%m-%d")
    post = urllib.parse.urlencode({
        "startdate": "",
        "enddate": today,
        "broadCastId": broadcast_id,
    }).encode()
    last_err = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        conn = open_connection(proxy_url)
        try:
            # http.client 的 putheader 保留头名原样,不像 urllib 会 title-case
            conn.putrequest("POST", API_PATH)
            conn.putheader("equipmentsource", "WEB")
            conn.putheader("Content-Type",
                           "application/x-www-form-urlencoded")
            conn.putheader("User-Agent", UA)
            conn.putheader("Content-Length", str(len(post)))
            conn.endheaders(post)
            resp = conn.getresponse()
            body = resp.read().decode("utf-8", "ignore")
            if resp.status != 200:
                raise ConnectionError(f"HTTP {resp.status}")
            return json.loads(body)
        except Exception as e:
            last_err = e
            log(f"请求失败(第 {attempt}/{MAX_ATTEMPTS} 次): {e}")
        finally:
            try:
                conn.close()
            except Exception:
                pass
    log(f"请求最终失败: {last_err}")
    return None


def fetch_url(broadcast_id, proxy_url):
    j = fetch_json(broadcast_id, proxy_url)
    if j is None:
        return None
    # 兼容字段在顶层或 data 下,先把候选按字段优先级收齐;
    # 只认 http(s) 地址——上游会给 "null" 这类垃圾串,不是 URL 就当没有
    candidates = []
    for node in (j, j.get("data") if isinstance(j.get("data"), dict) else None):
        if not isinstance(node, dict):
            continue
        for key in LINK_KEYS:
            u = node.get(key)
            if (isinstance(u, str)
                    and u.lower().startswith(("http://", "https://"))
                    and u not in candidates):
                candidates.append(u)
    # 第一档:.m3u8(直播 HLS);第二档:其余(.mp3 等)兜底
    for u in candidates:
        if u.split("?")[0].lower().endswith(".m3u8"):
            return u
    if candidates:
        return candidates[0]
    log("未找到可用播放链接")
    return None


def main():
    channel = sys.argv[1].strip() if len(sys.argv) > 1 else "641"
    if len(sys.argv) > 2 and sys.argv[2].strip():
        log("radio 不支持回看,忽略 playseek")
    if not channel:
        channel = "641"
    # 没显式指定时认系统环境代理(HTTPS_PROXY),都没有才真直连
    proxy_url = (os.environ.get("FM_PROXY") or PROXY
                 or os.environ.get("HTTPS_PROXY")
                 or os.environ.get("https_proxy") or "")

    url = fetch_url(channel, proxy_url)
    if not url:
        log("解析失败")
        sys.exit(1)
    print(url)


if __name__ == "__main__":
    main()
