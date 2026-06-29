"""代理导入功能（业务逻辑，无 GUI 依赖）。

包含：
- API 提取：异步 GET 请求，解析 JSON，提取 ip:port。
- 本地文件解析：逐行读取 .txt，过滤无效行。
"""
from __future__ import annotations

import json
import os
from typing import List, Tuple

import aiohttp

from config import DEFAULT_FETCH_TIMEOUT


class ProxyImporter:
    """代理导入器。"""

    def __init__(self, fetch_timeout: int = DEFAULT_FETCH_TIMEOUT) -> None:
        self.fetch_timeout = fetch_timeout

    async def fetch_from_api(self, api_url: str) -> List[str]:
        """从 API 提取代理列表。

        预期返回 JSON：
            {"status":"success","data":[{"ip":"x.x.x.x","port":40009}]}

        成功返回 `ip:port` 字符串列表；失败抛出异常（由上层捕获处理）。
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

        result: List[str] = []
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
            result.append(f"{str(ip).strip()}:{port_i}")
        return result

    def parse_file(self, file_path: str) -> List[str]:
        """解析本地 .txt 文件，返回有效 ip:port 列表。

        过滤空行及不含 `:` 的无效行。
        文件不存在或编码错误抛出异常（由上层捕获）。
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
            if not ln or ":" not in ln:
                continue
            result.append(ln)
        return result

    @staticmethod
    def normalize(addr: str) -> str:
        """规范化 ip:port 字符串（去空白）。"""
        return (addr or "").strip()