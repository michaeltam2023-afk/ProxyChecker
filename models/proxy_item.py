"""代理数据结构。

仅定义数据载体，不依赖任何 GUI 或第三方库，便于测试与复用。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class ProxyItem:
    """一个代理条目。

    Attributes:
        ip: 代理 IP 地址。
        port: 代理端口。
    """

    ip: str
    port: int

    @property
    def addr(self) -> str:
        """返回 `ip:port` 形式字符串。"""
        return f"{self.ip}:{self.port}"

    @classmethod
    def from_addr(cls, addr: str) -> Optional["ProxyItem"]:
        """从 `ip:port` 字符串解析为 ProxyItem。

        格式不合法时返回 None。
        """
        if not isinstance(addr, str) or ":" not in addr:
            return None
        parts = addr.rsplit(":", 1)
        if len(parts) != 2:
            return None
        ip = parts[0].strip()
        port_str = parts[1].strip()
        try:
            port = int(port_str)
        except ValueError:
            return None
        if not ip or port <= 0 or port > 65535:
            return None
        return cls(ip=ip, port=port)


def parse_addr(addr: str) -> Optional[Tuple[str, int]]:
    """轻量解析函数：返回 (ip, port) 元组或 None。"""
    item = ProxyItem.from_addr(addr)
    if item is None:
        return None
    return (item.ip, item.port)