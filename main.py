"""程序入口：初始化 QApplication 与主窗口，使用 qasync 桥接 asyncio。

运行方式：
    python main.py
"""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from views import MainWindow


def main() -> int:
    app = QApplication(sys.argv)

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