"""代理数据结构。

仅定义数据载体，不依赖任何 GUI 或第三方库，便于测试与复用。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional, Tuple


def parse_datetime(val: Any) -> Optional[datetime]:
    """宽松解析时间为 datetime。

    支持：datetime 实例、Unix 时间戳（int/float）、ISO 字符串、常见格式字符串。
    解析失败返回 None。
    """
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    if isinstance(val, (int, float)):
        try:
            return datetime.fromtimestamp(float(val))
        except (OSError, ValueError, OverflowError):
            return None
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return None
        # ISO 8601
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            pass
        # 时间戳字符串
        try:
            return datetime.fromtimestamp(float(s))
        except (ValueError, OSError, OverflowError):
            pass
        # 常见格式
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d",
            "%Y/%m/%d",
        ):
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                continue
    return None


@dataclass
class ProxyItem:
    """一个代理条目。

    Attributes:
        ip: 代理 IP 地址。
        port: 代理端口。
        province: 省份。
        city: 城市。
        isp: 运营商。
        obtained_at: 代理被获取/导入的时间（加入有效池的时刻）。
        expire_time: 服务器返回的失效时间（API 声明的有效期截止）。
        invalidated_at: 程序实际判定失效的时间（迁移至无效池的时刻）。
    """

    ip: str
    port: int
    province: Optional[str] = None
    city: Optional[str] = None
    isp: Optional[str] = None
    obtained_at: datetime = field(default_factory=datetime.now)
    expire_time: Optional[datetime] = None
    invalidated_at: Optional[datetime] = None

    @property
    def addr(self) -> str:
        """返回 `ip:port` 形式字符串。"""
        return f"{self.ip}:{self.port}"

    @property
    def duration_seconds(self) -> Optional[int]:
        """实际有效时长（秒）。仅当 invalidated_at 非空时有效。"""
        if self.invalidated_at is None:
            return None
        delta = self.invalidated_at - self.obtained_at
        return max(0, int(delta.total_seconds()))

    @property
    def duration_str(self) -> str:
        """实际有效时长，格式 天:时:分:秒。未失效时返回 "-"。"""
        s = self.duration_seconds
        if s is None:
            return "-"
        d, s = divmod(s, 86400)
        h, s = divmod(s, 3600)
        m, s = divmod(s, 60)
        return f"{d}:{h:02d}:{m:02d}:{s:02d}"

    def invalidate(self, when: Optional[datetime] = None) -> None:
        """标记失效。"""
        self.invalidated_at = when or datetime.now()

    @classmethod
    def from_addr(
        cls,
        addr: str,
        province: Optional[str] = None,
        city: Optional[str] = None,
        isp: Optional[str] = None,
        obtained_at: Optional[datetime] = None,
        expire_time: Optional[datetime] = None,
        invalidated_at: Optional[datetime] = None,
    ) -> Optional["ProxyItem"]:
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
        return cls(
            ip=ip,
            port=port,
            province=province,
            city=city,
            isp=isp,
            obtained_at=obtained_at if obtained_at is not None else datetime.now(),
            expire_time=expire_time,
            invalidated_at=invalidated_at,
        )

    def to_dict(self) -> Dict[str, Any]:
        """序列化为可 JSON 持久化的字典。"""
        return {
            "ip": self.ip,
            "port": self.port,
            "province": self.province,
            "city": self.city,
            "isp": self.isp,
            "obtained_at": self.obtained_at.isoformat(),
            "expire_time": self.expire_time.isoformat() if self.expire_time else None,
            "invalidated_at": self.invalidated_at.isoformat()
            if self.invalidated_at
            else None,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> Optional["ProxyItem"]:
        """从字典反序列化；字段缺失时使用默认值。"""
        if not isinstance(d, dict):
            return None
        ip = d.get("ip")
        port = d.get("port")
        if ip is None or port is None:
            return None
        try:
            port_i = int(port)
        except (TypeError, ValueError):
            return None
        if port_i <= 0 or port_i > 65535:
            return None
        return cls(
            ip=str(ip).strip(),
            port=port_i,
            province=d.get("province"),
            city=d.get("city"),
            isp=d.get("isp"),
            obtained_at=parse_datetime(d.get("obtained_at")) or datetime.now(),
            expire_time=parse_datetime(d.get("expire_time")),
            invalidated_at=parse_datetime(d.get("invalidated_at")),
        )

    def __eq__(self, other: object) -> bool:  # type: ignore[override]
        if not isinstance(other, ProxyItem):
            return NotImplemented
        return self.ip == other.ip and self.port == other.port

    def __hash__(self) -> int:  # type: ignore[override]
        return hash((self.ip, self.port))


def parse_addr(addr: str) -> Optional[Tuple[str, int]]:
    """轻量解析函数：返回 (ip, port) 元组或 None。"""
    if not isinstance(addr, str) or ":" not in addr:
        return None
    parts = addr.rsplit(":", 1)
    if len(parts) != 2:
        return None
    ip = parts[0].strip()
    try:
        port = int(parts[1].strip())
    except ValueError:
        return None
    if not ip or port <= 0 or port > 65535:
        return None
    return (ip, port)