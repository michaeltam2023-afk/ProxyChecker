"""程序入口：初始化 QApplication 与主窗口，使用 qasync 桥接 asyncio。

运行方式：
    python main.py
"""
from __future__ import annotations

import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from views import MainWindow


def _application_dir() -> str:
    """获取程序所在目录（支持打包后的 frozen 模式）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _resolve_resource(name: str) -> str:
    """定位运行时资源文件路径。

    打包后优先从 PyInstaller 临时解包目录 (sys._MEIPASS) 查找，
    再回退到 exe 所在目录；源码运行时使用脚本目录。
    """
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, name))
    candidates.append(os.path.join(_application_dir(), name))
    for p in candidates:
        if os.path.exists(p):
            return p
    return ""


def _apply_app_icon(app: QApplication) -> None:
    """为应用设置窗口图标，优先使用打包内置的 icon.ico。"""
    icon_path = _resolve_resource("icon.ico")
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))


def main() -> int:
    app = QApplication(sys.argv)
    _apply_app_icon(app)

    # 使用 qasync 将 asyncio 事件循环与 Qt 事件循环合并
    try:
        import qasync
        loop = qasync.QEventLoop(app)
    except Exception:
        # qasync 不可用时回退（检测功能将不可用，但界面可启动）
        loop = None

    if loop is not None:
        import asyncio
        asyncio.set_event_loop(loop)

    window = MainWindow()
    window.show()

    if loop is not None:
        with loop:
            loop.run_forever()
        return 0
    else:
        return app.exec()


if __name__ == "__main__":
    sys.exit(main())