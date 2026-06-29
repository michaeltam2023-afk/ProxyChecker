"""工具层（纯协程辅助，无 GUI 依赖）。"""
from .async_utils import run_coro, format_time

__all__ = ["run_coro", "format_time"]