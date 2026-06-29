"""异步辅助函数（纯协程，无自建线程）。

提供在 qasync 事件循环上调度协程的工具，以及时间格式化等。
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Coroutine, Optional


def get_event_loop() -> asyncio.AbstractEventLoop:
    """获取当前事件循环（qasync 已将其设为 Qt 主线程循环）。"""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop


def run_coro(coro: Coroutine[Any, Any, Any]) -> asyncio.Task:
    """在当前事件循环上调度一个协程并返回 Task。

    用于在 Qt 槽函数中触发异步任务（不自建线程）。
    """
    loop = get_event_loop()
    return loop.create_task(coro)


def format_time(dt: Optional[datetime] = None) -> str:
    """格式化为 HH:MM:SS 时间戳。"""
    if dt is None:
        dt = datetime.now()
    return dt.strftime("%H:%M:%S")


def parse_ip_port(addr: str) -> Optional[tuple]:
    """解析 `ip:port` 为 (ip, port) 元组，非法返回 None。"""
    if not isinstance(addr, str) or ":" not in addr:
        return None
    parts = addr.rsplit(":", 1)
    if len(parts) != 2:
        return None
    ip = parts[0].strip()
    try:
        port = int(parts[1].strip())
    except ValueError:
        return None
    if not ip or port <= 0 or port > 65535:
        return None
    return (ip, port)