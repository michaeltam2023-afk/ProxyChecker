"""代理列表模型（QAbstractListModel）。

仅用于 UI 展示，封装左侧/右侧列表的增删查改操作。
本模块依赖 PySide6，仅被 views / controllers 使用。
"""
from __future__ import annotations

from typing import List

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt

from .proxy_item import ProxyItem


class ProxyModel(QAbstractListModel):
    """代理列表数据模型。

    内部维护一个有序、去重的 ProxyItem 列表，提供与列表视图交互所需接口。
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._items: List[ProxyItem] = []

    # ---------- Qt 模型必需接口 ----------
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._items)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):  # noqa: N802
        if not index.isValid() or not (0 <= index.row() < len(self._items)):
            return None
        item = self._items[index.row()]
        if role in (Qt.DisplayRole, Qt.EditRole):
            return item.addr
        return None

    # ---------- 业务方法 ----------
    def add_item(self, item: ProxyItem) -> bool:
        """追加单个代理；若已存在则返回 False（不更新）。"""
        if item in self._items:
            return False
        row = len(self._items)
        self.beginInsertRows(QModelIndex(), row, row)
        self._items.append(item)
        self.endInsertRows()
        return True

    def add_items(self, items: List[ProxyItem]) -> List[str]:
        """批量追加；返回被跳过的重复地址列表。"""
        skipped: List[str] = []
        # 仅追加不重复者，统一一次插入通知
        new_items: List[ProxyItem] = []
        seen = set(self._items)
        for it in items:
            if it in seen:
                skipped.append(it.addr)
                continue
            seen.add(it)
            new_items.append(it)
        if new_items:
            first = len(self._items)
            last = first + len(new_items) - 1
            self.beginInsertRows(QModelIndex(), first, last)
            self._items.extend(new_items)
            self.endInsertRows()
        return skipped

    def remove_addrs(self, addrs: List[str]) -> None:
        """删除匹配 addr 的条目。"""
        addr_set = {a.strip() for a in addrs if a}
        if not addr_set:
            return
        # 反向遍历删除
        for row in range(len(self._items) - 1, -1, -1):
            if self._items[row].addr in addr_set:
                self.beginRemoveRows(QModelIndex(), row, row)
                del self._items[row]
                self.endRemoveRows()

    def clear(self) -> None:
        """清空全部条目。"""
        if not self._items:
            return
        self.beginResetModel()
        self._items.clear()
        self.endResetModel()

    def get_items(self) -> List[ProxyItem]:
        """返回当前条目副本。"""
        return list(self._items)

    def get_addrs(self) -> List[str]:
        """返回当前 addr 字符串列表。"""
        return [it.addr for it in self._items]

    def contains(self, item: ProxyItem) -> bool:
        return item in self._items

    def contains_addr(self, addr: str) -> bool:
        return any(it.addr == addr for it in self._items)

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, item: ProxyItem) -> bool:  # type: ignore[override]
        return item in self._items