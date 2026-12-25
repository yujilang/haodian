"""启动后端：python run.py（等价于 uvicorn app.main:app --host 0.0.0.0 --port 8787）。"""
from __future__ import annotations

import socket

import uvicorn

from app.config import APP_PORT, masked_dsn


def lan_addresses() -> list[str]:
    ips: list[str] = []
    try:
        host = socket.gethostname()
        for info in socket.getaddrinfo(host, None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


if __name__ == "__main__":
    print("")
    print("  薅点 · 后端已启动（FastAPI + MySQL）")
    print(f"  本机打开:   http://localhost:{APP_PORT}")
    for ip in lan_addresses():
        print(f"  手机打开:   http://{ip}:{APP_PORT}  （同一 Wi-Fi，Safari 添加到主屏幕）")
    print(f"  接口文档:   http://localhost:{APP_PORT}/docs")
    print(f"  数据库:     {masked_dsn()}")
    print("")
    uvicorn.run("app.main:app", host="0.0.0.0", port=APP_PORT, log_level="info")
