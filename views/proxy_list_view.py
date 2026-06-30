"""代理表格视图（左/右通用）。

基于 QTableView + ProxyModel，支持多选、右键菜单。
通过传入不同的菜单配置实现左侧/右侧不同操作。
"""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QMenu,
    QTableView,
)


class ProxyTableView(QTableView):
    """通用代理表格视图。"""

    # 触发给上层执行的动作信号（参数为选中的 addr 列表）
    check_selected = Signal(list)    # 立即检测选中（左侧）
    remove_selected = Signal(list)   # 移除/删除选中
    export_selected = Signal(list)   # 导出选中（右侧）

    # 默认列宽（可手动拖动调整）：地址, 省份, 城市, 运营商, 获取时间, 服务器失效, 实际失效, 有效时长
    _DEFAULT_COLUMN_WIDTHS = [160, 70, 70, 70, 150, 150, 150, 100]

    def __init__(self, side: str = "active", parent=None) -> None:
        """side: 'active' 或 'invalid'，决定右键菜单项。"""
        super().__init__(parent)
        self._side = side

        # 选择行为：整行选择、多选
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)

        # 右键菜单
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_menu)

        # 表头：可调整列宽，可排序
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setSortIndicatorShown(True)
        self.verticalHeader().setDefaultSectionSize(24)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)

        # 交替行色
        self.setAlternatingRowColors(True)
        self.setSortingEnabled(True)

    def setModel(self, model) -> None:  # noqa: N802
        """设置模型后应用默认列宽。"""
        super().setModel(model)
        header = self.horizontalHeader()
        for i, w in enumerate(self._DEFAULT_COLUMN_WIDTHS):
            if i < header.count():
                header.resizeSection(i, w)

    def get_selected_addrs(self) -> List[str]:
        """返回当前选中行的 addr 列表（按选中顺序去重保序）。"""
        addrs: List[str] = []
        seen: set = set()
        # selectedIndexes 可能包含多列，仅取第 0 列
        for idx in self.selectedIndexes():
            if idx.column() != 0:
                continue
            addr = self.model().data(idx, Qt.ItemDataRole.DisplayRole)
            if addr and addr not in seen:
                seen.add(addr)
                addrs.append(addr)
        return addrs

    def _show_menu(self, pos) -> None:
        if not self.selectedIndexes():
            return
        menu = QMenu(self)
        if self._side == "active":
            menu.addAction("立即检测", self._do_check)
            menu.addAction("移除", self._do_remove)
        else:
            menu.addAction("删除选中", self._do_remove)
            menu.addAction("导出选中", self._do_export)
        menu.exec_(self.viewport().mapToGlobal(pos))

    def _do_check(self) -> None:
        self.check_selected.emit(self.get_selected_addrs())

    def _do_remove(self) -> None:
        self.remove_selected.emit(self.get_selected_addrs())

    def _do_export(self) -> None:
        addrs = self.get_selected_addrs()
        if not addrs:
            return
        # 仅 emit 选中地址；文件保存对话框由上层（MainWindow）统一处理，
        # 避免重复弹窗并保持视图层职责单一。
        self.export_selected.emit(addrs)