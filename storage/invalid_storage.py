"""无效代理持久化（invalid_proxies.txt）。

采用内存 Set 去重 + 增量追加，避免每次写入前读取全文。

存储格式：JSON Lines（每行一个 ProxyItem 序列化字典）。
为向后兼容，加载时若某行非 JSON，则按纯 ip:port 字符串解析。
"""
from __future__ import annotations

import json
import os
from typing import Iterable, List, Optional, Set

from config import INVALID_PROXIES_FILE
from models.proxy_item import ProxyItem


class InvalidStorage:
    """无效代理存储器。

    维护一个内存集合记录已落盘的代理，新增时先查集合再追加写文件。
    """

    def __init__(self, path: str = INVALID_PROXIES_FILE) -> None:
        self._path = path
        self._on_disk: Set[str] = set()

    @property
    def path(self) -> str:
        return self._path

    def load(self) -> List[ProxyItem]:
        """启动时加载已存无效代理列表，并填充内存集合。

        文件不存在时返回空列表。
        兼容旧纯文本格式与 JSON Lines 格式。
        """
        self._on_disk = set()
        if not os.path.exists(self._path):
            return []
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                lines = [ln.strip() for ln in f if ln.strip()]
        except (OSError, UnicodeDecodeError):
            return []
        # 去重保序
        seen: Set[str] = set()
        result: List[ProxyItem] = []
        for ln in lines:
            item: Optional[ProxyItem] = None
            # 优先尝试 JSON 行
            if ln.startswith("{"):
                try:
                    d = json.loads(ln)
                    item = ProxyItem.from_dict(d)
                except (json.JSONDecodeError, TypeError, ValueError):
                    item = None
            # 回退到纯 ip:port
            if item is None:
                item = ProxyItem.from_addr(ln)
            if item is None:
                continue
            if item.addr in seen:
                continue
            seen.add(item.addr)
            result.append(item)
        self._on_disk = seen
        return result

    def add_many(self, items: Iterable[ProxyItem]) -> List[ProxyItem]:
        """增量写入多个无效代理；返回真正新写入磁盘的条目列表。

        已存在的不会重复写入。
        """
        newly: List[ProxyItem] = []
        to_write: List[str] = []
        for it in items:
            if not isinstance(it, ProxyItem):
                continue
            if it.addr in self._on_disk:
                continue
            self._on_disk.add(it.addr)
            to_write.append(json.dumps(it.to_dict(), ensure_ascii=False))
            newly.append(it)
        if to_write:
            try:
                with open(self._path, "a", encoding="utf-8") as f:
                    for line in to_write:
                        f.write(line + "\n")
            except OSError:
                # 写入失败：回滚内存集合
                for it in newly:
                    self._on_disk.discard(it.addr)
                newly = []
        return newly

    def contains(self, addr: str) -> bool:
        return (addr or "").strip() in self._on_disk

    def get_all(self) -> List[str]:
        """返回内存集合中的全部地址。"""
        return list(self._on_disk)

    def clear_file(self) -> bool:
        """清空磁盘文件并重置内存集合。"""
        self._on_disk = set()
        try:
            with open(self._path, "w", encoding="utf-8") as f:
                f.write("")
            return True
        except OSError:
            return False