"""代理导入功能（业务逻辑，无 GUI 依赖）。

包含：
- API 提取：异步 GET 请求，解析 JSON，提取 ip:port + expire_time。
- 本地文件解析：逐行读取 .txt，过滤无效行。
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import List, Optional

import aiohttp

from config import DEFAULT_FETCH_TIMEOUT
from models import ProxyItem


class ProxyImporter:
    """代理导入器。"""

    def __init__(self, fetch_timeout: int = DEFAULT_FETCH_TIMEOUT) -> None:
        self.fetch_timeout = fetch_timeout

    @staticmethod
    def _parse_expire_time(rec: dict) -> Optional[datetime]:
        """解析 API 返回的 expire_time 字段。

        支持：int/float 时间戳、ISO 字符串、datetime 字符串。
        """
        val = rec.get("expire_time")
        if val is None:
            return None
        if isinstance(val, (int, float)):
            try:
                return datetime.fromtimestamp(float(val))
            except (OSError, ValueError, OverflowError):
                return None
        if isinstance(val, str):
            s = val.strip()
            if not s:
                return None
            # 尝试字符串时间戳
            try:
                return datetime.fromtimestamp(float(s))
            except (ValueError, OSError, OverflowError):
                pass
        return None

    async def fetch_from_api(self, api_url: str) -> List[ProxyItem]:
        """从 API 提取代理列表。

        预期返回 JSON：
            {"status":"success","data":[{"ip":"x.x.x.x","port":40009,"expire_time":1234567890}]}

        成功返回 ProxyItem 列表（含 expire_time）；失败抛出异常。
        """
        if not isinstance(api_url, str) or not api_url:
            raise ValueError("API 地址为空")

        timeout = aiohttp.ClientTimeout(total=self.fetch_timeout)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(api_url) as resp:
                text = await resp.text()
        # 解析 JSON
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(f"返回非 JSON 格式: {e}") from e

        if not isinstance(data, dict):
            raise ValueError("返回 JSON 结构异常（非对象）")

        items = data.get("data")
        if not isinstance(items, list):
            # 某些 API 可能直接返回 [{"ip":..,"port":..}]
            if isinstance(data, list):
                items = data
            else:
                raise ValueError("返回 JSON 缺少 data 数组")

        result: List[ProxyItem] = []
        for rec in items:
            if not isinstance(rec, dict):
                continue
            ip = rec.get("ip")
            port = rec.get("port")
            if ip is None or port is None:
                continue
            try:
                port_i = int(port)
            except (TypeError, ValueError):
                continue
            if port_i <= 0 or port_i > 65535:
                continue
            expire_time = self._parse_expire_time(rec)
            item = ProxyItem.from_addr(
                f"{str(ip).strip()}:{port_i}", expire_time=expire_time
            )
            if item is not None:
                result.append(item)
        return result

    def parse_file(self, file_path: str) -> List[str]:
        """解析本地 .txt 文件，返回有效 ip:port 列表。

        支持两种格式：
        1) 纯文本：每行 ip:port
        2) JSON Lines：每行 {"ip":"x.x.x.x","port":1234,...}（invalid_proxies.txt 格式）

        过滤空行及无效行。文件不存在或编码错误抛出异常。
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")
        result: List[str] = []
        # 尝试 utf-8，失败回退 gbk（Windows 常见）
        for enc in ("utf-8", "gbk", "latin-1"):
            try:
                with open(file_path, "r", encoding=enc) as f:
                    lines = f.readlines()
                break
            except UnicodeDecodeError:
                continue
        else:
            raise UnicodeDecodeError("utf-8", b"", 0, 1, "无法解码文件")

        for ln in lines:
            ln = ln.strip()
            if not ln:
                continue
            # 先尝试 JSON 行（兼容 invalid_proxies.txt 格式）
            if ln.startswith("{"):
                try:
                    d = json.loads(ln)
                    ip = d.get("ip")
                    port = d.get("port")
                    if ip is not None and port is not None:
                        try:
                            port_i = int(port)
                            if 0 < port_i <= 65535:
                                result.append(f"{str(ip).strip()}:{port_i}")
                                continue
                        except (TypeError, ValueError):
                            pass
                except (json.JSONDecodeError, TypeError, ValueError):
                    pass
            # 回退到纯 ip:port
            if ":" in ln:
                result.append(ln)
        return result

    @staticmethod
    def normalize(addr: str) -> str:
        """规范化 ip:port 字符串（去空白）。"""
        return (addr or "").strip()