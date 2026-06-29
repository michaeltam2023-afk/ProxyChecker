"""日志区域组件。

显示带时间戳的日志，支持自动滚动到底部、错误标红。
"""
from __future__ import annotations

from PySide6.QtCore import Slot
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit


class LogWidget(QPlainTextEdit):
    """日志显示控件。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(5000)  # 限制行数，防止内存膨胀
        self.setPlaceholderText("📋 日志区域 ...")

    @Slot(str)
    def append_log(self, line: str) -> None:
        """追加普通日志并自动滚动到底部。"""
        self._append_line(line, color=None)

    @Slot(str)
    def append_error(self, line: str) -> None:
        """追加错误日志（红色）。"""
        self._append_line(line, color=QColor("#c0392b"))

    def _append_line(self, line: str, color=None) -> None:
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        if color is not None:
            fmt.setForeground(color)
            cursor.insertText(line + "\n", fmt)
        else:
            cursor.insertText(line + "\n")
        self.setTextCursor(cursor)
        # 自动滚动到底部
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def clear_log(self) -> None:
        self.clear()