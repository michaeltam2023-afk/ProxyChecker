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
from models.proxy_item import parse_datetime


class ProxyImporter:
    """代理导入器。"""

    def __init__(self, fetch_timeout: int = DEFAULT_FETCH_TIMEOUT) -> None:
        self.fetch_timeout = fetch_timeout

    @staticmethod
    def _parse_expire_time(rec: dict) -> Optional[datetime]:
        """解析 API 返回的 expire_time 字段。

        支持：int/float 时间戳、ISO 字符串、datetime 字符串、datetime 实例。
        """
        return parse_datetime(rec.get("expire_time"))

    @staticmethod
    def _parse_proxy_record(rec: dict) -> Optional[ProxyItem]:
        """从字典解析 ProxyItem，提取所有支持的字段。

        字段：ip, port, province, city, isp, expire_time, obtained_at, invalidated_at
        ip 和 port 为必填。字符串类型的时间字段会被解析为 datetime。
        """
        if not isinstance(rec, dict):
            return None
        ip = rec.get("ip")
        port = rec.get("port")
        if ip is None or port is None:
            return None
        try:
            port_i = int(port)
        except (TypeError, ValueError):
            return None
        if port_i <= 0 or port_i > 65535:
            return None
        return ProxyItem(
            ip=str(ip).strip(),
            port=port_i,
            province=rec.get("province"),
            city=rec.get("city"),
            isp=rec.get("isp"),
            expire_time=ProxyImporter._parse_expire_time(rec),
            obtained_at=parse_datetime(rec.get("obtained_at")) or datetime.now(),
            invalidated_at=parse_datetime(rec.get("invalidated_at")),
        )

    async def fetch_from_api(self, api_url: str) -> List[ProxyItem]:
        """从 API 提取代理列表。

        支持三种格式：
        1) {"status": "success", "data": [{...}]} - 带 status 的标准格式
        2) [{...}] - 直接返回数组
        3) JSON Lines 格式

        成功返回 ProxyItem 列表（含 expire_time、province、city、isp 等字段）；
        失败返回有几种情况，status不是success的情况，info要展示到界面：
        { "info":"API订单过期，温馨提示：订单有效期：日期（2026-06-30 21:07:39）,已经过期了！请及时续费或充值。", "status":"302" }
        { "info":"提取数量大于剩余数量，剩余数量为：64", "status":"204" }
        返回失败，抛出info内容作异常。
        其他失败也抛出对应异常
        """
        if not isinstance(api_url, str) or not api_url:
            raise ValueError("API 地址为空")

        timeout = aiohttp.ClientTimeout(total=self.fetch_timeout)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(api_url) as resp:
                # HTTP 层错误检查
                if resp.status != 200:
                    text = await resp.text()
                    raise ValueError(f"HTTP {resp.status}: {text[:200]}")
                text = await resp.text()

        # 尝试解析完整 JSON
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            # 尝试 JSON Lines 格式
            result: List[ProxyItem] = []
            for ln in text.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    d = json.loads(ln)
                    item = self._parse_proxy_record(d)
                    if item is not None:
                        result.append(item)
                except (json.JSONDecodeError, TypeError, ValueError):
                    # 尝试纯 ip:port 格式
                    if ":" in ln:
                        item = ProxyItem.from_addr(ln)
                        if item is not None:
                            result.append(item)
            if result:
                return result
            raise ValueError("返回非 JSON 格式或 JSON Lines 格式")

        # 格式 1: 带 status 的标准格式
        if isinstance(data, dict):
            # 检查 status 字段，处理错误返回
            status = data.get("status")
            if status is not None and status != "success":
                info = data.get("info") or data.get("message") or "未知错误"
                raise ValueError(info)
            items = data.get("data")
            if isinstance(items, list):
                result = []
                for rec in items:
                    item = self._parse_proxy_record(rec)
                    if item is not None:
                        result.append(item)
                return result
            # status=success 但无 data 数组，视为空结果
            if status == "success":
                return []

        # 格式 2: 直接返回数组
        if isinstance(data, list):
            result = []
            for rec in data:
                item = self._parse_proxy_record(rec)
                if item is not None:
                    result.append(item)
            return result

        raise ValueError("返回 JSON 结构异常")

    def parse_file(self, file_path: str) -> List[ProxyItem]:
        """解析本地文件，返回 ProxyItem 列表。

        支持三种格式：
        1) 纯文本：每行 ip:port
        2) JSON Lines：每行 {"ip": "125.94.173.137", "port": 40037, "obtained_at": "2026-06-30T16:19:49.429304", "expire_time": null, "invalidated_at": "2026-06-30T16:20:33.598112"}（invalid_proxies.txt 格式）
        3) JSON from server: 跟服务器返回的格式一样：
        {
            "status": "success",
            "left_time": "",
            "number": 3484,
            "data": [{
                    "ip": "220.187.201.49",
                    "port": 40012,
                    "province": "浙江",
                    "city": "绍兴",
                    "isp": "电信",
                    "expire_time": "2026-06-30 21:04:12"
                },{}]
        }

        过滤空行及无效行。文件不存在或编码错误抛出异常。
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")

        # 尝试 utf-8，失败回退 gbk（Windows 常见）
        for enc in ("utf-8", "gbk", "latin-1"):
            try:
                with open(file_path, "r", encoding=enc) as f:
                    content = f.read()
                break
            except UnicodeDecodeError:
                continue
        else:
            raise UnicodeDecodeError("utf-8", b"", 0, 1, "无法解码文件")

        # 先尝试格式 3: 完整 JSON 对象（服务器格式）
        try:
            data = json.loads(content)
            if isinstance(data, dict):
                items = data.get("data")
                if isinstance(items, list):
                    result: List[ProxyItem] = []
                    for rec in items:
                        item = self._parse_proxy_record(rec)
                        if item is not None:
                            result.append(item)
                    if result:
                        return result
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

        # 格式 1 和 2: 逐行解析
        result: List[ProxyItem] = []
        for ln in content.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            # 先尝试 JSON 行（兼容 invalid_proxies.txt 格式）
            if ln.startswith("{"):
                try:
                    d = json.loads(ln)
                    item = self._parse_proxy_record(d)
                    if item is not None:
                        result.append(item)
                        continue
                except (json.JSONDecodeError, TypeError, ValueError):
                    pass
            # 回退到纯 ip:port
            if ":" in ln:
                item = ProxyItem.from_addr(ln)
                if item is not None:
                    result.append(item)
        return result

    @staticmethod
    def normalize(addr: str) -> str:
        """规范化 ip:port 字符串（去空白）。"""
        return (addr or "").strip()