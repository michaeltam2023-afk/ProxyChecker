"""ProxyScheduler 单元测试。

使用 mock 引擎与短周期，验证启停、周期变更、空池、结果回调等核心功能。
"""
from __future__ import annotations

import asyncio
import unittest
from typing import Dict, List, Tuple

from services.scheduler import ProxyScheduler


def _run(coro):
    """同步运行协程，使用独立事件循环并在结束后关闭。"""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class FakeEngine:
    """伪检测引擎，可控返回结果。"""

    def __init__(self) -> None:
        self.detail_results: Dict[Tuple[str, int], Tuple[bool, str]] = {}
        self.call_count = 0

    async def check_batch_detail(
        self, proxies: List[Tuple[str, int]]
    ) -> Dict[Tuple[str, int], Tuple[bool, str]]:
        self.call_count += 1
        return {p: self.detail_results.get(p, (False, "mock")) for p in proxies}


class TestProxyScheduler(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = FakeEngine()
        self.scheduler = ProxyScheduler(self.engine)  # type: ignore

    def test_initial_state(self) -> None:
        self.assertFalse(self.scheduler.is_running)

    def test_set_interval_clamp(self) -> None:
        self.scheduler.set_interval(3)   # 小于最小值 → 钳制
        self.assertGreaterEqual(self.scheduler.interval, 5)
        self.scheduler.set_interval(99999)  # 大于最大值 → 钳制
        self.assertLessEqual(self.scheduler.interval, 3600)

    def test_start_idempotent(self) -> None:
        """重复 start 不应创建多个任务。"""
        async def go():
            self.scheduler.start(interval=5)
            task1 = self.scheduler._task
            self.scheduler.start(interval=5)
            self.assertIs(self.scheduler._task, task1)
            # 清理
            await self.scheduler.stop()

        _run(go())

    def test_run_once_empty(self) -> None:
        """手动单次检测，空列表返回空。"""
        result = _run(self.scheduler.run_once([]))
        self.assertEqual(result, {})

    def test_run_once_with_proxies(self) -> None:
        self.engine.detail_results = {
            ("1.1.1.1", 80): (True, "ok"),
            ("2.2.2.2", 80): (False, "timeout"),
        }
        result = _run(self.scheduler.run_once([("1.1.1.1", 80), ("2.2.2.2", 80)]))
        self.assertEqual(result[("1.1.1.1", 80)], (True, "ok"))
        self.assertEqual(result[("2.2.2.2", 80)], (False, "timeout"))

    def test_loop_empty_pool_logs(self) -> None:
        """空池运行一轮应输出跳过日志并停止。"""
        logs: List[str] = []
        self.scheduler.set_callbacks(on_log=lambda m: logs.append(m))
        self.scheduler.set_source_provider(lambda: [])
        self.scheduler.set_interval(5)

        async def go():
            self.scheduler.start()
            await asyncio.sleep(0.2)
            await self.scheduler.stop()

        _run(go())
        self.assertTrue(any("待检池为空" in m for m in logs))

    def test_loop_with_results_callback(self) -> None:
        """有代理时触发 on_round_end 回调。"""
        results_received: List[Dict] = []
        self.scheduler.set_callbacks(
            on_round_end=lambda r: results_received.append(r)
        )
        self.scheduler.set_source_provider(lambda: [("1.1.1.1", 80)])
        self.engine.detail_results = {("1.1.1.1", 80): (True, "200")}
        self.scheduler.set_interval(5)

        async def go():
            self.scheduler.start()
            await asyncio.sleep(0.3)
            await self.scheduler.stop()

        _run(go())
        self.assertGreaterEqual(self.engine.call_count, 1)
        self.assertGreaterEqual(len(results_received), 1)
        self.assertEqual(
            results_received[0][("1.1.1.1", 80)], (True, "200")
        )

    def test_fail_streak_warning(self) -> None:
        """连续 3 轮全失败应输出告警。"""
        errors: List[str] = []
        self.scheduler.set_callbacks(
            on_error=lambda m: errors.append(m),
        )
        self.scheduler.set_source_provider(lambda: [("1.1.1.1", 80)])
        self.engine.detail_results = {("1.1.1.1", 80): (False, "timeout")}

        # 直接连续调用 _run_once 三次，绕过循环休眠
        async def go():
            # 标记为运行中，使 _run_once 的轮次回调生效
            self.scheduler._running = True
            await self.scheduler._run_once()
            await self.scheduler._run_once()
            await self.scheduler._run_once()
            self.scheduler._running = False

        _run(go())
        self.assertTrue(any("不可达" in m for m in errors),
                        f"应触发告警，实际 errors={errors}")

    def test_stop_waits_current_round(self) -> None:
        """stop 应等待当前轮次完成。"""
        self.scheduler.set_source_provider(lambda: [("1.1.1.1", 80)])
        self.engine.detail_results = {("1.1.1.1", 80): (True, "ok")}
        self.scheduler.set_interval(5)

        async def go():
            self.scheduler.start()
            await asyncio.sleep(0.1)
            await self.scheduler.stop()
            # 停止后 is_running 为 False
            self.assertFalse(self.scheduler.is_running)

        _run(go())

    def test_on_stopped_callback(self) -> None:
        stopped = {"flag": False}
        self.scheduler.set_callbacks(on_stopped=lambda: stopped.__setitem__("flag", True))
        self.scheduler.set_source_provider(lambda: [])
        self.scheduler.set_interval(5)

        async def go():
            self.scheduler.start()
            await asyncio.sleep(0.2)
            await self.scheduler.stop()

        _run(go())
        self.assertTrue(stopped["flag"])


if __name__ == "__main__":
    unittest.main()