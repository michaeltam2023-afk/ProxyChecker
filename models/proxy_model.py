"""代理表格模型（QAbstractTableModel）。

仅用于 UI 展示，封装左侧/右侧表格的增删查改操作。
本模块依赖 PySide6，仅被 views / controllers 使用。

列定义：
    0: 代理地址 (ip:port)
    1: 获取时间
    2: 服务器失效时间
    3: 实际失效时间
    4: 有效时长
"""
from __future__ import annotations

from typing import List, Union

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt

from .proxy_item import ProxyItem


# 列标题
COLUMNS: List[str] = [
    "代理地址",
    "省份",
    "城市",
    "运营商",
    "获取时间",
    "服务器失效时间",
    "实际失效时间",
    "有效时长",
]

# 类型别名：模型索引（基类要求兼容 QPersistentModelIndex）
_ModelIndex = Union[QModelIndex, QPersistentModelIndex]


def _fmt_dt(dt) -> str:
    """格式化 datetime 为字符串，None 返回 "-"。"""
    if dt is None:
        return "-"
    try:
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return "-"


class ProxyModel(QAbstractTableModel):
    """代理表格数据模型。

    内部维护一个有序、去重的 ProxyItem 列表，提供与表格视图交互所需接口。
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._items: List[ProxyItem] = []

    # ---------- Qt 模型必需接口 ----------
    def rowCount(self, parent: _ModelIndex = QModelIndex()) -> int:  # noqa: N802
        if isinstance(parent, QModelIndex) and parent.isValid():
            return 0
        if isinstance(parent, QPersistentModelIndex) and parent.isValid():
            return 0
        return len(self._items)

    def columnCount(self, parent: _ModelIndex = QModelIndex()) -> int:  # noqa: N802
        if isinstance(parent, QModelIndex) and parent.isValid():
            return 0
        if isinstance(parent, QPersistentModelIndex) and parent.isValid():
            return 0
        return len(COLUMNS)

    def headerData(  # noqa: N802
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(COLUMNS):
            return COLUMNS[section]
        if orientation == Qt.Orientation.Vertical and 0 <= section < len(self._items):
            return section + 1
        return None

    def data(  # noqa: N802
        self,
        index: _ModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ):
        if not index.isValid() or not (0 <= index.row() < len(self._items)):
            return None
        display = Qt.ItemDataRole.DisplayRole
        edit = Qt.ItemDataRole.EditRole
        tooltip = Qt.ItemDataRole.ToolTipRole
        if role not in (display, edit, tooltip):
            return None
        item = self._items[index.row()]
        col = index.column()
        if col == 0:
            return item.addr
        if col == 1:
            return item.province or "-"
        if col == 2:
            return item.city or "-"
        if col == 3:
            return item.isp or "-"
        if col == 4:
            return _fmt_dt(item.obtained_at)
        if col == 5:
            return _fmt_dt(item.expire_time)
        if col == 6:
            return _fmt_dt(item.invalidated_at)
        if col == 7:
            return item.duration_str
        return None

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:  # noqa: N802
        """排序支持。"""
        self.layoutAboutToBeChanged.emit()
        reverse = order == Qt.SortOrder.DescendingOrder
        self._items.sort(
            key=lambda item: self._get_sort_key(item, column),
            reverse=reverse,
        )
        self.layoutChanged.emit()

    def _get_sort_key(self, item: ProxyItem, column: int):
        """获取排序键值。"""
        from datetime import datetime

        if column == 0:
            return item.addr
        if column == 1:
            return item.province or ""
        if column == 2:
            return item.city or ""
        if column == 3:
            return item.isp or ""
        if column == 4:
            return item.obtained_at
        if column == 5:
            return item.expire_time or datetime.min
        if column == 6:
            return item.invalidated_at or datetime.min
        if column == 7:
            return item.duration_seconds or 0
        return ""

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