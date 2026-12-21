"""TV-Buddy EPG 脚本源适配：把 fm_epg.py 生成的 XMLTV 打到 stdout。

TV-Buddy 的脚本源只读脚本的 stdout，而 fm_epg.py 把 XML 写文件、把进度打到 stdout。
这里把进度挪到 stderr，再把生成的 XML 原样搬到 stdout。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fm_epg


def main():
    out_path = os.path.join(HERE, "fm_epg_out.xml")
    real_stdout = sys.stdout
    try:
        sys.stdout = sys.stderr
        sys.argv = ["fm_epg.py", "--out", out_path]
        fm_epg.main()
    finally:
        sys.stdout = real_stdout
    with open(out_path, "rb") as handle:
        real_stdout.buffer.write(handle.read())


if __name__ == "__main__":
    main()
