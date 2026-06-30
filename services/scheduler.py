"""定时检测调度器（业务逻辑，无 GUI 依赖）。

使用 asyncio 协程实现定时循环，通过 asyncio.Event 控制停止。
不创建任何线程；与 UI 通信通过回调函数解耦。
"""
from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

from config import DEFAULT_CHECK_INTERVAL, MIN_CHECK_INTERVAL, MAX_CHECK_INTERVAL, clamp_interval
from .checker import ProxyCheckerEngine


# 回调类型约定
# - on_round_start(): 每轮检测开始时调用
# - on_round_end(results: Dict[(ip,port), (bool, str)]): 每轮检测结束时调用
# - on_log(msg: str): 日志输出
# - on_error(msg: str): 致命错误（循环崩溃）
RoundEndCallback = Callable[[Dict[Tuple[str, int], Tuple[bool, str]]], None]
LogCallback = Callable[[str], None]
SourceProvider = Callable[[], List[Tuple[str, int]]]


class ProxyScheduler:
    """定时检测调度器。

    持有 ProxyCheckerEngine 实例，周期性获取待检代理并执行批量检测。
    通过回调将结果/日志回传给上层（Controller），自身不依赖 Qt。
    """

    def __init__(self, engine: ProxyCheckerEngine) -> None:
        self._engine = engine
        self._interval: int = DEFAULT_CHECK_INTERVAL
        self._running: bool = False
        self._stop_event: asyncio.Event = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._fail_streak: int = 0  # 连续全失败轮次

        # 回调
        self._on_round_start: Optional[Callable[[], None]] = None
        self._on_round_end: Optional[RoundEndCallback] = None
        self._on_log: Optional[LogCallback] = None
        self._on_error: Optional[LogCallback] = None
        self._on_stopped: Optional[Callable[[], None]] = None

        # 待检代理来源（由 Controller 注入，返回当前有效代理列表）
        self._source_provider: Optional[SourceProvider] = None

    # ---------- 回调注册 ----------
    def set_callbacks(
        self,
        on_round_start: Optional[Callable[[], None]] = None,
        on_round_end: Optional[RoundEndCallback] = None,
        on_log: Optional[LogCallback] = None,
        on_error: Optional[LogCallback] = None,
        on_stopped: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_round_start = on_round_start
        self._on_round_end = on_round_end
        self._on_log = on_log
        self._on_error = on_error
        self._on_stopped = on_stopped

    def set_source_provider(self, provider: SourceProvider) -> None:
        """注入待检代理来源函数（返回 [(ip, port), ...]）。"""
        self._source_provider = provider

    # ---------- 状态 ----------
    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def interval(self) -> int:
        return self._interval

    def set_interval(self, interval: int) -> None:
        """动态修改周期，立即生效（影响下一轮休眠）。"""
        self._interval = clamp_interval(interval)

    # ---------- 启停 ----------
    def start(self, interval: Optional[int] = None) -> None:
        """启动调度循环。若已在运行则忽略。"""
        if self._running:
            return
        if interval is not None:
            self._interval = clamp_interval(interval)
        self._running = True
        self._stop_event.clear()
        self._fail_streak = 0
        # 使用 ensure_future 兼容 Qt/qasync 启动时序（循环已设置但尚未运行）
        self._task = asyncio.ensure_future(self._loop())

    async def stop(self) -> None:
        """停止调度循环，等待当前轮次完成后退出。"""
        if not self._running:
            return
        self._running = False
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=None)
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None

    # ---------- 循环主体 ----------
    async def _loop(self) -> None:
        """调度循环：检测 → 休眠（可被停止事件打断）→ 重复。"""
        try:
            while self._running:
                await self._run_once()
                if not self._running:
                    break
                # 休眠，但可被停止事件提前唤醒
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(), timeout=float(self._interval)
                    )
                    # 事件被 set 即停止
                    break
                except asyncio.TimeoutError:
                    # 正常超时：进入下一轮
                    continue
        except asyncio.CancelledError:
            pass
        except Exception as e:
            self._log(f"调度循环异常崩溃: {type(e).__name__}: {e}", error=True)
            self._running = False
        finally:
            self._running = False
            if self._on_stopped is not None:
                try:
                    self._on_stopped()
                except Exception:
                    pass

    async def _run_once(self) -> None:
        """执行单轮检测。"""
        if self._on_round_start is not None:
            try:
                self._on_round_start()
            except Exception:
                pass

        # 获取待检代理
        proxies: List[Tuple[str, int]] = []
        if self._source_provider is not None:
            try:
                proxies = list(self._source_provider())
            except Exception as e:
                self._log(f"获取待检代理失败: {e}", error=True)

        if not proxies:
            self._log("待检池为空，跳过检测")
            self._fail_streak = 0  # 空池不计入失败
            return

        self._log(f"开始检测 {len(proxies)} 个代理 ...")
        try:
            results = await self._engine.check_batch_detail(proxies)
        except Exception as e:
            self._log(f"检测引擎异常: {e}", error=True)
            return

        # 回传结果
        if self._on_round_end is not None:
            try:
                self._on_round_end(results)
            except Exception:
                pass

        # 连续全失败告警
        any_valid = any(ok for ok, _ in results.values())
        if any_valid:
            self._fail_streak = 0
        else:
            self._fail_streak += 1
            if self._fail_streak >= 3:
                self._log(
                    "警告：检测目标 URL 可能不可达，请检查！",
                    error=True,
                )
                # 输出一次后重置，避免刷屏
                self._fail_streak = 0

    # ---------- 单次手动检测 ----------
    async def run_once(
        self, proxies: List[Tuple[str, int]]
    ) -> Dict[Tuple[str, int], Tuple[bool, str]]:
        """执行一次单轮检测（手动全量检测用），不进入循环。"""
        if not proxies:
            return {}
        return await self._engine.check_batch_detail(proxies)

    # ---------- 日志 ----------
    def _log(self, msg: str, error: bool = False) -> None:
        cb = self._on_error if error else self._on_log
        if cb is not None:
            try:
                cb(msg)
            except Exception:
                pass