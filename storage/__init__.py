"""存储层：配置与无效代理持久化。

本层不依赖任何 GUI，仅使用标准库，可被命令行或测试脚本复用。
"""
from .config_storage import ConfigStorage
from .invalid_storage import InvalidStorage

__all__ = ["ConfigStorage", "InvalidStorage"]