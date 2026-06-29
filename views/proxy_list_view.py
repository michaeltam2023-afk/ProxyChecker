"""代理列表视图（左/右通用）。

支持多选、右键菜单。通过传入不同的菜单配置实现左侧/右侧不同操作。
"""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QListView,
    QMenu,
)


class ProxyListView(QListView):
    """通用代理列表视图。"""

    # 触发给上层执行的动作信号
    check_selected = Signal(list)    # 立即检测选中（左侧）
    remove_selected = Signal(list)   # 移除/删除选中
    export_selected = Signal(list)   # 导出选中（右侧）

    def __init__(self, side: str = "active", parent=None) -> None:
        """side: 'active' 或 'invalid'，决定右键菜单项。"""
        super().__init__(parent)
        self._side = side
        self.setSelectionMode(QListView.ExtendedSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_menu)
        self.setUniformItemSizes(True)
        self.setEditTriggers(QListView.NoEditTriggers)

    def get_selected_addrs(self) -> List[str]:
        """返回当前选中项的 addr 列表。"""
        addrs: List[str] = []
        for idx in self.selectedIndexes():
            addrs.append(self.model().data(idx, Qt.DisplayRole))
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