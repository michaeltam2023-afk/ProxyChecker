"""无效代理持久化（invalid_proxies.txt）。

采用内存 Set 去重 + 增量追加，避免每次写入前读取全文。
"""
from __future__ import annotations

import os
from typing import Iterable, List, Set

from config import INVALID_PROXIES_FILE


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

    def load(self) -> List[str]:
        """启动时加载已存无效代理列表，并填充内存集合。

        文件不存在时返回空列表。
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
        result: List[str] = []
        for ln in lines:
            if ln not in seen:
                seen.add(ln)
                result.append(ln)
        self._on_disk = seen
        return result

    def add_many(self, addrs: Iterable[str]) -> List[str]:
        """增量写入多个无效代理；返回真正新写入磁盘的地址列表。

        已存在的不会重复写入。
        """
        newly: List[str] = []
        to_write: List[str] = []
        for a in addrs:
            a = (a or "").strip()
            if not a or a in self._on_disk:
                continue
            self._on_disk.add(a)
            to_write.append(a)
            newly.append(a)
        if to_write:
            try:
                with open(self._path, "a", encoding="utf-8") as f:
                    for a in to_write:
                        f.write(a + "\n")
            except OSError:
                # 写入失败：回滚内存集合
                for a in to_write:
                    self._on_disk.discard(a)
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